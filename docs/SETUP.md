# Elica Connect for Home Assistant — setup guide

The integration supports **two modes**, independent of each other. You pick one
while adding the integration, and you can also have both configured.

| | Cloud | Direct Wi-Fi |
|---|---|---|
| How it talks to the hood | REST + MQTT (internet) | HTTP to `192.168.1.1` (local network) |
| Internet required | yes | no |
| Where HA must run | anywhere | on the hood's network (see §4.2) |
| What it unlocks | everything: presets, filters, real-time state | commands and state, without presets/filters |
| Elica app mode | *Elica Cloud* | *Elica Direct* |

---

## 1. Requirements

- Home Assistant **2024.8** or later.
- **Cloud**: Elica account with the product linked; outbound access to
  `cloudprod.elica.com:443` and `cloudprodmqtt.elica.com:1883`.
- **Direct**: a network that lets HA reach `192.168.1.1` (the hood's access
  point). No internet access required.
- If HA runs in a VM on Proxmox with an active firewall, allow the two
  destinations above (`qm config <vmid> | grep firewall`).

---

## 2. Installing the component

### Marketplace (recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=croccio&repository=ha-elica-local-connect&category=integration)

1. Select the badge above, or open the link on the device running Home Assistant.
2. If the repository is not in the catalog yet, Home Assistant offers to add it
   as a custom repository: confirm.
3. Install **Elica Connect**.
4. Restart only if Home Assistant asks.

The Marketplace is available in Home Assistant **2026.11+**.

After installing, start the setup flow directly:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=elica_connect)

### HACS (legacy, Home Assistant < 2026.11)

1. HACS → Integrations → ⋮ menu → *Custom repositories*
2. Repository URL, category **Integration** → Add
3. Install **Elica Connect**
4. Restart Home Assistant

### Manual

1. Copy the `custom_components/elica_connect` folder to
   `<config>/custom_components/elica_connect` (the `manifest.json` file must be
   exactly there).
2. Restart Home Assistant (*Settings → System → Restart*).
3. Check under *Settings → Devices & services → Add integration* that
   **Elica Connect** shows up.

---

## 3. Cloud mode

### 3.1 Before you start (in the Elica app)

1. The product must be **linked to your account** and visible in the app.
2. It must show as **online** (connected icon), not merely configured.
3. If the app only lists the product under *Elica Direct*, it is not in the
   cloud: in that case use Direct mode (§4) or reconfigure it in the cloud from
   the app.

Quick account check (optional, from the repository):

```bash
python3 tools/elica_cli.py login
python3 tools/elica_cli.py devices
```

### 3.2 Adding it in Home Assistant

1. *Settings → Devices & services → Add integration*
2. Search for **Elica Connect** → choose **Elica account (cloud)**
3. Enter:
   - **Email**: the same as in the app
   - **Password**: the same as in the app
   - **App identifier**: optional, leave it empty
4. Press **Submit**: the integration logs in and reads the device list.
5. On the next screen select one or more products to manage → **Submit**.

The entry is created and the entities appear within a few seconds.

### 3.3 Entities created (cloud)

| Entity | Type | Notes |
|---|---|---|
| Fan | `fan` | manual speeds, boost/boost2 presets, automatic, airmatic where supported |
| Light | `light` | intensity 0-100%; colour temperature where supported; effects on SNAP models |
| Automatic light | `switch` | only if the model exposes `0x46` |
| Cleaning mode | `switch` | |
| Filter alerts | `switch` | diagnostic |
| Fan timer 1 / 2 | `number` | minutes |
| Colour temperature, ambient light | `number` | % |
| Presets | `select` | the account presets |
| Reset filter | `button` | one per resettable filter |
| Save support data | `button` | diagnostic |
| Grease/charcoal filters | `sensor` | efficiency % |
| Alarms, air quality, temperature, humidity, errors | `sensor` | depending on the model |
| Hood connection | `binary_sensor` | diagnostic |
| MQTT connected | `binary_sensor` | diagnostic, useful to tell whether push works |

### 3.4 Options

*Integration → Configure → Update interval (seconds)*.
The default is 60 s; MQTT push still makes the state immediate.

### 3.5 Common problems

| Message | Cause | Remedy |
|---|---|---|
| `Invalid credentials.` | wrong email/password or social account | use the app password; if you sign in with Apple/Google, set a password |
| `Unable to reach the Elica cloud` | network or firewall | open `cloudprod.elica.com:443` |
| `No device is linked to the account.` | product not linked, or it is in Direct mode | link the product from the app (cloud) |
| Entities present but state frozen | MQTT blocked | open `cloudprodmqtt.elica.com:1883`; check the MQTT `binary_sensor` |

---

## 4. Direct Wi-Fi mode

In this mode the hood **is an access point**: `192.168.1.1`. HA must be able to
reach it. It does not use the internet and does not go through the cloud.

### 4.1 Putting the hood in Direct

From the Elica app: remove the product and add it again choosing **Elica
Direct**; or hold the hood's **Wi-Fi button** down (~3 s) until the LED blinks.

The hood's access point **is not open**: the SSID and password are derived from
the CUID (the same formula as the app):

```
SSID     = "ELICA_" + first 4 characters of the CUID
password = rest of the CUID

example: CUID A1B2C3D4E5F6
         SSID     ELICA_A1B2
         password C3D4E5F6
```

The setup in HA shows you these values and gives you the ready-made command:

```bash
ha network update wlan0 --wifi-ssid "ELICA_A1B2" --wifi-psk "C3D4E5F6"
```

An integration **cannot** change the host's network: the connection has to be
made from *Settings → System → Network* or with the command above (HA OS).

### 4.2 Making `192.168.1.1` reachable

Pick **one** of these solutions.

**A. Travel router in bridge mode (recommended, ~€30)**
The router connects to the hood's AP and exposes it on your LAN.
1. On the travel router: *repeater/WISP* mode towards `ELICA-xxxx`
2. The router's LAN must be **different** from `192.168.1.0/24` (e.g. `192.168.8.0/24`)
3. Add a static route to `192.168.1.0/24` via the router's WAN IP,
   or use *port forwarding* to `192.168.1.1:80`
4. In HA use the reachable address (e.g. `192.168.8.2` if the router does NAT)

**B. A second Wi-Fi interface on the HA host**
- HA in a VM: pass a **USB Wi-Fi dongle** through to the VM (Proxmox → Hardware →
  Add → USB Device) and connect it to the hood's AP with a static IP and **no
  gateway** (e.g. `192.168.1.50/24`) so internet traffic is not hijacked.
- HA in LXC: the Wi-Fi stays on the host, which does NAT towards the container.

**C. Hood in cloud mode**: not possible. In the cloud the AP is off: Direct mode
is required.

### 4.3 Checking before configuring HA

From a PC connected to the same network as the hood:

```bash
cd <repository folder>
python3 tools/elica_cli.py direct probe
python3 tools/elica_cli.py direct status
```

It must print `result: OK` with the `REFID / attribute / value` table.
If the `device_info` file responds but `status` returns `NOT_AUTHORIZED`, update
the repository: the service password is already correct in recent versions.

### 4.4 Configuring the hood's Wi-Fi from the config flow (optional)

If the hood is still in setup mode (AP `ELICA-xxxx`), you can give it your home
network credentials straight from HA, the way the app does:

1. Enter the AP address (`192.168.1.1`) and press **Submit**.
2. On the **Hood reachable** screen choose **Configure the hood's Wi-Fi network**.
3. The screen shows the networks the hood can see; select yours (2.4 GHz, WPA2),
   enter the password and confirm. If the network is not listed, type the name
   manually.
4. HA sends `POST /ntwk_parameters` and waits up to 40 seconds for the hood to
   report its state.
5. Result:
   - **`CLOUD_CONNECTED`** → the hood is online in the cloud: the Direct entry is
     not created, add the integration with **Elica account (cloud)** (§3).
   - **`CONNECTED`** → the hood is on your network but did not reach the cloud:
     find its IP and use Direct mode with that address (§4.2, §4.5).
   - **no state** → the hood accepted the credentials but no longer answers on
     the AP: look up its IP in the router's DHCP list and use that.

Note: after submitting, the hood **leaves the access point**. If something goes
wrong and you cannot find its IP, go back to setup mode by holding the Wi-Fi
button for ~3 seconds.

### 4.5 Adding it in Home Assistant

1. *Settings → Devices & services → Add integration* → **Elica Connect**
2. Choose **Direct Wi-Fi (AP 192.168.1.1)**
3. Enter the **CUID**: the next screen shows the AP SSID and password with the
   `ha network` command already filled in
4. Connect Home Assistant to that network, then press **Submit** for the check
5. If you want, configure the home Wi-Fi right away (see §4.4)
6. Enter the address reachable from HA:
   - `192.168.1.1` if HA is on the hood's network
   - the travel router's IP/NAT in all other cases
4. The integration reads `device_info` and `GET_STATUS` and shows a summary:
   CUID, PRF, number of codes read, closest matching schema and unexpected codes
5. Press **Submit** to save

### 4.6 Entities created (Direct)

The same as in cloud mode **except**:

- Preset `select` (presets belong to the cloud account)
- Reset filter `button` (filters are cloud data)
- MQTT connected `binary_sensor`

The state arrives by polling (default 60 s, configurable). Commands are
optimistic: the UI updates immediately and reconfirms on the next cycle.

### 4.7 Common problems (Direct)

| Message in HA | Cause | Remedy |
|---|---|---|
| `Hood unreachable at that address.` | HA cannot reach `192.168.1.1` | check the network (§4.2): ping/`curl http://IP/device_info` from the PC |
| `The hood answered but did not return any capability state.` | AP reachable but state empty | the hood is in cloud mode (AP off or limited server): put it in Direct |
| `The hood rejected the service password` | firmware with a different password | update the integration; if it persists, open an issue using the *Save support data* button |
| Entities present but commands have no effect | command accepted but not applied | check in `direct status` whether the value changes; if it does not, the hood ignores that code |

### 4.8 Limitations

- no presets, filters or cloud telemetry;
- if the home LAN is `192.168.1.0/24` it conflicts with the hood's AP: use the
  travel router with a different LAN;
- the local server is only active in Direct mode: in cloud it answers at most
  `device_info`.

---

## 5. Which mode to choose

| You want… | Mode |
|---|---|
| to control it from outside the home too, with presets and filters | **Cloud** |
| no dependency on the internet or the cloud | **Direct** (+ travel router) |
| to try it right away without extra hardware | **Cloud** |
| the hood is in *Elica Direct* and you do not want to reconfigure it | **Direct** |

You can configure both: in HA two entries and two separate devices will appear
(one per transport). Not recommended if it is the same hood: use a single mode
to avoid duplicate commands.

---

## 6. Available services

| Service | What it is for | Notes |
|---|---|---|
| `elica_connect.set_capability` | sends any code (`{"64":1,"110":2}`) | works in both modes |
| `elica_connect.set_preset` | applies a preset | cloud only |
| `elica_connect.set_timer` | fan timer (minutes) | cloud via endpoint, direct via capability |
| `elica_connect.reset_filter` | resets filter saturation | cloud only |
| `elica_connect.set_auto_light_pause` | window without automatic light | cloud only |
| `elica_connect.save_support_data` | creates a support JSON and a notification | both |

Example:

```yaml
service: elica_connect.set_capability
data:
  device: "Kitchen"          # name, id or cuid
  capabilities:
    "64": 1
    "110": 2
    "96": 80
```

---

## 7. If something is not recognised

When the model's schema is inferred or unknown codes remain:

1. a warning appears under **Settings → Repairs** with the unhandled codes;
2. the device has a **Save support data** button: it creates
   `elica_connect_support_<date>.json` in the configuration folder and shows a
   notification with the path;
3. alternatively: *Elica Connect → Download diagnostics*.

The file contains numeric codes only: no credentials, no serial number.

---

## 8. Removal and restore

- **Removing the integration**: *Devices & services → Elica Connect → Delete*.
  It does not change the hood.
- **Going back to cloud** after a period in Direct: from the Elica app add the
  product again choosing *Elica Cloud*; then delete the Direct entry in HA.
- **Putting the hood back in Direct**: Wi-Fi button (~3 s), then reconfigure
  from the app.
