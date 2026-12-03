"""Helpers for the template blueprint tests (template/*.yaml): location, set-up, recalculation."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import yaml
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import restore_state as rs
from homeassistant.helpers.json import JSONEncoder
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

TZ = "Europe/Oslo"
LEVEL = "sensor.daylight_level"
PERIOD = "sensor.period_of_day"

INSTANCES = {
    "daylight_level": {"use_blueprint": {"path": "jmgiaever/daylight_level.yaml"},
                       "name": "Daylight level", "unique_id": "daylight_level"},
    "period_of_day": {"use_blueprint": {"path": "jmgiaever/period_of_day.yaml"},
                      "name": "Period of day", "unique_id": "period_of_day"},
}


def template_config(*names: str) -> dict:
    return {"template": [INSTANCES[n] for n in names]}


async def set_location(hass: HomeAssistant, lat: float, lon: float, tz: str = TZ) -> None:
    """Move HA (and so zone.home and sun.sun) to lat/lon, in Europe/Oslo unless another time zone is given."""
    await hass.config.async_update(latitude=lat, longitude=lon, time_zone=tz)
    await hass.async_block_till_done()


async def setup_templates(hass: HomeAssistant, *names: str, zone: bool = True) -> None:
    if zone:
        assert await async_setup_component(hass, "zone", {})
    assert await async_setup_component(hass, "template", template_config(*names))
    await hass.async_block_till_done()


async def reload_templates(hass: HomeAssistant, *names: str) -> None:
    """(Re-)create the template entities from configuration.yaml, as template.reload does. A second
    setup_templates in the same test is a no-op (the integration is already loaded)."""
    with open(hass.config.path("configuration.yaml"), "w") as f:
        yaml.safe_dump(template_config(*names), f)
    await hass.services.async_call("template", "reload", blocking=True)
    await hass.async_block_till_done()


async def load_restore_state(hass: HomeAssistant, hass_storage: dict[str, Any],
                             *states: tuple[State, dict[str, Any] | None],
                             last_seen: datetime | None = None) -> None:
    """Write core.restore_state as a previous run left it and load it with HA's own RestoreStateData.async_load,
    the code a real start runs. Unlike the plugin's mock_restore_cache helpers, this does not depend on how HA
    indexes the loaded states (2026.11 moved them from `last_states` to per-registry-id indexes, W-10).
    Entries carry no `entity_registry_id`, as HA up to 2026.10 wrote them. 2026.11 maps such an entry to the
    registry entry at load when the entry exists, the path a live upgrade takes (registries load before restore
    state); d6 creates the entry first for that reason. Without it, 2026.11's registry-create listener would still
    pick the state up when the entity is created later, so the restore would pass either way."""
    seen = (last_seen or dt_util.utcnow()).isoformat()
    hass_storage[rs.STORAGE_KEY] = {"version": rs.STORAGE_VERSION, "key": rs.STORAGE_KEY, "data": [
        {"state": json.loads(json.dumps(state.as_dict(), cls=JSONEncoder)), "extra_data": extra, "last_seen": seen}
        for state, extra in states]}
    await rs.async_get(hass).async_load()


async def recalc(hass: HomeAssistant) -> None:
    """Fire the event a template.reload ends with; daylight_level recalculates on it."""
    hass.bus.async_fire("event_template_reloaded")
    await hass.async_block_till_done()


async def unload_templates(hass: HomeAssistant) -> None:
    """Remove the template entities and their triggers, so daylight_level's hourly time trigger does not outlive
    the test (the harness fails on lingering timers). A reload with an empty section shuts the coordinators down."""
    if "template" in hass.config.components:
        with open(hass.config.path("configuration.yaml"), "w") as f:
            f.write("template: []\n")
        await hass.services.async_call("template", "reload", blocking=True)
        await hass.async_block_till_done()
