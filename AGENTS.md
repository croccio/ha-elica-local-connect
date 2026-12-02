# AGENTS.md

Home Assistant custom integration for Elica Connect hoods. Python, no build
step. Runtime requirements: Home Assistant 2024.8+ and `paho-mqtt`; tests and
`tools/` use only the standard library.

## Commands

Run from the repo root:

```bash
python3 -m unittest discover -s tests -v          # full suite, under 1s
python3 -m unittest tests/test_integration_logic.py -v
python3 -m unittest tests/test_integration_logic.py -k test_mappa_indici -v
python3 -m py_compile custom_components/elica_connect/*.py tools/*.py
```

`python3 -m unittest discover -s tests -v` is the authoritative check. CI
(`.github/workflows/validate.yml`) runs only HACS + hassfest, not the tests.

`tools/elica_cli.py` is a manual endpoint/debug CLI and talks to the real
cloud or hood; it is not needed for normal development. `tests/test_cli_mock.py`
exercises it against a local fake HTTP server.

## Architecture

- `custom_components/elica_connect/__init__.py` — config-entry setup; picks
  cloud vs Direct transport, starts one coordinator per device and the shared
  MQTT client, registers services.
- `coordinator.py` — merges cloud REST/MQTT or Direct HTTP state into
  `ElicaDeviceState`; entity platforms read from it.
- `api.py` (cloud REST), `mqtt_client.py` (cloud push), `direct.py` (hood HTTP
  at `192.168.1.1`) — the three I/O paths.
- `datamodel.py` + `datamodel/DM*.json` — resolve the device's `dataModelIdx`
  to its capabilities. Entities are created only for capabilities the model
  declares; do not add per-model entity lists. Unknown codes are kept as
  generic entities and reported through the `schema_inferred` /
  `unknown_capabilities` repair issue.
- Platform files (`fan.py`, `light.py`, `sensor.py`, …) are HA entity classes
  driven by the data model, not by model name.

## Conventions and gotchas

- `tests/test_integration_logic.py` stubs Home Assistant in `sys.modules`
  before importing the integration. If you add a new HA import, add its stub in
  `install_stubs()` or the whole suite fails at import time.
- `attributes.py` (`NAME_BY_CODE`) and `tools/datamodel_map.py` mirror the APK
  data models and are marked generated. Keep capability codes consistent across
  them and `const.py`; don't invent codes.
- `TRANSPORT_CLOUD` and `TRANSPORT_DIRECT` are independent: cloud-only features
  (presets, filter reset) must remain unavailable/guarded for Direct.
- `BASIC_AUTH`, `DIRECT_LEVEL_PASSWORD` and `DIRECT_USER_PASSWORD` are protocol
  constants extracted from the Android app, not user secrets. Do not move them
  to config and do not log them.
- All documentation, code comments/docstrings and user-facing strings are in
  English. `translations/it.json` is the Italian locale and must stay Italian;
  Home Assistant selects the language from the instance settings automatically.
  Localize entity names with `translation_key` (see `entity.py`).
- Strings exist in `strings.json` and `translations/{en,it}.json`; update all
  three when changing config/options flow text.
- Release flow is in `docs/PUBLISH.md`: bump `version` in
  `custom_components/elica_connect/manifest.json`, tag `vX.Y.Z`, publish the
  GitHub release. `hacs.json` uses `zip_release: false`.

## Ignore

`.idea/`, `*.iml`, `Elica+Connect_*.apk`, `decompiled/`, `extracted/`, and
`*.zip` are IDE metadata or APK-analysis artifacts. Don't treat them as source
or edit them; the decompiled tree is only reference material.
