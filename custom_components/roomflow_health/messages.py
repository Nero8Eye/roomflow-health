"""Texts of notifications and spoken announcements in German and English (free of Home Assistant imports)."""

from __future__ import annotations

from typing import Any

_METRIC_NAMES = {
    "de": {
        "temperature": "Temperatur",
        "humidity": "Luftfeuchtigkeit",
        "co2": "CO₂",
        "nox": "NOx-Index",
        "voc": "VOC-Index",
        "pm03": "Feinstaub PM0.3",
        "pm1": "Feinstaub PM1",
        "pm25": "Feinstaub PM2.5",
        "pm10": "Feinstaub PM10",
    },
    "en": {
        "temperature": "Temperature",
        "humidity": "Humidity",
        "co2": "CO₂",
        "nox": "NOx index",
        "voc": "VOC index",
        "pm03": "Particles PM0.3",
        "pm1": "Particles PM1",
        "pm25": "Particles PM2.5",
        "pm10": "Particles PM10",
    },
}

_SPOKEN_METRIC_NAMES = {
    "de": {
        "co2": "CO2",
        "nox": "NOx",
        "voc": "VOC",
        "pm03": "Feinstaub 0,3",
        "pm1": "Feinstaub 1",
        "pm25": "Feinstaub 2,5",
        "pm10": "Feinstaub 10",
    },
    "en": {
        "co2": "CO2",
        "nox": "NOx",
        "voc": "VOC",
        "pm03": "particles 0.3",
        "pm1": "particles 1",
        "pm25": "particles 2.5",
        "pm10": "particles 10",
    },
}

_ROOM_TYPE_NAMES = {
    "de": {
        "bedroom": "Schlafzimmer",
        "living_room": "Aufenthaltsraum",
        "bathroom": "Badezimmer",
        "kitchen": "Küche",
        "office": "Arbeitszimmer",
        "kids_room": "Kinderzimmer",
        "hallway": "Flur",
        "basement": "Keller",
        "other": "Sonstiger Raum",
    },
    "en": {
        "bedroom": "Bedroom",
        "living_room": "Living room",
        "bathroom": "Bathroom",
        "kitchen": "Kitchen",
        "office": "Office",
        "kids_room": "Kids room",
        "hallway": "Hallway",
        "basement": "Basement",
        "other": "Other room",
    },
}

_ADVICE = {
    "de": {
        ("temperature", "high"): "Bitte kühlen oder beschatten.",
        ("temperature", "low"): "Bitte heizen.",
        ("humidity", "high"): "Bitte stosslüften oder entfeuchten.",
        ("humidity", "low"): "Bitte lüften und befeuchten.",
        ("co2", "high"): "Bitte lüften.",
        ("nox", "high"): "Bitte lüften und Verbrennungsquellen prüfen.",
        ("voc", "high"): "Bitte lüften und Geruchsquellen prüfen.",
        ("pm03", "high"): "Bitte Quelle prüfen, lüften oder Luftreiniger einschalten.",
        ("pm1", "high"): "Bitte Quelle prüfen, lüften oder Luftreiniger einschalten.",
        ("pm25", "high"): "Bitte Quelle prüfen, lüften oder Luftreiniger einschalten.",
        ("pm10", "high"): "Bitte Quelle prüfen, lüften oder Luftreiniger einschalten.",
    },
    "en": {
        ("temperature", "high"): "Please cool or shade the room.",
        ("temperature", "low"): "Please heat the room.",
        ("humidity", "high"): "Please ventilate briefly or dehumidify.",
        ("humidity", "low"): "Please ventilate and humidify.",
        ("co2", "high"): "Please ventilate.",
        ("nox", "high"): "Please ventilate and check combustion sources.",
        ("voc", "high"): "Please ventilate and check for odour sources.",
        ("pm03", "high"): "Check the source, ventilate or switch on an air purifier.",
        ("pm1", "high"): "Check the source, ventilate or switch on an air purifier.",
        ("pm25", "high"): "Check the source, ventilate or switch on an air purifier.",
        ("pm10", "high"): "Check the source, ventilate or switch on an air purifier.",
    },
}

_TEXT = {
    "de": {
        "warning": "erhöht",
        "critical": "kritisch",
        "low_warning": "zu niedrig",
        "low_critical": "kritisch niedrig",
        "title_alert": "{room}: {metric} {state}",
        "title_sensor": "{room}: Sensor nicht verfügbar",
        "title_recovery": "{room}: {metric} wieder normal",
        "title_recovery_sensor": "{room}: Sensor wieder erreichbar",
        "body_alert": "{metric} in {room} ist {state}: {value}. {advice}",
        "body_sensor": "Der Sensor für {metric} in {room} {reason}.",
        "body_recovery": "{metric} in {room} ist wieder im normalen Bereich.",
        "body_recovery_sensor": "Der Sensor für {metric} in {room} liefert wieder Werte.",
        "spoken_alert": "Achtung. {metric} im Raum {room} ist {state}. {advice}",
        "spoken_sensor": "Hinweis. Der Sensor für {metric} im Raum {room} {reason}.",
        "offline": "ist nicht erreichbar",
        "stale": "meldet seit längerer Zeit keine Werte",
        "invalid": "liefert keine verwertbaren Werte",
        "test": "Dies ist eine Testmeldung von RoomFlow Health.",
        "test_title": "RoomFlow Health Test",
    },
    "en": {
        "warning": "elevated",
        "critical": "critical",
        "low_warning": "too low",
        "low_critical": "critically low",
        "title_alert": "{room}: {metric} {state}",
        "title_sensor": "{room}: sensor unavailable",
        "title_recovery": "{room}: {metric} back to normal",
        "title_recovery_sensor": "{room}: sensor reachable again",
        "body_alert": "{metric} in {room} is {state}: {value}. {advice}",
        "body_sensor": "The {metric} sensor in {room} {reason}.",
        "body_recovery": "{metric} in {room} is back in the normal range.",
        "body_recovery_sensor": "The {metric} sensor in {room} reports values again.",
        "spoken_alert": "Attention. {metric} in the {room} is {state}. {advice}",
        "spoken_sensor": "Notice. The {metric} sensor in the {room} {reason}.",
        "offline": "is unreachable",
        "stale": "has not reported for a long time",
        "invalid": "reports unusable values",
        "test": "This is a test message from RoomFlow Health.",
        "test_title": "RoomFlow Health test",
    },
}


def language_of(code: str | None) -> str:
    """Return "de" for German locales and "en" for everything else."""
    return "de" if (code or "").lower().startswith("de") else "en"


def metric_name(lang: str, metric: str) -> str:
    return _METRIC_NAMES[lang].get(metric, metric)


def room_type_name(lang: str, room_type: str) -> str:
    return _ROOM_TYPE_NAMES[lang].get(room_type, room_type)


def format_value(value: Any, unit: str) -> str:
    """Format a value with its unit, dropping a trailing .0."""
    if value is None:
        return "–"
    number = f"{round(float(value), 1):g}"
    return f"{number} {unit}".strip()


def build(lang: str, action: dict[str, Any]) -> dict[str, str]:
    """Return title, message and spoken text for an alert or recovery action."""
    text = _TEXT[lang]
    condition = action["condition"]
    metric = condition.get("metric")
    room = condition["room_name"]
    name = metric_name(lang, metric) if metric else ""
    spoken_name = _SPOKEN_METRIC_NAMES[lang].get(metric, name)
    recovery = action["type"] == "recovery"

    if condition["level"] == "sensor":
        reason = text.get(condition.get("reason", "offline"), text["offline"])
        if recovery:
            return {
                "title": text["title_recovery_sensor"].format(room=room),
                "message": text["body_recovery_sensor"].format(metric=name, room=room),
                "spoken": "",
            }
        return {
            "title": text["title_sensor"].format(room=room),
            "message": text["body_sensor"].format(metric=name, room=room, reason=reason),
            "spoken": text["spoken_sensor"].format(metric=spoken_name, room=room, reason=reason),
        }

    if recovery:
        return {
            "title": text["title_recovery"].format(room=room, metric=name),
            "message": text["body_recovery"].format(room=room, metric=name),
            "spoken": "",
        }

    direction = condition.get("direction") or "high"
    state = text[condition["level"]] if direction == "high" else text[f"low_{condition['level']}"]
    advice = _ADVICE[lang].get((metric, direction), "")
    value = format_value(condition.get("value"), condition.get("unit", ""))
    return {
        "title": text["title_alert"].format(room=room, metric=name, state=state),
        "message": text["body_alert"].format(room=room, metric=name, state=state, value=value, advice=advice).strip(),
        "spoken": text["spoken_alert"].format(room=room, metric=spoken_name, state=state, advice=advice).strip(),
    }


def sample_texts(lang: str) -> dict[str, str]:
    """Return the texts of a test alert."""
    text = _TEXT[lang]
    return {"title": text["test_title"], "message": text["test"], "spoken": text["test"]}
