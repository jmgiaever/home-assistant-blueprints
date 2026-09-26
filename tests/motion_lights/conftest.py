"""Motion-lights suite: a real HA core with this blueprint installed, fake lights and fake time.

Overrides the root conftest's `hass_config_dir` (which installs the cabin blueprint) and `clock`.
"""

from __future__ import annotations

import asyncio
import pathlib
import shutil
from datetime import timedelta

import pytest
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .fakes import FakeLights

REPO = pathlib.Path(__file__).resolve().parents[2]
BLUEPRINT = REPO / "automation" / "motion_detected_lights.yaml"
BLUEPRINT_PATH = "jmgiaever/motion_detected_lights.yaml"

MOTION = "binary_sensor.room_motion"
DOOR = "binary_sensor.room_door"
CEILING = "light.room_ceiling"
LAMP = "light.room_lamp"
STRIP = "light.room_strip"
LUX = "sensor.room_lux"
LUX2 = "sensor.room_lux_2"
HOUSEKEEPING = "input_boolean.housekeeping"
ALIAS = "Room motion lights"
AUTOMATION = "automation.room_motion_lights"
MEMORY = "scene.motion_lights_room_motion_lights"
MEMORY_ID = "motion_lights_room_motion_lights"

DEFAULT_INPUTS: dict = {"trigger_sensors": [MOTION], "synced_lights": [CEILING, LAMP], "delay": 1}
HOLD_HOUSEKEEPING: list[dict] = [{"condition": "state", "entity_id": HOUSEKEEPING, "state": "on"}]
DIMMED = round(255 * 0.3)  # HA's round filter is Python's round: 76.499… → 76


def automation_config(alias: str, inputs: dict) -> dict:
    return {"id": slugify(alias), "alias": alias, "use_blueprint": {"path": BLUEPRINT_PATH, "input": inputs}}


def entity_of(alias: str) -> str:
    return f"automation.{slugify(alias)}"


def current(hass: HomeAssistant, entity_id: str = AUTOMATION) -> int:
    """How many runs of the automation are active."""
    return hass.states.get(entity_id).attributes["current"]


async def settle() -> None:
    """Let HA process what is pending (state changes, service calls) without moving time."""
    for _ in range(50):
        await asyncio.sleep(0)


async def set_state(hass: HomeAssistant, entity_id: str, state: str, attributes: dict | None = None) -> None:
    hass.states.async_set(entity_id, state, attributes)
    await settle()


async def enter_and_leave(hass: HomeAssistant, sensor: str = MOTION) -> None:
    """Motion on, then off: the room is quiet from now on (T0)."""
    await set_state(hass, sensor, "on")
    await set_state(hass, sensor, "off")


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Temp HA config dir with this blueprint installed where HA looks for it."""
    dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "automation" / "jmgiaever"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, dest / "motion_detected_lights.yaml")
    return hass_tmp_config_dir


@pytest.fixture
def lights(hass: HomeAssistant) -> FakeLights:
    return FakeLights(hass)


@pytest.fixture
def clock(hass: HomeAssistant, freezer):
    """Advance fake time step by step, firing HA timers (wait timeouts) on the way.

    Never call hass.async_block_till_done() while a run is active: it would wait for a timer that only
    the next tick fires (time.monotonic is frozen too).
    """

    async def advance(seconds: float, step: float = 1) -> None:
        remaining = float(seconds)
        while remaining > 0:
            d = min(step, remaining)
            freezer.tick(timedelta(seconds=d))
            async_fire_time_changed(hass, dt_util.utcnow())
            await settle()
            remaining -= d

    return advance


@pytest.fixture
def service_calls(hass: HomeAssistant) -> list[tuple[str, str, dict]]:
    """Every service call as (domain, service, data)."""
    calls: list[tuple[str, str, dict]] = []

    @callback
    def record(event: Event) -> None:
        calls.append((event.data["domain"], event.data["service"], dict(event.data.get("service_data") or {})))

    hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    return calls


@pytest.fixture
async def room(hass: HomeAssistant, lights: FakeLights):
    """Set up the scene component and blueprint automations; turn them off again at teardown.

    room(**inputs): one automation "Room motion lights" with DEFAULT_INPUTS | inputs.
    room(automations=[automation_config(...), ...]): several automations.
    room(boot=True): set up before HA starts, so the `homeassistant: start` trigger fires.
    Trigger sensors without a state are created 'off'. Add the lights before calling room().
    """
    created: list[str] = []

    async def _setup(*, automations: list[dict] | None = None, boot: bool = False, **inputs) -> None:
        configs = automations or [automation_config(ALIAS, DEFAULT_INPUTS | inputs)]
        for config in configs:
            sensors = config["use_blueprint"]["input"]["trigger_sensors"]
            for sensor in [sensors] if isinstance(sensors, str) else sensors:
                if hass.states.get(sensor) is None:
                    hass.states.async_set(sensor, "off")
        # The first scene.turn_on imports the light reproduce-state platform in an executor thread,
        # which the frozen clock never waits for. Import it now.
        integration = await async_get_integration(hass, "light")
        await integration.async_get_platform("reproduce_state")
        if boot:
            hass.set_state(CoreState.not_running)
        assert await async_setup_component(hass, "scene", {})
        assert await async_setup_component(hass, "automation", {"automation": configs})
        if boot:
            await hass.async_start()  # automations enable on 'started'; the start trigger fires then
        else:
            await hass.async_block_till_done()
        await settle()
        for config in configs:
            entity_id = entity_of(config["alias"])
            assert hass.states.get(entity_id).state == "on", hass.states.get(entity_id)
            created.append(entity_id)

    yield _setup

    for entity_id in created:
        await hass.services.async_call("automation", "turn_off", {"entity_id": entity_id}, blocking=True)
