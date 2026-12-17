"""Guess which health metric a sensor entity measures (free of Home Assistant imports)."""

from __future__ import annotations

import re

# Home Assistant device classes that map one to one to a metric.
_DEVICE_CLASSES = {
    "temperature": "temperature",
    "humidity": "humidity",
    "carbon_dioxide": "co2",
    "pm1": "pm1",
    "pm25": "pm25",
    "pm10": "pm10",
    "volatile_organic_compounds_parts": None,
    "volatile_organic_compounds": None,
}

# Sensors that sound like a metric but measure something else.
_EXCLUDE = re.compile(
    r"dew|taupunkt|feels|apparent|gefühlt|heat index|cpu|chip|battery|batterie|setpoint|soll|target|absolute|"
    r"outdoor|outside|aussen|außen|draussen|forecast|vorhersage"
)

# Name patterns in priority order. Names are lower-cased with separators replaced by spaces.
_NAME_RULES = (
    ("pm03", re.compile(r"\bpm ?0 ?3\b|\bpm ?03\b|\b0 ?3 ?(um|µm|μm)\b|particles? (count )?0 ?3")),
    ("nox", re.compile(r"\bnox\b")),
    ("voc", re.compile(r"\bvoc\b|volatile")),
    ("pm25", re.compile(r"\bpm ?2 ?5\b|\bpm ?25\b")),
    ("pm10", re.compile(r"\bpm ?10\b")),
    ("pm1", re.compile(r"\bpm ?1( 0)?\b")),
    ("co2", re.compile(r"\bco ?2\b|co₂|carbon dioxide|kohlendioxid")),
    ("humidity", re.compile(r"humidity|luftfeuchte|luftfeuchtigkeit|feuchtigkeit")),
    ("temperature", re.compile(r"temperature|temperatur")),
)

_TEMPERATURE_UNITS = ("°C", "°F", "K")


def _normalize(text: str) -> str:
    return re.sub(r"[_\-.:/]+", " ", text.lower())


def guess_metric(
    domain: str, device_class: str | None, unit: str | None, names: list[str | None]
) -> str | None:
    """Return the metric a sensor most likely measures, or None.

    The device class wins; for sensors without a usable class (NOx and VOC indices, particle counts) the
    entity id and names are searched. Concentration sensors in µg/m³ or ppb are not accepted for the NOx
    and VOC indices, and absolute humidity or dew point sensors are skipped.
    """
    if domain != "sensor":
        return None
    unit = (unit or "").strip()
    text = _normalize(" ".join(name for name in names if name))
    if _EXCLUDE.search(text):
        return None

    if device_class in _DEVICE_CLASSES:
        metric = _DEVICE_CLASSES[device_class]
        if metric is not None:
            return _accept(metric, unit)
    for metric, pattern in _NAME_RULES:
        if pattern.search(text):
            guessed = _accept(metric, unit)
            if guessed:
                return guessed
    return None


def _accept(metric: str, unit: str) -> str | None:
    if metric == "temperature" and unit and unit not in _TEMPERATURE_UNITS:
        return None
    if metric == "humidity" and unit and unit != "%":
        return None
    if metric in ("nox", "voc") and unit.lower() in ("µg/m³", "μg/m³", "ug/m3", "µg/m3", "ppb", "ppm", "mg/m³"):
        return None
    return metric


def suggest_sensors(candidates: list[dict]) -> dict[str, str]:
    """Pick one entity per metric from candidates [{"entity_id", "metric", "exact"}].

    An entity found through its device class is preferred over one found through its name; ties are broken
    by entity id so the suggestion is stable.
    """
    best: dict[str, tuple[int, str]] = {}
    for candidate in candidates:
        metric = candidate.get("metric")
        if not metric:
            continue
        rank = (0 if candidate.get("exact") else 1, candidate["entity_id"])
        if metric not in best or rank < best[metric]:
            best[metric] = rank
    return {metric: rank[1] for metric, rank in best.items()}
