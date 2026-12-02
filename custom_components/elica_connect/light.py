"""Light entity: cooktop light (and LEDs on SNAP devices)."""

from __future__ import annotations

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)

from .const import (
    ATTR_LIGHT_COLOR_TEMP,
    ATTR_LIGHT_INTENSITY,
    ATTR_SNAP_LED_BRIGHTNESS,
    ATTR_SNAP_LED_MODE,
    ATTR_SNAP_LED_ON,
    LIGHT_COLOR_TEMP_MAX_KELVIN,
    LIGHT_COLOR_TEMP_MIN_KELVIN,
    MAX_SNAP_LED_BRIGHTNESS,
    SNAP_LED_MODES,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity

LIGHT_ICON_WARM_RGB = (255, 170, 80)
LIGHT_ICON_NEUTRAL_RGB = (255, 255, 255)
LIGHT_ICON_COOL_RGB = (173, 216, 230)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities = [
        ElicaLight(coordinator)
        for coordinator in data["coordinators"].values()
        if coordinator.data and coordinator.data.schema.supports_light
    ]
    async_add_entities(entities)


class ElicaLight(ElicaEntity, LightEntity):
    _attr_color_mode = ColorMode.BRIGHTNESS

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "light", translation_key="light")
        schema = coordinator.data.schema if coordinator.data else None
        self._supports_color_temp = bool(schema and schema.supports_color_temp)
        # Home Assistant rejects BRIGHTNESS together with another mode:
        # COLOR_TEMP already implies brightness support.
        if self._supports_color_temp:
            self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}
            self._attr_color_mode = ColorMode.COLOR_TEMP
            self._attr_min_color_temp_kelvin = LIGHT_COLOR_TEMP_MIN_KELVIN
            self._attr_max_color_temp_kelvin = LIGHT_COLOR_TEMP_MAX_KELVIN
        else:
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        if schema and schema.is_snap:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = list(SNAP_LED_MODES.values())

    @property
    def _schema(self):
        return self.coordinator.data.schema

    @property
    def is_on(self) -> bool:
        if self._schema.is_snap:
            return bool(self.capability(ATTR_SNAP_LED_ON, 0))
        return (self.capability(ATTR_LIGHT_INTENSITY, 0) or 0) > 0

    @property
    def brightness(self) -> int | None:
        if not self.is_on:
            return 0
        if self._schema.is_snap:
            raw = self.capability(ATTR_SNAP_LED_BRIGHTNESS, 0) or 0
            return int(round(raw / MAX_SNAP_LED_BRIGHTNESS * 255))
        raw = self.capability(ATTR_LIGHT_INTENSITY, 0) or 0
        return int(round(raw / 100 * 255))

    @property
    def color_temp_kelvin(self) -> int | None:
        if not self._supports_color_temp:
            return None
        raw = self.capability(ATTR_LIGHT_COLOR_TEMP)
        if raw is None:
            return None
        raw = max(0, min(100, int(raw)))
        span = LIGHT_COLOR_TEMP_MAX_KELVIN - LIGHT_COLOR_TEMP_MIN_KELVIN
        return int(round(LIGHT_COLOR_TEMP_MIN_KELVIN + raw / 100 * span))

    def _icon_rgb_color(self) -> tuple[int, int, int] | None:
        """Return a display tint for the dashboard icon.

        Home Assistant colors a color-temp light icon from its derived RGB.
        At 6500 K that is almost white, which makes an on light look off. Use a
        warm -> white -> light-blue display tint instead; the real light state
        and color temperature remain unchanged.
        """
        raw = self.capability(ATTR_LIGHT_COLOR_TEMP)
        if raw is None:
            return None
        ratio = max(0, min(100, int(raw))) / 100
        if ratio <= 0.5:
            start, end = LIGHT_ICON_WARM_RGB, LIGHT_ICON_NEUTRAL_RGB
            mix = ratio / 0.5
        else:
            start, end = LIGHT_ICON_NEUTRAL_RGB, LIGHT_ICON_COOL_RGB
            mix = (ratio - 0.5) / 0.5
        return tuple(int(round(a + (b - a) * mix)) for a, b in zip(start, end))

    @property
    def extra_state_attributes(self):
        attributes = self.extra_attributes()
        if self._supports_color_temp and self.is_on:
            rgb = self._icon_rgb_color()
            if rgb is not None:
                # Display-only override for the tile/light card icon.
                attributes["rgb_color"] = rgb
        return attributes

    @property
    def effect(self) -> str | None:
        if not self._schema.is_snap:
            return None
        return SNAP_LED_MODES.get(self.capability(ATTR_SNAP_LED_MODE, 0) or 0)

    async def async_turn_on(self, **kwargs) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        color_temp = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        effect = kwargs.get(ATTR_EFFECT)

        if self._schema.is_snap:
            caps: dict[int, int] = {ATTR_SNAP_LED_ON: 1}
            if brightness is not None:
                caps[ATTR_SNAP_LED_BRIGHTNESS] = max(
                    1, min(MAX_SNAP_LED_BRIGHTNESS, int(round(brightness / 255 * MAX_SNAP_LED_BRIGHTNESS)))
                )
            elif not self.is_on:
                caps[ATTR_SNAP_LED_BRIGHTNESS] = MAX_SNAP_LED_BRIGHTNESS
            if effect is not None:
                for value, name in SNAP_LED_MODES.items():
                    if name == effect:
                        caps[ATTR_SNAP_LED_MODE] = value
                        break
            await self._send(caps)
            return

        caps: dict[int, int] = {}
        if brightness is not None:
            caps[ATTR_LIGHT_INTENSITY] = max(1, min(100, int(round(brightness / 255 * 100))))
        elif not self.is_on:
            caps[ATTR_LIGHT_INTENSITY] = 100
        if color_temp is not None and self._supports_color_temp:
            span = LIGHT_COLOR_TEMP_MAX_KELVIN - LIGHT_COLOR_TEMP_MIN_KELVIN
            raw = int(round((color_temp - LIGHT_COLOR_TEMP_MIN_KELVIN) / span * 100))
            caps[ATTR_LIGHT_COLOR_TEMP] = max(0, min(100, raw))
        if caps:
            await self._send(caps)

    async def async_turn_off(self, **kwargs) -> None:
        if self._schema.is_snap:
            await self._send({ATTR_SNAP_LED_ON: 0})
            return
        await self._send({ATTR_LIGHT_INTENSITY: 0})
