# Elica Connect — capability protocol

Every device exposes a **state** (`dataModel`), that is, a
`decimal code → integer value` map. Commands use the same map.
The codes come from the hexadecimal keys of the data models (`assets/datamodel/*.json`).

## 1. Attribute table (hoods)

Source: `HoodAttributes` + the APK data models.

| Dec | Hex | Attribute | Type | Notes |
|---:|---|---|---|---|
| 5 | 0x05 | `fault_warnings_main` | int 0-255 | alarm bitmask |
| 6 | 0x06 | `fault_warnings_UI` | int 0-255 | UI alarm bitmask |
| 11 | 0x0B | `cooktop_type` | enum | cooktop type |
| 45 | 0x2D | `sensor_calibration` | int | |
| 48 | 0x30 | `motor_profile_level` | enum | motor profile |
| 53 | 0x35 | `attuator_command_status` | enum | |
| **64** | **0x40** | **`fan_mode1`** | **enum** | **fan mode (bitmask, see below)** |
| 68 | 0x44 | `fan_timeout1` | int min | timer |
| 69 | 0x45 | `fan_timeout2` | int min | timer |
| 70 | 0x46 | `light_mode` | enum | 0=manual, 1=auto |
| 71 | 0x47 | `remote_cmd` | enum | remote control command |
| 72 | 0x48 | `remote_enabled` | enum | remote control pairing |
| 80 | 0x50 | `ui_customization` | enum | |
| **96** | **0x60** | **`cooktop_light_intensity`** | **0-100** | **cooktop light intensity** |
| 97 | 0x61 | `cooktop_light_color_temp` | 0-100 | colour temperature |
| 100 | 0x64 | `ambient_light_intensity` | 0-100 | ambient light |
| 101 | 0x65 | `ambient_light_color_temp` | 0-100 | |
| **110** | **0x6E** | **`fan_speed`** | **0-5** | **fan speed** |
| 112 | 0x70 | `virtual_airquality_index` / `iaq` | 0-5 | AIR models only |
| **128** | **0x80** | **`grease_filter_lev`** | **0-100** | **grease filter efficiency** |
| 129 | 0x81 | `charcoal_filter_lev` | 0-100 | charcoal filter |
| 130 | 0x82 | `aux_filter_lev` | 0-100 | auxiliary filter |
| 131 | 0x83 | `filter_enabler` | enum | filter alert enable |
| 256 | 0x100 | `air_quality_measure` | int | air measurement |
| 264 | 0x108 | `light_intensity_measure` | int | light sensor |
| 265 | 0x109 | `motion_detection` | enum | motion sensor |
| 432 | 0x1B0 | `virtual_timer` | int | virtual timer |

## 2. `fan_mode1` (64) — bitmask

Source: `FanMode1`.

| Value | Name | Meaning |
|---:|---|---|
| 1 | `MANUAL` | manual speed (1..5 in `fan_speed`) |
| 4 | `BOOST1` | boost/intensive level 1 |
| 5 | `BOOST1_DM10` | boost level 1 on data model 9 (DM10) |
| 8 | `BOOST2` | boost level 2 |
| 16 | `AUTO` | automatic |
| 20 | `AUTO_BOOST1` | auto + boost1 |
| 24 | `AUTO_BOOST2` | auto + boost2 |
| 32 | `AIRMATIC` | airmatic mode |
| 33 | `AIRMATIC_MANUAL` | |
| 37 | `AIRMATIC_BOOST1` | |
| 48 | `AIRMATIC_AUTO` | |
| 52 | `AIRMATIC_AUTO_BOOST1` | |
| 65 | `CLEANING_MODE` | cleaning mode |
| 129 | `DELAY_OFF_MANUAL` | delayed switch-off |

Typical commands:

- off → `{"64": 1, "110": 0}`
- speed N → `{"64": 1, "110": N}`
- boost → `{"64": 4}`
- auto → `{"64": 16}`
- cleaning → `{"64": 65}`

## 3. Light

- on/intensity: `{"96": 0..100}` (0 = off)
- colour temperature (where present): `{"97": 0..100}`
- mode: `{"70": 0|1}` (manual/auto)

## 4. Filters

`128` (grease) and `129` (charcoal) are **remaining efficiency** percentages:
100 = new, 0 = saturated. The value is also reported by the cloud in
`device.filters[].efficiency`.

## 5. SNAP models (purifiers / DM16)

Source: `SnapAttributes`, `OperatingMode`, `LedMode`, `DM16_SDNAP_V2.json`.

| Dec | Hex | Field |
|---:|---|---|
| 160 | 0xA0 | `operatingMode` (0..6) |
| 161 | 0xA1 | `fanSpeed` (0..3) |
| 162 | 0xA2 | `temperature` |
| 163 | 0xA3 | `humidity` |
| 164 | 0xA4 | `airQuality` (0..5) |
| 165 | 0xA5 | `ErrCode` |
| 166 | 0xA6 | `linkEnabled` |
| 168 | 0xA8 | `iaq` (1..5) |
| 169 | 0xA9 | `ledmode` |
| 170 | 0xAA | `ledBrightness` (0..15) |
| 171 | 0xAB | `ledOn` |
| 172 | 0xAC | `silentModeOn` |

`operatingMode`: `0` standby, `1` auto, `2` manual min, `3` manual max,
`4` link, `5` detox, `6` dry.

`ledmode`: `0` auto, `1` frisky, `2` relaxing, `3` contemplative, `4` energetic,
`5` exciting, `6` calm, `20` white, `21` azure, `22` blue, `23` yellow,
`24` orange, `25` red, `26` pink, `27` violet, `28` green.

## 6. Data model index → file

Source: `IoTUtils.DATA_MODELS_MAP`.

| `dataModelIdx` | File | Speeds | Lights | Extra |
|---:|---|---|---|---|
| 1 | `DM2_3S1I_L1DIMM-K.json` | 3 (+boost) | 1 dimmer | remote control |
| 2 | `DM3_3S2I_L1DIMM.json` | 3 | 2 | |
| 3 | `DM4_3S2I_L1DIMM_ACTUAT.json` | 3 | 2 | actuator |
| 4 | `DM5_3S2I_L1DIMM-K_L2DIMM.json` | 3 | 2 + ambient | |
| 5 | `DM6_3S2I_L1DIMM-K_L2DIMM_3MPROF.json` | 3 | 2 + ambient | 3 motor profiles |
| 6 | `DM7_4S1I_L1DIMM-K_AIRS_LIGHTS_MOTIONS.json` | 4 | 1 + ambient | light/motion sensors |
| 7 | `DM8_3S2I_L1DIMM-K_L2DIMM_AIR_V2.json` | 3 | 2 + ambient | air quality |
| 8 | `DM9_3S1I_L1DIMM.json` | 3 | 1 | |
| 9 | `DM10_3S1I_L1DIMM_AIR.json` | 3 | 1 | air, boost 5 |
| 16 | `DM16_SDNAP_V2.json` | SNAP | RGB led | temperature/humidity/IAQ |

The Sky Dome (`PRF0172646A` / `PRF0146232B`, family `SKYDOME`) is `3V2I`
(3 speeds, 2 lights) with `hasDirectWifiFeature: true`, so it sits between
data models 4, 5, 7: the exact value comes from `device.dataModelIdx`.

## 7. MQTT

Topic: `v1/device/{cuid}/statusjson`, QoS 1, `cleanSession=false`.

```json
{ "connected": true, "dataModel": { "64": 1, "96": 75, "110": 2 } }
```

The payload sometimes arrives wrapped in `[...]`: it must be cleaned up before
parsing.

## 8. Direct Wi-Fi

`GET_STATUS` returns the whole `dataModel` as a list
`[{"REFID": 64, "VALUE": 1}, ...]`; `SET_COMMAND` accepts the same list.
The `REFID`s are the decimal codes from the table above.

## 9. What the app does not expose

- No endpoint to update the firmware via API (OTA is handled by the hood
  towards the cloud).
- No API for "demo mode" (it is local only, files in `assets/demomode`).
- SNAP statistics use `StatisticsRepo` on the same base URL; the paths have not
  been reconstructed with certainty (the decompiled code omits the string).
