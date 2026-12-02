# Elica Connect — unofficial API

Derived from decompiling `Elica+Connect_3.2.0_APKPure.apk`
(`com.replyconnect.elica`, a Reply Connect build for Elica S.p.A.).

Two independent channels:

| Channel | Base | Usage |
|---|---|---|
| Cloud | `https://cloudprod.elica.com/` | always available, all models |
| Cloud MQTT | `tcp://cloudprodmqtt.elica.com:1883` | device state push |
| Direct Wi-Fi (local) | `http://192.168.1.1:80` (or `https://`) | only with the phone/HA connected to the hood's AP |

Environments (from `ProdConfiguration` / `IotProdServerConfiguration` / `MqttProdConfiguration`):

```
prod REST   https://cloudprod.elica.com/
prod MQTT   tcp://cloudprodmqtt.elica.com:1883
dev  REST   https://clouddev.elica.com/
dev  MQTT   ssl://clouddevmqtt.elica.com:8883
```

---

## 1. Authentication

### POST `/eiot-api/v1/oauth/token`

`application/x-www-form-urlencoded`

| Field | Value |
|---|---|
| `scope` | `default` |
| `grant_type` | `password` |
| `username` | account email |
| `password` | account password |
| `app_uuid` | the phone's `ANDROID_ID` (16 hex). Any hexadecimal string works |

Response (`LoginResponsePayload`):

```json
{
  "access_token": "...",
  "token_type": "bearer",
  "refresh_token": "...",
  "expires_in": 43199,
  "scope": "default",
  "mqtt_psw": "...",
  "mqtt_usr": "...",
  "jti": "..."
}
```

- The header of subsequent calls is `Authorization: <access_token>`
  (**without** the `Bearer` prefix: the header is written as it is,
  `HeadersInterceptor` adds nothing).
- `mqtt_usr` / `mqtt_psw` are the MQTT broker credentials.
- Token expiry: `expires_in` seconds, ~12 h.

### Refresh

Same endpoint, `grant_type=refresh_token`:

```
grant_type=refresh_token&refresh_token=<refresh_token>&app_uuid=<android_id>
```

There is no client secret: the "client" is the app itself (`scope=default`).

---

## 2. Devices

### GET `/eiot-api/v1/devices`

List of the account's devices. Each item is a `Device`:

```json
{
  "id": "1234",
  "cuid": "0210000000001",
  "type": "Hood",
  "prf": "PRF0172646A",
  "code12nc": null,
  "serialNumber": "SN...",
  "name": "Kitchen",
  "timeZone": "Europe/Rome",
  "iot": true,
  "connected": true,
  "neverConnected": false,
  "dataModelIdx": 7,
  "dataModel": { "64": 1, "96": 0, "110": 0 },
  "isLegacy": false,
  "isWifiDirect": true,
  "installationType": "extractor",
  "usageFrequency": "normal",
  "filters": [ ... ],
  "configuration": { "ts": 1608111718000 },
  "temperatureUnit": "...",
  "snapTimer": { ... },
  "autoLightPauseInterval": { ... }
}
```

### GET `/eiot-api/v1/devices/{id}`
### GET `/eiot-api/v1/devices/bycuid/{cuid}`

### PUT `/eiot-api/v1/devices/{id}`

Rename / metadata update:

```json
{ "nickname": "Kitchen", "timeZone": "Europe/Rome", "dataModelIdx": 7, ... }
```

### DELETE `/eiot-api/v1/devices/{id}`

Required body: `{"password": "<account password>"}` (`DELETE` method with a body).

### POST `/eiot-api/v1/devices`

Registering a new device (pairing):

```json
{ "code12nc": "...", "cuid": "...", "prf": "...", "serialNumber": "...", "type": "Hood" }
```

### PUT `/eiot-api/v1/devices/{id}` (SNAP)

For `type: "Snap"` devices the app uses a dedicated payload
(`UpdateSNAPRequestPayload`): `timeZone`, `type`, `nickname`, `configuration`
(`roomType`, `roomSize`, `roomHeater`).

---

## 3. Commands (the heart of the app)

### POST `/eiot-api/v1/devices/{id}/commands`

```json
{
  "async": true,
  "capabilities": { "64": 1, "96": 75, "110": 2 },
  "name": "capabilities",
  "type": "<device.type, e.g. Hood / Snap>",
  "timeout": 30000
}
```

- `capabilities`: **decimal code → integer value** map. The codes are the same as
  in the data model (see `protocol.md`): `64` fan mode, `96` light intensity,
  `110` fan speed, `128` grease filter, `160..172` for SNAP models.
- `type` must match `device.type`.
- Response (`CommandsResponsePayload`): `acknowledged`, `running`, `status`,
  `timedout`, `ts`, `id`, `name`, `device` (updated state).

### POST `/eiot-api/v1/devices/{id}/fanTimeout?timeout=<minutes>`

Fan switch-off timer (minutes).

### POST `/eiot-api/v1/devices/{id}/setAutoLightPauseInterval?start=HH:mm&end=HH:mm`

Window in which the automatic light does not turn on.

### POST `/eiot-api/v1/devices/{id}/setSnapTimer?start=HH:mm&end=HH:mm`

Scheduled timer for SNAP devices.

### POST `/eiot-api/v1/devices/{id}/setTemperatureUnit?unit=C|F`

---

## 4. Filters

| Method | Path | Notes |
|---|---|---|
| GET | `/eiot-api/v1/devices/{id}/filters` | `FiltersInfoResponsePayload` |
| GET | `/eiot-api/v1/devices/{id}/installedFilters` | `Filter` list |
| PUT | `/eiot-api/v1/devices/{id}/filters` | body `{"filters":[{"id","type","saturationAlert","installationDate","efficiencyAlertPercentage"}]}` |
| POST | `/eiot-api/v1/devices/{id}/resetFilter?filterId=<id>` | saturation reset |
| POST | `/eiot-api/v1/devices/{id}/replaceFilter` | replacement with a purchasable filter |
| POST | `/eiot-api/v1/devices/{id}/editSaturationAlertSettings?filterID=<id>&saturationAlert=<bool>&efficiencyAlertPercentage=<int>` | notifications |

`Filter` object:

```json
{
  "id": 2744,
  "type": "grease",
  "saturationAlert": false,
  "installationDate": "2020-12-16",
  "efficiencyAlertPercentage": 20,
  "model": null,
  "status": "good",
  "isResettable": true,
  "isReplaceable": false,
  "lastReset": "2020-12-16 10:44:28.0",
  "howToCleanURL": null,
  "relatedProductsURL": null,
  "efficiency": 70
}
```

---

## 5. Presets

| Method | Path | Notes |
|---|---|---|
| GET | `/eiot-api/v1/presets` | system + custom presets |
| POST | `/eiot-api/v1/presets` | body `Preset` |
| DELETE | `/eiot-api/v1/presets?id=<id>` | |
| POST | `/eiot-api/v1/presets/start?id=<id>` | applies the preset |

`Preset`:

```json
{ "id": 2, "device": "1234", "name": "Cooking", "isCustom": false,
  "fields": { "64": 1, "71": 1, "96": 100, "97": 65, "100": 0, "110": 1 } }
```

`fields` is a capability → value map, exactly like the `capabilities` of commands.

---

## 6. Groups (several hoods together)

| Method | Path |
|---|---|
| GET | `/eiot-api/v1/groups` |
| POST | `/eiot-api/v1/groups` (body `{"name": "...", "members": [{"deviceId": "..."}]}`) |
| GET | `/eiot-api/v1/groups/{id}` |
| PUT | `/eiot-api/v1/groups/{id}` |
| DELETE | `/eiot-api/v1/groups/{id}` |
| POST | `/eiot-api/v1/groups/{id}/commands` — same payload as devices, response `List<CommandsResponsePayload>` |
| POST | `/eiot-api/v1/groups/{id}/members` (body `{"deviceId": "..."}`) |
| POST | `/eiot-api/v1/groups/{id}/members/{deviceId}/remove` |

---

## 7. Account

| Method | Path | Body |
|---|---|---|
| GET | `/eiot-api/v1/me` | — |
| PUT | `/eiot-api/v1/me` | profile data |
| PUT | `/eiot-api/v1/me/flags` | notification/consent preferences |
| POST | `/eiot-api/v1/me/clients` | push registration (`RegisterClientRequestPayload`) |
| POST | `/eiot-api/v1/users` | account registration |
| POST | `/eiot-api/v1/activations` | account activation |
| POST | `/eiot-api/v1/passwords` | password reset |
| POST | `/eiot-api/v1/pins` | PIN sending |
| POST | `/eiot-api/v1/support/contactme` | support form |
| GET | `/eiot-api/v1/localizedContent` | localized content |

---

## 8. MQTT (real-time state)

- Broker: `tcp://cloudprodmqtt.elica.com:1883`
- Credentials: `mqtt_usr` / `mqtt_psw` from the login response
- Client id: any (the app uses the `ANDROID_ID`)
- `cleanSession=false`, automatic reconnect, QoS 1 on subscribe
- Topic: **`v1/device/{cuid}/statusjson`**
- Payload (sometimes the hood sends an array; the app strips `[` and `]` before parsing):

```json
{ "connected": true, "dataModel": { "64": 1, "96": 75, "110": 2 } }
```

`dataModel` holds the capabilities in real time. It is the same dictionary used
by commands.

## 9. Direct Wi-Fi protocol (local)

Base: `http://192.168.1.1:80` (`https` if `sessionManager.useHttpsProtocol`).
All calls are JSON `POST`.

| Endpoint | Purpose |
|---|---|
| `/direct_ctrl_parameters` | commands and state read |
| `/direct_cfg_parameters` | configuration (`GET_CFG` / `SAVE_CFG`) |
| `/device_info` | device info (cuid, fw, model) |
| `/ntwk_parameters` | Wi-Fi network configuration |
| `/service_parameters` | service commands (Elica level password) |
| `/ssid_list` | network scan |

Full state read:

```json
{ "CMD": "GET_STATUS", "PAYLOAD": "ALL", "AUTH_PWD": "kPVXaU5^ED" }
```

Command:

```json
{ "CMD": "SET_COMMAND",
  "PAYLOAD": [ { "REFID": 110, "VALUE": 2 }, { "REFID": 96, "VALUE": 75 } ],
  "AUTH_PWD": "kPVXaU5^ED" }
```

`REFID` is the decimal capability code (`0x6E` → 110).
Response:

```json
{ "cuid": "...", "result": "OK", "payload": [ { "REFID": 110, "VALUE": 2 } ],
  "wifiStatus": "...", "error": null, "errorReason": null }
```

Passwords hardcoded in the APK:

- user level (`AUTH_PWD` for `/direct_cfg_parameters`, `/ntwk_parameters`): `yxB)6/Y6vG`
- Elica level (`/direct_ctrl_parameters`, `/service_parameters`): `kPVXaU5^ED`

---

## 10. Notes and open questions

- The path `PUT /devices/{id}/filters/{filterId}` is not used: the app updates
  the whole array with `PUT /devices/{id}/filters`.
- There is no certificate pinning: OkHttp is configured with defaults.
- Quotas/limits are not documented; the app polls manually, not continuously.
- Wi-Fi pairing uses `/ntwk_parameters` with `{"SSID","AUTH","PSW","SERVER_IP","SERVER_URL","SERVER_PORT","AUTH_PWD"}`.
