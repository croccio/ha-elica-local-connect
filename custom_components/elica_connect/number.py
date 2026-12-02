"""Number: fan timer, color temperature, ambient light, SNAP LEDs."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime

from .const import (
    ATTR_AMBIENT_INTENSITY,
    ATTR_FAN_TIMEOUT_1,
    ATTR_FAN_TIMEOUT_2,
    ATTR_LIGHT_COLOR_TEMP,
    ATTR_SNAP_LED_BRIGHTNESS,
    MAX_SNAP_LED_BRIGHTNESS,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[NumberEntity] = []
    for coordinator in data["coordinators"].values():
        state = coordinator.data
        if state is None:
            continue
        schema = state.schema
        if schema.has(ATTR_FAN_TIMEOUT_1):
            entities.append(
                ElicaNumber(
                    coordinator,
                    "fan_timeout_1",
                    "Fan timer 1",
                    ATTR_FAN_TIMEOUT_1,
                    minimum=0,
                    maximum=255,
                    unit=UnitOfTime.MINUTES,
                    icon="mdi:timer-outline",
                    translation_key="fan_timeout_1",
                )
            )
        if schema.has(ATTR_FAN_TIMEOUT_2):
            entities.append(
                ElicaNumber(
                    coordinator,
                    "fan_timeout_2",
                    "Fan timer 2",
                    ATTR_FAN_TIMEOUT_2,
                    minimum=0,
                    maximum=255,
                    unit=UnitOfTime.MINUTES,
                    icon="mdi:timer-outline",
                    translation_key="fan_timeout_2",
                )
            )
        if schema.has(ATTR_LIGHT_COLOR_TEMP):
            entities.append(
                ElicaNumber(
                    coordinator,
                    "light_color_temp",
                    "Light color temperature",
                    ATTR_LIGHT_COLOR_TEMP,
                    minimum=0,
                    maximum=100,
                    unit="%",
                    icon="mdi:thermometer",
                    translation_key="light_color_temp",
                )
            )
        if schema.has(ATTR_AMBIENT_INTENSITY):
            entities.append(
                ElicaNumber(
                    coordinator,
                    "ambient_light",
                    "Ambient light",
                    ATTR_AMBIENT_INTENSITY,
                    minimum=0,
                    maximum=100,
                    unit="%",
                    icon="mdi:lightbulb-outline",
                    translation_key="ambient_light",
                )
            )
        if schema.has(ATTR_SNAP_LED_BRIGHTNESS):
            entities.append(
                ElicaNumber(
                    coordinator,
                    "led_brightness",
                    "LED brightness",
                    ATTR_SNAP_LED_BRIGHTNESS,
                    minimum=0,
                    maximum=MAX_SNAP_LED_BRIGHTNESS,
                    unit=None,
                    icon="mdi:brightness-6",
                    entity_category=EntityCategory.CONFIG,
                    translation_key="led_brightness",
                )
            )
    async_add_entities(entities)


class ElicaNumber(ElicaEntity, NumberEntity):
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        coordinator: ElicaCoordinator,
        key: str,
        name: str | None,
        code: int,
        *,
        minimum: float,
        maximum: float,
        unit: str | None = None,
        icon: str | None = None,
        step: float = 1,
        entity_category: EntityCategory | None = None,
        translation_key: str | None = None,
    ) -> None:
        super().__init__(coordinator, f"number_{key}", name, translation_key=translation_key)
        self._code = code
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_entity_category = entity_category

    @property
    def native_value(self) -> float | None:
        value = self.capability(self._code)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        if (
            self._code in (ATTR_FAN_TIMEOUT_1, ATTR_FAN_TIMEOUT_2)
            and self.coordinator.api is not None
        ):
            device_id = (
                self.coordinator.data.device_id
                if self.coordinator.data
                else self.coordinator.device_id
            )
            await self.coordinator.api.set_fan_timeout(device_id, int(round(value)))
            await self.coordinator.async_request_refresh()
            return
        await self._send({self._code: int(round(value))})

    @property
    def extra_state_attributes(self):
        return {**self.extra_attributes(), "code": self._code}
