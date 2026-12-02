"""Switch: luce automatica, modalità pulizia, avvisi filtro, SNAP."""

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
                    "Luce automatica",
                    ATTR_LIGHT_MODE,
                    on_value=1,
                    off_value=0,
                    icon="mdi:lightbulb-auto",
                )
            )
        if schema.has(ATTR_FAN_MODE) and not schema.is_snap:
            entities.append(ElicaCleaningSwitch(coordinator))
        if schema.has(ATTR_FILTER_ENABLER):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "filter_alerts",
                    "Avvisi filtro",
                    ATTR_FILTER_ENABLER,
                    on_value=1,
                    off_value=0,
                    icon="mdi:bell-ring-outline",
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        if schema.has(ATTR_SNAP_SILENT):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "silent_mode",
                    "Modalità silenziosa",
                    ATTR_SNAP_SILENT,
                    on_value=1,
                    off_value=0,
                    icon="mdi:volume-off",
                )
            )
        if schema.has(ATTR_SNAP_LINK):
            entities.append(
                ElicaSwitch(
                    coordinator,
                    "link_mode",
                    "Collegamento",
                    ATTR_SNAP_LINK,
                    on_value=1,
                    off_value=0,
                    icon="mdi:link-variant",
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
    ) -> None:
        super().__init__(coordinator, f"switch_{key}", name)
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
    """La modalità pulizia è un valore speciale di fan_mode1 (65)."""

    _attr_icon = "mdi:broom"

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "switch_cleaning", "Modalità pulizia")

    @property
    def is_on(self) -> bool:
        return (self.capability(ATTR_FAN_MODE, 0) or 0) == FAN_MODE_CLEANING

    async def async_turn_on(self, **kwargs) -> None:
        await self._send({ATTR_FAN_MODE: FAN_MODE_CLEANING})

    async def async_turn_off(self, **kwargs) -> None:
        await self._send({ATTR_FAN_MODE: FAN_MODE_MANUAL, ATTR_FAN_SPEED: 0})
