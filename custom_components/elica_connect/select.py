"""Select: saved presets and operating mode for SNAP devices."""

from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity

from .const import ATTR_SNAP_MODE, SNAP_MODES
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[SelectEntity] = []
    for coordinator in data["coordinators"].values():
        state = coordinator.data
        if state is None:
            continue
        if state.schema.is_snap and state.schema.has(ATTR_SNAP_MODE):
            entities.append(ElicaSnapModeSelect(coordinator))
        if coordinator.api is not None:
            entities.append(ElicaPresetSelect(coordinator))
    async_add_entities(entities)


class ElicaSnapModeSelect(ElicaEntity, SelectEntity):
    _attr_icon = "mdi:air-purifier"

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "snap_mode", "Operating mode", translation_key="snap_mode")
        self._attr_options = list(SNAP_MODES.values())

    @property
    def current_option(self) -> str | None:
        value = self.capability(ATTR_SNAP_MODE)
        if value is None:
            return None
        return SNAP_MODES.get(value)

    async def async_select_option(self, option: str) -> None:
        for value, name in SNAP_MODES.items():
            if name == option:
                await self._send({ATTR_SNAP_MODE: value})
                return
        raise ValueError(f"unknown mode: {option}")


class ElicaPresetSelect(ElicaEntity, SelectEntity):
    """Apply the account presets (the same ones as the app)."""

    _attr_icon = "mdi:playlist-play"

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "preset", "Preset", translation_key="preset")
        self._attr_options = []
        self._current: str | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self._async_refresh_presets()

    async def _async_refresh_presets(self) -> None:
        presets = await self.coordinator.async_load_presets()
        self._attr_options = [str(preset.get("name")) for preset in presets if preset.get("name")]
        if not self._attr_options:
            self._attr_options = ["No preset"]
        self.async_write_ha_state()

    @property
    def current_option(self) -> str | None:
        return self._current

    async def async_select_option(self, option: str) -> None:
        presets = self.coordinator.data.presets if self.coordinator.data else []
        for preset in presets:
            if str(preset.get("name")) == option:
                if self.coordinator.api is not None:
                    await self.coordinator.api.start_preset(int(preset["id"]))
                self._current = option
                self.async_write_ha_state()
                self.coordinator.hass.async_create_task(self.coordinator.async_request_refresh())
                return
        raise ValueError(f"unknown preset: {option}")
