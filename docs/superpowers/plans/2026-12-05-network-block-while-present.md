# Block network devices while others are present — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new automation blueprint, `automation/network_block_while_present.yaml`, that turns UniFi client block
switches off (blocked) while any chosen person or on/off sensor is present and on (allowed) once nobody has been
present for the release delay, with tests on a real HA core, a mutation script, a README section, and the Hytta
deploy and acceptance.

**Architecture:** One `mode: restart` automation. Top-level `variables` compute a `decision` (`allow`, `block`,
`hold`, `release`) from the current states (spec §5.1) and, for `release`, the seconds still to wait, counted from
the presence entities' latest `last_changed`. The actions wait that long (any trigger meanwhile restarts the run,
which evaluates afresh) and then drive only the switches that are in the wrong state, one by one with
`continue_on_error`. Triggers: presence and owner state changes and `in_zones` changes, the switches themselves,
start, reload, every 15 minutes.

**Tech Stack:** Home Assistant blueprint YAML and Jinja; pytest with `pytest-homeassistant-custom-component`
0.13.375 (HA 2026.10.4, the repo pin on `master`); `uv`.

**Spec:** `docs/superpowers/specs/2026-12-05-network-block-while-present-design.md` (approved by Joachim at
`ce23f84`). Read it before Task 1; the decisions D1–D14, the tests T1–T18 and the limits L1–L8 are its numbers.

**How this plan was made:** every file below was written and run during planning (2026-12-05) in an untracked copy
in this worktree, against HA 2026.10.4 and once against 2026.11.1; each task's red and green outputs below are the
ones observed when the blueprint was staged as that task leaves it. The mutation script killed all its mutants
there. The build re-runs every step; it does not trust these outputs.

## Global Constraints

- Blueprint `homeassistant: min_version: "2025.4.0"` (as the repo's other blueprints).
- UniFi's block switch is **on = allowed, off = blocked**: block with `switch.turn_off`, allow with `switch.turn_on` (spec D6).
- The blueprint holds no entity ids, names or zones (spec G4). Hytta's values appear only in the deploy task.
- The repo is **public**: no family background, no IP addresses, MAC-free names in tests, no user ids or tokens in any
  committed file. The deploy task's Hytta entity ids are the only real ids, as in the spec.
- Tests use the house harness lessons: the automation fixture is a yield fixture that turns the automation off at
  teardown; a `hass_config_dir` override installs the blueprint; the fake switch schedules no timers; frozen-clock
  tests advance time with `clock()` and never call `hass.async_block_till_done()` while a run waits; log checks look
  only for `"Unexpected error"` (HA logs `Error executing script` at ERROR even when `continue_on_error` swallows it).
- Heavy runs (the whole repo suite, the mutation script) only under `flock -w 3600 /tmp/claude-1000/chim-suites.lock <command>`.
- Nothing on Hytta changes before Task 7, and Task 7 waits for **Joachim's own explicit go** to the session doing it.
  **If Joachim or Lukas is on the site, the deploy blocks the doorbell at once** (the reload runs the automation).

## Rulings this plan makes (for the reviewer)

- **R1 — an unknown owner with nobody present releases.** Spec §5.1 rule 4 says "anyone unknown → leave"; D4 is his
  rule for the people who count as present, and D8 (his Q4) covers an unknown owner *while someone else is present*.
  With nobody present the privacy reason is gone and A1 (never block an empty site) applies, so the plan reads rule 4
  as "any **presence** entity unknown" and an unknown owner never holds. Pinned by
  `test_t10_an_unknown_owner_with_nobody_present_releases`. If the reviewer reads rule 4 as including owners, add
  `ns.unknown` for owners and flip that test to "no call".
- **R2 — "evaluates again" after the release wait is the restart.** Every input of the decision is a trigger, and
  `mode: restart` re-evaluates on each of them; an explicit second evaluation after the wait was written during
  planning and turned out to be an equivalent mutant (no test, and no input, can tell it apart), so it is not in the
  blueprint. Spec §5.2 and D12 hold as written.
- **R3 — one run per change.** A person's arrival changes its state *and* `in_zones`, which fires both triggers;
  the second restarted the first mid-way (found in planning: a rejected switch was called twice). A condition lets an
  `in_zones` trigger through only when the state did not change (the zone-only exit of spec L8). Mutant-checked.
- **R4 — a rejected switch is retried once per restart chain.** With two switches, the other one's change restarts
  the run (spec §5.2), which calls the rejected switch once more; it keeps its state, so nothing loops. T14 pins the
  exact call list.
- **R5 — the build branch carries `master`.** The repo pin (HA 2026.10.4, `8a572b6`) is on local `master`, which is
  42 commits ahead of `origin/master`; `spec/w12-network-block` was cut from `origin/master` (pin 0.13.357 =
  HA 2026.8.3). Task 0 merges local `master` into the branch, so pushing the branch afterwards publishes those
  42 commits on it. The controller decides whether to push the merged branch or to push `master` first.

## Review Focus

Inputs the spec implies but its T-list does not exercise; each has its test in the owning task.

1. A router tracker (UniFi, `source_type: router`) at `home` has no `in_zones` attribute: it must count as present (Task 1, `test_rf1_…`).
2. A presence entity that does not exist (renamed, removed) must behave as unknown: no call, no template error (Task 3, `test_rf2_…`).
3. UniFi can finish loading after HA's start, so the switch has no state when the start trigger runs: it must be driven when it appears (Task 4, `test_rf3_…`).
4. An `in_zones` attribute that is `None` must count as no zone, without an error (Task 1, `test_rf4_…`).
5. An empty zone list must leave only `home` and `on` counting, not every zone (Task 1, `test_rf5_…`).

## Files

| File | Responsibility | Task |
|---|---|---|
| `automation/network_block_while_present.yaml` | the blueprint | 1 (created), 2–4 (extended) |
| `tests/network_block/__init__.py` | package marker (relative imports) | 1 |
| `tests/network_block/fakes.py` | `FakeBlockSwitches`: UniFi polarity, call log, rejected requests | 1 |
| `tests/network_block/conftest.py` | config dir with the blueprint, `switches`, `clock`, `network` fixtures, presence helpers | 1 |
| `tests/network_block/test_00_harness.py` | the fake and the fixture themselves | 1 |
| `tests/network_block/test_01_presence.py` | who counts as present; T1–T4, T16, T17, RF1, RF4, RF5 | 1 |
| `tests/network_block/test_02_release.py` | the release delay; T5, T6 | 2 |
| `tests/network_block/test_03_unknown_and_owner.py` | unknown states and the owner; T6 (owner), T7–T10, T17 (owner), RF2 | 3 |
| `tests/network_block/test_04_rechecks.py` | switch, quarter-hour, start, reload, several switches, errors; T11–T15, T18, RF3 | 4 |
| `scripts/mutation_check_network_block.py` | 33 mutants, each against the tests that must kill it | 5 |
| `README.md` | a section for the blueprint; the mutation script under Development | 5 |

---

### Task 0: Branch base and environment

**Files:** none changed by hand (a merge commit).

- [ ] **Step 1: Merge local `master` into the branch (R5)**

```bash
cd /home/joachimmgg/Development/jmgiaever/home-assistant-blueprints/.worktrees/w12-network-block
git status --short                         # expected: nothing
git merge --no-edit master
grep pytest-homeassistant pyproject.toml   # expected: "pytest-homeassistant-custom-component==0.13.375",
```

Expected: the merge completes without conflicts (the branch adds only the spec and this plan).

- [ ] **Step 2: Sync the environment and confirm the pin**

```bash
uv sync --group dev
uv run python -c "import homeassistant.const as c; print(c.__version__)"
```

Expected: `2026.10.4`.

- [ ] **Step 3: The existing suite is green before anything is added**

```bash
flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q -p no:cacheprovider
```

Expected: all pass (record the count in the task report; this plan adds 39).

---

### Task 1: Harness, the blueprint's core: present → block, otherwise allow

**Files:**
- Create: `tests/network_block/__init__.py` (empty), `tests/network_block/fakes.py`, `tests/network_block/conftest.py`,
  `tests/network_block/test_00_harness.py`, `tests/network_block/test_01_presence.py`
- Create: `automation/network_block_while_present.yaml`

**Interfaces:**
- Produces (used by every later task): `FakeBlockSwitches(hass)` with `.add(entity_id, allowed=True)`,
  `.set(entity_id, state)`, `.state(entity_id) -> str`, `.calls: list[tuple[str, str]]` (`("turn_off", entity_id)`),
  `.reset_calls()`, `.failing: set[str]`; fixtures `switches`, `clock` (async `clock(seconds, step=1)`), `network`
  (async `network(boot=False, **inputs)`); helpers `settle()`, `home(hass, e)`, `at(hass, e, zone_name, in_zones)`,
  `away(hass, e)`, `set_state(hass, e, state, attributes=None)`; constants `DOORBELL`, `CAMERA`, `JOACHIM`, `LUKAS`,
  `GUEST`, `OCCUPIED`, `OWNER`, `AUTOMATION`, `START` (`2026-12-05T12:01:00+00:00`; the first quarter-hour tick is
  12:15:00).
- Produces: the blueprint's input names `block_switches`, `presence_entities`, `presence_zones`, `owner_entities`,
  `release_delay`, all declared in this task; variables `switches`, `presence`, `owners`, `zones`, `decision`.

- [ ] **Step 1: Write the fake, the fixtures and the tests**

`tests/network_block/__init__.py` is empty.

`tests/network_block/fakes.py`:

```python
"""Fake UniFi client block switches: services mirror into entity states with UniFi's polarity."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError


class FakeBlockSwitches:
    """Registers switch.turn_on / switch.turn_off like UniFi's block_client switch.

    On = the client is allowed, off = blocked (components/unifi/switch.py: is_on_fn = not client.blocked).
    Every call is recorded once per entity, in order. A switch in `failing` raises HomeAssistantError, as
    UniFi does when the controller rejects the request (action_request_failed), and keeps its state.
    It schedules no timers, so nothing lingers after a test.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[tuple[str, str]] = []
        self.failing: set[str] = set()
        hass.services.async_register("switch", "turn_on", self._turn_on)
        hass.services.async_register("switch", "turn_off", self._turn_off)

    # ---- the network ----
    def add(self, entity_id: str, allowed: bool = True) -> None:
        self.set(entity_id, "on" if allowed else "off")

    def set(self, entity_id: str, state: str) -> None:
        """Change a switch without a service call: the UniFi app, the controller, a lost connection."""
        self.hass.states.async_set(entity_id, state, {"device_class": "switch"})

    # ---- assertions ----
    def state(self, entity_id: str) -> str:
        return self.hass.states.get(entity_id).state

    def reset_calls(self) -> None:
        self.calls.clear()

    # ---- services ----
    def _apply(self, service: str, call: ServiceCall, state: str) -> None:
        ids = call.data["entity_id"]
        for entity_id in [ids] if isinstance(ids, str) else ids:
            self.calls.append((service, entity_id))
            if entity_id in self.failing:
                raise HomeAssistantError(f"fake controller rejected {service} for {entity_id}")
            self.set(entity_id, state)

    async def _turn_on(self, call: ServiceCall) -> None:
        self._apply("turn_on", call, "on")

    async def _turn_off(self, call: ServiceCall) -> None:
        self._apply("turn_off", call, "off")
```

`tests/network_block/conftest.py`:

```python
"""Network-block suite: a real HA core with this blueprint installed, fake UniFi block switches, fake time.

Overrides the root conftest's `hass_config_dir` (which installs the cabin blueprint) and `clock`.
"""

from __future__ import annotations

import asyncio
import pathlib
import shutil
from datetime import timedelta

import pytest
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .fakes import FakeBlockSwitches

REPO = pathlib.Path(__file__).resolve().parents[2]
BLUEPRINT = REPO / "automation" / "network_block_while_present.yaml"
BLUEPRINT_PATH = "jmgiaever/network_block_while_present.yaml"

DOORBELL = "switch.doorbell_blocked"
CAMERA = "switch.camera_blocked"
JOACHIM = "person.joachim"
LUKAS = "person.lukas"
GUEST = "input_boolean.guest_here"
OCCUPIED = "binary_sensor.cabin_occupied"
OWNER = "person.owner"
ALIAS = "Hytta block doorbell"
AUTOMATION = "automation.hytta_block_doorbell"
START = "2026-12-05T12:01:00+00:00"      # a quarter-hour tick (time_pattern /15) falls at 12:15:00

DEFAULT_INPUTS: dict = {"block_switches": [DOORBELL], "presence_entities": [JOACHIM, LUKAS]}


async def settle() -> None:
    """Let HA process what is pending (state changes, service calls) without moving time."""
    for _ in range(50):
        await asyncio.sleep(0)


async def home(hass: HomeAssistant, entity_id: str) -> None:
    """At home: the state HA gives a person in the home zone itself."""
    hass.states.async_set(entity_id, "home", {"in_zones": ["zone.home"]})
    await settle()


async def at(hass: HomeAssistant, entity_id: str, zone_name: str, in_zones: list[str]) -> None:
    """In a named zone: HA reports the smallest zone and lists every zone holding the position."""
    hass.states.async_set(entity_id, zone_name, {"in_zones": in_zones})
    await settle()


async def away(hass: HomeAssistant, entity_id: str) -> None:
    hass.states.async_set(entity_id, "not_home", {"in_zones": []})
    await settle()


async def set_state(hass: HomeAssistant, entity_id: str, state: str, attributes: dict | None = None) -> None:
    hass.states.async_set(entity_id, state, attributes)
    await settle()


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Temp HA config dir with this blueprint installed where HA looks for it."""
    dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "automation" / "jmgiaever"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, dest / "network_block_while_present.yaml")
    return hass_tmp_config_dir


@pytest.fixture
def switches(hass: HomeAssistant) -> FakeBlockSwitches:
    return FakeBlockSwitches(hass)


@pytest.fixture
def clock(hass: HomeAssistant, freezer):
    """Fake time from START, advanced step by step, firing HA timers (delays, time patterns) on the way.

    Never call hass.async_block_till_done() while a run waits on its release delay: it would wait for a
    timer that only the next tick fires.
    """
    freezer.move_to(START)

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
async def network(hass: HomeAssistant, switches: FakeBlockSwitches, clock):
    """Set up one blueprint automation; turn it off again at teardown (no lingering run or timer).

    network(**inputs): automation "Hytta block doorbell" with DEFAULT_INPUTS | inputs.
    network(boot=True, ...): set up before HA starts, so the `homeassistant: start` trigger fires.
    Give the switches and the presence states before calling it; the calls made while setting up are
    kept in switches.calls.
    """
    created: list[str] = []

    async def _setup(*, boot: bool = False, **inputs) -> None:
        config = {"id": "hytta_block_doorbell", "alias": ALIAS,
                  "use_blueprint": {"path": BLUEPRINT_PATH, "input": DEFAULT_INPUTS | inputs}}
        if boot:
            hass.set_state(CoreState.not_running)
        assert await async_setup_component(hass, "automation", {"automation": [config]})
        if boot:
            await hass.async_start()  # automations enable on 'started'; the start trigger fires then
        else:
            await hass.async_block_till_done()
        await settle()
        assert hass.states.get(AUTOMATION).state == "on", hass.states.get(AUTOMATION)
        created.append(AUTOMATION)

    yield _setup

    for entity_id in created:
        await hass.services.async_call("automation", "turn_off", {"entity_id": entity_id}, blocking=True)
```

`tests/network_block/test_00_harness.py`:

```python
"""Harness self-checks: the fake block switches behave like UniFi's, and the blueprint loads in restart mode."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import AUTOMATION, CAMERA, DOORBELL
from .fakes import FakeBlockSwitches


async def test_fake_switch_mirrors_calls_with_unifi_polarity(hass: HomeAssistant, switches: FakeBlockSwitches) -> None:
    switches.add(DOORBELL)                       # allowed
    switches.add(CAMERA, allowed=False)          # blocked
    await hass.services.async_call("switch", "turn_off", {"entity_id": DOORBELL}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": [CAMERA]}, blocking=True)
    assert switches.state(DOORBELL) == "off" and switches.state(CAMERA) == "on"
    assert switches.calls == [("turn_off", DOORBELL), ("turn_on", CAMERA)]


async def test_fake_switch_raises_like_a_rejected_request(hass: HomeAssistant, switches: FakeBlockSwitches) -> None:
    switches.add(DOORBELL)
    switches.failing.add(DOORBELL)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_off", {"entity_id": DOORBELL}, blocking=True)
    assert switches.state(DOORBELL) == "on"
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_blueprint_loads_in_restart_mode(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await network()
    assert hass.states.get(AUTOMATION).attributes["mode"] == "restart"
    assert switches.calls == []
```

`tests/network_block/test_01_presence.py`:

```python
"""Who counts as present, and the block itself (spec §5.1 rule 3; T1–T4, T16, T17)."""

from homeassistant.core import HomeAssistant

from .conftest import CAMERA, DOORBELL, GUEST, JOACHIM, LUKAS, OCCUPIED, at, away, home, set_state
from .fakes import FakeBlockSwitches


async def test_t1_someone_home_blocks_by_turning_the_switch_off(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", DOORBELL)]
    assert switches.state(DOORBELL) == "off"


async def test_t2_a_building_zone_inside_the_home_zone_counts(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await at(hass, LUKAS, "Hovedhytta", ["zone.hovedhytta", "zone.home"])
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t3_a_zone_not_chosen_does_not_count(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(release_delay=0)
    await at(hass, LUKAS, "Work", ["zone.work"])
    assert switches.calls == []
    assert switches.state(DOORBELL) == "on"


async def test_t3_a_chosen_zone_other_than_home_counts(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(presence_zones=["zone.work"])
    await at(hass, LUKAS, "Work", ["zone.work"])
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t3_an_in_zones_change_alone_is_seen(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    """A zone straddling another (spec L8): the state stays 'Work', only in_zones gains the chosen zone."""
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await at(hass, LUKAS, "Work", ["zone.work"])
    await network(presence_zones=["zone.site"])
    await at(hass, LUKAS, "Work", ["zone.work", "zone.site"])
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t4_on_off_sensors_count_while_on(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await set_state(hass, GUEST, "off")
    await set_state(hass, OCCUPIED, "off")
    await network(presence_entities=[GUEST, OCCUPIED], release_delay=0)
    await set_state(hass, OCCUPIED, "on")
    assert switches.calls == [("turn_off", DOORBELL)]
    await set_state(hass, OCCUPIED, "off")
    assert switches.calls == [("turn_off", DOORBELL), ("turn_on", DOORBELL)]
    await set_state(hass, GUEST, "on")
    assert switches.calls[-1] == ("turn_off", DOORBELL)


async def test_t16_the_quarter_hour_check_in_the_wanted_state_makes_no_call(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await home(hass, JOACHIM)
    switches.reset_calls()
    await clock(3600, step=60)         # four quarter-hour checks with the switch already off
    assert switches.calls == []
    assert switches.state(DOORBELL) == "off"


async def test_t17_single_entities_given_as_strings(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    switches.add(CAMERA)
    await away(hass, JOACHIM)
    await network(block_switches=DOORBELL, presence_entities=JOACHIM, presence_zones="zone.home")
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", DOORBELL)]
    assert switches.state(CAMERA) == "on"


async def test_t16_the_quarter_hour_check_while_allowed_makes_no_call(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await clock(3600, step=60)         # nobody present, the switch already on
    assert switches.calls == []


async def test_t17_a_single_zone_given_as_a_string_is_not_matched_as_text(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    """'zone.home' is part of the text 'zone.home_2'; only the zone itself may count."""
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(presence_zones="zone.home_2", release_delay=0)
    await at(hass, LUKAS, "Elsewhere", ["zone.home"])
    assert switches.calls == []
    await at(hass, LUKAS, "Annex", ["zone.home_2"])
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_rf1_a_router_tracker_at_home_without_in_zones_counts(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await set_state(hass, "device_tracker.phone", "not_home", {"source_type": "router"})
    await network(presence_entities=["device_tracker.phone"])
    await set_state(hass, "device_tracker.phone", "home", {"source_type": "router"})
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_rf4_in_zones_none_is_no_zone(hass: HomeAssistant, switches: FakeBlockSwitches, network, caplog) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(release_delay=0)
    await set_state(hass, LUKAS, "Work", {"in_zones": None})
    assert switches.calls == []
    assert "Error" not in caplog.text


async def test_rf5_no_presence_zones_only_home_and_on_count(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(presence_zones=[], release_delay=0)
    await at(hass, LUKAS, "Hovedhytta", ["zone.hovedhytta", "zone.home"])
    assert switches.calls == []
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", DOORBELL)]
```

- [ ] **Step 2: Run them and see them fail**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_00_harness.py tests/network_block/test_01_presence.py
```

Expected: `16 errors`, each `FileNotFoundError: … automation/network_block_while_present.yaml` from the
`hass_config_dir` fixture (the blueprint does not exist yet).

- [ ] **Step 3: Create the blueprint with the inputs, the presence triggers and the core decision**

`automation/network_block_while_present.yaml`:

```yaml
blueprint:
  domain: automation
  name: Block network devices while others are present
  description: >-
    Blocks one or more UniFi network clients while any of the chosen people or on/off sensors is
    present, and lets them back on once nobody has been present for the release delay. While an
    owner entity is present the clients are allowed. An unknown or unavailable presence entity
    changes nothing on its own. Re-checks on every change, at start-up, on reload and every
    15 minutes, so a block undone by hand is put back.
    Blocking cuts the device off completely: nobody gets its notifications or recordings while it
    is blocked.
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/automation/network_block_while_present.yaml
  homeassistant:
    min_version: "2025.4.0"
  input:
    block_switches:
      name: Block switches
      description: >-
        The UniFi Network integration's client block switches (named "… Blocked"). Despite the
        name, such a switch is on while the client is allowed and off while it is blocked; this
        blueprint turns it off to block. Other UniFi switches (Wi-Fi networks, PoE ports) are not
        supported.
      selector:
        entity:
          multiple: true
          filter:
            - integration: unifi
              domain: switch
    presence_entities:
      name: Present
      description: >-
        People, device trackers and on/off sensors. One counts as present when it is home, on, or
        in one of the presence zones. Unknown or unavailable ones count as neither.
      selector:
        entity:
          multiple: true
          filter:
            - domain:
                - person
                - device_tracker
                - binary_sensor
                - input_boolean
    presence_zones:
      name: Presence zones
      description: >-
        A person or tracker in any of these zones (its in_zones attribute) counts as present, as
        does one that is home. Zones nested inside the home zone are covered by the home zone.
      default:
        - zone.home
      selector:
        entity:
          multiple: true
          filter:
            - domain: zone
    owner_entities:
      name: Owner present
      description: >-
        Optional. While any of these is present (home, on, or in a presence zone), the clients are
        allowed. An unknown owner counts as away.
      default: []
      selector:
        entity:
          multiple: true
          filter:
            - domain:
                - person
                - device_tracker
                - binary_sensor
                - input_boolean
    release_delay:
      name: Release delay
      description: Nobody present for this long before the clients are allowed again.
      default: 10
      selector:
        number:
          min: 0
          max: 120
          step: 1
          unit_of_measurement: min
          mode: box

mode: restart
max_exceeded: silent

triggers:
  - trigger: state
    entity_id: !input presence_entities
    to: null
    id: presence
  - trigger: state
    entity_id: !input presence_entities
    attribute: in_zones
    id: presence_zones

conditions:
  - alias: "A zones-only trigger counts only when the state stayed (else the state trigger has the change)"
    condition: template
    value_template: >-
      {{ trigger.id not in ['presence_zones', 'owner_zones']
         or (trigger.from_state is not none and trigger.from_state.state == trigger.to_state.state) }}

variables:
  switches_input: !input block_switches
  presence_input: !input presence_entities
  owners_input: !input owner_entities
  zones_input: !input presence_zones
  release_minutes: !input release_delay
  switches: "{{ [switches_input] if switches_input is string else switches_input | list }}"
  presence: "{{ [presence_input] if presence_input is string else presence_input | list }}"
  owners: "{{ [owners_input] if owners_input is string else owners_input | list }}"
  zones: "{{ [zones_input] if zones_input is string else zones_input | list }}"
  decision: >-
    {%- set ns = namespace(present=false) -%}
    {%- for e in presence -%}
      {%- if states(e) in ['on', 'home']
            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}
        {%- set ns.present = true -%}
      {%- endif -%}
    {%- endfor -%}
    {%- if ns.present -%} block
    {%- else -%} release
    {%- endif -%}

actions:
  - alias: "Block: turn off the switches that are on"
    if: "{{ decision == 'block' }}"
    then:
      - repeat:
          for_each: "{{ switches | select('is_state', 'on') | list }}"
          sequence:
            - action: switch.turn_off
              target:
                entity_id: "{{ repeat.item }}"
              continue_on_error: true
  - alias: "Allow: turn on the switches that are off"
    if: "{{ decision in ['allow', 'release'] }}"
    then:
      - repeat:
          for_each: "{{ switches | select('is_state', 'off') | list }}"
          sequence:
            - action: switch.turn_on
              target:
                entity_id: "{{ repeat.item }}"
              continue_on_error: true
```

Notes: `to: null` fires on state changes only (GPS coordinate updates do not run it); the `in_zones` trigger with the
condition covers a zone-only change (R3, spec L8). The selector `filter: integration: unifi` is a UI aid only; HA
checks just the domain (`helpers/selector.py:1131-1152`), which is why a fake switch works in the tests.
`owner_entities` and `release_delay` are declared now and used in Tasks 2 and 3.

- [ ] **Step 4: Run them and see them pass**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_00_harness.py tests/network_block/test_01_presence.py
```

Expected: `16 passed`. (T16's quarter-hour checks pass trivially until Task 4 adds that trigger; the mutation
script in Task 5 is what holds them to account.)

- [ ] **Step 5: Commit**

```bash
git add automation/network_block_while_present.yaml tests/network_block/
git commit -m "feat(network-block): blueprint core — present blocks (switch off), otherwise allowed; harness and fake UniFi block switch (W-12 T1–T4, T16, T17)"
```

---

### Task 2: The release delay

**Files:**
- Create: `tests/network_block/test_02_release.py`
- Modify: `automation/network_block_while_present.yaml` (a `wait_seconds` variable and a wait before the switches)

**Interfaces:**
- Consumes: Task 1's fixtures and helpers.
- Produces: variable `wait_seconds` (float seconds, 0 unless `decision == 'release'`), used by Task 5's mutants.

- [ ] **Step 1: Write the tests**

`tests/network_block/test_02_release.py`:

```python
"""The release: nobody present for the release delay, counted from the presence entities' last change
(spec §5.1 rule 5, §5.2, D7, D12; T5, T6)."""

from homeassistant.core import HomeAssistant

from .conftest import DOORBELL, JOACHIM, LUKAS, away, home
from .fakes import FakeBlockSwitches


async def _blocked_with_joachim_home(hass: HomeAssistant, switches: FakeBlockSwitches, network, **inputs) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(**inputs)
    await home(hass, JOACHIM)
    assert switches.state(DOORBELL) == "off"
    switches.reset_calls()


async def test_t5_release_after_the_delay_not_before(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    await _blocked_with_joachim_home(hass, switches, network)
    await away(hass, JOACHIM)                               # t0: the last one leaves
    await clock(300)
    hass.bus.async_fire("automation_reloaded")             # a reload restarts the run at t0 + 5 min
    await clock(299)
    assert switches.calls == []                             # t0 + 9:59
    await clock(1)
    assert switches.calls == [("turn_on", DOORBELL)]        # t0 + 10:00, counted from last_changed
    assert switches.state(DOORBELL) == "on"


async def test_t5_release_delay_zero_releases_at_once(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    await _blocked_with_joachim_home(hass, switches, network, release_delay=0)
    await away(hass, JOACHIM)
    assert switches.calls == [("turn_on", DOORBELL)]


async def test_t6_a_return_during_the_wait_keeps_the_block(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    await _blocked_with_joachim_home(hass, switches, network)
    await away(hass, JOACHIM)
    await clock(240)
    await home(hass, LUKAS)                                 # returns within the delay
    await clock(1200, step=10)
    assert switches.calls == []
    assert switches.state(DOORBELL) == "off"
```

The `automation_reloaded` event in T5 does nothing until Task 4 adds the reload trigger; from then on it restarts
the run in the middle of the wait, which is what tells "counted from `last_changed`" from "counted from the
trigger" (spec T5, D12).

- [ ] **Step 2: Run them and see them fail**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_02_release.py
```

Expected: `2 failed, 1 passed`: `test_t5_release_after_the_delay_not_before` (the switch is turned on at once, so
the call list is not empty at t0 + 9:59) and `test_t6_a_return_during_the_wait_keeps_the_block` (a `turn_on` at
the departure).

- [ ] **Step 3: Add the wait**

```diff
--- a/automation/network_block_while_present.yaml
+++ b/automation/network_block_while_present.yaml
@@ -120,8 +120,19 @@
     {%- if ns.present -%} block
     {%- else -%} release
     {%- endif -%}
+  wait_seconds: >-
+    {%- if decision == 'release' -%}
+      {%- set latest = states | selectattr('entity_id', 'in', presence)
+                               | map(attribute='last_changed') | max -%}
+      {{ [0, (release_minutes | float(10)) * 60 - (now() - latest).total_seconds()] | max }}
+    {%- else -%}0{%- endif -%}
 
 actions:
+  - alias: "Release due later: wait (any trigger meanwhile restarts the run, which evaluates afresh)"
+    if: "{{ wait_seconds | float(0) > 0 }}"
+    then:
+      - delay:
+          seconds: "{{ wait_seconds | float(0) | round(3) }}"
   - alias: "Block: turn off the switches that are on"
     if: "{{ decision == 'block' }}"
     then:
```

- [ ] **Step 4: Run Task 1's and Task 2's tests and see them pass**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_00_harness.py tests/network_block/test_01_presence.py tests/network_block/test_02_release.py
```

Expected: `19 passed`.

- [ ] **Step 5: Commit**

```bash
git add automation/network_block_while_present.yaml tests/network_block/test_02_release.py
git commit -m "feat(network-block): release only after nobody has been present for the release delay, counted from last_changed (W-12 D7, D12; T5, T6)"
```

---

### Task 3: Unknown states and the owner

**Files:**
- Create: `tests/network_block/test_03_unknown_and_owner.py`
- Modify: `automation/network_block_while_present.yaml` (owner triggers; rules 1, 2 and 4)

**Interfaces:**
- Consumes: Task 1's fixtures; Task 2's `wait_seconds`.
- Produces: trigger ids `owner`, `owner_zones`; decision value `allow` (owner present) and `hold` (rule 4).

- [ ] **Step 1: Write the tests**

`tests/network_block/test_03_unknown_and_owner.py`:

```python
"""Unknown states and the owner (spec §5.1 rules 1, 2, 4; D3, D4, D8; T6 with an owner, T7–T10, T17 for the owner input)."""

from homeassistant.core import HomeAssistant

from .conftest import DOORBELL, GUEST, JOACHIM, LUKAS, OWNER, away, home, set_state
from .fakes import FakeBlockSwitches


async def test_t7_an_unknown_presence_changes_nothing(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(release_delay=0)
    await set_state(hass, JOACHIM, "unknown")
    await set_state(hass, JOACHIM, "unavailable")
    assert switches.calls == []                             # allowed, and left allowed
    switches.set(DOORBELL, "off")                           # blocked (by hand) while Joachim is unavailable
    await set_state(hass, JOACHIM, "unknown")
    await clock(900, step=30)                               # the quarter-hour check at 12:15 included
    assert switches.calls == []                             # blocked, and left blocked
    assert switches.state(DOORBELL) == "off"


async def test_t8_an_unknown_one_does_not_stop_a_present_one_from_blocking(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await set_state(hass, JOACHIM, "unknown")
    await away(hass, LUKAS)
    await network()
    await home(hass, LUKAS)
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t9_an_owner_present_allows_at_once(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await away(hass, OWNER)
    await network(owner_entities=[OWNER])
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", DOORBELL)]
    await home(hass, OWNER)                                 # the owner arrives while Joachim is there
    assert switches.calls == [("turn_off", DOORBELL), ("turn_on", DOORBELL)]
    await away(hass, OWNER)                                 # the owner leaves: blocked again at once
    assert switches.calls[-1] == ("turn_off", DOORBELL)


async def test_t10_an_unknown_owner_counts_as_away(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await home(hass, OWNER)
    await network(owner_entities=[OWNER])
    await home(hass, JOACHIM)
    assert switches.calls == []                             # the owner is there: allowed
    await set_state(hass, OWNER, "unknown")                 # the owner's phone goes dark
    assert switches.calls == [("turn_off", DOORBELL)]
    await set_state(hass, OWNER, "unavailable")
    assert switches.calls == [("turn_off", DOORBELL)]       # already blocked: no call


async def test_t10_an_unknown_owner_with_nobody_present_releases(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL, allowed=False)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await set_state(hass, OWNER, "unknown")
    await network(owner_entities=[OWNER], release_delay=0)
    await away(hass, LUKAS)                                 # no state change: nothing runs
    await set_state(hass, LUKAS, "Work", {"in_zones": ["zone.work"]})
    assert switches.calls == [("turn_on", DOORBELL)]


async def test_t6_an_owner_arriving_during_the_wait_allows_at_once(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    await away(hass, OWNER)
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(owner_entities=[OWNER])
    await home(hass, JOACHIM)
    switches.reset_calls()
    await away(hass, JOACHIM)
    await clock(60)
    await home(hass, OWNER)                                 # a run is waiting on the release; this one must not queue
    assert switches.calls == [("turn_on", DOORBELL)]


async def test_t17_a_single_owner_given_as_a_string(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await set_state(hass, GUEST, "off")
    await network(owner_entities=GUEST)
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", DOORBELL)]
    await set_state(hass, GUEST, "on")
    assert switches.calls == [("turn_off", DOORBELL), ("turn_on", DOORBELL)]


async def test_rf2_a_presence_entity_that_does_not_exist_counts_as_unknown(hass: HomeAssistant, switches: FakeBlockSwitches, network, caplog) -> None:
    switches.add(DOORBELL, allowed=False)
    await away(hass, LUKAS)
    await network(presence_entities=["person.renamed", LUKAS], release_delay=0)
    await set_state(hass, LUKAS, "Work", {"in_zones": ["zone.work"]})
    assert switches.calls == []                             # rule 4: never released on a guess
    assert "Error" not in caplog.text
    await home(hass, LUKAS)
    assert switches.calls == []                             # already blocked
```

- [ ] **Step 2: Run them and see them fail**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_03_unknown_and_owner.py
```

Expected: `6 failed, 2 passed`. Failing: `test_t7_…` (an unknown Joachim counts as absent, so the hand-blocked
switch is released), `test_t9_…`, `test_t10_an_unknown_owner_counts_as_away`, `test_t6_an_owner_arriving_…`,
`test_t17_a_single_owner_…` (no owner logic yet: the owner never allows), and `test_rf2_…` (a missing entity counts
as absent and the switch is released). Passing already: `test_t8_…` and `test_t10_an_unknown_owner_with_nobody_present_releases`.

- [ ] **Step 3: Add the owner triggers and rules 1, 2 and 4**

```diff
--- a/automation/network_block_while_present.yaml
+++ b/automation/network_block_while_present.yaml
@@ -91,6 +91,14 @@
     entity_id: !input presence_entities
     attribute: in_zones
     id: presence_zones
+  - trigger: state
+    entity_id: !input owner_entities
+    to: null
+    id: owner
+  - trigger: state
+    entity_id: !input owner_entities
+    attribute: in_zones
+    id: owner_zones
 
 conditions:
   - alias: "A zones-only trigger counts only when the state stayed (else the state trigger has the change)"
@@ -110,14 +118,24 @@
   owners: "{{ [owners_input] if owners_input is string else owners_input | list }}"
   zones: "{{ [zones_input] if zones_input is string else zones_input | list }}"
   decision: >-
-    {%- set ns = namespace(present=false) -%}
+    {%- set ns = namespace(owner=false, present=false, unknown=false) -%}
+    {%- for e in owners -%}
+      {%- if states(e) in ['on', 'home']
+            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}
+        {%- set ns.owner = true -%}
+      {%- endif -%}
+    {%- endfor -%}
     {%- for e in presence -%}
       {%- if states(e) in ['on', 'home']
             or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}
         {%- set ns.present = true -%}
+      {%- elif states(e) in ['unknown', 'unavailable'] -%}
+        {%- set ns.unknown = true -%}
       {%- endif -%}
     {%- endfor -%}
-    {%- if ns.present -%} block
+    {%- if ns.owner -%} allow
+    {%- elif ns.present -%} block
+    {%- elif ns.unknown -%} hold
     {%- else -%} release
     {%- endif -%}
   wait_seconds: >-
```

Rule 2 (D8, his Q4) needs no branch of its own: an unknown owner is simply not present (`ns.owner` stays false),
so rule 3 blocks while someone else is present. An unknown owner never sets `ns.unknown` (R1).

- [ ] **Step 4: Run Tasks 1–3's tests and see them pass**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_00_harness.py tests/network_block/test_01_presence.py tests/network_block/test_02_release.py tests/network_block/test_03_unknown_and_owner.py
```

Expected: `27 passed`.

- [ ] **Step 5: Commit**

```bash
git add automation/network_block_while_present.yaml tests/network_block/test_03_unknown_and_owner.py
git commit -m "feat(network-block): owner present allows at once, unknown owner counts as away, unknown presence changes nothing (W-12 D3, D4, D8; T7–T10)"
```

---

### Task 4: Re-checks: the switches, start, reload, every 15 minutes

**Files:**
- Create: `tests/network_block/test_04_rechecks.py`
- Modify: `automation/network_block_while_present.yaml` (four triggers)

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: trigger ids `switch`, `start`, `reloaded`, `periodic`; the finished blueprint below.

- [ ] **Step 1: Write the tests**

`tests/network_block/test_04_rechecks.py`:

```python
"""Re-checks: the switch itself, the quarter hour, start and reload; several switches; errors
(spec §5.2, §5.3, §6, D9, D10, D11, D13; T11–T15, T18)."""

from homeassistant.core import HomeAssistant

from .conftest import AUTOMATION, CAMERA, DOORBELL, JOACHIM, LUKAS, away, home, settle
from .fakes import FakeBlockSwitches


async def _automation(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call("automation", service, {"entity_id": AUTOMATION}, blocking=True)


async def test_t11_a_hand_unblock_while_present_is_put_back_at_once(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await home(hass, JOACHIM)
    switches.reset_calls()
    switches.set(DOORBELL, "on")                            # unblocked in the UniFi app
    await settle()
    assert switches.calls == [("turn_off", DOORBELL)]
    assert switches.state(DOORBELL) == "off"


async def test_t12_the_quarter_hour_check_catches_a_change_it_missed(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await _automation(hass, "turn_off")
    await home(hass, JOACHIM)                               # arrives while the automation is off: no trigger
    await _automation(hass, "turn_on")
    await clock(13 * 60 + 59)                               # 12:01 → 12:14:59
    assert switches.calls == []
    await clock(1)                                          # 12:15:00
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t13_start_blocks_when_someone_is_present(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await home(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(boot=True)
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t13_a_reload_blocks_when_someone_is_present(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await _automation(hass, "turn_off")
    await home(hass, JOACHIM)
    await _automation(hass, "turn_on")
    hass.bus.async_fire("automation_reloaded")
    await settle()
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t14_two_switches_both_end_blocked_one_call_each(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    switches.add(CAMERA)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(block_switches=[DOORBELL, CAMERA])
    await home(hass, JOACHIM)                               # each turn_off restarts the run (D10); it converges
    assert sorted(switches.calls) == [("turn_off", CAMERA), ("turn_off", DOORBELL)]
    assert switches.state(DOORBELL) == "off" and switches.state(CAMERA) == "off"


async def test_t14_only_the_switch_in_the_wrong_state_is_called(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL, allowed=False)
    switches.add(CAMERA)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(block_switches=[DOORBELL, CAMERA])
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", CAMERA)]


async def test_t14_an_unavailable_switch_is_skipped(hass: HomeAssistant, switches: FakeBlockSwitches, network, caplog) -> None:
    switches.set(DOORBELL, "unavailable")                   # the controller is unreachable
    switches.add(CAMERA)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(block_switches=[DOORBELL, CAMERA])
    await home(hass, JOACHIM)
    assert switches.calls == [("turn_off", CAMERA)]
    assert "Unexpected error" not in caplog.text


async def test_t14_a_rejected_request_does_not_stop_the_others(hass: HomeAssistant, switches: FakeBlockSwitches, network, caplog) -> None:
    switches.add(DOORBELL)
    switches.add(CAMERA)
    switches.failing.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(block_switches=[DOORBELL, CAMERA])
    await home(hass, JOACHIM)
    # The camera's change restarts the run (D10), which tries the rejected switch once more and stops:
    # the rejected one keeps its state, so it triggers nothing.
    assert switches.calls == [("turn_off", DOORBELL), ("turn_off", CAMERA), ("turn_off", DOORBELL)]
    assert switches.state(DOORBELL) == "on" and switches.state(CAMERA) == "off"
    assert "Unexpected error" not in caplog.text


async def test_t15_a_switch_coming_back_while_present_is_blocked_at_once(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await home(hass, JOACHIM)
    switches.set(DOORBELL, "unavailable")
    await settle()
    switches.reset_calls()
    switches.set(DOORBELL, "on")                            # the controller is back; the client is allowed
    await settle()
    assert switches.calls == [("turn_off", DOORBELL)]


async def test_t14_a_rejected_release_does_not_stop_the_others(hass: HomeAssistant, switches: FakeBlockSwitches, network, caplog) -> None:
    switches.add(DOORBELL, allowed=False)
    switches.add(CAMERA, allowed=False)
    switches.failing.add(DOORBELL)
    await away(hass, JOACHIM)
    await home(hass, LUKAS)
    await network(block_switches=[DOORBELL, CAMERA], release_delay=0)
    await away(hass, LUKAS)
    assert switches.calls == [("turn_on", DOORBELL), ("turn_on", CAMERA), ("turn_on", DOORBELL)]
    assert switches.state(DOORBELL) == "off" and switches.state(CAMERA) == "on"
    assert "Unexpected error" not in caplog.text


async def test_t18_a_hand_block_while_nobody_is_present_is_undone(hass: HomeAssistant, switches: FakeBlockSwitches, network, clock) -> None:
    switches.add(DOORBELL)
    await away(hass, JOACHIM)
    await away(hass, LUKAS)
    await network()
    await clock(600, step=10)                               # nobody present for the release delay
    switches.set(DOORBELL, "off")                           # blocked by hand in the UniFi app
    await clock(1)
    assert switches.calls == [("turn_on", DOORBELL)]
    assert switches.state(DOORBELL) == "on"


async def test_rf3_a_switch_that_appears_after_start_is_driven(hass: HomeAssistant, switches: FakeBlockSwitches, network) -> None:
    """UniFi can finish loading after HA's start: its switch has no state yet when the start trigger runs."""
    await home(hass, JOACHIM)
    await away(hass, LUKAS)
    await network(boot=True)
    assert switches.calls == []
    switches.add(DOORBELL)                                  # the switch appears, allowed
    await settle()
    assert switches.calls == [("turn_off", DOORBELL)]
```

- [ ] **Step 2: Run them and see them fail**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block/test_04_rechecks.py
```

Expected: `9 failed, 3 passed`. Failing: T11, T12, both T13, both rejected-request T14s (no restart chain yet, so
the call lists are one call short), T15, T18 and RF3. Passing already: the two-switch T14, the wrong-state T14
and the unavailable-switch T14.

- [ ] **Step 3: Add the triggers**

```diff
--- a/automation/network_block_while_present.yaml
+++ b/automation/network_block_while_present.yaml
@@ -99,6 +99,19 @@
     entity_id: !input owner_entities
     attribute: in_zones
     id: owner_zones
+  - trigger: state
+    entity_id: !input block_switches
+    to: null
+    id: switch
+  - trigger: homeassistant
+    event: start
+    id: start
+  - trigger: event
+    event_type: automation_reloaded
+    id: reloaded
+  - trigger: time_pattern
+    minutes: "/15"
+    id: periodic
 
 conditions:
   - alias: "A zones-only trigger counts only when the state stayed (else the state trigger has the change)"
```

After this step the blueprint reads, in full (review this one):

```yaml
blueprint:
  domain: automation
  name: Block network devices while others are present
  description: >-
    Blocks one or more UniFi network clients while any of the chosen people or on/off sensors is
    present, and lets them back on once nobody has been present for the release delay. While an
    owner entity is present the clients are allowed. An unknown or unavailable presence entity
    changes nothing on its own. Re-checks on every change, at start-up, on reload and every
    15 minutes, so a block undone by hand is put back.
    Blocking cuts the device off completely: nobody gets its notifications or recordings while it
    is blocked.
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/automation/network_block_while_present.yaml
  homeassistant:
    min_version: "2025.4.0"
  input:
    block_switches:
      name: Block switches
      description: >-
        The UniFi Network integration's client block switches (named "… Blocked"). Despite the
        name, such a switch is on while the client is allowed and off while it is blocked; this
        blueprint turns it off to block. Other UniFi switches (Wi-Fi networks, PoE ports) are not
        supported.
      selector:
        entity:
          multiple: true
          filter:
            - integration: unifi
              domain: switch
    presence_entities:
      name: Present
      description: >-
        People, device trackers and on/off sensors. One counts as present when it is home, on, or
        in one of the presence zones. Unknown or unavailable ones count as neither.
      selector:
        entity:
          multiple: true
          filter:
            - domain:
                - person
                - device_tracker
                - binary_sensor
                - input_boolean
    presence_zones:
      name: Presence zones
      description: >-
        A person or tracker in any of these zones (its in_zones attribute) counts as present, as
        does one that is home. Zones nested inside the home zone are covered by the home zone.
      default:
        - zone.home
      selector:
        entity:
          multiple: true
          filter:
            - domain: zone
    owner_entities:
      name: Owner present
      description: >-
        Optional. While any of these is present (home, on, or in a presence zone), the clients are
        allowed. An unknown owner counts as away.
      default: []
      selector:
        entity:
          multiple: true
          filter:
            - domain:
                - person
                - device_tracker
                - binary_sensor
                - input_boolean
    release_delay:
      name: Release delay
      description: Nobody present for this long before the clients are allowed again.
      default: 10
      selector:
        number:
          min: 0
          max: 120
          step: 1
          unit_of_measurement: min
          mode: box

mode: restart
max_exceeded: silent

triggers:
  - trigger: state
    entity_id: !input presence_entities
    to: null
    id: presence
  - trigger: state
    entity_id: !input presence_entities
    attribute: in_zones
    id: presence_zones
  - trigger: state
    entity_id: !input owner_entities
    to: null
    id: owner
  - trigger: state
    entity_id: !input owner_entities
    attribute: in_zones
    id: owner_zones
  - trigger: state
    entity_id: !input block_switches
    to: null
    id: switch
  - trigger: homeassistant
    event: start
    id: start
  - trigger: event
    event_type: automation_reloaded
    id: reloaded
  - trigger: time_pattern
    minutes: "/15"
    id: periodic

conditions:
  - alias: "A zones-only trigger counts only when the state stayed (else the state trigger has the change)"
    condition: template
    value_template: >-
      {{ trigger.id not in ['presence_zones', 'owner_zones']
         or (trigger.from_state is not none and trigger.from_state.state == trigger.to_state.state) }}

variables:
  switches_input: !input block_switches
  presence_input: !input presence_entities
  owners_input: !input owner_entities
  zones_input: !input presence_zones
  release_minutes: !input release_delay
  switches: "{{ [switches_input] if switches_input is string else switches_input | list }}"
  presence: "{{ [presence_input] if presence_input is string else presence_input | list }}"
  owners: "{{ [owners_input] if owners_input is string else owners_input | list }}"
  zones: "{{ [zones_input] if zones_input is string else zones_input | list }}"
  decision: >-
    {%- set ns = namespace(owner=false, present=false, unknown=false) -%}
    {%- for e in owners -%}
      {%- if states(e) in ['on', 'home']
            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}
        {%- set ns.owner = true -%}
      {%- endif -%}
    {%- endfor -%}
    {%- for e in presence -%}
      {%- if states(e) in ['on', 'home']
            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}
        {%- set ns.present = true -%}
      {%- elif states(e) in ['unknown', 'unavailable'] -%}
        {%- set ns.unknown = true -%}
      {%- endif -%}
    {%- endfor -%}
    {%- if ns.owner -%} allow
    {%- elif ns.present -%} block
    {%- elif ns.unknown -%} hold
    {%- else -%} release
    {%- endif -%}
  wait_seconds: >-
    {%- if decision == 'release' -%}
      {%- set latest = states | selectattr('entity_id', 'in', presence)
                               | map(attribute='last_changed') | max -%}
      {{ [0, (release_minutes | float(10)) * 60 - (now() - latest).total_seconds()] | max }}
    {%- else -%}0{%- endif -%}

actions:
  - alias: "Release due later: wait (any trigger meanwhile restarts the run, which evaluates afresh)"
    if: "{{ wait_seconds | float(0) > 0 }}"
    then:
      - delay:
          seconds: "{{ wait_seconds | float(0) | round(3) }}"
  - alias: "Block: turn off the switches that are on"
    if: "{{ decision == 'block' }}"
    then:
      - repeat:
          for_each: "{{ switches | select('is_state', 'on') | list }}"
          sequence:
            - action: switch.turn_off
              target:
                entity_id: "{{ repeat.item }}"
              continue_on_error: true
  - alias: "Allow: turn on the switches that are off"
    if: "{{ decision in ['allow', 'release'] }}"
    then:
      - repeat:
          for_each: "{{ switches | select('is_state', 'off') | list }}"
          sequence:
            - action: switch.turn_on
              target:
                entity_id: "{{ repeat.item }}"
              continue_on_error: true
```

- [ ] **Step 4: Run the whole new suite and see it pass**

```bash
uv run pytest -q -p no:cacheprovider tests/network_block
uv run ruff check tests/network_block
```

Expected: `39 passed`; `All checks passed!`.

- [ ] **Step 5: Commit**

```bash
git add automation/network_block_while_present.yaml tests/network_block/test_04_rechecks.py
git commit -m "feat(network-block): re-check on the switches, at start, on reload and every 15 minutes (W-12 D5, D9, D10, D13; T11–T15, T18)"
```

---

### Task 5: Mutation check, README, the repo suite, HA 2026.11.1

**Files:**
- Create: `scripts/mutation_check_network_block.py`
- Modify: `README.md` (a new section before `## Development`; one line in `## Development`)

**Interfaces:**
- Consumes: the blueprint's exact text from Task 4 (the anchors) and every test name from Tasks 1–4.

- [ ] **Step 1: Write the mutation script**

`scripts/mutation_check_network_block.py`:

```python
#!/usr/bin/env python3
"""Mutation check for automation/network_block_while_present.yaml (spec §10, D14).

Each mutation is (name, anchor, replacement, tests): every anchor occurs exactly once in the blueprint; anchor
and replacement may be tuples of the same length, applied at once (so two anchors can trade places). The mutated
blueprint is written to a temp copy of the repo and the tests the spec names for it must go red there; a run
that exceeds TIMEOUT counts as red. Run it from the repo root with the project's Python:

    uv run python scripts/mutation_check_network_block.py [--only SUBSTRING]
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "network_block_while_present.yaml"
SUITE = "tests/network_block"
TIMEOUT = 300

Anchor = str | tuple[str, ...]

P = f"{SUITE}/test_01_presence.py::"
R = f"{SUITE}/test_02_release.py::"
U = f"{SUITE}/test_03_unknown_and_owner.py::"
C = f"{SUITE}/test_04_rechecks.py::"

PRESENT_ZONES = ("      {%- if states(e) in ['on', 'home']\n"
                 "            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}\n"
                 "        {%- set ns.present = true -%}")
OWNER_ZONES = ("      {%- if states(e) in ['on', 'home']\n"
               "            or (state_attr(e, 'in_zones') or []) | select('in', zones) | list | count > 0 -%}\n"
               "        {%- set ns.owner = true -%}")
WAIT = "{{ [0, (release_minutes | float(10)) * 60 - (now() - latest).total_seconds()] | max }}"
BLOCK_LOOP = "          for_each: \"{{ switches | select('is_state', 'on') | list }}\""
ALLOW_LOOP = "          for_each: \"{{ switches | select('is_state', 'off') | list }}\""
BLOCK_CALL = ("            - action: switch.turn_off\n"
              "              target:\n"
              "                entity_id: \"{{ repeat.item }}\"\n"
              "              continue_on_error: true\n")
ALLOW_CALL = ("            - action: switch.turn_on\n"
              "              target:\n"
              "                entity_id: \"{{ repeat.item }}\"\n"
              "              continue_on_error: true\n")

MUTATIONS: list[tuple[str, Anchor, Anchor, tuple[str, ...]]] = [
    # T1
    ("block by turning the switch on (polarity swapped)",
     BLOCK_CALL, BLOCK_CALL.replace("switch.turn_off", "switch.turn_on"),
     (P + "test_t1_someone_home_blocks_by_turning_the_switch_off",)),
    # T2
    ("ignore in_zones (only 'home' and 'on' count)",
     PRESENT_ZONES,
     "      {%- if states(e) in ['on', 'home'] -%}\n        {%- set ns.present = true -%}",
     (P + "test_t2_a_building_zone_inside_the_home_zone_counts",)),
    # T3
    ("any zone counts (drop the zone filter)",
     PRESENT_ZONES, PRESENT_ZONES.replace(" | select('in', zones)", ""),
     (P + "test_t3_a_zone_not_chosen_does_not_count",)),
    ("no in_zones trigger for the presence entities",
     "  - trigger: state\n    entity_id: !input presence_entities\n    attribute: in_zones\n    id: presence_zones\n",
     "",
     (P + "test_t3_an_in_zones_change_alone_is_seen",)),
    ("let a zones-only trigger run when the state changed too (drop the condition)",
     "      {{ trigger.id not in ['presence_zones', 'owner_zones']\n"
     "         or (trigger.from_state is not none and trigger.from_state.state == trigger.to_state.state) }}",
     "      {{ true }}",
     (C + "test_t14_a_rejected_request_does_not_stop_the_others",)),
    # T4
    ("on/off sensors do not count (only 'home')",
     PRESENT_ZONES, PRESENT_ZONES.replace("states(e) in ['on', 'home']", "states(e) == 'home'"),
     (P + "test_t4_on_off_sensors_count_while_on",)),
    # T5
    ("release at once (no release delay)",
     WAIT, "0",
     (R + "test_t5_release_after_the_delay_not_before",)),
    ("never release",
     "    {%- else -%} release\n", "    {%- else -%} hold\n",
     (R + "test_t5_release_after_the_delay_not_before", R + "test_t5_release_delay_zero_releases_at_once")),
    ("count the release delay from the trigger, not from last_changed",
     WAIT, "{{ (release_minutes | float(10)) * 60 }}",
     (R + "test_t5_release_after_the_delay_not_before",)),
    # T6
    ("mode single (a trigger during the release wait is dropped)",
     "mode: restart\n", "mode: single\n",
     (U + "test_t6_an_owner_arriving_during_the_wait_allows_at_once",)),
    ("mode queued (a trigger during the release wait waits for it)",
     "mode: restart\n", "mode: queued\n",
     (U + "test_t6_an_owner_arriving_during_the_wait_allows_at_once",)),
    # T7
    ("an unknown presence counts as absent (drop rule 4)",
     "    {%- elif ns.unknown -%} hold\n", "",
     (U + "test_t7_an_unknown_presence_changes_nothing",)),
    ("an unknown presence counts as present",
     "        {%- set ns.unknown = true -%}", "        {%- set ns.present = true -%}",
     (U + "test_t7_an_unknown_presence_changes_nothing",)),
    # T8
    ("rule 4 before rule 3 (an unknown one stops the block)",
     ("    {%- elif ns.present -%} block\n", "    {%- elif ns.unknown -%} hold\n"),
     ("    {%- elif ns.unknown -%} hold\n", "    {%- elif ns.present -%} block\n"),
     (U + "test_t8_an_unknown_one_does_not_stop_a_present_one_from_blocking",)),
    # T9
    ("ignore the owner",
     "    {%- if ns.owner -%} allow\n", "    {%- if false -%} allow\n",
     (U + "test_t9_an_owner_present_allows_at_once",)),
    ("the owner waits for the release delay",
     "    {%- if ns.owner -%} allow\n", "    {%- if ns.owner -%} release\n",
     (U + "test_t9_an_owner_present_allows_at_once",)),
    ("no state trigger for the owner entities",
     "  - trigger: state\n    entity_id: !input owner_entities\n    to: null\n    id: owner\n", "",
     (U + "test_t9_an_owner_present_allows_at_once",)),
    # T10
    ("an unknown owner changes nothing (drop rule 2)",
     "    {%- elif ns.present -%} block\n",
     "    {%- elif owners | select('is_state', ['unknown', 'unavailable']) | list | count > 0 -%} hold\n"
     "    {%- elif ns.present -%} block\n",
     (U + "test_t10_an_unknown_owner_counts_as_away",)),
    ("an unknown owner counts as present",
     OWNER_ZONES,
     OWNER_ZONES.replace("{%- if states(e) in ['on', 'home']", "{%- if states(e) in ['on', 'home', 'unknown', 'unavailable']"),
     (U + "test_t10_an_unknown_owner_counts_as_away",)),
    # T11, T15
    ("no trigger on the switches",
     "  - trigger: state\n    entity_id: !input block_switches\n    to: null\n    id: switch\n", "",
     (C + "test_t11_a_hand_unblock_while_present_is_put_back_at_once",
      C + "test_t15_a_switch_coming_back_while_present_is_blocked_at_once")),
    # T12
    ("no quarter-hour check",
     "  - trigger: time_pattern\n    minutes: \"/15\"\n    id: periodic\n", "",
     (C + "test_t12_the_quarter_hour_check_catches_a_change_it_missed",)),
    # T13
    ("no start trigger",
     "  - trigger: homeassistant\n    event: start\n    id: start\n", "",
     (C + "test_t13_start_blocks_when_someone_is_present",)),
    ("no reload trigger",
     "  - trigger: event\n    event_type: automation_reloaded\n    id: reloaded\n", "",
     (C + "test_t13_a_reload_blocks_when_someone_is_present",)),
    # T14, T16
    ("block every switch, not only those that are on (A4)",
     BLOCK_LOOP, "          for_each: \"{{ switches }}\"",
     (C + "test_t14_two_switches_both_end_blocked_one_call_each",
      P + "test_t16_the_quarter_hour_check_in_the_wanted_state_makes_no_call")),
    ("allow every switch, not only those that are off (A4)",
     ALLOW_LOOP, "          for_each: \"{{ switches }}\"",
     (P + "test_t16_the_quarter_hour_check_while_allowed_makes_no_call",)),
    ("call an unavailable switch",
     BLOCK_LOOP, "          for_each: \"{{ switches | reject('is_state', 'off') | list }}\"",
     (C + "test_t14_an_unavailable_switch_is_skipped",)),
    ("a rejected block stops the run (drop continue_on_error)",
     BLOCK_CALL, BLOCK_CALL.replace("              continue_on_error: true\n", ""),
     (C + "test_t14_a_rejected_request_does_not_stop_the_others",)),
    ("a rejected release stops the run (drop continue_on_error)",
     ALLOW_CALL, ALLOW_CALL.replace("              continue_on_error: true\n", ""),
     (C + "test_t14_a_rejected_release_does_not_stop_the_others",)),
    # T17
    ("take block_switches as given",
     "  switches: \"{{ [switches_input] if switches_input is string else switches_input | list }}\"",
     "  switches: \"{{ switches_input }}\"",
     (P + "test_t17_single_entities_given_as_strings",)),
    ("take presence_entities as given",
     "  presence: \"{{ [presence_input] if presence_input is string else presence_input | list }}\"",
     "  presence: \"{{ presence_input }}\"",
     (P + "test_t17_single_entities_given_as_strings",)),
    ("take owner_entities as given",
     "  owners: \"{{ [owners_input] if owners_input is string else owners_input | list }}\"",
     "  owners: \"{{ owners_input }}\"",
     (U + "test_t17_a_single_owner_given_as_a_string",)),
    ("take presence_zones as given",
     "  zones: \"{{ [zones_input] if zones_input is string else zones_input | list }}\"",
     "  zones: \"{{ zones_input }}\"",
     (P + "test_t17_a_single_zone_given_as_a_string_is_not_matched_as_text",)),
    # T18
    ("enforce the release only on a presence or owner change (D9 dropped)",
     "    if: \"{{ decision in ['allow', 'release'] }}\"",
     "    if: \"{{ decision in ['allow', 'release'] and trigger.id in ['presence', 'owner'] }}\"",
     (C + "test_t18_a_hand_block_while_nobody_is_present_is_undone",)),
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


def run_tests(repo_copy: pathlib.Path, tests: tuple[str, ...]) -> str:
    try:
        rc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        ).returncode
    except subprocess.TimeoutExpired:
        return "killed (timeout)"
    if rc == 4 or rc == 5:          # usage error or no tests collected: a test name drifted
        return "NO SUCH TEST"
    return "killed" if rc != 0 else "SURVIVED"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="run only the mutations whose name contains this text")
    args = parser.parse_args()
    original = BLUEPRINT.read_text()
    chosen = [m for m in MUTATIONS if args.only is None or args.only in m[0]]
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".worktrees", ".pytest_cache",
                                                                  "__pycache__"))
        target = copy / "automation" / "network_block_while_present.yaml"
        if run_tests(copy, (SUITE,)) != "SURVIVED":
            print("the unmutated suite is not green; fix it before checking mutations")
            return 1
        for name, anchor, replacement, tests in chosen:
            pairs = pairs_of(anchor, replacement)
            counts = [original.count(a) for a, _ in pairs]
            if any(count != 1 for count in counts):
                problems.append(f"ANCHOR   {name}: found {counts} times, expected once each (list drifted)")
                continue
            target.write_text(mutate(original, pairs))
            status = run_tests(copy, tests)
            print(f"{status:17s} {name}")
            if status in ("SURVIVED", "NO SUCH TEST"):
                problems.append(f"{status} {name}")
        target.write_text(original)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(chosen)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Each mutant names the spec test it answers to (T1–T18) in the comment above it; the tests listed with it are the
only ones run, so a mutant counts as killed only by the test the spec names. A drifted anchor or test name fails
the script instead of passing silently.

- [ ] **Step 2: Run it and see every mutant killed**

```bash
flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run python scripts/mutation_check_network_block.py
```

Expected: 33 lines starting `killed`, then `all 33 mutations killed`, exit 0. Any `SURVIVED`, `ANCHOR` or
`NO SUCH TEST` line is a failure of this task: fix the test or the anchor, never delete the mutant.

- [ ] **Step 3: Add the README section** (before `## Development`)

````markdown
## Block network devices while others are present (`automation/network_block_while_present.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fnetwork_block_while_present.yaml)

Blocks one or more UniFi network clients (a doorbell camera, for example) while any of the chosen people or on/off
sensors is present, and lets them back on once nobody has been present for the release delay. Requires the UniFi
Network integration, with the clients picked under *Network access controlled clients*, and Home Assistant 2025.4
or newer.

- **Blocked at once, released late.** An arrival blocks at once; the clients are allowed again only after nobody has
  been present for the release delay, so a phone that loses its fix for a moment does not let them back on.
- **Owner present.** While any owner entity is present, the clients are allowed. An unknown owner counts as away.
- **Unknown changes nothing.** A presence entity that is `unknown` or `unavailable` neither blocks nor allows while
  nobody else is present. If one stays unknown (a logged-out companion app), a block can outlast the stay: fix the
  tracker or take it out of the input.
- **Kept that way.** Re-checked on every change of the people, the owners and the switches, at start-up, on reload
  and every 15 minutes: a block undone by hand in the UniFi app is put back at once while someone is present, and a
  block set by hand while nobody is present is undone.
- **All or nothing.** A blocked client is off the network: nobody gets its notifications or recordings.
- UniFi's block switch (named "… Blocked") is **on while the client is allowed** and off while it is blocked.

| Input | Default | Notes |
|---|---|---|
| Block switches | required | UniFi client block switches |
| Present | required | persons, device trackers, binary sensors, input booleans; present = `home`, `on`, or in a presence zone |
| Presence zones | the home zone | a person or tracker in any of them (its `in_zones`) counts; zones inside the home zone are covered by it |
| Owner present | none | while any is present, the clients are allowed |
| Release delay | 10 min | 0–120; counted from the last change of the presence entities |

Design and decisions: `docs/superpowers/specs/2026-12-05-network-block-while-present-design.md`.
````

and in `## Development`, after the `mutation_check_templates.py` line:

```
uv run python scripts/mutation_check_network_block.py
```

- [ ] **Step 4: The whole repo suite on the pin**

```bash
flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q -p no:cacheprovider
```

Expected: Task 0's count plus 39, all passed.

- [ ] **Step 5: The new suite once on HA 2026.11.1 (Hytta's version; spec D14)**

In the session's scratchpad, never the repo `.venv` or `uv.lock` (the W-10 recipe,
`docs/superpowers/investigations/2026-12-03-daylight-level-ha-2026-11.md`):

```bash
SP=<the session scratchpad>
mkdir -p $SP/proj && cp pyproject.toml uv.lock $SP/proj/
(cd $SP/proj && UV_PROJECT_ENVIRONMENT=$SP/venv1111 uv sync --frozen --offline)
uv pip install --offline --python $SP/venv1111/bin/python homeassistant==2026.11.1
```

Shim the plugin's `common.py` (HA 2026.11 removed `homeassistant.components.logger._clear_logger_overwrites`): in
`$SP/venv1111/lib/python3.14/site-packages/pytest_homeassistant_custom_component/common.py` remove
`    _clear_logger_overwrites,` from the `from homeassistant.components.logger import (…)` block and add after it:

```python
try:  # W-12 scratch shim: removed in HA 2026.11
    from homeassistant.components.logger import _clear_logger_overwrites
except ImportError:
    def _clear_logger_overwrites(hass): pass
```

and `$SP/runpytest.py`:

```python
import sys
try:
    import httpx2
    httpx2.alias_httpx()
except ImportError:
    pass
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
```

Then:

```bash
$SP/venv1111/bin/python -c "import homeassistant.const as c; print(c.__version__)"
$SP/venv1111/bin/python $SP/runpytest.py -q -p no:cacheprovider tests/network_block
```

Expected: `2026.11.1`, then `39 passed` (as in planning, on both versions).

- [ ] **Step 6: Commit**

```bash
git add scripts/mutation_check_network_block.py README.md
git commit -m "test(network-block): mutation check (33 mutants, each against the test the spec names); README section (W-12 D14)"
```

---

### Task 6: Whole-branch review and fix wave

Not a build task: the controller runs the whole-branch review of `spec/w12-network-block` (his default sequence:
review, one fix wave, a scoped re-review), then merges `master` in again if it moved and re-runs Task 5 Steps 2 and
4. Merging out to `master` is Joachim's.

---

### Task 7: Deploy at Hytta and acceptance (needs Joachim's own go)

Run only after the branch is merged and **Joachim has given this session his own explicit go to deploy**. Tell him
in the go request: if he or Lukas is on the site when the automation is created, the doorbell is blocked at once,
and while it is blocked nobody gets rings or recordings.

Hytta access: the SSH alias `lav918-1` (ControlMaster; check it first, never reuse a dead socket), config at
`/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data` (= `/config` in the `homeassistant`
container), REST at `https://lav918-1.kgv14.dev` with the token in `~/.config/hass-lav918-token`.

- [ ] **Step 1: Read the state before touching anything**

```bash
TOK=$(tr -d '\r\n ' < ~/.config/hass-lav918-token); HA=https://lav918-1.kgv14.dev
for e in switch.ring_ac9fc3076d5e_blocked device_tracker.ring_ac9fc3076d5e person.lav918 person.lukas_alexander; do
  curl -s -H "Authorization: Bearer $TOK" $HA/api/states/$e | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("entity_id","MISSING"), d.get("state"), d.get("last_changed","")[:19])'
done
curl -s -H "Authorization: Bearer $TOK" $HA/api/config | python3 -c 'import sys,json; print(json.load(sys.stdin)["version"])'
```

Expected: the switch and tracker exist; HA `2026.11.1` (if not, stop: the suite has not run on that version).
Record who is present: that decides what Step 4 must show.

- [ ] **Step 2: Install the blueprint and add the automation (backup first)**

```bash
C=/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data
BP=/home/joachimmgg/Development/jmgiaever/home-assistant-blueprints/automation/network_block_while_present.yaml
ssh -O check lav918-1 || exit 1
ssh lav918-1 "sudo mkdir -p $C/blueprints/automation/jmgiaever && sudo tee $C/blueprints/automation/jmgiaever/network_block_while_present.yaml >/dev/null" < "$BP"
echo "remote: $(ssh lav918-1 "sudo sha256sum $C/blueprints/automation/jmgiaever/network_block_while_present.yaml" | cut -c1-16)  local: $(sha256sum $BP | cut -c1-16)"
ssh lav918-1 "sudo cp -a $C/automations.yaml $C/automations.yaml.bak-\$(date +%Y%m%d-%H%M%S) && sudo docker exec -i homeassistant python3 -" <<'PY'
import yaml
P = "/config/automations.yaml"
autos = yaml.safe_load(open(P)) or []
kept = [a for a in autos if str(a.get("id")) != "hytta_block_ring_doorbell"]
kept.append({
    "id": "hytta_block_ring_doorbell",
    "alias": "Hytta: Block Ring doorbell while others are present",
    "description": "Blueprint jmgiaever/network_block_while_present.yaml — spec docs/superpowers/specs/2026-12-05-network-block-while-present-design.md",
    "use_blueprint": {"path": "jmgiaever/network_block_while_present.yaml", "input": {
        "block_switches": ["switch.ring_ac9fc3076d5e_blocked"],
        "presence_entities": ["person.lav918", "person.lukas_alexander"],
        "presence_zones": ["zone.home"],
        "owner_entities": [],
        "release_delay": 10,
    }},
})
yaml.safe_dump(kept, open(P, "w"), allow_unicode=True, sort_keys=False)
print(len(kept), [a["alias"] for a in kept][-3:])
PY
ssh lav918-1 "sudo docker exec homeassistant python3 -m homeassistant --script check_config -c /config 2>&1 | tail -5"
```

Expected: the hashes are equal; the list ends with the new alias; `check_config` reports no error. On any error:
restore the backup with `sudo cp`, do not reload, stop and report.

- [ ] **Step 3: Reload and check the first run**

```bash
T0=$(date -u +%Y-%m-%dT%H:%M:%S)
curl -s -o /dev/null -w 'reload: HTTP %{http_code}\n' -X POST -H "Authorization: Bearer $TOK" $HA/api/services/automation/reload
sleep 10
for e in automation.hytta_block_ring_doorbell_while_others_are_present switch.ring_ac9fc3076d5e_blocked; do
  curl -s -H "Authorization: Bearer $TOK" $HA/api/states/$e | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("entity_id","MISSING"), d.get("state"), d.get("last_changed","")[:19], d.get("attributes",{}).get("last_triggered"))'
done
curl -s -H "Authorization: Bearer $TOK" "$HA/api/logbook/${T0}%2B00:00?entity=switch.ring_ac9fc3076d5e_blocked" ; echo
ssh lav918-1 "sudo grep -E ' (ERROR|WARNING) ' $C/home-assistant.log | grep -i -E 'network_block|ring_doorbell|blueprint' | tail -5 | cut -c1-200"
```

Expected: the automation is `on` and was triggered by the reload (`last_triggered` set); if someone was present in
Step 1, the switch is `off` with a fresh `last_changed` (context: the automation), else it is unchanged; no error
lines. Then read the run's trace (Settings → Automations → the automation → Traces, or the WebSocket command
`trace/list` with `domain: automation`, `item_id: hytta_block_ring_doorbell`) and record its `decision` and
`wait_seconds`. This is the evidence for S1.

- [ ] **Step 4: Acceptance (the card's S1–S6; marks with evidence, recorder and logbook)**

- S1 Agent: the automation loads without errors on 2026.11.1; its first trace shows the decision of spec §5.1 for
  the presence at that time (Step 3).
- S2 Agent: with Joachim or Lukas on the site, the switch goes `off` within seconds of the automation running, and
  `device_tracker.ring_ac9fc3076d5e` reads `not_home` within about 5 min (recorder).
- S3 Him (yours): while it is blocked, the Ring app (or a press of the doorbell) shows the doorbell offline.
- S4 Agent: with someone present and **his go for this change**, the switch turned `on` by hand (UniFi app or HA) is
  back `off` within seconds; the logbook entry's context is the automation.
- S5 Agent: after the last of them leaves the site, the switch goes `on` after the release delay (10 min from the
  departure's `last_changed`) and the tracker reads `home` within about 10 min more (recorder, a real departure).
- S6 Agent: over the first week, no allow while someone was present and no block while nobody was (switch history
  against the two persons); in particular no switch `off` while both persons were away (spec L7).

Record anything noticed as a `followUp` on W-12 before the last step passes (spec L5's battery question is one
candidate).

## Self-review (done while writing)

- Spec coverage: §5.1 rules 1–5 → Tasks 1–3; §5.2 triggers and restart → Tasks 1, 2, 4 (R2, R3); §5.3 → Task 4
  (T14); §6 restart and reload → Task 4 (T13, RF3), Task 2 (T5's reload); §7 inputs and defaults → Task 1's
  blueprint (`presence_zones` default `[zone.home]`, `owner_entities` `[]`, `release_delay` 10, 0–120); D14 →
  Tasks 1–5; §11 → Task 7; S1–S6 → Task 7 Step 4. Every T1–T18 has a test and a mutant (T15 shares T11's).
- Names: the fixtures, helpers and constants of Task 1 are the only ones later tasks use; the mutation script's
  test names were checked against the files by running it (a wrong name reports `NO SUCH TEST`).
- Gaps: none known. The equivalent mutant of R2 is not in the list on purpose.
