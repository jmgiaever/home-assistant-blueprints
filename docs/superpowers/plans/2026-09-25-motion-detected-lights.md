# Motion Detected Lights Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace `automation/motion_detected_lights.yaml` with a single-run, event-driven blueprint that follows motion, restores the lights as last left, dims before switching off, holds on conditions with a cap, and cannot stall or loop without end; prove it with a real-HA test suite and a mutation check; migrate the seven home automations and accept it on the home instance.

**Architecture:** One automation per room, `mode: single`. A run enters on motion (or an HA start / automation reload with lights on) and repeats a cycle — wait until quiet → hold → pre-dim wait → snapshot → dim → hold dimmed → dimmed wait → off — in which every pass needs a real motion event to go round again. The memory is a `scene.create` snapshot taken at the dim. Tests run a real Home Assistant core with fake lights and the real `scene` component.

**Tech Stack:** Home Assistant blueprint YAML (Jinja templates), Python 3.14, uv, pytest, `pytest-homeassistant-custom-component==0.13.357` (pins `homeassistant==2026.8.3`; `0.13.366` pins 2026.9.3, the home instance, for one extra run), freezegun (`freezer`), PyYAML, GitHub Actions, SSH to the home instance.

**Spec:** `docs/superpowers/specs/2026-09-25-motion-detected-lights-design.md` — read it first. F1–F12, D1–D24, T1–T18, V1–V5 and A1–A9 below refer to it. **Appendix A** of this plan is the finished blueprint; Tasks 1–8 build it step by step.

**How this plan was checked (2026-09-25/26):** every code block below was run before the plan was written, in a scratch copy of the repo: the Task 1 skeleton plus the edits of Tasks 2–8 and the final-review fix wave (Task 12b), applied in order, reproduce Appendix A byte for byte (each edit's "replace" block occurs exactly once at its stage); the full suite (89 tests) passes on Appendix A; each task's new tests fail on the previous stage except the ones marked *guard*; all 26 mutations of Task 11 are killed; and Task 10's migration script was dry-run on the seven live room files (fetched read-only on 2026-09-26) and produced exactly the diffs Task 13 step 3 expects. Expect the same results; if a step does not behave as written, stop and report instead of improvising.

## Global Constraints

- Blueprint file `automation/motion_detected_lights.yaml` (name kept). The tests install it as `jmgiaever/motion_detected_lights.yaml`; on the home instance it is `blueprints/automation/motion_detected_lights.yaml` (`path: motion_detected_lights.yaml` in `use_blueprint`).
- `homeassistant.min_version: "2025.4.0"` (variable scoping of the `variables` action, `triggers:`/`actions:` syntax).
- `mode: single`, `max_exceeded: silent` (D3).
- The only wait without a timeout is step a, "wait until quiet" (D9). Holds re-check every 30 s; `max_hold` 1–720 min, default 60 (D7).
- Inputs, exactly: `trigger_sensors`, `synced_lights`, `illuminance_sensors`, `illuminance_threshold`, `dim_percentage`, `delay`, `hold_conditions`, `hold_before_dim`, `max_hold` (spec §5). No `after_wait_actions`, no `wait_actions_before_dim`.
- Delay split: pre-dim = round(delay × 40) s, dimmed = round(delay × 60) − pre-dim (D11).
- Dim brightness = max(1, round(brightness × dim_percentage)); skipped when dim_percentage is 0 or 1 (D12). HA's `round` filter is Python's `round`, so tests compute expected values with `round()`: 255 × 0.3 → 76.
- Memory scene `scene.motion_lights_<automation object_id>` (D15); restored only at entry and only if every light in it is in `synced_lights` (D24).
- The undo of the dim is per light (D26): right before the dim, the run variable `pre_dim_levels` (a dict `{entity_id: brightness}` of the lights the dim will change) is filled; on motion, each light in it that is still on gets that brightness back. A light switched off by hand during the dim stays off. The memory scene is not used for the undo.
- No `system_log.write` (D16). No entity ids or room names in the blueprint.
- Current syntax: `triggers:`/`trigger:`, `conditions:`, `actions:`/`action:` (D22).
- Tests live in `tests/motion_lights/`. Do not modify the cabin's files: `tests/conftest.py`, `tests/fakes.py`, `tests/test_0*.py`, `tests/ttlock_events.py`, `automation/cabin_auto_lock.yaml`, `scripts/mutation_check.py`.
- Work in the worktree `/home/joachimmgg/Development/jmgiaever/home-assistant-blueprints/.claude/worktrees/motion-detected-lights` on branch `worktree-motion-detected-lights`; run every command from its root. Never push or merge to `master`: the user merges out.
- Commits: `feat(motion-detected-lights): …`, `test(motion-detected-lights): …`, `docs(motion-detected-lights): …`, `chore(motion-detected-lights): …`.
- Home instance: `ssh home-assistant.kgv14.dev` (the user opens the control master with `ssh -fN home-assistant.kgv14.dev`), config `/var/snap/home-assistant-snap/current`, files owned by root: `sudo` only after the user says yes (D21). Tasks 13–14 are for the controller, not for subagents.

## Review Focus

Inputs the spec implies but does not test, most likely first; each has its test in the owning task:

1. A trigger sensor that drops to `unavailable` while the room is in use counts as quiet; the lights still go off → Task 2, `test_review_a_sensor_that_drops_out_does_not_hold_the_room_lit`.
2. Two trigger sensors (the Entrance has motion + door): the room is quiet only when both are off → Task 2, `test_review_the_room_is_quiet_only_when_every_trigger_sensor_is_off`.
3. A light that goes `unavailable` during the stay counts as off: the dim and the off skip it and the run still ends → Task 8, `test_review_a_light_that_drops_out_during_the_stay_is_skipped`.
4. A memory holding a light that is no longer in `synced_lights` (edited automation, no restart) is not restored; the room's own lights go on (D24) → Task 4, `test_review_a_memory_holding_a_light_outside_the_room_is_not_restored`.
5. A very dim light (brightness 1–2) dims to 1, never to off → Task 2, `test_review_a_very_dim_light_dims_to_one_never_to_off`.

---

## File structure

| Path | Responsibility |
|---|---|
| `automation/motion_detected_lights.yaml` | The blueprint. Task 1 replaces the 2023 file; final form in Appendix A. |
| `tests/motion_lights/__init__.py` | Package marker (the tests use relative imports). |
| `tests/motion_lights/fakes.py` | `FakeLights`: `light.turn_on`/`turn_off` mirror into states; three kinds of light; failing lights; a hook after each call. |
| `tests/motion_lights/conftest.py` | Constants, helpers and fixtures (`lights`, `clock`, `room`, `service_calls`); overrides the root `hass_config_dir` and `clock`. |
| `tests/motion_lights/test_00_harness.py` … `test_08_robustness.py` | One file per task, tests named after the spec's T-numbers. |
| `tests/motion_lights/rooms.yaml` | The seven migrated home automations: the source of truth for Task 9's tests and for the deploy. |
| `tests/motion_lights/test_09_rooms.py` | T17 on the real room inputs. |
| `scripts/migrate_motion_rooms.py`, `tests/motion_lights/test_10_migration.py` | Rewrites the room files at deploy; tested on the live files. |
| `tests/motion_lights/rooms_live/<key>.yaml`, `<key>.migrated.yaml` | The seven live room files as fetched on 2026-09-26 and what the deploy must write: the exact deploy diffs, reviewable in git. |
| `scripts/mutation_check_motion.py` | 22 mutations of the blueprint (one swaps two anchors at once); the suite must go red on each. |
| `.github/workflows/test.yml` | Adds the motion mutation step and a job timeout. |
| `README.md` | A section for this blueprint. |

## Test harness conventions (used by every task)

- Fake entities: `binary_sensor.room_motion` (`MOTION`), `binary_sensor.room_door` (`DOOR`), `light.room_ceiling` (`CEILING`, dimmable), `light.room_lamp` (`LAMP`, colour temperature), `light.room_strip` (`STRIP`, on/off only), `sensor.room_lux` / `sensor.room_lux_2` (`LUX`, `LUX2`), `input_boolean.housekeeping` (`HOUSEKEEPING`, a plain state). Automation "Room motion lights" = `automation.room_motion_lights` (`AUTOMATION`); its memory `scene.motion_lights_room_motion_lights` (`MEMORY`).
- `await room(**inputs)` sets up the scene component and one automation with `DEFAULT_INPUTS | inputs` (`trigger_sensors: [MOTION]`, `synced_lights: [CEILING, LAMP]`, `delay: 1` → 40 s at full brightness, 20 s dimmed). `room(automations=[automation_config(alias, inputs), …])` sets up several; `room(boot=True)` sets them up before HA starts, so the `homeassistant: start` trigger fires. Add the lights (`lights.add`) **before** `room()`.
- `await set_state(hass, entity_id, state)` sets a state and lets HA process it without moving time. `await enter_and_leave(hass)` = `MOTION` on, then off; call that moment T0. With the defaults the dim is due at T0 + 40 s and the off at T0 + 60 s.
- `await clock(seconds)` advances fake time one second per step and fires HA's timers. Never call `hass.async_block_till_done()` while a run is active: it waits for a timer that only `clock` fires.
- Timing is asserted one second either side: "not yet at +39, done at +41".
- `lights.set(entity_id, on, brightness=…)` is a person at the wall switch (no service call). `lights.calls` holds `(service, entity_id, data)`; `lights.calls_of("turn_on")` gives `[(entity_id, data), …]`. Lights that are off report `brightness: None`, like real HA lights.
- `current(hass)` is the number of active runs of the automation: 0 means the run has ended.
- `DIMMED` = `round(255 * 0.3)` = 76.

---

### Task 1: Test harness, blueprint skeleton and entry (T1, T7)

**Files:**
- Create: `tests/motion_lights/__init__.py`, `tests/motion_lights/fakes.py`, `tests/motion_lights/conftest.py`, `tests/motion_lights/test_00_harness.py`, `tests/motion_lights/test_01_entry.py`
- Modify (replace the whole file): `automation/motion_detected_lights.yaml`

**Interfaces:**
- Produces: `FakeLights(hass)` with `add(entity_id, kind="dimmable"|"colour"|"onoff", on=False, brightness=255)`, `set(entity_id, on, brightness=255, color_temp_kelvin=2700)`, `set_unavailable(entity_id)`, `is_on(entity_id) -> bool`, `brightness(entity_id) -> int | None`, `calls_of(service) -> list[tuple[str, dict]]`, attributes `calls`, `failing: set[str]`, `after_call: Callable[[service, entity_id, data], None] | None`.
- Produces (conftest): constants `MOTION`, `DOOR`, `CEILING`, `LAMP`, `STRIP`, `LUX`, `LUX2`, `HOUSEKEEPING`, `ALIAS`, `AUTOMATION`, `MEMORY`, `MEMORY_ID`, `DEFAULT_INPUTS`, `HOLD_HOUSEKEEPING`, `DIMMED`; functions `automation_config(alias, inputs) -> dict`, `entity_of(alias) -> str`, `current(hass, entity_id=AUTOMATION) -> int`, `settle()`, `set_state(hass, entity_id, state, attributes=None)`, `enter_and_leave(hass, sensor=MOTION)`; fixtures `lights`, `clock`, `service_calls`, `room`.
- Produces: the blueprint with every input, the `motion` trigger, the variables and the entry step.

- [ ] **Step 1: Write the fake lights**

`tests/motion_lights/fakes.py`:

```python
"""Fake lights for the motion-lights suite: services mirror into entity states like real lights."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

# kind -> (supported_color_modes, the colour mode reported while on)
KINDS: dict[str, tuple[list[str], str]] = {
    "dimmable": (["brightness"], "brightness"),
    "colour": (["color_temp", "hs"], "color_temp"),
    "onoff": (["onoff"], "onoff"),
}


class FakeLights:
    """Registers light.turn_on / light.turn_off, records every call and applies it to the entity state.

    Like Home Assistant, a call for several lights changes every light that answers and raises afterwards
    if one of them failed. Like a Z-Wave or Zigbee dimmer, a plain turn_on (no brightness) resumes the level
    the light had when it was last on.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.kinds: dict[str, str] = {}
        self.last_level: dict[str, int] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.failing: set[str] = set()
        self.after_call: Callable[[str, str, dict], None] | None = None
        hass.services.async_register("light", "turn_on", self._turn_on)
        hass.services.async_register("light", "turn_off", self._turn_off)

    # ---- the room ----
    def add(self, entity_id: str, kind: str = "dimmable", on: bool = False, brightness: int = 255) -> None:
        self.kinds[entity_id] = kind
        self.set(entity_id, on, brightness)

    def set(self, entity_id: str, on: bool, brightness: int = 255, color_temp_kelvin: int = 2700) -> None:
        """Change a light without a service call: a wall switch, a remote, another app."""
        kind = self.kinds[entity_id]
        modes, mode = KINDS[kind]
        attrs: dict[str, Any] = {"supported_color_modes": modes, "color_mode": mode if on else None}
        if kind != "onoff":
            attrs["brightness"] = brightness if on else None  # real HA lights report None while off
            if on:
                self.last_level[entity_id] = brightness
        if kind == "colour":
            attrs["color_temp_kelvin"] = color_temp_kelvin if on else None
        self.hass.states.async_set(entity_id, "on" if on else "off", attrs)

    def set_unavailable(self, entity_id: str) -> None:
        self.hass.states.async_set(entity_id, "unavailable", {})

    # ---- assertions ----
    def is_on(self, entity_id: str) -> bool:
        return self.hass.states.get(entity_id).state == "on"

    def brightness(self, entity_id: str) -> int | None:
        return self.hass.states.get(entity_id).attributes.get("brightness")

    def calls_of(self, service: str) -> list[tuple[str, dict]]:
        return [(entity_id, data) for name, entity_id, data in self.calls if name == service]

    # ---- services ----
    @staticmethod
    def _entity_ids(call: ServiceCall) -> list[str]:
        ids = call.data.get("entity_id", [])
        return [ids] if isinstance(ids, str) else list(ids)

    def _after(self, service: str, entity_id: str, data: dict) -> None:
        if self.after_call is not None:
            self.after_call(service, entity_id, data)

    async def _turn_on(self, call: ServiceCall) -> None:
        failed = []
        for entity_id in self._entity_ids(call):
            data = {key: value for key, value in call.data.items() if key != "entity_id"}
            self.calls.append(("turn_on", entity_id, data))
            if entity_id in self.failing:
                failed.append(entity_id)
                continue
            old = self.hass.states.get(entity_id).attributes
            if "brightness_pct" in data:
                brightness = round(255 * float(data["brightness_pct"]) / 100)
            else:
                brightness = data.get("brightness", old.get("brightness") or self.last_level.get(entity_id, 255))
            kelvin = data.get("color_temp_kelvin", old.get("color_temp_kelvin") or 2700)
            self.set(entity_id, True, int(brightness), int(kelvin))
            self._after("turn_on", entity_id, data)
        if failed:
            raise HomeAssistantError(f"{', '.join(failed)} did not respond")

    async def _turn_off(self, call: ServiceCall) -> None:
        failed = []
        for entity_id in self._entity_ids(call):
            self.calls.append(("turn_off", entity_id, {}))
            if entity_id in self.failing:
                failed.append(entity_id)
                continue
            self.set(entity_id, False)
            self._after("turn_off", entity_id, {})
        if failed:
            raise HomeAssistantError(f"{', '.join(failed)} did not respond")
```

`tests/motion_lights/__init__.py`: an empty file.

- [ ] **Step 2: Write the fixtures**

`tests/motion_lights/conftest.py`:

```python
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
```

- [ ] **Step 3: Write the harness and entry tests**

`tests/motion_lights/test_00_harness.py`:

```python
"""Harness self-checks: the fake lights behave like lights and the blueprint loads in single mode."""

from homeassistant.core import HomeAssistant

from .conftest import AUTOMATION, CEILING, LAMP, STRIP, current
from .fakes import FakeLights


async def test_fake_lights_mirror_service_calls(hass: HomeAssistant, lights: FakeLights) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    lights.add(STRIP, "onoff")
    assert not lights.is_on(CEILING) and lights.brightness(CEILING) is None
    await hass.services.async_call("light", "turn_on", {"entity_id": [CEILING, LAMP], "brightness": 100}, blocking=True)
    assert lights.brightness(CEILING) == 100 and lights.brightness(LAMP) == 100
    assert hass.states.get(LAMP).attributes["color_temp_kelvin"] == 2700
    await hass.services.async_call("light", "turn_on", {"entity_id": STRIP}, blocking=True)
    assert lights.is_on(STRIP) and lights.brightness(STRIP) is None
    await hass.services.async_call("light", "turn_off", {"entity_id": CEILING}, blocking=True)
    assert not lights.is_on(CEILING) and lights.brightness(CEILING) is None
    assert lights.calls_of("turn_off") == [(CEILING, {})]


async def test_blueprint_loads_in_single_mode(hass: HomeAssistant, lights: FakeLights, room) -> None:
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    assert hass.states.get(AUTOMATION).attributes["mode"] == "single"
    assert current(hass) == 0
```

`tests/motion_lights/test_01_entry.py`:

```python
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
```

- [ ] **Step 4: Run them against the 2023 blueprint and see them fail**

Run: `uv run pytest tests/motion_lights -q`
Expected: FAIL — `test_blueprint_loads_in_single_mode` (the old blueprint is `mode: restart`) and `test_t1_…` (the old run never switches a light on in the test core). `test_fake_lights_mirror_service_calls` and `test_t7_…` pass already (*guard*: T7 is proven by mutation 10 in Task 11).

- [ ] **Step 5: Replace the blueprint with the skeleton**

`automation/motion_detected_lights.yaml` (whole file):

```yaml
blueprint:
  domain: automation
  name: Motion detected lights
  description: >-
    Switches a room's lights on with motion and off once the room has been quiet for the delay.
    The lights come back as they were last left, dim before they go off (motion during the dim
    brings them back), and can be held while conditions are true (housekeeping, a shower, music),
    never longer than the maximum hold. A light switched off by hand stays off until the room has
    been empty.
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/automation/motion_detected_lights.yaml
  homeassistant:
    min_version: "2025.4.0"
  input:
    trigger_sensors:
      name: Trigger sensors
      description: >-
        Binary sensors that switch the lights on (motion, a door). The room is in use while any of
        them is on.
      selector:
        entity:
          domain: binary_sensor
          multiple: true
    synced_lights:
      name: Lights
      description: The room's lights.
      selector:
        entity:
          domain: light
          multiple: true
    illuminance_sensors:
      name: Lux sensors
      description: >-
        Optional. Readings that are not numbers are ignored; the average of the others is compared
        with the lux threshold.
      default: []
      selector:
        entity:
          domain: sensor
          device_class: illuminance
          multiple: true
    illuminance_threshold:
      name: Lux threshold
      description: >-
        When motion starts in a dark room and the average lux is above this, the lights stay off.
        -1 switches the lux check off.
      default: -1
      selector:
        number:
          min: -1
          max: 100
          step: 0.1
    dim_percentage:
      name: Dim to
      description: >-
        Before switching off, each light that is on is dimmed to this fraction of its own
        brightness. 0 or 1 skips the dim.
      default: 0.3
      selector:
        number:
          min: 0
          max: 1
          step: 0.01
    delay:
      name: Delay
      description: >-
        Minutes from the room falling quiet (and any hold ending) until the lights are off. The
        last third is dimmed.
      default: 3
      selector:
        number:
          min: 0
          max: 300
          unit_of_measurement: min
    hold_conditions:
      name: Hold while
      description: >-
        The countdown waits while any of these conditions is true, re-checked every 30 s, for at
        most the maximum hold. Motion ends a hold at once.
      default: []
      selector:
        condition: {}
    hold_before_dim:
      name: Hold at full brightness
      description: On = hold before the dim. Off = dim first, then hold dimmed.
      default: true
      selector:
        boolean: {}
    max_hold:
      name: Maximum hold
      description: A hold always ends after this many minutes.
      default: 60
      selector:
        number:
          min: 1
          max: 720
          unit_of_measurement: min

mode: single
max_exceeded: silent

triggers:
  - trigger: state
    entity_id: !input trigger_sensors
    to: "on"
    id: motion

variables:
  sensors: !input trigger_sensors
  lights: !input synced_lights
  lux_sensors: !input illuminance_sensors
  lux_threshold: !input illuminance_threshold
  dim_percentage: !input dim_percentage
  delay_minutes: !input delay
  hold_before_dim: !input hold_before_dim
  max_hold_minutes: !input max_hold
  pre_dim_seconds: "{{ (delay_minutes | float(0) * 40) | round(0) | int }}"
  dimmed_seconds: "{{ (delay_minutes | float(0) * 60) | round(0) | int - pre_dim_seconds }}"
  memory_id: "motion_lights_{{ this.entity_id.split('.')[1] }}"
  memory: "scene.{{ memory_id }}"
  outcome: none

actions:
  - alias: "Entry"
    if: "{{ trigger.id == 'motion' }}"
    then:
      - alias: "Entry: dark room"
        if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
        then:
          - alias: "Entry: all on"
            action: light.turn_on
            target:
              entity_id: "{{ lights }}"
```

- [ ] **Step 6: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 4 passed.
Run: `uv run pytest -q` → Expected: the cabin suite still passes (154) plus these 4.
Run: `uv run ruff check .` → Expected: no findings.

- [ ] **Step 7: Commit**

```bash
git add tests/motion_lights automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): test harness and single-mode skeleton with the entry step (T1, T7)"
```

---

### Task 2: The countdown (T2, T3, T16, T5 before the dim; Review Focus 1, 2, 5)

**Files:**
- Modify: `automation/motion_detected_lights.yaml` (append the cycle)
- Create: `tests/motion_lights/test_02_countdown.py`

**Interfaces:**
- Consumes: Task 1's fixtures and helpers.
- Produces: the `Cycle` repeat with the steps aliased `a. wait until quiet`, `c. pre-dim wait`, `Pre-dim: motion?`, `e. snapshot the memory`, `f. dim`, `h. dimmed wait`, `Dimmed: motion?`, `i. off`, driven by the variable `outcome` (`none` / `motion` / `end`). A failing `condition:` inside the repeat ends only the current pass (`helpers/script.py:511`); `until: outcome == 'end'` ends the loop.

- [ ] **Step 1: Write the failing tests**

T3 also asserts that a healthy cycle logs no warning from Home Assistant. Without that, Task 8's `continue_on_error` on the dim would hide a template error for an off light (`None × 0.3`) and mutation 1 would survive; the planning check proved that.

`tests/motion_lights/test_02_countdown.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_02_countdown.py -q`
Expected: 9 failed — without a cycle the lights never dim or switch off.

- [ ] **Step 3: Append the cycle**

Edit 1 — append to the end of `automation/motion_detected_lights.yaml`:

```yaml

  - alias: "Cycle"
    repeat:
      sequence:
        - variables:
            outcome: none
        - alias: "a. wait until quiet"
          wait_template: "{{ sensors | select('is_state', 'on') | list | count == 0 }}"
        - alias: "c. pre-dim wait"
          wait_for_trigger:
            - trigger: state
              entity_id: !input trigger_sensors
              to: "on"
          timeout: "{{ pre_dim_seconds }}"
        - alias: "Pre-dim: motion?"
          if: "{{ wait.trigger is not none }}"
          then:
            - variables:
                outcome: motion
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "e. snapshot the memory"
          action: scene.create
          data:
            scene_id: "{{ memory_id }}"
            snapshot_entities: "{{ lights | select('is_state', 'on') | list }}"
        - alias: "f. dim"
          if: "{{ 0 < dim_percentage | float(0) < 1 }}"
          then:
            - repeat:
                for_each: >-
                  {{ expand(lights) | selectattr('attributes.brightness', 'defined')
                     | selectattr('attributes.brightness', 'is_number')
                     | map(attribute='entity_id') | list }}
                sequence:
                  - action: light.turn_on
                    target:
                      entity_id: "{{ repeat.item }}"
                    data:
                      brightness: >-
                        {{ [1, (state_attr(repeat.item, 'brightness') * dim_percentage | float) | round(0) | int] | max }}
        - alias: "h. dimmed wait"
          if: "{{ outcome == 'none' }}"
          then:
            - wait_for_trigger:
                - trigger: state
                  entity_id: !input trigger_sensors
                  to: "on"
              timeout: "{{ dimmed_seconds }}"
            - alias: "Dimmed: motion?"
              if: "{{ wait.trigger is not none }}"
              then:
                - variables:
                    outcome: motion
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "i. off"
          action: light.turn_off
          target:
            entity_id: "{{ lights | select('is_state', 'on') | list }}"
        - variables:
            outcome: end
      until:
        - condition: template
          value_template: "{{ outcome == 'end' }}"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 13 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_02_countdown.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): countdown from a quiet room to lights off (T2, T3, T16)"
```

---

### Task 3: Undo the dim, and motion that arrives between two waits (T5, T6, D23)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_03_undo_dim.py`

**Interfaces:**
- Consumes: `FakeLights.after_call` (Task 1), the cycle (Task 2).
- Produces: the run variable `pre_dim_levels` (a dict `{entity_id: brightness}` of the lights the dim will change, `{}` when the dim is skipped), filled by the step `Remember the brightness the dim changes` right before `f. dim`, which now iterates it; the `Undo the dim` step (when motion returned after the dim, each light in `pre_dim_levels` that is still on gets its brightness back — D26, per light, no scene); and the post-wait state check `or sensors | select('is_state', 'on') | list | count > 0` on both motion checks (D23).

Only the dimmed wait's check can be forced from a test: the dim's service call is the one moment the harness runs code between two waits (`after_call`). The pre-dim check is the same expression for the same gap; Task 6 adds it to the hold as well. The per-light undo replaced a `scene.turn_on` of the memory scene during execution (Task 3 review, ruling R2): restoring the whole scene turned a light switched off by hand back on whenever another light was still on. `pre_dim_levels` is one dict built in a single template pass because `expand()` does not return entities in a stable order across calls, so two parallel lists paired the wrong light with the wrong level.

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_03_undo_dim.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_03_undo_dim.py -q`
Expected: 3 failed (`test_t5_…` and `test_t6_only_the_lights_…`: nothing restores the lights; `test_d23_…`: the lights go off while the sensor is on). `test_t6_a_hand_off_…` passes already (*guard* for the on-filter in the undo; mutation 2 proves it).

- [ ] **Step 3: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
        - alias: "Pre-dim: motion?"
          if: "{{ wait.trigger is not none }}"
```

with:

```yaml
        - alias: "Pre-dim: motion?"
          if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
            - alias: "Dimmed: motion?"
              if: "{{ wait.trigger is not none }}"
```

with:

```yaml
            - alias: "Dimmed: motion?"
              if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
```

Edit 3 — replace this block (it occurs exactly once):

```yaml
        - alias: "f. dim"
          if: "{{ 0 < dim_percentage | float(0) < 1 }}"
          then:
            - repeat:
                for_each: >-
                  {{ expand(lights) | selectattr('attributes.brightness', 'defined')
                     | selectattr('attributes.brightness', 'is_number')
                     | map(attribute='entity_id') | list }}
                sequence:
                  - action: light.turn_on
                    target:
                      entity_id: "{{ repeat.item }}"
                    data:
                      brightness: >-
                        {{ [1, (state_attr(repeat.item, 'brightness') * dim_percentage | float) | round(0) | int] | max }}
```

with:

```yaml
        - alias: "Remember the brightness the dim changes"
          variables:
            pre_dim_levels: >-
              {% set ns = namespace(levels={}) %}
              {% if 0 < dim_percentage | float(0) < 1 %}
                {% for s in expand(lights) if s.attributes.brightness is defined and s.attributes.brightness is number %}
                  {% set ns.levels = dict(ns.levels, **{s.entity_id: s.attributes.brightness}) %}
                {% endfor %}
              {% endif %}
              {{ ns.levels }}
        - alias: "f. dim"
          repeat:
            for_each: "{{ pre_dim_levels | list }}"
            sequence:
              - action: light.turn_on
                target:
                  entity_id: "{{ repeat.item }}"
                data:
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
```

Edit 4 — replace this block (it occurs exactly once):

```yaml
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "i. off"
```

with:

```yaml
        - alias: "Undo the dim"
          if: "{{ outcome == 'motion' }}"
          then:
            - repeat:
                for_each: "{{ pre_dim_levels | list | select('is_state', 'on') | list }}"
                sequence:
                  - action: light.turn_on
                    target:
                      entity_id: "{{ repeat.item }}"
                    data:
                      brightness: "{{ pre_dim_levels[repeat.item] }}"
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "i. off"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 17 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_03_undo_dim.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): motion during the dim restores the lights per light; no motion lost between waits (T5, D23, D26)"
```

(On the branch this task landed as two commits: the scene-based undo from the original brief, then the per-light fix `fix(motion-detected-lights): undo the dim per light …` after the task review.)

---

### Task 4: As last left, and a hand-off stays off (T4, T6, D24; Review Focus 4)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_04_memory.py`

**Interfaces:**
- Consumes: the memory scene written by step e (Task 2).
- Produces: `Entry: restore memory or all on` (D5, D24) and step `d. switched off by hand` (D6).

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_04_memory.py`:

```python
"""Memory: the next entry restores the lights as last left (T4); a hand-off during the stay stays off
until the room is empty and keeps the memory (T6); motion before the dim never reverts a change (T5);
a memory holding a light outside the room is not restored (D24, Review Focus 4)."""

import pathlib

from homeassistant.core import HomeAssistant

from .conftest import CEILING, DIMMED, LAMP, MEMORY, MEMORY_ID, MOTION, STRIP, current, enter_and_leave, set_state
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
    assert lights.calls_of("turn_on") == [(CEILING, {"brightness_pct": 100}), (LAMP, {"brightness_pct": 100})]


async def test_review_a_memory_whose_lights_are_all_unavailable_is_not_used(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    """R9: restoring it would turn nothing on and the run would end with the occupant in the dark."""
    await leave_a_memory(hass, lights, room, clock, ceiling=150)  # the memory holds the ceiling only
    lights.set_unavailable(CEILING)
    lights.calls.clear()
    await set_state(hass, MOTION, "on")
    assert lights.calls_of("turn_on") == [(CEILING, {"brightness_pct": 100}), (LAMP, {"brightness_pct": 100})]
    assert lights.is_on(LAMP)


async def test_review_after_the_memory_is_lost_the_lights_come_back_at_full_brightness(
    hass: HomeAssistant, lights: FakeLights, room, clock
) -> None:
    """R6: a real dimmer resumes its last level on a plain turn_on, and the last level is the dimmed one."""
    lights.add(CEILING)
    lights.add(LAMP, "colour")
    await room()
    await enter_and_leave(hass)
    await clock(61)  # dimmed, then off: DIMMED is what the dimmers remember
    assert lights.last_level[CEILING] == DIMMED
    pathlib.Path(hass.config.path("configuration.yaml")).write_text("scene: []\n")  # what the reload re-reads
    await hass.services.async_call("scene", "reload", blocking=True)  # the UI scene editor does this on every save
    assert hass.states.get(MEMORY) is None
    await set_state(hass, MOTION, "on")
    assert lights.brightness(CEILING) == 255 and lights.brightness(LAMP) == 255
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_04_memory.py -q`
Expected: 3 failed (`test_t4_…` ×2: the entry turns every light on; `test_t6_…`: the run is still active 41 s after the room fell quiet, because without step d an empty snapshot is skipped with a warning and the dimmed wait still runs). `test_t5_…` and `test_review_…` pass already (*guards*: mutations 9 and 17 prove them).

- [ ] **Step 3: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
          - alias: "Entry: all on"
            action: light.turn_on
            target:
              entity_id: "{{ lights }}"
```

with:

```yaml
          - alias: "Entry: restore memory or all on"
            if: >-
              {% set saved = state_attr(memory, 'entity_id') | default([], true) %}
              {{ saved | count > 0 and saved | reject('in', lights) | list | count == 0 }}
            then:
              - action: scene.turn_on
                target:
                  entity_id: "{{ memory }}"
            else:
              - action: light.turn_on
                target:
                  entity_id: "{{ lights }}"
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "e. snapshot the memory"
```

with:

```yaml
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "d. switched off by hand"
          if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
          then:
            - variables:
                outcome: end
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "e. snapshot the memory"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 22 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_04_memory.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): restore the lights as last left; a hand-off stays off until the room is empty (T4, T6, D24)"
```

---

### Task 5: Lux (T8)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_05_lux.py`

**Interfaces:**
- Produces: `lux_values` and `Entry: bright enough`, which ends the whole run with `stop:`. (A failing `condition:` here would end only the `if` branch and let the run fall into the cycle.)

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_05_lux.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_05_lux.py -q`
Expected: 1 failed (`test_t8_a_bright_room_stays_dark_and_the_run_ends`). The others pass already (*guards*: they pin that lux never blocks a darker room, an unreadable sensor, `-1`, or a lit room; mutations 4 and 22 prove the filter and the comparison).

- [ ] **Step 3: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
        then:
          - alias: "Entry: restore memory or all on"
```

with:

```yaml
        then:
          - variables:
              lux_values: >-
                {{ expand(lux_sensors) | map(attribute='state') | select('is_number') | map('float') | list }}
          - alias: "Entry: bright enough"
            if: >-
              {{ lux_threshold | float(-1) != -1 and lux_values | count > 0
                 and (lux_values | sum / lux_values | count) > lux_threshold | float }}
            then:
              - stop: "Bright enough"
          - alias: "Entry: restore memory or all on"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 28 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_05_lux.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): lux check on entry into a dark room, unreadable sensors ignored (T8)"
```

---

### Task 6: Holds (T9, T10, T11)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_06_holds.py`

**Interfaces:**
- Produces: `b. hold at full brightness` (YAML anchor `&hold`) and `g. hold dimmed` (`*hold`). The hold loop: `while` (no motion yet, `now < hold_until`) and (any of `!input hold_conditions`), each pass `wait_for_trigger` motion with `timeout: 30`. A condition that errors makes `while` stop (`helpers/script.py:930`), so it never holds.

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_06_holds.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_06_holds.py -q`
Expected: 6 failed — nothing holds yet. `test_t9_a_hold_condition_that_errors_does_not_hold` passes already (*guard* for the error path).

- [ ] **Step 3: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
          wait_template: "{{ sensors | select('is_state', 'on') | list | count == 0 }}"
        - alias: "c. pre-dim wait"
```

with:

```yaml
          wait_template: "{{ sensors | select('is_state', 'on') | list | count == 0 }}"
        - alias: "b. hold at full brightness"
          if: "{{ hold_before_dim | bool(true) }}"
          then: &hold
            - variables:
                hold_until: "{{ now().timestamp() + max_hold_minutes | float(60) * 60 }}"
            - alias: "Hold"
              repeat:
                while:
                  - alias: "Hold: no motion, not capped"
                    condition: template
                    value_template: "{{ outcome == 'none' and now().timestamp() < hold_until }}"
                  - alias: "Hold: any hold condition"
                    condition: or
                    conditions: !input hold_conditions
                sequence:
                  - wait_for_trigger:
                      - trigger: state
                        entity_id: !input trigger_sensors
                        to: "on"
                    timeout: 30
                  - alias: "Hold: motion?"
                    if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
                    then:
                      - variables:
                          outcome: motion
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "c. pre-dim wait"
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
        - alias: "h. dimmed wait"
```

with:

```yaml
        - alias: "g. hold dimmed"
          if: "{{ not (hold_before_dim | bool(true)) }}"
          then: *hold
        - alias: "h. dimmed wait"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 35 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_06_holds.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): holds on conditions, capped by max_hold, before or after the dim (T9-T11)"
```

---

### Task 7: Recovery after an HA start or an automation reload (T12, T13)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_07_recovery.py`

**Interfaces:**
- Produces: triggers `start` (`homeassistant: start`) and `reloaded` (event `automation_reloaded`), and the entry's `else` branch `Recovery: no light on` → `stop:`.

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_07_recovery.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_07_recovery.py -q`
Expected: 4 failed — lights left on stay on. `test_t12_start_with_every_light_off_does_nothing` passes already (*guard*: recovery must never switch lights on).

- [ ] **Step 3: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
    id: motion
```

with:

```yaml
    id: motion
  - trigger: homeassistant
    event: start
    id: start
  - trigger: event
    event_type: automation_reloaded
    id: reloaded
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
                  entity_id: "{{ lights }}"

  - alias: "Cycle"
```

with:

```yaml
                  entity_id: "{{ lights }}"
    else:
      - alias: "Recovery: no light on"
        if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
        then:
          - stop: "No light on"

  - alias: "Cycle"
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights -q` → Expected: 40 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add tests/motion_lights/test_07_recovery.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): switch off lights left on after an HA start or an automation reload (T12, T13)"
```

---

### Task 8: Robustness (T14, T15, T18; Review Focus 3)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`
- Create: `tests/motion_lights/test_08_robustness.py`

**Interfaces:**
- Produces: string normalisation of `trigger_sensors`, `synced_lights`, `illuminance_sensors` (D14) and `continue_on_error: true` on the five light/scene calls — entry restore, entry all-on, dim, undo, off (D17). After this task the blueprint equals Appendix A.

- [ ] **Step 1: Write the failing tests**

`tests/motion_lights/test_08_robustness.py`:

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_08_robustness.py -q`
Expected: 3 failed (`test_t14_…`: a string becomes a list of characters; `test_t18_…` ×2: a failing light aborts the run and the other light stays on). `test_review_a_light_that_drops_out_…` and `test_t15_…` pass already (*guards*).

- [ ] **Step 3: Prove the loop-bound guard with a temporary mutation**

In `automation/motion_detected_lights.yaml`, delete the two lines at the start of the cycle's `sequence:`

```yaml
        - variables:
            outcome: none
```

Run: `uv run pytest tests/motion_lights/test_08_robustness.py -q -k t15` → Expected: FAIL (`current(hass) == 1`: without the reset the cycle goes round without waiting and never ends). Restore the two lines and run it again → PASS. (`git diff` must show no change from this step.)

- [ ] **Step 4: Implement**

Edit 1 — replace this block (it occurs exactly once):

```yaml
variables:
  sensors: !input trigger_sensors
  lights: !input synced_lights
  lux_sensors: !input illuminance_sensors
```

with:

```yaml
variables:
  sensors_input: !input trigger_sensors
  lights_input: !input synced_lights
  lux_input: !input illuminance_sensors
  sensors: "{{ [sensors_input] if sensors_input is string else sensors_input | list }}"
  lights: "{{ [lights_input] if lights_input is string else lights_input | list }}"
  lux_sensors: "{{ [lux_input] if lux_input is string else lux_input | list }}"
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
                  entity_id: "{{ memory }}"
            else:
```

with:

```yaml
                  entity_id: "{{ memory }}"
                continue_on_error: true
            else:
```

Edit 3 — replace this block (it occurs exactly once):

```yaml
                  entity_id: "{{ lights }}"
    else:
```

with:

```yaml
                  entity_id: "{{ lights }}"
                continue_on_error: true
    else:
```

Edit 4 — replace this block (it occurs exactly once):

```yaml
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
```

with:

```yaml
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
                continue_on_error: true
```

Edit 5 — replace this block (it occurs exactly once):

```yaml
                      brightness: "{{ pre_dim_levels[repeat.item] }}"
```

with:

```yaml
                      brightness: "{{ pre_dim_levels[repeat.item] }}"
                    continue_on_error: true
```

Edit 6 — replace this block (it occurs exactly once):

```yaml
            entity_id: "{{ lights | select('is_state', 'on') | list }}"
        - variables:
```

with:

```yaml
            entity_id: "{{ lights | select('is_state', 'on') | list }}"
          continue_on_error: true
        - variables:
```

- [ ] **Step 5: Check the blueprint against Appendix A**

The file must now equal Appendix A exactly. Run: `uv run pytest tests/motion_lights -q` → Expected: 45 passed. Run: `uv run pytest -q` → the cabin suite plus these. Run: `uv run ruff check .` → no findings.

- [ ] **Step 6: Commit**

```bash
git add tests/motion_lights/test_08_robustness.py automation/motion_detected_lights.yaml
git commit -m "feat(motion-detected-lights): string inputs, failing lights never keep a room lit, loop bound (T14, T15, T18)"
```

---

### Task 9: The seven home automations (T17)

**Files:**
- Create: `tests/motion_lights/rooms.yaml`, `tests/motion_lights/test_09_rooms.py`

**Interfaces:**
- Produces: `rooms.yaml`, keyed by the automation's object id without `_motion_active_lights` (`hallway`, `dining_room`, `living_room`, `laundry_room`, `master_bathroom`, `kitchen`, `entrance_hall`); per room `file`, `id`, `alias`, `trigger_sensors`, `synced_lights`, `hold_before_dim`, `hold_conditions`. Task 10's script and Task 13 read it.

The entity ids are today's, from the entity registry (spec §2, 2026-09-26): six ids in the 2024 files no longer exist, the Inner living room is now the Dining room (D25) and its file keeps its path. Holds follow D19/D25. The bathroom's speaker condition (`playing`) is provisional until V4, and its 60 % humidity threshold until V6.

- [ ] **Step 1: Write the room data**

`tests/motion_lights/rooms.yaml`:

```yaml
# The seven home automations after the migration (spec §8 step 3, D19, D25).
#
# `file` is relative to /var/snap/home-assistant-snap/current on the home instance. At deploy,
# scripts/migrate_motion_rooms.py sets id/alias (where they differ), replaces trigger_sensors and
# synced_lights, removes after_wait_actions and wait_actions_before_dim, and appends hold_before_dim and
# hold_conditions; every other input and comment in the file stays as it is. The entity ids are the ones
# in the entity registry on 2026-09-26; the 2024 files still name five lights and a sensor that no longer
# exist (spec §2). tests/motion_lights/test_09_rooms.py runs every room.
hallway:
  file: setup/public/Hallway/hallway_lights.yaml
  id: hallway_motion_active_lights
  alias: "Hallway: Motion active lights"
  trigger_sensors:
    - binary_sensor.hallway_motion_sensor_motion_detection
    - binary_sensor.hallway_stairway_motion_sensor_motion_detection
  synced_lights:
    - light.hallway_ceiling_light
  hold_before_dim: true
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
dining_room:  # was "Inner living room" (renamed, D25); the file keeps its path
  file: setup/public/Inner living room/inner_living_room_lights.yaml
  id: dining_room_motion_active_lights
  alias: "Dining room: Motion active lights"
  trigger_sensors:
    - binary_sensor.dining_room_motion_sensor_motion_detection
  synced_lights:
    - light.dining_room_chandelier_light
  hold_before_dim: false
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
    - condition: state
      entity_id: binary_sensor.living_room_motion_sensor_motion_detection
      state: "on"
living_room:
  file: setup/public/Living room/living_room_lights.yaml
  id: living_room_motion_active_lights
  alias: "Living room: Motion active lights"
  trigger_sensors:
    - binary_sensor.living_room_motion_sensor_motion_detection
  synced_lights:
    - light.living_room_chandelier_light
  hold_before_dim: true
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
    - condition: state
      entity_id: binary_sensor.dining_room_motion_sensor_motion_detection
      state: "on"
laundry_room:
  file: setup/public/Laundry room/laundry_room_lights.yaml
  id: laundry_room_motion_active_lights
  alias: "Laundry room: Motion active lights"
  trigger_sensors:
    - binary_sensor.laundry_room_motion_sensor_motion_detection
  synced_lights:
    - light.laundry_room_ceiling_light
  hold_before_dim: true
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
master_bathroom:
  file: setup/public/Master bathroom/master_bathroom_lights.yaml
  id: master_bathroom_motion_active_lights
  alias: "Master bathroom: Motion active lights"
  trigger_sensors:
    - binary_sensor.master_bathroom_motion_sensor_motion_detection
  synced_lights:
    - light.master_bathroom_ceiling_lights
  hold_before_dim: true
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
    - condition: template  # 60 % is a guess: 40-54 % over 10 days without a shower (V6)
      value_template: "{{ states('sensor.master_bathroom_motion_sensor_humidity') | float(0) > 60 }}"
    - condition: state
      entity_id: media_player.master_bathroom_speaker
      state: playing
kitchen:
  file: setup/public/Kitchen/kitchen_lights.yaml
  id: kitchen_motion_active_lights
  alias: "Kitchen: Motion active lights"
  trigger_sensors:
    - binary_sensor.kitchen_motion_sensor_motion_detection
  synced_lights:
    - light.kitchen_counter_lights
    - light.kitchen_dining_table_light
    - light.kitchen_stairway_lights
  hold_before_dim: false
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
entrance_hall:
  file: setup/public/Entrance/hall_lights.yaml
  id: entrance_hall_motion_active_lights
  alias: "Entrance - Hall: Motion active lights"
  trigger_sensors:
    - binary_sensor.entrance_motion_sensor_motion_detection
    - binary_sensor.entrance_door_sensor_window_door_is_open
  synced_lights:
    - light.entrance_ceiling_light
  hold_before_dim: false
  hold_conditions:
    - condition: state
      entity_id: input_boolean.housekeeping_mode
      state: "on"
```

- [ ] **Step 2: Write the tests**

`tests/motion_lights/test_09_rooms.py`:

```python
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
```

- [ ] **Step 3: Run them**

Run: `uv run pytest tests/motion_lights/test_09_rooms.py -q` → Expected: 13 passed. (The blueprint is complete, so these pass at once: they check the room data, not new blueprint code. The per-room behaviour tests derive their expectation from `rooms.yaml` itself, so a changed value would pass them too; `test_t17_the_hold_positions_are_the_ones_chosen` pins the seven choices. To see it fail, change `hold_before_dim: false` to `true` for `kitchen`, run, see that test fail, and change it back — `git diff` must be empty afterwards.) `test_t17_every_live_automation_is_covered` pins each room's `id` to its key, which Task 13 relies on.

- [ ] **Step 4: Commit**

```bash
git add tests/motion_lights/rooms.yaml tests/motion_lights/test_09_rooms.py
git commit -m "test(motion-detected-lights): the seven home automations as migrated (T17)"
```

---

### Task 10: The room-file migration script

**Files:**
- Create: `scripts/migrate_motion_rooms.py`, `tests/motion_lights/test_10_migration.py`, `tests/motion_lights/rooms_live/<key>.yaml` and `tests/motion_lights/rooms_live/<key>.migrated.yaml` for the seven room keys (14 files)

**Interfaces:**
- Consumes: `tests/motion_lights/rooms.yaml` (Task 9).
- Produces: `migrate(text: str, room: dict) -> str`, which in the one automation using the blueprint sets `id`/`alias` where they differ, replaces `trigger_sensors` and `synced_lights` in place, removes `after_wait_actions` and `wait_actions_before_dim` with everything nested under them, and appends the two hold inputs (raises `ValueError` when the file has no or several automations using the blueprint, is already migrated, or does not read back as intended); `render_holds(room: dict, indent: int) -> list[str]`; `main(argv) -> int`; CLI `uv run python scripts/migrate_motion_rooms.py SRC DST [--rooms FILE] [--only KEY …]`. It edits text, not parsed YAML, so every other line and comment survives (a comment at the inputs' own indent belongs to the next input, a deeper one to the removed block); it copes with files that end without a newline; it never writes to SRC.

The fixtures under `tests/motion_lights/rooms_live/` are the seven live room files as fetched read-only from the home instance on 2026-09-26 (`<key>.yaml`; they end without a final newline, and the dining room's is still the old "Inner living room" file) and the text the deploy must write (`<key>.migrated.yaml`). The controller supplies them: it fetched the live files and generated the expected ones with this task's script during planning; the implementer copies them from `.superpowers/sdd/2026-09-25-motion-detected-lights/fixtures/rooms_live/`. The whole-file test over all seven rooms is what makes the deploy's diffs reviewable before they happen (added after the Task 10 review, ruling R4; the first version tested four rooms from inline strings).

- [ ] **Step 1: Write the failing tests**

Copy the 14 fixture files into `tests/motion_lights/rooms_live/`, then write:

`tests/motion_lights/test_10_migration.py`:

```python
"""scripts/migrate_motion_rooms.py on the live room files.

rooms_live/<key>.yaml is each room's file as fetched read-only from the home instance on 2026-09-26 (they end
without a final newline; the dining room's file is still the old "Inner living room" one), and
rooms_live/<key>.migrated.yaml is what the deploy must write. The pairs are the exact diffs Task 13 makes.
"""

import importlib.util
import pathlib

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).parent
_spec = importlib.util.spec_from_file_location("migrate_motion_rooms", REPO / "scripts" / "migrate_motion_rooms.py")
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

ROOMS: dict[str, dict] = yaml.safe_load((HERE / "rooms.yaml").read_text())
OLD_INPUTS = {"after_wait_actions", "wait_actions_before_dim"}


def live(key: str) -> str:
    return (HERE / "rooms_live" / f"{key}.yaml").read_text()


def migrated(key: str) -> str:
    return (HERE / "rooms_live" / f"{key}.migrated.yaml").read_text()


def test_every_room_has_a_live_file_and_an_expected_result() -> None:
    names = {path.name for path in (HERE / "rooms_live").glob("*.yaml")}
    assert names == {f"{key}.yaml" for key in ROOMS} | {f"{key}.migrated.yaml" for key in ROOMS}


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_each_live_room_file_migrates_to_the_expected_text(key: str) -> None:
    assert migration.migrate(live(key), ROOMS[key]) == migrated(key)


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_the_expected_result_reads_back_as_the_room(key: str) -> None:
    automations = migration._find_automations(yaml.load(migrated(key), Loader=migration._AnyTagLoader))
    assert len(automations) == 1
    automation = automations[0]
    assert (automation["id"], automation["alias"]) == (ROOMS[key]["id"], ROOMS[key]["alias"])
    inputs = automation["use_blueprint"]["input"]
    for name in ("trigger_sensors", "synced_lights", "hold_before_dim", "hold_conditions"):
        assert inputs[name] == ROOMS[key][name]
    assert not OLD_INPUTS & inputs.keys()


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_only_the_input_block_and_the_automation_name_change(key: str) -> None:
    """Every line outside the blueprint automation's inputs, comments included, survives unchanged."""
    before, after = live(key).splitlines(), migrated(key).splitlines()
    input_lines = {line for line in before if line.startswith(" " * 8) and line.strip()}  # the inputs' indent and deeper
    name_lines = {line for line in before if line.strip().startswith(("- id:", "alias:"))}
    for line in before:
        if line not in input_lines and line not in name_lines:
            assert line in after, line


STRAY_COMMENT = """\
automation:
  - id: 'hallway_motion_active_lights'
    alias: "Hallway: Motion active lights"
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.hallway_motion_sensor_motion_detection
          - binary_sensor.hallway_stairway_motion_sensor_motion_detection
        synced_lights:
          - light.hallway_ceiling_light
        illuminance_sensors:
          - sensor.lux_a
        after_wait_actions:
        # a comment at the keys' own indent, inside the block being removed
          - wait_template: "{{ b }}"
        delay: 3"""


def test_a_comment_inside_a_removed_block_makes_the_script_refuse_rather_than_glue() -> None:
    """R8: the comment ends the removal early and the rest of the block would attach to `illuminance_sensors`."""
    with pytest.raises(ValueError, match="does not read back"):
        migration.migrate(STRAY_COMMENT, ROOMS["hallway"])


def test_an_input_the_migration_does_not_touch_is_kept_verbatim() -> None:
    text = STRAY_COMMENT.replace("        # a comment at the keys' own indent, inside the block being removed\n", "")
    result = migration.migrate(text, ROOMS["hallway"])
    inputs = migration._find_automations(yaml.load(result, Loader=migration._AnyTagLoader))[0]["use_blueprint"]["input"]
    assert inputs["illuminance_sensors"] == ["sensor.lux_a"] and inputs["delay"] == 3


def test_a_file_without_the_blueprint_is_refused() -> None:
    with pytest.raises(ValueError, match="expected one automation"):
        migration.migrate("automation: []\n", ROOMS["hallway"])


def test_an_already_migrated_file_is_refused() -> None:
    with pytest.raises(ValueError, match="already migrated"):
        migration.migrate(migrated("hallway"), ROOMS["hallway"])


def test_the_command_writes_the_new_file_and_prints_the_diff(tmp_path: pathlib.Path, capsys) -> None:
    source = tmp_path / "src" / ROOMS["hallway"]["file"]
    source.parent.mkdir(parents=True)
    source.write_text(live("hallway"))
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "hallway"]) == 0
    assert (tmp_path / "dst" / ROOMS["hallway"]["file"]).read_text() == migrated("hallway")
    assert source.read_text() == live("hallway")
    assert "+        hold_before_dim: true" in capsys.readouterr().out


def test_the_command_reports_a_missing_file(tmp_path: pathlib.Path, capsys) -> None:
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "kitchen"]) == 1
    assert "FAILED kitchen" in capsys.readouterr().err


def test_the_command_writes_nothing_unless_every_room_succeeds(tmp_path: pathlib.Path, capsys) -> None:
    """R8: a half-written DST must never be packaged for the deploy."""
    source = tmp_path / "src" / ROOMS["hallway"]["file"]
    source.parent.mkdir(parents=True)
    source.write_text(live("hallway"))  # the kitchen's file is missing
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "hallway", "--only", "kitchen"]) == 1
    assert not (tmp_path / "dst").exists()
    assert "FAILED kitchen" in capsys.readouterr().err
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/motion_lights/test_10_migration.py -q`
Expected: ERROR at collection (`scripts/migrate_motion_rooms.py` does not exist, so the module import fails).

- [ ] **Step 3: Write the script**

`scripts/migrate_motion_rooms.py`:

```python
#!/usr/bin/env python3
"""Rewrite the motion-lights automations in the home instance's room files (spec §8 step 3).

For every room in tests/motion_lights/rooms.yaml, in the automation whose `use_blueprint.path` is
motion_detected_lights.yaml:
- `id` and `alias` are set to the room's values when they differ (a rename, D25);
- `trigger_sensors` and `synced_lights` are replaced in place by the room's values (today's entity ids);
- `after_wait_actions` and `wait_actions_before_dim` are removed with everything nested under them;
- `hold_before_dim` and `hold_conditions` are appended.
Every other line, comments included, is kept. The result is read back and must equal the source's inputs
minus the removed ones plus the room's values, or the room is refused.

    uv run python scripts/migrate_motion_rooms.py SRC DST [--rooms FILE] [--only KEY [--only KEY ...]]

reads SRC/<file> for every room, and only when every room succeeds writes DST/<file> and prints a unified
diff per room. It never writes to SRC.
"""

from __future__ import annotations

import argparse
import difflib
import pathlib
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parent.parent
ROOMS = REPO / "tests" / "motion_lights" / "rooms.yaml"
BLUEPRINT_FILE = "motion_detected_lights.yaml"
REMOVED = ("after_wait_actions", "wait_actions_before_dim")
REPLACED = ("trigger_sensors", "synced_lights")
ADDED = ("hold_before_dim", "hold_conditions")
RENAMED = ("id", "alias")


class _IndentedDumper(yaml.SafeDumper):
    """Indent list items under their key, as the room files do."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        return super().increase_indent(flow, False)


class _AnyTagLoader(yaml.SafeLoader):
    """Load HA YAML (with !include, !secret, …) far enough to check the result.

    Still a SafeLoader: only local `!tags` become None; `!!python/…` tags (tag:yaml.org,2002:…) still raise.
    """


_AnyTagLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_content(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _key(line: str) -> str:
    return line.strip().removeprefix("- ").split(":", 1)[0]


def _render(data: dict, indent: int) -> list[str]:
    text = yaml.dump(data, Dumper=_IndentedDumper, sort_keys=False, default_flow_style=False, width=1000)
    return [" " * indent + line + "\n" for line in text.splitlines()]


def render_holds(room: dict, indent: int) -> list[str]:
    return _render({key: room[key] for key in ADDED}, indent)


def _find_automations(node: object) -> list[dict]:
    found: list[dict] = []
    if isinstance(node, dict):
        blueprint = node.get("use_blueprint")
        if isinstance(blueprint, dict) and blueprint.get("path") == BLUEPRINT_FILE:
            found.append(node)
        for value in node.values():
            found += _find_automations(value)
    elif isinstance(node, list):
        for value in node:
            found += _find_automations(value)
    return found


def _rename(lines: list[str], path_index: int, room: dict) -> None:
    """Set `id`/`alias` of the list item that holds the blueprint path, where they differ."""
    item = max((i for i in range(path_index) if lines[i].lstrip().startswith("- ")), default=None)
    if item is None:
        raise ValueError("the automation is not a list item")
    for i in range(item, path_index):
        key = _key(lines[i])
        if key not in RENAMED or key not in room:
            continue
        current = yaml.safe_load(lines[i].strip().removeprefix("- "))[key]
        if current != room[key]:
            prefix = lines[i][: lines[i].index(key)]
            lines[i] = prefix + _render({key: room[key]}, 0)[0]


def _load(text: str) -> object:
    try:
        return yaml.load(text, Loader=_AnyTagLoader)
    except yaml.YAMLError as err:
        raise ValueError(f"not valid YAML: {err}") from err


def migrate(text: str, room: dict) -> str:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"  # the room files may end without a newline
    paths = [i for i, line in enumerate(lines) if line.strip() == f"path: {BLUEPRINT_FILE}"]
    if len(paths) != 1:
        raise ValueError(f"expected one automation using {BLUEPRINT_FILE}, found {len(paths)}")
    sources = _find_automations(_load(text))
    if len(sources) != 1:
        raise ValueError(f"expected one automation using {BLUEPRINT_FILE}, found {len(sources)} when parsed")
    before = sources[0]["use_blueprint"].get("input") or {}
    expected = {k: v for k, v in before.items() if k not in REMOVED} | {k: room[k] for k in REPLACED + ADDED}
    start = next((i for i in range(paths[0] + 1, len(lines)) if lines[i].strip() == "input:"), None)
    if start is None:
        raise ValueError("no `input:` after the blueprint path")
    base = _indent(lines[start])
    end = start + 1
    while end < len(lines) and not (_is_content(lines[end]) and _indent(lines[end]) <= base):
        end += 1
    block = lines[start + 1:end]
    key_indent = min(_indent(line) for line in block if _is_content(line))
    keys = [_key(line) for line in block if _is_content(line) and _indent(line) == key_indent]
    if any(key in ADDED for key in keys):
        raise ValueError("already migrated: hold inputs present")

    kept: list[str] = []
    skipping = False
    for line in block:
        if _is_content(line) and _indent(line) == key_indent:
            key = _key(line)
            skipping = key in REMOVED or key in REPLACED
            if key in REPLACED:
                kept += _render({key: room[key]}, key_indent)
        elif line.strip().startswith("#") and _indent(line) <= key_indent:
            skipping = False  # a comment at the keys' own indent belongs to the next input, not the skipped one
        if not skipping:
            kept.append(line)
    tail: list[str] = []
    while kept and not (_is_content(kept[-1]) or (kept[-1].strip() and _indent(kept[-1]) > base)):
        tail.insert(0, kept.pop())
    head = lines[:start + 1]
    _rename(head, paths[0], room)
    result = "".join(head + kept + render_holds(room, key_indent) + tail + lines[end:])

    try:
        automations = _find_automations(_load(result))
    except ValueError as err:
        raise ValueError(f"the migrated file is {err}") from err
    inputs = (automations[0]["use_blueprint"].get("input") or {}) if len(automations) == 1 else None
    if (
        inputs != expected
        or any(automations[0].get(key) != room[key] for key in RENAMED if key in room)
    ):
        raise ValueError("the migrated file does not read back as intended")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("src", type=pathlib.Path)
    parser.add_argument("dst", type=pathlib.Path)
    parser.add_argument("--rooms", type=pathlib.Path, default=ROOMS)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args(argv)
    rooms: dict[str, dict] = yaml.safe_load(args.rooms.read_text())
    results: list[tuple[dict, str, str]] = []
    failed = False
    for key, room in rooms.items():
        if args.only and key not in args.only:
            continue
        try:
            before = (args.src / room["file"]).read_text()
            results.append((room, before, migrate(before, room)))
        except (OSError, ValueError) as err:
            print(f"FAILED {key}: {err}", file=sys.stderr)
            failed = True
    if failed:
        return 1  # nothing is written unless every room succeeds
    for room, before, after in results:
        target = args.dst / room["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(after)
        shown = before if before.endswith("\n") else before + "\n"  # keep the diff readable
        sys.stdout.writelines(difflib.unified_diff(
            shown.splitlines(keepends=True), after.splitlines(keepends=True), f"a/{room['file']}", f"b/{room['file']}"
        ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

The custom loader is a `SafeLoader` subclass: only local tags such as `!secret`/`!include` become `None`, and `!!python/…` tags still raise, so this is not `yaml.unsafe_load`.

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/motion_lights/test_10_migration.py -q` → Expected: 26 passed. Run: `uv run pytest tests/motion_lights -q` → 84 passed. Run: `uv run ruff check .` → no findings.

- [ ] **Step 5: Commit**

```bash
git add scripts/migrate_motion_rooms.py tests/motion_lights/test_10_migration.py tests/motion_lights/rooms_live
git commit -m "feat(motion-detected-lights): script that migrates the room files, keeping their comments"
```

---

### Task 11: Mutation check, CI and README

**Files:**
- Create: `scripts/mutation_check_motion.py`
- Modify: `.github/workflows/test.yml`, `README.md`

**Interfaces:**
- Consumes: Appendix A (the anchors quote it) and the whole motion suite.

- [ ] **Step 1: Write the mutation check**

`scripts/mutation_check_motion.py`:

```python
#!/usr/bin/env python3
"""Mutation check for automation/motion_detected_lights.yaml (spec §7).

Each mutation is (name, anchor, replacement); anchor and replacement may also be tuples of the same length,
applied simultaneously (so two anchors can swap). Every anchor must occur exactly once in the blueprint. The
mutated blueprint is written to a temp copy of the repo and tests/motion_lights must go red. A suite run
that exceeds TIMEOUT counts as red: a mutation that makes the cycle spin may hang it.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "motion_detected_lights.yaml"
TIMEOUT = 300

Anchor = str | tuple[str, ...]

MUTATIONS: list[tuple[str, Anchor, Anchor]] = [
    ("dim lights without a brightness (drop the numeric-brightness filter)",
     " if s.attributes.brightness is defined and s.attributes.brightness is number %}",
     " if s.attributes.brightness is defined %}"),
    ("undo the dim on a light switched off by hand (drop the on-filter in the undo)",
     "for_each: \"{{ pre_dim_levels | list | select('is_state', 'on') | list }}\"",
     "for_each: \"{{ pre_dim_levels | list }}\""),
    ("hold without a limit (drop max_hold)",
     "{{ outcome == 'none' and now().timestamp() < hold_until }}",
     "{{ outcome == 'none' }}"),
    ("average lux readings that are not numbers",
     "| select('is_number') | map('float') | list }}",
     "| map('float') | list }}"),
    ("take synced_lights as given (drop the string normalisation)",
     "lights: \"{{ [lights_input] if lights_input is string else lights_input | list }}\"",
     "lights: \"{{ lights_input }}\""),
    ("never hold at full brightness",
     "if: \"{{ hold_before_dim | bool(true) }}\"",
     "if: \"{{ false }}\""),
    ("never hold dimmed",
     "if: \"{{ not (hold_before_dim | bool(true)) }}\"",
     "if: \"{{ false }}\""),
    ("swap the two hold positions",
     ("if: \"{{ hold_before_dim | bool(true) }}\"", "if: \"{{ not (hold_before_dim | bool(true)) }}\""),
     ("if: \"{{ not (hold_before_dim | bool(true)) }}\"", "if: \"{{ hold_before_dim | bool(true) }}\"")),
    ("restore the memory on motion before the dim",
     "        - alias: \"Pre-dim: motion?\"\n"
     "          if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"\n"
     "          then:\n"
     "            - variables:\n"
     "                outcome: motion\n",
     "        - alias: \"Pre-dim: motion?\"\n"
     "          if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"\n"
     "          then:\n"
     "            - variables:\n"
     "                outcome: motion\n"
     "            - action: scene.turn_on\n"
     "              target:\n"
     "                entity_id: \"{{ memory }}\"\n"),
    ("turn the lights on at entry when one is already on",
     "alias: \"Entry: dark room\"\n        if: \"{{ lights | select('is_state', 'on') | list | count == 0 }}\"",
     "alias: \"Entry: dark room\"\n        if: \"{{ true }}\""),
    ("drop the state check after the dimmed wait (D23)",
     "alias: \"Dimmed: motion?\"\n"
     "              if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "alias: \"Dimmed: motion?\"\n              if: \"{{ wait.trigger is not none }}\""),
    ("turn off every synced light at the end, not only those that are on",
     "          action: light.turn_off\n          target:\n            entity_id: \"{{ lights | select('is_state', 'on') | list }}\"",
     "          action: light.turn_off\n          target:\n            entity_id: \"{{ lights }}\""),
    ("keep going after a hand-off (drop step d)",
     "            - variables:\n                outcome: end\n        - condition: template",
     "            - variables:\n                outcome: none\n        - condition: template"),
    ("do not reset the outcome at the start of a pass (the cycle spins)",
     "        - variables:\n            outcome: none\n        - alias: \"a. wait until quiet\"",
     "        - alias: \"a. wait until quiet\""),
    ("let a failing light abort the run at entry",
     "            else:\n              - action: light.turn_on\n                target:\n"
     "                  entity_id: \"{{ lights }}\"\n                continue_on_error: true\n",
     "            else:\n              - action: light.turn_on\n                target:\n"
     "                  entity_id: \"{{ lights }}\"\n"),
    ("never restore the memory",
     "{{ saved | count > 0 and saved | reject('in', lights) | list | count == 0 }}",
     "{{ false }}"),
    ("restore a memory holding lights outside the room (drop D24)",
     " and saved | reject('in', lights) | list | count == 0 }}",
     " }}"),
    ("no start trigger",
     "  - trigger: homeassistant\n    event: start\n    id: start\n",
     ""),
    ("no reload trigger",
     "  - trigger: event\n    event_type: automation_reloaded\n    id: reloaded\n",
     ""),
    ("a hold ignores motion",
     "alias: \"Hold: motion?\"\n"
     "                    if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "alias: \"Hold: motion?\"\n                    if: \"{{ false }}\""),
    ("dim a very dim light to off",
     "{{ [1, (pre_dim_levels[repeat.item]",
     "{{ [0, (pre_dim_levels[repeat.item]"),
    ("stay dark in a darker room (lux comparison reversed)",
     "and (lux_values | sum / lux_values | count) > lux_threshold | float }}",
     "and (lux_values | sum / lux_values | count) < lux_threshold | float }}"),
    ("miss motion that starts while the dim is being sent (drop the dim motion check)",
     "        - alias: \"Dim: motion?\"\n          if: \"{{ sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "        - alias: \"Dim: motion?\"\n          if: \"{{ false }}\""),
    ("take trigger_sensors as given (drop the string normalisation)",
     "sensors: \"{{ [sensors_input] if sensors_input is string else sensors_input | list }}\"",
     "sensors: \"{{ sensors_input }}\""),
    ("restore a memory whose lights are all unavailable (drop the has_value guard)",
     "\n                 and saved | select('has_value') | list | count > 0 }}",
     " }}"),
    ("turn the fallback on without a brightness (a dimmer resumes its dimmed level)",
     "                data:\n                  brightness_pct: 100\n                continue_on_error: true\n    else:",
     "                continue_on_error: true\n    else:"),
]


def pairs_of(anchor: Anchor, replacement: Anchor) -> tuple[tuple[str, str], ...]:
    if isinstance(anchor, tuple) and isinstance(replacement, tuple):
        return tuple(zip(anchor, replacement, strict=True))
    assert isinstance(anchor, str) and isinstance(replacement, str)
    return ((anchor, replacement),)


def mutate(text: str, pairs: tuple[tuple[str, str], ...]) -> str:
    """Replace every anchor at once (through placeholders), so two anchors can trade places."""
    for i, (anchor, _) in enumerate(pairs):
        text = text.replace(anchor, f"\0{i}\0")
    for i, (_, replacement) in enumerate(pairs):
        text = text.replace(f"\0{i}\0", replacement)
    return text


def run_suite(repo_copy: pathlib.Path) -> str:
    try:
        rc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/motion_lights"],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        ).returncode
    except subprocess.TimeoutExpired:
        return "killed (timeout)"
    return "killed" if rc != 0 else "SURVIVED"


def main() -> int:
    original = BLUEPRINT.read_text()
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        target = copy / "automation" / "motion_detected_lights.yaml"
        if run_suite(copy) != "SURVIVED":
            print("the unmutated suite is not green; fix it before checking mutations")
            return 1
        for name, anchor, replacement in MUTATIONS:
            pairs = pairs_of(anchor, replacement)
            counts = [original.count(a) for a, _ in pairs]
            if any(count != 1 for count in counts):
                problems.append(f"ANCHOR   {name}: found {counts} times, expected once each (list drifted)")
                continue
            target.write_text(mutate(original, pairs))
            status = run_suite(copy)
            print(f"{status:17s} {name}")
            if status == "SURVIVED":
                problems.append(f"SURVIVED {name}")
        target.write_text(original)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(MUTATIONS)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run it**

Run: `uv run python scripts/mutation_check_motion.py` (about 15 minutes)
Expected: 22 lines starting with `killed`, then `all 22 mutations killed`. An `ANCHOR` line means the blueprint differs from Appendix A; a `SURVIVED` line means a test is missing. Either way, stop and report. The list includes the swap of the two hold positions that spec §7 asks for (added after the Task 11 review, ruling R5; two anchors are replaced at once through placeholders) as well as the two single-position disables.

- [ ] **Step 3: Add it to CI**

In `.github/workflows/test.yml`, add `timeout-minutes: 60` to the `test` job (below `runs-on: ubuntu-latest`), and after the existing mutation step add:

```yaml
      - run: uv run python scripts/mutation_check_motion.py
```

- [ ] **Step 4: Document the blueprint in the README**

In `README.md`, insert this section before `## Development`:

```markdown
## Motion detected lights (`automation/motion_detected_lights.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fmotion_detected_lights.yaml)

Switches a room's lights on with motion and off once the room has been quiet for the delay. Home Assistant 2025.4
or newer.

- **As last left.** When the dim starts, the lights that are on are saved; the next entry into a dark room restores
  them. Without a saved state (first use, after an HA restart or a scene reload) every light goes on at full
  brightness.
- **Dim, then off.** Two thirds of the delay at full brightness, the last third dimmed. Motion during the dim brings
  the lights back.
- **A light switched off by hand stays off** until the room has been empty; motion never switches it back on while
  the room is in use.
- **Holds.** The countdown waits while any hold condition is true (housekeeping, a shower, music), re-checked every
  30 s, never longer than the maximum hold. Coupling open rooms is a condition on the other room's motion sensor.
- **Never stuck.** One run per room; every loop waits for a real sensor event or a timer. Lights that are on when
  HA starts or the automations reload are switched off after the delay.

| Input | Default | Notes |
|---|---|---|
| Trigger sensors | required | motion, door; the room is in use while any is on |
| Lights | required | |
| Lux sensors / threshold | none / -1 | checked only when motion starts in a dark room; -1 = off |
| Dim to | 0.3 | fraction of each light's own brightness; 0 or 1 = no dim |
| Delay | 3 min | from quiet (and the end of any hold) to off |
| Hold while | none | conditions; any true = hold |
| Hold at full brightness | on | off = dim first, then hold dimmed |
| Maximum hold | 60 min | |

Upgrading from the 2023 version: `after_wait_actions` and `wait_actions_before_dim` are gone. Express each wait as a
hold condition (for example `input_boolean.housekeeping_mode` is `on`) and set *Hold at full brightness* to what
`wait_actions_before_dim` was.

Design and decisions: `docs/superpowers/specs/2026-09-25-motion-detected-lights-design.md`.
```

In the `## Other blueprints` section, remove `` `automation/motion_detected_lights.yaml`, `` from the list.

- [ ] **Step 5: Commit**

```bash
git add scripts/mutation_check_motion.py .github/workflows/test.yml README.md
git commit -m "chore(motion-detected-lights): mutation check, CI step, README section"
```

---

### Task 12: Verify the branch, including the home instance's HA version

**Files:** none changed.

- [ ] **Step 1: Full suite, lint and mutations on the pinned HA (2026.8.3)**

Run: `uv run pytest -q` → Expected: all pass (154 cabin + 84 motion).
Run: `uv run ruff check .` → Expected: no findings.
Run: `uv run python scripts/mutation_check_motion.py` → Expected: `all 22 mutations killed`.

- [ ] **Step 2: The motion suite on HA 2026.9.3 (the home instance's version), in a throwaway environment**

```bash
uv venv --python 3.14 /tmp/ha-2026.9.3-motion
uv pip install --python /tmp/ha-2026.9.3-motion/bin/python pytest-homeassistant-custom-component==0.13.366 pyyaml
/tmp/ha-2026.9.3-motion/bin/python -c "import homeassistant.const as c; print(c.__version__)"
/tmp/ha-2026.9.3-motion/bin/python -m pytest tests/motion_lights -q -p no:cacheprovider
```

Expected: `2026.9.3`, then 84 passed. Report the numbers. If anything fails on 2026.9.3 only, stop: that is a finding for the spec, not something to patch around. Remove `/tmp/ha-2026.9.3-motion` afterwards.

After this task: whole-branch review, one fix wave, a scoped re-review, then merge `master` **into** this branch and resolve there. The user merges the branch out. Tasks 13–14 start only after that.

---

### Task 12b: Final-review fix wave (rulings R6–R9)

**Files:**
- Modify: `automation/motion_detected_lights.yaml`, `tests/motion_lights/fakes.py`, `tests/motion_lights/test_01_entry.py`, `tests/motion_lights/test_03_undo_dim.py`, `tests/motion_lights/test_04_memory.py`, `tests/motion_lights/test_08_robustness.py`, `tests/motion_lights/test_10_migration.py`, `scripts/migrate_motion_rooms.py`, `scripts/mutation_check_motion.py`, `README.md`

The whole-branch review (2026-09-26) found five Important items; the controller ruled and validated the fixes in the scratch copy, and one implementer applied them as a single commit. The blueprint edits, in order (each block occurs exactly once at stage 8):

Edit 1 — replace this block (it occurs exactly once):

```yaml
              - action: light.turn_on
                target:
                  entity_id: "{{ lights }}"
                continue_on_error: true
    else:
```

with:

```yaml
              - action: light.turn_on
                target:
                  entity_id: "{{ lights }}"
                data:
                  brightness_pct: 100
                continue_on_error: true
    else:
```

Edit 2 — replace this block (it occurs exactly once):

```yaml
              {{ saved | count > 0 and saved | reject('in', lights) | list | count == 0 }}
```

with:

```yaml
              {{ saved | count > 0 and saved | reject('in', lights) | list | count == 0
                 and saved | select('has_value') | list | count > 0 }}
```

Edit 3 — replace this block (it occurs exactly once):

```yaml
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
                continue_on_error: true
        - alias: "g. hold dimmed"
```

with:

```yaml
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
                continue_on_error: true
        - alias: "Dim: motion?"
          if: "{{ sensors | select('is_state', 'on') | list | count > 0 }}"
          then:
            - variables:
                outcome: motion
        - alias: "g. hold dimmed"
```

What changed and why (spec D27–D29, §6):
- **I1 → D27.** A sensor already `on` right after the dim counts as motion, so the undo runs at once instead of after the dimmed wait. `test_d23_…` now asserts full brightness right after the dim; mutation "miss motion that starts while the dim is being sent".
- **I2 → D28.** The no-memory fallback carries `brightness_pct: 100`: real dimmers resume their last (dimmed) level on a plain turn-on. `FakeLights` now resumes its last level too, and `test_review_after_the_memory_is_lost_…` reloads scenes (which wipes `scene.create` scenes) and expects 255. Mutation "turn the fallback on without a brightness".
- **M2 → D29.** The memory is restored only if one of its lights `has_value`; `test_review_a_memory_whose_lights_are_all_unavailable_is_not_used`; mutation "restore a memory whose lights are all unavailable".
- **M1.** `test_t14_…` keeps the single string sensor on for 120 s; mutation "take trigger_sensors as given".
- **I5/M3 → §6.** `migrate()` parses the source too and requires the result's inputs to equal the source's minus the removed ones plus the room's values; `main()` writes nothing unless every room succeeds. Tests: the stray-comment refusal, an untouched input kept verbatim, no partial writes.
- **M6/I2 → README.** "after an HA restart or a scene reload … at full brightness"; "lights that are on when HA starts or the automations reload".

The final files are Appendix A and the test/script files as they stand on the branch after this commit. Run: `uv run pytest tests/motion_lights -q` → 89 passed; `uv run python scripts/mutation_check_motion.py` → `all 26 mutations killed`; `uv run ruff check .` → clean.

---

### Task 13: Deploy to the home instance (controller, after the user has merged)

**Files:** none in the repo. Uses `scripts/migrate_motion_rooms.py` and `tests/motion_lights/rooms.yaml`.

Rule: never half-complete. Every step before step 5 is read-only or local. If anything fails from step 5 on, run the rollback and stop.

- [ ] **Step 1: Preconditions**

The user has merged; the local checkout is on the merged `master`. The user has run `ssh -fN home-assistant.kgv14.dev`; `ssh -O check home-assistant.kgv14.dev` prints `Master running`.

- [ ] **Step 2: Fetch the live files (read-only)**

```bash
D=/tmp/motion-deploy-$(date +%Y%m%dT%H%M%S) && mkdir -p "$D/live" "$D/new"
echo blueprints/automation/motion_detected_lights.yaml > "$D/files.txt"
uv run python -c "import yaml; [print(r['file']) for r in yaml.safe_load(open('tests/motion_lights/rooms.yaml')).values()]" >> "$D/files.txt"
ssh home-assistant.kgv14.dev 'tar -C /var/snap/home-assistant-snap/current -cf - -T -' < "$D/files.txt" | tar -C "$D/live" -xf -
sha256sum "$D/live/blueprints/automation/motion_detected_lights.yaml"
```

Expected: sha256 `eba7dd04bfe38b40b359e87186ba842d9d17558bcf24b8b5d192eff9916e6ff2` (unchanged since the baseline). If not, stop and ask: someone edited the live blueprint.

- [ ] **Step 3: Migrate locally and review the diff**

```bash
uv run python scripts/migrate_motion_rooms.py "$D/live" "$D/new"
mkdir -p "$D/new/blueprints/automation" && cp automation/motion_detected_lights.yaml "$D/new/blueprints/automation/"
```

Before migrating, gate on the fixtures: for each room `cmp "$D/live/<file>" tests/motion_lights/rooms_live/<key>.yaml` must be silent (the live file is byte-identical to the 2026-09-26 copy); if any differs, stop and ask — it was edited since. The script writes nothing unless every room succeeds. Then `cmp "$D/new/<file>" tests/motion_lights/rooms_live/<key>.migrated.yaml` for each room must be silent too: what goes to the instance is exactly what the tests pin. Expected: exit 0 and seven diffs identical to `diff rooms_live/<key>.yaml rooms_live/<key>.migrated.yaml`. In every file `after_wait_actions`/`wait_actions_before_dim` are gone and `hold_before_dim`/`hold_conditions` added; the Inner living room file renamed to `dining_room_motion_active_lights` / "Dining room: Motion active lights" with the dining-room sensor and chandelier; the Living room without the piano light and holding on the dining-room sensor; the Kitchen with `…_counter_lights`/`…_stairway_lights`; the bathroom with `…_ceiling_lights` and the three holds. Comments *inside* the removed or replaced blocks go with them (the dining room's `#- binary_sensor.test_on_off_bool`, the «open» comment, the bathroom's "Wait for media_player…"); every other line stays. Show the diffs to the user.

- [ ] **Step 4: Ask for sudo**

Ask: "OK to use sudo on home-assistant.kgv14.dev to back up and replace these 8 files: …?" Wait for yes. Then check whether it needs a password: `ssh home-assistant.kgv14.dev 'sudo -n true && echo nopasswd || echo password'`. With `password`, the user runs the commands in steps 5 and 7 themselves with `ssh -t`.

- [ ] **Step 5: Upload, back up, install**

Write `$D/apply.sh`:

```bash
#!/bin/bash
# sudo bash /tmp/motion-apply.sh : back up the files in /tmp/motion-new.tar, then install them,
# keeping each file's owner and mode.
set -euo pipefail
C=/var/snap/home-assistant-snap/current
B=/home/ubuntu/motion-lights-backup-$(date +%Y%m%dT%H%M%S)
mkdir -p "$B"
tar -tf /tmp/motion-new.tar | grep -v '/$' > "$B/files.txt"
tar -C "$C" -cpf "$B/before.tar" -T "$B/files.txt"
while IFS= read -r f; do stat -c '%U:%G %a %n' "$C/$f"; done < "$B/files.txt" > "$B/owners.txt"
echo "backup: $B/before.tar  (owners in $B/owners.txt)"
echo "rollback: sudo tar -C $C -xpf $B/before.tar"
tar -C "$C" -xf /tmp/motion-new.tar --no-same-owner --no-same-permissions
while read -r owner mode path; do chown "$owner" "$path"; chmod "$mode" "$path"; done < "$B/owners.txt"
sha256sum "$C/blueprints/automation/motion_detected_lights.yaml"
```

Then:

```bash
find "$D/new" -type f -printf '%P\n' > "$D/new-files.txt"   # files only: extracting never touches a directory
tar -C "$D/new" -cf "$D/new.tar" -T "$D/new-files.txt"
scp "$D/new.tar" home-assistant.kgv14.dev:/tmp/motion-new.tar
scp "$D/apply.sh" home-assistant.kgv14.dev:/tmp/motion-apply.sh
ssh -t home-assistant.kgv14.dev sudo bash /tmp/motion-apply.sh
sha256sum automation/motion_detected_lights.yaml
```

Expected: the two sha256 sums match, and the script prints the backup and rollback lines before it extracts; keep them. From here on, on any failure: run the printed rollback command on the host, the user reloads automations, stop and report.

- [ ] **Step 6: Check the config**

Run `ssh home-assistant.kgv14.dev 'snap info home-assistant-snap | sed -n "/^commands:/,/^[a-z]/p"'`. If it lists `home-assistant-snap.hass`: `ssh home-assistant.kgv14.dev 'sudo home-assistant-snap.hass --script check_config --config /var/snap/home-assistant-snap/current'`. Otherwise the user presses **Developer tools → YAML → Check configuration**. On an error: rollback, stop, report.

- [ ] **Step 7: Reload and confirm**

The user presses **Developer tools → YAML → Automations** (reload). Then:

```bash
ssh home-assistant.kgv14.dev 'tail -n 400 /var/snap/home-assistant-snap/current/home-assistant.log | grep -i -E "motion_detected_lights|motion_active_lights|blueprint" || echo "no blueprint messages"'
```

Expected: no errors about the blueprint or the seven automations. Six of them are still `off`; the renamed **Dining room** automation is a new entity with no saved state, so HA starts it **enabled** (final review I3) — the user switches `automation.dining_room_motion_active_lights` off at once (or does the reload while the dining room is empty and switches it off in the same minute), then deletes the orphaned registry entry `automation.inner_living_room_motion_active_lights` (Settings → Entities, it shows as unavailable/restored). Check the config for references to the old id: `ssh home-assistant.kgv14.dev 'grep -rn inner_living_room_motion_active_lights /var/snap/home-assistant-snap/current/setup /var/snap/home-assistant-snap/current/ui-lovelace.yaml 2>/dev/null'` (the migrated living-room file no longer has one; `setup/tests/test_automations.yaml` refers to the old chandelier entity and is the user's to clean up). Report exactly what was checked.

---

### Task 14: Acceptance on the device (controller, with the user)

**Files:** Create `docs/superpowers/acceptance/<acceptance date>-motion-detected-lights-home.md` (commit on a branch; the user merges).

- [ ] **Step 1: Set up the test room**

The user picks the room (Hallway suggested: one light, housekeeping hold). With the user's yes, set its `delay` to `1` and add `max_hold: 2` in its file (keep a copy of the line changed), reload, and the user switches that automation **on**. Before any HA restart (A7) ask again.

- [ ] **Step 2: Run A1–A9 (spec §8 step 6) and read the timestamps**

Read-only, from the recorder (root-owned, so with the sudo already granted):

```bash
ssh home-assistant.kgv14.dev 'sudo python3 - <<"EOF"
import sqlite3, datetime
db = sqlite3.connect("file:/var/snap/home-assistant-snap/current/home-assistant_v2.db?mode=ro", uri=True)
ids = ("light.hallway_ceiling_light", "binary_sensor.hallway_motion_sensor_motion_detection",
       "binary_sensor.hallway_stairway_motion_sensor_motion_detection", "input_boolean.housekeeping_mode")
since = datetime.datetime.now().timestamp() - 3 * 3600
rows = db.execute(
    "SELECT sm.entity_id, s.state, s.last_updated_ts, sa.shared_attrs FROM states s "
    "JOIN states_meta sm ON s.metadata_id = sm.metadata_id "
    "LEFT JOIN state_attributes sa ON s.attributes_id = sa.attributes_id "
    "WHERE sm.entity_id IN (?, ?, ?, ?) AND s.last_updated_ts > ? ORDER BY s.last_updated_ts", (*ids, since))
for entity_id, state, ts, attrs in rows:
    brightness = attrs and __import__("json").loads(attrs).get("brightness")
    print(datetime.datetime.fromtimestamp(ts).isoformat(timespec="seconds"), entity_id, state, brightness)
EOF'
```

For each of A1–A9 write the expected and the measured time (or brightness) into the report. V4: note the state the bathroom speaker reports while playing. Two more, from the final review: A10 restart HA (or save a scene in the UI, which reloads scenes) with the lights off, then walk in — the lights must come on at full brightness, not at the dimmed level (D28); A11 in the Kitchen (three lights, `delay` 15) wave during the dim — the lights must come back within seconds, not after five minutes (D27).

- [ ] **Step 3: Restore and hand over**

Put `delay`/`max_hold` back as they were, reload, confirm in the file. The user decides which rooms to switch on. Commit the report; anything not measured is reported as not verified.

---

## Appendix A: the finished blueprint

`automation/motion_detected_lights.yaml` after Task 8:

```yaml
blueprint:
  domain: automation
  name: Motion detected lights
  description: >-
    Switches a room's lights on with motion and off once the room has been quiet for the delay.
    The lights come back as they were last left, dim before they go off (motion during the dim
    brings them back), and can be held while conditions are true (housekeeping, a shower, music),
    never longer than the maximum hold. A light switched off by hand stays off until the room has
    been empty.
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/automation/motion_detected_lights.yaml
  homeassistant:
    min_version: "2025.4.0"
  input:
    trigger_sensors:
      name: Trigger sensors
      description: >-
        Binary sensors that switch the lights on (motion, a door). The room is in use while any of
        them is on.
      selector:
        entity:
          domain: binary_sensor
          multiple: true
    synced_lights:
      name: Lights
      description: The room's lights.
      selector:
        entity:
          domain: light
          multiple: true
    illuminance_sensors:
      name: Lux sensors
      description: >-
        Optional. Readings that are not numbers are ignored; the average of the others is compared
        with the lux threshold.
      default: []
      selector:
        entity:
          domain: sensor
          device_class: illuminance
          multiple: true
    illuminance_threshold:
      name: Lux threshold
      description: >-
        When motion starts in a dark room and the average lux is above this, the lights stay off.
        -1 switches the lux check off.
      default: -1
      selector:
        number:
          min: -1
          max: 100
          step: 0.1
    dim_percentage:
      name: Dim to
      description: >-
        Before switching off, each light that is on is dimmed to this fraction of its own
        brightness. 0 or 1 skips the dim.
      default: 0.3
      selector:
        number:
          min: 0
          max: 1
          step: 0.01
    delay:
      name: Delay
      description: >-
        Minutes from the room falling quiet (and any hold ending) until the lights are off. The
        last third is dimmed.
      default: 3
      selector:
        number:
          min: 0
          max: 300
          unit_of_measurement: min
    hold_conditions:
      name: Hold while
      description: >-
        The countdown waits while any of these conditions is true, re-checked every 30 s, for at
        most the maximum hold. Motion ends a hold at once.
      default: []
      selector:
        condition: {}
    hold_before_dim:
      name: Hold at full brightness
      description: On = hold before the dim. Off = dim first, then hold dimmed.
      default: true
      selector:
        boolean: {}
    max_hold:
      name: Maximum hold
      description: A hold always ends after this many minutes.
      default: 60
      selector:
        number:
          min: 1
          max: 720
          unit_of_measurement: min

mode: single
max_exceeded: silent

triggers:
  - trigger: state
    entity_id: !input trigger_sensors
    to: "on"
    id: motion
  - trigger: homeassistant
    event: start
    id: start
  - trigger: event
    event_type: automation_reloaded
    id: reloaded

variables:
  sensors_input: !input trigger_sensors
  lights_input: !input synced_lights
  lux_input: !input illuminance_sensors
  sensors: "{{ [sensors_input] if sensors_input is string else sensors_input | list }}"
  lights: "{{ [lights_input] if lights_input is string else lights_input | list }}"
  lux_sensors: "{{ [lux_input] if lux_input is string else lux_input | list }}"
  lux_threshold: !input illuminance_threshold
  dim_percentage: !input dim_percentage
  delay_minutes: !input delay
  hold_before_dim: !input hold_before_dim
  max_hold_minutes: !input max_hold
  pre_dim_seconds: "{{ (delay_minutes | float(0) * 40) | round(0) | int }}"
  dimmed_seconds: "{{ (delay_minutes | float(0) * 60) | round(0) | int - pre_dim_seconds }}"
  memory_id: "motion_lights_{{ this.entity_id.split('.')[1] }}"
  memory: "scene.{{ memory_id }}"
  outcome: none

actions:
  - alias: "Entry"
    if: "{{ trigger.id == 'motion' }}"
    then:
      - alias: "Entry: dark room"
        if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
        then:
          - variables:
              lux_values: >-
                {{ expand(lux_sensors) | map(attribute='state') | select('is_number') | map('float') | list }}
          - alias: "Entry: bright enough"
            if: >-
              {{ lux_threshold | float(-1) != -1 and lux_values | count > 0
                 and (lux_values | sum / lux_values | count) > lux_threshold | float }}
            then:
              - stop: "Bright enough"
          - alias: "Entry: restore memory or all on"
            if: >-
              {% set saved = state_attr(memory, 'entity_id') | default([], true) %}
              {{ saved | count > 0 and saved | reject('in', lights) | list | count == 0
                 and saved | select('has_value') | list | count > 0 }}
            then:
              - action: scene.turn_on
                target:
                  entity_id: "{{ memory }}"
                continue_on_error: true
            else:
              - action: light.turn_on
                target:
                  entity_id: "{{ lights }}"
                data:
                  brightness_pct: 100
                continue_on_error: true
    else:
      - alias: "Recovery: no light on"
        if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
        then:
          - stop: "No light on"

  - alias: "Cycle"
    repeat:
      sequence:
        - variables:
            outcome: none
        - alias: "a. wait until quiet"
          wait_template: "{{ sensors | select('is_state', 'on') | list | count == 0 }}"
        - alias: "b. hold at full brightness"
          if: "{{ hold_before_dim | bool(true) }}"
          then: &hold
            - variables:
                hold_until: "{{ now().timestamp() + max_hold_minutes | float(60) * 60 }}"
            - alias: "Hold"
              repeat:
                while:
                  - alias: "Hold: no motion, not capped"
                    condition: template
                    value_template: "{{ outcome == 'none' and now().timestamp() < hold_until }}"
                  - alias: "Hold: any hold condition"
                    condition: or
                    conditions: !input hold_conditions
                sequence:
                  - wait_for_trigger:
                      - trigger: state
                        entity_id: !input trigger_sensors
                        to: "on"
                    timeout: 30
                  - alias: "Hold: motion?"
                    if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
                    then:
                      - variables:
                          outcome: motion
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "c. pre-dim wait"
          wait_for_trigger:
            - trigger: state
              entity_id: !input trigger_sensors
              to: "on"
          timeout: "{{ pre_dim_seconds }}"
        - alias: "Pre-dim: motion?"
          if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
          then:
            - variables:
                outcome: motion
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "d. switched off by hand"
          if: "{{ lights | select('is_state', 'on') | list | count == 0 }}"
          then:
            - variables:
                outcome: end
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "e. snapshot the memory"
          action: scene.create
          data:
            scene_id: "{{ memory_id }}"
            snapshot_entities: "{{ lights | select('is_state', 'on') | list }}"
        - alias: "Remember the brightness the dim changes"
          variables:
            pre_dim_levels: >-
              {% set ns = namespace(levels={}) %}
              {% if 0 < dim_percentage | float(0) < 1 %}
                {% for s in expand(lights) if s.attributes.brightness is defined and s.attributes.brightness is number %}
                  {% set ns.levels = dict(ns.levels, **{s.entity_id: s.attributes.brightness}) %}
                {% endfor %}
              {% endif %}
              {{ ns.levels }}
        - alias: "f. dim"
          repeat:
            for_each: "{{ pre_dim_levels | list }}"
            sequence:
              - action: light.turn_on
                target:
                  entity_id: "{{ repeat.item }}"
                data:
                  brightness: "{{ [1, (pre_dim_levels[repeat.item] * dim_percentage | float) | round(0) | int] | max }}"
                continue_on_error: true
        - alias: "Dim: motion?"
          if: "{{ sensors | select('is_state', 'on') | list | count > 0 }}"
          then:
            - variables:
                outcome: motion
        - alias: "g. hold dimmed"
          if: "{{ not (hold_before_dim | bool(true)) }}"
          then: *hold
        - alias: "h. dimmed wait"
          if: "{{ outcome == 'none' }}"
          then:
            - wait_for_trigger:
                - trigger: state
                  entity_id: !input trigger_sensors
                  to: "on"
              timeout: "{{ dimmed_seconds }}"
            - alias: "Dimmed: motion?"
              if: "{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}"
              then:
                - variables:
                    outcome: motion
        - alias: "Undo the dim"
          if: "{{ outcome == 'motion' }}"
          then:
            - repeat:
                for_each: "{{ pre_dim_levels | list | select('is_state', 'on') | list }}"
                sequence:
                  - action: light.turn_on
                    target:
                      entity_id: "{{ repeat.item }}"
                    data:
                      brightness: "{{ pre_dim_levels[repeat.item] }}"
                    continue_on_error: true
        - condition: template
          value_template: "{{ outcome == 'none' }}"
        - alias: "i. off"
          action: light.turn_off
          target:
            entity_id: "{{ lights | select('is_state', 'on') | list }}"
          continue_on_error: true
        - variables:
            outcome: end
      until:
        - condition: template
          value_template: "{{ outcome == 'end' }}"
```
