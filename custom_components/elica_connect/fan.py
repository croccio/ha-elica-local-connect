"""Entità fan: velocità, boost, automatico, airmatic."""

from __future__ import annotations

import logging

from homeassistant.components.fan import FanEntity, FanEntityFeature

from .const import (
    ATTR_FAN_MODE,
    ATTR_FAN_SPEED,
    ATTR_SNAP_FAN_SPEED,
    ATTR_SNAP_MODE,
    FAN_MODE_AIRMATIC,
    FAN_MODE_AIRMATIC_MANUAL,
    FAN_MODE_AUTO,
    FAN_MODE_BOOST1,
    FAN_MODE_BOOST1_DM10,
    FAN_MODE_BOOST2,
    FAN_MODE_MANUAL,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity

_LOGGER = logging.getLogger(__name__)

PRESET_MANUAL = "manual"
PRESET_BOOST = "boost"
PRESET_AUTO = "auto"
PRESET_AIRMATIC = "airmatic"

BOOST_VALUES = {FAN_MODE_BOOST1, FAN_MODE_BOOST1_DM10, FAN_MODE_BOOST2}
AUTO_VALUES = {FAN_MODE_AUTO, 20, 24}
AIRMATIC_VALUES = {FAN_MODE_AIRMATIC, FAN_MODE_AIRMATIC_MANUAL, 37, 48, 52}


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities = [
        ElicaFan(coordinator)
        for coordinator in data["coordinators"].values()
        if coordinator.data and coordinator.data.schema.supports_fan
    ]
    async_add_entities(entities)


class ElicaFan(ElicaEntity, FanEntity):
    _attr_speed_count = 3

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "fan")
        self._attr_name = None  # usa il nome del device
        self._attr_supported_features = (
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.PRESET_MODE
        )

    # ------------------------------------------------------------------ state
    @property
    def _schema(self):
        return self.coordinator.data.schema

    @property
    def _speed_code(self) -> int:
        return ATTR_SNAP_FAN_SPEED if self._schema.is_snap else ATTR_FAN_SPEED

    @property
    def _mode_code(self) -> int:
        return ATTR_SNAP_MODE if self._schema.is_snap else ATTR_FAN_MODE

    @property
    def speed_count(self) -> int:
        return max(1, self.coordinator.data.max_fan_speed)

    @property
    def preset_modes(self) -> list[str]:
        modes = [PRESET_MANUAL, PRESET_BOOST]
        if self._schema.supports_auto:
            modes.append(PRESET_AUTO)
            modes.append(PRESET_AIRMATIC)
        return modes

    @property
    def is_on(self) -> bool:
        if self._schema.is_snap:
            return (self.capability(ATTR_SNAP_MODE, 0) or 0) != 0
        mode = self.capability(ATTR_FAN_MODE, 0) or 0
        speed = self.capability(ATTR_FAN_SPEED, 0) or 0
        return speed > 0 or mode in BOOST_VALUES or mode in AUTO_VALUES or mode in AIRMATIC_VALUES

    @property
    def percentage(self) -> int | None:
        if not self.is_on:
            return 0
        mode = self.capability(self._mode_code, 0) or 0
        if not self._schema.is_snap and mode in BOOST_VALUES:
            return 100
        speed = self.capability(self._speed_code, 0) or 0
        if speed <= 0:
            return None
        return int(round(speed / self.speed_count * 100))

    @property
    def preset_mode(self) -> str | None:
        if self._schema.is_snap:
            return None
        mode = self.capability(ATTR_FAN_MODE, 0) or 0
        if mode in BOOST_VALUES:
            return PRESET_BOOST
        if mode in AUTO_VALUES:
            return PRESET_AUTO
        if mode in AIRMATIC_VALUES:
            return PRESET_AIRMATIC
        return PRESET_MANUAL

    @property
    def extra_state_attributes(self):
        attributes = self.extra_attributes()
        attributes.update(
            {
                "fan_mode_raw": self.capability(self._mode_code),
                "fan_speed_raw": self.capability(self._speed_code),
                "speed_count": self.speed_count,
            }
        )
        return attributes

    # ---------------------------------------------------------------- comandi
    async def async_turn_on(self, percentage: int | None = None, preset_mode: str | None = None, **kwargs) -> None:
        if preset_mode:
            await self.async_set_preset_mode(preset_mode)
            return
        if percentage is None or percentage == 0:
            percentage = int(round(100 / self.speed_count))
        await self.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs) -> None:
        if self._schema.is_snap:
            await self._send({ATTR_SNAP_MODE: 0, ATTR_SNAP_FAN_SPEED: 0})
            return
        await self._send({ATTR_FAN_MODE: FAN_MODE_MANUAL, ATTR_FAN_SPEED: 0})

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage <= 0:
            await self.async_turn_off()
            return
        speed = max(1, min(self.speed_count, int(round(percentage / 100 * self.speed_count))))
        if self._schema.is_snap:
            caps: dict[int, int] = {ATTR_SNAP_FAN_SPEED: speed}
            if not self.is_on:
                caps[ATTR_SNAP_MODE] = 2  # manual min: sveglia il purificatore
            await self._send(caps)
            return
        if percentage >= 100:
            await self._send({ATTR_FAN_MODE: FAN_MODE_BOOST1, ATTR_FAN_SPEED: self.speed_count})
            return
        await self._send({ATTR_FAN_MODE: FAN_MODE_MANUAL, ATTR_FAN_SPEED: speed})

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == PRESET_BOOST:
            mode = FAN_MODE_BOOST1_DM10 if self.coordinator.data.data_model_idx == 9 else FAN_MODE_BOOST1
            await self._send({ATTR_FAN_MODE: mode})
            return
        if preset_mode == PRESET_AUTO:
            await self._send({ATTR_FAN_MODE: FAN_MODE_AUTO})
            return
        if preset_mode == PRESET_AIRMATIC:
            await self._send({ATTR_FAN_MODE: FAN_MODE_AIRMATIC})
            return
        speed = self.capability(self._speed_code, 0) or 1
        await self._send({ATTR_FAN_MODE: FAN_MODE_MANUAL, ATTR_FAN_SPEED: max(1, speed)})
