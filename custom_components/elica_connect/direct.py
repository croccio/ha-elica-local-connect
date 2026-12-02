"""Local "Direct Wi-Fi" transport: HTTP to the hood AP (192.168.1.1).

Protocol reconstructed from ``BaseDirectWifiRepository`` / ``DirectConnectionConstants``:
JSON POST to ``/direct_ctrl_parameters`` with CMD/PAYLOAD/AUTH_PWD.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from .const import (
    DIRECT_CTRL,
    DIRECT_HOST,
    DIRECT_INFO,
    DIRECT_LEVEL_PASSWORD,
    DIRECT_NETWORK,
    DIRECT_SCHEME,
    DIRECT_SSID_LIST,
    DIRECT_USER_PASSWORD,
    MQTT_HOST,
    MQTT_PORT,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = 10


class ElicaDirectError(Exception):
    """Local protocol error."""


class ElicaDirectApi:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str = DIRECT_HOST,
        *,
        scheme: str = DIRECT_SCHEME,
        password: str = DIRECT_USER_PASSWORD,
    ) -> None:
        self._session = session
        self._host = host
        self._scheme = scheme
        self._password = password
        self._base = f"{scheme}://{host}"
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        return self._base

    async def _post(self, endpoint: str, body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base}{endpoint}"
        async with self._lock:
            try:
                async with self._session.post(
                    url, json=body, timeout=aiohttp.ClientTimeout(total=TIMEOUT)
                ) as resp:
                    raw = await resp.text()
                    if resp.status >= 400:
                        raise ElicaDirectError(f"HTTP {resp.status} on {endpoint}: {raw[:200]}")
            except aiohttp.ClientError as err:
                raise ElicaDirectError(f"hood unreachable at {url}: {err}") from err
            except asyncio.TimeoutError as err:
                raise ElicaDirectError(f"timeout on {url}") from err
        try:
            import json

            return json.loads(raw)
        except ValueError as err:
            raise ElicaDirectError(f"non-JSON response from {endpoint}: {raw[:200]}") from err

    async def get_status(self) -> dict[str, Any]:
        payload = await self._post(
            DIRECT_CTRL,
            {"CMD": "GET_STATUS", "PAYLOAD": "ALL", "AUTH_PWD": self._password},
        )
        _check_result(payload)
        return payload

    async def send_capabilities(self, capabilities: dict[int, int]) -> dict[str, Any]:
        payload = [{"REFID": int(key), "VALUE": int(value)} for key, value in capabilities.items()]
        response = await self._post(
            DIRECT_CTRL,
            {"CMD": "SET_COMMAND", "PAYLOAD": payload, "AUTH_PWD": self._password},
        )
        _check_result(response)
        return response

    async def get_device_info(self) -> dict[str, Any]:
        try:
            return await self._get(DIRECT_INFO)
        except ElicaDirectError:
            return await self._post(DIRECT_INFO, {})

    async def scan_ssids(self) -> list[dict[str, Any]]:
        """Wi-Fi networks seen by the hood (GET /ssid_list)."""
        payload = await self._get(DIRECT_SSID_LIST)
        return parse_ssids(payload)

    async def wifi_status(self) -> str | None:
        """Current Wi-Fi state (e.g. CONNECTED, CLOUD_CONNECTED, SOFTAP)."""
        info = await self.get_device_info()
        payload = info.get("payload") if isinstance(info.get("payload"), dict) else info
        status = (payload or {}).get("wifiStatus") or (payload or {}).get("WIFI_STATUS")
        return str(status) if status else None

    async def configure_network(
        self,
        ssid: str,
        password: str,
        auth: str = "WPA2",
        server_url: str = MQTT_HOST,
        server_port: int = MQTT_PORT,
    ) -> dict[str, Any]:
        """Send the home network credentials to the hood (POST /ntwk_parameters)."""
        body = build_network_payload(ssid, password, auth, server_url, server_port)
        response = await self._post(DIRECT_NETWORK, body)
        _check_result(response)
        return response

    async def _get(self, endpoint: str) -> dict[str, Any]:
        url = f"{self._base}{endpoint}"
        async with self._lock:
            try:
                async with self._session.get(
                    url, timeout=aiohttp.ClientTimeout(total=TIMEOUT),
                    headers={"Accept": "application/json"},
                ) as resp:
                    raw = await resp.text()
                    if resp.status >= 400:
                        raise ElicaDirectError(f"HTTP {resp.status} on {endpoint}: {raw[:200]}")
            except aiohttp.ClientError as err:
                raise ElicaDirectError(f"hood unreachable at {url}: {err}") from err
            except asyncio.TimeoutError as err:
                raise ElicaDirectError(f"timeout on {url}") from err
        try:
            import json

            return json.loads(raw)
        except ValueError as err:
            raise ElicaDirectError(f"non-JSON response from {endpoint}: {raw[:200]}") from err

    async def get_config(self) -> dict[str, Any]:
        return await self._post(
            "/direct_cfg_parameters",
            {"CMD": "GET_CFG", "PAYLOAD": "", "AUTH_PWD": self._password},
        )

    async def scan_ssids(self) -> dict[str, Any]:
        return await self._post("/ssid_list", {"CMD": "GET_SSID", "AUTH_PWD": self._password})


def _check_result(response: Any) -> None:
    """The hood always answers 200: the real result is in RESULT/ERROR."""
    if not isinstance(response, dict):
        return
    result = str(response.get("RESULT") or response.get("result") or "").upper()
    if result == "KO":
        error = response.get("ERROR") or response.get("error") or "?"
        reason = response.get("ERROR_REASON") or response.get("error_reason") or "?"
        raise ElicaDirectError(f"hood: {error} / {reason}")


def ap_credentials(cuid: str) -> tuple[str, str]:
    """Hood access point SSID and password, computed as the app does.

    SSID = "ELICA_" + first 4 characters of the CUID
    password = rest of the CUID
    """
    value = (cuid or "").strip().upper()
    if len(value) < 6:
        raise ElicaDirectError("CUID too short: at least 6 characters are required")
    return f"ELICA_{value[:4]}", value[4:]


def ap_join_command(cuid: str, interface: str = "wlan0") -> str:
    """`ha` command to connect Home Assistant OS to the hood AP."""
    ssid, password = ap_credentials(cuid)
    return f'ha network update {interface} --wifi-ssid "{ssid}" --wifi-psk "{password}"'


def parse_ssids(payload: Any) -> list[dict[str, Any]]:
    """Normalise the /ssid_list response into a list of networks."""
    networks = []
    raw = payload.get("SSID_LIST") if isinstance(payload, dict) else payload
    if isinstance(raw, str):
        import json

        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = item.get("SSID_NAME") or item.get("ssidName") or item.get("ssid")
        if not name:
            continue
        networks.append(
            {
                "name": str(name),
                "auth": str(item.get("SSID_AUTH") or item.get("auth") or "WPA2"),
                "rssi": item.get("SSID_RSSI") or item.get("rssi"),
            }
        )
    networks.sort(key=lambda net: (net["rssi"] is None, -(net["rssi"] or 0)))
    return networks


def build_network_payload(
    ssid: str,
    password: str,
    auth: str = "WPA2",
    server_url: str = MQTT_HOST,
    server_port: int = MQTT_PORT,
    password_field: str = DIRECT_USER_PASSWORD,
) -> dict[str, Any]:
    """Body for /ntwk_parameters, identical to the app."""
    return {
        "SSID": ssid,
        "AUTH": auth or "WPA2",
        "PWD": password or "",
        "ServerIP": "0.0.0.0",
        "ServerURL": server_url,
        "ServerPort": str(server_port),
        "AUTH_PWD": password_field,
    }


def parse_status_payload(raw: dict[str, Any]) -> dict[int, int]:
    """Convert {"PAYLOAD":[{"REFID":110,"VALUE":2}]} to {110: 2}."""
    result: dict[int, int] = {}
    items = raw.get("PAYLOAD")
    if items is None:
        items = raw.get("payload")
    if isinstance(items, str):
        import json

        try:
            items = json.loads(items)
        except ValueError:
            items = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        try:
            result[int(item["REFID"])] = int(item["VALUE"])
        except (KeyError, TypeError, ValueError):
            continue
    return result
