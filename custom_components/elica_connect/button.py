"""Button: reset dei filtri e aggiornamento manuale."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity
from .support import async_notify_support_file, async_save_support_file, build_support_payload

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[ButtonEntity] = []
    for coordinator in data["coordinators"].values():
        state = coordinator.data
        if state is None:
            continue
        for flt in state.filters or []:
            if flt.get("isResettable") is False:
                continue
            entities.append(ElicaResetFilterButton(coordinator, flt))
        entities.append(ElicaSupportButton(coordinator))
    async_add_entities(entities)


class ElicaResetFilterButton(ElicaEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:restore"

    def __init__(self, coordinator: ElicaCoordinator, flt: dict) -> None:
        filter_id = int(flt.get("id") or 0)
        filter_type = str(flt.get("type") or "filter")
        self._filter_id = filter_id
        super().__init__(
            coordinator,
            f"reset_filter_{filter_id}",
            f"Reset filtro {filter_type}",
        )
        self._filter_type = filter_type
        self._attr_name = f"Reset filtro {filter_type}"
        self._attr_unique_id = f"elica_connect_{coordinator.device_id}_reset_{filter_id}"

    async def async_press(self) -> None:
        if self.coordinator.api is None:
            return
        device_id = self.coordinator.data.device_id if self.coordinator.data else self.coordinator.device_id
        await self.coordinator.api.reset_filter(device_id, self._filter_id)
        await self.coordinator.async_request_refresh()

    @property
    def extra_state_attributes(self):
        return {**self.extra_attributes(), "filter_id": self._filter_id, "tipo": self._filter_type}


class ElicaSupportButton(ElicaEntity, ButtonEntity):
    """Scarica in un file JSON quello che la cappa espone davvero.

    È il modo "senza script" per recuperare i dati che mancano: il file finisce
    nella cartella di configurazione e una notifica spiega dove prenderlo.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:file-download-outline"

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "support_data", "Salva dati di supporto")

    async def async_press(self) -> None:
        entry_data = self.hass.data.get(DOMAIN, {}).get(self.coordinator.entry.entry_id, {})
        entry = entry_data.get("entry") or self.coordinator.entry
        coordinators = entry_data.get("coordinators") or {self.coordinator.device_id: self.coordinator}
        payload = build_support_payload(self.hass, entry, coordinators)
        path = await async_save_support_file(self.hass, payload)
        await async_notify_support_file(self.hass, path, len(payload.get("device") or []))
