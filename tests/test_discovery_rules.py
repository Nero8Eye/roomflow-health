"""Tests for the metric guessing of sensor entities."""

import pytest

from custom_components.roomflow_health.discovery_rules import (
    guess_metric,
    suggest_sensors,
)


@pytest.mark.parametrize(
    ("device_class", "unit", "names", "expected"),
    [
        ("temperature", "°C", ["sensor.bedroom_temperature"], "temperature"),
        ("humidity", "%", ["sensor.bedroom_humidity"], "humidity"),
        ("carbon_dioxide", "ppm", ["sensor.x"], "co2"),
        ("pm25", "µg/m³", ["sensor.x"], "pm25"),
        ("pm1", "µg/m³", ["sensor.x"], "pm1"),
        ("pm10", "µg/m³", ["sensor.x"], "pm10"),
        (None, None, ["sensor.airgradient_nox_index"], "nox"),
        (None, None, ["sensor.airgradient_voc_index"], "voc"),
        (None, "ppb", ["sensor.voc"], None),
        ("volatile_organic_compounds", "µg/m³", ["sensor.tvoc"], None),
        (None, "#/0.1L", ["sensor.pm_0_3_count"], "pm03"),
        (None, None, ["sensor.particles_0_3um"], "pm03"),
        (None, "µg/m³", ["sensor.pm_2_5"], "pm25"),
        (None, "µg/m³", ["sensor.pm2_5_concentration"], "pm25"),
        (None, "µg/m³", ["sensor.pm_10"], "pm10"),
        (None, "µg/m³", ["sensor.pm1_0"], "pm1"),
        (None, "µg/m³", ["sensor.pm_1"], "pm1"),
        (None, "ppm", ["sensor.wohnzimmer_co2"], "co2"),
        (None, "ppm", ["sensor.carbon_dioxide_level"], "co2"),
        ("temperature", "°C", ["sensor.room_dew_point"], None),
        ("temperature", "°C", ["sensor.cpu_temperature"], None),
        (None, "g/m³", ["sensor.absolute_humidity"], None),
        ("temperature", "°C", ["sensor.outdoor_temperature"], None),
    ],
)
def test_guess_metric(device_class, unit, names, expected):
    assert guess_metric("sensor", device_class, unit, names) == expected


def test_only_sensors_are_considered():
    assert guess_metric("binary_sensor", "temperature", "°C", ["x"]) is None


def test_pm10_is_not_mistaken_for_pm1():
    assert guess_metric("sensor", None, "µg/m³", ["sensor.pm10"]) == "pm10"
    assert guess_metric("sensor", None, "µg/m³", ["sensor.pm1"]) == "pm1"


def test_suggestion_prefers_device_class_then_entity_id():
    picked = suggest_sensors(
        [
            {"entity_id": "sensor.b_temp", "metric": "temperature", "exact": False},
            {"entity_id": "sensor.z_temp", "metric": "temperature", "exact": True},
            {"entity_id": "sensor.a_temp", "metric": "temperature", "exact": True},
            {"entity_id": "sensor.co2", "metric": "co2", "exact": True},
            {"entity_id": "sensor.other", "metric": None, "exact": True},
        ]
    )
    assert picked == {"temperature": "sensor.a_temp", "co2": "sensor.co2"}
