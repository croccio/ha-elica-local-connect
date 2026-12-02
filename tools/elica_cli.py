#!/usr/bin/env python3
"""Elica Connect - endpoint validation tool (standard library only).

Derived from the decompilation of Elica+Connect 3.2.0 (com.replyconnect.elica).

Typical usage:
    ./elica_cli.py login
    ./elica_cli.py devices
    ./elica_cli.py status "Kitchen"
    ./elica_cli.py probe
    ./elica_cli.py mqtt --device "Kitchen" --seconds 60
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
BASIC_TOKEN = "Basic ZWlvdC1hcHA6VnF3RzFLVEI3N1VlUk91"  # eiot-app (the app's client id)
ELICA_LEVEL_PASSWORD = "kPVXaU5^ED"   # only for /service_parameters
USER_LEVEL_PASSWORD = "yxB)6/Y6vG"    # ctrl, cfg, ntwk

DEBUG = False
CONFIG_DIR = Path(os.environ.get("ELICA_CONFIG_DIR", Path.home() / ".config" / "elica"))
CONFIG_FILE = CONFIG_DIR / "session.json"
TIMEOUT = 20


# --------------------------------------------------------------------------
# session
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
        raise ElicaError(f"connection failed for {url}: {exc.reason}") from exc


def unwrap(payload: bytes) -> Any:
    """API responses are either {body: ...} or {errorBody: {...}}."""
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
            raise ElicaError("no session: run 'login' first")
        headers["Authorization"] = f"Bearer {token}"
    status, payload = http_request(method, path, body=body, headers=headers)
    if status >= 400:
        raise ElicaError(f"HTTP {status} on {method} {path}: {payload.decode('utf-8', 'replace')[:400]}")
    return unwrap(payload)


# --------------------------------------------------------------------------
# login
# --------------------------------------------------------------------------
def do_login(args: argparse.Namespace) -> Dict[str, Any]:
    session = load_session()
    encoding = (sys.stdin.encoding or "").lower()
    if "utf" not in encoding:
        print(
            f"warning: the terminal uses {encoding or 'an unknown encoding'}, "
            "not UTF-8: accented characters may be corrupted. "
            "Try with: LC_ALL=it_IT.UTF-8 python3 tools/elica_cli.py login"
        )
    email = args.email or session.get("email") or input("Elica email: ").strip()
    password = args.password or getpass.getpass("Elica password: ")
    if password != password.strip():
        print("warning: the password starts or ends with a space")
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
        raise ElicaError(f"login rejected (HTTP {status}): {payload.decode('utf-8', 'replace')[:400]}")
    data = unwrap(payload)
    if not isinstance(data, dict) or not data.get("access_token"):
        raise ElicaError(f"unexpected login response: {data}")
    if password != password.strip():
        print("warning: the password starts or ends with a space, using it as is")
    if not password.isascii():
        print(
            "note: the password contains non-ASCII characters; they are sent as UTF-8 "
            "(as the app does). If the login fails, check that you copied it correctly."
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
    print(f"login ok  (token valid ~{data.get('expires_in')}s, mqtt_usr={data.get('mqtt_usr')})")
    return session


def ensure_session(args: argparse.Namespace) -> Dict[str, Any]:
    session = load_session()
    if not session.get("access_token"):
        if getattr(args, "no_prompt", False):
            raise ElicaError("no saved session: run 'login'")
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
        raise ElicaError(f"device '{ref}' not found (available: {[d.get('name') for d in devices]})")
    raise ElicaError(f"'{ref}' is ambiguous: {[d.get('name') for d in matches]}")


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
            raise ElicaError(f"invalid capability format: {pair!r} (use KEY=VALUE)")
        key, value = pair.split("=", 1)
        key = key.strip()
        if key.startswith("0x") or key.startswith("0X"):
            key = str(int(key, 16))
        elif not key.isdigit():
            from datamodel_map import ATTRIBUTE_BY_NAME  # type: ignore

            attr = ATTRIBUTE_BY_NAME.get(key)
            if not attr:
                raise ElicaError(f"unknown attribute: {key}")
            key = attr
        caps[key] = int(value)
    return caps


# --------------------------------------------------------------------------
# minimal MQTT (MQTT 3.1.1, QoS 0/1)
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
            # the local broker uses a self-signed certificate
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
            raise ElicaError(f"MQTT connection refused (packet {ptype:#x})")
        if len(body) >= 2 and body[1] != 0:
            reasons = {
                1: "protocol version not accepted",
                2: "client id rejected",
                3: "server unavailable",
                4: "wrong username or password",
                5: "not authorized",
            }
            raise ElicaError(
                f"MQTT broker refused the connection: {reasons.get(body[1], 'code ' + str(body[1]))} "
                f"(CONNACK {body[1]}). Run 'login' again and retry; if it persists try --client-id."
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
                raise ElicaError("MQTT broker closed the connection")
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
                print("connection closed by the broker (probably a disallowed argument)")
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
                    printer(topic, f"[BINARY {len(rest)}B] {rest.hex(' ')}")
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
# commands
# --------------------------------------------------------------------------
def cmd_login(args: argparse.Namespace) -> int:
    do_login(args)
    return 0


def cmd_devices(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    devices = get_devices(session)
    if not devices:
        print(
            "the account has no device registered in the cloud.\n"
            "If you only control the hood by connecting to its access point, you do not need the cloud:\n"
            "  python3 tools/elica_cli.py direct probe   (with the PC connected to the hood's AP)"
        )
        return 0
    for dev in devices:
        print(
            f"{str(dev.get('name')):<20} id={dev.get('id'):<8} cuid={dev.get('cuid')} "
            f"type={dev.get('type'):<6} prf={dev.get('prf')} dm={dev.get('dataModelIdx')} "
            f"fw={dev.get('fwVersion') or dev.get('firmware') or '-'} "
            f"connected={dev.get('connected')} direct={dev.get('isWifiDirect')}"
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
    print(f"sending to {device.get('name')}: {caps}")
    print(json.dumps(send_capabilities(session, device, caps, wait=args.wait), indent=2, ensure_ascii=False))
    return 0


def cmd_raw(args: argparse.Namespace) -> int:
    session = ensure_session(args)
    payload = json.loads(args.json) if args.json else None
    data = api(args.method.upper(), args.path, session=session, json_body=payload)
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


ENDPOINTS: List[Tuple[str, str, str]] = [
    ("GET", "eiot-api/v1/me", "user profile"),
    ("GET", "eiot-api/v1/devices", "device list"),
    ("GET", "eiot-api/v1/devices/{id}", "device details"),
    ("GET", "eiot-api/v1/devices/bycuid/{cuid}", "device by cuid"),
    ("GET", "eiot-api/v1/devices/{id}/filters", "filters"),
    ("GET", "eiot-api/v1/devices/{id}/installedFilters", "installed filters"),
    ("GET", "eiot-api/v1/presets", "presets"),
    ("GET", "eiot-api/v1/groups", "groups"),
    ("GET", "eiot-api/v1/localizedContent", "localized content"),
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
            "no device in the cloud: checking account endpoints only.\n"
            "For the hood in access point mode use: elica_cli.py direct probe\n"
        )
    substitutions = {"id": (target or {}).get("id", ""), "cuid": (target or {}).get("cuid", "")}
    print(f"probing {API_BASE} (device: {(target or {}).get('name') or 'none'})\n")
    rows = []
    for method, path, label in ENDPOINTS:
        if ("{id}" in path and not substitutions["id"]) or (
            "{cuid}" in path and not substitutions["cuid"]
        ):
            rows.append(("-- ", method, path, "-", "-", "-", "skipped: no device"))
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
        raise ElicaError("mqtt_usr missing: run 'login' again")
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
            "no device in the cloud, so no MQTT: this is normal for a hood in\n"
            "Elica Direct mode (no cloud account). Real-time state does not exist in that case:\n"
            "read it with 'elica_cli.py direct status'."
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
        f"MQTT user: {session['mqtt_usr']}  client_id: {client_id}  "
        f"password: {'present' if session.get('mqtt_psw') else 'MISSING'}"
    )
    client = MiniMqtt(
        args.host,
        args.port,
        client_id=client_id,
        username=session["mqtt_usr"],
        password=session.get("mqtt_psw") or "",
        use_tls=args.tls,
    )
    print(f"connecting to {args.host}:{args.port} ...")
    client.connect()
    if args.topic:
        for topic in topics:
            client.subscribe(topic)
            print(f"subscribed to {topic}")
    else:
        for cuid in cuids:
            topic = f"v1/device/{cuid}/statusjson"
            client.subscribe(topic)
            print(f"subscribed to {topic}")
    print(f"listening for {args.seconds}s (Ctrl-C to exit)\n")
    try:
        client.loop(args.seconds, printer)
    except KeyboardInterrupt:
        pass
    except (ConnectionResetError, BrokenPipeError, OSError) as err:
        print(f"connection interrupted: {err}")
    return 0


def detect_direct_hosts() -> List[str]:
    """Candidate hood AP addresses: well-known IPs plus the default gateway."""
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
    """Return the base URL that answers on /device_info, if any."""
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
    print(f"result: {_direct_result(payload)}")
    if isinstance(payload, dict):
        for key in ("CUID", "WIFI_STATUS", "ERROR", "ERROR_REASON", "RESULT"):
            if payload.get(key) not in (None, ""):
                print(f"{key:<12} {payload[key]}")
    if not items:
        return
    print()
    print(f"{'REFID':>6}  {'attribute':<28} value")
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            refid = int(item.get("REFID", item.get("refId", -1)))
            value = item.get("VALUE", item.get("value"))
        except (TypeError, ValueError):
            continue
        name = NAME_BY_ATTRIBUTE.get(str(refid), "unknown")
        print(f"{refid:>6}  {name:<28} {value}")


def cmd_direct(args: argparse.Namespace) -> int:
    insecure = args.insecure
    base = args.base
    if not base:
        found = None
        for host in detect_direct_hosts():
            found = _direct_ping(host)
            if found:
                print(f"hood found at {found}")
                break
        if not found:
            print(
                "no reachable hood. Check that you are connected to its access point:\n"
                "  - the Mac must be on the hood's Wi-Fi network (you lose internet, that is normal)\n"
                "  - check the gateway: netstat -rn | grep default\n"
                "  - then retry with: elica_cli.py direct probe --base http://<gateway>"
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
            print(f"POST {path:<26} (used with 'status', 'cfg', 'wifi', 'service')")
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
                "usage: direct wifi --ssid NAME --wifi-password KEY --yes\n"
                "warning: this makes the hood join your home network; it may drop the access point."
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
        print("request that will be sent to /ntwk_parameters:")
        print(json.dumps(masked, indent=2, ensure_ascii=False))
        if args.dry_run:
            print("\n--dry-run: nothing was sent.")
            return 0
        status, payload = _direct_post(base, "/ntwk_parameters", body, insecure)
        print(f"HTTP {status}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if args.action == "service":
        if not args.command:
            raise ElicaError("usage: direct service --command RESET|RTF|FACTORY_MODE|TEST")
        status, payload = _direct_post(
            base,
            "/service_parameters",
            {"CMD": args.command, "AUTH_PWD": ELICA_LEVEL_PASSWORD},
            insecure,
        )
        print(f"HTTP {status}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    raise ElicaError(f"unknown direct action: {args.action}")



# --------------------------------------------------------------------------
# hood discovery on the LAN
# --------------------------------------------------------------------------
HOOD_MAC_PREFIX = "58:2a:bd"


def _local_subnets() -> List[str]:
    """IPv4 subnets of the active interfaces (x.y.z format)."""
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
    """Send a UDP packet to every host: forces ARP resolution."""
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
    """IP -> MAC from the macOS ARP table."""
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
    """Check a single address: MAC, ports, /device_info."""
    print(f"\n--- {ip} ---")
    print(f"MAC (ARP): {mac or 'not present in the ARP table'}")
    for port in (80, 443):
        is_open = _tcp_open(ip, port)
        print(f"port {port}: {'OPEN' if is_open else 'closed/filtered'}")
        if not is_open:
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
    """Look for the hood on the LAN by MAC and check whether the local server responds."""
    if args.ip:
        table = _arp_table()
        mac = table.get(args.ip)
        if mac is None:
            # try to force resolution with a ping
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
        print("no active IPv4 interface found")
        return 2

    print(f"ARP scan on: {', '.join(subnet + '.0/24' for subnet in subnets)} (a few seconds)")
    for subnet in subnets:
        _force_arp(subnet)
    time.sleep(1.2)

    table = _arp_table()
    if not table:
        print("empty ARP table: no host responded")
        return 2

    hood_ips: List[str] = []
    print(f"\n{'IP':<16} {'MAC':<18} note")
    for ip, mac in sorted(table.items(), key=lambda item: tuple(int(p) for p in item[0].split("."))):
        note = ""
        if mac.startswith(wanted):
            note = "<-- hood MAC"
            hood_ips.append(ip)
        print(f"{ip:<16} {mac:<18} {note}")

    if not hood_ips:
        print(
            "\nThe hood does not appear on the LAN.\n"
            "That means it has no IP address on your network: either it is in AP mode (not\n"
            "connected to the router) or the router did not give it an IP.\n"
            "Check the router's DHCP list and that the app sees it as 'connected'."
        )
        return 1

    for ip in hood_ips:
        _check_host(ip, table.get(ip))
    print(
        "\nHow to read this:\n"
        "  port 80 OPEN + /device_info responds  -> the local server works: in HA you can\n"
        "     use the Direct transport pointing at this IP.\n"
        "  port 80 CLOSED                        -> in cloud mode the local server is off:\n"
        "     you can only control it through the cloud (REST + MQTT)."
    )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """Sanitized dump: no tokens, no serial numbers, useful to open an issue."""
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
    parser = argparse.ArgumentParser(description="Elica Connect - endpoint validation")
    parser.add_argument("--email", help="Elica account email (otherwise asks)")
    parser.add_argument("--password", help="account password (not recommended on a shared shell)")
    parser.add_argument("--api-base", help=f"override the base URL (default {API_BASE})")
    parser.add_argument("--debug", action="store_true", help="show requests and responses (tokens masked)")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--email", default=argparse.SUPPRESS, help="Elica account email")
    common.add_argument("--password", default=argparse.SUPPRESS, help="account password")
    common.add_argument("--api-base", default=argparse.SUPPRESS, help="override base URL")

    sub = parser.add_subparsers(dest="command", required=True)

    def new(name: str, func, **kwargs):
        item = sub.add_parser(name, parents=[common], **kwargs)
        item.set_defaults(func=func)
        return item

    new("login", cmd_login, help="log in and save the session")

    new("devices", cmd_devices, help="list devices")

    p = new("status", cmd_status, help="full state of a device")
    p.add_argument("device")

    p = new("set", cmd_set, help="send capabilities (e.g. 64=1 110=2)")
    p.add_argument("device")
    p.add_argument("capability", nargs="+")
    p.add_argument("--wait", action="store_true", help="wait for the device to confirm (default: async like the app)")

    p = new("raw", cmd_raw, help="arbitrary HTTP call")
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("json", nargs="?")

    p = new("probe", cmd_probe, help="check the main GET endpoints")
    p.add_argument("--device")

    p = new("mqtt", cmd_mqtt, help="listen to the real-time state")
    p.add_argument("--device")
    p.add_argument(
        "--topic",
        action="append",
        help="topic to listen to (repeatable). Default: v1/device/<cuid>/statusjson",
    )
    p.add_argument("--host", default=MQTT_HOST)
    p.add_argument("--port", type=int, default=MQTT_PORT)
    p.add_argument("--client-id", help="MQTT client id (default: email+app_uuid, like the app)")
    p.add_argument("--tls", action="store_true")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--raw", action="store_true")

    new("export", cmd_export, help="sanitized dump of the devices")

    p = new("discover", cmd_discover, help="look for the hood on the LAN and check the local server")
    p.add_argument("--ip", help="check only this address (the one you read in the modem)")
    p.add_argument("--subnet", help="subnet to scan, e.g. 192.168.1")
    p.add_argument("--mac", help=f"expected MAC (default {HOOD_MAC_PREFIX}:xx:xx:xx)")

    p = new("direct", cmd_direct, help="local protocol (AP 192.168.1.1)")
    p.add_argument(
        "action",
        choices=["probe", "status", "set", "info", "ssid", "cfg", "wifi", "service"],
    )
    p.add_argument("capability", nargs="*")
    p.add_argument("--base", help="full URL of the hood (default: autodetect)")
    p.add_argument("--insecure", action="store_true", help="accept self-signed certificates (https)")
    p.add_argument("--json", action="store_true", help="print the raw JSON")
    p.add_argument("--ssid", help="for 'wifi': home network name")
    p.add_argument("--wifi-password", dest="wifi_password", help="for 'wifi': network password")
    p.add_argument("--auth-type", default="WPA2", help="for 'wifi': authentication type")
    p.add_argument("--yes", action="store_true", help="confirm the dangerous operation")
    p.add_argument("--dry-run", action="store_true", help="show the request without sending it")
    p.add_argument("--command", help="for 'service': RESET, RTF, FACTORY_MODE, TEST")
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
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
