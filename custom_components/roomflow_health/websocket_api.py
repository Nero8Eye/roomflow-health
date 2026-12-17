"""Websocket commands used by the dashboard card."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .config import ConfigError
from .const import DOMAIN, METRIC_UNITS, METRICS, ROOM_TYPES, VERSION
from .discovery import discover
from .manager import HealthManager
from .profiles import all_thresholds


def get_manager(hass: HomeAssistant) -> HealthManager | None:
    """Return the manager of the first loaded config entry."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        manager = getattr(entry, "runtime_data", None)
        if manager is not None:
            return manager
    return None


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register all commands of this integration."""
    websocket_api.async_register_command(hass, ws_get_status)
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_get_state)
    websocket_api.async_register_command(hass, ws_save_config)
    websocket_api.async_register_command(hass, ws_test_alert)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_status"})
@websocket_api.async_response
async def ws_get_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the current evaluation of all rooms."""
    manager = get_manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "RoomFlow Health is not loaded")
        return
    connection.send_result(msg["id"], manager.status())


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@websocket_api.async_response
async def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Push the evaluation to the card whenever it changes."""
    manager = get_manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "RoomFlow Health is not loaded")
        return

    @callback
    def forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], manager.status()))

    connection.subscriptions[msg["id"]] = manager.add_listener(forward)
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_state"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_get_state(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return everything the editor needs: configuration, discovery, built-in limits and live status."""
    manager = get_manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "RoomFlow Health is not loaded")
        return
    connection.send_result(
        msg["id"],
        {
            "config": manager.user_config,
            "discovery": discover(hass),
            "status": manager.status(),
            "defaults": {room_type: all_thresholds(room_type) for room_type in ROOM_TYPES},
            "metrics": list(METRICS),
            "units": METRIC_UNITS,
            "room_types": list(ROOM_TYPES),
            "version": VERSION,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/save_config", vol.Required("config"): dict}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_config(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Validate, store and apply a configuration."""
    manager = get_manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "RoomFlow Health is not loaded")
        return
    try:
        saved = await manager.async_save_user_config(msg["config"])
    except ConfigError as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    connection.send_result(msg["id"], {"config": saved})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test_alert",
        vol.Required("level"): vol.In(["warning", "critical", "sensor"]),
        vol.Optional("area_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_test_alert(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send a test alert through the saved channels of a level."""
    manager = get_manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "RoomFlow Health is not loaded")
        return
    await manager.async_send_test(msg.get("area_id"), msg["level"])
    connection.send_result(msg["id"], {})
