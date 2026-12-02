"""Switch: automatic light, cleaning mode, filter alerts, SNAP."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import (
    ATTR_FAN_MODE,
    ATTR_FAN_SPEED,
    ATTR_FILTER_ENABLER,
    ATTR_LIGHT_MODE,
    ATTR_SNAP_LINK,
    ATTR_SNAP_SILENT,
    FAN_MODE_CLEANING,
    FAN_MODE_MANUAL,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[SwitchEntity] = []
    for coordinator in data["coordinators"].values():
        state = coordinator.data
        if state is None:
            continue
        schema = state.schema
        if schema.has(ATTR_LIGHT_MODE):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "auto_light",
                    "Automatic light",
                    ATTR_LIGHT_MODE,
                    on_value=1,
                    off_value=0,
                    icon="mdi:lightbulb-auto",
                    translation_key="auto_light",
                )
            )
        if schema.has(ATTR_FAN_MODE) and not schema.is_snap:
            entities.append(ElicaCleaningSwitch(coordinator))
        if schema.has(ATTR_FILTER_ENABLER):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "filter_alerts",
                    "Filter alerts",
                    ATTR_FILTER_ENABLER,
                    on_value=1,
                    off_value=0,
                    icon="mdi:bell-ring-outline",
                    entity_category=EntityCategory.DIAGNOSTIC,
                    translation_key="filter_alerts",
                )
            )
        if schema.has(ATTR_SNAP_SILENT):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "silent_mode",
                    "Silent mode",
                    ATTR_SNAP_SILENT,
                    on_value=1,
                    off_value=0,
                    icon="mdi:volume-off",
                    translation_key="silent_mode",
                )
            )
        if schema.has(ATTR_SNAP_LINK):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "link_mode",
                    "Link",
                    ATTR_SNAP_LINK,
                    on_value=1,
                    off_value=0,
                    icon="mdi:link-variant",
                    translation_key="link_mode",
                )
            )
    async_add_entities(entities)


class ElicaSwitch(ElicaEntity, SwitchEntity):
    def __init__(
        self,
        coordinator: ElicaCoordinator,
        key: str,
        name: str,
        code: int,
        *,
        on_value: int = 1,
        off_value: int = 0,
        icon: str | None = None,
        entity_category: EntityCategory | None = None,
        translation_key: str | None = None,
    ) -> None:
        super().__init__(coordinator, f"switch_{key}", name, translation_key=translation_key)
        self._code = code
        self._on_value = on_value
        self._off_value = off_value
        self._attr_icon = icon
        self._attr_entity_category = entity_category

    @property
    def is_on(self) -> bool:
        return (self.capability(self._code, self._off_value) or 0) == self._on_value

    async def async_turn_on(self, **kwargs) -> None:
        await self._send({self._code: self._on_value})

    async def async_turn_off(self, **kwargs) -> None:
        await self._send({self._code: self._off_value})

    @property
    def extra_state_attributes(self):
        return {**self.extra_attributes(), "code": self._code}


class ElicaCleaningSwitch(ElicaEntity, SwitchEntity):
    """Cleaning mode is a special value of fan_mode1 (65)."""

    _attr_icon = "mdi:broom"

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "switch_cleaning", translation_key="cleaning")

    @property
    def is_on(self) -> bool:
        return (self.capability(ATTR_FAN_MODE, 0) or 0) == FAN_MODE_CLEANING

    async def async_turn_on(self, **kwargs) -> None:
        await self._send({ATTR_FAN_MODE: FAN_MODE_CLEANING})

    async def async_turn_off(self, **kwargs) -> None:
        await self._send({ATTR_FAN_MODE: FAN_MODE_MANUAL, ATTR_FAN_SPEED: 0})
