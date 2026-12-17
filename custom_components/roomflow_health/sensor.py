"""Score and status sensors for every room and for the apartment."""

from __future__ import annotations

from typing import Any, ClassVar

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RoomFlowHealthConfigEntry
from .const import LEVEL_CRITICAL, LEVEL_OK, LEVEL_UNKNOWN, LEVEL_WARNING
from .entity import HealthEntity, setup_room_entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RoomFlowHealthConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the apartment sensors and two sensors per enabled room."""
    manager = entry.runtime_data
    async_add_entities(
        [HealthScoreSensor(manager, entry.entry_id), HealthStatusSensor(manager, entry.entry_id)]
    )
    sync = setup_room_entities(
        hass,
        manager,
        async_add_entities,
        lambda room_id: [
            HealthScoreSensor(manager, entry.entry_id, room_id),
            HealthStatusSensor(manager, entry.entry_id, room_id),
        ],
    )
    entry.async_on_unload(manager.add_config_listener(sync))


class HealthScoreSensor(HealthEntity, SensorEntity):
    """Health score from 0 to 100; the worst sensor of a room decides, the apartment shows the mean."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:heart-pulse"

    def __init__(self, manager, entry_id: str, room_id: str | None = None) -> None:
        super().__init__(manager, entry_id, "score", room_id)

    @property
    def native_value(self) -> int | None:
        return self.data.get("score")


class HealthStatusSensor(HealthEntity, SensorEntity):
    """Overall level: ok, warning, critical or unknown (no usable sensor)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = [LEVEL_OK, LEVEL_WARNING, LEVEL_CRITICAL, LEVEL_UNKNOWN]

    def __init__(self, manager, entry_id: str, room_id: str | None = None) -> None:
        super().__init__(manager, entry_id, "status", room_id)

    @property
    def native_value(self) -> str:
        return self.data.get("health", LEVEL_UNKNOWN)

    @property
    def icon(self) -> str:
        return {
            LEVEL_OK: "mdi:check-circle-outline",
            LEVEL_WARNING: "mdi:alert-outline",
            LEVEL_CRITICAL: "mdi:alert-octagon-outline",
        }.get(self.native_value, "mdi:help-circle-outline")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.data
        if self._room_id is None:
            return {
                "rooms": data.get("rooms"),
                "warnings": data.get("warnings"),
                "criticals": data.get("criticals"),
                "sensor_problems": data.get("sensor_issues"),
                "worst_room": data.get("worst_room"),
            }
        return {
            "room_type": data.get("type"),
            "in_apartment": data.get("in_apartment"),
            "issues": [f"{i['metric']}:{i['level']}:{i['direction']}" for i in data.get("issues", [])],
            "sensor_problems": [f"{i['metric']}:{i['reason']}" for i in data.get("sensor_issues", [])],
            "values": {m: v["value"] for m, v in data.get("metrics", {}).items()},
        }
