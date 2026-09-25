"""Memory: the next entry restores the lights as last left (T4); a hand-off during the stay stays off
until the room is empty and keeps the memory (T6); motion before the dim never reverts a change (T5);
a memory holding a light outside the room is not restored (D24, Review Focus 4)."""

from homeassistant.core import HomeAssistant

from .conftest import CEILING, LAMP, MEMORY, MEMORY_ID, MOTION, STRIP, current, set_state
from .fakes import FakeLights


async def leave_a_memory(hass: HomeAssistant, lights: FakeLights, room, clock, ceiling: int) -> None:
    """First visit: ceiling adjusted to `ceiling`, lamp switched off by hand; the room empties."""
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    lights.set(CEILING, True, ceiling)
    lights.set(LAMP, False)
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)


async def test_t4_the_next_entry_restores_the_lights_as_last_left(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    lights.set(CEILING, True, 120)
    lights.set(LAMP, True, 90, color_temp_kelvin=3500)
    await set_state(hass, MOTION, "off")
    await clock(61)
    await set_state(hass, MOTION, "on")
    assert lights.brightness(CEILING) == 120 and lights.brightness(LAMP) == 90
    assert hass.states.get(LAMP).attributes["color_temp_kelvin"] == 3500


async def test_t4_a_partial_memory_leaves_the_other_lights_off(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await leave_a_memory(hass, lights, room, clock, ceiling=150)
    assert hass.states.get(MEMORY).attributes["entity_id"] == [CEILING]
    await set_state(hass, MOTION, "on")
    assert lights.brightness(CEILING) == 150 and not lights.is_on(LAMP)


async def test_t6_a_hand_off_during_the_stay_stays_off_until_the_room_is_empty(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await leave_a_memory(hass, lights, room, clock, ceiling=150)
    await set_state(hass, MOTION, "on")  # second visit: restored
    assert lights.brightness(CEILING) == 150
    lights.set(CEILING, False)  # switched off by hand while the room is in use
    lights.calls.clear()
    for _ in range(3):
        await set_state(hass, MOTION, "off")
        await clock(10)
        await set_state(hass, MOTION, "on")
    assert lights.calls == []  # motion while in use never turns them back on
    await set_state(hass, MOTION, "off")
    await clock(41)
    assert current(hass) == 0  # step d ended the run after the pre-dim wait
    assert hass.states.get(MEMORY).attributes["entity_id"] == [CEILING]
    await set_state(hass, MOTION, "on")  # the room was empty: the next entry works normally
    assert lights.brightness(CEILING) == 150 and not lights.is_on(LAMP)


async def test_t5_motion_before_the_dim_keeps_a_light_changed_during_the_stay(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await leave_a_memory(hass, lights, room, clock, ceiling=150)
    await set_state(hass, MOTION, "on")
    lights.set(CEILING, True, 90)  # changed during this visit
    await set_state(hass, MOTION, "off")
    await clock(30)
    await set_state(hass, MOTION, "on")  # back before the dim
    assert lights.brightness(CEILING) == 90  # the older memory (150) is not applied


async def test_review_a_memory_holding_a_light_outside_the_room_is_not_restored(
    hass: HomeAssistant, lights: FakeLights, room
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    lights.add(STRIP, "onoff", on=True)  # not one of the room's lights
    await room()
    await hass.services.async_call(
        "scene", "create", {"scene_id": MEMORY_ID, "snapshot_entities": [STRIP]}, blocking=True
    )  # e.g. saved before the strip was removed from synced_lights
    lights.set(STRIP, False)
    lights.calls.clear()
    await set_state(hass, MOTION, "on")
    assert not lights.is_on(STRIP)
    assert lights.calls_of("turn_on") == [(CEILING, {}), (LAMP, {})]
