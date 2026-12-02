# Elica Connect per Home Assistant — guida di configurazione

L'integrazione supporta **due modalità**, indipendenti tra loro. Si sceglie durante
l'aggiunta dell'integrazione e si possono anche avere entrambe configurate.

| | Cloud | Direct WiFi |
|---|---|---|
| Come parla alla cappa | REST + MQTT (internet) | HTTP verso `192.168.1.1` (rete locale) |
| Serve internet | sì | no |
| Dove deve stare HA | ovunque | sulla rete della cappa (vedi §4.2) |
| Cosa sblocca | tutto: preset, filtri, stato in tempo reale | comandi e stato, senza preset/filtri |
| Modo dell'app Elica | *Elica Cloud* | *Elica Direct* |

---

## 1. Requisiti

- Home Assistant **2024.8** o superiore.
- **Cloud**: account Elica con il prodotto associato; accesso in uscita a
  `cloudprod.elica.com:443` e `cloudprodmqtt.elica.com:1883`.
- **Direct**: rete che permetta a HA di raggiungere `192.168.1.1` (access point
  della cappa). Nessun accesso a internet richiesto.
- Se HA gira in una VM su Proxmox con firewall attivo, consentire le due
  destinazioni sopra (`qm config <vmid> | grep firewall`).

---

## 2. Installazione del componente

### HACS

1. HACS → Integrazioni → menu ⋮ → *Custom repositories*
2. URL del repository, categoria **Integration** → Aggiungi
3. Installa **Elica Connect**
4. Riavvia Home Assistant

### Manuale

1. Copia la cartella `custom_components/elica_connect` in
   `<config>/custom_components/elica_connect` (il file `manifest.json` deve
   trovarsi esattamente lì).
2. Riavvia Home Assistant (*Impostazioni → Sistema → Riavvia*).
3. Verifica in *Impostazioni → Dispositivi e servizi → Aggiungi integrazione*
   che compaia **Elica Connect**.

---

## 3. Modalità Cloud

### 3.1 Prima di iniziare (sull'app Elica)

1. Il prodotto deve essere **associato al tuo account** e visibile nell'app.
2. Deve risultare **online** (icona connessa), non solo configurato.
3. Se l'app mostra il prodotto solo in *Elica Direct*, non è nel cloud: in quel
   caso usa la modalità Direct (§4) oppure riconfiguralo in cloud dall'app.

Verifica rapida dell'account (opzionale, dal repository):

```bash
python3 tools/elica_cli.py login
python3 tools/elica_cli.py devices
```

### 3.2 Aggiunta in Home Assistant

1. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione*
2. Cerca **Elica Connect** → scegli **Account Elica (cloud)**
3. Inserisci:
   - **Email**: la stessa dell'app
   - **Password**: la stessa dell'app
   - **Identificativo app**: opzionale, lascia vuoto
4. Premi **Invia**: l'integrazione effettua il login e legge l'elenco dispositivi.
5. Nella schermata successiva seleziona uno o più prodotti da gestire → **Invia**.

L'entry viene creata e le entità compaiono entro pochi secondi.

### 3.3 Entità create (cloud)

| Entità | Tipo | Note |
|---|---|---|
| Ventola | `fan` | 3-4 velocità, boost, automatico, airmatic |
| Luce | `light` | intensità 0-100%; sui modelli SNAP anche effetti colore |
| Luce automatica | `switch` | solo se il modello espone `0x46` |
| Modalità pulizia | `switch` | |
| Avvisi filtro | `switch` | diagnostica |
| Timer ventola 1 / 2 | `number` | minuti |
| Temperatura colore, luce ambiente | `number` | % |
| Preset | `select` | i preset dell'account |
| Reset filtro | `button` | uno per filtro resettabile |
| Salva dati di supporto | `button` | diagnostica |
| Filtri grassi/carbone | `sensor` | % efficienza |
| Allarmi, qualità aria, temperatura, umidità, errori | `sensor` | secondo il modello |
| Connessione cappa | `binary_sensor` | diagnostica |
| MQTT connesso | `binary_sensor` | diagnostica, utile per capire se il push funziona |

### 3.4 Opzioni

*Integrazione → Configura → Intervallo di aggiornamento (secondi)*.
Il default è 60 s; il push MQTT rende comunque lo stato immediato.

### 3.5 Problemi tipici

| Messaggio | Causa | Rimedio |
|---|---|---|
| `Credenziali non valide` | email/password errate o account social | usa la password dell'app; se accedi con Apple/Google, imposta una password |
| `Impossibile contattare il cloud Elica` | rete o firewall | apri `cloudprod.elica.com:443` |
| `Nessun device associato all'account` | prodotto non associato, oppure è in modalità Direct | associa il prodotto dall'app (cloud) |
| Entità presenti ma stato fermo | MQTT bloccato | apri `cloudprodmqtt.elica.com:1883`; controlla il `binary_sensor` MQTT |

---

## 4. Modalità Direct WiFi

In questa modalità la cappa **è un access point**: `192.168.1.1`. HA deve poterla
raggiungere. Non usa internet e non passa dal cloud.

### 4.1 Mettere la cappa in Direct

Dall'app Elica: rimuovi il prodotto e riaggiungilo scegliendo **Elica Direct**;
oppure tieni premuto il **tasto Wi-Fi** della cappa (~3 s) finché il LED lampeggia.

L'access point della cappa **non è aperto**: SSID e password si ricavano dal CUID
(la stessa formula dell'app):

```
SSID     = "ELICA_" + primi 4 caratteri del CUID
password = resto del CUID

esempio: CUID A1B2C3D4E5F6
         SSID     ELICA_A1B2
         password C3D4E5F6
```

La configurazione in HA ti mostra questi valori e ti dà il comando pronto:

```bash
ha network update wlan0 --wifi-ssid "ELICA_A1B2" --wifi-psk "C3D4E5F6"
```

Un'integrazione **non può** cambiare la rete dell'host: il collegamento va fatto
da *Impostazioni → Sistema → Rete* oppure con il comando qui sopra (HA OS).

### 4.2 Rendere raggiungibile `192.168.1.1`

Scegli **una** di queste soluzioni.

**A. Travel router in bridge (consigliata, ~30 €)**
Il router si collega all'AP della cappa e la espone sulla tua LAN.
1. Nel travel router: modalità *repeater/WISP* verso `ELICA-xxxx`
2. La LAN del router deve essere **diversa** da `192.168.1.0/24` (es. `192.168.8.0/24`)
3. Aggiungi una rotta statica verso `192.168.1.0/24` via IP WAN del router,
   oppure usa il *port forwarding* verso `192.168.1.1:80`
4. In HA usa l'indirizzo raggiungibile (es. `192.168.8.2` se il router fa NAT)

**B. Seconda interfaccia Wi-Fi sull'host di HA**
- HA in VM: passa un **dongle USB Wi-Fi** alla VM (Proxmox → Hardware → Add →
  USB Device) e collegala all'AP della cappa con IP statico **senza gateway**
  (es. `192.168.1.50/24`) per non dirottare internet.
- HA in LXC: la Wi-Fi resta sull'host, che fa NAT verso il container.

**C. Cappa in cloud mode**: non è possibile. In cloud l'AP è spento: serve la
modalità Direct.

### 4.3 Verifica prima di configurare HA

Dal PC collegato alla stessa rete della cappa:

```bash
cd <cartella del repository>
python3 tools/elica_cli.py direct probe
python3 tools/elica_cli.py direct status
```

Deve uscire `risultato: OK` con la tabella `REFID / attributo / valore`.
Se il file `device_info` risponde ma `status` dà `NOT_AUTHORIZED`, aggiorna il
repository: la password di servizio è già corretta nelle versioni recenti.

### 4.4 Configurare la Wi-Fi della cappa dalla configurazione (opzionale)

Se la cappa è ancora in modalità configurazione (AP `ELICA-xxxx`), puoi darle le
credenziali della rete di casa direttamente da HA, come fa l'app:

1. Inserisci l'indirizzo dell'AP (`192.168.1.1`) e premi **Invia**.
2. Nella schermata **Cappa raggiungibile** scegli **Configura la rete Wi-Fi della cappa**.
3. La schermata mostra le reti viste dalla cappa; seleziona la tua (2,4 GHz, WPA2),
   inserisci la password e conferma. Se la rete non compare, scrivi il nome a mano.
4. HA invia `POST /ntwk_parameters` e attende fino a 40 secondi che la cappa
   riporti lo stato.
5. Esito:
   - **`CLOUD_CONNECTED`** → la cappa è online nel cloud: l'entry Direct non viene
     creata, aggiungi l'integrazione con **Account Elica (cloud)** (§3).
   - **`CONNECTED`** → la cappa è sulla tua rete ma non ha raggiunto il cloud:
     trova il suo IP e usa la modalità Direct con quell'indirizzo (§4.2, §4.5).
   - **nessuno stato** → la cappa ha accettato le credenziali ma non risponde più
     sull'AP: cerca il suo IP nella lista DHCP del router e usa quello.

Attenzione: dopo l'invio la cappa **lascia l'access point**. Se qualcosa va storto
e non trovi il suo IP, torna in modalità configurazione tenendo premuto il tasto
Wi-Fi per ~3 secondi.

### 4.5 Aggiunta in Home Assistant

1. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione* → **Elica Connect**
2. Scegli **Direct WiFi (AP 192.168.1.1)**
3. Inserisci il **CUID**: la schermata successiva mostra SSID e password dell'AP con
   il comando `ha network` già compilato
4. Collega Home Assistant a quella rete, poi premi **Invia** per la verifica
5. Se vuoi, configura subito la Wi-Fi di casa (vedi §4.4)
6. Inserisci l'indirizzo raggiungibile da HA:
   - `192.168.1.1` se HA è sulla rete della cappa
   - l'IP/NAT del travel router negli altri casi
4. L'integrazione legge `device_info` e `GET_STATUS` e mostra un riepilogo:
   CUID, PRF, numero di codici letti, schema più simile e codici non previsti
5. Premi **Invia** per salvare

### 4.6 Entità create (Direct)

Le stesse della modalità cloud **tranne**:

- `select` Preset (i preset sono dell'account cloud)
- `button` Reset filtro (i filtri sono dati cloud)
- `binary_sensor` MQTT connesso

Lo stato arriva in polling (default 60 s, configurabile). I comandi sono
ottimistici: l'interfaccia si aggiorna subito e riconferma al ciclo successivo.

### 4.7 Problemi tipici (Direct)

| Messaggio in HA | Causa | Rimedio |
|---|---|---|
| `Cappa non raggiungibile su quell'indirizzo.` | HA non arriva a `192.168.1.1` | verifica la rete (§4.2): ping/`curl http://IP/device_info` dal PC |
| `La cappa ha risposto ma non ha restituito lo stato delle funzioni.` | AP raggiungibile ma stato vuoto | la cappa è in cloud mode (AP spento o server limitato): mettila in Direct |
| `La cappa ha rifiutato la password di servizio` | firmware con password diversa | aggiorna l'integrazione; se persiste, apri una segnalazione con il pulsante *Salva dati di supporto* |
| Entità presenti ma comandi senza effetto | comando accettato ma non applicato | controlla in `direct status` se il valore cambia; se non cambia, la cappa ignora quel codice |

### 4.8 Limiti

- niente preset, filtri né telemetria cloud;
- se la LAN di casa è `192.168.1.0/24` c'è conflitto con l'AP della cappa: usa il
  travel router con una LAN diversa;
- il server locale è attivo solo in modalità Direct: in cloud risponde al massimo
  `device_info`.

---

## 5. Quale modalità scegliere

| Vuoi… | Modalità |
|---|---|
| comandarla anche fuori casa, con preset e filtri | **Cloud** |
| nessuna dipendenza da internet o dal cloud | **Direct** (+ travel router) |
| provarla subito senza hardware | **Cloud** |
| la cappa è in *Elica Direct* e non vuoi riconfigurarla | **Direct** |

Si possono configurare entrambe: in HA appariranno due entry e due dispositivi
distinti (uno per trasporto). Sconsigliato se la cappa è la stessa: usa una sola
modalità per evitare comandi duplicati.

---

## 6. Servizi disponibili

| Servizio | A cosa serve | Note |
|---|---|---|
| `elica_connect.set_capability` | invia qualsiasi codice (`{"64":1,"110":2}`) | funziona in entrambe le modalità |
| `elica_connect.set_preset` | applica un preset | solo cloud |
| `elica_connect.set_timer` | timer ventola (minuti) | cloud via endpoint, direct via capability |
| `elica_connect.reset_filter` | azzera la saturazione filtro | solo cloud |
| `elica_connect.set_auto_light_pause` | finestra senza luce automatica | solo cloud |
| `elica_connect.save_support_data` | crea un JSON di supporto e una notifica | entrambe |

Esempio:

```yaml
service: elica_connect.set_capability
data:
  device: "Cucina"          # nome, id o cuid
  capabilities:
    "64": 1
    "110": 2
    "96": 80
```

---

## 7. Se qualcosa non viene riconosciuto

Quando lo schema del modello è dedotto o restano codici sconosciuti:

1. compare un avviso in **Impostazioni → Riparazioni** con i codici non gestiti;
2. sul dispositivo c'è il pulsante **Salva dati di supporto**: crea
   `elica_connect_support_<data>.json` nella cartella di configurazione e mostra
   una notifica con il percorso;
3. in alternativa: *Elica Connect → Scarica diagnostica*.

Il file contiene solo codici numerici: nessuna credenziale, nessun seriale.

---

## 8. Rimozione e ripristino

- **Togliere l'integrazione**: *Dispositivi e servizi → Elica Connect → Elimina*.
  Non modifica la cappa.
- **Tornare in cloud** dopo un periodo in Direct: dall'app Elica riaggiungi il
  prodotto scegliendo *Elica Cloud*; poi elimina l'entry Direct in HA.
- **Riportare la cappa in Direct**: tasto Wi-Fi (~3 s), poi riconfigura dall'app.
