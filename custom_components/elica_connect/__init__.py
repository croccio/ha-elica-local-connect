"""Integrazione Home Assistant per le cappe Elica Connect."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import ElicaApiError, ElicaCloudApi
from .const import (
    CONF_APP_UUID,
    CONF_DEVICES,
    CONF_DEVICE_ID,
    CONF_EMAIL,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_TRANSPORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PLATFORMS,
    TRANSPORT_CLOUD,
    TRANSPORT_DIRECT,
)
from .coordinator import ElicaCoordinator
from .direct import ElicaDirectApi
from .mqtt_client import ElicaMqttClient
from .services import async_register_services

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    await async_register_services(hass)

    session = async_get_clientsession(hass)
    transport = entry.data.get(CONF_TRANSPORT, TRANSPORT_CLOUD)
    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)

    data: dict[str, object] = {
        "coordinators": {},
        "api": None,
        "direct": None,
        "mqtt": None,
        "entry": entry,
    }

    coordinators: dict[str, ElicaCoordinator] = {}

    if transport == TRANSPORT_DIRECT:
        host = entry.data.get(CONF_HOST)
        direct = ElicaDirectApi(session, host)
        device_id = entry.data.get(CONF_DEVICE_ID) or f"direct_{host}"
        coordinator = ElicaCoordinator(
            hass,
            entry,
            device_id=device_id,
            transport=TRANSPORT_DIRECT,
            direct=direct,
            scan_interval=scan_interval,
        )
        await coordinator.async_config_entry_first_refresh()
        coordinators[device_id] = coordinator
        data["direct"] = direct
    else:
        email = entry.data[CONF_EMAIL]
        password = entry.data[CONF_PASSWORD]
        app_uuid = entry.data.get(CONF_APP_UUID)
        api = ElicaCloudApi(session, email, password, app_uuid)
        try:
            await api.async_ensure_token()
        except ElicaApiError as err:
            _LOGGER.error("login Elica fallito: %s", err)
            return False

        try:
            devices = {str(dev.get("id")): dev for dev in await api.get_devices()}
        except ElicaApiError as err:
            _LOGGER.error("lettura device fallita: %s", err)
            return False

        selected = entry.data.get(CONF_DEVICES) or list(devices)
        for device_id in selected:
            device = devices.get(str(device_id))
            if device is None:
                _LOGGER.warning("device %s non presente nell'account, salto", device_id)
                continue
            coordinator = ElicaCoordinator(
                hass,
                entry,
                device_id=str(device_id),
                transport=TRANSPORT_CLOUD,
                api=api,
                scan_interval=scan_interval,
            )
            await coordinator.async_config_entry_first_refresh()
            coordinators[str(device_id)] = coordinator

        if not coordinators:
            _LOGGER.error("nessun device utilizzabile per questo account")
            return False

        mqtt: ElicaMqttClient | None = None
        if api.mqtt_username and api.mqtt_password:

            def _on_message(topic: str, connected: bool | None, model: dict[int, int]) -> None:
                for coordinator in coordinators.values():
                    coordinator.handle_mqtt(topic, connected, model)

            mqtt = ElicaMqttClient(
                hass,
                api.mqtt_username,
                api.mqtt_password,
                _on_message,
                client_id=f"elica-{api.mqtt_username}",
            )
            await mqtt.async_connect()
            for coordinator in coordinators.values():
                if coordinator.data and coordinator.data.cuid:
                    await mqtt.async_subscribe(coordinator.data.cuid)
                coordinator.mqtt_client = mqtt
            data["mqtt"] = mqtt

        data["api"] = api

    data["coordinators"] = coordinators
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = data

    for coordinator in coordinators.values():
        _async_check_data_model(hass, coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


def _async_check_data_model(hass: HomeAssistant, coordinator: ElicaCoordinator) -> None:
    """Segnala in "Riparazioni" quando lo schema del device è dedotto o incompleto.

    Serve a dire all'utente come recuperare il dato mancante (i codici REFID
    reali della cappa) invece di lasciarlo con entità silenziosamente mancanti.
    """
    from homeassistant.helpers import issue_registry as ir

    state = coordinator.data
    if state is None:
        return

    issue_id = f"data_model_{state.cuid or coordinator.device_id}"
    if not (state.schema_inferred or state.unknown_capabilities):
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return

    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="data_model_dedotto",
        translation_placeholders={
            "device": state.name,
            "cuid": state.cuid or "-",
            "prf": state.prf or "-",
            "modello": state.schema.description or "sconosciuto",
            "codici": ", ".join(str(code) for code in state.unknown_capabilities) or "nessuno",
            "comando": "python3 tools/elica_cli.py direct status --json",
        },
    )


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    mqtt = data.get("mqtt")
    if mqtt is not None:
        await mqtt.async_disconnect()

    from homeassistant.helpers import issue_registry as ir

    for coordinator in (data.get("coordinators") or {}).values():
        state = coordinator.data
        if state is not None:
            ir.async_delete_issue(hass, DOMAIN, f"data_model_{state.cuid or coordinator.device_id}")
        await coordinator.async_shutdown()

    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
