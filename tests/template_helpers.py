"""Helpers for the template blueprint tests (template/*.yaml): location, set-up, recalculation."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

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
