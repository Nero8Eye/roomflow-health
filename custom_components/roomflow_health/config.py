"""Storage format and validation of the user configuration (free of Home Assistant imports).

Shape of the stored configuration:

    {
      "version": 1,
      "apartment_name": "Wohnung",
      "stale_minutes": 120,
      "types": {"<type id>": {"name": str | None, "limits": {"<metric>": {low_crit, low_warn, high_warn, high_crit}}}},
      "rooms": {"<area id>": {"enabled", "type", "in_apartment", "alerts", "speakers", "sensors": {"<metric>": entity id}}},
      "alerts": {... see DEFAULT_ALERTS ...}
    }

`types` holds the limit overrides of the built-in room types and every custom type (ids start with "custom_").
"""

from __future__ import annotations

import math
import re
from typing import Any

from .alerts import _minutes_of_day
from .const import (
    ALERT_CHANNELS,
    ALERT_LEVELS,
    DEFAULT_ALERTS,
    DEFAULT_STALE_MINUTES,
    METRICS,
    ROOM_TYPES,
    THRESHOLD_KEYS,
)
from .profiles import validate_thresholds

CONFIG_VERSION = 1
DEFAULT_APARTMENT_NAME = "Wohnung"
MAX_ROOMS = 100
MAX_CUSTOM_TYPES = 30

_TYPE_ID = re.compile(r"^custom_[a-z0-9_]{1,32}$")
_AREA_ID = re.compile(r"^[A-Za-z0-9_\-]{1,100}$")
_ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


class ConfigError(ValueError):
    """The configuration is invalid; the message is shown to the user."""


def default_config() -> dict[str, Any]:
    """Return the configuration of a fresh installation."""
    return normalize_config({})


def normalize_config(raw: Any) -> dict[str, Any]:
    """Validate a configuration, fill in defaults and return the cleaned copy; raises ConfigError."""
    if not isinstance(raw, dict):
        raise ConfigError("The configuration must be an object")
    types = _normalize_types(raw.get("types"))
    return {
        "version": CONFIG_VERSION,
        "apartment_name": str(raw.get("apartment_name") or DEFAULT_APARTMENT_NAME).strip()[:40] or DEFAULT_APARTMENT_NAME,
        "stale_minutes": int(_clamp(raw.get("stale_minutes"), DEFAULT_STALE_MINUTES, 5, 1440)),
        "types": types,
        "rooms": _normalize_rooms(raw.get("rooms"), types),
        "alerts": clean_alerts(raw.get("alerts")),
    }


def limit_overrides(config: dict[str, Any]) -> dict[str, dict[str, dict[str, float | None]]]:
    """Return {type id: {metric: limits}} as expected by profiles.thresholds_for."""
    return {type_id: spec["limits"] for type_id, spec in config["types"].items() if spec["limits"]}


def type_names(config: dict[str, Any]) -> dict[str, str]:
    """Return the names of the custom room types."""
    return {type_id: spec["name"] for type_id, spec in config["types"].items() if spec["name"]}


def _normalize_types(raw: Any) -> dict[str, dict[str, Any]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError("The room types must be an object")
    types: dict[str, dict[str, Any]] = {}
    for type_id, spec in raw.items():
        builtin = type_id in ROOM_TYPES
        if not builtin and not _TYPE_ID.match(str(type_id)):
            raise ConfigError(f"Invalid room type id: {type_id}")
        spec = spec if isinstance(spec, dict) else {}
        name = str(spec.get("name") or "").strip()[:40]
        if not builtin and not name:
            raise ConfigError("A custom room type needs a name")
        limits: dict[str, dict[str, float | None]] = {}
        for metric, values in (spec.get("limits") or {}).items():
            if metric not in METRICS or not isinstance(values, dict):
                continue
            cleaned = {key: _number(values.get(key)) for key in THRESHOLD_KEYS}
            if not validate_thresholds(cleaned):
                label = name or type_id
                raise ConfigError(
                    f"{label} / {metric}: the limits must be ordered critical below, warning below, warning above, critical above"
                )
            limits[metric] = cleaned
        types[type_id] = {"name": None if builtin else name, "limits": limits}
    if sum(1 for type_id in types if type_id not in ROOM_TYPES) > MAX_CUSTOM_TYPES:
        raise ConfigError("Too many custom room types")
    names = [spec["name"].lower() for spec in types.values() if spec["name"]]
    if len(names) != len(set(names)):
        raise ConfigError("Custom room types need different names")
    return types


def _normalize_rooms(raw: Any, types: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError("The rooms must be an object")
    if len(raw) > MAX_ROOMS:
        raise ConfigError("Too many rooms")
    rooms: dict[str, dict[str, Any]] = {}
    for area_id, spec in raw.items():
        if not _AREA_ID.match(str(area_id)) or not isinstance(spec, dict):
            raise ConfigError(f"Invalid room: {area_id}")
        room_type = str(spec.get("type") or "other")
        if room_type not in ROOM_TYPES and room_type not in types:
            raise ConfigError(f"Unknown room type {room_type} in room {area_id}")
        sensors: dict[str, str] = {}
        for metric, entity_id in (spec.get("sensors") or {}).items():
            if metric not in METRICS or not entity_id:
                continue
            if not _ENTITY_ID.match(str(entity_id)):
                raise ConfigError(f"Invalid sensor {entity_id} in room {area_id}")
            sensors[metric] = str(entity_id)
        if len(set(sensors.values())) != len(sensors):
            raise ConfigError(f"Room {area_id}: the same sensor is assigned to more than one value")
        rooms[str(area_id)] = {
            "enabled": bool(spec.get("enabled", False)),
            "type": room_type,
            "in_apartment": bool(spec.get("in_apartment", True)),
            "alerts": bool(spec.get("alerts", True)),
            "speakers": _id_list(spec.get("speakers"), "media_player"),
            "sensors": sensors,
        }
    return rooms


def clean_alerts(raw: Any) -> dict[str, Any]:
    """Validate the alert settings (times in minutes) and fill in defaults."""
    raw = raw if isinstance(raw, dict) else {}
    stored_levels = raw.get("levels") if isinstance(raw.get("levels"), dict) else {}
    levels: dict[str, Any] = {}
    for level in ALERT_LEVELS:
        stored = stored_levels.get(level) if isinstance(stored_levels.get(level), dict) else {}
        base = DEFAULT_ALERTS["levels"][level]
        channels = stored.get("channels", base["channels"])
        levels[level] = {
            "channels": [c for c in ALERT_CHANNELS if c in (channels or [])],
            "delay": _clamp(stored.get("delay"), base["delay"], 0, 1440),
            "repeat": _clamp(stored.get("repeat"), base["repeat"], 0, 10080),
        }
    quiet = {**DEFAULT_ALERTS["quiet"], **(raw.get("quiet") if isinstance(raw.get("quiet"), dict) else {})}
    for key in ("start", "end"):
        text = str(quiet[key])
        if _minutes_of_day(text, -1) < 0:
            raise ConfigError("Quiet hours need times in the form HH:MM")
        quiet[key] = text[:5]
    return {
        "notify_services": _id_list(raw.get("notify_services"), "notify"),
        "speakers": _id_list(raw.get("speakers"), "media_player"),
        "tts_entity": _single_id(raw.get("tts_entity"), "tts"),
        "sound_media": str(raw.get("sound_media") or "").strip()[:500],
        "volume": _clamp(raw.get("volume"), DEFAULT_ALERTS["volume"], 0, 100),
        "scripts": _id_list(raw.get("scripts"), "script"),
        "recovery": bool(raw.get("recovery", DEFAULT_ALERTS["recovery"])),
        "clear_minutes": _clamp(raw.get("clear_minutes"), DEFAULT_ALERTS["clear_minutes"], 0, 120),
        "levels": levels,
        "quiet": {
            "enabled": bool(quiet["enabled"]),
            "start": quiet["start"],
            "end": quiet["end"],
            "speaker": bool(quiet["speaker"]),
            "warnings": bool(quiet["warnings"]),
        },
    }


def _id_list(values: Any, domain: str) -> list[str]:
    result: list[str] = []
    for value in values or []:
        text = str(value).strip()
        if not text:
            continue
        if not _ENTITY_ID.match(text) or text.split(".")[0] != domain:
            raise ConfigError(f"{text} is not a valid {domain} entity")
        if text not in result:
            result.append(text)
    return result


def _single_id(value: Any, domain: str) -> str:
    return _id_list([value], domain)[0] if value else ""


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"{value!r} is not a number") from None
    if not math.isfinite(number):
        raise ConfigError(f"{value!r} is not a number")
    return int(number) if number.is_integer() else number


def _clamp(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = float(default)
    number = min(high, max(low, number))
    return int(number) if number.is_integer() else number
