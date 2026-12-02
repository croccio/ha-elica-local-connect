"""Config flow: account cloud Elica oppure connessione diretta all'AP della cappa."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import asyncio

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ElicaApiError, ElicaAuthError, ElicaCloudApi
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
    DIRECT_HOST,
    DOMAIN,
    MIN_SCAN_INTERVAL,
    NAME,
    TRANSPORT_CLOUD,
    TRANSPORT_DIRECT,
)
from .datamodel import guess, load
from .direct import (
    ElicaDirectApi,
    ElicaDirectError,
    ap_credentials,
    ap_join_command,
    parse_status_payload,
)

_LOGGER = logging.getLogger(__name__)


class ElicaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._email: str | None = None
        self._password: str | None = None
        self._app_uuid: str | None = None
        self._devices: list[dict[str, Any]] = []
        self._direct_host: str | None = None
        self._direct: dict[str, Any] = {}
        self._ap_credentials: dict[str, str] | None = None
        self._ap_confirmed: bool = False
        self._wifi_result: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return self.async_show_menu(
            step_id="user",
            menu_options=["cloud", "direct"],
            description_placeholders={"name": NAME},
        )

    # ------------------------------------------------------------------ cloud
    async def async_step_cloud(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            app_uuid = user_input.get(CONF_APP_UUID) or uuid.uuid4().hex[:16]
            api = ElicaCloudApi(async_get_clientsession(self.hass), email, password, app_uuid)
            try:
                await api.login()
                devices = await api.get_devices()
            except ElicaAuthError:
                errors["base"] = "invalid_auth"
            except ElicaApiError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("errore imprevisto nel login Elica")
                errors["base"] = "unknown"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    self._email = email
                    self._password = password
                    self._app_uuid = app_uuid
                    self._devices = devices
                    return await self.async_step_cloud_devices()

        return self.async_show_form(
            step_id="cloud",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): str,
                    vol.Required(CONF_PASSWORD): str,
                    vol.Optional(CONF_APP_UUID): str,
                }
            ),
            errors=errors,
        )

    async def async_step_cloud_devices(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        options = {
            str(device.get("id")): f"{device.get('name')} ({device.get('prf') or device.get('type')})"
            for device in self._devices
        }
        if user_input is not None:
            selected = [device_id for device_id in user_input.get(CONF_DEVICES, []) if device_id]
            if not selected:
                return self.async_show_form(
                    step_id="cloud_devices",
                    data_schema=vol.Schema({vol.Required(CONF_DEVICES): cv.multi_select(options)}),
                    errors={"base": "no_devices"},
                    description_placeholders={"count": str(len(options)), "elenco": ""},
                )
            assert self._email and self._password and self._app_uuid
            await self.async_set_unique_id(f"cloud_{self._email.lower()}")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=f"{NAME} ({self._email})",
                data={
                    CONF_TRANSPORT: TRANSPORT_CLOUD,
                    CONF_EMAIL: self._email,
                    CONF_PASSWORD: self._password,
                    CONF_APP_UUID: self._app_uuid,
                    CONF_DEVICES: selected,
                },
            )

        return self.async_show_form(
            step_id="cloud_devices",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICES, default=list(options)): cv.multi_select(options)}
            ),
            description_placeholders={"count": str(len(options)), "elenco": ""},
        )

    # ----------------------------------------------------------------- direct
    async def async_step_direct(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Prima tappa: CUID e collegamento di HA all'access point della cappa."""
        if getattr(self, "_ap_credentials", None) is None:
            return await self.async_step_direct_cuid()
        if getattr(self, "_ap_confirmed", False):
            return await self.async_step_direct_host(user_input)
        return await self.async_step_direct_ap(user_input)

    async def async_step_direct_cuid(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Il CUID serve a calcolare SSID e password dell'AP (come fa l'app)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            cuid = (user_input.get(CONF_CUID) or "").strip().upper()
            try:
                ssid, password = ap_credentials(cuid)
            except ElicaDirectError:
                errors["base"] = "cuid_invalid"
            else:
                self._ap_credentials = {"cuid": cuid, "ssid": ssid, "password": password}
                return await self.async_step_direct_ap()
        return self.async_show_form(
            step_id="direct_cuid",
            data_schema=vol.Schema({vol.Required(CONF_CUID): str}),
            errors=errors,
        )

    async def async_step_direct_ap(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Istruzioni: HA deve collegarsi all'AP della cappa con queste credenziali."""
        info = self._ap_credentials
        if user_input is not None:
            self._ap_confirmed = True
            return await self.async_step_direct_host()
        return self.async_show_form(
            step_id="direct_ap",
            data_schema=vol.Schema({}),
            description_placeholders={
                "ssid": info["ssid"],
                "password": info["password"],
                "comando": ap_join_command(info["cuid"]),
            },
        )

    async def async_step_direct_host(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip() or DIRECT_HOST
            api = ElicaDirectApi(async_get_clientsession(self.hass), host)
            try:
                status = await api.get_status()
                info = await api.get_device_info()
            except ElicaDirectError as err:
                _LOGGER.debug("direct non raggiungibile: %s", err)
                errors["base"] = (
                    "unauthorized_direct"
                    if "NOT_AUTHORIZED" in str(err).upper()
                    else "cannot_connect_direct"
                )
            else:
                payload = info.get("payload") if isinstance(info.get("payload"), dict) else info
                payload = payload if isinstance(payload, dict) else {}
                model = parse_status_payload(status)
                if not model:
                    errors["base"] = "no_status"
                else:
                    index, score = guess(model)
                    base = load(index)
                    unknown = sorted(code for code in model if not base.has(code))
                    self._direct = {
                        CONF_HOST: host,
                        CONF_DEVICE_ID: str(
                            status.get("CUID")
                            or payload.get("CUID")
                            or payload.get("cuid")
                            or f"direct_{host}"
                        ),
                        CONF_PRF: payload.get("PRF") or payload.get("prf"),
                        CONF_DATA_MODEL_IDX: index,
                        CONF_REFIDS: sorted(model),
                        "score": round(score, 2),
                        "model_name": base.description,
                        "unknown": unknown,
                        "codes": len(model),
                        "cuid": (self._ap_credentials or {}).get("cuid"),
                    }
                    return await self.async_step_direct_choice()

        return self.async_show_form(
            step_id="direct",
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=DIRECT_HOST): str}),
            errors=errors,
        )

    async def async_step_direct_choice(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Dopo la connessione all'AP: salvare subito o configurare la Wi-Fi di casa."""
        return self.async_show_menu(
            step_id="direct_choice",
            menu_options=["direct_wifi", "direct_detected"],
        )

    async def async_step_direct_wifi(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Invia alla cappa le credenziali della rete di casa (come fa l'app)."""
        errors: dict[str, str] = {}
        info = self._direct
        api = ElicaDirectApi(async_get_clientsession(self.hass), info[CONF_HOST])

        if user_input is not None:
            ssid = (user_input.get(CONF_WIFI_SSID_MANUAL) or user_input.get(CONF_WIFI_SSID) or "").strip()
            password = user_input.get(CONF_WIFI_PASSWORD) or ""
            auth = user_input.get(CONF_WIFI_AUTH) or "WPA2"
            if not ssid:
                errors["base"] = "wifi_ssid_missing"
            else:
                try:
                    await api.configure_network(ssid, password, auth)
                except ElicaDirectError as err:
                    message = str(err).upper()
                    if "WRONG_PASSWORD" in message or "AUTH" in message:
                        errors["base"] = "wifi_wrong_password"
                    elif "SSID" in message:
                        errors["base"] = "wifi_ssid_not_found"
                    else:
                        # la cappa può chiudere l'AP subito dopo: non è un errore
                        _LOGGER.debug("connessione persa dopo l'invio (atteso): %s", err)
                if not errors:
                    status = await self._async_wait_wifi(api)
                    self._wifi_result = {"ssid": ssid, "status": status}
                    return await self.async_step_direct_wifi_done()

        networks: list[dict[str, Any]] = []
        try:
            networks = await api.scan_ssids()
        except ElicaDirectError as err:
            _LOGGER.debug("scansione reti non riuscita: %s", err)
            errors.setdefault("base", "wifi_scan_failed")

        names = [net["name"] for net in networks] or ["(nessuna rete rilevata)"]
        schema: dict[Any, Any] = {}
        if networks:
            schema[vol.Required(CONF_WIFI_SSID, default=names[0])] = vol.In(names)
        schema[vol.Optional(CONF_WIFI_SSID_MANUAL)] = str
        schema[vol.Required(CONF_WIFI_PASSWORD, default="")] = str
        schema[vol.Required(CONF_WIFI_AUTH, default="WPA2")] = vol.In(
            ["WPA2", "WPA/WPA2", "WPA", "WEP", "OPEN"]
        )

        return self.async_show_form(
            step_id="direct_wifi",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={
                "reti": ", ".join(f"{net['name']} ({net['auth']})" for net in networks[:8])
                or "nessuna: inserisci il nome a mano",
                "attenzione": "dopo l'invio la cappa lascia l'access point",
            },
        )

    async def _async_wait_wifi(self, api: ElicaDirectApi) -> str | None:
        """Attende che la cappa riporti CONNECTED / CLOUD_CONNECTED."""
        for _ in range(20):
            await asyncio.sleep(2)
            try:
                status = await api.wifi_status()
            except ElicaDirectError:
                continue
            if status and status.upper() in ("CONNECTED", "CLOUD_CONNECTING", "CLOUD_CONNECTED"):
                return status
        return None

    async def async_step_direct_wifi_done(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Esito del provisioning: la cappa ora è sulla rete di casa."""
        result = getattr(self, "_wifi_result", {})
        if user_input is not None:
            status = (result.get("status") or "").upper()
            if "CLOUD" in status:
                return self.async_abort(reason="wifi_cloud_ok")
            return await self._async_create_direct_entry()

        return self.async_show_form(
            step_id="direct_wifi_done",
            data_schema=vol.Schema({}),
            description_placeholders={
                "ssid": result.get("ssid", "-"),
                "stato": result.get("status") or "non rilevato",
            },
        )

    async def _async_create_direct_entry(self) -> FlowResult:
        info = self._direct
        await self.async_set_unique_id(f"direct_{info[CONF_DEVICE_ID]}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"{NAME} diretta ({info[CONF_HOST]})",
            data={
                CONF_TRANSPORT: TRANSPORT_DIRECT,
                CONF_HOST: info[CONF_HOST],
                CONF_DEVICE_ID: info[CONF_DEVICE_ID],
                CONF_DEVICES: [info[CONF_DEVICE_ID]],
                CONF_DATA_MODEL_IDX: info[CONF_DATA_MODEL_IDX],
                CONF_REFIDS: info[CONF_REFIDS],
                CONF_PRF: info[CONF_PRF],
                CONF_CUID: info.get("cuid"),
            },
        )

    async def async_step_direct_detected(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Riepilogo di quello che è stato letto dalla cappa, prima di salvare."""
        info = self._direct
        if user_input is not None:
            return await self._async_create_direct_entry()

        return self.async_show_form(
            step_id="direct_detected",
            data_schema=vol.Schema({}),
            description_placeholders={
                "device": info.get("device") or info[CONF_DEVICE_ID],
                "prf": info.get(CONF_PRF) or "-",
                "codici": str(info.get("codes")),
                "modello": str(info.get("model_name")),
                "somiglianza": f"{int(float(info.get('score', 0)) * 100)}%",
                "non_mappati": ", ".join(str(code) for code in info.get("unknown") or []) or "nessuno",
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> "ElicaOptionsFlow":
        return ElicaOptionsFlow(config_entry)


class ElicaOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = self._entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=900)
                    )
                }
            ),
        )
