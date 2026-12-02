"""Read Elica data models (assets/datamodel/DM*.json).

The integration does not know individual models: each device declares a
``dataModelIdx``, which determines the available capabilities, ranges and
allowed enums.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .attributes import name_of
from .const import (
    ATTR_AIRQUALITY_INDEX,
    ATTR_AMBIENT_INTENSITY,
    ATTR_CHARCOAL_FILTER,
    ATTR_FAN_MODE,
    ATTR_FAN_SPEED,
    ATTR_GREASE_FILTER,
    ATTR_LIGHT_COLOR_TEMP,
    ATTR_LIGHT_INTENSITY,
    ATTR_REMOTE_ENABLED,
    ATTR_SNAP_FAN_SPEED,
    ATTR_SNAP_LED_ON,
    ATTR_SNAP_MODE,
    DATA_MODELS,
    FAN_SPEED_COUNTS,
)

DATA_DIR = Path(__file__).parent / "datamodel"


@dataclass(frozen=True)
class Field:
    code: int
    name: str
    minimum: int | None = None
    maximum: int | None = None
    values: tuple[int, ...] | None = None

    @property
    def is_enum(self) -> bool:
        return bool(self.values)

    def clamp(self, value: int) -> int:
        value = int(value)
        if self.values:
            if value in self.values:
                return value
            return min(self.values, key=lambda item: abs(item - value))
        if self.minimum is not None:
            value = max(self.minimum, value)
        if self.maximum is not None:
            value = min(self.maximum, value)
        return value


@dataclass(frozen=True)
class DataModel:
    index: int
    description: str
    fields: dict[int, Field] = field(default_factory=dict)

    def has(self, code: int) -> bool:
        return code in self.fields

    def get(self, code: int) -> Field | None:
        return self.fields.get(code)

    def range_of(self, code: int) -> tuple[int, int] | None:
        spec = self.fields.get(code)
        if not spec or spec.minimum is None or spec.maximum is None:
            return None
        return spec.minimum, spec.maximum

    @property
    def is_snap(self) -> bool:
        return self.index == 16

    # ------------------------------------------------------------- feature flag
    @property
    def max_fan_speed(self) -> int:
        """Selectable speeds.

        The JSON range reaches 5 because it includes boost levels: the real
        speed count is indicated by the model name (3S1I, 4S1I).
        """
        return FAN_SPEED_COUNTS.get(self.index, 3)

    @property
    def supports_fan(self) -> bool:
        return self.has(ATTR_SNAP_FAN_SPEED) or self.has(ATTR_FAN_SPEED)

    @property
    def supports_light(self) -> bool:
        return self.has(ATTR_LIGHT_INTENSITY) or self.has(ATTR_SNAP_LED_ON)

    @property
    def supports_color_temp(self) -> bool:
        return self.has(ATTR_LIGHT_COLOR_TEMP)

    @property
    def supports_ambient_light(self) -> bool:
        return self.has(ATTR_AMBIENT_INTENSITY)

    @property
    def supports_auto(self) -> bool:
        return not self.is_snap and self.has(ATTR_FAN_MODE) and not self.has(ATTR_SNAP_MODE)

    @property
    def supports_filters(self) -> bool:
        return self.has(ATTR_GREASE_FILTER) or self.has(ATTR_CHARCOAL_FILTER)

    @property
    def supports_air_quality(self) -> bool:
        return self.has(ATTR_AIRQUALITY_INDEX)

    @property
    def supports_remote(self) -> bool:
        return self.has(ATTR_REMOTE_ENABLED)


@lru_cache(maxsize=32)
def load(index: int) -> DataModel:
    """Load a device data model. If missing, use a minimal profile (DM9)."""
    filename = DATA_MODELS.get(index)
    if filename is None:
        # unknown model: generic 3-speed hood profile
        filename = DATA_MODELS[8]

    path = DATA_DIR / filename
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {"index": index, "description": "fallback", "fields": []}

    fields: dict[int, Field] = {}
    for item in raw.get("fields", []):
        try:
            code = int(str(item["key"]), 16)
        except (KeyError, TypeError, ValueError):
            continue
        bounds = item.get("range") or {}
        enum_values = None
        values = item.get("values") or {}
        if isinstance(values, dict) and values.get("value"):
            enum_values = tuple(int(v) for v in values["value"])
        fields[code] = Field(
            code=code,
            name=item.get("dbAttribute") or f"attr_{code}",
            minimum=bounds.get("min"),
            maximum=bounds.get("max"),
            values=enum_values,
        )
    return DataModel(index=index, description=raw.get("description", ""), fields=fields)


def clamp(index: int, code: int, value: int) -> int:
    spec = load(index).get(code)
    return spec.clamp(value) if spec else int(value)


@lru_cache(maxsize=64)
def _load_extended_cached(index: int, codes: tuple[int, ...]) -> DataModel:
    base = load(index)
    missing = [code for code in codes if code not in base.fields]
    if not missing:
        return base
    fields = dict(base.fields)
    for code in missing:
        fields[code] = Field(code=code, name=name_of(code), minimum=0, maximum=255)
    return DataModel(index=base.index, description=base.description, fields=fields)


def load_extended(index: int, codes: object = ()) -> DataModel:
    """Device schema enriched with the codes actually observed.

    If the hood exposes a code no `DM*.json` declares, a generic field (0-255)
    is still created so the corresponding entity exists: its name comes from
    the attribute table, or `capability_<n>`.
    """
    normalized = tuple(sorted({int(code) for code in codes}))
    return _load_extended_cached(int(index), normalized)


def guess(model: dict[int, int]) -> tuple[int, float]:
    """Choose the data model that best covers the observed codes.

    Used for the Direct transport: the hood does not declare ``dataModelIdx``,
    but exposes its REFIDs, from which the most likely schema is derived.
    Returns (index, score 0..1).
    """
    codes = {int(code) for code in model}
    if not codes:
        return 8, 0.0
    best_index, best_score = 8, -1.0
    for index in DATA_MODELS:
        fields = set(load(index).fields)
        if not fields:
            continue
        covered = len(codes & fields) / len(codes)
        extra = len(fields - codes) / len(fields)
        score = covered - 0.15 * extra
        if score > best_score:
            best_index, best_score = index, score
    return best_index, max(0.0, best_score)


def available_models() -> dict[int, str]:
    return {index: load(index).description for index in DATA_MODELS}
