"""Client HTTP per il cloud Elica (cloudprod.elica.com).

Endpoint ricavati dalla decompilazione dell'app 3.2.0:
vedi ``docs/endpoints.md``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

from .const import API_BASE, BASIC_AUTH

_LOGGER = logging.getLogger(__name__)

TIMEOUT = 25


class ElicaApiError(Exception):
    """Errore generico dell'API Elica."""


class ElicaAuthError(ElicaApiError):
    """Credenziali non valide o sessione scaduta."""


class ElicaCloudApi:
    """Client del cloud Elica (REST + credenziali MQTT)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        app_uuid: str,
        *,
        base_url: str = API_BASE,
    ) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._app_uuid = app_uuid
        self._base_url = base_url.rstrip("/")
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.expires_at: float = 0.0
        self.mqtt_username: str | None = None
        self.mqtt_password: str | None = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ auth
    async def login(self) -> None:
        form = {
            "scope": "default",
            "grant_type": "password",
            "username": self._email,
            "password": self._password,
            "app_uuid": self._app_uuid,
        }
        data = await self._post_form(f"{self._base_url}/eiot-api/v1/oauth/token", form)
        self._apply_token(data)

    async def refresh(self) -> None:
        if not self.refresh_token:
            await self.login()
            return
        form = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "app_uuid": self._app_uuid,
        }
        data = await self._post_form(f"{self._base_url}/eiot-api/v1/oauth/token", form)
        self._apply_token(data)

    def _apply_token(self, data: dict[str, Any]) -> None:
        if not isinstance(data, dict) or not data.get("access_token"):
            raise ElicaAuthError(f"risposta di login inattesa: {data!r}")
        self.access_token = data["access_token"]
        self.refresh_token = data.get("refresh_token") or self.refresh_token
        self.expires_at = time.time() + float(data.get("expires_in") or 3600)
        self.mqtt_username = data.get("mqtt_usr") or self.mqtt_username
        self.mqtt_password = data.get("mqtt_psw") or self.mqtt_password

    async def async_ensure_token(self) -> None:
        async with self._lock:
            if not self.access_token:
                await self.login()
            elif self.expires_at - 120 < time.time():
                try:
                    await self.refresh()
                except ElicaAuthError:
                    raise
                except ElicaApiError:
                    _LOGGER.debug("refresh token fallito, nuovo login")
                    await self.login()

    # --------------------------------------------------------------- request
    async def _post_form(self, url: str, form: dict[str, str]) -> Any:
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "Authorization": BASIC_AUTH,
        }
        try:
            async with self._session.post(
                url, data=form, headers=headers, timeout=aiohttp.ClientTimeout(total=TIMEOUT)
            ) as resp:
                raw = await resp.text()
                if resp.status in (400, 401, 403):
                    raise ElicaAuthError(f"autenticazione rifiutata ({resp.status}): {raw[:300]}")
                if resp.status >= 400:
                    raise ElicaApiError(f"HTTP {resp.status} su {url}: {raw[:300]}")
                return _unwrap(raw)
        except aiohttp.ClientError as err:
            raise ElicaApiError(f"connessione al cloud Elica fallita: {err}") from err

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        await self.async_ensure_token()
        url = path if path.startswith("http") else f"{self._base_url}{path}"
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self.access_token}"}
        if "json" in kwargs:
            headers["Content-Type"] = "application/json"
        for attempt in range(2):
            try:
                async with self._session.request(
                    method,
                    url,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=TIMEOUT),
                    **kwargs,
                ) as resp:
                    raw = await resp.text()
                    if resp.status == 401 and attempt == 0:
                        _LOGGER.debug("token scaduto, provo il refresh")
                        await self.refresh()
                        headers["Authorization"] = f"Bearer {self.access_token}"
                        continue
                    if resp.status in (401, 403):
                        raise ElicaAuthError(f"non autorizzato ({resp.status}) su {path}")
                    if resp.status >= 400:
                        raise ElicaApiError(f"HTTP {resp.status} su {method} {path}: {raw[:300]}")
                    return _unwrap(raw)
            except aiohttp.ClientError as err:
                raise ElicaApiError(f"errore di rete su {path}: {err}") from err
        raise ElicaAuthError(f"autenticazione non riuscita su {path}")

    # --------------------------------------------------------------- devices
    async def get_devices(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/eiot-api/v1/devices") or []

    async def get_device(self, device_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/eiot-api/v1/devices/{device_id}") or {}

    async def get_device_by_cuid(self, cuid: str) -> dict[str, Any]:
        return await self._request("GET", f"/eiot-api/v1/devices/bycuid/{cuid}") or {}

    async def rename_device(self, device_id: str, nickname: str) -> dict[str, Any]:
        return await self._request(
            "PUT", f"/eiot-api/v1/devices/{device_id}", json={"nickname": nickname}
        )

    async def send_capabilities(
        self, device_id: str, device_type: str, capabilities: dict[int, int], *, wait: bool = False
    ) -> dict[str, Any]:
        payload = {
            "async": not wait,
            "capabilities": {str(key): int(value) for key, value in capabilities.items()},
            "name": "capabilities",
            "type": device_type or "Hood",
            "timeout": 30000,
        }
        return (
            await self._request("POST", f"/eiot-api/v1/devices/{device_id}/commands", json=payload)
            or {}
        )

    async def set_fan_timeout(self, device_id: str, minutes: int) -> None:
        await self._request(
            "POST",
            f"/eiot-api/v1/devices/{device_id}/fanTimeout",
            params={"timeout": int(minutes)},
        )

    async def set_auto_light_pause(self, device_id: str, start: str, end: str) -> None:
        await self._request(
            "POST",
            f"/eiot-api/v1/devices/{device_id}/setAutoLightPauseInterval",
            params={"start": start, "end": end},
        )

    async def set_snap_timer(self, device_id: str, start: str, end: str) -> None:
        await self._request(
            "POST",
            f"/eiot-api/v1/devices/{device_id}/setSnapTimer",
            params={"start": start, "end": end},
        )

    async def set_temperature_unit(self, device_id: str, unit: str) -> None:
        await self._request(
            "POST", f"/eiot-api/v1/devices/{device_id}/setTemperatureUnit", params={"unit": unit}
        )

    # --------------------------------------------------------------- filters
    async def get_filters(self, device_id: str) -> list[dict[str, Any]]:
        data = await self._request("GET", f"/eiot-api/v1/devices/{device_id}/filters") or {}
        if isinstance(data, dict):
            return data.get("filters") or data.get("installedFilters") or []
        return data or []

    async def get_installed_filters(self, device_id: str) -> list[dict[str, Any]]:
        return await self._request("GET", f"/eiot-api/v1/devices/{device_id}/installedFilters") or []

    async def reset_filter(self, device_id: str, filter_id: int) -> None:
        await self._request(
            "POST",
            f"/eiot-api/v1/devices/{device_id}/resetFilter",
            params={"filterId": int(filter_id)},
        )

    async def update_filter_settings(
        self,
        device_id: str,
        filter_id: int,
        saturation_alert: bool,
        threshold: int | None,
    ) -> None:
        params: dict[str, Any] = {
            "filterID": int(filter_id),
            "saturationAlert": "true" if saturation_alert else "false",
        }
        if threshold is not None:
            params["efficiencyAlertPercentage"] = int(threshold)
        await self._request(
            "POST",
            f"/eiot-api/v1/devices/{device_id}/editSaturationAlertSettings",
            params=params,
        )

    # --------------------------------------------------------------- presets
    async def get_presets(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/eiot-api/v1/presets") or []

    async def add_preset(self, preset: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/eiot-api/v1/presets", json=preset) or {}

    async def delete_preset(self, preset_id: int) -> None:
        await self._request("DELETE", "/eiot-api/v1/presets", params={"id": int(preset_id)})

    async def start_preset(self, preset_id: int) -> None:
        await self._request("POST", "/eiot-api/v1/presets/start", params={"id": int(preset_id)})

    # ---------------------------------------------------------------- groups
    async def get_groups(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/eiot-api/v1/groups") or []

    async def group_commands(
        self, group_id: str, device_type: str, capabilities: dict[int, int]
    ) -> list[dict[str, Any]]:
        payload = {
            "async": True,
            "capabilities": {str(key): int(value) for key, value in capabilities.items()},
            "name": "capabilities",
            "type": device_type or "Hood",
            "timeout": 30000,
        }
        return (
            await self._request(
                "POST", f"/eiot-api/v1/groups/{group_id}/commands", json=payload
            )
            or []
        )

    # ------------------------------------------------------------------- me
    async def get_me(self) -> dict[str, Any]:
        return await self._request("GET", "/eiot-api/v1/me") or {}


def _unwrap(raw: str) -> Any:
    import json

    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    if isinstance(data, dict):
        if "body" in data:
            return data["body"]
        if "errorBody" in data:
            error = data["errorBody"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            code = error.get("status") if isinstance(error, dict) else None
            if code in (401, 403):
                raise ElicaAuthError(message or "unauthorized")
            raise ElicaApiError(message or f"errore API: {error}")
    return data
