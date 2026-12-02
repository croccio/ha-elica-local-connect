"""Downloadable diagnostics (without credentials or serial numbers)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import ElicaApiError
from .const import (
    CONF_APP_UUID,
    CONF_EMAIL,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_TRANSPORT,
    DIRECT_HOST,
    DOMAIN,
    TRANSPORT_DIRECT,
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    entry_data = {
        key: value
        for key, value in entry.data.items()
        if key not in (CONF_PASSWORD, CONF_EMAIL, CONF_APP_UUID)
    }
    entry_data[CONF_TRANSPORT] = entry.data.get(CONF_TRANSPORT)

    devices: list[dict[str, Any]] = []
    for coordinator in (data.get("coordinators") or {}).values():
        state = coordinator.data
        if state is None:
            devices.append({"device_id": coordinator.device_id, "state": "unavailable"})
            continue
        devices.append(
            {
                "device_id": state.device_id,
                "name": state.name,
                "type": state.type,
                "prf": state.prf,
                "data_model_idx": state.data_model_idx,
                "data_model": state.schema.description,
                "connected": state.connected,
                "mqtt_connected": state.mqtt_connected,
                "transport": coordinator.transport,
                "capabilities": {str(k): v for k, v in sorted(state.model.items())},
                "capability_names": {
                    str(code): (spec.name if spec else "unknown")
                    for code, spec in ((code, state.schema.get(code)) for code in sorted(state.model))
                },
                "filters": [
                    {
                        "id": flt.get("id"),
                        "type": flt.get("type"),
                        "status": flt.get("status"),
                        "efficiency": flt.get("efficiency"),
                    }
                    for flt in state.filters
                ],
                "presets": [preset.get("name") for preset in state.presets],
            }
        )

    api = data.get("api")
    account: dict[str, Any] = {}
    if api is not None:
        try:
            me = await api.get_me()
            account = {"email": _mask(me.get("email")), "country": me.get("country")}
        except ElicaApiError as err:
            account = {"error": str(err)}

    mqtt = data.get("mqtt")
    return {
        "entry": entry_data,
        "options": dict(entry.options),
        "account": account,
        "mqtt_connected": bool(mqtt.connected) if mqtt else None,
        "devices": devices,
        "data_model_recovery": _data_model_recovery(hass, entry, data),
    }


def _data_model_recovery(hass: HomeAssistant, entry: ConfigEntry, data: dict[str, Any]) -> dict[str, Any]:
    """How to recover the data model when it is inferred or incomplete.

    The Direct transport does not declare ``dataModelIdx``: if the schema does
    not cover every hood code, these are the exact commands to extract the real
    data and have it added to the integration.
    """
    host = entry.data.get(CONF_HOST) or DIRECT_HOST
    transport = entry.data.get(CONF_TRANSPORT)
    if transport == TRANSPORT_DIRECT:
        base = f"http://{host}"
    else:
        base = None

    inferred: list[dict[str, Any]] = []
    for coordinator in (data.get("coordinators") or {}).values():
        state = coordinator.data
        if state is None:
            continue
        if state.schema_inferred or state.unknown_capabilities:
            inferred.append(
                {
                    "device": state.name,
                    "cuid": state.cuid,
                    "inferred_schema": state.schema.description,
                    "unmapped_codes": list(state.unknown_capabilities),
                }
            )

    commands = []
    if base:
        commands.append(f"python3 tools/elica_cli.py direct status --json --base {base}")
        commands.append(f"python3 tools/elica_cli.py direct info --base {base}")
    commands.append("python3 tools/elica_cli.py export")

    return {
        "required": bool(inferred),
        "details": inferred,
        "commands": commands,
        "where_to_find_them": (
            "the same commands are in the repository, tools/ folder; "
            "the JSON contains only numeric codes (REFID/VALUE), no credentials"
        ),
    }


def _mask(value: str | None) -> str | None:
    if not value or "@" not in value:
        return None
    name, _, domain = value.partition("@")
    return f"{name[:2]}***@{domain}"
