# Pubblicare il progetto su GitHub e HACS

Questa guida porta il progetto da cartella locale a integrazione installabile da
HACS. Tutto ciò che serve è già nel repository; restano da fare solo i passaggi
GitHub.

---

## 1. Cosa è già pronto

```
.
├── custom_components/elica_connect/     integrazione (con brand/ e translations/)
├── docs/                                SETUP.md, endpoints.md, protocol.md
├── tests/                               test senza Home Assistant
├── tools/                               elica_cli.py, make_icons.py, datamodel_map.py
├── .github/workflows/validate.yml       HACS action + hassfest
├── .gitignore                           esclude APK, decompiled/, log, zip
├── hacs.json                            metadati per HACS
├── LICENSE                              MIT
└── README.md
```

Icone brand presenti in `custom_components/elica_connect/brand/`:

| File | Dimensioni | Uso |
|---|---|---|
| `icon.png` | 256×256 | icona dell'integrazione |
| `icon@2x.png` | 512×512 | versione retina |
| `logo.png` | 512×256 | logo orizzontale |
| `logo@2x.png` | 1024×512 | logo retina |

Si rigenerano con `python3 tools/make_icons.py` (nessuna dipendenza esterna).

---

## 2. Nome utente e URL (già impostati)

`manifest.json` e i badge del README puntano già a **`croccio/ha-elica-local-connect`**.
Se cambi nome al repository, aggiorna questi tre campi:

```bash
grep -n "github.com" custom_components/elica_connect/manifest.json
```

```json
"codeowners": ["@croccio"],
"documentation": "https://github.com/croccio/ha-elica-local-connect",
"issue_tracker": "https://github.com/croccio/ha-elica-local-connect/issues"
```

## 3. Crea il repository e carica il codice

Crea un repository **pubblico** su GitHub chiamato `ha-elica-local-connect`
(niente README, licenza o .gitignore automatici: ci sono già).

Se la cartella **non** è ancora un repository:

```bash
git init -b main
git add .
git commit -m "Elica Connect: integrazione Home Assistant per cappe Elica"
```

Poi collega e carica (scegli una delle due):

```bash
# HTTPS + token (consigliato se non hai chiavi SSH)
git remote add origin https://github.com/croccio/ha-elica-local-connect.git
git push -u origin main

# oppure SSH
git remote add origin git@github.com:croccio/ha-elica-local-connect.git
git push -u origin main
```

Cosa finisce su GitHub: solo il codice (`.gitignore` esclude `*.apk`,
`decompiled/`, `extracted/`, `*.zip`, log e `__pycache__`). Controlla prima di
pubblicare:

```bash
git status --short | head -30
git ls-files | wc -l        # atteso: poche decine di file
```

### Descrizione e topics pronti

Campo **Description** del repository (copia una delle due):

```
Integrazione Home Assistant (non ufficiale) per cappe Elica Connect: controllo locale Direct Wi-Fi e cloud (REST + MQTT), entità fan/luce/sensori e supporto multi-modello.
```

```
Unofficial Home Assistant integration for Elica Connect hoods: cloud (REST + MQTT) and local Direct Wi-Fi control, fan/light/sensor entities, multi-model support.
```

**Topics** — obbligatori per l'azione HACS (`The repository has no valid topics`):
su GitHub, nella pagina del repository, clicca l'ingranaggio accanto a *About* e
aggiungi almeno uno di questi (consigliati tutti):

```
home-assistant
hacs
integration
elica
cooker-hood
```

Il controllo passa con **qualsiasi** topic presente; quelli sopra aiutano anche
la ricerca.

### Note di release (v1.0.0)

```markdown
Prima release pubblica dell'integrazione non ufficiale per le cappe Elica Connect.

## Cosa fa
- **Cloud**: login con l'account Elica, comandi via REST e stato in tempo reale via MQTT
- **Direct WiFi**: controllo locale via HTTP su 192.168.1.1, senza cloud
- Configurazione guidata: CUID → credenziali dell'access point → verifica, con provisioning
  della Wi-Fi di casa direttamente da Home Assistant
- Entità: ventola (3-4 velocità, boost, auto, airmatic), luce, switch, timer, preset,
  reset filtri, sensori (filtri, allarmi, qualità aria, temperatura, umidità)
- Multi-modello: le entità nascono dal data model dichiarato dalla cappa
- Servizi: `set_capability`, `set_preset`, `set_timer`, `reset_filter`,
  `set_auto_light_pause`, `save_support_data`

## Requisiti
- Home Assistant 2024.8 o superiore
- Cloud: account Elica con il prodotto associato
- Direct: Home Assistant deve raggiungere l'access point della cappa

## Note
Integrazione non ufficiale, non affiliata a Elica S.p.A. Protocollo ricostruito
decompilando l'app Elica Connect 3.2.0. L'API cloud può cambiare senza preavviso.
```

---

## 4. Crea la prima release (serve a HACS)

La versione in `manifest.json` deve corrispondere al tag.

```bash
# manifest.json: "version": "1.0.0"
git tag v1.0.0
git push origin v1.0.0
```

Poi su GitHub: **Releases → Draft a new release** → tag `v1.0.0` → titolo
`1.0.0` → descrizione (cloud + Direct, entità, note) → **Publish release**.

Con `"zip_release": false` in `hacs.json`, HACS scarica il repository al tag:
non serve allegare zip.

---

## 5. Installazione via HACS (custom repository)

1. HACS → **Integrazioni**
2. menu ⋮ → **Custom repositories**
3. URL: `https://github.com/croccio/ha-elica-local-connect`
4. Categoria: **Integration** → Aggiungi
5. Cerca **Elica Connect** → **Download**
6. Riavvia Home Assistant
7. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Elica Connect*
   e segui `docs/SETUP.md`

---

## 6. Entrare nello store HACS predefinito

Requisiti (tutti già soddisfatti tranne i primi due, che dipendono da GitHub):

- repository **pubblico** con almeno una release;
- `hacs.json` valido (presente);
- `manifest.json` con `version`, `codeowners`, `documentation`, `issue_tracker`;
- icone brand in `custom_components/elica_connect/brand/`;
- README con istruzioni;
- licenza;
- workflow **Validate** verde (HACS action + hassfest).

Passi:

1. Verifica che l'action sia verde: scheda **Actions** del repository.
2. Fai una PR su <https://github.com/hacs/default> aggiungendo una riga al file
   `integration`, in ordine alfabetico:
   ```
   croccio/ha-elica-local-connect
   ```
3. Attendi la review. Se l'action HACS segnala problemi, il log dice esattamente
   cosa manca.

---

## 7. Aggiornamenti successivi

1. Modifica il codice.
2. Aggiorna `"version"` in `manifest.json` (es. `1.0.1`).
3. Commit, tag e release:
   ```bash
   git add -A && git commit -m "Fix: ..."
   git tag v1.0.1 && git push origin main --tags
   ```
4. Crea la release su GitHub con lo stesso tag.

HACS mostrerà l'aggiornamento agli utenti.

---

## 8. Controlli prima di pubblicare

```bash
python3 -m unittest discover -s tests -v      # 50 test
python3 -m py_compile custom_components/elica_connect/*.py tools/*.py
python3 -c "import json,glob;[json.load(open(p)) for p in glob.glob('custom_components/elica_connect/**/*.json',recursive=True)]"
grep -rn "TUO_USERNAME_GITHUB\|mario-rossi" . --include="*.json" --include="*.md" | grep -v PUBLISH.md
```

L'ultimo comando non deve stampare nulla: significa che non sono rimasti
segnaposto.
