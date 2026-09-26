"""Harness self-checks: the fake lights behave like lights and the blueprint loads in single mode."""

from homeassistant.core import HomeAssistant

from .conftest import AUTOMATION, CEILING, LAMP, STRIP, current
from .fakes import FakeLights


async def test_fake_lights_mirror_service_calls(hass: HomeAssistant, lights: FakeLights) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    lights.add(STRIP, "onoff")
    assert not lights.is_on(CEILING) and lights.brightness(CEILING) is None
    await hass.services.async_call("light", "turn_on", {"entity_id": [CEILING, LAMP], "brightness": 100}, blocking=True)
    assert lights.brightness(CEILING) == 100 and lights.brightness(LAMP) == 100
    assert hass.states.get(LAMP).attributes["color_temp_kelvin"] == 2700
    await hass.services.async_call("light", "turn_on", {"entity_id": STRIP}, blocking=True)
    assert lights.is_on(STRIP) and lights.brightness(STRIP) is None
    await hass.services.async_call("light", "turn_off", {"entity_id": CEILING}, blocking=True)
    assert not lights.is_on(CEILING) and lights.brightness(CEILING) is None
    assert lights.calls_of("turn_off") == [(CEILING, {})]


async def test_blueprint_loads_in_single_mode(hass: HomeAssistant, lights: FakeLights, room) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    assert hass.states.get(AUTOMATION).attributes["mode"] == "single"
    assert current(hass) == 0
