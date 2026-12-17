"""Tests for validation and defaults of the stored configuration."""

import pytest

from custom_components.roomflow_health.config import (
    ConfigError,
    default_config,
    limit_overrides,
    normalize_config,
    type_names,
)


def test_defaults_are_complete_and_stable():
    config = default_config()
    assert config["apartment_name"] == "Wohnung" and config["stale_minutes"] == 120
    assert config["rooms"] == {} and config["types"] == {}
    assert config["alerts"]["levels"]["critical"]["channels"] == ["notify", "speaker"]
    assert normalize_config(config) == config


def test_room_is_cleaned():
    config = normalize_config(
        {
            "rooms": {
                "schlafzimmer": {
                    "enabled": 1,
                    "type": "bedroom",
                    "sensors": {"co2": "sensor.co2", "bogus": "sensor.x", "humidity": ""},
                    "speakers": ["media_player.a", "media_player.a"],
                }
            }
        }
    )
    room = config["rooms"]["schlafzimmer"]
    assert room["enabled"] is True and room["in_apartment"] is True and room["alerts"] is True
    assert room["sensors"] == {"co2": "sensor.co2"}
    assert room["speakers"] == ["media_player.a"]


@pytest.mark.parametrize(
    "rooms",
    [
        {"x": {"type": "nope"}},
        {"x": {"sensors": {"co2": "not an entity"}}},
        {"x": {"sensors": {"co2": "sensor.a", "humidity": "sensor.a"}}},
        {"bad id!": {}},
        {"x": {"speakers": ["light.kitchen"]}},
    ],
)
def test_invalid_rooms_are_rejected(rooms):
    with pytest.raises(ConfigError):
        normalize_config({"rooms": rooms})


def test_custom_type_can_be_used_and_overrides_apply():
    config = normalize_config(
        {
            "types": {
                "custom_atelier": {"name": "Atelier", "limits": {"voc": {"high_warn": 300, "high_crit": 500}}},
                "bedroom": {"limits": {"co2": {"high_warn": 800, "high_crit": 1200}}},
            },
            "rooms": {"atelier": {"type": "custom_atelier"}},
        }
    )
    assert type_names(config) == {"custom_atelier": "Atelier"}
    overrides = limit_overrides(config)
    assert overrides["custom_atelier"]["voc"]["high_warn"] == 300
    assert overrides["bedroom"]["co2"]["high_crit"] == 1200
    assert config["types"]["bedroom"]["name"] is None


@pytest.mark.parametrize(
    "types",
    [
        {"custom_x": {"name": ""}},
        {"mine": {"name": "Mine"}},
        {"custom_a": {"name": "Same"}, "custom_b": {"name": "same"}},
        {"bedroom": {"limits": {"co2": {"high_warn": 2000, "high_crit": 1000}}}},
        {"bedroom": {"limits": {"co2": {"high_warn": "abc"}}}},
    ],
)
def test_invalid_types_are_rejected(types):
    with pytest.raises(ConfigError):
        normalize_config({"types": types})


def test_room_with_a_removed_type_is_rejected():
    with pytest.raises(ConfigError):
        normalize_config({"rooms": {"a": {"type": "custom_gone"}}})


def test_alerts_are_clamped_and_validated():
    config = normalize_config(
        {
            "stale_minutes": 1,
            "apartment_name": "  ",
            "alerts": {
                "volume": 900,
                "notify_services": ["notify.mobile_app_phone"],
                "levels": {"critical": {"channels": ["speaker", "bogus"], "delay": -3, "repeat": "7"}},
                "quiet": {"start": "21:30:00", "end": "06:00"},
            },
        }
    )
    assert config["stale_minutes"] == 5 and config["apartment_name"] == "Wohnung"
    alerts = config["alerts"]
    assert alerts["volume"] == 100
    assert alerts["levels"]["critical"] == {"channels": ["speaker"], "delay": 0, "repeat": 7}
    assert alerts["quiet"]["start"] == "21:30"
    with pytest.raises(ConfigError):
        normalize_config({"alerts": {"quiet": {"start": "later"}}})
    with pytest.raises(ConfigError):
        normalize_config({"alerts": {"notify_services": ["script.x"]}})


def test_not_an_object():
    with pytest.raises(ConfigError):
        normalize_config([])
