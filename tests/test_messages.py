"""Tests for the notification texts."""

from custom_components.roomflow_health import messages


def action(kind="alert", **condition):
    base = {
        "room_id": "r1",
        "room_name": "Schlafzimmer",
        "metric": "co2",
        "level": "critical",
        "direction": "high",
        "value": 2150.0,
        "unit": "ppm",
    }
    return {"type": kind, "condition": {**base, **condition}}


def test_german_alert_text_has_value_and_advice():
    texts = messages.build("de", action())
    assert texts["title"] == "Schlafzimmer: CO₂ kritisch"
    assert "2150 ppm" in texts["message"]
    assert "lüften" in texts["message"]
    assert "CO2" in texts["spoken"] and "Schlafzimmer" in texts["spoken"]


def test_low_value_wording():
    texts = messages.build("de", action(metric="humidity", level="warning", direction="low", value=28.5, unit="%"))
    assert "zu niedrig" in texts["title"]
    assert "28.5 %" in texts["message"]


def test_english_texts():
    texts = messages.build("en", action(metric="pm25", level="warning", value=20, unit="µg/m³"))
    assert texts["title"] == "Schlafzimmer: Particles PM2.5 elevated"
    assert "20 µg/m³" in texts["message"]


def test_sensor_and_recovery_texts():
    sensor = messages.build("de", action(level="sensor", reason="stale"))
    assert "nicht verfügbar" in sensor["title"] and "längerer Zeit" in sensor["message"]
    assert messages.build("de", action("recovery"))["title"] == "Schlafzimmer: CO₂ wieder normal"
    assert messages.build("de", action("recovery", level="sensor"))["spoken"] == ""


def test_language_selection():
    assert messages.language_of("de-CH") == "de"
    assert messages.language_of("fr") == "en"
    assert messages.language_of(None) == "en"
