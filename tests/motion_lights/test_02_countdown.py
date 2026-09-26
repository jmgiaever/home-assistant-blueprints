"""The countdown from a quiet room to lights off: T2, T3, T16, motion before the dim (T5), and the
Review Focus cases for a sensor that drops out, two trigger sensors and a very dim light."""

import logging

import pytest
from homeassistant.core import HomeAssistant

from .conftest import CEILING, DIMMED, DOOR, LAMP, MOTION, STRIP, current, enter_and_leave, set_state
from .fakes import FakeLights


async def test_t2_dim_at_two_thirds_of_the_delay_and_off_at_the_delay(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()  # delay 1 min: 40 s at full brightness, 20 s dimmed
    await enter_and_leave(hass)
    await clock(39)
    assert lights.brightness(CEILING) == 255 and lights.brightness(LAMP) == 255
    await clock(2)
    assert lights.brightness(CEILING) == DIMMED and lights.brightness(LAMP) == DIMMED
    await clock(18)
    assert lights.is_on(CEILING) and lights.is_on(LAMP)
    await clock(2)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass) == 0


async def test_t3_the_dim_touches_only_lights_that_are_on_and_dimmable(
    hass: HomeAssistant, lights: FakeLights, room, clock, caplog: pytest.LogCaptureFixture
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    lights.add(STRIP, "onoff")
    await room(synced_lights=[CEILING, LAMP, STRIP])
    await set_state(hass, MOTION, "on")  # all three on
    lights.set(CEILING, True, 200)  # adjusted by hand during the stay
    lights.set(LAMP, False)  # switched off by hand
    lights.calls.clear()
    await set_state(hass, MOTION, "off")
    await clock(41)
    assert lights.calls_of("turn_on") == [(CEILING, {"brightness": round(200 * 0.3)})]
    assert not lights.is_on(LAMP) and lights.is_on(STRIP)
    await clock(20)
    assert lights.calls_of("turn_off") == [(CEILING, {}), (STRIP, {})]  # only the lights that were on
    assert not lights.is_on(CEILING) and not lights.is_on(STRIP)
    ha_warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and r.name.startswith("homeassistant")]
    assert ha_warnings == []  # a healthy cycle is quiet in the log


@pytest.mark.parametrize("fraction", [0, 1])
async def test_t3_a_fraction_of_zero_or_one_skips_the_dim(
    hass: HomeAssistant, lights: FakeLights, room, clock, fraction: float
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room(dim_percentage=fraction)
    await enter_and_leave(hass)
    lights.calls.clear()
    await clock(41)
    assert lights.calls_of("turn_on") == [] and lights.brightness(CEILING) == 255
    await clock(20)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)


async def test_review_a_very_dim_light_dims_to_one_never_to_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    lights.set(CEILING, True, 2)  # round(0.6) = 1
    lights.set(LAMP, True, 1)  # round(0.3) = 0 → at least 1
    await set_state(hass, MOTION, "off")
    await clock(41)
    assert lights.brightness(CEILING) == 1 and lights.brightness(LAMP) == 1


async def test_t16_a_zero_delay_switches_off_as_soon_as_the_room_is_quiet(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room(delay=0)
    await enter_and_leave(hass)
    await clock(1)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass) == 0


async def test_t5_motion_before_the_dim_changes_nothing_and_restarts_the_countdown(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await enter_and_leave(hass)
    await clock(30)
    lights.calls.clear()
    await enter_and_leave(hass)  # back at T0 + 30, quiet again from here
    assert lights.calls == []
    await clock(39)
    assert lights.brightness(CEILING) == 255  # T0 + 69: the first countdown would have dimmed at T0 + 40
    await clock(2)
    assert lights.brightness(CEILING) == DIMMED


async def test_review_a_sensor_that_drops_out_does_not_hold_the_room_lit(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    await set_state(hass, MOTION, "unavailable")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_review_the_room_is_quiet_only_when_every_trigger_sensor_is_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room(trigger_sensors=[MOTION, DOOR])
    await set_state(hass, MOTION, "on")
    await set_state(hass, DOOR, "on")
    await set_state(hass, MOTION, "off")
    await clock(120)
    assert lights.brightness(CEILING) == 255  # the door is still open
    await set_state(hass, DOOR, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0
