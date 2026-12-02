"""Elica Connect integration constants."""

from __future__ import annotations

DOMAIN = "elica_connect"
NAME = "Elica Connect"
MANUFACTURER = "Elica"
MODEL_UNKNOWN = "Elica Connect Hood"

CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_APP_UUID = "app_uuid"
CONF_DEVICES = "devices"
CONF_DEVICE_ID = "device_id"
CONF_TRANSPORT = "transport"
CONF_HOST = "host"
CONF_DATA_MODEL_IDX = "data_model_idx"
CONF_REFIDS = "refids"
CONF_PRF = "prf"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_CUID = "cuid"
CONF_WIFI_SSID = "wifi_ssid"
CONF_WIFI_SSID_MANUAL = "wifi_ssid_manual"
CONF_WIFI_PASSWORD = "wifi_password"
CONF_WIFI_AUTH = "wifi_auth"

TRANSPORT_CLOUD = "cloud"
TRANSPORT_DIRECT = "direct"

API_BASE = "https://cloudprod.elica.com"
# "eiot-app" client credential embedded in the app (not the user password)
BASIC_AUTH = "Basic ZWlvdC1hcHA6VnF3RzFLVEI3N1VlUk91"
API_LOGIN = "/eiot-api/v1/oauth/token"
API_DEVICES = "/eiot-api/v1/devices"
API_PRESETS = "/eiot-api/v1/presets"
API_GROUPS = "/eiot-api/v1/groups"

MQTT_PORT = 1883
MQTT_HOST = "cloudprodmqtt.elica.com"
MQTT_TOPIC_TEMPLATE = "v1/device/{cuid}/statusjson"

DIRECT_HOST = "192.168.1.1"
DIRECT_SCHEME = "http"
DIRECT_CTRL = "/direct_ctrl_parameters"
DIRECT_CFG = "/direct_cfg_parameters"
DIRECT_INFO = "/device_info"
DIRECT_SSID_LIST = "/ssid_list"
DIRECT_NETWORK = "/ntwk_parameters"
DIRECT_LEVEL_PASSWORD = "kPVXaU5^ED"
DIRECT_USER_PASSWORD = "yxB)6/Y6vG"

DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 15
MQTT_KEEPALIVE = 30
MAX_SNAP_LED_BRIGHTNESS = 15
# The cooktop light color temperature is a 0..100 protocol value. Home
# Assistant exposes Kelvin, so map the protocol range to a practical LED range.
LIGHT_COLOR_TEMP_MIN_KELVIN = 2700
LIGHT_COLOR_TEMP_MAX_KELVIN = 6500

# ---------------------------------------------------------------- capability
# Decimal capability codes (hex keys from the data models).
ATTR_FAULT_MAIN = 5
ATTR_FAULT_UI = 6
ATTR_COOKTOP_TYPE = 11
ATTR_MOTOR_PROFILE = 48
ATTR_ACTUATOR_STATUS = 53
ATTR_FAN_MODE = 64
ATTR_FAN_TIMEOUT_1 = 68
ATTR_FAN_TIMEOUT_2 = 69
ATTR_LIGHT_MODE = 70
ATTR_REMOTE_CMD = 71
ATTR_REMOTE_ENABLED = 72
ATTR_UI_CUSTOMIZATION = 80
ATTR_LIGHT_INTENSITY = 96
ATTR_LIGHT_COLOR_TEMP = 97
ATTR_AMBIENT_INTENSITY = 100
ATTR_AMBIENT_COLOR_TEMP = 101
ATTR_FAN_SPEED = 110
ATTR_AIRQUALITY_INDEX = 112
ATTR_GREASE_FILTER = 128
ATTR_CHARCOAL_FILTER = 129
ATTR_AUX_FILTER = 130
ATTR_FILTER_ENABLER = 131
ATTR_SNAP_MODE = 160
ATTR_SNAP_FAN_SPEED = 161
ATTR_SNAP_TEMPERATURE = 162
ATTR_SNAP_HUMIDITY = 163
ATTR_SNAP_AIR_QUALITY = 164
ATTR_SNAP_ERROR = 165
ATTR_SNAP_LINK = 166
ATTR_SNAP_IAQ = 168
ATTR_SNAP_LED_MODE = 169
ATTR_SNAP_LED_BRIGHTNESS = 170
ATTR_SNAP_LED_ON = 171
ATTR_SNAP_SILENT = 172

# fan_mode1 (0x40) - bitmask
FAN_MODE_MANUAL = 1
FAN_MODE_BOOST1 = 4
FAN_MODE_BOOST1_DM10 = 5
FAN_MODE_BOOST2 = 8
FAN_MODE_AUTO = 16
FAN_MODE_AUTO_BOOST1 = 20
FAN_MODE_AUTO_BOOST2 = 24
FAN_MODE_AIRMATIC = 32
FAN_MODE_AIRMATIC_MANUAL = 33
FAN_MODE_AIRMATIC_BOOST1 = 37
FAN_MODE_AIRMATIC_AUTO = 48
FAN_MODE_AIRMATIC_AUTO_BOOST1 = 52
FAN_MODE_CLEANING = 65
FAN_MODE_DELAY_OFF = 129

# SNAP device operating modes
SNAP_MODES = {
    0: "standby",
    1: "auto",
    2: "manual_min",
    3: "manual_max",
    4: "link",
    5: "detox",
    6: "dry",
}

SNAP_LED_MODES = {
    0: "auto",
    1: "frisky",
    2: "relaxing",
    3: "contemplative",
    4: "energetic",
    5: "exciting",
    6: "calm",
    20: "white",
    21: "azure",
    22: "blue",
    23: "yellow",
    24: "orange",
    25: "red",
    26: "pink",
    27: "violet",
    28: "green",
}

# dataModelIdx -> data model file (IoTUtils.DATA_MODELS_MAP)
DATA_MODELS: dict[int, str] = {
    1: "DM2_3S1I_L1DIMM-K.json",
    2: "DM3_3S2I_L1DIMM.json",
    3: "DM4_3S2I_L1DIMM_ACTUAT.json",
    4: "DM5_3S2I_L1DIMM-K_L2DIMM.json",
    5: "DM6_3S2I_L1DIMM-K_L2DIMM_3MPROF.json",
    6: "DM7_4S1I_L1DIMM-K_AIRS_LIGHTS_MOTIONS.json",
    7: "DM8_3S2I_L1DIMM-K_L2DIMM_AIR_V2.json",
    8: "DM9_3S1I_L1DIMM.json",
    9: "DM10_3S1I_L1DIMM_AIR.json",
    16: "DM16_SDNAP_V2.json",
}

# Fallback manual speed counts when a data model does not declare fan_mode1.
FAN_SPEED_COUNTS: dict[int, int] = {
    1: 3,
    2: 3,
    3: 3,
    4: 3,
    5: 3,
    6: 4,
    7: 3,
    8: 3,
    9: 3,
    16: 3,
}

PLATFORMS = [
    "fan",
    "light",
    "switch",
    "number",
    "select",
    "button",
    "sensor",
    "binary_sensor",
]

SERVICE_SET_CAPABILITY = "set_capability"
SERVICE_SET_PRESET = "set_preset"
SERVICE_SET_TIMER = "set_timer"
SERVICE_RESET_FILTER = "reset_filter"
SERVICE_SET_AUTO_LIGHT_PAUSE = "set_auto_light_pause"
SERVICE_SAVE_SUPPORT_DATA = "save_support_data"
