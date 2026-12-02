"""Servizi aggiuntivi (stesse funzioni dell'app non coperte dalle entità)."""

from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    SERVICE_RESET_FILTER,
    SERVICE_SET_AUTO_LIGHT_PAUSE,
    SERVICE_SAVE_SUPPORT_DATA,
    SERVICE_SET_CAPABILITY,
    SERVICE_SET_PRESET,
    SERVICE_SET_TIMER,
)
from .coordinator import ElicaCoordinator
from .support import async_notify_support_file, async_save_support_file, build_support_payload

_LOGGER = logging.getLogger(__name__)

ATTR_DEVICE = "device"
ATTR_CAPABILITIES = "capabilities"
ATTR_PRESET = "preset"
ATTR_MINUTES = "minutes"
ATTR_FILTER_ID = "filter_id"
ATTR_START = "start"
ATTR_END = "end"


def _find(hass: HomeAssistant, ref: str) -> ElicaCoordinator:
    needle = str(ref).strip().lower()
    candidates: list[ElicaCoordinator] = []
    for entry_data in hass.data.get(DOMAIN, {}).values():
        if not isinstance(entry_data, dict):
            continue
        for coordinator in (entry_data.get("coordinators") or {}).values():
            candidates.append(coordinator)
    for coordinator in candidates:
        state = coordinator.data
        values = {
            str(coordinator.device_id).lower(),
            str(state.cuid).lower() if state and state.cuid else "",
            str(state.name).lower() if state and state.name else "",
        }
        if needle in values:
            return coordinator
    raise vol.Invalid(f"device Elica '{ref}' non trovato")


async def async_register_services(hass: HomeAssistant) -> None:
    if hass.data.get(DOMAIN, {}).get("_services_registered"):
        return
    hass.data.setdefault(DOMAIN, {})["_services_registered"] = True

    async def handle_set_capability(call: ServiceCall) -> None:
        coordinator = _find(hass, call.data[ATTR_DEVICE])
        capabilities = {
            int(key): int(value) for key, value in (call.data[ATTR_CAPABILITIES] or {}).items()
        }
        await coordinator.async_send(capabilities)

    async def handle_set_preset(call: ServiceCall) -> None:
        coordinator = _find(hass, call.data[ATTR_DEVICE])
        if coordinator.api is None:
            raise vol.Invalid("i preset sono disponibili solo con il trasporto cloud")
        wanted = str(call.data[ATTR_PRESET])
        presets = await coordinator.async_load_presets()
        for preset in presets:
            if str(preset.get("name")).lower() == wanted.lower() or str(preset.get("id")) == wanted:
                await coordinator.api.start_preset(int(preset["id"]))
                await coordinator.async_request_refresh()
                return
        raise vol.Invalid(f"preset '{wanted}' non trovato")

    async def handle_set_timer(call: ServiceCall) -> None:
        coordinator = _find(hass, call.data[ATTR_DEVICE])
        minutes = int(call.data[ATTR_MINUTES])
        if coordinator.api is not None:
            device_id = coordinator.data.device_id if coordinator.data else coordinator.device_id
            await coordinator.api.set_fan_timeout(device_id, minutes)
            await coordinator.async_request_refresh()
            return
        await coordinator.async_send({68: minutes})

    async def handle_reset_filter(call: ServiceCall) -> None:
        coordinator = _find(hass, call.data[ATTR_DEVICE])
        if coordinator.api is None:
            raise vol.Invalid("il reset filtro richiede il cloud Elica")
        device_id = coordinator.data.device_id if coordinator.data else coordinator.device_id
        await coordinator.api.reset_filter(device_id, int(call.data[ATTR_FILTER_ID]))
        await coordinator.async_request_refresh()

    async def handle_auto_light_pause(call: ServiceCall) -> None:
        coordinator = _find(hass, call.data[ATTR_DEVICE])
        if coordinator.api is None:
            raise vol.Invalid("la pausa luce automatica richiede il cloud Elica")
        device_id = coordinator.data.device_id if coordinator.data else coordinator.device_id
        await coordinator.api.set_auto_light_pause(
            device_id, str(call.data[ATTR_START]), str(call.data[ATTR_END])
        )
        await coordinator.async_request_refresh()

    async def handle_save_support_data(call: ServiceCall) -> dict:
        entry_id = call.data.get(ATTR_DEVICE)
        files: list[str] = []
        count = 0
        for key, entry_data in hass.data.get(DOMAIN, {}).items():
            if not isinstance(entry_data, dict):
                continue
            if entry_id and entry_id not in (key, (entry_data.get("entry").title if entry_data.get("entry") else None)):
                continue
            coordinators = entry_data.get("coordinators") or {}
            if not coordinators:
                continue
            payload = build_support_payload(hass, entry_data["entry"], coordinators)
            path = await async_save_support_file(hass, payload)
            files.append(path)
            count += len(payload.get("device") or [])
            await async_notify_support_file(hass, path, len(payload.get("device") or []))
        if not files:
            raise vol.Invalid("nessun device Elica disponibile")
        return {"file": files[-1], "files": files, "devices": count}

    hass.services.async_register(
        DOMAIN,
        SERVICE_SAVE_SUPPORT_DATA,
        handle_save_support_data,
        schema=vol.Schema({vol.Optional(ATTR_DEVICE): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_CAPABILITY,
        handle_set_capability,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DEVICE): cv.string,
                vol.Required(ATTR_CAPABILITIES): dict,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_PRESET,
        handle_set_preset,
        schema=vol.Schema({vol.Required(ATTR_DEVICE): cv.string, vol.Required(ATTR_PRESET): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_TIMER,
        handle_set_timer,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DEVICE): cv.string,
                vol.Required(ATTR_MINUTES): vol.All(vol.Coerce(int), vol.Range(min=0, max=1440)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_FILTER,
        handle_reset_filter,
        schema=vol.Schema(
            {vol.Required(ATTR_DEVICE): cv.string, vol.Required(ATTR_FILTER_ID): vol.Coerce(int)}
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_AUTO_LIGHT_PAUSE,
        handle_auto_light_pause,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DEVICE): cv.string,
                vol.Required(ATTR_START): cv.string,
                vol.Required(ATTR_END): cv.string,
            }
        ),
    )
