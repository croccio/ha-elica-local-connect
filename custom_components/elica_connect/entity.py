"""Base entity for Elica Connect."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import ElicaCoordinator


class ElicaEntity(CoordinatorEntity[ElicaCoordinator]):
    """Common base: every entity belongs to a device handled by a coordinator."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ElicaCoordinator,
        key: str,
        name: str | None = None,
        translation_key: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        self._key = key
        state = coordinator.data
        identifier = (state.device_id if state else coordinator.device_id) or coordinator.entry.entry_id
        self._attr_unique_id = f"{DOMAIN}_{identifier}_{key}"
        if translation_key is not None:
            self._attr_translation_key = translation_key
        elif name is not None:
            self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(identifier))},
            manufacturer=MANUFACTURER,
            model=(state.prf if state and state.prf else None) or state.type if state else None,
            name=state.name if state else None,
            sw_version=(state.raw.get("fwVersion") if state else None),
            suggested_area=None,
        )

    @property
    def _state(self):
        return self.coordinator.data

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None

    async def _send(self, capabilities: dict[int, int]) -> None:
        await self.coordinator.async_send(capabilities)

    def capability(self, code: int, default: int | None = None) -> int | None:
        state = self.coordinator.data
        if state is None:
            return default
        value = state.model.get(code)
        return default if value is None else int(value)

    def extra_attributes(self) -> dict[str, Any]:
        state = self.coordinator.data
        if state is None:
            return {}
        attributes = {
            "cuid": state.cuid,
            "prf": state.prf,
            "data_model": state.schema.description,
            "data_model_idx": state.data_model_idx,
            "transport": self.coordinator.transport,
            "data_model_inferred": state.schema_inferred,
        }
        if state.unknown_capabilities:
            attributes["unmapped_capabilities"] = list(state.unknown_capabilities)
        return attributes
