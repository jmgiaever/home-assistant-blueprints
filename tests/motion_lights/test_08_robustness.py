"""Robustness: single-entity strings (T14), lights that fail (T18) or drop out (Review Focus 3), and the
loop bound (T15)."""

from homeassistant.core import HomeAssistant

from .conftest import CEILING, LAMP, MOTION, current, set_state
from .fakes import FakeLights


async def test_t14_single_entity_strings_work(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    lights.add(CEILING)
    await room(trigger_sensors=MOTION, synced_lights=CEILING)
    await set_state(hass, MOTION, "on")
    assert lights.is_on(CEILING)
    await clock(120)
    assert lights.brightness(CEILING) == 255  # the room is in use as long as the one sensor is on
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t18_a_light_that_fails_at_entry_does_not_stop_the_run(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    lights.failing.add(LAMP)
    await room()
    await set_state(hass, MOTION, "on")
    assert lights.is_on(CEILING) and not lights.is_on(LAMP)
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t18_a_light_that_stops_answering_during_the_stay_does_not_keep_the_room_lit(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room(synced_lights=[LAMP, CEILING])
    await set_state(hass, MOTION, "on")
    lights.failing.add(LAMP)  # its dim and its off both fail
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_review_a_light_that_drops_out_during_the_stay_is_skipped(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    lights.set_unavailable(LAMP)
    lights.calls.clear()
    await set_state(hass, MOTION, "off")
    await clock(61)
    assert [entity_id for entity_id, _ in lights.calls_of("turn_on")] == [CEILING]
    assert lights.calls_of("turn_off") == [(CEILING, {})]
    assert hass.states.get(LAMP).state == "unavailable" and current(hass) == 0


async def test_t15_a_flapping_sensor_never_spins_the_cycle(
    hass: HomeAssistant, lights: FakeLights, room, clock, service_calls
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    for _ in range(20):
        await set_state(hass, MOTION, "off")
        await clock(5)
        await set_state(hass, MOTION, "on")
    await set_state(hass, MOTION, "off")
    assert current(hass) == 1
    assert [call for call in service_calls if call[:2] == ("scene", "create")] == []
    await clock(61)
    assert len([call for call in service_calls if call[:2] == ("scene", "create")]) == 1
    assert not lights.is_on(CEILING) and current(hass) == 0
