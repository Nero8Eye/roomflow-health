"""Find areas, sensors and speakers with the Home Assistant registries."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)
from homeassistant.helpers import (
    floor_registry as fr,
)

from .discovery_rules import guess_metric, suggest_sensors
from .profiles import guess_room_type

# Device classes that identify a metric without looking at names.
_EXACT_CLASSES = ("temperature", "humidity", "carbon_dioxide", "pm1", "pm25", "pm10")


def area_info(hass: HomeAssistant, area_id: str) -> dict[str, str | None]:
    """Return the name of an area and of its floor."""
    area = ar.async_get(hass).async_get_area(area_id)
    if area is None:
        return {"name": area_id, "floor": None}
    floor = fr.async_get(hass).async_get_floor(area.floor_id) if area.floor_id else None
    return {"name": area.name, "floor": floor.name if floor else None}


def _friendly_name(hass: HomeAssistant, entity_id: str, entry: er.RegistryEntry | None) -> str:
    state = hass.states.get(entity_id)
    if state is not None and state.attributes.get("friendly_name"):
        return str(state.attributes["friendly_name"])
    if entry is not None:
        return entry.name or entry.original_name or entity_id
    return entity_id


def discover(hass: HomeAssistant) -> dict[str, Any]:
    """Return floors, areas with suggestions, and the sensors and speakers a room can use."""
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    floors = [
        {"id": floor.floor_id, "name": floor.name, "level": floor.level} for floor in floor_reg.floors.values()
    ]
    floors.sort(key=lambda f: (f["level"] if f["level"] is not None else 0, f["name"]))

    sensors: list[dict[str, Any]] = []
    media_players: list[dict[str, Any]] = []
    seen: set[str] = set()
    candidates: dict[str, list[dict[str, Any]]] = {}

    for entry in entity_reg.entities.values():
        if entry.disabled_by or entry.hidden_by or entry.entity_category:
            continue
        if entry.domain not in ("sensor", "media_player"):
            continue
        area_id = entry.area_id
        if not area_id and entry.device_id:
            device = device_reg.async_get(entry.device_id)
            area_id = device.area_id if device else None
        seen.add(entry.entity_id)
        name = _friendly_name(hass, entry.entity_id, entry)
        if entry.domain == "media_player":
            media_players.append({"entity_id": entry.entity_id, "name": name, "area_id": area_id})
            continue
        state = hass.states.get(entry.entity_id)
        device_class = entry.device_class or entry.original_device_class
        unit = entry.unit_of_measurement
        if not unit and state is not None:
            unit = state.attributes.get("unit_of_measurement")
        metric = guess_metric("sensor", device_class, unit, [entry.entity_id, entry.name, entry.original_name, name])
        sensors.append(
            {"entity_id": entry.entity_id, "name": name, "unit": unit or "", "metric": metric, "area_id": area_id}
        )
        if area_id and metric:
            candidates.setdefault(area_id, []).append(
                {"entity_id": entry.entity_id, "metric": metric, "exact": device_class in _EXACT_CLASSES}
            )

    for state in hass.states.async_all("sensor"):
        if state.entity_id in seen:
            continue
        unit = state.attributes.get("unit_of_measurement") or ""
        metric = guess_metric(
            "sensor", state.attributes.get("device_class"), unit, [state.entity_id, state.attributes.get("friendly_name")]
        )
        sensors.append(
            {
                "entity_id": state.entity_id,
                "name": _friendly_name(hass, state.entity_id, None),
                "unit": unit,
                "metric": metric,
                "area_id": None,
            }
        )

    areas: dict[str, Any] = {}
    for area in area_reg.areas.values():
        areas[area.id] = {
            "name": area.name,
            "floor_id": area.floor_id,
            "suggest": {
                "type": guess_room_type(area.name),
                "sensors": suggest_sensors(candidates.get(area.id, [])),
                "speakers": sorted(p["entity_id"] for p in media_players if p["area_id"] == area.id),
            },
        }

    sensors.sort(key=lambda item: item["name"].lower())
    media_players.sort(key=lambda item: item["name"].lower())
    return {
        "floors": floors,
        "areas": areas,
        "sensors": sensors,
        "media_players": media_players,
        "tts": _simple_list(hass, "tts"),
        "scripts": _simple_list(hass, "script"),
        "notify_services": _notify_services(hass),
    }


def _simple_list(hass: HomeAssistant, domain: str) -> list[dict[str, str]]:
    items = [
        {"entity_id": state.entity_id, "name": _friendly_name(hass, state.entity_id, None)}
        for state in hass.states.async_all(domain)
    ]
    return sorted(items, key=lambda item: item["name"].lower())


def _notify_services(hass: HomeAssistant) -> list[str]:
    """Return the notify services that exist right now, e.g. notify.mobile_app_phone."""
    for_domain = getattr(hass.services, "async_services_for_domain", None)
    services = for_domain("notify") if for_domain else hass.services.async_services().get("notify", {})
    return sorted(f"notify.{name}" for name in services if name not in ("send_message", "persistent_notification"))
