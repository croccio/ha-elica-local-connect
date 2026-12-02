"""Integration logic tests without Home Assistant installed.

Home Assistant modules are replaced by minimal stubs; only pure parts are
tested: data model, capability -> entity mapping, MQTT/Direct parsing.
"""

import enum
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _Feature(enum.IntFlag):
    pass


class _Permissive:
    """Object accepting any call (stub for HA entities/coordinators)."""

    data = None

    def __init__(self, *args, **kwargs):
        self._values = dict(kwargs)
        self.coordinator = kwargs.get("coordinator") or (args[0] if args else None)
        for key, value in kwargs.items():
            setattr(self, key, value)
        self.hass = kwargs.get("hass")

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return _Permissive()

    @classmethod
    def __class_getitem__(cls, item):
        return cls

    def async_write_ha_state(self):
        return None

    def async_set_updated_data(self, data):
        self.data = data

    async def async_request_refresh(self):
        return None

    async def async_added_to_hass(self):
        return None


def _module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    module.__getattr__ = lambda item: _Permissive  # type: ignore[attr-defined]
    sys.modules[name] = module
    return module


def install_stubs():
    ha = _module("homeassistant")
    _module("homeassistant.config_entries", ConfigEntry=object)
    _module("homeassistant.core", HomeAssistant=object, callback=lambda func: func, ServiceCall=object)

    helpers = _module("homeassistant.helpers")
    _module("homeassistant.helpers.update_coordinator",
            DataUpdateCoordinator=_Permissive,
            CoordinatorEntity=_Permissive,
            UpdateFailed=Exception)
    _module("homeassistant.helpers.device_registry", DeviceInfo=dict)
    issues = _module("homeassistant.helpers.issue_registry")
    issues.IssueSeverity = enum.Enum("IssueSeverity", "WARNING ERROR CRITICAL")
    issues.async_create_issue = lambda *a, **k: None
    issues.async_delete_issue = lambda *a, **k: None
    _module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None)
    _module("homeassistant.helpers.config_validation", multi_select=lambda opts: list,
            string=str)
    _module("homeassistant.helpers", __all__=[])

    const = _module("homeassistant.const")
    const.PERCENTAGE = "%"
    const.EntityCategory = enum.Enum("EntityCategory", "CONFIG DIAGNOSTIC")
    const.UnitOfTemperature = enum.Enum("UnitOfTemperature", "CELSIUS")
    const.UnitOfTime = enum.Enum("UnitOfTime", "MINUTES")
    const.Platform = enum.Enum("Platform", "FAN LIGHT SENSOR BINARY_SENSOR SWITCH NUMBER SELECT BUTTON")

    components = _module("homeassistant.components")
    fan = _module("homeassistant.components.fan", FanEntity=_Permissive)
    fan.FanEntityFeature = enum.IntFlag("FanEntityFeature", "SET_SPEED TURN_ON TURN_OFF PRESET_MODE")
    light = _module("homeassistant.components.light", LightEntity=_Permissive,
                    ATTR_BRIGHTNESS="brightness", ATTR_EFFECT="effect",
                    ATTR_COLOR_TEMP_KELVIN="color_temp_kelvin")
    light.ColorMode = enum.Enum("ColorMode", "BRIGHTNESS COLOR_TEMP")
    light.LightEntityFeature = enum.IntFlag("LightEntityFeature", "EFFECT")
    _module("homeassistant.components.switch", SwitchEntity=_Permissive)
    _module("homeassistant.components.number", NumberEntity=_Permissive,
            NumberMode=enum.Enum("NumberMode", "SLIDER BOX"))
    _module("homeassistant.components.select", SelectEntity=_Permissive)
    _module("homeassistant.components.button", ButtonEntity=_Permissive)
    sensor = _module("homeassistant.components.binary_sensor",
                     BinarySensorEntity=_Permissive,
                     BinarySensorDeviceClass=enum.Enum("BinarySensorDeviceClass", "CONNECTIVITY"))
    sensor2 = _module("homeassistant.components.sensor", SensorEntity=_Permissive,
                      SensorDeviceClass=enum.Enum("SensorDeviceClass", "TEMPERATURE HUMIDITY"),
                      SensorStateClass=enum.Enum("SensorStateClass", "MEASUREMENT"))
    _module("homeassistant.data_entry_flow", FlowResult=dict)
    _module("homeassistant.exceptions", HomeAssistantError=Exception)
    aiohttp = _module("aiohttp")
    aiohttp.ClientSession = _Permissive
    aiohttp.ClientTimeout = lambda **kwargs: _Permissive()
    aiohttp.ClientError = OSError
    _module("paho")
    _module("paho.mqtt")
    _module("paho.mqtt.client", Client=_Permissive, CallbackAPIVersion=_Permissive)

    _module("voluptuous", Schema=lambda *a, **k: _Permissive(),
            Required=lambda *a, **k: _Permissive(),
            Optional=lambda *a, **k: _Permissive(),
            All=lambda *a, **k: _Permissive(),
            In=lambda *a, **k: _Permissive(),
            Coerce=int, Range=lambda **k: _Permissive(), Length=lambda **k: _Permissive())
    del helpers, components, ha, fan, light, sensor, sensor2


install_stubs()

from custom_components.elica_connect import const, datamodel  # noqa: E402
from custom_components.elica_connect.direct import parse_status_payload  # noqa: E402
from custom_components.elica_connect.mqtt_client import parse_payload  # noqa: E402
from custom_components.elica_connect.coordinator import ElicaDeviceState  # noqa: E402
from custom_components.elica_connect.fan import ElicaFan  # noqa: E402
from custom_components.elica_connect.light import ElicaLight  # noqa: E402


class FakeEntry:
    entry_id = "test-entry"


class FakeCoordinator:
    def __init__(self, state):
        self.data = state
        self.device_id = state.device_id
        self.entry = FakeEntry()
        self.transport = "cloud"
        self.api = None
        self.mqtt_client = None
        self.sent = []

    async def async_send(self, capabilities, optimistic=True):
        self.sent.append(capabilities)
        merged = dict(self.data.model)
        merged.update(capabilities)
        self.data.model = merged

    async def async_request_refresh(self):
        return None


def make_state(index=7, model=None, **kwargs):
    return ElicaDeviceState(
        device_id="42",
        cuid="0210000000042",
        name="Cucina",
        type="Hood",
        prf="PRF0172646A",
        data_model_idx=index,
        model=model if model is not None else {64: 1, 96: 0, 110: 0, 128: 100},
        connected=True,
        **kwargs,
    )


class DataModelTest(unittest.TestCase):
    def test_mappa_indici(self):
        self.assertIn(const.ATTR_FAN_MODE, datamodel.load(7).fields)
        self.assertTrue(datamodel.load(7).supports_fan)
        self.assertTrue(datamodel.load(7).supports_light)
        self.assertTrue(datamodel.load(7).supports_filters)
        self.assertTrue(datamodel.load(7).supports_auto)

    def test_sky_dome_speed_counts(self):
        self.assertEqual(datamodel.load(7).max_fan_speed, 3)
        self.assertEqual(datamodel.load(4).max_fan_speed, 3)
        self.assertEqual(datamodel.load(6).max_fan_speed, 4)

    def test_airmatic_only_where_declared(self):
        self.assertFalse(datamodel.load(7).supports_airmatic)
        self.assertTrue(datamodel.load(9).supports_airmatic)
        self.assertTrue(datamodel.load(7).supports_boost2)

    def test_snap_e_diverso(self):
        snap = datamodel.load(16)
        self.assertTrue(snap.is_snap)
        self.assertTrue(snap.has(const.ATTR_SNAP_MODE))
        self.assertFalse(snap.has(const.ATTR_FAN_MODE))
        self.assertEqual(snap.max_fan_speed, 3)

    def test_modello_sconosciuto_non_esplode(self):
        model = datamodel.load(99)
        self.assertTrue(model.supports_fan)

    def test_clamp(self):
        self.assertEqual(datamodel.clamp(7, const.ATTR_FAN_SPEED, 99), 5)
        self.assertEqual(datamodel.clamp(7, const.ATTR_LIGHT_INTENSITY, -5), 0)


class SchemaEstesoTest(unittest.TestCase):
    def test_codice_fuori_schema_diventa_entita(self):
        base = datamodel.load(8)
        self.assertFalse(base.has(97))
        esteso = datamodel.load_extended(8, [97, 110, 999])
        self.assertTrue(esteso.has(97))
        self.assertTrue(esteso.has(999))
        self.assertEqual(esteso.get(999).name, "capability_999")
        self.assertTrue(esteso.has(110))

    def test_nomi_noti(self):
        esteso = datamodel.load_extended(8, [97])
        self.assertEqual(esteso.get(97).name, "cooktop_light_color_temp")


class ParsingTest(unittest.TestCase):
    def test_mqtt_normale(self):
        connected, model = parse_payload('{"connected": true, "dataModel": {"64": 1, "110": 2}}')
        self.assertTrue(connected)
        self.assertEqual(model, {64: 1, 110: 2})

    def test_mqtt_in_array(self):
        connected, model = parse_payload('[{"connected": false, "dataModel": {"96": 50}}]')
        self.assertFalse(connected)
        self.assertEqual(model, {96: 50})

    def test_mqtt_spazzatura(self):
        self.assertEqual(parse_payload("non-json"), (None, {}))

    def test_direct_status(self):
        raw = {"payload": [{"REFID": 110, "VALUE": 2}, {"REFID": 96, "VALUE": 75}]}
        self.assertEqual(parse_status_payload(raw), {110: 2, 96: 75})

    def test_direct_payload_stringa(self):
        raw = {"payload": '[{"REFID":64,"VALUE":1}]'}
        self.assertEqual(parse_status_payload(raw), {64: 1})

    def test_direct_payload_reale_maiuscolo(self):
        raw = {
            "RESULT": "OK",
            "CUID": "0000TEST0001",
            "WIFI_STATUS": "DIRECT CONTROL CONNECTED",
            "PAYLOAD": [{"REFID": 110, "VALUE": 2}, {"REFID": 96, "VALUE": 80}],
        }
        self.assertEqual(parse_status_payload(raw), {110: 2, 96: 80})

    def test_direct_errore_non_autorizzato(self):
        from custom_components.elica_connect.direct import ElicaDirectError, _check_result

        with self.assertRaises(ElicaDirectError):
            _check_result(
                {"RESULT": "KO", "ERROR": "INTERNAL ERROR", "ERROR_REASON": "NOT_AUTHORIZED"}
            )
        _check_result({"RESULT": "OK"})


class StateTest(unittest.TestCase):
    def test_letture(self):
        state = make_state()
        self.assertEqual(state.fan_speed(), 0)
        self.assertEqual(state.light_brightness(), 0)
        state.model = {64: 1, 96: 75, 110: 2}
        self.assertEqual(state.fan_speed(), 2)
        self.assertEqual(state.light_brightness(), 75)
        self.assertTrue(state.is_fan_on())

    def test_boost(self):
        state = make_state(model={64: 4, 110: 3})
        self.assertTrue(state.is_fan_on())

    def test_snap_luce(self):
        state = make_state(index=16, model={160: 1, 161: 2, 171: 1, 170: 15})
        self.assertEqual(state.light_brightness(), 100)
        self.assertEqual(state.fan_code(), const.ATTR_SNAP_FAN_SPEED)


class FanTest(unittest.TestCase):
    def _fan(self, model):
        coordinator = FakeCoordinator(make_state(model=model))
        return ElicaFan(coordinator), coordinator

    def test_off(self):
        fan, _ = self._fan({64: 1, 110: 0})
        self.assertFalse(fan.is_on)
        self.assertEqual(fan.percentage, 0)

    def test_velocita(self):
        fan, _ = self._fan({64: 1, 110: 2})
        self.assertTrue(fan.is_on)
        self.assertEqual(fan.percentage, 67)
        self.assertEqual(fan.preset_mode, "manual")

    def test_boost(self):
        fan, _ = self._fan({64: 4, 110: 3})
        self.assertEqual(fan.percentage, 100)
        self.assertEqual(fan.preset_mode, "boost")

    def test_auto(self):
        fan, _ = self._fan({64: 16, 110: 0})
        self.assertEqual(fan.preset_mode, "auto")
        self.assertIn("auto", fan.preset_modes)

    def test_set_percentage(self):
        fan, coordinator = self._fan({64: 1, 110: 0})
        import asyncio

        asyncio.run(fan.async_set_percentage(70))
        self.assertEqual(coordinator.sent[-1], {64: 1, 110: 2})

    def test_full_speed_is_manual_not_boost(self):
        fan, coordinator = self._fan({64: 1, 110: 1})
        import asyncio

        asyncio.run(fan.async_set_percentage(100))
        self.assertEqual(coordinator.sent[-1], {64: 1, 110: 3})

    def test_dm7_has_four_manual_speeds(self):
        coordinator = FakeCoordinator(make_state(index=6, model={64: 1, 110: 1}))
        fan = ElicaFan(coordinator)
        import asyncio

        self.assertEqual(fan.speed_count, 4)
        asyncio.run(fan.async_set_percentage(100))
        self.assertEqual(coordinator.sent[-1], {64: 1, 110: 4})

    def test_preset_modes_follow_data_model(self):
        fan, _ = self._fan({64: 1, 110: 1})
        self.assertIn("boost", fan.preset_modes)
        self.assertIn("boost2", fan.preset_modes)
        self.assertIn("auto", fan.preset_modes)
        self.assertNotIn("airmatic", fan.preset_modes)

    def test_airmatic_preset_is_only_exposed_when_supported(self):
        fan, _ = self._fan({64: 1, 110: 1})
        self.assertNotIn("airmatic", fan.preset_modes)

        coordinator = FakeCoordinator(make_state(index=9, model={64: 32, 110: 1}))
        airmatic = ElicaFan(coordinator)
        import asyncio

        self.assertIn("airmatic", airmatic.preset_modes)
        asyncio.run(airmatic.async_set_preset_mode("airmatic"))
        self.assertEqual(coordinator.sent[-1], {64: 32})

    def test_off_manda_zero(self):
        fan, coordinator = self._fan({64: 4, 110: 3})
        import asyncio

        asyncio.run(fan.async_turn_off())
        self.assertEqual(coordinator.sent[-1], {64: 1, 110: 0})


class LightTest(unittest.TestCase):
    def test_brightness(self):
        coordinator = FakeCoordinator(make_state(model={96: 50}))
        light = ElicaLight(coordinator)
        self.assertTrue(light.is_on)
        self.assertEqual(light.brightness, 128)

    def test_spegne(self):
        coordinator = FakeCoordinator(make_state(model={96: 50}))
        light = ElicaLight(coordinator)
        import asyncio

        asyncio.run(light.async_turn_off())
        self.assertEqual(coordinator.sent[-1], {96: 0})

    def test_acccende_con_brightness(self):
        coordinator = FakeCoordinator(make_state(model={96: 0}))
        light = ElicaLight(coordinator)
        import asyncio

        asyncio.run(light.async_turn_on(brightness=255))
        self.assertEqual(coordinator.sent[-1], {96: 100})

    def test_colore_luce(self):
        from homeassistant.components.light import ColorMode

        coordinator = FakeCoordinator(make_state(model={96: 50, 97: 25}))
        light = ElicaLight(coordinator)
        import asyncio

        self.assertEqual(light._attr_supported_color_modes, {ColorMode.COLOR_TEMP})
        self.assertEqual(light.color_temp_kelvin, 3650)
        asyncio.run(light.async_turn_on(color_temp_kelvin=6500, brightness=255))
        self.assertEqual(coordinator.sent[-1], {96: 100, 97: 100})

    def test_icon_tint_for_cool_light(self):
        coordinator = FakeCoordinator(make_state(model={96: 100, 97: 100}))
        light = ElicaLight(coordinator)
        self.assertEqual(light.extra_state_attributes["rgb_color"], (173, 216, 230))

    def test_icon_tint_for_warm_light(self):
        coordinator = FakeCoordinator(make_state(model={96: 100, 97: 0}))
        light = ElicaLight(coordinator)
        self.assertEqual(light.extra_state_attributes["rgb_color"], (255, 170, 80))

    def test_no_icon_tint_when_off(self):
        coordinator = FakeCoordinator(make_state(model={96: 0, 97: 100}))
        light = ElicaLight(coordinator)
        self.assertNotIn("rgb_color", light.extra_state_attributes)


if __name__ == "__main__":
    unittest.main()


class FakeConfig:
    version = "2024.8.0"
    config_dir = "/tmp"

    def path(self, *parts):
        return "/tmp/" + "/".join(str(part) for part in parts)


class FakeHass:
    def __init__(self, coordinators):
        self.data = {"elica_connect": {"entry": {"coordinators": coordinators}}}
        self.created = []
        self.config = FakeConfig()

    async def async_add_executor_job(self, func, *args):
        return func(*args)

    def async_create_task(self, coro):
        self.created.append(coro)
        coro.close()
        return None


class FakeEntry:
    entry_id = "entry"
    title = "Elica Connect (test)"
    data = {"transport": "direct", "host": "192.168.1.1"}


class PlatformSetupTest(unittest.TestCase):
    """Check that every platform creates entities without errors."""

    def _harness(self):
        hood = FakeCoordinator(make_state(index=7))
        snap = FakeCoordinator(make_state(index=16, model={160: 1, 161: 2, 171: 1, 170: 10}))
        snap.data.device_id = "43"
        snap.device_id = "43"
        snap.data.filters = [{"id": 7, "type": "grease", "isResettable": True}]
        snail_filters = [{"id": 7, "type": "grease", "isResettable": True}]
        hood.data.filters = snail_filters
        coords = {"42": hood, "43": snap}
        hass = FakeHass(coords)
        return hass, FakeEntry()

    def _run(self, module_name):
        import asyncio
        import importlib

        module = importlib.import_module(f"custom_components.elica_connect.{module_name}")
        hass, entry = self._harness()
        created = []
        asyncio.run(module.async_setup_entry(hass, entry, created.extend))
        return created

    def test_fan(self):
        entities = self._run("fan")
        self.assertEqual(len(entities), 2)

    def test_light(self):
        entities = self._run("light")
        self.assertEqual(len(entities), 2)

    def test_switch(self):
        entities = self._run("switch")
        self.assertGreaterEqual(len(entities), 3)
        keys = {entity._key for entity in entities}
        # DM8 does not expose light_mode (0x46): the automatic-light switch must not exist
        self.assertIn("switch_cleaning", keys)
        self.assertIn("switch_filter_alerts", keys)

    def test_number(self):
        entities = self._run("number")
        self.assertGreaterEqual(len(entities), 2)

    def test_sensor(self):
        entities = self._run("sensor")
        keys = {entity._key for entity in entities}
        self.assertIn("sensor_grease_filter", keys)
        self.assertIn("sensor_json_status", keys)

    def test_sensore_generico_per_codice_sconosciuto(self):
        import asyncio
        import importlib

        module = importlib.import_module("custom_components.elica_connect.sensor")
        hood = FakeCoordinator(make_state(index=7, model={64: 1, 110: 1, 200: 5}))
        hass = FakeHass({"42": hood})
        created = []
        asyncio.run(module.async_setup_entry(hass, FakeEntry(), created.extend))
        keys = {entity._key for entity in created}
        generici = {key for key in keys if key.startswith("sensor_cap_")}
        self.assertEqual(generici, {"sensor_cap_200"})

    def test_binary_sensor(self):
        entities = self._run("binary_sensor")
        self.assertEqual(len(entities), 2)

    def test_button(self):
        entities = self._run("button")
        keys = {entity._key for entity in entities}
        self.assertIn("support_data", keys)
        self.assertEqual(len(entities), 4)  # 2 filter resets + 2 "save support data"
        self.assertEqual(len({entity._attr_unique_id for entity in entities}), 4)

    def test_select(self):
        entities = self._run("select")
        keys = {entity._key for entity in entities}
        self.assertIn("snap_mode", keys)


class PendingStateTest(unittest.TestCase):
    def test_pending_value_wins_over_stale_cloud(self):
        import time
        from custom_components.elica_connect.coordinator import ElicaCoordinator

        coordinator = object.__new__(ElicaCoordinator)
        coordinator._pending = {96: (0, time.monotonic() + 10)}
        model = {96: 100, 110: 2}
        coordinator._apply_pending(model)
        self.assertEqual(model[96], 0)

    def test_pending_value_clears_when_confirmed(self):
        import time
        from custom_components.elica_connect.coordinator import ElicaCoordinator

        coordinator = object.__new__(ElicaCoordinator)
        coordinator._pending = {96: (0, time.monotonic() + 10)}
        model = {96: 0}
        coordinator._apply_pending(model)
        self.assertNotIn(96, coordinator._pending)


class SchemaGuessTest(unittest.TestCase):
    """The Direct transport does not declare the data model: it must be inferred."""

    def test_cappa_3_velocita(self):
        codes = {
            5: 0, 6: 0, 64: 1, 68: 0, 69: 0, 71: 1, 72: 1,
            96: 75, 97: 60, 100: 0, 110: 2, 128: 70, 129: 100, 131: 1,
        }
        index, score = datamodel.guess(codes)
        self.assertIn(index, (4, 5, 7, 8))
        self.assertGreaterEqual(score, 0.8)

    def test_snap(self):
        codes = {160: 1, 161: 2, 162: 21, 163: 42, 164: 2, 166: 0,
                 168: 1, 169: 0, 170: 8, 171: 1, 172: 0}
        index, score = datamodel.guess(codes)
        self.assertEqual(index, 16)
        self.assertGreaterEqual(score, 0.9)

    def test_vuoto(self):
        self.assertEqual(datamodel.guess({}), (8, 0.0))


class SupportPayloadTest(unittest.TestCase):
    """The support file is downloaded from Home Assistant: no scripts."""

    def test_payload_senza_credenziali(self):
        from custom_components.elica_connect.support import build_support_payload

        coordinator = FakeCoordinator(make_state(index=7, model={64: 1, 96: 0, 110: 2, 200: 5}))
        coordinator.data.filters = [{"id": 3, "type": "grease", "status": "good", "efficiency": 90}]
        payload = build_support_payload(FakeHass({}), FakeEntry(), {"42": coordinator})

        testo = json.dumps(payload)
        for vietato in ("password", "token", "email", "serialNumber"):
            self.assertNotIn(vietato, testo)

        device = payload["device"][0]
        self.assertEqual(device["cuid"], "0210000000042")
        self.assertEqual(device["prf"], "PRF0172646A")
        self.assertEqual(device["capabilities"]["110"], 2)
        self.assertIn("fan_speed", device["capability_names"].values())
        # 200 does not exist in any DM: it must be reported among unmapped codes
        unmapped = {item["code"]: item["name"] for item in device["unmapped_codes"]}
        self.assertEqual(unmapped.get(200), "capability_200")
        # 97 (light color) is declared by DM8 instead: it is not "unmapped"
        self.assertNotIn(97, unmapped)


class WifiProvisioningTest(unittest.TestCase):
    """Wi-Fi provisioning from the config flow (as the app does)."""

    def test_parse_ssid_list(self):
        from custom_components.elica_connect.direct import parse_ssids

        payload = {
            "SSID_LIST": [
                {"SSID_NAME": "Casa", "SSID_AUTH": "WPA2", "SSID_RSSI": -40},
                {"SSID_NAME": "Vicino", "SSID_AUTH": "WPA2", "SSID_RSSI": -70},
                {"SSID_AUTH": "WPA2", "SSID_RSSI": -50},
                {"SSID_NAME": "Guest", "SSID_AUTH": "OPEN", "SSID_RSSI": -55},
            ]
        }
        reti = parse_ssids(payload)
        self.assertEqual([net["name"] for net in reti], ["Casa", "Guest", "Vicino"])
        self.assertEqual(reti[1]["auth"], "OPEN")

    def test_parse_ssid_list_vuota(self):
        from custom_components.elica_connect.direct import parse_ssids

        self.assertEqual(parse_ssids({}), [])
        self.assertEqual(parse_ssids({"SSID_LIST": []}), [])

    def test_payload_rete(self):
        from custom_components.elica_connect.const import DIRECT_USER_PASSWORD
        from custom_components.elica_connect.direct import build_network_payload

        payload = build_network_payload("Casa", "segreta", "WPA2")
        self.assertEqual(payload["SSID"], "Casa")
        self.assertEqual(payload["AUTH"], "WPA2")
        self.assertEqual(payload["PWD"], "segreta")
        self.assertEqual(payload["ServerIP"], "0.0.0.0")
        self.assertEqual(payload["ServerURL"], "cloudprodmqtt.elica.com")
        self.assertEqual(payload["ServerPort"], "1883")
        self.assertEqual(payload["AUTH_PWD"], DIRECT_USER_PASSWORD)

    def test_payload_rete_aperta(self):
        from custom_components.elica_connect.direct import build_network_payload

        payload = build_network_payload("Bar", "", "OPEN")
        self.assertEqual(payload["PWD"], "")
        self.assertEqual(payload["AUTH"], "OPEN")


class AccessPointTest(unittest.TestCase):
    """AP credentials computed from the CUID, as the app does."""

    def test_credenziali(self):
        from custom_components.elica_connect.direct import ap_credentials

        self.assertEqual(ap_credentials("A1B2C3D4E5F6"), ("ELICA_A1B2", "C3D4E5F6"))

    def test_minuscole(self):
        from custom_components.elica_connect.direct import ap_credentials

        self.assertEqual(ap_credentials("a1b2c3d4e5f6"), ("ELICA_A1B2", "C3D4E5F6"))

    def test_cuid_corto(self):
        from custom_components.elica_connect.direct import ElicaDirectError, ap_credentials

        with self.assertRaises(ElicaDirectError):
            ap_credentials("ABC")

    def test_comando_ha(self):
        from custom_components.elica_connect.direct import ap_join_command

        self.assertEqual(
            ap_join_command("A1B2C3D4E5F6"),
            'ha network update wlan0 --wifi-ssid "ELICA_A1B2" --wifi-psk "C3D4E5F6"',
        )
