"""Entry: motion into a dark room turns every light on (T1); a light already on is left alone (T7)."""

from homeassistant.core import HomeAssistant

from .conftest import CEILING, LAMP, MOTION, set_state
from .fakes import FakeLights


async def test_t1_motion_in_a_dark_room_turns_every_light_on(hass: HomeAssistant, lights: FakeLights, room) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    assert lights.calls_of("turn_on") == [(CEILING, {"brightness_pct": 100}), (LAMP, {"brightness_pct": 100})]
    assert lights.brightness(CEILING) == 255 and lights.is_on(LAMP)


async def test_t7_a_light_already_on_is_left_alone(hass: HomeAssistant, lights: FakeLights, room) -> None:
    lights.add(CEILING, on=True, brightness=40)
    lights.add(LAMP, "colour")
    await room()
    await set_state(hass, MOTION, "on")
    assert lights.calls == []
    assert lights.brightness(CEILING) == 40 and not lights.is_on(LAMP)
