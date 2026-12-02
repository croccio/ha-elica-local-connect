"""Sensori: filtri, allarmi, qualità aria, SNAP."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature

from .const import (
    ATTR_AIRQUALITY_INDEX,
    ATTR_CHARCOAL_FILTER,
    ATTR_FAULT_MAIN,
    ATTR_FAULT_UI,
    ATTR_GREASE_FILTER,
    ATTR_SNAP_AIR_QUALITY,
    ATTR_SNAP_ERROR,
    ATTR_SNAP_HUMIDITY,
    ATTR_SNAP_IAQ,
    ATTR_SNAP_TEMPERATURE,
)
from .coordinator import ElicaCoordinator
from .entity import ElicaEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    data = hass.data["elica_connect"][entry.entry_id]
    entities: list[SensorEntity] = []
    for coordinator in data["coordinators"].values():
        state = coordinator.data
        if state is None:
            continue
        schema = state.schema
        if schema.has(ATTR_GREASE_FILTER):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "grease_filter",
                    "Filtro grassi",
                    ATTR_GREASE_FILTER,
                    unit=PERCENTAGE,
                    icon="mdi:air-filter",
                    state_class=SensorStateClass.MEASUREMENT,
                )
            )
        if schema.has(ATTR_CHARCOAL_FILTER):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "charcoal_filter",
                    "Filtro carbone",
                    ATTR_CHARCOAL_FILTER,
                    unit=PERCENTAGE,
                    icon="mdi:air-filter",
                    state_class=SensorStateClass.MEASUREMENT,
                )
            )
        if schema.has(ATTR_FAULT_MAIN):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "fault_main",
                    "Allarmi",
                    ATTR_FAULT_MAIN,
                    icon="mdi:alert-circle-outline",
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        if schema.has(ATTR_FAULT_UI):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "fault_ui",
                    "Allarmi interfaccia",
                    ATTR_FAULT_UI,
                    icon="mdi:alert-circle-outline",
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        if schema.has(ATTR_AIRQUALITY_INDEX):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "air_quality_index",
                    "Qualità aria",
                    ATTR_AIRQUALITY_INDEX,
                    icon="mdi:blur",
                )
            )
        if schema.has(ATTR_SNAP_AIR_QUALITY):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "snap_air_quality",
                    "Qualità aria",
                    ATTR_SNAP_AIR_QUALITY,
                    icon="mdi:blur",
                )
            )
        if schema.has(ATTR_SNAP_TEMPERATURE):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "temperature",
                    "Temperatura",
                    ATTR_SNAP_TEMPERATURE,
                    device_class=SensorDeviceClass.TEMPERATURE,
                    unit=UnitOfTemperature.CELSIUS,
                    state_class=SensorStateClass.MEASUREMENT,
                )
            )
        if schema.has(ATTR_SNAP_HUMIDITY):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "humidity",
                    "Umidità",
                    ATTR_SNAP_HUMIDITY,
                    device_class=SensorDeviceClass.HUMIDITY,
                    unit=PERCENTAGE,
                    state_class=SensorStateClass.MEASUREMENT,
                )
            )
        if schema.has(ATTR_SNAP_IAQ):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "iaq",
                    "IAQ",
                    ATTR_SNAP_IAQ,
                    icon="mdi:leaf",
                )
            )
        if schema.has(ATTR_SNAP_ERROR):
            entities.append(
                ElicaSensor(
                    coordinator,
                    "error_code",
                    "Codice errore",
                    ATTR_SNAP_ERROR,
                    icon="mdi:alert",
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        # codici che nessun data model dichiara: entità generica, così nulla resta invisibile
        base = state.base_schema
        for code in sorted(state.model):
            if base.has(code):
                continue
            spec = state.schema.get(code)
            entities.append(
                ElicaSensor(
                    coordinator,
                    f"cap_{code}",
                    spec.name if spec else f"Capability {code}",
                    code,
                    icon="mdi:help-circle-outline",
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        entities.append(
            ElicaSensor(
                coordinator,
                "json_status",
                "Stato grezzo",
                None,
                icon="mdi:code-json",
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )
    async_add_entities(entities)


class ElicaSensor(ElicaEntity, SensorEntity):
    def __init__(
        self,
        coordinator: ElicaCoordinator,
        key: str,
        name: str,
        code: int | None,
        *,
        unit: str | None = None,
        icon: str | None = None,
        device_class: SensorDeviceClass | None = None,
        state_class: SensorStateClass | None = None,
        entity_category: EntityCategory | None = None,
    ) -> None:
        super().__init__(coordinator, f"sensor_{key}", name)
        self._code = code
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        self._attr_entity_category = entity_category

    @property
    def native_value(self):
        state = self.coordinator.data
        if state is None:
            return None
        if self._code is None:
            return len(state.model)
        return state.model.get(self._code)

    @property
    def extra_state_attributes(self):
        state = self.coordinator.data
        attributes = self.extra_attributes()
        if self._code is None and state is not None:
            attributes["data_model"] = {str(k): v for k, v in sorted(state.model.items())}
        if self._code is not None and state is not None:
            spec = state.schema.get(self._code)
            if spec is not None:
                attributes["attributo"] = spec.name
                if spec.is_enum:
                    attributes["valori_ammessi"] = list(spec.values or ())
        return attributes
