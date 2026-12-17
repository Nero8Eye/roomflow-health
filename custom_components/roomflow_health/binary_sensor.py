"""Problem sensor that is on while a sensor of a room is unreachable, stale or unusable."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RoomFlowHealthConfigEntry
from .entity import HealthEntity, setup_room_entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RoomFlowHealthConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the apartment problem sensor and one per room."""
    manager = entry.runtime_data
    async_add_entities([SensorFaultBinarySensor(manager, entry.entry_id)])
    sync = setup_room_entities(
        hass,
        manager,
        async_add_entities,
        lambda room_id: [SensorFaultBinarySensor(manager, entry.entry_id, room_id)],
    )
    entry.async_on_unload(manager.add_config_listener(sync))


class SensorFaultBinarySensor(HealthEntity, BinarySensorEntity):
    """On when at least one assigned sensor does not deliver usable values."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager, entry_id: str, room_id: str | None = None) -> None:
        super().__init__(manager, entry_id, "sensor_fault", room_id)

    @property
    def is_on(self) -> bool:
        data = self.data
        return bool(data.get("sensor_issues"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self._room_id is None:
            rooms = [
                room["name"]
                for room in self._manager.status().get("rooms", [])
                if room["in_apartment"] and room["sensor_issues"]
            ]
            return {"rooms": rooms}
        return {
            "problems": [
                {"metric": i["metric"], "reason": i["reason"], "entity_id": i["entity_id"]}
                for i in self.data.get("sensor_issues", [])
            ]
        }
