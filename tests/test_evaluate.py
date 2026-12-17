"""Tests for unit handling, classification, scoring and room evaluation."""

import pytest

from custom_components.roomflow_health.evaluate import (
    ReadingError,
    classify,
    evaluate_apartment,
    evaluate_room,
    metric_score,
    normalize_value,
)
from custom_components.roomflow_health.profiles import (
    all_thresholds,
    default_thresholds,
    guess_room_type,
    thresholds_for,
    validate_thresholds,
)

NOW = 1_000_000.0


def room(sensors, room_type="bedroom", **extra):
    return {"id": "r1", "name": "Schlafzimmer", "type": room_type, "sensors": sensors, **extra}


def reading(state, unit=None, seen=NOW):
    return {"state": state, "unit": unit, "seen": seen}


def test_temperature_units():
    assert normalize_value("temperature", "68", "°F") == pytest.approx(20.0)
    assert normalize_value("temperature", "293.15", "K") == pytest.approx(20.0)
    assert normalize_value("temperature", "21,5", "°C") == 21.5
    with pytest.raises(ReadingError):
        normalize_value("temperature", "21", "mm")


def test_particle_units_are_converted_to_per_cm3():
    assert normalize_value("pm03", "500", "#/0.1L") == pytest.approx(5)
    assert normalize_value("pm03", "5000", "particles/L") == pytest.approx(5)
    assert normalize_value("pm03", "5000000", "#/m³") == pytest.approx(5)
    assert normalize_value("pm03", "5", "/cm³") == 5


def test_mass_concentration_units():
    assert normalize_value("pm25", "0.012", "mg/m³") == pytest.approx(12)
    assert normalize_value("pm25", "12", "µg/m³") == 12
    with pytest.raises(ReadingError):
        normalize_value("pm25", "12", "ppb")


def test_index_metrics_reject_concentrations():
    assert normalize_value("voc", "120", None) == 120
    with pytest.raises(ReadingError):
        normalize_value("voc", "300", "µg/m³")
    with pytest.raises(ReadingError):
        normalize_value("nox", "abc", None)
    with pytest.raises(ReadingError):
        normalize_value("co2", "nan", "ppm")


def test_classify_both_directions():
    limits = {"low_crit": 12, "low_warn": 15, "high_warn": 21, "high_crit": 26}
    assert classify(18, limits) == ("ok", None)
    assert classify(21, limits) == ("ok", None)
    assert classify(21.1, limits) == ("warning", "high")
    assert classify(27, limits) == ("critical", "high")
    assert classify(14, limits) == ("warning", "low")
    assert classify(10, limits) == ("critical", "low")


def test_classify_high_only():
    limits = {"low_crit": None, "low_warn": None, "high_warn": 1000, "high_crit": 2000}
    assert classify(0, limits) == ("ok", None)
    assert classify(1500, limits) == ("warning", "high")
    assert classify(2500, limits) == ("critical", "high")


def test_score_bands():
    limits = {"low_crit": None, "low_warn": None, "high_warn": 1000, "high_crit": 2000}
    assert metric_score(800, limits) == 100
    assert 50 < metric_score(1100, limits) <= 75
    assert metric_score(1500, limits) == 63
    assert metric_score(2000, limits) == 50
    assert metric_score(2001, limits) <= 50
    assert metric_score(3000, limits) == 0
    assert metric_score(9000, limits) == 0


def test_score_low_side_and_missing_limit():
    limits = {"low_crit": 25, "low_warn": 35, "high_warn": 60, "high_crit": 70}
    assert metric_score(30, limits) == 63
    only_warn = {"low_crit": None, "low_warn": None, "high_warn": 10, "high_crit": None}
    assert metric_score(11, only_warn) == 75


def test_room_is_evaluated_per_metric_and_worst_wins():
    result = evaluate_room(
        room({"co2": "sensor.co2", "humidity": "sensor.hum", "temperature": "sensor.t"}),
        {
            "sensor.co2": reading("2100", "ppm"),
            "sensor.hum": reading("50", "%"),
            "sensor.t": reading("18", "°C"),
        },
        {},
        NOW,
        3600,
    )
    assert result["health"] == "critical"
    assert result["score"] <= 50
    assert [i["metric"] for i in result["issues"]] == ["co2"]
    assert result["metrics"]["humidity"]["level"] == "ok"
    assert result["sensor_issues"] == []


def test_room_type_changes_the_verdict():
    sensors = {"humidity": "sensor.hum"}
    data = {"sensor.hum": reading("72", "%")}
    assert evaluate_room(room(sensors, "living_room"), data, {}, NOW, 3600)["health"] == "critical"
    assert evaluate_room(room(sensors, "bathroom"), data, {}, NOW, 3600)["health"] == "ok"


def test_unreachable_stale_and_invalid_sensors():
    result = evaluate_room(
        room(
            {
                "co2": "sensor.gone",
                "humidity": "sensor.stale",
                "temperature": "sensor.bad",
                "voc": "sensor.unavail",
            }
        ),
        {
            "sensor.stale": reading("55", "%", seen=NOW - 7200),
            "sensor.bad": reading("hello", "°C"),
            "sensor.unavail": reading("unavailable"),
        },
        {},
        NOW,
        3600,
    )
    reasons = {item["metric"]: item["reason"] for item in result["sensor_issues"]}
    assert reasons == {"co2": "offline", "humidity": "stale", "temperature": "invalid", "voc": "offline"}
    assert result["health"] == "unknown"
    assert result["score"] is None
    assert result["issues"] == []


def test_stale_sensor_does_not_hide_a_real_problem():
    result = evaluate_room(
        room({"co2": "sensor.co2", "humidity": "sensor.hum"}),
        {"sensor.co2": reading("1500", "ppm"), "sensor.hum": reading("50", "%", seen=NOW - 99999)},
        {},
        NOW,
        3600,
    )
    assert result["health"] == "warning"
    assert [i["reason"] for i in result["sensor_issues"]] == ["stale"]


def test_unassigned_metrics_are_ignored():
    result = evaluate_room(room({"co2": None, "humidity": ""}), {}, {}, NOW, 3600)
    assert result["metrics"] == {}
    assert result["health"] == "unknown"


def test_user_override_replaces_defaults():
    overrides = {"bedroom": {"co2": {"high_warn": 700, "high_crit": 900}}}
    result = evaluate_room(room({"co2": "sensor.co2"}), {"sensor.co2": reading("800", "ppm")}, overrides, NOW, 3600)
    assert result["health"] == "warning"
    assert thresholds_for("bedroom", "co2", overrides)["low_warn"] is None


def test_apartment_ignores_rooms_outside_and_counts_problems():
    inside = evaluate_room(
        room({"co2": "sensor.a"}, in_apartment=True), {"sensor.a": reading("1500", "ppm")}, {}, NOW, 3600
    )
    outside = evaluate_room(
        {**room({"co2": "sensor.b"}, "basement", in_apartment=False), "id": "r2", "name": "Keller"},
        {"sensor.b": reading("5000", "ppm")},
        {},
        NOW,
        3600,
    )
    summary = evaluate_apartment("Wohnung", [inside, outside])
    assert summary["rooms"] == 1
    assert summary["health"] == "warning"
    assert summary["warnings"] == 1 and summary["criticals"] == 0
    assert summary["worst_room"] == "Schlafzimmer"


def test_empty_apartment():
    summary = evaluate_apartment("Wohnung", [])
    assert summary["health"] == "unknown" and summary["score"] is None


def test_every_builtin_profile_is_ordered():
    from custom_components.roomflow_health.const import METRICS, ROOM_TYPES

    for room_type in ROOM_TYPES:
        for metric in METRICS:
            assert validate_thresholds(default_thresholds(room_type, metric)), (room_type, metric)
        assert set(all_thresholds(room_type)) == set(METRICS)


def test_threshold_order_validation():
    assert not validate_thresholds({"low_crit": 20, "low_warn": 10, "high_warn": None, "high_crit": None})
    assert validate_thresholds({"low_crit": None, "low_warn": None, "high_warn": 5, "high_crit": None})


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Schlafzimmer", "bedroom"),
        ("Badezimmer", "bathroom"),
        ("Küche", "kitchen"),
        ("Wohnzimmer", "living_room"),
        ("Büro", "office"),
        ("Kinderzimmer", "kids_room"),
        ("Flur", "hallway"),
        ("Keller", "basement"),
        ("Terrasse", "other"),
    ],
)
def test_room_type_guess(name, expected):
    assert guess_room_type(name) == expected
