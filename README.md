# Elica Connect for Home Assistant

[![Marketplace](https://img.shields.io/badge/Marketplace-custom%20integration-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration)
[![Donate](https://img.shields.io/badge/Donate-PayPal-00457C?logo=paypal&logoColor=white)](https://www.paypal.com/donate/?hosted_button_id=T2ZM4UJSKJ5UL)
[![Validate](https://github.com/croccio/ha-elica-local-connect/actions/workflows/validate.yml/badge.svg)](https://github.com/croccio/ha-elica-local-connect/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.8%2B-41BDF5.svg)](https://www.home-assistant.io)

Unofficial Home Assistant integration for **Elica Connect** smart cooker hoods
(the `com.replyconnect.elica` app). It controls the hood from Home Assistant in
two independent ways: through the **Elica cloud** or **locally**, on the hood's
network.

The protocol was reconstructed by decompiling APK 3.2.0: endpoints, formats and
models are documented in [`docs/endpoints.md`](docs/endpoints.md) and
[`docs/protocol.md`](docs/protocol.md).

[![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration)

## Support the project

[![Donate with PayPal](https://img.shields.io/badge/Donate_with_PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/donate/?hosted_button_id=T2ZM4UJSKJ5UL)

If this integration is useful to you, you can support its development with a
PayPal donation.

<p align="center">
  <a href="https://www.paypal.com/donate/?hosted_button_id=T2ZM4UJSKJ5UL">
    <img src="assets/paypal-qr.png" alt="PayPal donation QR code" width="180">
  </a>
</p>

Scan the QR code or use the button above.

---

## Contents

- [The two modes](#the-two-modes)
- [Features and entities](#features-and-entities)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Hood Wi-Fi configuration](#hood-wi-fi-configuration)
- [Supported models](#supported-models)
- [Services](#services)
- [Diagnostics and reports](#diagnostics-and-reports)
- [Known limitations](#known-limitations)
- [Development tools](#development-tools)
- [License and trademarks](#license-and-trademarks)

---

## The two modes

|  | **Cloud** | **Direct Wi-Fi** |
|---|---|---|
| Channel | REST `cloudprod.elica.com` + MQTT | HTTP `192.168.1.1` |
| Internet | required | not required |
| Where HA must run | anywhere | on the hood's network |
| Mode in the Elica app | *Elica Cloud* | *Elica Direct* |
| Presets, filters, push state | yes | no (polling) |
| Configure the hood's Wi-Fi from HA | yes | yes |

You choose the mode when adding the integration. Full guide with network
prerequisites and troubleshooting: [`docs/SETUP.md`](docs/SETUP.md).

## Features and entities

| Feature | HA entity | Cloud | Direct |
|---|---|:--:|:--:|
| Fan (manual speeds, boost/boost2 presets, auto, airmatic where supported) | `fan` | ✅ | ✅ |
| Light (brightness, color temperature where supported, effects on SNAP models) | `light` | ✅ | ✅ |
| Automatic light | `switch` | ✅ | ✅ |
| Cleaning mode | `switch` | ✅ | ✅ |
| Filter alerts | `switch` | ✅ | ✅ |
| Silent mode / link (SNAP) | `switch` | ✅ | ✅ |
| Fan timer, light color, ambient light, LED | `number` | ✅ | ✅ |
| Operating mode (SNAP) | `select` | ✅ | ✅ |
| Account presets | `select` | ✅ | – |
| Filter reset | `button` | ✅ | – |
| Save support data | `button` | ✅ | ✅ |
| Filter efficiency, alarms, air, temperature, humidity | `sensor` | ✅ | ✅ |
| Hood / MQTT connection | `binary_sensor` | ✅ | ✅ |

Entities are created from the **data model** declared by the hood
(`dataModelIdx`): if a model does not support a feature, the entity is not
created. There are no hardcoded per-model profiles.

Fan speeds are derived from the data model range minus the boost positions, as
the app does. Boost levels are exposed as fan presets, not as extra manual
speeds; AirMatic is only exposed when the data model declares it.

## Installation

### Marketplace (recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration)

1. Select the badge above, or open the link on the device running Home Assistant.
2. If the repository is not in the catalog yet, Home Assistant offers to add it as a custom repository: confirm.
3. Install **Elica Connect**.
4. Restart only if Home Assistant asks.

The Marketplace is available in Home Assistant **2026.11+**.

After installing, start the setup flow directly:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=elica_connect)

### HACS (legacy, Home Assistant < 2026.11)

1. HACS → **Integrations** → ⋮ menu → **Custom repositories**
2. URL: `https://github.com/croccio/ha-elica-local-connect`
3. Category: **Integration** → Add
4. Search for **Elica Connect** → **Download**
5. Restart Home Assistant

### Manual

1. Copy `custom_components/elica_connect/` into `<config>/custom_components/`
2. Restart Home Assistant
3. *Settings → Devices & services → Add integration → Elica Connect*

Requirements: Home Assistant **2024.8+**; for cloud mode, outbound access to
`cloudprod.elica.com:443` and `cloudprodmqtt.elica.com:1883`.

## Quick start

### Cloud

1. *Add integration → Elica Connect → **Elica account (cloud)***
2. Your Elica app email and password → **Submit**
3. Select the products to manage → **Submit**

The product must already be linked to the account and **online** in the app.
If it does not appear, it is in *Elica Direct* mode: use the other mode.

### Direct Wi-Fi

1. Put the hood into configuration mode (Wi-Fi button ~3 s)
2. *Add integration → Elica Connect → **Direct Wi-Fi (AP 192.168.1.1)***
3. Enter the **CUID**: the screen shows the AP's SSID and password
4. Connect HA to that network and press **Submit** to verify
5. Enter the address (`192.168.1.1` or the LAN IP) and save

## Hood Wi-Fi configuration

The hood creates a **protected** access point: the credentials are derived from
the CUID (as the app does).

```
SSID     = "ELICA_" + first 4 characters of the CUID
password = rest of the CUID

example: CUID A1B2C3D4E5F6  →  SSID ELICA_A1B2  ·  password C3D4E5F6
```

During setup HA shows these values and the ready-to-use HA OS command:

```bash
ha network update wlan0 --wifi-ssid "ELICA_A1B2" --wifi-psk "C3D4E5F6"
```

An integration cannot change the host's network: the connection must be made
from *Settings → System → Network* or with the command above.

From the same screen you can also **provision the home Wi-Fi**: the hood
receives the SSID and password, connects, and HA waits for the state. This is
the same flow as the app.

## Supported models

The integration is model-independent: it uses the capability schemas included
in the APK (`DM2`…`DM10`, `DM16` for SNAP devices). It therefore covers the
families present in the app: HIDDEN, SUPER PLAT, OPEN SUITE, GETUP, LULLABY,
ILLUSION, SKYDOME, ADÉLE, ELEMENT, HAIKU, BOXIN, LANE, MAJESTIC, NEAT, OM AIR,
PLAT, RULES, STRIPE, STRIPE LUX, plus SNAP purifiers.

If a hood exposes unexpected codes, the integration reports it and still
creates generic entities:

- warning in **Settings → Repairs**;
- `data_model_inferred` and `unmapped_capabilities` attributes on entities;
- **Save support data** button to export the codes.

## Services

| Service | Description | Cloud | Direct |
|---|---|:--:|:--:|
| `elica_connect.set_capability` | send any code (`{"64":1,"110":2}`) | ✅ | ✅ |
| `elica_connect.set_preset` | apply a preset | ✅ | – |
| `elica_connect.set_timer` | fan timer (minutes) | ✅ | ✅ |
| `elica_connect.reset_filter` | reset filter saturation | ✅ | – |
| `elica_connect.set_auto_light_pause` | window without automatic light | ✅ | – |
| `elica_connect.save_support_data` | export a support JSON file | ✅ | ✅ |

```yaml
service: elica_connect.set_capability
data:
  device: "Kitchen"     # name, id or cuid
  capabilities:
    "64": 1
    "110": 2
    "96": 80
```

## Diagnostics and reports

- *Integration → **Download diagnostics***: state, capabilities, transport, and
  the `data_model_recovery` block with commands to recover missing data.
- **Save support data** button on the device: creates
  `elica_connect_support_<date>.json` in the configuration folder and shows a
  notification with the path. It contains only numeric codes, no credentials.
- Logs: *Settings → System → Logs*, filter `custom_components.elica_connect`.

## Known limitations

- Unofficial API: it may change without notice.
- Cloud: requires internet and an account with the product linked.
- Direct: Home Assistant must be able to reach the hood (travel router, second
  Wi-Fi adapter or USB dongle). In Direct mode the AP is protected: see the
  formula above.
- Not replicated: firmware updates, support forms, PDF manuals, SNAP
  statistics.
- **Local MQTT without the cloud is not supported**: the hood↔cloud protocol is
  proprietary binary, with command topics protected by ACLs. The local mode
  offered here is Direct (HTTP), which is public and stable.

## Development tools

The repository includes a dependency-free CLI to validate the endpoints:

```bash
python3 tools/elica_cli.py login            # session in ~/.config/elica (0600)
python3 tools/elica_cli.py devices          # id, cuid, prf, dataModelIdx
python3 tools/elica_cli.py probe            # verify the GET endpoints
python3 tools/elica_cli.py direct probe     # with the PC on the hood's AP
python3 tools/elica_cli.py discover         # find the hood on the LAN, try the ports
```

Tests (they do not require Home Assistant):

```bash
python3 -m unittest discover -s tests -v
```

Brand icons can be regenerated with `python3 tools/make_icons.py`.

## License and trademarks

Released under the [MIT](LICENSE) license.

Independent integration, **not affiliated** with Elica S.p.A. or Reply Connect.
The Elica name and logo are trademarks of their respective owners and are used
only to identify the product the integration works with.
