"""Motion during the dim restores the lights (T5); a hand-off during the dim is not undone (T6);
motion that arrives while the dim is being sent is not lost (D23)."""

from homeassistant.core import HomeAssistant

from .conftest import CEILING, LAMP, MOTION, current, enter_and_leave, set_state
from .fakes import FakeLights


async def dim_after_a_stay(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    """A stay that ends with the ceiling adjusted to 180; afterwards the room is dimmed."""
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    lights.set(CEILING, True, 180)
    await set_state(hass, MOTION, "off")
    await clock(41)
    assert lights.brightness(CEILING) == round(180 * 0.3)


async def test_t5_motion_during_the_dim_restores_the_lights(hass: HomeAssistant, lights: FakeLights, room, clock) -> None:
    await dim_after_a_stay(hass, lights, room, clock)
    await set_state(hass, MOTION, "on")
    assert lights.brightness(CEILING) == 180 and lights.brightness(LAMP) == 255
    await set_state(hass, MOTION, "off")
    await clock(39)
    assert lights.brightness(CEILING) == 180  # a fresh countdown from the restored state
    await clock(2)
    assert lights.brightness(CEILING) == round(180 * 0.3)
    await clock(20)
    assert not lights.is_on(CEILING) and current(hass) == 0


async def test_t6_a_hand_off_during_the_dim_is_not_undone_by_motion(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await dim_after_a_stay(hass, lights, room, clock)
    lights.set(CEILING, False)
    lights.set(LAMP, False)
    lights.calls.clear()
    await set_state(hass, MOTION, "on")
    assert lights.calls == []
    assert not lights.is_on(CEILING) and not lights.is_on(LAMP)


async def test_d23_motion_while_the_dim_is_being_sent_is_not_lost(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()

    def someone_walks_in(service: str, entity_id: str, data: dict) -> None:
        if service == "turn_on" and "brightness" in data:
            hass.states.async_set(MOTION, "on")  # no wait is listening at this moment

    await enter_and_leave(hass)
    lights.after_call = someone_walks_in
    await clock(41)
    lights.after_call = None
    # R7: the check right after the dim sees the sensor on and undoes the dim at once, not after the dimmed wait
    assert lights.brightness(CEILING) == 255 and lights.brightness(LAMP) == 255
    assert current(hass) == 1


async def test_t6_only_the_lights_still_on_get_their_brightness_back(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    """One of two dimmed lights is switched off by hand; motion restores the other one only (D6, D26)."""
    await dim_after_a_stay(hass, lights, room, clock)
    lights.set(LAMP, False)
    lights.calls.clear()
    await set_state(hass, MOTION, "on")
    assert lights.calls_of("turn_on") == [(CEILING, {"brightness": 180})]
    assert lights.brightness(CEILING) == 180 and not lights.is_on(LAMP)
