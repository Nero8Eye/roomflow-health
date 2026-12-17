"""Tests for the alert engine: delay, repeat, quiet hours, snooze, acknowledge and recovery."""

from custom_components.roomflow_health.alerts import (
    AlertEngine,
    in_quiet_hours,
    normalize_alerts,
)


def settings(**levels):
    base = {
        "levels": {
            "warning": {"channels": ["notify"], "delay": 10, "repeat": 60},
            "critical": {"channels": ["notify", "speaker"], "delay": 2, "repeat": 15},
            "sensor": {"channels": ["notify"], "delay": 30, "repeat": 0},
        },
        "clear_minutes": 2,
    }
    for level, values in levels.items():
        base["levels"][level].update(values)
    return normalize_alerts(base)


def cond(level="critical", room_id="r1", metric="co2"):
    return {"room_id": room_id, "room_name": "Schlafzimmer", "metric": metric, "level": level, "value": 2100}


KEY = "r1:co2:health"
MIN = 60


def run(engine, now, conditions, **kwargs):
    return engine.update(now, conditions, kwargs.pop("quiet", False), **kwargs)


def test_alert_waits_for_the_delay():
    engine = AlertEngine(settings())
    assert run(engine, 0, {KEY: cond()}) == []
    assert run(engine, 119, {KEY: cond()}) == []
    actions = run(engine, 120, {KEY: cond()})
    assert len(actions) == 1
    assert actions[0]["type"] == "alert"
    assert actions[0]["channels"] == ["notify", "speaker"]


def test_alert_repeats_after_the_interval_only():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    assert run(engine, 120, {KEY: cond()})
    assert run(engine, 120 + 14 * MIN, {KEY: cond()}) == []
    assert run(engine, 120 + 15 * MIN, {KEY: cond()})


def test_repeat_zero_sends_once():
    engine = AlertEngine(settings(critical={"repeat": 0}))
    run(engine, 0, {KEY: cond()})
    assert run(engine, 120, {KEY: cond()})
    assert run(engine, 10_000, {KEY: cond()}) == []


def test_short_spike_never_alerts_and_resets():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    assert run(engine, 60, {}) == []
    assert run(engine, 200, {}) == []
    assert KEY not in engine.episodes
    run(engine, 210, {KEY: cond()})
    assert run(engine, 300, {KEY: cond()}) == []


def test_escalation_restarts_the_delay_of_the_new_level():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond("warning")})
    assert run(engine, 10 * MIN, {KEY: cond("warning")})[0]["level"] == "warning"
    assert run(engine, 10 * MIN + 30, {KEY: cond("critical")}) == []
    actions = run(engine, 10 * MIN + 150, {KEY: cond("critical")})
    assert actions and actions[0]["level"] == "critical"


def test_recovery_after_clear_time_only_when_something_was_sent():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    run(engine, 120, {KEY: cond()})
    assert run(engine, 130, {}) == []
    actions = run(engine, 130 + 2 * MIN, {})
    assert [a["type"] for a in actions] == ["recovery"]
    assert actions[0]["channels"] == ["notify"]
    assert engine.episodes == {}


def test_flapping_inside_the_clear_time_keeps_the_episode():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    run(engine, 120, {KEY: cond()})
    run(engine, 130, {})
    assert run(engine, 190, {KEY: cond()}) == []
    assert KEY in engine.episodes
    assert run(engine, 200, {}) == []


def test_no_recovery_for_unsent_episode_or_when_disabled():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    run(engine, 30, {})
    assert run(engine, 30 + 2 * MIN, {}) == []

    quiet_engine = AlertEngine(normalize_alerts({"recovery": False, "levels": {"critical": {"delay": 0}}}))
    run(quiet_engine, 0, {KEY: cond()})
    run(quiet_engine, 1, {})
    assert run(quiet_engine, 10_000, {}) == []


def test_quiet_hours_mute_speaker_and_warnings_but_not_critical_notifications():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()}, quiet=True)
    actions = run(engine, 120, {KEY: cond()}, quiet=True)
    assert actions[0]["channels"] == ["notify"]
    actions = run(engine, 130, {KEY: cond()}, quiet=False)
    assert actions[0]["channels"] == ["speaker"]

    warning_engine = AlertEngine(settings())
    run(warning_engine, 0, {KEY: cond("warning")}, quiet=True)
    assert run(warning_engine, 10 * MIN, {KEY: cond("warning")}, quiet=True) == []
    assert run(warning_engine, 11 * MIN, {KEY: cond("warning")}, quiet=False)


def test_speaker_in_quiet_hours_when_allowed():
    engine = AlertEngine(normalize_alerts({"quiet": {"speaker": True}}))
    run(engine, 0, {KEY: cond()}, quiet=True)
    assert run(engine, 120, {KEY: cond()}, quiet=True)[0]["channels"] == ["notify", "speaker"]


def test_snooze_blocks_one_room_then_alerts_resume():
    engine = AlertEngine(settings())
    engine.snooze("r1", 1000)
    run(engine, 0, {KEY: cond()})
    assert run(engine, 500, {KEY: cond()}) == []
    assert run(engine, 1000, {KEY: cond()})
    assert engine.snoozed_until("r1", 2000) is None


def test_global_snooze_and_other_rooms_unaffected():
    engine = AlertEngine(settings())
    engine.snooze("r2", 10_000)
    run(engine, 0, {KEY: cond()})
    assert run(engine, 120, {KEY: cond()})
    engine.snooze(None, 10_000)
    assert engine.snoozed_until("r1", 200) == 10_000
    engine.clear_snooze(None)
    assert engine.snoozed_until("r1", 200) is None


def test_acknowledge_stops_repeats_but_not_escalation():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond("warning")})
    run(engine, 10 * MIN, {KEY: cond("warning")})
    assert engine.acknowledge("r1") == 1
    assert run(engine, 10 * MIN + 61 * MIN, {KEY: cond("warning")}) == []
    run(engine, 80 * MIN, {KEY: cond("critical")})
    assert run(engine, 83 * MIN, {KEY: cond("critical")})


def test_disabled_alerts_send_nothing_and_do_not_lose_the_episode():
    engine = AlertEngine(settings())
    run(engine, 0, {KEY: cond()})
    assert run(engine, 500, {KEY: cond()}, enabled=False) == []
    assert run(engine, 510, {KEY: cond()}, enabled=True)


def test_sensor_alert_uses_its_own_rule():
    engine = AlertEngine(settings())
    sensor = {"room_id": "r1", "room_name": "X", "metric": "co2", "level": "sensor", "reason": "offline"}
    run(engine, 0, {"r1:co2:sensor": sensor})
    assert run(engine, 29 * MIN, {"r1:co2:sensor": sensor}) == []
    assert run(engine, 30 * MIN, {"r1:co2:sensor": sensor})[0]["level"] == "sensor"
    assert run(engine, 24 * 3600, {"r1:co2:sensor": sensor}) == []


def test_normalize_alerts_clamps_and_defaults():
    normalized = normalize_alerts(
        {"volume": 500, "levels": {"warning": {"channels": ["bogus", "notify"], "delay": -4}}, "quiet": {"start": "x"}}
    )
    assert normalized["volume"] == 100
    assert normalized["levels"]["warning"]["channels"] == ["notify"]
    assert normalized["levels"]["warning"]["delay"] == 0
    assert normalized["quiet"]["start"] == 22 * 60
    assert normalized["levels"]["critical"]["delay"] == 120


def test_quiet_window_spanning_midnight():
    quiet = {"enabled": True, "start": 22 * 60, "end": 7 * 60}
    assert in_quiet_hours(quiet, 23 * 60)
    assert in_quiet_hours(quiet, 3 * 60)
    assert not in_quiet_hours(quiet, 12 * 60)
    assert not in_quiet_hours(quiet, 7 * 60)
    assert not in_quiet_hours({**quiet, "enabled": False}, 23 * 60)
    assert in_quiet_hours({"enabled": True, "start": 13 * 60, "end": 15 * 60}, 14 * 60)
    assert not in_quiet_hours({"enabled": True, "start": 60, "end": 60}, 60)
