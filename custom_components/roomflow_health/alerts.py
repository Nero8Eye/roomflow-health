"""Alert decisions: when to notify, repeat, stay quiet and announce recovery (free of Home Assistant imports).

The engine is fed the current set of problem conditions on every tick and returns the actions that are due.
It never talks to Home Assistant itself, so every rule can be tested with plain timestamps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .const import ALERT_CHANNELS, ALERT_LEVELS, DEFAULT_ALERTS

# A warning and a sensor problem count the same for acknowledgement purposes; critical outranks them.
_RANK = {"warning": 1, "sensor": 1, "critical": 2}

# Channels that make sense for a recovery message.
_RECOVERY_CHANNELS = ("notify", "persistent")


def normalize_alerts(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Fill defaults into stored alert options and convert minutes to seconds."""
    raw = raw or {}
    defaults = DEFAULT_ALERTS
    levels: dict[str, Any] = {}
    for level in ALERT_LEVELS:
        stored = (raw.get("levels") or {}).get(level) or {}
        base = defaults["levels"][level]
        channels = [c for c in stored.get("channels", base["channels"]) if c in ALERT_CHANNELS]
        levels[level] = {
            "channels": channels,
            "delay": max(0.0, _float(stored.get("delay"), base["delay"])) * 60,
            "repeat": max(0.0, _float(stored.get("repeat"), base["repeat"])) * 60,
        }
    quiet = {**defaults["quiet"], **(raw.get("quiet") or {})}
    return {
        "notify_services": [str(s) for s in raw.get("notify_services", defaults["notify_services"]) if s],
        "speakers": [str(s) for s in raw.get("speakers", defaults["speakers"]) if s],
        "tts_entity": str(raw.get("tts_entity") or ""),
        "sound_media": str(raw.get("sound_media") or ""),
        "volume": min(100.0, max(0.0, _float(raw.get("volume"), defaults["volume"]))),
        "scripts": [str(s) for s in raw.get("scripts", defaults["scripts"]) if s],
        "recovery": bool(raw.get("recovery", defaults["recovery"])),
        "clear_seconds": max(0.0, _float(raw.get("clear_minutes"), defaults["clear_minutes"])) * 60,
        "levels": levels,
        "quiet": {
            "enabled": bool(quiet["enabled"]),
            "start": _minutes_of_day(quiet["start"], 22 * 60),
            "end": _minutes_of_day(quiet["end"], 7 * 60),
            "speaker": bool(quiet["speaker"]),
            "warnings": bool(quiet["warnings"]),
        },
    }


def in_quiet_hours(quiet: dict[str, Any], minute_of_day: int) -> bool:
    """Return True when the minute of the day lies in the quiet window, which may span midnight."""
    if not quiet["enabled"] or quiet["start"] == quiet["end"]:
        return False
    start, end = quiet["start"], quiet["end"]
    if start < end:
        return start <= minute_of_day < end
    return minute_of_day >= start or minute_of_day < end


@dataclass
class Episode:
    """One ongoing problem, e.g. "CO2 too high in the bedroom"."""

    key: str
    level: str
    level_since: float
    condition: dict[str, Any]
    sent: dict[tuple[str, str], float] = field(default_factory=dict)
    ok_since: float | None = None
    acked_rank: int = 0


class AlertEngine:
    """Tracks problem episodes and decides which alerts are due."""

    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = settings
        self.episodes: dict[str, Episode] = {}
        self.snoozes: dict[str, float] = {}

    def snooze(self, room_id: str | None, until: float) -> None:
        """Silence alerts of one room, or of all rooms when room_id is None."""
        self.snoozes[room_id or "*"] = until

    def clear_snooze(self, room_id: str | None) -> None:
        self.snoozes.pop(room_id or "*", None)

    def acknowledge(self, room_id: str | None) -> int:
        """Stop repeating the current alerts of a room (or all rooms); a worse level alerts again."""
        count = 0
        for episode in self.episodes.values():
            if room_id is None or episode.condition["room_id"] == room_id:
                episode.acked_rank = _RANK[episode.level]
                count += 1
        return count

    def snoozed_until(self, room_id: str, now: float) -> float | None:
        """Return the end of the active snooze that covers the room, if any."""
        ends = [t for key, t in self.snoozes.items() if key in (room_id, "*") and t > now]
        return max(ends) if ends else None

    def update(
        self,
        now: float,
        conditions: dict[str, dict[str, Any]],
        quiet_active: bool,
        enabled: bool = True,
    ) -> list[dict[str, Any]]:
        """Process the current conditions and return the alert and recovery actions that are due.

        A condition is {"room_id", "level", ...}, where level is "warning", "critical" or "sensor".
        """
        actions: list[dict[str, Any]] = []
        quiet = self.settings["quiet"]
        self.snoozes = {key: end for key, end in self.snoozes.items() if end > now}

        for key, condition in conditions.items():
            episode = self.episodes.get(key)
            if episode is None:
                episode = self.episodes[key] = Episode(key, condition["level"], now, condition)
            episode.ok_since = None
            episode.condition = condition
            if condition["level"] != episode.level:
                episode.level = condition["level"]
                episode.level_since = now

            rule = self.settings["levels"][episode.level]
            if not enabled or now - episode.level_since < rule["delay"]:
                continue
            if self.snoozed_until(condition["room_id"], now) is not None:
                continue
            if episode.acked_rank >= _RANK[episode.level]:
                continue

            due: list[str] = []
            for channel in rule["channels"]:
                if quiet_active:
                    if channel == "speaker" and not quiet["speaker"]:
                        continue
                    if episode.level != "critical" and not quiet["warnings"]:
                        continue
                last = episode.sent.get((episode.level, channel))
                if last is None or (rule["repeat"] > 0 and now - last >= rule["repeat"]):
                    due.append(channel)
            if due:
                for channel in due:
                    episode.sent[(episode.level, channel)] = now
                actions.append(self._action("alert", episode, due))

        for key in [k for k in self.episodes if k not in conditions]:
            episode = self.episodes[key]
            if episode.ok_since is None:
                episode.ok_since = now
            if now - episode.ok_since < self.settings["clear_seconds"]:
                continue
            used = sorted({channel for (_, channel) in episode.sent if channel in _RECOVERY_CHANNELS})
            if self.settings["recovery"] and used:
                actions.append(self._action("recovery", episode, used))
            del self.episodes[key]

        return actions

    def overview(self, now: float) -> list[dict[str, Any]]:
        """Return a short description of every ongoing episode for the dashboard."""
        return [
            {
                "key": episode.key,
                "room_id": episode.condition["room_id"],
                "metric": episode.condition.get("metric"),
                "level": episode.level,
                "since": episode.level_since,
                "notified": bool(episode.sent),
                "acknowledged": episode.acked_rank >= _RANK[episode.level],
            }
            for episode in self.episodes.values()
        ]

    @staticmethod
    def _action(kind: str, episode: Episode, channels: list[str]) -> dict[str, Any]:
        return {
            "type": kind,
            "key": episode.key,
            "level": episode.level,
            "channels": channels,
            "condition": dict(episode.condition),
        }


def _float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _minutes_of_day(value: Any, default: int) -> int:
    """Convert "HH:MM" or "HH:MM:SS" to minutes since midnight."""
    try:
        parts = str(value).split(":")
        hours, minutes = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return default
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        return default
    return hours * 60 + minutes
