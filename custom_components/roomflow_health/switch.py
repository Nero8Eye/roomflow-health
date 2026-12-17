"""Switch that turns all alerts of RoomFlow Health on or off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import RoomFlowHealthConfigEntry
from .entity import HealthEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RoomFlowHealthConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the global alerts switch."""
    async_add_entities([AlertsSwitch(entry.runtime_data, entry.entry_id)])


class AlertsSwitch(HealthEntity, SwitchEntity, RestoreEntity):
    """Mute all alerts without losing the evaluation, e.g. while hosting a party."""

    _attr_icon = "mdi:bell-ring-outline"

    def __init__(self, manager, entry_id: str) -> None:
        super().__init__(manager, entry_id, "alerts")

    @property
    def is_on(self) -> bool:
        return self._manager.alerts_enabled

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in ("on", "off"):
            self._manager.set_alerts_enabled(last.state == "on")

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._manager.set_alerts_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._manager.set_alerts_enabled(False)
