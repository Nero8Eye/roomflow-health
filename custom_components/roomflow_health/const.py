"""Constants shared by the RoomFlow Health integration (free of Home Assistant imports)."""

from __future__ import annotations

DOMAIN = "roomflow_health"
VERSION = "0.1.2"

STATIC_URL = "/roomflow_health_static"
CARD_FILE = "roomflow-health-card.js"

STORAGE_KEY = "roomflow_health.config"
STORAGE_VERSION = 1
PANEL_URL_PATH = "roomflow-health"
PANEL_ELEMENT = "roomflow-health-panel"
PANEL_FILE = "roomflow-health-panel.js"
EVENT_ALERT = f"{DOMAIN}_alert"

# Health metrics a room can have a sensor for, in display order.
METRICS = ("temperature", "humidity", "co2", "nox", "voc", "pm03", "pm1", "pm25", "pm10")

# Canonical unit of every metric after normalisation. NOx and VOC are Sensirion style indices.
METRIC_UNITS = {
    "temperature": "°C",
    "humidity": "%",
    "co2": "ppm",
    "nox": "",
    "voc": "",
    "pm03": "/cm³",
    "pm1": "µg/m³",
    "pm25": "µg/m³",
    "pm10": "µg/m³",
}

ROOM_TYPES = (
    "bedroom",
    "living_room",
    "bathroom",
    "kitchen",
    "office",
    "kids_room",
    "hallway",
    "basement",
    "other",
)

# Health levels of a metric or room, ordered from best to worst (unknown has no rank).
LEVEL_OK = "ok"
LEVEL_WARNING = "warning"
LEVEL_CRITICAL = "critical"
LEVEL_UNKNOWN = "unknown"
LEVEL_RANK = {LEVEL_OK: 0, LEVEL_WARNING: 1, LEVEL_CRITICAL: 2}

# State of the sensor behind a metric.
SENSOR_OK = "ok"
SENSOR_OFFLINE = "offline"
SENSOR_STALE = "stale"
SENSOR_INVALID = "invalid"

# Alert kinds. "sensor" covers unreachable, stale and invalid sensors.
ALERT_LEVELS = ("warning", "critical", "sensor")
ALERT_CHANNELS = ("notify", "speaker", "persistent", "script")

THRESHOLD_KEYS = ("low_crit", "low_warn", "high_warn", "high_crit")

DEFAULT_STALE_MINUTES = 120
TICK_SECONDS = 30
SOUND_GAP_SECONDS = 3.0

# Defaults of the alert rules. Times are minutes; a repeat of 0 sends the alert only once.
DEFAULT_ALERTS = {
    "notify_services": [],
    "speakers": [],
    "tts_entity": "",
    "sound_media": "",
    "volume": 0,
    "scripts": [],
    "recovery": True,
    "clear_minutes": 2,
    "levels": {
        "warning": {"channels": ["notify"], "delay": 10, "repeat": 120},
        "critical": {"channels": ["notify", "speaker"], "delay": 2, "repeat": 15},
        "sensor": {"channels": ["notify"], "delay": 30, "repeat": 0},
    },
    "quiet": {
        "enabled": True,
        "start": "22:00",
        "end": "07:00",
        "speaker": False,
        "warnings": False,
    },
}
