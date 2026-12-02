"""Binary sensor: connettività cloud/MQTT e stato filtri."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory

from .coordinator import ElicaCoordinator
from .entity import ElicaEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[BinarySensorEntity] = []
    for coordinator in data["coordinators"].values():
        if coordinator.data is None:
            continue
        entities.append(ElicaConnectivity(coordinator))
        if coordinator.mqtt_client is not None:
            entities.append(ElicaMqttConnectivity(coordinator))
    async_add_entities(entities)


class ElicaConnectivity(ElicaEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "cloud_connected", "Connessione")
        self._attr_name = "Connessione cappa"

    @property
    def is_on(self) -> bool:
        state = self.coordinator.data
        return bool(state.connected) if state else False


class ElicaMqttConnectivity(ElicaEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ElicaCoordinator) -> None:
        super().__init__(coordinator, "mqtt_connected", "MQTT")
        self._attr_name = "MQTT connesso"

    @property
    def is_on(self) -> bool:
        state = self.coordinator.data
        if state is None:
            return False
        if state.mqtt_connected is not None:
            return state.mqtt_connected
        client = self.coordinator.mqtt_client
        return bool(client.connected) if client else False
