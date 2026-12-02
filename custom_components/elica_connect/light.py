"""Entità light: luce del piano cottura (e LED dei device SNAP)."""

from __future__ import annotations

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)

from .const import (
    ATTR_LIGHT_INTENSITY,
    ATTR_SNAP_LED_BRIGHTNESS,
    ATTR_SNAP_LED_MODE,
    ATTR_SNAP_LED_ON,
    MAX_SNAP_LED_BRIGHTNESS,
    SNAP_LED_MODES,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity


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
        super().__init__(coordinator, "light")
        self._attr_name = "Luce"
        self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        if coordinator.data and coordinator.data.schema.is_snap:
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
    def effect(self) -> str | None:
        if not self._schema.is_snap:
            return None
        return SNAP_LED_MODES.get(self.capability(ATTR_SNAP_LED_MODE, 0) or 0)

    async def async_turn_on(self, **kwargs) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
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

        if brightness is not None:
            level = max(1, min(100, int(round(brightness / 255 * 100))))
        else:
            level = 100
        await self._send({ATTR_LIGHT_INTENSITY: level})

    async def async_turn_off(self, **kwargs) -> None:
        if self._schema.is_snap:
            await self._send({ATTR_SNAP_LED_ON: 0})
            return
        await self._send({ATTR_LIGHT_INTENSITY: 0})
