# Elica Connect per Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Validate](https://github.com/croccio/ha-elica-local-connect/actions/workflows/validate.yml/badge.svg)](https://github.com/croccio/ha-elica-local-connect/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.8%2B-41BDF5.svg)](https://www.home-assistant.io)

Integrazione **non ufficiale** per le cappe smart **Elica Connect** (app
`com.replyconnect.elica`). Permette di comandare la cappa da Home Assistant in
due modi indipendenti: tramite il **cloud Elica** oppure **in locale**, sulla
rete della cappa.

Il protocollo è stato ricostruito decompilando l'APK 3.2.0: endpoint, formati e
modelli sono documentati in [`docs/endpoints.md`](docs/endpoints.md) e
[`docs/protocol.md`](docs/protocol.md).

> **English**: unofficial Home Assistant integration for Elica Connect cooker
> hoods. Two transports: **cloud** (REST + MQTT, remote access, presets and
> filters) and **local Direct Wi-Fi** (HTTP to the hood's access point, no cloud).
> Setup guides: [`docs/SETUP.md`](docs/SETUP.md) (Italian) ·
> [`docs/PUBLISH.md`](docs/PUBLISH.md) (release process).

---

## Indice

- [Le due modalità](#le-due-modalità)
- [Funzioni ed entità](#funzioni-ed-entità)
- [Installazione](#installazione)
- [Avvio rapido](#avvio-rapido)
- [Configurazione Wi-Fi della cappa](#configurazione-wi-fi-della-cappa)
- [Modelli supportati](#modelli-supportati)
- [Servizi](#servizi)
- [Diagnostica e segnalazioni](#diagnostica-e-segnalazioni)
- [Limiti noti](#limiti-noti)
- [Strumenti di sviluppo](#strumenti-di-sviluppo)
- [Licenza e marchi](#licenza-e-marchi)

---

## Le due modalità

|  | **Cloud** | **Direct WiFi** |
|---|---|---|
| Canale | REST `cloudprod.elica.com` + MQTT | HTTP `192.168.1.1` |
| Internet | richiesto | non richiesto |
| Dove deve stare HA | ovunque | sulla rete della cappa |
| Modo nell'app Elica | *Elica Cloud* | *Elica Direct* |
| Preset, filtri, stato push | sì | no (polling) |
| Configura la Wi-Fi della cappa da HA | sì | sì |

Si sceglie durante l'aggiunta dell'integrazione. Guida completa con
prerequisiti di rete e risoluzione problemi: [`docs/SETUP.md`](docs/SETUP.md).

## Funzioni ed entità

| Funzione | Entità HA | Cloud | Direct |
|---|---|:--:|:--:|
| Ventola (3-4 velocità, boost, auto, airmatic) | `fan` | ✅ | ✅ |
| Luce (intensità, effetti sui modelli SNAP) | `light` | ✅ | ✅ |
| Luce automatica | `switch` | ✅ | ✅ |
| Modalità pulizia | `switch` | ✅ | ✅ |
| Avvisi filtro | `switch` | ✅ | ✅ |
| Modalità silenziosa / collegamento (SNAP) | `switch` | ✅ | ✅ |
| Timer ventola, colore luce, luce ambiente, LED | `number` | ✅ | ✅ |
| Modalità operativa (SNAP) | `select` | ✅ | ✅ |
| Preset dell'account | `select` | ✅ | – |
| Reset filtro | `button` | ✅ | – |
| Salva dati di supporto | `button` | ✅ | ✅ |
| Efficienza filtri, allarmi, aria, temperatura, umidità | `sensor` | ✅ | ✅ |
| Connessione cappa / MQTT | `binary_sensor` | ✅ | ✅ |

Le entità nascono dal **data model** dichiarato dalla cappa (`dataModelIdx`): se
un modello non ha una funzione, l'entità non viene creata. Nessun profilo
hardcoded per modello.

## Installazione

### HACS (consigliata)

1. HACS → **Integrazioni** → menu ⋮ → **Custom repositories**
2. URL: `https://github.com/croccio/ha-elica-local-connect`
3. Categoria: **Integration** → Aggiungi
4. Cerca **Elica Connect** → **Download**
5. Riavvia Home Assistant

### Manuale

1. Copia `custom_components/elica_connect/` in `<config>/custom_components/`
2. Riavvia Home Assistant
3. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Elica Connect*

Requisiti: Home Assistant **2024.8+**; per il cloud accesso in uscita a
`cloudprod.elica.com:443` e `cloudprodmqtt.elica.com:1883`.

## Avvio rapido

### Cloud

1. *Aggiungi integrazione → Elica Connect → **Account Elica (cloud)***
2. Email e password dell'app → **Invia**
3. Seleziona i prodotti da gestire → **Invia**

Il prodotto deve essere già associato all'account e **online** nell'app.
Se non compare, è in modalità *Elica Direct*: usa l'altra modalità.

### Direct WiFi

1. Metti la cappa in configurazione (tasto Wi-Fi ~3 s)
2. *Aggiungi integrazione → Elica Connect → **Direct WiFi (AP 192.168.1.1)***
3. Inserisci il **CUID**: la schermata mostra SSID e password dell'AP
4. Collega HA a quella rete e premi **Invia** per la verifica
5. Inserisci l'indirizzo (`192.168.1.1` o l'IP di LAN) e salva

## Configurazione Wi-Fi della cappa

La cappa crea un access point **protetto**: le credenziali si calcolano dal CUID
(come fa l'app).

```
SSID     = "ELICA_" + primi 4 caratteri del CUID
password = resto del CUID

esempio: CUID A1B2C3D4E5F6  →  SSID ELICA_A1B2  ·  password C3D4E5F6
```

Durante la configurazione HA mostra questi valori e il comando pronto per HA OS:

```bash
ha network update wlan0 --wifi-ssid "ELICA_A1B2" --wifi-psk "C3D4E5F6"
```

Un'integrazione non può cambiare rete all'host: il collegamento va fatto da
*Impostazioni → Sistema → Rete* o con il comando sopra.

Dalla stessa schermata puoi anche **provisionare la Wi-Fi di casa**: la cappa
riceve SSID e password, si collega e HA attende lo stato. È lo stesso flusso
dell'app.

## Modelli supportati

L'integrazione non dipende dal modello: usa gli schemi capability inclusi
nell'APK (`DM2`…`DM10`, `DM16` per i dispositivi SNAP). Copre quindi le famiglie
presenti nell'app: HIDDEN, SUPER PLAT, OPEN SUITE, GETUP, LULLABY, ILLUSION,
SKYDOME, ADÉLE, ELEMENT, HAIKU, BOXIN, LANE, MAJESTIC, NEAT, OM AIR, PLAT,
RULES, STRIPE, STRIPE LUX, più i purificatori SNAP.

Se una cappa espone codici non previsti, l'integrazione lo segnala e crea
comunque entità generiche:

- avviso in **Impostazioni → Riparazioni**;
- attributi `data_model_dedotto` e `capability_non_mappate` sulle entità;
- pulsante **Salva dati di supporto** per esportare i codici.

## Servizi

| Servizio | Descrizione | Cloud | Direct |
|---|---|:--:|:--:|
| `elica_connect.set_capability` | invia qualsiasi codice (`{"64":1,"110":2}`) | ✅ | ✅ |
| `elica_connect.set_preset` | applica un preset | ✅ | – |
| `elica_connect.set_timer` | timer ventola (minuti) | ✅ | ✅ |
| `elica_connect.reset_filter` | azzera la saturazione filtro | ✅ | – |
| `elica_connect.set_auto_light_pause` | finestra senza luce automatica | ✅ | – |
| `elica_connect.save_support_data` | esporta un JSON di supporto | ✅ | ✅ |

```yaml
service: elica_connect.set_capability
data:
  device: "Cucina"      # nome, id o cuid
  capabilities:
    "64": 1
    "110": 2
    "96": 80
```

## Diagnostica e segnalazioni

- *Integrazione → **Scarica diagnostica***: stato, capability, trasporto, e il
  blocco `data_model_recovery` con i comandi per recuperare i dati mancanti.
- Pulsante **Salva dati di supporto** sul dispositivo: crea
  `elica_connect_support_<data>.json` nella cartella di configurazione e mostra
  una notifica con il percorso. Contiene solo codici numerici, nessuna
  credenziale.
- Log: *Impostazioni → Sistema → Log*, filtro `custom_components.elica_connect`.

## Limiti noti

- API non ufficiale: può cambiare senza preavviso.
- Cloud: richiede internet e un account con il prodotto associato.
- Direct: Home Assistant deve raggiungere la cappa (travel router, seconda
  scheda Wi-Fi o dongle USB). In Direct l'AP è protetto: vedi la formula sopra.
- Non sono replicati: aggiornamento firmware, form di supporto, manuali PDF,
  statistiche SNAP.
- **MQTT locale senza cloud non supportato**: il protocollo cappa↔cloud è
  binario e proprietario, con topic di comando protetti da ACL. La modalità
  locale offerta è quella Direct (HTTP), pubblica e stabile.

## Strumenti di sviluppo

Il repository include un CLI senza dipendenze per validare gli endpoint:

```bash
python3 tools/elica_cli.py login            # sessione in ~/.config/elica (0600)
python3 tools/elica_cli.py devices          # id, cuid, prf, dataModelIdx
python3 tools/elica_cli.py probe            # verifica gli endpoint GET
python3 tools/elica_cli.py direct probe     # con il PC sull'AP della cappa
python3 tools/elica_cli.py discover         # cerca la cappa in LAN, prova le porte
```

Test (non richiedono Home Assistant):

```bash
python3 -m unittest discover -s tests -v
```

Icone brand rigenerabili con `python3 tools/make_icons.py`.

## Licenza e marchi

Rilasciata con licenza [MIT](LICENSE).

Integrazione indipendente, **non affiliata** a Elica S.p.A. né a Reply Connect.
Il nome e il logo Elica sono marchi dei rispettivi titolari e sono usati solo per
identificare il prodotto con cui l'integrazione funziona.
