# Publishing the project on GitHub and HACS

This guide takes the project from a local folder to an integration installable
from HACS. Everything you need is already in the repository; only the GitHub
steps are left to do.

---

## 1. What is already in place

```
.
├── custom_components/elica_connect/     integration (with brand/ and translations/)
├── docs/                                SETUP.md, endpoints.md, protocol.md
├── tests/                               tests without Home Assistant
├── tools/                               elica_cli.py, make_icons.py, datamodel_map.py
├── .github/workflows/validate.yml       HACS action + hassfest
├── .gitignore                           excludes APK, decompiled/, logs, zip
├── hacs.json                            metadata for HACS
├── LICENSE                              MIT
└── README.md
```

Brand icons in `custom_components/elica_connect/brand/`:

| File | Size | Purpose |
|---|---|---|
| `icon.png` | 256×256 | integration icon |
| `icon@2x.png` | 512×512 | retina version |
| `logo.png` | 512×256 | horizontal logo |
| `logo@2x.png` | 1024×512 | retina logo |

They are regenerated with `python3 tools/make_icons.py` (no external
dependencies).

---

## 2. Username and URLs (already set)

`manifest.json` and the README badges already point to
**`croccio/ha-elica-local-connect`**. If you rename the repository, update these
three fields:

```bash
grep -n "github.com" custom_components/elica_connect/manifest.json
```

```json
"codeowners": ["@croccio"],
"documentation": "https://github.com/croccio/ha-elica-local-connect",
"issue_tracker": "https://github.com/croccio/ha-elica-local-connect/issues"
```

## 3. Create the repository and upload the code

Create a **public** repository on GitHub called `ha-elica-local-connect`
(no automatic README, licence or .gitignore: those already exist).

If the folder is **not** a repository yet:

```bash
git init -b main
git add .
git commit -m "Elica Connect: Home Assistant integration for Elica hoods"
```

Then link and upload (pick one of the two):

```bash
# HTTPS + token (recommended if you have no SSH keys)
git remote add origin https://github.com/croccio/ha-elica-local-connect.git
git push -u origin main

# or SSH
git remote add origin git@github.com:croccio/ha-elica-local-connect.git
git push -u origin main
```

What ends up on GitHub: only the code (`.gitignore` excludes `*.apk`,
`decompiled/`, `extracted/`, `*.zip`, logs and `__pycache__`). Check before
publishing:

```bash
git status --short | head -30
git ls-files | wc -l        # expected: a few dozen files
```

### Ready-made description and topics

Repository **Description** field (copy one of the two):

```
Home Assistant integration (unofficial) for Elica Connect hoods: local Direct Wi-Fi and cloud control (REST + MQTT), fan/light/sensor entities and multi-model support.
```

```
Unofficial Home Assistant integration for Elica Connect hoods: cloud (REST + MQTT) and local Direct Wi-Fi control, fan/light/sensor entities, multi-model support.
```

**Topics** — required by the HACS action (`The repository has no valid topics`):
on GitHub, on the repository page, click the gear next to *About* and add at
least one of these (all of them are recommended):

```
home-assistant
hacs
integration
elica
cooker-hood
```

The check passes with **any** topic present; the ones above also help
discovery.

### Release notes (v1.0.1)

```markdown
Release 1.0.1 of the unofficial integration for Elica Connect hoods.

## What it does
- **Cloud**: login with the Elica account, commands via REST and real-time state via MQTT
- **Direct Wi-Fi**: local control via HTTP on 192.168.1.1, without the cloud
- Guided setup: CUID → access point credentials → verification, with provisioning
  of the home Wi-Fi directly from Home Assistant
- Entities: fan (3-4 speeds, boost, auto, airmatic), light, switches, timers, presets,
  filter reset, sensors (filters, alarms, air quality, temperature, humidity)
- Multi-model: entities are created from the data model declared by the hood
- Services: `set_capability`, `set_preset`, `set_timer`, `reset_filter`,
  `set_auto_light_pause`, `save_support_data`

## Requirements
- Home Assistant 2024.8 or later
- Cloud: Elica account with the product linked
- Direct: Home Assistant must be able to reach the hood's access point

## Notes
Unofficial integration, not affiliated with Elica S.p.A. Protocol reconstructed
by decompiling the Elica Connect 3.2.0 app. The cloud API may change without notice.
```

---

## 4. Create a release (HACS needs it)

The version in `manifest.json` must match the tag.

```bash
# manifest.json: "version": "1.0.1"
git tag v1.0.1
git push origin v1.0.1
```

Then on GitHub: **Releases → Draft a new release** → tag `v1.0.1` → title
`1.0.1` → description (cloud + Direct, entities, notes) → **Publish release**.

With `"zip_release": false` in `hacs.json`, HACS downloads the repository at the
tag: there is no need to attach a zip.

---

## 5. Installing via HACS (custom repository)

1. HACS → **Integrations**
2. ⋮ menu → **Custom repositories**
3. URL: `https://github.com/croccio/ha-elica-local-connect`
4. Category: **Integration** → Add
5. Search for **Elica Connect** → **Download**
6. Restart Home Assistant
7. *Settings → Devices & services → Add integration → Elica Connect*
   and follow `docs/SETUP.md`

---

## 6. Getting into the default HACS store

Requirements (all already met except the first two, which depend on GitHub):

- **public** repository with at least one release;
- valid `hacs.json` (present);
- `manifest.json` with `version`, `codeowners`, `documentation`, `issue_tracker`;
- brand icons in `custom_components/elica_connect/brand/`;
- README with instructions;
- licence;
- green **Validate** workflow (HACS action + hassfest).

Steps:

1. Check that the action is green: **Actions** tab of the repository.
2. Open a PR on <https://github.com/hacs/default> adding a line to the
   `integration` file, in alphabetical order:
   ```
   croccio/ha-elica-local-connect
   ```
3. Wait for the review. If the HACS action reports problems, the log says
   exactly what is missing.

---

## 7. Subsequent updates

1. Change the code.
2. Update `"version"` in `manifest.json` (e.g. `1.0.2`).
3. Commit, tag and release:
   ```bash
   git add -A && git commit -m "Fix: ..."
   git tag v1.0.2 && git push origin main --tags
   ```
4. Create the release on GitHub with the same tag.

HACS will show the update to users.

---

## 8. Checks before publishing

```bash
python3 -m unittest discover -s tests -v      # the full test suite
python3 -m py_compile custom_components/elica_connect/*.py tools/*.py
python3 -c "import json,glob;[json.load(open(p)) for p in glob.glob('custom_components/elica_connect/**/*.json',recursive=True)]"
grep -rn "YOUR_GITHUB_USERNAME\|mario-rossi" . --include="*.json" --include="*.md" | grep -v PUBLISH.md
```

The last command must print nothing: it means no placeholders are left.
