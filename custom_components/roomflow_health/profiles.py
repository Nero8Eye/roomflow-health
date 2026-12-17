"""Health thresholds per room type (free of Home Assistant imports).

Every threshold set has four limits: below `low_crit` or above `high_crit` a value is critical, below
`low_warn` or above `high_warn` it is a warning, in between it is fine. A limit of None is not used.

The defaults follow common indoor air guidance: CO2 after the German Federal Environment Agency
(1000 ppm / 2000 ppm), relative humidity 40 to 60 %, particulate matter after the WHO 24 h guideline values.
The NOx and VOC index limits and the particle count limits are rules of thumb, not standards; they can be
adjusted per room type in the RoomFlow Health panel.
"""

from __future__ import annotations

import itertools
from typing import Any

from .const import METRICS, ROOM_TYPES, THRESHOLD_KEYS


def _t(low_crit, low_warn, high_warn, high_crit) -> dict[str, float | None]:
    return {
        "low_crit": low_crit,
        "low_warn": low_warn,
        "high_warn": high_warn,
        "high_crit": high_crit,
    }


_BASE: dict[str, dict[str, float | None]] = {
    "temperature": _t(16, 19, 25, 28),
    "humidity": _t(25, 35, 60, 70),
    "co2": _t(None, None, 1000, 2000),
    "nox": _t(None, None, 50, 150),
    "voc": _t(None, None, 150, 250),
    "pm03": _t(None, None, 150, 600),
    "pm1": _t(None, None, 10, 25),
    "pm25": _t(None, None, 15, 35),
    "pm10": _t(None, None, 45, 100),
}

_OVERRIDES: dict[str, dict[str, dict[str, float | None]]] = {
    "living_room": {},
    "bedroom": {
        "temperature": _t(12, 15, 21, 26),
        "humidity": _t(30, 40, 60, 70),
        "co2": _t(None, None, 1000, 1800),
    },
    "bathroom": {
        "temperature": _t(16, 20, 26, 30),
        "humidity": _t(25, 35, 75, 90),
        "co2": _t(None, None, 1500, 3000),
        "voc": _t(None, None, 200, 350),
    },
    "kitchen": {
        "temperature": _t(14, 18, 26, 30),
        "humidity": _t(25, 35, 65, 75),
        "co2": _t(None, None, 1200, 2500),
        "nox": _t(None, None, 100, 300),
        "voc": _t(None, None, 250, 400),
        "pm03": _t(None, None, 300, 1200),
        "pm1": _t(None, None, 20, 50),
        "pm25": _t(None, None, 25, 75),
        "pm10": _t(None, None, 75, 150),
    },
    "office": {
        "co2": _t(None, None, 1000, 1800),
    },
    "kids_room": {
        "temperature": _t(14, 17, 22, 26),
        "humidity": _t(30, 40, 60, 70),
        "co2": _t(None, None, 1000, 1800),
        "pm25": _t(None, None, 12, 30),
        "pm10": _t(None, None, 40, 90),
    },
    "hallway": {
        "temperature": _t(12, 16, 26, 30),
        "humidity": _t(25, 30, 65, 75),
        "co2": _t(None, None, 1200, 2500),
    },
    "basement": {
        "temperature": _t(5, 10, 22, 28),
        "humidity": _t(20, 30, 60, 70),
        "co2": _t(None, None, 1200, 2500),
    },
    "other": {},
}

# Words in an area name that hint at a room type, checked in this order.
_NAME_HINTS = (
    ("bedroom", ("schlaf", "bedroom", "bed room", "master")),
    ("kids_room", ("kinder", "kids", "child", "baby", "spielzimmer")),
    ("bathroom", ("bad", "bath", "wc", "dusche", "shower", "toilet", "gäste-wc", "gaeste-wc")),
    ("kitchen", ("küche", "kueche", "kitchen", "kochen")),
    ("office", ("büro", "buero", "office", "arbeit", "study", "homeoffice")),
    ("hallway", ("flur", "gang", "korridor", "hall", "entrée", "entree", "eingang", "diele")),
    ("basement", ("keller", "basement", "cellar", "estrich", "dachboden", "garage", "waschküche")),
    ("living_room", ("wohn", "living", "stube", "essz", "esszimmer", "aufenthalt", "salon", "lounge")),
)


def default_thresholds(room_type: str, metric: str) -> dict[str, float | None]:
    """Return the built-in thresholds of a metric for a room type."""
    if room_type not in ROOM_TYPES:
        room_type = "other"
    return dict(_OVERRIDES.get(room_type, {}).get(metric, _BASE[metric]))


def thresholds_for(
    room_type: str, metric: str, overrides: dict[str, Any] | None = None
) -> dict[str, float | None]:
    """Return the effective thresholds: a user override replaces the built-in set of that metric."""
    custom = ((overrides or {}).get(room_type) or {}).get(metric)
    if isinstance(custom, dict):
        return {key: _number(custom.get(key)) for key in THRESHOLD_KEYS}
    return default_thresholds(room_type, metric)


def all_thresholds(room_type: str, overrides: dict[str, Any] | None = None) -> dict[str, dict]:
    """Return the effective thresholds of every metric for a room type."""
    return {metric: thresholds_for(room_type, metric, overrides) for metric in METRICS}


def validate_thresholds(values: dict[str, float | None]) -> bool:
    """Return True when the limits that are set are ordered low_crit <= low_warn <= high_warn <= high_crit."""
    chain = [values.get(key) for key in THRESHOLD_KEYS if values.get(key) is not None]
    return all(a <= b for a, b in itertools.pairwise(chain))


def guess_room_type(area_name: str) -> str:
    """Guess the room type from the name of an area; falls back to "other"."""
    name = (area_name or "").lower()
    for room_type, words in _NAME_HINTS:
        if any(word in name for word in words):
            return room_type
    return "other"


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
