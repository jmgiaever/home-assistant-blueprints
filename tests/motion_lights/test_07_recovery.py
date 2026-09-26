"""Recovery (T12, T13): after an HA start or an automation reload, lights left on are switched off."""

import pathlib

import yaml
from homeassistant.core import HomeAssistant

from .conftest import ALIAS, CEILING, DEFAULT_INPUTS, LAMP, MOTION, automation_config, current, set_state
from .fakes import FakeLights


async def reload_automations(hass: HomeAssistant, inputs: dict = DEFAULT_INPUTS) -> None:
    """Write configuration.yaml with the automation, as an instance has it, and reload automations."""
    config = {"automation": [automation_config(ALIAS, inputs)]}
    pathlib.Path(hass.config.path("configuration.yaml")).write_text(yaml.safe_dump(config))
    await hass.services.async_call("automation", "reload", blocking=True)


async def test_t12_start_with_a_light_left_on_switches_it_off(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    lights.add(CEILING, on=True, brightness=200)
    lights.add(LAMP, "colour")
    await room(boot=True)
    await clock(39)
    assert lights.brightness(CEILING) == 200
    await clock(2)
    assert lights.brightness(CEILING) == round(200 * 0.3)
    await clock(20)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass) == 0


async def test_t12_start_with_every_light_off_does_nothing(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room(boot=True)
    assert current(hass) == 0
    await clock(61)
    assert lights.calls == []


async def test_t12_start_while_the_room_is_in_use_waits_for_it_to_fall_quiet(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING, on=True)
    lights.add(LAMP, "colour")
    hass.states.async_set(MOTION, "on")
    await room(boot=True)
    await clock(300)
    assert lights.brightness(CEILING) == 255
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t13_a_reload_with_a_light_left_on_switches_it_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    lights.set(CEILING, True, 200)  # switched on by hand, nobody moved
    await reload_automations(hass)
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t13_a_reload_in_the_middle_of_the_dim_still_ends_with_the_lights_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    await set_state(hass, MOTION, "off")
    await clock(45)  # dimmed
    await reload_automations(hass, DEFAULT_INPUTS | {"delay": 2})  # a changed automation: its run is cancelled
    await clock(121)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass) == 0
