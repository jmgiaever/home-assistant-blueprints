"""Holds (T9, T10, T11): held while any condition is true, re-checked every 30 s, ended by motion and
capped by max_hold; a condition that errors does not hold."""

from homeassistant.core import HomeAssistant

from .conftest import (
    CEILING,
    DIMMED,
    HOLD_HOUSEKEEPING,
    HOUSEKEEPING,
    LAMP,
    MOTION,
    automation_config,
    current,
    entity_of,
    enter_and_leave,
    set_state,
)
from .fakes import FakeLights


async def held_room(hass: HomeAssistant, lights: FakeLights, room, **inputs) -> None:
    """Housekeeping on, a stay, the room falls quiet at T0; the call log starts empty."""
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    hass.states.async_set(HOUSEKEEPING, "on")
    await room(hold_conditions=HOLD_HOUSEKEEPING, **inputs)
    await enter_and_leave(hass)
    lights.calls.clear()


async def test_t9_a_hold_keeps_full_brightness_until_released(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await held_room(hass, lights, room, max_hold=30)
    await clock(600)
    assert lights.calls == [] and lights.brightness(CEILING) == 255
    await set_state(hass, HOUSEKEEPING, "off")  # seen at the next check, at most 30 s later
    await clock(39)
    assert lights.calls == []
    await clock(52)  # release ≤ 30 s, 40 s pre-dim, 20 s dimmed
    dims = sorted(lights.calls_of("turn_on"), key=lambda call: call[0])
    assert dims == [(CEILING, {"brightness": DIMMED}), (LAMP, {"brightness": DIMMED})]
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass) == 0


async def test_t9_max_hold_ends_a_hold_that_never_releases(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await held_room(hass, lights, room, max_hold=2)
    await clock(155)
    assert lights.brightness(CEILING) == 255  # capped at T0 + 120, the dim is due at T0 + 160
    await clock(10)
    assert lights.brightness(CEILING) == DIMMED
    await clock(20)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t9_motion_during_a_hold_starts_a_new_one(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await held_room(hass, lights, room, max_hold=2)
    await clock(100)
    await enter_and_leave(hass)  # quiet again at T1 = T0 + 100: a new hold, capped at T1 + 120
    assert lights.calls == []
    await clock(155)
    assert lights.brightness(CEILING) == 255  # the first hold's dim (T0 + 160) did not happen
    await clock(10)
    assert lights.brightness(CEILING) == DIMMED


async def test_t10_a_dimmed_hold_dims_first_and_motion_restores(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await held_room(hass, lights, room, hold_before_dim=False, max_hold=30)
    await clock(41)
    assert lights.brightness(CEILING) == DIMMED
    await clock(300)
    assert lights.brightness(CEILING) == DIMMED  # held dimmed
    await set_state(hass, MOTION, "on")
    assert lights.brightness(CEILING) == 255 and lights.brightness(LAMP) == 255


async def test_t10_a_dimmed_hold_ends_with_the_lights_off(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await held_room(hass, lights, room, hold_before_dim=False, max_hold=30)
    await clock(341)
    await set_state(hass, HOUSEKEEPING, "off")
    await clock(19)
    assert lights.brightness(CEILING) == DIMMED  # release ≤ 30 s, then 20 s dimmed
    await clock(32)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t11_two_rooms_that_hold_on_each_other_both_switch_off(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    front_motion, back_motion = "binary_sensor.front_motion", "binary_sensor.back_motion"
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    front = automation_config("Front motion lights", {
        "trigger_sensors": [front_motion], "synced_lights": [CEILING], "delay": 1,
        "hold_conditions": [{"condition": "state", "entity_id": back_motion, "state": "on"}],
    })
    back = automation_config("Back motion lights", {
        "trigger_sensors": [back_motion], "synced_lights": [LAMP], "delay": 1,
        "hold_conditions": [{"condition": "state", "entity_id": front_motion, "state": "on"}],
    })
    await room(automations=[front, back])
    await set_state(hass, front_motion, "on")
    await set_state(hass, back_motion, "on")
    await set_state(hass, front_motion, "off")  # only the back room in use: the front holds
    await clock(120)
    assert lights.brightness(CEILING) == 255
    await set_state(hass, back_motion, "off")  # both quiet
    await clock(30 + 60 + 1)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)
    assert current(hass, entity_of("Front motion lights")) == 0
    assert current(hass, entity_of("Back motion lights")) == 0


async def test_t9_a_hold_condition_that_errors_does_not_hold(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    hass.states.async_set("sensor.room_humidity_change", "unavailable")
    await room(hold_conditions=[{"condition": "numeric_state", "entity_id": "sensor.room_humidity_change", "above": 0}])
    await enter_and_leave(hass)
    await clock(41)
    assert lights.brightness(CEILING) == DIMMED
