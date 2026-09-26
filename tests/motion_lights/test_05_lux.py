"""Lux (T8): checked only when motion starts in a dark room; readings that are not numbers are ignored."""

import pytest
from homeassistant.core import HomeAssistant

from .conftest import CEILING, LAMP, LUX, LUX2, MOTION, current, enter_and_leave, set_state
from .fakes import FakeLights

LUX_ATTRS = {"device_class": "illuminance", "unit_of_measurement": "lx"}


async def lux_room(hass: HomeAssistant, lights: FakeLights, room, first: str, second: str, threshold: float) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    hass.states.async_set(LUX, first, LUX_ATTRS)
    hass.states.async_set(LUX2, second, LUX_ATTRS)
    await room(illuminance_sensors=[LUX, LUX2], illuminance_threshold=threshold)


async def test_t8_a_bright_room_stays_dark_and_the_run_ends(hass: HomeAssistant, lights: FakeLights, room) -> None:
    await lux_room(hass, lights, room, "30", "20", threshold=20)  # average 25 > 20
    await set_state(hass, MOTION, "on")
    assert lights.calls == []
    assert current(hass) == 0


async def test_t8_a_darker_room_lights_up(hass: HomeAssistant, lights: FakeLights, room) -> None:
    await lux_room(hass, lights, room, "30", "20", threshold=30)  # average 25 <= 30
    await set_state(hass, MOTION, "on")
    assert lights.is_on(CEILING) and lights.is_on(LAMP)


@pytest.mark.parametrize(("first", "second"), [("unavailable", "10"), ("unknown", "unavailable")])
async def test_t8_readings_that_are_not_numbers_are_ignored(
    hass: HomeAssistant, lights: FakeLights, room, first: str, second: str
) -> None:
    await lux_room(hass, lights, room, first, second, threshold=20)
    await set_state(hass, MOTION, "on")
    assert lights.is_on(CEILING) and lights.is_on(LAMP)


async def test_t8_minus_one_switches_the_lux_check_off(hass: HomeAssistant, lights: FakeLights, room) -> None:
    await lux_room(hass, lights, room, "1000", "1000", threshold=-1)
    await set_state(hass, MOTION, "on")
    assert lights.is_on(CEILING) and lights.is_on(LAMP)


async def test_t8_a_lit_room_ignores_lux_and_still_switches_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING, on=True)
    lights.add(LAMP, "colour")
    hass.states.async_set(LUX, "1000", LUX_ATTRS)
    await room(illuminance_sensors=[LUX], illuminance_threshold=20)
    await enter_and_leave(hass)
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0
