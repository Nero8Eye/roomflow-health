"""Tests of the manager wiring (evaluation, alert delivery) against a fake Home Assistant."""

from __future__ import annotations

import asyncio
import datetime as dt
import importlib
import sys
import types
from types import SimpleNamespace

import pytest

PACKAGE = "custom_components.roomflow_health"


class FakeState:
    def __init__(self, state, unit=None, seen=None):
        self.state = state
        self.attributes = {"unit_of_measurement": unit} if unit else {}
        self.last_updated = seen or dt.datetime.now(dt.UTC)
        self.last_reported = self.last_updated


class FakeStore:
    """In-memory replacement of the Home Assistant storage helper."""

    saved: dict | None = None

    def __init__(self, hass, version, key):
        self.key = key

    def __class_getitem__(cls, item):
        return cls

    async def async_load(self):
        return FakeStore.saved

    async def async_save(self, data):
        FakeStore.saved = data


class FakeHass:
    def __init__(self):
        self.config = SimpleNamespace(language="de")
        self.calls: list[tuple] = []
        self.events: list[tuple] = []
        self.tasks: list = []
        self.states = SimpleNamespace(get=lambda entity_id: self.state_map.get(entity_id))
        self.state_map: dict[str, FakeState] = {}
        self.services = SimpleNamespace(async_call=self._call)
        self.bus = SimpleNamespace(async_fire=lambda name, data: self.events.append((name, data)))

    async def _call(self, domain, service, data, blocking=False):
        self.calls.append((domain, service, data))

    def async_create_task(self, coro):
        self.tasks.append(coro)

    async def drain(self):
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            await task


@pytest.fixture
def manager_module(monkeypatch):
    def module(name, **attrs):
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, mod)
        return mod

    module("homeassistant")
    module("homeassistant.config_entries", ConfigEntry=object)
    module("homeassistant.core", CALLBACK_TYPE=object, HomeAssistant=object, callback=lambda f: f)
    module(
        "homeassistant.helpers.event",
        async_track_state_change_event=lambda hass, ids, cb: (lambda: None),
        async_track_time_interval=lambda hass, cb, interval: (lambda: None),
    )
    module("homeassistant.helpers")
    module("homeassistant.helpers.storage", Store=FakeStore)
    module("homeassistant.util")
    clock = {"now": dt.datetime(2026, 11, 3, 14, 0, tzinfo=dt.UTC)}
    module("homeassistant.util.dt", now=lambda: clock["now"])
    monkeypatch.setitem(sys.modules, f"{PACKAGE}.discovery", types.ModuleType(f"{PACKAGE}.discovery"))
    sys.modules[f"{PACKAGE}.discovery"].area_info = lambda hass, area_id: {"name": f"Name {area_id}", "floor": "OG"}
    monkeypatch.delitem(sys.modules, f"{PACKAGE}.manager", raising=False)
    mod = importlib.import_module(f"{PACKAGE}.manager")
    ticks = {"t": 1_000_000.0}
    monkeypatch.setattr(mod.time, "time", lambda: ticks["t"])
    mod.clock = clock
    mod.ticks = ticks
    yield mod
    sys.modules.pop(f"{PACKAGE}.manager", None)


def make_manager(mod, alerts=None, rooms=None):
    FakeStore.saved = None
    hass = FakeHass()
    rooms = rooms or {
        "bedroom": {
            "enabled": True,
            "type": "bedroom",
            "in_apartment": True,
            "alerts": True,
            "speakers": ["media_player.bedroom"],
            "sensors": {"co2": "sensor.co2", "humidity": "sensor.hum"},
        }
    }
    hass.state_map["sensor.co2"] = FakeState("2100", "ppm")
    hass.state_map["sensor.hum"] = FakeState("50", "%")
    manager = mod.HealthManager(hass, SimpleNamespace())
    asyncio.run(manager.async_save_user_config({"rooms": rooms, "alerts": alerts or {}}))
    return hass, manager


def advance(mod, seconds):
    mod.ticks["t"] += seconds


def refresh(hass, mod):
    """Keep sensor states looking fresh after the fake clock moved."""
    now = dt.datetime.fromtimestamp(mod.ticks["t"], dt.UTC)
    for state in hass.state_map.values():
        state.last_updated = state.last_reported = now


OPTIONS = {
    "notify_services": ["notify.mobile_app_phone", "notify.other"],
    "tts_entity": "tts.cloud",
    "levels": {"critical": {"channels": ["notify", "speaker", "persistent"], "delay": 2, "repeat": 15}},
}


def test_critical_value_alerts_after_delay_on_every_channel(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())
    assert hass.calls == []

    advance(manager_module, 121)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())

    calls = {(domain, service): data for domain, service, data in hass.calls}
    mobile = calls[("notify", "mobile_app_phone")]
    assert mobile["title"] == "Name bedroom: CO₂ kritisch"
    assert "2100 ppm" in mobile["message"]
    assert mobile["data"]["priority"] == "high" and mobile["data"]["ttl"] == 0
    assert "data" not in calls[("notify", "other")]
    speak = calls[("tts", "speak")]
    assert speak["media_player_entity_id"] == "media_player.bedroom"
    assert speak["entity_id"] == "tts.cloud" and "CO2" in speak["message"]
    assert calls[("persistent_notification", "create")]["title"] == mobile["title"]
    name, event = hass.events[0]
    assert name == "roomflow_health_alert" and event["level"] == "critical" and event["metric"] == "co2"


def test_quiet_hours_keep_speaker_silent_but_notify(manager_module):
    manager_module.clock["now"] = dt.datetime(2026, 11, 3, 23, 30, tzinfo=dt.UTC)
    hass, manager = make_manager(manager_module, OPTIONS)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 121)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())
    services = {(domain, service) for domain, service, _ in hass.calls}
    assert ("notify", "mobile_app_phone") in services
    assert ("tts", "speak") not in services


def test_recovery_message_and_dismiss(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 121)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())
    hass.calls.clear()

    hass.state_map["sensor.co2"].state = "700"
    advance(manager_module, 10)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 130)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())
    calls = {(domain, service): data for domain, service, data in hass.calls}
    assert calls[("notify", "mobile_app_phone")]["title"] == "Name bedroom: CO₂ wieder normal"
    assert ("persistent_notification", "dismiss") in calls
    assert ("tts", "speak") not in calls


def test_unreachable_sensor_alerts_after_its_own_delay(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    del hass.state_map["sensor.hum"]
    hass.state_map["sensor.co2"].state = "500"
    refresh(hass, manager_module)
    manager._recompute()
    assert manager.room("bedroom")["sensor_issues"][0]["reason"] == "offline"
    advance(manager_module, 29 * 60)
    refresh(hass, manager_module)
    manager._recompute()
    assert hass.tasks == []
    advance(manager_module, 90)
    refresh(hass, manager_module)
    manager._recompute()
    asyncio.run(hass.drain())
    title = next(data["title"] for domain, service, data in hass.calls if service == "mobile_app_phone")
    assert title == "Name bedroom: Sensor nicht verfügbar"


def test_snooze_blocks_alerts_until_cleared(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    manager.snooze("bedroom", 30)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 200)
    refresh(hass, manager_module)
    manager._recompute()
    assert hass.tasks == []
    assert manager.status()["alerts"]["snoozed"]["bedroom"] > manager_module.ticks["t"]

    manager.clear_snooze("bedroom")
    assert len(hass.tasks) == 1
    asyncio.run(hass.drain())
    assert manager.status()["alerts"]["snoozed"] == {}


def test_alert_switch_mutes_and_resumes(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    manager.set_alerts_enabled(False)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 200)
    refresh(hass, manager_module)
    manager._recompute()
    assert hass.tasks == []
    assert manager.status()["alerts"]["enabled"] is False
    manager.set_alerts_enabled(True)
    assert len(hass.tasks) == 1
    asyncio.run(hass.drain())


def test_rooms_without_alerts_are_evaluated_but_silent(manager_module):
    rooms = {
        "cellar": {
            "enabled": True,
            "type": "basement",
            "in_apartment": False,
            "alerts": False,
            "speakers": [],
            "sensors": {"co2": "sensor.co2"},
        }
    }
    hass, manager = make_manager(manager_module, OPTIONS, rooms)
    refresh(hass, manager_module)
    manager._recompute()
    advance(manager_module, 3600)
    refresh(hass, manager_module)
    manager._recompute()
    assert hass.tasks == []
    assert manager.room("cellar")["health"] in ("warning", "critical")
    assert manager.status()["apartment"]["rooms"] == 0


def test_listeners_fire_only_on_change(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    seen = []
    manager.add_listener(lambda: seen.append(1))
    refresh(hass, manager_module)
    manager._recompute()
    manager._recompute()
    assert len(seen) == 1
    hass.state_map["sensor.co2"].state = "400"
    manager._recompute()
    assert len(seen) == 2


def test_test_alert_uses_configured_channels(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    asyncio.run(manager.async_send_test("bedroom", "critical"))
    services = {(domain, service) for domain, service, _ in hass.calls}
    assert {("notify", "mobile_app_phone"), ("tts", "speak"), ("persistent_notification", "create")} <= services
    assert hass.events[0][1]["test"] is True


def test_speaker_needs_tts_or_sound(manager_module):
    hass, manager = make_manager(manager_module, {"levels": {"critical": {"channels": ["speaker"]}}})
    asyncio.run(manager.async_send_test("bedroom", "critical"))
    assert hass.calls == []
    alerts = {"sound_media": "media-source://x/ding.mp3", "volume": 40, "levels": {"critical": {"channels": ["speaker"]}}}
    hass, manager = make_manager(manager_module, alerts)
    asyncio.run(manager.async_send_test("bedroom", "critical"))
    assert [(d, s) for d, s, _ in hass.calls] == [("media_player", "volume_set"), ("media_player", "play_media")]
    assert hass.calls[0][2]["volume_level"] == 0.4


def test_scripts_receive_variables_and_failures_do_not_stop_other_channels(manager_module):
    options = {
        "notify_services": ["notify.broken", "notify.ok"],
        "scripts": ["script.ventilate"],
        "levels": {"critical": {"channels": ["notify", "script"]}},
    }
    hass, manager = make_manager(manager_module, options)

    async def flaky(domain, service, data, blocking=False):
        hass.calls.append((domain, service, data))
        if service == "broken":
            raise RuntimeError("down")

    hass.services.async_call = flaky
    asyncio.run(manager.async_send_test("bedroom", "critical"))
    services = [(d, s) for d, s, _ in hass.calls]
    assert ("notify", "ok") in services and ("script", "turn_on") in services
    script = next(data for d, s, data in hass.calls if d == "script")
    assert script["variables"]["room"] == "Name bedroom" and script["variables"]["level"] == "critical"


def test_saving_persists_and_applies_rooms_and_custom_limits(manager_module):
    hass, manager = make_manager(manager_module, OPTIONS)
    seen = []
    manager.add_config_listener(lambda: seen.append(1))
    config = {
        "types": {"custom_guest": {"name": "Gäste", "limits": {"co2": {"low_crit": None, "low_warn": None, "high_warn": 600, "high_crit": 900}}}},
        "rooms": {
            "guest": {"enabled": True, "type": "custom_guest", "sensors": {"co2": "sensor.co2"}},
            "off": {"enabled": False, "type": "other", "sensors": {}},
        },
    }
    asyncio.run(manager.async_save_user_config(config))
    assert FakeStore.saved["rooms"]["guest"]["type"] == "custom_guest"
    assert list(manager.rooms) == ["guest"]
    assert manager.rooms["guest"]["type_name"] == "Gäste"
    assert seen == [1]
    refresh(hass, manager_module)
    manager._recompute()
    metric = manager.room("guest")["metrics"]["co2"]
    assert metric["limits"]["high_crit"] == 900 and metric["level"] == "critical"
    assert manager.room_id_for_area("guest") == "guest" and manager.room_id_for_area("off") is None


def test_invalid_config_is_rejected_and_keeps_the_old_one(manager_module):
    _, manager = make_manager(manager_module, OPTIONS)
    before = manager.user_config
    bad = {"rooms": {"x": {"enabled": True, "type": "nonexistent", "sensors": {}}}}
    with pytest.raises(manager_module.ConfigError):
        asyncio.run(manager.async_save_user_config(bad))
    assert manager.user_config is before and "bedroom" in manager.rooms


def test_stored_configuration_is_loaded_on_start(manager_module):
    hass, _ = make_manager(manager_module, OPTIONS)
    stored = FakeStore.saved
    fresh = manager_module.HealthManager(hass, SimpleNamespace())
    FakeStore.saved = stored
    asyncio.run(fresh.async_start())
    assert list(fresh.rooms) == ["bedroom"]
    assert fresh.alert_settings["notify_services"] == ["notify.mobile_app_phone", "notify.other"]
