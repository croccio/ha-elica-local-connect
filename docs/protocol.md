# Elica Connect — protocollo delle capability

Ogni device espone uno **stato** (`dataModel`) cioè una mappa
`codice decimale → valore intero`. I comandi usano la stessa mappa.
I codici vengono dalle chiavi esadecimali dei data model (`assets/datamodel/*.json`).

## 1. Tabella attributi (cappe)

Fonte: `HoodAttributes` + i data model dell'APK.

| Dec | Hex | Attributo | Tipo | Note |
|---:|---|---|---|---|
| 5 | 0x05 | `fault_warnings_main` | int 0-255 | bitmask allarmi |
| 6 | 0x06 | `fault_warnings_UI` | int 0-255 | bitmask allarmi UI |
| 11 | 0x0B | `cooktop_type` | enum | tipo piano cottura |
| 45 | 0x2D | `sensor_calibration` | int | |
| 48 | 0x30 | `motor_profile_level` | enum | profilo motore |
| 53 | 0x35 | `attuator_command_status` | enum | |
| **64** | **0x40** | **`fan_mode1`** | **enum** | **modalità ventola (bitmask, vedi sotto)** |
| 68 | 0x44 | `fan_timeout1` | int min | timer |
| 69 | 0x45 | `fan_timeout2` | int min | timer |
| 70 | 0x46 | `light_mode` | enum | 0=manuale, 1=auto |
| 71 | 0x47 | `remote_cmd` | enum | comando da telecomando |
| 72 | 0x48 | `remote_enabled` | enum | associazione telecomando |
| 80 | 0x50 | `ui_customization` | enum | |
| **96** | **0x60** | **`cooktop_light_intensity`** | **0-100** | **intensità luce piano** |
| 97 | 0x61 | `cooktop_light_color_temp` | 0-100 | temperatura colore |
| 100 | 0x64 | `ambient_light_intensity` | 0-100 | luce ambiente |
| 101 | 0x65 | `ambient_light_color_temp` | 0-100 | |
| **110** | **0x6E** | **`fan_speed`** | **0-5** | **velocità ventola** |
| 112 | 0x70 | `virtual_airquality_index` / `iaq` | 0-5 | solo modelli AIR |
| **128** | **0x80** | **`grease_filter_lev`** | **0-100** | **efficienza filtro grassi** |
| 129 | 0x81 | `charcoal_filter_lev` | 0-100 | filtro carbone |
| 130 | 0x82 | `aux_filter_lev` | 0-100 | filtro ausiliario |
| 131 | 0x83 | `filter_enabler` | enum | abilitazione alert filtro |
| 256 | 0x100 | `air_quality_measure` | int | misura aria |
| 264 | 0x108 | `light_intensity_measure` | int | sensore luce |
| 265 | 0x109 | `motion_detection` | enum | sensore movimento |
| 432 | 0x1B0 | `virtual_timer` | int | timer virtuale |

## 2. `fan_mode1` (64) — bitmask

Fonte: `FanMode1`.

| Valore | Nome | Significato |
|---:|---|---|
| 1 | `MANUAL` | velocità manuale (1..5 in `fan_speed`) |
| 4 | `BOOST1` | boost/intensivo livello 1 |
| 5 | `BOOST1_DM10` | boost livello 1 su data model 9 (DM10) |
| 8 | `BOOST2` | boost livello 2 |
| 16 | `AUTO` | automatico |
| 20 | `AUTO_BOOST1` | auto + boost1 |
| 24 | `AUTO_BOOST2` | auto + boost2 |
| 32 | `AIRMATIC` | modalità airmatic |
| 33 | `AIRMATIC_MANUAL` | |
| 37 | `AIRMATIC_BOOST1` | |
| 48 | `AIRMATIC_AUTO` | |
| 52 | `AIRMATIC_AUTO_BOOST1` | |
| 65 | `CLEANING_MODE` | modalità pulizia |
| 129 | `DELAY_OFF_MANUAL` | spegnimento ritardato |

Comandi tipici:

- off → `{"64": 1, "110": 0}`
- velocità N → `{"64": 1, "110": N}`
- boost → `{"64": 4}`
- auto → `{"64": 16}`
- pulizia → `{"64": 65}`

## 3. Luce

- accensione/intensità: `{"96": 0..100}` (0 = spenta)
- temperatura colore (dove presente): `{"97": 0..100}`
- modalità: `{"70": 0|1}` (manuale/auto)

## 4. Filtri

`128` (grassi) e `129` (carbone) sono percentuali di **efficienza residua**:
100 = nuovo, 0 = saturo. Il valore viene anche riportato dal cloud in
`device.filters[].efficiency`.

## 5. Modelli SNAP (purificatori / DM16)

Fonte: `SnapAttributes`, `OperatingMode`, `LedMode`, `DM16_SDNAP_V2.json`.

| Dec | Hex | Campo |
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

Fonte: `IoTUtils.DATA_MODELS_MAP`.

| `dataModelIdx` | File | Velocità | Luci | Extra |
|---:|---|---|---|---|
| 1 | `DM2_3S1I_L1DIMM-K.json` | 3 (+boost) | 1 dimmer | telecomando |
| 2 | `DM3_3S2I_L1DIMM.json` | 3 | 2 | |
| 3 | `DM4_3S2I_L1DIMM_ACTUAT.json` | 3 | 2 | attuatore |
| 4 | `DM5_3S2I_L1DIMM-K_L2DIMM.json` | 3 | 2 + ambiente | |
| 5 | `DM6_3S2I_L1DIMM-K_L2DIMM_3MPROF.json` | 3 | 2 + ambiente | 3 profili motore |
| 6 | `DM7_4S1I_L1DIMM-K_AIRS_LIGHTS_MOTIONS.json` | 4 | 1 + ambiente | sensori luce/moto |
| 7 | `DM8_3S2I_L1DIMM-K_L2DIMM_AIR_V2.json` | 3 | 2 + ambiente | qualità aria |
| 8 | `DM9_3S1I_L1DIMM.json` | 3 | 1 | |
| 9 | `DM10_3S1I_L1DIMM_AIR.json` | 3 | 1 | aria, boost 5 |
| 16 | `DM16_SDNAP_V2.json` | SNAP | led rgb | temperatura/umidità/IAQ |

La Sky Dome (`PRF0172646A` / `PRF0146232B`, family `SKYDOME`) è `3V2I`
(3 velocità, 2 luci) con `hasDirectWifiFeature: true`, quindi si colloca tra
i data model 4, 5, 7: il valore esatto arriva da `device.dataModelIdx`.

## 7. MQTT

Topic: `v1/device/{cuid}/statusjson`, QoS 1, `cleanSession=false`.

```json
{ "connected": true, "dataModel": { "64": 1, "96": 75, "110": 2 } }
```

Il payload a volte arriva racchiuso in `[...]`: va ripulito prima del parse.

## 8. Direct WiFi

`GET_STATUS` restituisce l'intero `dataModel` come lista
`[{"REFID": 64, "VALUE": 1}, ...]`; `SET_COMMAND` accetta la stessa lista.
I `REFID` sono i codici decimali della tabella sopra.

## 9. Cosa l'app non espone

- Nessun endpoint per aggiornare il firmware via API (l'OTA è gestito dalla
  cappa verso il cloud).
- Nessuna API per la "modalità demo" (è solo locale, file in `assets/demomode`).
- Le statistiche SNAP usano `StatisticsRepo` sullo stesso base URL; i path non
  sono stati ricostruiti con certezza (il decompilato omette la stringa).
