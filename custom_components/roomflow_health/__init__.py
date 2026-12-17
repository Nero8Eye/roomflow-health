"""RoomFlow Health: indoor air and climate monitoring per room with room type based evaluation and alerts."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    CARD_FILE,
    DOMAIN,
    PANEL_ELEMENT,
    PANEL_FILE,
    PANEL_URL_PATH,
    STATIC_URL,
    VERSION,
)
from .manager import HealthManager
from .websocket_api import async_register_websocket_commands, get_manager

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = ["sensor", "binary_sensor", "switch"]

type RoomFlowHealthConfigEntry = ConfigEntry[HealthManager]

_FRONTEND_DIR = Path(__file__).parent / "frontend"
_STATIC_REGISTERED = f"{DOMAIN}_static_registered"
_CARD_REGISTERED = f"{DOMAIN}_card_registered"

_AREA = {vol.Optional("area_id"): cv.string}


def _manager_or_raise(hass: HomeAssistant) -> HealthManager:
    manager = get_manager(hass)
    if manager is None:
        raise ServiceValidationError("RoomFlow Health is not loaded")
    return manager


def _register_services(hass: HomeAssistant) -> None:
    """Register the services once; each one looks up the loaded manager when it is called."""

    async def handle_snooze(call: ServiceCall) -> None:
        _manager_or_raise(hass).snooze(call.data.get("area_id"), call.data["minutes"])

    async def handle_clear_snooze(call: ServiceCall) -> None:
        _manager_or_raise(hass).clear_snooze(call.data.get("area_id"))

    async def handle_acknowledge(call: ServiceCall) -> None:
        _manager_or_raise(hass).acknowledge(call.data.get("area_id"))

    async def handle_test_alert(call: ServiceCall) -> None:
        await _manager_or_raise(hass).async_send_test(call.data.get("area_id"), call.data["level"])

    hass.services.async_register(
        DOMAIN,
        "snooze",
        handle_snooze,
        vol.Schema({vol.Required("minutes"): vol.All(vol.Coerce(float), vol.Range(min=1, max=1440)), **_AREA}),
    )
    hass.services.async_register(DOMAIN, "clear_snooze", handle_clear_snooze, vol.Schema(_AREA))
    hass.services.async_register(DOMAIN, "acknowledge", handle_acknowledge, vol.Schema(_AREA))
    hass.services.async_register(
        DOMAIN,
        "test_alert",
        handle_test_alert,
        vol.Schema({vol.Required("level"): vol.In(["warning", "critical", "sensor"]), **_AREA}),
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services, the websocket API and the static card files once."""
    _register_services(hass)
    async_register_websocket_commands(hass)
    if not hass.data.get(_STATIC_REGISTERED):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(_FRONTEND_DIR), cache_headers=False)]
        )
        hass.data[_STATIC_REGISTERED] = True
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RoomFlowHealthConfigEntry) -> bool:
    """Start the manager, load the dashboard card, register the editor panel and create the entities."""
    manager = HealthManager(hass, entry)
    await manager.async_start()
    entry.runtime_data = manager

    if not hass.data.get(_CARD_REGISTERED):
        frontend.add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={VERSION}")
        hass.data[_CARD_REGISTERED] = True

    # Room devices point to the apartment device, so it has to exist before the room entities are added.
    @callback
    def ensure_apartment_device() -> None:
        dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            name=manager.apartment_name,
            manufacturer="RoomFlow Health",
            model="Apartment",
        )

    ensure_apartment_device()
    entry.async_on_unload(manager.add_config_listener(ensure_apartment_device))

    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_ELEMENT,
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{STATIC_URL}/{PANEL_FILE}?v={VERSION}",
        sidebar_title="RoomFlow Health",
        sidebar_icon="mdi:heart-pulse",
        require_admin=True,
        config={},
        embed_iframe=False,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_stale_registry_entries(hass, entry, manager)
    return True


@callback
def _remove_stale_registry_entries(hass: HomeAssistant, entry: RoomFlowHealthConfigEntry, manager: HealthManager) -> None:
    """Drop entities and devices of rooms that were disabled or removed while the integration was not running."""
    valid = set(manager.rooms) | {entry.entry_id}
    entity_reg = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entity_reg, entry.entry_id):
        if entity.unique_id.split("::")[0] not in valid:
            entity_reg.async_remove(entity.entity_id)
    device_reg = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_reg, entry.entry_id):
        owners = {identifier[1] for identifier in device.identifiers if identifier[0] == DOMAIN}
        if owners and not owners & valid:
            device_reg.async_remove_device(device.id)


async def async_unload_entry(hass: HomeAssistant, entry: RoomFlowHealthConfigEntry) -> bool:
    """Stop the manager and unload the entities."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
    return unloaded
