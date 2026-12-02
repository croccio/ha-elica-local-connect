"""Coordinator for a single Elica device."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ElicaApiError, ElicaAuthError, ElicaCloudApi
from .const import (
    ATTR_FAN_MODE,
    ATTR_FAN_SPEED,
    ATTR_LIGHT_INTENSITY,
    ATTR_SNAP_FAN_SPEED,
    ATTR_SNAP_LED_BRIGHTNESS,
    ATTR_SNAP_LED_ON,
    DATA_MODELS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    TRANSPORT_DIRECT,
)
from .datamodel import DataModel, guess, load, load_extended
from .direct import ElicaDirectApi, ElicaDirectError, parse_status_payload
from .mqtt_client import parse_payload

_LOGGER = logging.getLogger(__name__)


@dataclass
class ElicaDeviceState:
    """Consolidated state for one device."""

    device_id: str
    cuid: str
    name: str
    type: str
    prf: str | None
    data_model_idx: int
    model: dict[int, int] = field(default_factory=dict)
    connected: bool = False
    filters: list[dict[str, Any]] = field(default_factory=list)
    presets: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    mqtt_connected: bool | None = None
    schema_inferred: bool = False

    @property
    def unknown_capabilities(self) -> tuple[int, ...]:
        """Codes the hood exposes but the data model does not declare."""
        return tuple(sorted(code for code in self.model if not self.base_schema.has(code)))

    @property
    def schema(self) -> DataModel:
        """Device schema, extended with the codes actually observed."""
        return load_extended(self.data_model_idx, self.model)

    @property
    def base_schema(self) -> DataModel:
        """Official data model schema, without extensions."""
        return load(self.data_model_idx)

    def get(self, code: int, default: int | None = None) -> int | None:
        value = self.model.get(code)
        return default if value is None else value

    @property
    def max_fan_speed(self) -> int:
        return self.schema.max_fan_speed

    def fan_code(self) -> int:
        return ATTR_SNAP_FAN_SPEED if self.schema.is_snap else ATTR_FAN_SPEED

    def light_code(self) -> int:
        return ATTR_SNAP_LED_BRIGHTNESS if self.schema.is_snap else ATTR_LIGHT_INTENSITY

    def fan_speed(self) -> int:
        return int(self.get(self.fan_code(), 0) or 0)

    def light_brightness(self) -> int:
        if self.schema.is_snap:
            on = self.get(ATTR_SNAP_LED_ON, 0) or 0
            if not on:
                return 0
            raw = self.get(ATTR_SNAP_LED_BRIGHTNESS, 0) or 0
            return int(round(raw / 15 * 100))
        return int(self.get(ATTR_LIGHT_INTENSITY, 0) or 0)

    def is_fan_on(self) -> bool:
        if self.schema.is_snap:
            return self.get(ATTR_FAN_MODE, 0) != 0 and self.fan_speed() > 0
        mode = self.get(ATTR_FAN_MODE, 0) or 0
        if mode == 0:
            return self.fan_speed() > 0
        return self.fan_speed() > 0 or mode in (4, 8, 20, 24, 37, 52)


class ElicaCoordinator(DataUpdateCoordinator[ElicaDeviceState]):
    """Coordinator merging REST (or Direct) and MQTT state."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        *,
        device_id: str,
        transport: str,
        api: ElicaCloudApi | None = None,
        direct: ElicaDirectApi | None = None,
        scan_interval: int = DEFAULT_SCAN_INTERVAL,
    ) -> None:
        self.entry = entry
        self.device_id = device_id
        self.transport = transport
        self.api = api
        self.direct = direct
        self.mqtt_client: Any = None
        self.schema: DataModel = load(16 if device_id.startswith("snap") else 8)
        # Values sent recently. A cloud REST read can lag behind a command for a
        # few seconds, so keep these values until the backend confirms them.
        self._pending: dict[int, tuple[int, float]] = {}
        self._refresh_task: asyncio.Task | None = None
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{device_id}",
            update_interval=timedelta(seconds=scan_interval),
        )

    # --------------------------------------------------------------- update
    async def _async_update_data(self) -> ElicaDeviceState:
        if self.transport == TRANSPORT_DIRECT and self.direct is not None:
            return await self._update_direct()
        return await self._update_cloud()

    async def _update_cloud(self) -> ElicaDeviceState:
        assert self.api is not None
        try:
            device = await self.api.get_device(self.device_id)
        except ElicaAuthError as err:
            raise UpdateFailed(f"authentication: {err}") from err
        except ElicaApiError as err:
            raise UpdateFailed(str(err)) from err

        if not device:
            raise UpdateFailed("the cloud did not return the device")

        previous = self.data
        model: dict[int, int] = {}
        for key, value in (device.get("dataModel") or {}).items():
            try:
                model[int(key)] = int(value)
            except (TypeError, ValueError):
                continue
        if previous is not None and previous.mqtt_connected is not None and not model:
            model = dict(previous.model)
        self._apply_pending(model)

        filters = device.get("filters") or (previous.filters if previous else [])
        presets = previous.presets if previous else []

        declared = device.get("dataModelIdx")
        inferred = False
        if declared and int(declared) in DATA_MODELS:
            data_model_idx = int(declared)
        else:
            data_model_idx, _score = guess(model)
            inferred = True
            _LOGGER.debug(
                "dataModelIdx missing or unknown (%s): inferred %s from codes %s",
                declared,
                data_model_idx,
                sorted(model),
            )

        state = ElicaDeviceState(
            device_id=str(device.get("id") or self.device_id),
            cuid=str(device.get("cuid") or (previous.cuid if previous else "")),
            name=str(device.get("name") or (previous.name if previous else "Hood")),
            type=str(device.get("type") or "Hood"),
            prf=device.get("prf"),
            data_model_idx=int(data_model_idx),
            model=model,
            connected=bool(device.get("connected")),
            filters=filters,
            presets=presets,
            raw=device,
            mqtt_connected=previous.mqtt_connected if previous else None,
            schema_inferred=inferred,
        )
        self.schema = state.schema
        return state

    async def _update_direct(self) -> ElicaDeviceState:
        assert self.direct is not None
        try:
            status = await self.direct.get_status()
        except ElicaDirectError as err:
            raise UpdateFailed(str(err)) from err

        model = parse_status_payload(status)
        previous = self.data
        if not model and previous is not None:
            model = dict(previous.model)
        self._apply_pending(model)

        info: dict[str, Any] = {}
        try:
            info = await self.direct.get_device_info()
        except ElicaDirectError:
            info = {}

        payload = info.get("payload") if isinstance(info.get("payload"), dict) else info
        cuid = str(
            status.get("cuid")
            or payload.get("cuid")
            or (previous.cuid if previous else "")
            or self.device_id
        )
        declared = payload.get("dataModelIdx")
        if isinstance(declared, (int, str)) and str(declared).isdigit() and int(declared) in DATA_MODELS:
            data_model_idx = int(declared)
            inferred = False
        else:
            data_model_idx, score = guess(model)
            inferred = True
            _LOGGER.debug(
                "Direct Wi-Fi: data model inferred %s (score %.2f) from codes %s",
                data_model_idx,
                score,
                sorted(model),
            )
        state = ElicaDeviceState(
            device_id=self.device_id,
            cuid=cuid,
            name=str(payload.get("name") or (previous.name if previous else "Hood")),
            type=str(payload.get("type") or "Hood"),
            prf=payload.get("prf") or (previous.prf if previous else None),
            data_model_idx=data_model_idx,
            model=model,
            connected=True,
            filters=previous.filters if previous else [],
            presets=previous.presets if previous else [],
            raw={**payload, **status},
            mqtt_connected=None,
            schema_inferred=inferred,
        )
        self.schema = state.schema
        return state

    # ------------------------------------------------------------------ mqtt
    def handle_mqtt(self, topic: str, connected: bool | None, model: dict[int, int]) -> None:
        """Called by the MQTT client when an update arrives."""
        if not self.data:
            return
        if self.data.cuid and self.data.cuid not in topic:
            return
        merged = dict(self.data.model)
        merged.update(model)
        self._apply_pending(merged)
        state = ElicaDeviceState(
            device_id=self.data.device_id,
            cuid=self.data.cuid,
            name=self.data.name,
            type=self.data.type,
            prf=self.data.prf,
            data_model_idx=self.data.data_model_idx,
            model=merged,
            connected=self.data.connected if connected is None else connected,
            filters=self.data.filters,
            presets=self.data.presets,
            raw=self.data.raw,
            mqtt_connected=connected if connected is not None else self.data.mqtt_connected,
            schema_inferred=self.data.schema_inferred,
        )
        self.async_set_updated_data(state)

    # -------------------------------------------------------------- sending
    async def async_send(self, capabilities: dict[int, int], *, optimistic: bool = True) -> None:
        """Send capabilities and update local state immediately (optimistic)."""
        if not capabilities:
            return
        if self.data and optimistic:
            merged = dict(self.data.model)
            merged.update({int(k): int(v) for k, v in capabilities.items()})
            self.async_set_updated_data(
                ElicaDeviceState(
                    device_id=self.data.device_id,
                    cuid=self.data.cuid,
                    name=self.data.name,
                    type=self.data.type,
                    prf=self.data.prf,
                    data_model_idx=self.data.data_model_idx,
                    model=merged,
                    connected=self.data.connected,
                    filters=self.data.filters,
                    presets=self.data.presets,
                    raw=self.data.raw,
                    mqtt_connected=self.data.mqtt_connected,
                    schema_inferred=self.data.schema_inferred,
                )
            )

        for code, value in capabilities.items():
            self._pending[int(code)] = (int(value), time.monotonic() + 15)

        try:
            if self.transport == TRANSPORT_DIRECT and self.direct is not None:
                await self.direct.send_capabilities(capabilities)
            elif self.api is not None:
                await self.api.send_capabilities(
                    self.data.device_id if self.data else self.device_id,
                    self.data.type if self.data else "Hood",
                    capabilities,
                )
        except (ElicaApiError, ElicaDirectError) as err:
            for code in capabilities:
                self._pending.pop(int(code), None)
            raise UpdateFailed(str(err)) from err

        # Do not refresh immediately: the REST API often still returns the
        # previous state for a few seconds. MQTT will push the new state; this
        # delayed read is a fallback for Direct mode and missed MQTT messages.
        if self._refresh_task is not None:
            self._refresh_task.cancel()
        self._refresh_task = self.hass.async_create_task(self._async_refresh_after_command())

    def _apply_pending(self, model: dict[int, int]) -> None:
        """Keep recently sent values until the backend reports them."""
        now = time.monotonic()
        for code, (value, deadline) in list(self._pending.items()):
            if now >= deadline:
                self._pending.pop(code, None)
            elif model.get(code) == value:
                self._pending.pop(code, None)
            else:
                model[code] = value

    async def _async_refresh_after_command(self) -> None:
        await asyncio.sleep(6)
        await self.async_request_refresh()

    async def async_load_presets(self) -> list[dict[str, Any]]:
        if self.api is None:
            return []
        try:
            presets = await self.api.get_presets()
        except ElicaApiError as err:
            _LOGGER.debug("presets unavailable: %s", err)
            return (self.data.presets if self.data else []) or []
        if self.data:
            filtered = [
                preset
                for preset in presets
                if str(preset.get("device") or "") in ("", str(self.data.device_id))
            ]
            self.data.presets = filtered or presets
            return self.data.presets
        return presets


def interpret_mqtt(payload: str) -> tuple[bool | None, dict[int, int]]:
    return parse_payload(payload)
