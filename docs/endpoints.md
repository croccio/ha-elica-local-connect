# Elica Connect — API non ufficiale

Ricavato dalla decompilazione di `Elica+Connect_3.2.0_APKPure.apk`
(`com.replyconnect.elica`, build di Reply Connect per Elica S.p.A.).

Due canali indipendenti:

| Canale | Base | Uso |
|---|---|---|
| Cloud | `https://cloudprod.elica.com/` | sempre disponibile, tutti i modelli |
| MQTT cloud | `tcp://cloudprodmqtt.elica.com:1883` | push dello stato dei device |
| Direct WiFi (locale) | `http://192.168.1.1:80` (o `https://`) | solo con il telefono/HA collegato all'AP della cappa |

Ambienti (da `ProdConfiguration` / `IotProdServerConfiguration` / `MqttProdConfiguration`):

```
prod REST   https://cloudprod.elica.com/
prod MQTT   tcp://cloudprodmqtt.elica.com:1883
dev  REST   https://clouddev.elica.com/
dev  MQTT   ssl://clouddevmqtt.elica.com:8883
```

---

## 1. Autenticazione

### POST `/eiot-api/v1/oauth/token`

`application/x-www-form-urlencoded`

| Campo | Valore |
|---|---|
| `scope` | `default` |
| `grant_type` | `password` |
| `username` | email account |
| `password` | password account |
| `app_uuid` | `ANDROID_ID` del telefono (16 hex). Qualsiasi stringa esadecimale va bene |

Risposta (`LoginResponsePayload`):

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

- L'header delle chiamate successive è `Authorization: <access_token>`
  (**senza** prefisso `Bearer`: l'header viene scritto così com'è,
  `HeadersInterceptor` non aggiunge nulla).
- `mqtt_usr` / `mqtt_psw` sono le credenziali del broker MQTT.
- Token in scadenza: `expires_in` secondi, ~12 h.

### Refresh

Stesso endpoint, `grant_type=refresh_token`:

```
grant_type=refresh_token&refresh_token=<refresh_token>&app_uuid=<android_id>
```

Non c'è un client secret: il "client" è l'app stessa (`scope=default`).

---

## 2. Device

### GET `/eiot-api/v1/devices`

Lista dei device dell'account. Ogni elemento è un `Device`:

```json
{
  "id": "1234",
  "cuid": "0210000000001",
  "type": "Hood",
  "prf": "PRF0172646A",
  "code12nc": null,
  "serialNumber": "SN...",
  "name": "Cucina",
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

Rinomina / aggiornamento metadati:

```json
{ "nickname": "Cucina", "timeZone": "Europe/Rome", "dataModelIdx": 7, ... }
```

### DELETE `/eiot-api/v1/devices/{id}`

Body richiesto: `{"password": "<password account>"}` (metodo `DELETE` con body).

### POST `/eiot-api/v1/devices`

Registrazione di un nuovo device (pairing):

```json
{ "code12nc": "...", "cuid": "...", "prf": "...", "serialNumber": "...", "type": "Hood" }
```

### PUT `/eiot-api/v1/devices/{id}` (SNAP)

Per i device `type: "Snap"` l'app usa un payload dedicato
(`UpdateSNAPRequestPayload`): `timeZone`, `type`, `nickname`, `configuration`
(`roomType`, `roomSize`, `roomHeater`).

---

## 3. Comandi (il cuore dell'app)

### POST `/eiot-api/v1/devices/{id}/commands`

```json
{
  "async": true,
  "capabilities": { "64": 1, "96": 75, "110": 2 },
  "name": "capabilities",
  "type": "<device.type, es. Hood / Snap>",
  "timeout": 30000
}
```

- `capabilities`: mappa **codice decimale → valore intero**. I codici sono gli
  stessi del data model (vedi `protocol.md`): `64` fan mode, `96` intensità luce,
  `110` velocità ventola, `128` filtro grassi, `160..172` per i modelli SNAP.
- `type` deve combaciare con `device.type`.
- Risposta (`CommandsResponsePayload`): `acknowledged`, `running`, `status`,
  `timedout`, `ts`, `id`, `name`, `device` (stato aggiornato).

### POST `/eiot-api/v1/devices/{id}/fanTimeout?timeout=<minuti>`

Timer di spegnimento ventola (minuti).

### POST `/eiot-api/v1/devices/{id}/setAutoLightPauseInterval?start=HH:mm&end=HH:mm`

Finestra in cui la luce automatica non si accende.

### POST `/eiot-api/v1/devices/{id}/setSnapTimer?start=HH:mm&end=HH:mm`

Timer programmato per i device SNAP.

### POST `/eiot-api/v1/devices/{id}/setTemperatureUnit?unit=C|F`

---

## 4. Filtri

| Metodo | Path | Note |
|---|---|---|
| GET | `/eiot-api/v1/devices/{id}/filters` | `FiltersInfoResponsePayload` |
| GET | `/eiot-api/v1/devices/{id}/installedFilters` | lista `Filter` |
| PUT | `/eiot-api/v1/devices/{id}/filters` | body `{"filters":[{"id","type","saturationAlert","installationDate","efficiencyAlertPercentage"}]}` |
| POST | `/eiot-api/v1/devices/{id}/resetFilter?filterId=<id>` | reset saturazione |
| POST | `/eiot-api/v1/devices/{id}/replaceFilter` | sostituzione con filtro acquistabile |
| POST | `/eiot-api/v1/devices/{id}/editSaturationAlertSettings?filterID=<id>&saturationAlert=<bool>&efficiencyAlertPercentage=<int>` | notifiche |

Oggetto `Filter`:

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

## 5. Preset

| Metodo | Path | Note |
|---|---|---|
| GET | `/eiot-api/v1/presets` | preset di sistema + custom |
| POST | `/eiot-api/v1/presets` | body `Preset` |
| DELETE | `/eiot-api/v1/presets?id=<id>` | |
| POST | `/eiot-api/v1/presets/start?id=<id>` | applica il preset |

`Preset`:

```json
{ "id": 2, "device": "1234", "name": "Cooking", "isCustom": false,
  "fields": { "64": 1, "71": 1, "96": 100, "97": 65, "100": 0, "110": 1 } }
```

`fields` è una mappa capability → valore, esattamente come `capabilities` dei comandi.

---

## 6. Gruppi (più cappe insieme)

| Metodo | Path |
|---|---|
| GET | `/eiot-api/v1/groups` |
| POST | `/eiot-api/v1/groups` (body `{"name": "...", "members": [{"deviceId": "..."}]}`) |
| GET | `/eiot-api/v1/groups/{id}` |
| PUT | `/eiot-api/v1/groups/{id}` |
| DELETE | `/eiot-api/v1/groups/{id}` |
| POST | `/eiot-api/v1/groups/{id}/commands` — stesso payload dei device, risposta `List<CommandsResponsePayload>` |
| POST | `/eiot-api/v1/groups/{id}/members` (body `{"deviceId": "..."}`) |
| POST | `/eiot-api/v1/groups/{id}/members/{deviceId}/remove` |

---

## 7. Account

| Metodo | Path | Body |
|---|---|---|
| GET | `/eiot-api/v1/me` | — |
| PUT | `/eiot-api/v1/me` | dati profilo |
| PUT | `/eiot-api/v1/me/flags` | preferenze notifiche/consensi |
| POST | `/eiot-api/v1/me/clients` | registrazione push (`RegisterClientRequestPayload`) |
| POST | `/eiot-api/v1/users` | registrazione account |
| POST | `/eiot-api/v1/activations` | attivazione account |
| POST | `/eiot-api/v1/passwords` | reset password |
| POST | `/eiot-api/v1/pins` | invio PIN |
| POST | `/eiot-api/v1/support/contactme` | form supporto |
| GET | `/eiot-api/v1/localizedContent` | contenuti localizzati |

---

## 8. MQTT (stato in tempo reale)

- Broker: `tcp://cloudprodmqtt.elica.com:1883`
- Credenziali: `mqtt_usr` / `mqtt_psw` dalla risposta di login
- Client id: qualunque (l'app usa l'`ANDROID_ID`)
- `cleanSession=false`, riconnessione automatica, QoS 1 in subscribe
- Topic: **`v1/device/{cuid}/statusjson`**
- Payload (a volte la cappa manda un array, l'app rimuove `[` e `]` prima del parse):

```json
{ "connected": true, "dataModel": { "64": 1, "96": 75, "110": 2 } }
```

`dataModel` sono le capability in tempo reale. È lo stesso dizionario dei comandi.

## 9. Protocollo Direct WiFi (locale)

Base: `http://192.168.1.1:80` (`https` se `sessionManager.useHttpsProtocol`).
Tutte le chiamate sono `POST` JSON.

| Endpoint | Scopo |
|---|---|
| `/direct_ctrl_parameters` | comandi e lettura stato |
| `/direct_cfg_parameters` | configurazione (`GET_CFG` / `SAVE_CFG`) |
| `/device_info` | info device (cuid, fw, modello) |
| `/ntwk_parameters` | configurazione rete Wi-Fi |
| `/service_parameters` | comandi di servizio (password livello Elica) |
| `/ssid_list` | scansione reti |

Lettura stato completa:

```json
{ "CMD": "GET_STATUS", "PAYLOAD": "ALL", "AUTH_PWD": "kPVXaU5^ED" }
```

Comando:

```json
{ "CMD": "SET_COMMAND",
  "PAYLOAD": [ { "REFID": 110, "VALUE": 2 }, { "REFID": 96, "VALUE": 75 } ],
  "AUTH_PWD": "kPVXaU5^ED" }
```

`REFID` è il codice decimale della capability (`0x6E` → 110).
Risposta:

```json
{ "cuid": "...", "result": "OK", "payload": [ { "REFID": 110, "VALUE": 2 } ],
  "wifiStatus": "...", "error": null, "errorReason": null }
```

Password hardcoded nell'APK:

- livello utente (`AUTH_PWD` per `/direct_cfg_parameters`, `/ntwk_parameters`): `yxB)6/Y6vG`
- livello Elica (`/direct_ctrl_parameters`, `/service_parameters`): `kPVXaU5^ED`

---

## 10. Note e incognite

- Il path `PUT /devices/{id}/filters/{filterId}` non è usato: l'app aggiorna
  l'intero array con `PUT /devices/{id}/filters`.
- Non è presente certificate pinning: OkHttp è configurato standard.
- Le quote/limiti non sono documentati; l'app fa polling manuale, non continuo.
- Il pairing Wi-Fi usa `/ntwk_parameters` con `{"SSID","AUTH","PSW","SERVER_IP","SERVER_URL","SERVER_PORT","AUTH_PWD"}`.
