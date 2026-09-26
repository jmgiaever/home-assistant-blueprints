"""T17: the seven home automations as migrated (rooms.yaml) load, hold and switch off."""

import pathlib

import pytest
import yaml
from homeassistant.core import HomeAssistant

from .conftest import DIMMED, automation_config, current, entity_of, set_state
from .fakes import FakeLights

ROOMS: dict[str, dict] = yaml.safe_load((pathlib.Path(__file__).parent / "rooms.yaml").read_text())
HOUSEKEEPING_MODE = "input_boolean.housekeeping_mode"
HUMIDITY = "sensor.master_bathroom_motion_sensor_humidity"
SPEAKER = "media_player.master_bathroom_speaker"


def room_automation(key: str) -> dict:
    cfg = ROOMS[key]
    inputs = {name: cfg[name] for name in ("trigger_sensors", "synced_lights", "hold_before_dim", "hold_conditions")}
    return automation_config(cfg["alias"], inputs | {"delay": 1, "max_hold": 30})


def automation_of(key: str) -> str:
    return entity_of(ROOMS[key]["alias"])


async def house(hass: HomeAssistant, lights: FakeLights, room, *keys: str) -> None:
    """Every room's sensors off, the hold sources quiet, housekeeping on; then the rooms' automations."""
    for cfg in ROOMS.values():
        for sensor in cfg["trigger_sensors"]:
            hass.states.async_set(sensor, "off")
    for key in keys:
        for light in ROOMS[key]["synced_lights"]:
            lights.add(light)
    hass.states.async_set(HOUSEKEEPING_MODE, "on")
    hass.states.async_set(HUMIDITY, "47")  # the bathroom's median over 10 days
    hass.states.async_set(SPEAKER, "idle")
    await room(automations=[room_automation(key) for key in keys])


def test_t17_every_live_automation_is_covered() -> None:
    assert sorted(ROOMS) == [
        "dining_room", "entrance_hall", "hallway", "kitchen", "laundry_room", "living_room", "master_bathroom",
    ]
    for key, cfg in ROOMS.items():
        assert cfg["id"] == f"{key}_motion_active_lights"
        assert automation_of(key) == f"automation.{key}_motion_active_lights"


def test_t17_the_hold_positions_are_the_ones_chosen() -> None:
    """D19/D25: the other tests derive their expectation from rooms.yaml, so the choices are pinned here."""
    assert {key: cfg["hold_before_dim"] for key, cfg in ROOMS.items()} == {
        "hallway": True, "living_room": True, "laundry_room": True, "master_bathroom": True,
        "dining_room": False, "kitchen": False, "entrance_hall": False,
    }


@pytest.mark.parametrize("key", sorted(ROOMS))
async def test_t17_each_room_holds_while_housekeeping_mode_is_on(
    hass: HomeAssistant, lights: FakeLights, room, clock, key: str
) -> None:
    cfg = ROOMS[key]
    await house(hass, lights, room, key)
    sensor = cfg["trigger_sensors"][0]
    await set_state(hass, sensor, "on")
    await set_state(hass, sensor, "off")
    await clock(300)
    expected = 255 if cfg["hold_before_dim"] else DIMMED
    assert [lights.brightness(light) for light in cfg["synced_lights"]] == [expected] * len(cfg["synced_lights"])
    await set_state(hass, HOUSEKEEPING_MODE, "off")
    await clock(30 + 60 + 1)
    assert not any(lights.is_on(light) for light in cfg["synced_lights"])
    assert current(hass, automation_of(key)) == 0


async def test_t17_the_bathroom_holds_while_it_is_humid_or_music_plays(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await house(hass, lights, room, "master_bathroom")
    await set_state(hass, HOUSEKEEPING_MODE, "off")
    light = ROOMS["master_bathroom"]["synced_lights"][0]
    sensor = ROOMS["master_bathroom"]["trigger_sensors"][0]
    await set_state(hass, HUMIDITY, "75")  # a shower
    await set_state(hass, SPEAKER, "playing")
    await set_state(hass, sensor, "on")
    await set_state(hass, sensor, "off")
    await clock(300)
    assert lights.brightness(light) == 255
    await set_state(hass, HUMIDITY, "50")  # the steam is gone
    await clock(300)
    assert lights.brightness(light) == 255  # the music still holds
    await set_state(hass, SPEAKER, "idle")
    await clock(30 + 60 + 1)
    assert not lights.is_on(light)


async def test_t17_an_unavailable_humidity_sensor_does_not_hold_the_bathroom(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await house(hass, lights, room, "master_bathroom")
    await set_state(hass, HOUSEKEEPING_MODE, "off")
    await set_state(hass, HUMIDITY, "unavailable")
    sensor = ROOMS["master_bathroom"]["trigger_sensors"][0]
    await set_state(hass, sensor, "on")
    await set_state(hass, sensor, "off")
    await clock(41)
    assert lights.brightness(ROOMS["master_bathroom"]["synced_lights"][0]) == DIMMED


async def test_t17_the_living_room_and_dining_room_keep_each_other_lit(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    await house(hass, lights, room, "living_room", "dining_room")
    await set_state(hass, HOUSEKEEPING_MODE, "off")
    living = ROOMS["living_room"]["trigger_sensors"][0]
    dining = ROOMS["dining_room"]["trigger_sensors"][0]
    await set_state(hass, living, "on")
    await set_state(hass, dining, "on")
    await set_state(hass, living, "off")  # people only in the dining room
    await clock(300)
    assert all(lights.brightness(light) == 255 for light in ROOMS["living_room"]["synced_lights"])
    await set_state(hass, dining, "off")
    await clock(30 + 60 + 1)
    for key in ("living_room", "dining_room"):
        assert not any(lights.is_on(light) for light in ROOMS[key]["synced_lights"])
        assert current(hass, automation_of(key)) == 0


async def test_t17_the_dining_room_holds_dimmed_while_the_living_room_is_in_use(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    """The consequence accepted in spec §4.2: the hold position is per room, not per condition."""
    await house(hass, lights, room, "living_room", "dining_room")
    await set_state(hass, HOUSEKEEPING_MODE, "off")
    living = ROOMS["living_room"]["trigger_sensors"][0]
    dining = ROOMS["dining_room"]["trigger_sensors"][0]
    chandelier = ROOMS["dining_room"]["synced_lights"][0]
    await set_state(hass, dining, "on")
    await set_state(hass, living, "on")
    await set_state(hass, dining, "off")  # people only in the living room
    await clock(300)
    assert lights.brightness(chandelier) == DIMMED
    await set_state(hass, living, "off")
    await clock(30 + 20 + 1)
    assert not lights.is_on(chandelier)
