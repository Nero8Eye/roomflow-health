"""Runtime of RoomFlow Health: reads sensors, evaluates rooms, decides and delivers alerts."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import messages
from .alerts import AlertEngine, in_quiet_hours, normalize_alerts
from .config import (
    ConfigError,
    default_config,
    limit_overrides,
    normalize_config,
    type_names,
)
from .const import (
    DOMAIN,
    EVENT_ALERT,
    METRIC_UNITS,
    SOUND_GAP_SECONDS,
    STORAGE_KEY,
    STORAGE_VERSION,
    TICK_SECONDS,
)
from .discovery import area_info
from .evaluate import evaluate_apartment, evaluate_room

_LOGGER = logging.getLogger(__name__)


class HealthManager:
    """Owns the configuration, the latest evaluation and the alert engine of one config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.lang = messages.language_of(hass.config.language)
        self.alerts_enabled = True
        self.config: dict[str, Any] = default_config()
        self.rooms: dict[str, dict[str, Any]] = {}
        self.apartment_name = self.config["apartment_name"]
        self.stale_seconds = 0.0
        self.profile_overrides: dict[str, Any] = {}
        self.alert_settings = normalize_alerts(None)
        self._engine = AlertEngine(self.alert_settings)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._snapshot: dict[str, Any] = {"apartment": {}, "rooms": [], "alerts": {}, "generated": 0}
        self._listeners: list[Callable[[], None]] = []
        self._config_listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._state_unsub: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------------ lifecycle

    async def async_start(self) -> None:
        """Load the stored configuration, subscribe to the sensors and evaluate once."""
        stored = await self._store.async_load()
        if stored:
            try:
                self.config = normalize_config(stored)
            except ConfigError as err:
                _LOGGER.error("The stored configuration is invalid and is ignored: %s", err)
        self._apply_config()
        self._unsubs.append(
            async_track_time_interval(self.hass, self._handle_tick, timedelta(seconds=TICK_SECONDS))
        )
        self._recompute()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        self._listeners.clear()
        self._config_listeners.clear()

    @property
    def user_config(self) -> dict[str, Any]:
        """The validated configuration as stored."""
        return self.config

    async def async_save_user_config(self, raw: Any) -> dict[str, Any]:
        """Validate, store and apply a configuration; raises ConfigError for invalid input."""
        config = normalize_config(raw)
        await self._store.async_save(config)
        self.config = config
        self._apply_config()
        for listener in list(self._config_listeners):
            listener()
        self._recompute()
        return config

    @callback
    def add_config_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call the listener after the set of rooms or their settings changed."""
        self._config_listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._config_listeners:
                self._config_listeners.remove(listener)

        return remove

    def _apply_config(self) -> None:
        """Rebuild the runtime rooms from the configuration and follow their sensors."""
        config = self.config
        self.apartment_name = config["apartment_name"]
        self.stale_seconds = config["stale_minutes"] * 60.0
        self.profile_overrides = limit_overrides(config)
        self.alert_settings = normalize_alerts(config["alerts"])
        snoozes = self._engine.snoozes
        self._engine = AlertEngine(self.alert_settings)
        self._engine.snoozes = snoozes

        custom_names = type_names(config)
        self.rooms = {}
        for area_id, spec in config["rooms"].items():
            if not spec["enabled"]:
                continue
            info = area_info(self.hass, area_id)
            self.rooms[area_id] = {
                "id": area_id,
                "name": info["name"],
                "floor": info["floor"],
                "area_id": area_id,
                "type": spec["type"],
                "type_name": custom_names.get(spec["type"]),
                "in_apartment": spec["in_apartment"],
                "alerts": spec["alerts"],
                "speakers": list(spec["speakers"]),
                "sensors": dict(spec["sensors"]),
            }

        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        entity_ids = sorted({e for room in self.rooms.values() for e in room["sensors"].values() if e})
        if entity_ids:
            self._state_unsub = async_track_state_change_event(self.hass, entity_ids, self._handle_state_change)

    # ------------------------------------------------------------------ public API

    def status(self) -> dict[str, Any]:
        """Return the latest evaluation as plain data (rooms, apartment summary, alert state)."""
        return self._snapshot

    def room(self, room_id: str) -> dict[str, Any] | None:
        for room in self._snapshot["rooms"]:
            if room["id"] == room_id:
                return room
        return None

    def room_id_for_area(self, area_id: str | None) -> str | None:
        return area_id if area_id in self.rooms else None

    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call the listener after every change of the evaluation; returns the unsubscribe function."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def set_alerts_enabled(self, enabled: bool) -> None:
        self.alerts_enabled = enabled
        self._recompute()

    @callback
    def snooze(self, area_id: str | None, minutes: float) -> None:
        room_id = self.room_id_for_area(area_id) if area_id else None
        self._engine.snooze(room_id, time.time() + minutes * 60)
        self._recompute()

    @callback
    def acknowledge(self, area_id: str | None) -> None:
        room_id = self.room_id_for_area(area_id) if area_id else None
        self._engine.acknowledge(room_id)
        self._recompute()

    @callback
    def clear_snooze(self, area_id: str | None) -> None:
        room_id = self.room_id_for_area(area_id) if area_id else None
        self._engine.clear_snooze(room_id)
        self._recompute()

    async def async_send_test(self, area_id: str | None, level: str) -> None:
        """Run a test alert through the channels configured for a level."""
        room_id = self.room_id_for_area(area_id) if area_id else None
        room = self.rooms.get(room_id) if room_id else next(iter(self.rooms.values()), None)
        texts = messages.sample_texts(self.lang)
        condition = {
            "room_id": room["id"] if room else "test",
            "room_name": room["name"] if room else self.apartment_name,
            "metric": None,
            "level": level,
            "test": True,
        }
        action = {
            "type": "alert",
            "key": f"test:{level}",
            "level": level,
            "channels": list(self.alert_settings["levels"][level]["channels"]),
            "condition": condition,
        }
        await self._deliver(action, texts, room)

    # ------------------------------------------------------------------ evaluation

    @callback
    def _handle_state_change(self, event: Any) -> None:
        self._recompute()

    @callback
    def _handle_tick(self, now: Any) -> None:
        self._recompute()

    @callback
    def _recompute(self) -> None:
        now = time.time()
        readings = self._read_sensors()
        evaluated = [
            evaluate_room(room, readings, self.profile_overrides, now, self.stale_seconds)
            for room in self.rooms.values()
        ]
        local = dt_util.now()
        quiet_active = in_quiet_hours(self.alert_settings["quiet"], local.hour * 60 + local.minute)

        conditions = self._conditions(evaluated)
        for action in self._engine.update(now, conditions, quiet_active, self.alerts_enabled):
            self.hass.async_create_task(self._dispatch(action))

        snapshot = {
            "apartment": evaluate_apartment(self.apartment_name, evaluated),
            "rooms": evaluated,
            "alerts": {
                "enabled": self.alerts_enabled,
                "quiet": quiet_active,
                "snoozed": {
                    room_id: until
                    for room_id in [*self.rooms, "*"]
                    if (until := self._engine.snoozed_until(room_id, now))
                },
                "episodes": self._engine.overview(now),
            },
            "language": self.lang,
            "generated": now,
        }
        changed = _comparable(snapshot) != _comparable(self._snapshot)
        self._snapshot = snapshot
        if changed:
            for listener in list(self._listeners):
                listener()

    def _read_sensors(self) -> dict[str, dict[str, Any]]:
        readings: dict[str, dict[str, Any]] = {}
        for room in self.rooms.values():
            for entity_id in room["sensors"].values():
                state = self.hass.states.get(entity_id)
                if state is None:
                    readings[entity_id] = {"state": None, "unit": None, "seen": None}
                    continue
                seen = getattr(state, "last_reported", None) or state.last_updated
                readings[entity_id] = {
                    "state": state.state,
                    "unit": state.attributes.get("unit_of_measurement"),
                    "seen": seen.timestamp(),
                }
        return readings

    def _conditions(self, evaluated: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Translate problems of rooms with alerts into alert engine conditions."""
        conditions: dict[str, dict[str, Any]] = {}
        for room in evaluated:
            if not room["alerts"]:
                continue
            base = {"room_id": room["id"], "room_name": room["name"]}
            for issue in room["issues"]:
                conditions[f"{room['id']}:{issue['metric']}:health"] = {
                    **base,
                    **issue,
                    "unit": METRIC_UNITS[issue["metric"]],
                }
            for issue in room["sensor_issues"]:
                conditions[f"{room['id']}:{issue['metric']}:sensor"] = {
                    **base,
                    "metric": issue["metric"],
                    "level": "sensor",
                    "reason": issue["reason"],
                }
        return conditions

    # ------------------------------------------------------------------ delivery

    async def _dispatch(self, action: dict[str, Any]) -> None:
        texts = messages.build(self.lang, action)
        await self._deliver(action, texts, self.rooms.get(action["condition"]["room_id"]))

    async def _deliver(self, action: dict[str, Any], texts: dict[str, str], room: dict[str, Any] | None) -> None:
        """Send one alert over its channels and fire the event; a failing channel never blocks the others."""
        condition = action["condition"]
        channels = action["channels"]
        self.hass.bus.async_fire(
            EVENT_ALERT,
            {
                "type": action["type"],
                "level": action["level"],
                "room": condition["room_name"],
                "area_id": room["area_id"] if room else None,
                "metric": condition.get("metric"),
                "value": condition.get("value"),
                "unit": condition.get("unit"),
                "message": texts["message"],
                "test": bool(condition.get("test")),
            },
        )
        tag = f"{DOMAIN}_{action['key']}".replace(":", "_")
        settings = self.alert_settings

        if "notify" in channels:
            for service in settings["notify_services"]:
                await self._notify(service, texts, action, tag)
        if "persistent" in channels:
            await self._persistent(action, texts, tag)
        if "speaker" in channels and texts["spoken"]:
            speakers = (room["speakers"] if room else []) or settings["speakers"]
            await self._speak(speakers, texts["spoken"])
        if "script" in channels:
            for script in settings["scripts"]:
                await self._run_script(script, action, room)

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - one broken target must not stop the other channels
            _LOGGER.warning("Calling %s.%s failed: %s", domain, service, err)

    async def _notify(self, service: str, texts: dict[str, str], action: dict[str, Any], tag: str) -> None:
        domain, _, name = service.partition(".")
        if domain != "notify" or not name:
            _LOGGER.warning("Ignoring invalid notify service %r", service)
            return
        data: dict[str, Any] = {"title": texts["title"], "message": texts["message"]}
        if name.startswith("mobile_app_"):
            extra: dict[str, Any] = {"tag": tag, "group": DOMAIN}
            if action["type"] == "alert" and action["level"] == "critical":
                extra.update({"ttl": 0, "priority": "high", "push": {"sound": {"name": "default", "critical": 1, "volume": 1.0}}})
            data["data"] = extra
        await self._call("notify", name, data)

    async def _persistent(self, action: dict[str, Any], texts: dict[str, str], tag: str) -> None:
        if action["type"] == "recovery":
            await self._call("persistent_notification", "dismiss", {"notification_id": tag})
            return
        await self._call(
            "persistent_notification",
            "create",
            {"notification_id": tag, "title": texts["title"], "message": texts["message"]},
        )

    async def _speak(self, speakers: list[str], spoken: str) -> None:
        settings = self.alert_settings
        if not speakers or not (settings["tts_entity"] or settings["sound_media"]):
            _LOGGER.debug("Speaker alert skipped: no speaker or no TTS entity or sound configured")
            return
        for speaker in speakers:
            if settings["volume"] > 0:
                await self._call(
                    "media_player", "volume_set", {"entity_id": speaker, "volume_level": settings["volume"] / 100}
                )
            if settings["sound_media"]:
                await self._call(
                    "media_player",
                    "play_media",
                    {
                        "entity_id": speaker,
                        "media_content_id": settings["sound_media"],
                        "media_content_type": "music",
                    },
                )
                if settings["tts_entity"]:
                    await asyncio.sleep(SOUND_GAP_SECONDS)
            if settings["tts_entity"]:
                await self._call(
                    "tts",
                    "speak",
                    {
                        "entity_id": settings["tts_entity"],
                        "media_player_entity_id": speaker,
                        "message": spoken,
                        "language": self.hass.config.language,
                    },
                )

    async def _run_script(self, script: str, action: dict[str, Any], room: dict[str, Any] | None) -> None:
        condition = action["condition"]
        await self._call(
            "script",
            "turn_on",
            {
                "entity_id": script,
                "variables": {
                    "room": condition["room_name"],
                    "area_id": room["area_id"] if room else None,
                    "metric": condition.get("metric"),
                    "level": action["level"],
                    "value": condition.get("value"),
                    "kind": action["type"],
                },
            },
        )


def _comparable(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return the snapshot without the timestamp so unchanged evaluations do not notify listeners."""
    return {key: value for key, value in snapshot.items() if key != "generated"}
