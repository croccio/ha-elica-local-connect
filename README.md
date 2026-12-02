# Elica Connect per Home Assistant

Integrazione non ufficiale per le cappe smart Elica (app **Elica Connect**,
`com.replyconnect.elica`). Protocollo ricostruito decompilando l'APK 3.2.0:
endpoint e formati sono in [`docs/endpoints.md`](docs/endpoints.md) e
[`docs/protocol.md`](docs/protocol.md).

Non è affiliata a Elica S.p.A. né a Reply Connect. Il nome e il logo Elica sono
marchi dei rispettivi titolari e sono usati solo per identificare il prodotto
con cui l'integrazione funziona.

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Validate](https://github.com/croccio/elica-connect-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/croccio/elica-connect-ha/actions/workflows/validate.yml)

**Guida completa di installazione e configurazione: [`docs/SETUP.md`](docs/SETUP.md).**
**Pubblicazione su GitHub/HACS: [`docs/PUBLISH.md`](docs/PUBLISH.md).**

## Le due modalità

| | Cloud | Direct WiFi |
|---|---|---|
| Come parla alla cappa | REST + MQTT | HTTP verso `192.168.1.1` |
| Internet | richiesto | non richiesto |
| HA deve stare sulla rete della cappa | no | sì |
| Configura la Wi-Fi della cappa da HA | – | sì (come l'app) |
| Preset, filtri, stato push | sì | no (polling) |

Si scelgono durante l'aggiunta dell'integrazione; i dettagli passo passo, i
prerequisiti di rete e la risoluzione dei problemi sono in
[`docs/SETUP.md`](docs/SETUP.md).

## Cosa espone

| Funzione | Entità HA |
|---|---|
| Ventola | `fan` con 3-4 velocità, boost/intensivo, automatico, airmatic |
| Luce | `light` con intensità; effetti colore sui modelli SNAP |
| Luce automatica | `switch` |
| Modalità pulizia | `switch` |
| Avvisi filtro | `switch` |
| Modalità silenziosa / collegamento (SNAP) | `switch` |
| Timer ventola 1 e 2 | `number` (minuti) |
| Temperatura colore luce, luce ambiente | `number` (0-100) |
| Intensità LED (SNAP) | `number` (0-15) |
| Modalità operativa (SNAP) | `select` |
| Preset dell'account | `select` (solo cloud) |
| Reset filtro grassi/carbone | `button` (solo cloud) |
| Salva dati di supporto | `button` |
| Efficienza filtri | `sensor` % |
| Allarmi, qualità aria, temperatura, umidità, IAQ, errori | `sensor` |
| Connessione cappa, MQTT | `binary_sensor` diagnostici |

Servizi: `elica_connect.set_capability`, `set_preset`, `set_timer`,
`reset_filter`, `set_auto_light_pause`, `save_support_data`.

## Installazione rapida

### HACS

1. HACS → Integrazioni → ⋮ → *Custom repositories*
2. URL del repository, categoria **Integration** → Aggiungi
3. Installa **Elica Connect** → riavvia Home Assistant

### Manuale

1. Copia `custom_components/elica_connect/` in `<config>/custom_components/`.
2. Riavvia Home Assistant.
3. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Elica Connect*.
4. Scegli **Account Elica (cloud)** oppure **Direct WiFi (AP 192.168.1.1)**.

Dettagli, prerequisiti e problemi tipici: [`docs/SETUP.md`](docs/SETUP.md).

## Come funziona

```
custom_components/elica_connect/
  api.py           REST cloud (login, device, comandi, filtri, preset)
  direct.py        protocollo locale /direct_ctrl_parameters
  mqtt_client.py   paho-mqtt per il push di stato dal cloud
  coordinator.py   stato per device, merge REST/MQTT, invio ottimistico
  datamodel/       schemi capability di tutti i modelli (dall'APK)
  fan/light/...    entità generate in base al data model del device
```

L'integrazione non ha un profilo per modello: legge `dataModelIdx` dal device e
carica lo schema corrispondente (`DM2`…`DM10`, `DM16` per i SNAP). Le entità
esistono solo se la capability è presente nello schema.

Aggiornamento: push MQTT nel cloud, polling nel Direct (default 60 s,
configurabile).

## Strumento di validazione

`tools/elica_cli.py` (solo libreria standard) verifica gli endpoint con il
proprio account:

```bash
python3 tools/elica_cli.py login                 # sessione in ~/.config/elica (0600)
python3 tools/elica_cli.py devices               # id, cuid, prf, dataModelIdx
python3 tools/elica_cli.py status "Cucina"       # stato completo
python3 tools/elica_cli.py probe                 # verifica gli endpoint GET
python3 tools/elica_cli.py set "Cucina" 110=2 96=80
python3 tools/elica_cli.py mqtt --seconds 120    # ascolto push del cloud
python3 tools/elica_cli.py discover              # cerca la cappa in LAN e prova la porta 80/443
python3 tools/elica_cli.py direct probe          # con il PC sull'AP della cappa
python3 tools/elica_cli.py direct status
python3 tools/elica_cli.py direct set 96=100
python3 tools/elica_cli.py export                # dump sanitizzato per segnalazioni
```

`discover` risponde alla domanda "in modalità cloud il server locale è ancora
raggiungibile?": stampa la tabella ARP, evidenzia la cappa per MAC (`58:2a:bd:…`)
e verifica `/device_info` sulle porte 80 e 443.

## Se il modello non viene riconosciuto

Il trasporto Direct non dichiara il `dataModelIdx`: l'integrazione lo deduce
confrontando i codici (`REFID`) con gli schemi in `datamodel/`.

- avviso in **Riparazioni** con i codici non mappati;
- pulsante **Salva dati di supporto** sul dispositivo: crea il JSON nella
  cartella di configurazione e mostra una notifica con il percorso;
- attributi su ogni entità: `data_model`, `data_model_dedotto`,
  `capability_non_mappate`;
- blocco `data_model_recovery` in *Scarica diagnostica*, con i comandi esatti.

## Limiti noti

- API non ufficiale: può cambiare senza preavviso.
- Il cloud richiede internet; il Direct richiede che HA raggiunga la cappa
  (travel router, seconda scheda Wi-Fi o dongle USB).
- Firmware OTA, form di supporto e manuali PDF non sono replicati.
- Le statistiche SNAP non sono ancora mappate.
- **MQTT locale (senza cloud) non supportato**: il protocollo cappa↔cloud è
  binario e proprietario, con topic di comando protetti da ACL. La modalità
  locale documentata qui è quella Direct (HTTP), che è pubblica e stabile.

## Test

```bash
python3 -m unittest discover -s tests -v
```

I test non richiedono Home Assistant: usano stub per i moduli HA e un finto cloud
locale.
