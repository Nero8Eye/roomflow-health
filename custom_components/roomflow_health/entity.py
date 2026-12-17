"""Base classes for the entities of RoomFlow Health."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .manager import HealthManager


class HealthEntity(Entity):
    """Entity that follows the evaluation of a room or of the whole apartment."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: HealthManager, entry_id: str, key: str, room_id: str | None = None) -> None:
        self._manager = manager
        self._room_id = room_id
        owner = room_id or entry_id
        self._attr_unique_id = f"{owner}::{key}"
        self._attr_translation_key = key
        if room_id is None:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, entry_id)},
                name=manager.apartment_name,
                manufacturer="RoomFlow Health",
                model="Apartment",
            )
        else:
            room = manager.rooms[room_id]
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, room_id)},
                name=room["name"],
                manufacturer="RoomFlow Health",
                model="Room",
                via_device=(DOMAIN, entry_id),
            )

    @property
    def data(self) -> dict[str, Any]:
        """The latest evaluation of the room, or of the apartment for apartment entities."""
        if self._room_id is None:
            return self._manager.status().get("apartment") or {}
        return self._manager.room(self._room_id) or {}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


@callback
def setup_room_entities(
    hass: HomeAssistant,
    manager: HealthManager,
    async_add_entities: AddConfigEntryEntitiesCallback,
    factory: Callable[[str], list[HealthEntity]],
) -> Callable[[], None]:
    """Create the entities of every enabled room and remove them again when a room is disabled.

    Returns the sync callback; register it with `manager.add_config_listener` to follow later changes.
    """
    known: dict[str, list[HealthEntity]] = {}

    @callback
    def sync() -> None:
        entity_reg = er.async_get(hass)
        device_reg = dr.async_get(hass)
        for room_id in [room_id for room_id in known if room_id not in manager.rooms]:
            for entity in known.pop(room_id):
                if entity.entity_id:
                    entity_reg.async_remove(entity.entity_id)
            device = device_reg.async_get_device(identifiers={(DOMAIN, room_id)})
            if device is not None:
                device_reg.async_remove_device(device.id)

        new: list[HealthEntity] = []
        for room_id, room in manager.rooms.items():
            if room_id not in known:
                known[room_id] = factory(room_id)
                new.extend(known[room_id])
                continue
            device = device_reg.async_get_device(identifiers={(DOMAIN, room_id)})
            if device is not None and device.name != room["name"] and not device.name_by_user:
                device_reg.async_update_device(device.id, name=room["name"])
        if new:
            async_add_entities(new)

    sync()
    return sync
