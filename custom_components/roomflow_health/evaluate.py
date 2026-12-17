"""Evaluation of sensor readings against room type thresholds (free of Home Assistant imports)."""

from __future__ import annotations

import math
from typing import Any

from .const import (
    LEVEL_CRITICAL,
    LEVEL_OK,
    LEVEL_RANK,
    LEVEL_UNKNOWN,
    LEVEL_WARNING,
    METRIC_UNITS,
    METRICS,
    SENSOR_INVALID,
    SENSOR_OFFLINE,
    SENSOR_OK,
    SENSOR_STALE,
)
from .profiles import thresholds_for

UNAVAILABLE_STATES = ("unavailable", "unknown", "none", "")

_MICROGRAM_UNITS = {"µg/m³", "μg/m³", "ug/m3", "µg/m3", "μg/m3", "ug/m³"}
_MILLIGRAM_UNITS = {"mg/m³", "mg/m3"}

# Units that make an index metric (NOx, VOC) unusable because they describe a concentration instead.
_CONCENTRATION_UNITS = _MICROGRAM_UNITS | _MILLIGRAM_UNITS | {"ppb", "ppm", "ppt"}


class ReadingError(ValueError):
    """A sensor value cannot be used; `reason` is "number" or "unit"."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _particles_per_cm3(value: float, unit: str) -> float:
    """Convert a particle count to particles per cm³ (equal to per millilitre)."""
    text = unit.lower().replace(" ", "").replace("³", "3").replace("^3", "3")
    if "0.1l" in text or "100ml" in text or "100cm" in text:
        return value / 100
    if text.endswith(("/l", "/liter", "/litre")):
        return value / 1000
    if "/m3" in text:
        return value / 1_000_000
    return value


def normalize_value(metric: str, raw: Any, unit: str | None) -> float:
    """Convert a raw state to the canonical unit of the metric or raise ReadingError."""
    try:
        value = float(str(raw).replace(",", "."))
    except (TypeError, ValueError):
        raise ReadingError("number") from None
    if not math.isfinite(value):
        raise ReadingError("number")

    unit = (unit or "").strip()
    if metric == "temperature":
        if unit == "°F":
            return (value - 32) * 5 / 9
        if unit == "K":
            return value - 273.15
        if unit not in ("°C", ""):
            raise ReadingError("unit")
        return value
    if metric == "humidity":
        if unit not in ("%", ""):
            raise ReadingError("unit")
        return value
    if metric == "co2":
        if unit not in ("ppm", ""):
            raise ReadingError("unit")
        return value
    if metric in ("nox", "voc"):
        if unit in _CONCENTRATION_UNITS:
            raise ReadingError("unit")
        return value
    if metric == "pm03":
        return _particles_per_cm3(value, unit)
    # pm1, pm25, pm10
    if unit in _MILLIGRAM_UNITS:
        return value * 1000
    if unit in _MICROGRAM_UNITS or unit == "":
        return value
    raise ReadingError("unit")


def classify(value: float, limits: dict[str, float | None]) -> tuple[str, str | None]:
    """Return (level, direction) of a value; direction is "low" or "high" when the level is not ok."""
    low_crit, low_warn = limits.get("low_crit"), limits.get("low_warn")
    high_warn, high_crit = limits.get("high_warn"), limits.get("high_crit")
    if low_crit is not None and value < low_crit:
        return LEVEL_CRITICAL, "low"
    if high_crit is not None and value > high_crit:
        return LEVEL_CRITICAL, "high"
    if low_warn is not None and value < low_warn:
        return LEVEL_WARNING, "low"
    if high_warn is not None and value > high_warn:
        return LEVEL_WARNING, "high"
    return LEVEL_OK, None


def metric_score(value: float, limits: dict[str, float | None]) -> int:
    """Score 0..100: 100 inside the good range, 75..50 for a warning, 50..0 for a critical value.

    Beyond the critical limit the score reaches 0 after the distance between warning and critical limit.
    """
    level, direction = classify(value, limits)
    if level == LEVEL_OK:
        return 100
    if direction == "high":
        warn, crit = limits.get("high_warn"), limits.get("high_crit")
        distance = value - warn
        span = (crit - warn) if crit is not None and crit > warn else None
    else:
        warn, crit = limits.get("low_warn"), limits.get("low_crit")
        distance = warn - value
        span = (warn - crit) if crit is not None and crit < warn else None
    if span is None:
        return 75 if level == LEVEL_WARNING else 50
    if level == LEVEL_WARNING:
        return _round_half_up(75 - 25 * min(distance / span, 1))
    return max(0, _round_half_up(50 - 50 * min((distance - span) / span, 1)))


def _round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def worst_level(levels: list[str]) -> str:
    """Return the worst of a list of levels; unknown when the list is empty."""
    ranked = [level for level in levels if level in LEVEL_RANK]
    if not ranked:
        return LEVEL_UNKNOWN
    return max(ranked, key=LEVEL_RANK.__getitem__)


def evaluate_room(
    room: dict[str, Any],
    readings: dict[str, dict[str, Any]],
    overrides: dict[str, Any],
    now: float,
    stale_seconds: float,
) -> dict[str, Any]:
    """Evaluate all assigned sensors of a room.

    `room` carries id, name, type and the entity ids per metric under "sensors". `readings` maps an entity id
    to {"state": str | None, "unit": str | None, "seen": float | None}; a missing entity or a None state
    counts as unreachable. A stale or unusable value is excluded from the health level.
    """
    metrics: dict[str, Any] = {}
    issues: list[dict[str, Any]] = []
    sensor_issues: list[dict[str, Any]] = []
    levels: list[str] = []
    scores: list[int] = []

    for metric in METRICS:
        entity_id = (room.get("sensors") or {}).get(metric)
        if not entity_id:
            continue
        limits = thresholds_for(room["type"], metric, overrides)
        reading = readings.get(entity_id) or {}
        state = reading.get("state")
        seen = reading.get("seen")
        entry: dict[str, Any] = {
            "entity_id": entity_id,
            "unit": METRIC_UNITS[metric],
            "limits": limits,
            "value": None,
            "level": LEVEL_UNKNOWN,
            "direction": None,
            "score": None,
            "sensor": SENSOR_OK,
            "seen": seen,
        }
        metrics[metric] = entry

        if state is None or str(state).strip().lower() in UNAVAILABLE_STATES:
            entry["sensor"] = SENSOR_OFFLINE
        else:
            try:
                value = normalize_value(metric, state, reading.get("unit"))
            except ReadingError:
                entry["sensor"] = SENSOR_INVALID
            else:
                if seen is not None and now - seen > stale_seconds:
                    entry["sensor"] = SENSOR_STALE
                entry["value"] = round(value, 2)
                if entry["sensor"] == SENSOR_OK:
                    level, direction = classify(value, limits)
                    entry["level"], entry["direction"] = level, direction
                    entry["score"] = metric_score(value, limits)
                    levels.append(level)
                    scores.append(entry["score"])
                    if level != LEVEL_OK:
                        issues.append(
                            {"metric": metric, "level": level, "direction": direction, "value": entry["value"]}
                        )
        if entry["sensor"] != SENSOR_OK:
            sensor_issues.append(
                {"metric": metric, "reason": entry["sensor"], "entity_id": entity_id, "since": seen}
            )

    issues.sort(key=lambda item: -LEVEL_RANK[item["level"]])
    return {
        "id": room["id"],
        "name": room["name"],
        "type": room["type"],
        "type_name": room.get("type_name"),
        "area_id": room.get("area_id"),
        "floor": room.get("floor"),
        "in_apartment": bool(room.get("in_apartment", True)),
        "alerts": bool(room.get("alerts", True)),
        "health": worst_level(levels),
        "score": min(scores) if scores else None,
        "metrics": metrics,
        "issues": issues,
        "sensor_issues": sensor_issues,
    }


def evaluate_apartment(name: str, rooms: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate the rooms that belong to the apartment: worst level, mean score and counts."""
    members = [room for room in rooms if room["in_apartment"]]
    scores = [room["score"] for room in members if room["score"] is not None]
    rated = [room for room in members if room["score"] is not None]
    worst = min(rated, key=lambda room: room["score"]) if rated else None
    return {
        "name": name,
        "health": worst_level([room["health"] for room in members]),
        "score": _round_half_up(sum(scores) / len(scores)) if scores else None,
        "rooms": len(members),
        "warnings": sum(1 for r in members for i in r["issues"] if i["level"] == LEVEL_WARNING),
        "criticals": sum(1 for r in members for i in r["issues"] if i["level"] == LEVEL_CRITICAL),
        "sensor_issues": sum(len(room["sensor_issues"]) for room in members),
        "worst_room": worst["name"] if worst and worst["health"] != LEVEL_OK else None,
    }
