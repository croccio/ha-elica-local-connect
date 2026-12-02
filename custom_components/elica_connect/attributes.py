"""Nomi degli attributi Elica, generati dai data model dell'APK."""

NAME_BY_CODE = {
    5: "fault_warnings_main",
    6: "fault_warnings_UI",
    11: "cooktop_type",
    45: "sensor_calibration",
    48: "motor_profile_level",
    53: "attuator_command_status",
    64: "fan_mode1",
    68: "fan_timeout1",
    69: "fan_timeout2",
    70: "light_mode",
    71: "remote_cmd",
    72: "remote_enabled",
    80: "ui_customization",
    96: "cooktop_light_intensity",
    97: "cooktop_light_color_temp",
    100: "ambient_light_intensity",
    110: "fan_speed",
    112: "virtual_airquality_index",
    128: "grease_filter_lev",
    129: "charcoal_filter_lev",
    131: "filter_enabler",
    160: "operatingMode",
    161: "fanSpeed",
    162: "temperature",
    163: "humidity",
    164: "airQuality",
    165: "ErrCode",
    166: "linkEnabled",
    168: "iaq",
    169: "ledmode",
    170: "ledBrightness",
    171: "ledOn",
    172: "silentModeOn",
}


def name_of(code: int) -> str:
    """Nome dell'attributo, con fallback per i codici sconosciuti."""
    return NAME_BY_CODE.get(int(code), f"capability_{code}")
