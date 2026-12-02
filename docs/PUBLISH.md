# Publishing on the Home Assistant Marketplace

This guide takes the project from a local folder to an integration installable
from the Home Assistant **Marketplace**. Everything needed is already in the
repository; only the GitHub and catalog steps are left.

The Marketplace catalog is the same `hacs/default` catalog used by HACS. The
Marketplace is built into Home Assistant **2026.11+**; older installations can
still install the repository through HACS.

---

## 1. What is already in place

```text
.
├── custom_components/elica_connect/     integration (brand/, translations/)
├── docs/                                SETUP.md, endpoints.md, protocol.md
├── tests/                               tests without Home Assistant
├── tools/                               elica_cli.py, make_icons.py, datamodel_map.py
├── .github/workflows/validate.yml       HACS action + hassfest
├── .gitignore                           excludes APK, decompiled/, logs, zip
├── hacs.json                            catalog metadata (still used by Marketplace)
├── LICENSE                              MIT
└── README.md
```

Marketplace requirements covered here:

- one integration in `custom_components/elica_connect/`;
- `manifest.json` with `domain`, `documentation`, `issue_tracker`, `codeowners`,
  `name`, `version`, and `categories`;
- a `hacs.json` with at least `name`;
- a `brand/` folder with at least `icon.png`;
- a complete `translations/en.json`;
- a public repository with a description, topics, and issues enabled;
- at least one **full GitHub release**;
- passing HACS action and hassfest checks.

Brand images live in `custom_components/elica_connect/brand/`:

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

---

## 3. Create the repository and upload the code

Create a **public** repository on GitHub called `ha-elica-local-connect`
(no automatic README, licence or `.gitignore`: those already exist).

If the folder is **not** a repository yet:

```bash
git init -b main
git add .
git commit -m "Elica Connect: Home Assistant integration for Elica hoods"
```

Then connect and upload it:

```bash
git remote add origin https://github.com/croccio/ha-elica-local-connect.git
git push -u origin main
```

Only the source code is published: `.gitignore` excludes `*.apk`,
`decompiled/`, `extracted/`, `*.zip`, logs and `__pycache__`. Check before
publishing:

```bash
git status --short | head -30
git ls-files | wc -l        # expected: a few dozen files
```

### Ready-made description and topics

Repository **Description** field (copy one of the two):

```text
Home Assistant integration (unofficial) for Elica Connect hoods: local Direct Wi-Fi and cloud control (REST + MQTT), fan/light/sensor entities and multi-model support.
```

```text
Unofficial Home Assistant integration for Elica Connect hoods: cloud (REST + MQTT) and local Direct Wi-Fi control, fan/light/sensor entities, multi-model support.
```

**Topics** — required by the catalog and by the HACS action
(`The repository has no valid topics`). On GitHub, open the repository page,
click the gear next to *About* and add at least one of these (all recommended):

```text
home-assistant
hacs
integration
elica
cooker-hood
```

The check passes with **any** topic present; the ones above also help
discovery. From the GitHub CLI:

```bash
gh repo edit croccio/ha-elica-local-connect \
  --add-topic home-assistant \
  --add-topic hacs \
  --add-topic integration \
  --add-topic elica \
  --add-topic cooker-hood
```

Topics are repository metadata: they are not stored in this repository, so a
git push alone will not add them.

---

## 4. Translations

Custom integrations **do not use `strings.json`**. The Marketplace and hassfest
read the finished files in `translations/`:

```text
custom_components/elica_connect/translations/
├── en.json     required, complete fallback
└── it.json     Italian
```

English is the default; Home Assistant selects the language from the instance
settings. Keep `en.json` complete and update both files when changing config
flow, services, issues or entity text.

---

## 5. Create the release

The Marketplace catalog requires at least one **full GitHub release**. A tag
alone is not enough.

The version in `manifest.json` must match the tag. The current version is
**1.0.4**:

```bash
# manifest.json: "version": "1.0.4"
git tag v1.0.4
git push origin v1.0.4
```

Then on GitHub: **Releases → Draft a new release** → tag `v1.0.4` → title
`1.0.4` → description → **Publish release**.

With `"zip_release": false` in `hacs.json`, the Marketplace downloads the
repository at the release tag. There is no need to attach a zip.

### Release notes

```markdown
Release 1.0.4 of the unofficial integration for Elica Connect hoods.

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
- English default and Italian localization
- Cloud state stays in sync after commands; fan boost levels are explicit
  presets and the light exposes color temperature where supported
- The light entity registers correctly on models with color temperature
  (Home Assistant requires COLOR_TEMP to stand alone, not BRIGHTNESS+COLOR_TEMP)
- The dashboard icon is tinted warm -> white -> light blue, so a cold light does
  not look off
- AirMatic is only exposed on models whose data model declares it

## Requirements
- Home Assistant 2024.8 or later
- Cloud: Elica account with the product linked
- Direct: Home Assistant must be able to reach the hood's access point

## Notes
Unofficial integration, not affiliated with Elica S.p.A. Protocol reconstructed
by decompiling the Elica Connect 3.2.0 app. The cloud API may change without notice.
```

---

## 6. Install from the Marketplace

The repository link uses a My Home Assistant redirect, so it works without
knowing the catalog status:

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration)

The link is:

```text
https://my.home-assistant.io/redirect/marketplace_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration
```

When the repository is not in the catalog yet, Home Assistant offers to add it
as a custom repository. Once it is in the catalog, users can install it without
the link.

A custom repository card can still show **icon not available** before the
repository is in the catalog: the Marketplace reads brand images through the
brands service, which only ingests catalog entries. The local
`custom_components/elica_connect/brand/` assets are already valid; the icon
appears after catalog inclusion and the next brands scan.

On **Home Assistant < 2026.11**, HACS can still install it as a custom
repository:

1. HACS → **Integrations**
2. ⋮ menu → **Custom repositories**
3. URL `https://github.com/croccio/ha-elica-local-connect`, category
   **Integration** → Add
4. Search for **Elica Connect** → **Download**
5. Restart Home Assistant

---

## 7. Get into the Marketplace catalog

Users can always install the repository from the link. To appear in the
catalog without a link, open a pull request against
[`hacs/default`](https://github.com/hacs/default):

1. Fork `hacs/default` and create a branch from `master`.
2. Add this line to the JSON list in the `integration` file, in alphabetical
   order:
   ```json
   "croccio/ha-elica-local-connect"
   ```
3. Open the pull request from your personal account, not an organization.
4. Fill in the template with:
   - a link to the latest full release;
   - a link to a passing HACS action run without ignored checks;
   - a link to a passing hassfest run.

Before opening the PR, make sure all catalog checks pass:

| Check | Requirement |
|---|---|
| Brands | `brand/icon.png` in the integration folder |
| Manifest | `domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version`, `categories` |
| HACS validation | HACS action green |
| HACS manifest | `hacs.json` with at least `name` |
| Archived | repository not archived |
| Releases | at least one full release |
| Owner | you own the repository |
| Repository | description, issues enabled, topics |

The review can take time. A repository with small problems is marked as draft:
fix them and mark it ready again. An incomplete or inaccurate PR is closed
without notice.

---

## 8. Updates

1. Change the code.
2. Bump `"version"` in `manifest.json` (for example `1.0.5`).
3. Commit, tag and publish a new full release:
   ```bash
   git add -A && git commit -m "Fix: ..."
   git tag v1.0.5 && git push origin main --tags
   ```
4. Create the GitHub release with the same tag.
5. The catalog is refreshed on its next scheduled scan. HACS also shows the
   update to users on older Home Assistant versions.

---

## 9. Checks before publishing

```bash
python3 -m unittest discover -s tests -v      # the full test suite
python3 -m py_compile custom_components/elica_connect/*.py tools/*.py
python3 -c "import json,glob;[json.load(open(p)) for p in glob.glob('custom_components/elica_connect/**/*.json',recursive=True)]"
test ! -f custom_components/elica_connect/strings.json && echo "no strings.json: OK"
grep -rn "YOUR_GITHUB_USERNAME\|john-doe" . --include="*.json" --include="*.md" | grep -v PUBLISH.md
```

The last command must print nothing: it means no placeholders are left.
