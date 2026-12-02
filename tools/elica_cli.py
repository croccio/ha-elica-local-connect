#!/usr/bin/env python3
"""Elica Connect - strumento di validazione endpoint (solo libreria standard).

Ricavato dalla decompilazione di Elica+Connect 3.2.0 (com.replyconnect.elica).

Uso tipico:
    ./elica_cli.py login
    ./elica_cli.py devices
    ./elica_cli.py status "Cucina"
    ./elica_cli.py probe
    ./elica_cli.py mqtt --device "Cucina" --seconds 60
    ./elica_cli.py direct probe
"""

from __future__ import annotations

import argparse
import getpass
import re
import hashlib
import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

API_BASE = "https://cloudprod.elica.com/"
MQTT_HOST = "cloudprodmqtt.elica.com"
MQTT_PORT = 1883
MQTT_TLS_PORT = 8883
DIRECT_BASE = "http://192.168.1.1:80"
BASIC_TOKEN = "Basic ZWlvdC1hcHA6VnF3RzFLVEI3N1VlUk91"  # eiot-app (client dell'app)
ELICA_LEVEL_PASSWORD = "kPVXaU5^ED"   # solo /service_parameters
USER_LEVEL_PASSWORD = "yxB)6/Y6vG"    # ctrl, cfg, ntwk

DEBUG = False
CONFIG_DIR = Path(os.environ.get("ELICA_CONFIG_DIR", Path.home() / ".config" / "elica"))
CONFIG_FILE = CONFIG_DIR / "session.json"
TIMEOUT = 20


# --------------------------------------------------------------------------
# sessione
# --------------------------------------------------------------------------
def load_session() -> Dict[str, Any]:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            pass
    return {}


def save_session(data: Dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(data, indent=2))
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass


def default_android_id() -> str:
    seed = f"{socket.gethostname()}-{os.getuid()}".encode()
    return hashlib.sha256(seed).hexdigest()[:16]


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class ElicaError(RuntimeError):
    pass


def http_request(
    method: str,
    path: str,
    *,
    base: Optional[str] = None,
    body: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = TIMEOUT,
    insecure: bool = False,
) -> Tuple[int, bytes]:
    base = base or API_BASE
    url = path if path.startswith("http") else base.rstrip("/") + "/" + path.lstrip("/")
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)

    if DEBUG:
        safe_headers = {
            k: ("Basic ***" if v.startswith("Basic ") else "Bearer ***" if v.startswith("Bearer ") else v)
            for k, v in (headers or {}).items()
        }
        print(f"[debug] {method} {url}")
        print(f"[debug]   headers: {safe_headers}")
        if body:
            masked = re.sub(rb"(password|refresh_token)=[^&]*", rb"\1=***", body)
            print(f"[debug]   body: {masked.decode('utf-8', 'replace')[:300]}")

    context = ssl._create_unverified_context() if insecure else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
            payload = resp.read()
            if DEBUG:
                print(f"[debug]   -> HTTP {resp.status}: {payload.decode('utf-8', 'replace')[:500]}")
            return resp.status, payload
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        if DEBUG:
            print(f"[debug]   -> HTTP {exc.code}: {payload.decode('utf-8', 'replace')[:500]}")
        return exc.code, payload
    except urllib.error.URLError as exc:
        raise ElicaError(f"connessione fallita su {url}: {exc.reason}") from exc


def unwrap(payload: bytes) -> Any:
    """Le risposte dell'API sono {body: ...} oppure {errorBody: {...}}."""
    if not payload:
        return None
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return payload.decode("utf-8", "replace")
    if isinstance(data, dict):
        if "body" in data:
            return data["body"]
        if "errorBody" in data:
            raise ElicaError(json.dumps(data["errorBody"]))
    return data


def api(
    method: str,
    path: str,
    *,
    session: Dict[str, Any],
    json_body: Any = None,
    form: Optional[Dict[str, str]] = None,
    auth: bool = True,
) -> Any:
    headers = {"Accept": "application/json"}
    body = None
    if json_body is not None:
        body = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif method in ("POST", "PUT"):
        body = b""
        headers["Content-Type"] = "application/json"
    if auth:
        token = session.get("access_token")
        if not token:
            raise ElicaError("sessione assente: esegui prima 'login'")
        headers["Authorization"] = f"Bearer {token}"
    status, payload = http_request(method, path, body=body, headers=headers)
    if status >= 400:
        raise ElicaError(f"HTTP {status} su {method} {path}: {payload.decode('utf-8', 'replace')[:400]}")
    return unwrap(payload)


# --------------------------------------------------------------------------
# login
# --------------------------------------------------------------------------
def do_login(args: argparse.Namespace) -> Dict[str, Any]:
    session = load_session()
    encoding = (sys.stdin.encoding or "").lower()
    if "utf" not in encoding:
        print(
            f"attenzione: il terminale usa {encoding or 'una codifica sconosciuta'}, "
            "non UTF-8: i caratteri accentati potrebbero essere corrotti. "
            "Prova con: LC_ALL=it_IT.UTF-8 python3 tools/elica_cli.py login"
        )
    email = args.email or session.get("email") or input("email Elica: ").strip()
    password = args.password or getpass.getpass("password Elica: ")
    if password != password.strip():
        print("attenzione: la password inizia o finisce con uno spazio")
    app_uuid = session.get("app_uuid") or default_android_id()
    form = {
        "scope": "default",
        "grant_type": "password",
        "username": email,
        "password": password,
        "app_uuid": app_uuid,
    }
    status, payload = http_request(
        "POST",
        "eiot-api/v1/oauth/token",
        body=urllib.parse.urlencode(form, encoding="utf-8").encode("utf-8"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "Authorization": BASIC_TOKEN,
        },
    )
    if status >= 400:
        raise ElicaError(f"login rifiutato (HTTP {status}): {payload.decode('utf-8', 'replace')[:400]}")
    data = unwrap(payload)
    if not isinstance(data, dict) or not data.get("access_token"):
        raise ElicaError(f"risposta di login inattesa: {data}")
    if password != password.strip():
        print("attenzione: la password inizia o finisce con uno spazio, la uso cosi' com'e'")
    if not password.isascii():
        print(
            "nota: la password contiene caratteri non ASCII; vengono inviati in UTF-8 "
            "(come fa l'app). Se il login fallisce, controlla di averla copiata bene."
        )
    session.update(
        {
            "email": email,
            "app_uuid": app_uuid,
            "access_token": data.get("access_token"),
            "refresh_token": data.get("refresh_token"),
            "token_type": data.get("token_type"),
            "expires_at": int(time.time()) + int(data.get("expires_in") or 0),
            "mqtt_usr": data.get("mqtt_usr"),
            "mqtt_psw": data.get("mqtt_psw"),
        }
    )
    save_session(session)
    print(f"login ok  (token valido ~{data.get('expires_in')}s, mqtt_usr={data.get('mqtt_usr')})")
    return session


def ensure_session(args: argparse.Namespace) -> Dict[str, Any]:
    session = load_session()
    if not session.get("access_token"):
        if getattr(args, "no_prompt", False):
            raise ElicaError("nessuna sessione salvata: esegui 'login'")
        session = do_login(args)
    if session.get("expires_at") and session["expires_at"] - 60 < time.time():
        refresh = session.get("refresh_token")
        if refresh:
            form = {
                "grant_type": "refresh_token",
                "refresh_token": refresh,
                "app_uuid": session.get("app_uuid") or default_android_id(),
            }
            status, payload = http_request(
                "POST",
                "eiot-api/v1/oauth/token",
                body=urllib.parse.urlencode(form, encoding="utf-8").encode("utf-8"),
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Authorization": BASIC_TOKEN,
                },
            )
            if status < 400:
                data = unwrap(payload) or {}
                session["access_token"] = data.get("access_token")
                session["refresh_token"] = data.get("refresh_token") or refresh
                session["expires_at"] = int(time.time()) + int(data.get("expires_in") or 0)
                session["mqtt_usr"] = data.get("mqtt_usr") or session.get("mqtt_usr")
                session["mqtt_psw"] = data.get("mqtt_psw") or session.get("mqtt_psw")
                save_session(session)
    return session


# --------------------------------------------------------------------------
# device helpers
# --------------------------------------------------------------------------
def get_devices(session: Dict[str, Any]) -> List[Dict[str, Any]]:
    data = api("GET", "eiot-api/v1/devices", session=session)
    return data or []


def find_device(session: Dict[str, Any], ref: str) -> Dict[str, Any]:
    devices = get_devices(session)
    low = ref.strip().lower()
    for dev in devices:
        for field in ("id", "cuid", "name", "serialNumber", "prf"):
            if str(dev.get(field) or "").lower() == low:
                return dev
    matches = [
        dev
        for dev in devices
        if low in str(dev.get("name") or "").lower() or low in str(dev.get("cuid") or "").lower()
    ]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ElicaError(f"device '{ref}' non trovato (disponibili: {[d.get('name') for d in devices]})")
    raise ElicaError(f"'{ref}' è ambiguo: {[d.get('name') for d in matches]}")


def send_capabilities(session: Dict[str, Any], device: Dict[str, Any], caps: Dict[str, int], wait: bool = True) -> Any:
    body = {
        "async": not wait,
        "capabilities": {str(k): int(v) for k, v in caps.items()},
        "name": "capabilities",
        "type": device.get("type") or "Hood",
        "timeout": 30000,
    }
    return api(
        "POST",
        f"eiot-api/v1/devices/{device['id']}/commands",
        session=session,
        json_body=body,
    )


def parse_caps(pairs: List[str]) -> Dict[str, int]:
    caps: Dict[str, int] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ElicaError(f"formato capability non valido: {pair!r} (usa CHIAVE=VALORE)")
        key, value = pair.split("=", 1)
        key = key.strip()
        if key.startswith("0x") or key.startswith("0X"):
            key = str(int(key, 16))
        elif not key.isdigit():
            from datamodel_map import ATTRIBUTE_BY_NAME  # type: ignore

            attr = ATTRIBUTE_BY_NAME.get(key)
            if not attr:
                raise ElicaError(f"attributo sconosciuto: {key}")
            key = attr
        caps[key] = int(value)
    return caps


# --------------------------------------------------------------------------
# MQTT minimale (MQTT 3.1.1, QoS 0/1)
# --------------------------------------------------------------------------
def _mqtt_string(value: str) -> bytes:
    raw = value.encode()
    return struct.pack("!H", len(raw)) + raw


def _mqtt_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        digit = length % 128
        length //= 128
        if length:
            digit |= 0x80
        out.append(digit)
        if not length:
            return bytes(out)


class MiniMqtt:
    def __init__(self, host: str, port: int, client_id: str, username: str, password: str, use_tls: bool = False):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.sock: Optional[socket.socket] = None
        self.buffer = b""

    def connect(self) -> None:
        raw = socket.create_connection((self.host, self.port), timeout=15)
        if self.use_tls:
            # il broker locale usa un certificato self-signed
            ctx = ssl._create_unverified_context()
            raw = ctx.wrap_socket(raw, server_hostname=self.host)
        self.sock = raw
        payload = _mqtt_string(self.client_id) + _mqtt_string(self.username) + _mqtt_string(self.password)
        flags = 0x02 | 0x80 | 0x40  # clean session + username + password
        var_header = _mqtt_string("MQTT") + bytes([4, flags]) + struct.pack("!H", 30)
        packet = b"\x10" + _mqtt_remaining_length(len(var_header) + len(payload)) + var_header + payload
        self.sock.sendall(packet)
        ptype, body = self._read_packet()
        if ptype != 0x20:
            raise ElicaError(f"connessione MQTT rifiutata (pacchetto {ptype:#x})")
        if len(body) >= 2 and body[1] != 0:
            motivi = {
                1: "versione protocollo non accettata",
                2: "client id rifiutato",
                3: "server non disponibile",
                4: "username o password errati",
                5: "non autorizzato",
            }
            raise ElicaError(
                f"broker MQTT ha rifiutato la connessione: {motivi.get(body[1], 'codice ' + str(body[1]))} "
                f"(CONNACK {body[1]}). Rifai 'login' e riprova; se persiste prova con --client-id."
            )

    def subscribe(self, topic: str) -> None:
        assert self.sock
        payload = _mqtt_string(topic) + bytes([0x01])
        packet = b"\x82" + _mqtt_remaining_length(2 + len(payload)) + struct.pack("!H", 1) + payload
        self.sock.sendall(packet)

    def _recv_exact(self, count: int) -> bytes:
        assert self.sock
        while len(self.buffer) < count:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ElicaError("broker MQTT ha chiuso la connessione")
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def _read_packet(self) -> Tuple[int, bytes]:
        header = self._recv_exact(1)[0]
        multiplier = 1
        length = 0
        while True:
            digit = self._recv_exact(1)[0]
            length += (digit & 0x7F) * multiplier
            if not digit & 0x80:
                break
            multiplier *= 128
        return header, self._recv_exact(length)

    def loop(self, seconds: float, printer) -> None:
        assert self.sock
        deadline = time.time() + seconds
        last_ping = time.time()
        while time.time() < deadline:
            self.sock.settimeout(max(1.0, min(5.0, deadline - time.time())))
            try:
                header, body = self._read_packet()
            except (ConnectionResetError, BrokenPipeError):
                print("connessione chiusa dal broker (probabile argomento non consentito)")
                return
            except socket.timeout:
                if time.time() - last_ping > 25:
                    self.sock.sendall(b"\xc0\x00")
                    last_ping = time.time()
                continue
            ptype = header >> 4
            if ptype == 3:  # PUBLISH
                qos = (header >> 1) & 0x03
                topic_len = struct.unpack("!H", body[:2])[0]
                topic = body[2 : 2 + topic_len].decode("utf-8", "replace")
                rest = body[2 + topic_len :]
                packet_id = None
                if qos > 0:
                    packet_id = struct.unpack("!H", rest[:2])[0]
                    rest = rest[2:]
                if all(32 <= byte < 127 or byte in (9, 10, 13) for byte in rest):
                    printer(topic, rest.decode("utf-8", "replace"))
                else:
                    printer(topic, f"[BINARIO {len(rest)}B] {rest.hex(' ')}")
                if qos == 1 and packet_id is not None:
                    self.sock.sendall(b"\x40\x02" + struct.pack("!H", packet_id))
            elif ptype == 6:  # PUBREL
                self.sock.sendall(b"\x70\x02" + body[:2])
        try:
            self.sock.sendall(b"\xe0\x00")
        except OSError:
            pass
        self.sock.close()


# --------------------------------------------------------------------------
# comandi
# --------------------------------------------------------------------------
def cmd_login(args: argparse.Namespace) -> int:
    do_login(args)
    return 0


def cmd_devices(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    devices = get_devices(session)
    if not devices:
        print(
            "l'account non ha nessun device registrato nel cloud.\n"
            "Se la cappa la comandi solo collegandoti al suo access point, non serve il cloud:\n"
            "  python3 tools/elica_cli.py direct probe   (con il PC collegato all'AP della cappa)"
        )
        return 0
    for dev in devices:
        print(
            f"{str(dev.get('name')):<20} id={dev.get('id'):<8} cuid={dev.get('cuid')} "
            f"tipo={dev.get('type'):<6} prf={dev.get('prf')} dm={dev.get('dataModelIdx')} "
            f"fw={dev.get('fwVersion') or dev.get('firmware') or '-'} "
            f"connesso={dev.get('connected')} direct={dev.get('isWifiDirect')}"
        )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    device = find_device(session, args.device)
    data = api("GET", f"eiot-api/v1/devices/{device['id']}", session=session) or device
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    device = find_device(session, args.device)
    caps = parse_caps(args.capability)
    print(f"invio a {device.get('name')}: {caps}")
    print(json.dumps(send_capabilities(session, device, caps, wait=args.wait), indent=2, ensure_ascii=False))
    return 0


def cmd_raw(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    payload = json.loads(args.json) if args.json else None
    data = api(args.method.upper(), args.path, session=session, json_body=payload)
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


ENDPOINTS: List[Tuple[str, str, str]] = [
    ("GET", "eiot-api/v1/me", "profilo utente"),
    ("GET", "eiot-api/v1/devices", "lista device"),
    ("GET", "eiot-api/v1/devices/{id}", "dettaglio device"),
    ("GET", "eiot-api/v1/devices/bycuid/{cuid}", "device per cuid"),
    ("GET", "eiot-api/v1/devices/{id}/filters", "filtri"),
    ("GET", "eiot-api/v1/devices/{id}/installedFilters", "filtri installati"),
    ("GET", "eiot-api/v1/presets", "preset"),
    ("GET", "eiot-api/v1/groups", "gruppi"),
    ("GET", "eiot-api/v1/localizedContent", "contenuti localizzati"),
]


def cmd_probe(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    devices = get_devices(session)
    target = None
    if args.device:
        target = find_device(session, args.device)
    elif devices:
        target = devices[0]
    if not devices:
        print(
            "nessun device nel cloud: verifico solo gli endpoint di account.\n"
            "Per la cappa in access point usa: elica_cli.py direct probe\n"
        )
    substitutions = {"id": (target or {}).get("id", ""), "cuid": (target or {}).get("cuid", "")}
    print(f"probe su {API_BASE} (device: {(target or {}).get('name') or 'nessuno'})\n")
    rows = []
    for method, path, label in ENDPOINTS:
        if ("{id}" in path and not substitutions["id"]) or (
            "{cuid}" in path and not substitutions["cuid"]
        ):
            rows.append(("-- ", method, path, "-", "-", "-", "saltato: nessun device"))
            continue
        resolved = path.format(**substitutions)
        started = time.time()
        try:
            status, payload = http_request(
                method,
                resolved,
                headers={
                    "Authorization": f"Bearer {session.get('access_token', '')}",
                    "Accept": "application/json",
                },
            )
            elapsed = (time.time() - started) * 1000
            size = len(payload)
            ok = "ok " if status < 400 else "!! "
            rows.append((ok, method, resolved, status, f"{elapsed:.0f}ms", f"{size}B", label))
        except ElicaError as exc:
            rows.append(("!! ", method, resolved, 0, "-", "-", str(exc)[:60]))
    for ok, method, resolved, status, elapsed, size, label in rows:
        print(f"{ok}{method:<4} {resolved:<48} {status:<4} {elapsed:>7} {size:>7}  {label}")
    return 0


def cmd_mqtt(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    if not session.get("mqtt_usr"):
        raise ElicaError("manca mqtt_usr: rifai il login")
    devices = get_devices(session)
    if args.topic:
        topics = list(args.topic)
        selected = []
        cuids = []
    else:
        if args.device:
            selected = [find_device(session, args.device)]
        else:
            selected = devices
        cuids = [str(dev.get("cuid")) for dev in selected if dev.get("cuid")]
    if not args.topic and not cuids:
        print(
            "nessun device nel cloud, quindi niente MQTT: e' normale per una cappa in modalita'\n"
            "Elica Direct (senza account cloud). Lo stato in tempo reale in quel caso non esiste:\n"
            "si legge con 'elica_cli.py direct status'."
        )
        return 0

    def printer(topic: str, payload: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        body = payload if args.raw else payload[:2000]
        print(f"[{stamp}] {topic}\n    {body}")

    email = session.get("email") or ""
    app_uuid = session.get("app_uuid") or ""
    client_id = args.client_id or f"{email}{app_uuid}" or f"elica-cli-{os.getpid()}"
    print(
        f"utente MQTT: {session['mqtt_usr']}  client_id: {client_id}  "
        f"password: {'presente' if session.get('mqtt_psw') else 'MANCANTE'}"
    )
    client = MiniMqtt(
        args.host,
        args.port,
        client_id=client_id,
        username=session["mqtt_usr"],
        password=session.get("mqtt_psw") or "",
        use_tls=args.tls,
    )
    print(f"connessione a {args.host}:{args.port} ...")
    client.connect()
    if args.topic:
        for topic in topics:
            client.subscribe(topic)
            print(f"sottoscritto {topic}")
    else:
        for cuid in cuids:
            topic = f"v1/device/{cuid}/statusjson"
            client.subscribe(topic)
            print(f"sottoscritto {topic}")
    print(f"in ascolto per {args.seconds}s (Ctrl-C per uscire)\n")
    try:
        client.loop(args.seconds, printer)
    except KeyboardInterrupt:
        pass
    except (ConnectionResetError, BrokenPipeError, OSError) as err:
        print(f"connessione interrotta: {err}")
    return 0


def detect_direct_hosts() -> List[str]:
    """Candidati per l'AP della cappa: IP noti + gateway di default."""
    hosts: List[str] = ["192.168.1.1", "192.168.4.1", "10.0.0.1", "10.10.10.1"]
    try:
        out = subprocess.run(
            ["route", "-n", "get", "default"], capture_output=True, text=True, timeout=3
        ).stdout
        for line in out.splitlines():
            if "gateway:" in line:
                candidate = line.split("gateway:")[1].strip()
                if candidate:
                    hosts.insert(0, candidate)
                break
    except (OSError, subprocess.SubprocessError):
        pass
    seen: List[str] = []
    for host in hosts:
        if host not in seen:
            seen.append(host)
    return seen


def _direct_ping(host: str) -> Optional[str]:
    """Restituisce la base URL che risponde su /device_info, se esiste."""
    for base, insecure in ((f"http://{host}", False), (f"https://{host}", True)):
        try:
            status, _ = http_request(
                "GET", base + "/device_info", timeout=1.5, insecure=insecure,
                headers={"Accept": "application/json"},
            )
            if status < 500:
                return base
        except ElicaError:
            continue
    return None


def _direct_post(base: str, endpoint: str, body: Dict[str, Any], insecure: bool) -> Tuple[int, Any]:
    status, raw = http_request(
        "POST",
        base + endpoint,
        body=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        timeout=10,
        insecure=insecure,
    )
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw.decode("utf-8", "replace")


def _direct_result(payload: Any) -> str:
    if isinstance(payload, dict):
        result = str(payload.get("RESULT") or payload.get("result") or "?")
        error = payload.get("ERROR") or payload.get("error")
        reason = payload.get("ERROR_REASON") or payload.get("error_reason")
        if result.upper() == "KO":
            return f"KO ({error or '-'} / {reason or '-'})"
        return result
    return "?"


def _print_status(payload: Any) -> None:
    from datamodel_map import NAME_BY_ATTRIBUTE  # type: ignore

    items = payload.get("PAYLOAD") if isinstance(payload, dict) else None
    if items is None and isinstance(payload, dict):
        items = payload.get("payload")
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except ValueError:
            items = []
    print(f"risultato: {_direct_result(payload)}")
    if isinstance(payload, dict):
        for key in ("CUID", "WIFI_STATUS", "ERROR", "ERROR_REASON", "RESULT"):
            if payload.get(key) not in (None, ""):
                print(f"{key:<12} {payload[key]}")
    if not items:
        return
    print()
    print(f"{'REFID':>6}  {'attributo':<28} valore")
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            refid = int(item.get("REFID", item.get("refId", -1)))
            value = item.get("VALUE", item.get("value"))
        except (TypeError, ValueError):
            continue
        name = NAME_BY_ATTRIBUTE.get(str(refid), "sconosciuto")
        print(f"{refid:>6}  {name:<28} {value}")


def cmd_direct(args: argparse.Namespace) -> int:
    insecure = args.insecure
    base = args.base
    if not base:
        found = None
        for host in detect_direct_hosts():
            found = _direct_ping(host)
            if found:
                print(f"cappa trovata su {found}")
                break
        if not found:
            print(
                "nessuna cappa raggiungibile. Controlla di essere collegato al suo access point:\n"
                "  - il Mac deve essere sulla rete Wi-Fi della cappa (perdi internet, e' normale)\n"
                "  - verifica il gateway: netstat -rn | grep default\n"
                "  - poi riprova con: elica_cli.py direct probe --base http://<gateway>"
            )
            return 2
        base = found
        insecure = base.startswith("https")

    if args.action == "probe":
        for path in ("/device_info", "/ssid_list"):
            try:
                status, payload = http_request(
                    "GET", base + path, timeout=4, insecure=insecure,
                    headers={"Accept": "application/json"},
                )
                print(f"GET  {path:<26} {status}  {payload.decode('utf-8', 'replace')[:2000]!r}")
            except ElicaError as exc:
                print(f"GET  {path:<26} --  {exc}")
        for path in ("/direct_ctrl_parameters", "/direct_cfg_parameters", "/ntwk_parameters", "/service_parameters"):
            print(f"POST {path:<26} (si usa con 'status', 'cfg', 'wifi', 'service')")
        return 0

    if args.action in ("status", "set"):
        if args.action == "status":
            body: Dict[str, Any] = {
                "CMD": "GET_STATUS",
                "PAYLOAD": "ALL",
                "AUTH_PWD": USER_LEVEL_PASSWORD,
            }
        else:
            body = {
                "CMD": "SET_COMMAND",
                "PAYLOAD": [
                    {"REFID": int(k), "VALUE": int(v)}
                    for k, v in (cap.split("=") for cap in args.capability)
                ],
                "AUTH_PWD": USER_LEVEL_PASSWORD,
            }
        status, payload = _direct_post(base, "/direct_ctrl_parameters", body, insecure)
        print(f"HTTP {status}")
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            _print_status(payload)
        return 0

    if args.action == "info":
        status, raw = http_request(
            "GET", base + "/device_info", timeout=8, insecure=insecure,
            headers={"Accept": "application/json"},
        )
        print(f"HTTP {status}")
        try:
            print(json.dumps(json.loads(raw), indent=2, ensure_ascii=False))
        except ValueError:
            print(raw.decode("utf-8", "replace"))
        return 0

    if args.action == "ssid":
        status, raw = http_request(
            "GET", base + "/ssid_list", timeout=10, insecure=insecure,
            headers={"Accept": "application/json"},
        )
        print(f"HTTP {status}")
        print(json.dumps(json.loads(raw), indent=2, ensure_ascii=False))
        return 0

    if args.action == "cfg":
        status, payload = _direct_post(
            base,
            "/direct_cfg_parameters",
            {"CMD": "GET_CFG", "PAYLOAD": None, "AUTH_PWD": USER_LEVEL_PASSWORD},
            insecure,
        )
        print(f"HTTP {status}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if args.action == "wifi":
        if not args.ssid or not args.yes:
            raise ElicaError(
                "uso: direct wifi --ssid NOME --wifi-password CHIAVE --yes\n"
                "attenzione: fa collegare la cappa alla rete di casa; puo' interrompere l'access point."
            )
        body = {
            "SSID": args.ssid,
            "AUTH": args.auth_type,
            "PWD": args.wifi_password or "",
            "ServerIP": "0.0.0.0",
            "ServerURL": "cloudprodmqtt.elica.com",
            "ServerPort": "1883",
            "AUTH_PWD": USER_LEVEL_PASSWORD,
        }
        masked = {**body, "PWD": "***", "AUTH_PWD": "***"}
        print("richiesta che verra' inviata a /ntwk_parameters:")
        print(json.dumps(masked, indent=2, ensure_ascii=False))
        if args.dry_run:
            print("\n--dry-run: non ho inviato nulla.")
            return 0
        status, payload = _direct_post(base, "/ntwk_parameters", body, insecure)
        print(f"HTTP {status}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if args.action == "service":
        if not args.command:
            raise ElicaError("uso: direct service --command RESET|RTF|FACTORY_MODE|TEST")
        status, payload = _direct_post(
            base,
            "/service_parameters",
            {"CMD": args.command, "AUTH_PWD": ELICA_LEVEL_PASSWORD},
            insecure,
        )
        print(f"HTTP {status}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    raise ElicaError(f"azione direct sconosciuta: {args.action}")



# --------------------------------------------------------------------------
# scoperta della cappa sulla LAN
# --------------------------------------------------------------------------
HOOD_MAC_PREFIX = "58:2a:bd"


def _local_subnets() -> List[str]:
    """Sottoreti IPv4 delle interfacce attive (formato x.y.z)."""
    subnets: List[str] = []
    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return subnets
    for match in re.finditer(r"inet (\d+\.\d+\.\d+)\.\d+ ", out):
        base = match.group(1)
        if base.startswith("127"):
            continue
        if base not in subnets:
            subnets.append(base)
    return subnets


def _force_arp(subnet: str) -> None:
    """Manda un pacchetto UDP a ogni host: forza la risoluzione ARP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.05)
    try:
        for last in range(1, 255):
            try:
                sock.sendto(b"\x00", (f"{subnet}.{last}", 9))
            except OSError:
                continue
    finally:
        sock.close()


def _arp_table() -> Dict[str, str]:
    """IP -> MAC dalla tabella ARP di macOS."""
    table: Dict[str, str] = {}
    try:
        out = subprocess.run(["arp", "-an"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return table
    for line in out.splitlines():
        match = re.search(r"\((\d+\.\d+\.\d+\.\d+)\) at ([0-9a-f:]+)", line, re.I)
        if match:
            table[match.group(1)] = match.group(2).lower()
    return table


def _tcp_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _check_host(ip: str, mac: str | None) -> None:
    """Verifica un singolo indirizzo: MAC, porte, /device_info."""
    print(f"\n--- {ip} ---")
    print(f"MAC (ARP): {mac or 'non presente nella tabella ARP'}")
    for port in (80, 443):
        aperta = _tcp_open(ip, port)
        print(f"porta {port}: {'APERTA' if aperta else 'chiusa/filtrata'}")
        if not aperta:
            continue
        scheme = "https" if port == 443 else "http"
        try:
            status, payload = http_request(
                "GET",
                f"{scheme}://{ip}/device_info",
                timeout=3,
                insecure=(port == 443),
                headers={"Accept": "application/json"},
            )
            print(f"  GET /device_info -> HTTP {status}: {payload[:200]!r}")
        except ElicaError as exc:
            print(f"  GET /device_info -> {exc}")


def cmd_discover(args: argparse.Namespace) -> int:  # noqa: C901
    """Cerca la cappa sulla LAN per MAC e verifica se il server locale risponde."""
    if args.ip:
        table = _arp_table()
        mac = table.get(args.ip)
        if mac is None:
            # prova a forzare la risoluzione con un ping
            try:
                subprocess.run(["ping", "-c", "1", "-W", "1000", args.ip],
                               capture_output=True, timeout=4)
            except (OSError, subprocess.SubprocessError):
                pass
            table = _arp_table()
            mac = table.get(args.ip)
        _check_host(args.ip, mac)
        return 0

    wanted = (args.mac or HOOD_MAC_PREFIX).lower()
    subnets = [args.subnet.rstrip(".")] if args.subnet else _local_subnets()
    if not subnets:
        print("nessuna interfaccia IPv4 attiva trovata")
        return 2

    print(f"scansione ARP su: {', '.join(subnet + '.0/24' for subnet in subnets)} (qualche secondo)")
    for subnet in subnets:
        _force_arp(subnet)
    time.sleep(1.2)

    table = _arp_table()
    if not table:
        print("tabella ARP vuota: nessun host ha risposto")
        return 2

    trovati: List[str] = []
    print(f"\n{'IP':<16} {'MAC':<18} nota")
    for ip, mac in sorted(table.items(), key=lambda item: tuple(int(p) for p in item[0].split("."))):
        nota = ""
        if mac.startswith(wanted):
            nota = "<-- MAC della cappa"
            trovati.append(ip)
        print(f"{ip:<16} {mac:<18} {nota}")

    if not trovati:
        print(
            "\nLa cappa non compare sulla LAN.\n"
            "Significa che non ha un indirizzo IP nella tua rete: o e' in modalita' AP (senza\n"
            "collegamento al router) oppure il router non le ha dato un IP.\n"
            "Controlla la lista DHCP del router e che l'app la veda come 'connessa'."
        )
        return 1

    for ip in trovati:
        _check_host(ip, table.get(ip))
    print(
        "\nCome leggerlo:\n"
        "  porta 80 APERTA + /device_info risponde  -> il server locale funziona: in HA puoi\n"
        "     usare il trasporto Direct puntando a questo IP.\n"
        "  porta 80 CHIUSA                          -> in modalita' cloud il server locale e' spento:\n"
        "     si comanda solo via cloud (REST + MQTT)."
    )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """Dump sanitizzato: niente token, niente seriali, utile per aprire una issue."""
    session = ensure_session(args)
    devices = get_devices(session)
    clean = []
    for dev in devices:
        clean.append(
            {
                "id": dev.get("id"),
                "type": dev.get("type"),
                "prf": dev.get("prf"),
                "dataModelIdx": dev.get("dataModelIdx"),
                "isWifiDirect": dev.get("isWifiDirect"),
                "connected": dev.get("connected"),
                "dataModel": dev.get("dataModel"),
                "filterTypes": [f.get("type") for f in (dev.get("filters") or [])],
                "keys": sorted(dev.keys()),
            }
        )
    out = {"api": API_BASE, "device_count": len(clean), "devices": clean}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Elica Connect - validazione endpoint")
    parser.add_argument("--email", help="email account Elica (altrimenti chiede)")
    parser.add_argument("--password", help="password account (sconsigliato su shell condivisa)")
    parser.add_argument("--api-base", help=f"override della base URL (default {API_BASE})")
    parser.add_argument("--debug", action="store_true", help="mostra richieste e risposte (token mascherati)")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--email", default=argparse.SUPPRESS, help="email account Elica")
    common.add_argument("--password", default=argparse.SUPPRESS, help="password account")
    common.add_argument("--api-base", default=argparse.SUPPRESS, help="override base URL")

    sub = parser.add_subparsers(dest="command", required=True)

    def new(name: str, func, **kwargs):
        item = sub.add_parser(name, parents=[common], **kwargs)
        item.set_defaults(func=func)
        return item

    new("login", cmd_login, help="login e salvataggio sessione")

    new("devices", cmd_devices, help="lista device")

    p = new("status", cmd_status, help="stato completo di un device")
    p.add_argument("device")

    p = new("set", cmd_set, help="invia capability (es: 64=1 110=2)")
    p.add_argument("device")
    p.add_argument("capability", nargs="+")
    p.add_argument("--wait", action="store_true", help="attendi la conferma del device (default: asincrono come l'app)")

    p = new("raw", cmd_raw, help="chiamata HTTP arbitraria")
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("json", nargs="?")

    p = new("probe", cmd_probe, help="verifica gli endpoint GET principali")
    p.add_argument("--device")

    p = new("mqtt", cmd_mqtt, help="ascolta lo stato in tempo reale")
    p.add_argument("--device")
    p.add_argument(
        "--topic",
        action="append",
        help="topic da ascoltare (ripetibile). Default: v1/device/<cuid>/statusjson",
    )
    p.add_argument("--host", default=MQTT_HOST)
    p.add_argument("--port", type=int, default=MQTT_PORT)
    p.add_argument("--client-id", help="client id MQTT (default: email+app_uuid, come l'app)")
    p.add_argument("--tls", action="store_true")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--raw", action="store_true")

    new("export", cmd_export, help="dump sanitizzato dei device")

    p = new("discover", cmd_discover, help="cerca la cappa sulla LAN e verifica il server locale")
    p.add_argument("--ip", help="verifica solo questo indirizzo (quello che leggi nel modem)")
    p.add_argument("--subnet", help="sottorete da scansionare, es. 192.168.1")
    p.add_argument("--mac", help=f"MAC atteso (default {HOOD_MAC_PREFIX}:xx:xx:xx)")

    p = new("direct", cmd_direct, help="protocollo locale (AP 192.168.1.1)")
    p.add_argument(
        "action",
        choices=["probe", "status", "set", "info", "ssid", "cfg", "wifi", "service"],
    )
    p.add_argument("capability", nargs="*")
    p.add_argument("--base", help="URL completa della cappa (default: autodetect)")
    p.add_argument("--insecure", action="store_true", help="accetta certificati self-signed (https)")
    p.add_argument("--json", action="store_true", help="stampa il JSON grezzo")
    p.add_argument("--ssid", help="per 'wifi': nome della rete di casa")
    p.add_argument("--wifi-password", dest="wifi_password", help="per 'wifi': password della rete")
    p.add_argument("--auth-type", default="WPA2", help="per 'wifi': tipo autenticazione")
    p.add_argument("--yes", action="store_true", help="conferma l'operazione pericolosa")
    p.add_argument("--dry-run", action="store_true", help="mostra la richiesta senza inviarla")
    p.add_argument("--command", help="per 'service': RESET, RTF, FACTORY_MODE, TEST")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    global API_BASE, DEBUG
    parser = build_parser()
    args = parser.parse_args(argv)
    DEBUG = bool(getattr(args, "debug", False))
    if getattr(args, "api_base", None):
        API_BASE = args.api_base.rstrip("/") + "/"
    try:
        return args.func(args)
    except ElicaError as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
