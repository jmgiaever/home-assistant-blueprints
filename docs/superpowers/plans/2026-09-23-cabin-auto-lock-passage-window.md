# Cabin auto-lock — passage-window occupancy implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace "occupied = auto-lock switched off" with "occupied = a passage window in the lock", so that a dead
Home Assistant can never leave the cabin door disarmed: the lock's own firmware locks at the last deadline HA wrote
(at the latest 23:59 or the night time), and every failure leans towards locked.

**Architecture:** One automation blueprint (`automation/cabin_auto_lock.yaml`) keeps its timer *H*, classification,
label and explicit-lock/night rules. New: a second `input_datetime` helper *W* ("passage window until"), a window
geometry block (`start` = now floored to the minute, `end` = H + slack ceiled to the minute, clamped to 23:59 and the
night time), one write path (`ttlock.configure_passage_mode`, W recorded **before** the call) used by R1 (open /
extend / repair), R0 (extend only) and the 5-minute tick (extend / repair), and one clear path inside every settle
(`enabled: false`, W cleared **after** the call). Auto-lock is never disabled; a settle re-arms it only when it finds
the switch off. R5's guard becomes "passage sensor on". A lazy notification projection reports a failed arrival
write; the first tick after a (re)load clears the window unconditionally.

**Tech Stack:** HA blueprint YAML + Jinja; `pytest-homeassistant-custom-component==0.13.357` (HA 2026.8.3) via uv,
Python 3.14; ruff (F rules); `scripts/mutation_check.py`; deployment over the SSH ControlMaster to the cabin Pi 5
plus the HA REST/WebSocket API with the long-lived token in `~/.config/hass-lav918-token`.

**Spec:** `docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1, D28–D40),
which amends `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` (base). The spike that proved the
firmware behaviour: `docs/superpowers/spikes/2026-09-22-passage-mode-spike.md`.

## Global Constraints

- Blueprint file: `automation/cabin_auto_lock.yaml`, installed on HA as `jmgiaever/cabin_auto_lock.yaml`;
  `homeassistant.min_version: "2025.4.0"`. The cabin runs HA 2026.8.3 with `hass-ttlock` v0.15.0.
- Test harness pin: `pytest-homeassistant-custom-component==0.13.357`; `requires-python = ">=3.14.2"`; harness time
  zone is US/Pacific (`dt_util.DEFAULT_TIME_ZONE`); fixed-clock tests freeze **Wednesday 2026-09-23** local time.
- The blueprint contains no entity ids, names or site specifics. The only literals of the kind are `zone.home` (D27)
  and the sentinel `2000-01-01 00:00:00` / `978307200` (D29).
- **HA never disarms auto-lock** (D32): no `configure_autolock` call with `enabled: false` anywhere; the test fixture
  fails the test if one happens.
- Order of writes (D29): the passage helper *W* is written **before** an opening `configure_passage_mode` and
  **after** a closing one. Reason: the integration's `RequestFailed` is a plain `Exception`, so a failing call aborts
  the run even with `continue_on_error: true`; nothing after a TTLock call may be load-bearing.
- Window geometry (D30): `start` = now floored to the whole minute at every write; `end` = H + slack ceiled to the whole
  minute, clamped to today's 23:59 and to the night time when night is enabled and still ahead; `auto_unlock: false`,
  `all_day: false`, `days: [today]`; no write when `end ≤ start`.
- Write cadence (D31/D38): R0 extends only when `H > W and end(H) > W`; repairs only per unlock and per 5-minute tick;
  no in-run retry of a passage write; the safety net never writes while `now ≥ H`.
- Passage sensor (D34): required input, never suppresses a settle; the `passage_off` trigger is removed.
- R5 (D35): guard is `passage sensor on`, not `auto-lock switch off`.
- Boot (D36, amended in Task 4): the `ha_start` run records a boot mark in the passage helper; the first settle that
  sees it clears the window unconditionally and forgets the mark; deferred while the lock, the switch or the passage
  sensor is `unavailable`.
- Notification (D37): id `<notification_id>_window`; created when W is recorded, `now < W`, the sensor is off and not
  `unavailable`, the helper changed ≥ 30 s ago and the grace has passed; `notify_actions` run only from the
  safety-net tick; dismissed by a run that started with a stale window (W recorded, sensor off) and ended with the
  sensor on or W none.
- Policies only strengthen (D23). The door rules never read the state helper (D20). `mode: queued`, `max: 100`, the
  5-minute safety net and the 2-minute start-up grace stay (D22/D16). Presence semantics D27 unchanged.
- Cloud discipline: no test or script may loop against the TTLock cloud faster than every 190 s; HA-local state is
  free to poll.
- License GPL-3.0; branch `feat/cabin-auto-lock-passage-window` in a worktree; commits `feat(cabin-auto-lock): …`,
  `test(cabin-auto-lock): …`, `docs(cabin-auto-lock): …`. Never push to `master`; the user merges out.
- Never commit secrets (the HA token file, the August backup). Cabin config dir:
  `/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data`; the Pi host has no `python3`.

---

## File structure

| File | Responsibility | Change |
|---|---|---|
| `automation/cabin_auto_lock.yaml` | the blueprint | inputs (`passage_mode_sensor` required, `passage_helper`, `passage_slack`; the two resting arm inputs removed), window geometry + write, clear inside settles, R5 guard, notification projection, boot clear |
| `tests/fakes.py` | TTLock service double | `configure_passage_mode` (holds the schedule, computes the sensor from the clock), `raise_on()` (plain-Exception failure), `disarms` counter, `helper_at_call` record |
| `tests/conftest.py` | fixtures + shared expectations | second helper `input_datetime.hytta_passage_until`, new default inputs, `VACATE`/`CLEAR`/`open_data()`/`open_call()`/`w_ts()`/`w_is_none()`/`local_ts()`/`at()` helpers, teardown assertion "never disarmed" |
| `tests/test_00_harness.py` | harness facts | passage mirror, raise semantics (a raising service aborts the run, the next run completes) |
| `tests/test_01_classification.py`, `test_03_occupy.py`, `test_04_explicit_lock.py`, `test_05_settle.py`, `test_06_night.py`, `test_07_stale_countdown.py`, `test_08_label.py`, `test_09_failures.py` | existing behaviour | expectations rewritten from disarm/arm to window open/clear |
| `tests/test_10_window.py` | Task 2: window geometry and the core (T28, T30, T35, T37, T38, T40) | new |
| `tests/test_11_extension.py` | Task 3: extension cadence, midnight reopen, repair after a failed extension (T29, T30b, T36, T39) | new |
| `tests/test_12_window_failures.py` | Task 4: raise semantics, W ordering, notification projection (T31, T32, T34) | new |
| `tests/test_13_boot_clear.py` | Task 4: the first tick after a (re)load (T33) | new |
| `scripts/mutation_check.py` | mutation battery | 2 anchors removed, 16 mutations added (29 total) |
| `README.md` | user docs | states table, two helpers, inputs, the passage-schedule takeover, the sentinel |

## Test harness conventions (used by every task)

- Run tests with `uv run pytest -q` from the repo root (the worktree). Focused: `uv run pytest tests/test_10_window.py -q -k name`.
- `policy()` (conftest) aligns the frozen clock to **M0:30.123456** of the current 5-minute block, sets *H* := now and
  *W* := none, sets up the automation, advances 3 min of grace (`grace=True`), resets the label to `vacant` and clears
  the fake's calls. After `policy()` the next safety-net tick is 90 s away, then every 5 min.
- An autouse fixture `fixed_wall_clock` (conftest) moves every test to Wednesday 2026-09-23 14:00 local before
  anything else: the suite must never depend on the real clock (within an hour of midnight the arrival window is
  clamped to 23:59 and the 00:00 tick reopens it, which changes the settle tests' call sequences; found at Task 5,
  ruling 2026-09-23 08:30). Tests that need another time call `freezer.move_to(at(h, m))` **before** `await policy()`; `at(h, m)` is
  `datetime(2026, 9, 23, h, m, 30, 123456, tzinfo=dt_util.DEFAULT_TIME_ZONE)` (a Wednesday; `policy()` keeps the
  minute when it is a multiple of 5). After the grace the clock reads `14:18:30.123456`; an unlock then gives
  *H* = 15:03:31, `end` = 15:19:00, `start` = 14:18, `days` = `["wed"]`.
- `clock(seconds, step=60)` advances the frozen time in steps and fires due timers; it never calls
  `hass.async_block_till_done()` (a run parked in a wait/delay would hang it).
- `fake.unlocked_by(...)` produces **two** runs (lock entity, then the string); `fake.event("unlock by …")` one run.
- `fake.fail(service, times)` = the cloud accepts the call but the state never changes (silent failure; waits time
  out). `fake.raise_on(service, times)` = the call raises like `RequestFailed` (the run dies at the call).
- `fake.refresh_passage()` recomputes the passage sensor from the schedule the fake holds and the clock, as the
  integration does on every coordinator update (webhook, poll, service call). `fake.set_passage(on)` forces it.
- Times in expectations are local `HH:MM` strings and local timestamps from `local_ts(2026, 9, 23, 15, 19)`.

---

### Task 1: Harness for the amendment (fake, fixtures, blueprint interface)

**Files:**
- Modify: `tests/fakes.py`
- Modify: `tests/conftest.py`
- Modify: `automation/cabin_auto_lock.yaml` (inputs and their variables only)
- Modify: `tests/test_00_harness.py`

**Interfaces:**
- Consumes: HA's `automation` and `input_datetime` components; the blueprint's `!input` mechanism.
- Produces: `FakeTTLock.window`, `.disarms`, `.helper_at_call`, `.passage_helper_entity`, `.raise_on()`,
  `.refresh_passage()`, `RequestFailed`; conftest names `PASSAGE_HELPER`, `W_NONE_BEFORE`, `LOCK_CALL`, `CLEAR`,
  `VACATE`, `arm()`, `open_data()`, `open_call()`, `w_ts()`, `w_is_none()`, `local_ts()`, `at()`, `set_w_none()`; blueprint inputs
  `passage_helper` (required), `passage_slack` (default 15), `passage_mode_sensor` (now required). The conftest
  `VACATE` is not yet used by any test at this task (the existing files keep their local constants until Task 2).

- [ ] **Step 1: Write the failing harness tests**

Replace `tests/test_00_harness.py` with:

```python
"""The harness itself: blueprint loads, automation is on, fake services are wired, raise semantics pinned."""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import AUTOMATION, HELPER, PASSAGE_HELPER, STATE, w_is_none
from .fakes import LOCK, PASSAGE, SWITCH, FakeTTLock


async def test_blueprint_loads_and_scene_is_vacant(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    assert hass.states.get(AUTOMATION).state == "on"
    assert hass.states.get(LOCK).state == "locked"
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(SWITCH).attributes["seconds"] == 30
    assert hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(STATE).state == "vacant"
    assert hass.states.get(HELPER).attributes["timestamp"] > 0
    assert hass.states.get(PASSAGE_HELPER) is not None and w_is_none(hass)
    assert fake.calls == []


async def test_all_defaults_configuration_loads(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    """Every optional input at its default still yields a working automation (the required ones are the lock
    entities and the two helpers)."""
    await policy(last_operator_sensor="", motion_sensors=[], resting_sensors=[], presence_entities=[],
                 trusted_operators=[], notify_actions=[], state_select="", on_occupied=[], on_resting=[], on_vacant=[])
    assert hass.states.get(AUTOMATION).state == "on"


async def test_fake_lock_mirrors_commands(hass: HomeAssistant, fake: FakeTTLock) -> None:
    await hass.services.async_call("lock", "unlock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "unlocked"
    await hass.services.async_call("ttlock", "configure_autolock", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert hass.states.get(SWITCH).state == "off"
    assert fake.disarms == 1
    fake.fail("lock.lock", times=1)
    await hass.services.async_call("lock", "lock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "unlocked"          # first call ignored
    await hass.services.async_call("lock", "lock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "locked"
    assert [n for n, _ in fake.calls] == ["lock.unlock", "ttlock.configure_autolock", "lock.lock", "lock.lock"]
    assert fake.calls_of("lock.lock")[0]["entity_id"] in (LOCK, [LOCK])   # a direct call passes a string; automations pass a list


async def test_fake_passage_mode_mirrors_the_schedule_and_the_clock(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    from datetime import datetime
    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))   # a Wednesday
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "15:19", "days": ["wed"]}, blocking=True)
    assert hass.states.get(PASSAGE).state == "on"
    assert fake.window["end_time"] == "15:19"
    freezer.move_to(datetime(2026, 9, 23, 15, 19, 0, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    assert hass.states.get(PASSAGE).state == "on"             # the sensor only moves on a coordinator update
    fake.refresh_passage()
    assert hass.states.get(PASSAGE).state == "off"            # the window ended at its end minute
    await hass.services.async_call("ttlock", "configure_passage_mode", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert fake.window is None and hass.states.get(PASSAGE).state == "off"


async def test_harness_a_raising_service_aborts_the_run_and_the_next_run_completes(hass: HomeAssistant, fake: FakeTTLock, caplog) -> None:
    """Pins the HA fact the failure design rests on (amendment §2): a plain Exception from a service ends the run
    even with continue_on_error (HA continues only past HomeAssistantError); the next run is unaffected."""
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {"probe": {}}})
    assert await async_setup_component(hass, "automation", {"automation": [{
        "id": "probe", "alias": "probe", "mode": "queued",
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.probe", "to": "on"}],
        "actions": [
            {"action": "ttlock.configure_passage_mode", "target": {"entity_id": LOCK},
             "data": {"enabled": False}, "continue_on_error": True},
            {"action": "lock.lock", "target": {"entity_id": LOCK}},
        ],
    }]})
    await hass.async_block_till_done()
    fake.set_lock_state("unlocked")
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await hass.services.async_call("input_boolean", "turn_on", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.async_block_till_done()
    assert [n for n, _ in fake.calls] == ["ttlock.configure_passage_mode"]     # the run died at the raising call
    assert hass.states.get(LOCK).state == "unlocked"
    assert "Unexpected error while executing automation automation.probe" in caplog.text   # HA 2026.8 wording
    await hass.services.async_call("input_boolean", "turn_off", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.services.async_call("input_boolean", "turn_on", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.async_block_till_done()
    assert [n for n, _ in fake.calls] == ["ttlock.configure_passage_mode", "ttlock.configure_passage_mode", "lock.lock"]
    assert hass.states.get(LOCK).state == "locked"
```

- [ ] **Step 2: Run the harness tests and see them fail**

Run: `uv run pytest tests/test_00_harness.py -q`
Expected: ImportError (`PASSAGE_HELPER`, `w_is_none` missing from conftest) — the whole module fails to collect.
Record the error line in the report.

- [ ] **Step 3: Rewrite `tests/fakes.py`**

```python
"""Test double for the TTLock integration: services mirror into entity states."""

from __future__ import annotations

from collections import Counter

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

LOCK = "lock.hytta"
SWITCH = "switch.hytta_auto_lock"
TRIGGER = "sensor.hytta_last_trigger"
OPERATOR = "sensor.hytta_last_operator"
PASSAGE = "binary_sensor.hytta_passage_mode"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class RequestFailed(Exception):
    """Mirrors custom_components.ttlock.api.RequestFailed: a plain Exception, not a HomeAssistantError."""


def _minute_of_day(hhmm: str) -> int:
    hour, minute = hhmm.split(":")[:2]
    return int(hour) * 60 + int(minute)


class FakeTTLock:
    """Behaves like the lock + cloud: commands change state unless told to fail (silently) or raise."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[tuple[str, dict]] = []
        self.window: dict | None = None                 # the passage schedule the lock holds, as last written
        self.disarms = 0                                 # configure_autolock(enabled: false) calls; never reset
        self.helper_at_call: list[float | None] = []    # the passage helper's timestamp at each passage write
        self.passage_helper_entity: str | None = None   # set by the policy fixture
        self._failures: Counter[str] = Counter()
        self._raises: Counter[str] = Counter()
        hass.states.async_set(LOCK, "locked")
        hass.states.async_set(SWITCH, "on", {"seconds": 30})
        hass.states.async_set(TRIGGER, "Unknown")
        hass.states.async_set(OPERATOR, "Unknown")
        hass.states.async_set(PASSAGE, "off")
        hass.services.async_register("lock", "lock", self._lock)
        hass.services.async_register("lock", "unlock", self._unlock)
        hass.services.async_register("ttlock", "configure_autolock", self._configure_autolock)
        hass.services.async_register("ttlock", "configure_passage_mode", self._configure_passage_mode)

    # ---- commands the automation sends ----
    def _accept(self, name: str, call: ServiceCall) -> bool:
        self.calls.append((name, dict(call.data)))
        if self._raises[name] > 0:
            self._raises[name] -= 1
            raise RequestFailed("API returned: {'errcode': -3002, 'errmsg': 'The gateway is offline. Please check and try again.'}")
        if self._failures[name] > 0:
            self._failures[name] -= 1
            return False
        return True

    async def _lock(self, call: ServiceCall) -> None:
        if self._accept("lock.lock", call):
            self.hass.states.async_set(LOCK, "locked")

    async def _unlock(self, call: ServiceCall) -> None:
        if self._accept("lock.unlock", call):
            self.hass.states.async_set(LOCK, "unlocked")

    async def _configure_autolock(self, call: ServiceCall) -> None:
        if not call.data.get("enabled"):
            self.disarms += 1
        if self._accept("ttlock.configure_autolock", call):
            if call.data.get("enabled"):
                self.hass.states.async_set(SWITCH, "on", {"seconds": int(call.data.get("seconds", 10))})
            else:
                self.hass.states.async_set(SWITCH, "off", {"seconds": 0})

    async def _configure_passage_mode(self, call: ServiceCall) -> None:
        if self.passage_helper_entity:
            state = self.hass.states.get(self.passage_helper_entity)
            self.helper_at_call.append(float(state.attributes["timestamp"]) if state and "timestamp" in state.attributes else None)
        if not self._accept("ttlock.configure_passage_mode", call):
            return
        if call.data.get("enabled"):
            self.window = {k: call.data.get(k) for k in ("start_time", "end_time", "days", "auto_unlock", "all_day")}
        else:
            self.window = None
        self.refresh_passage()

    def fail(self, service: str, times: int = 1) -> None:
        """Make the next `times` calls of `service` record but not change state (the cloud accepted, the lock did nothing)."""
        self._failures[service] += times

    def raise_on(self, service: str, times: int = 1) -> None:
        """Make the next `times` calls of `service` raise like the integration's RequestFailed (the run aborts)."""
        self._raises[service] += times

    # ---- what the physical lock / cloud reports ----
    def refresh_passage(self) -> None:
        """Recompute the passage sensor from the held schedule and the clock, as the integration does on every
        coordinator update (webhook, poll, service call) and never on a timer."""
        self.hass.states.async_set(PASSAGE, "on" if self._window_active() else "off")

    def _window_active(self) -> bool:
        if not self.window:
            return False
        now = dt_util.now()
        if WEEKDAYS[now.isoweekday() - 1] not in (self.window.get("days") or []):
            return False
        if self.window.get("all_day"):
            return True
        return _minute_of_day(self.window["start_time"]) <= now.hour * 60 + now.minute < _minute_of_day(self.window["end_time"])

    def event(self, description: str, operator: str | None = None) -> None:
        """A webhook record: the last-operator and last-trigger sensors update."""
        if operator is not None:
            self.hass.states.async_set(OPERATOR, operator)
        self.hass.states.async_set(TRIGGER, description)

    def unlocked_by(self, description: str = "unlock by fingerprint", operator: str = "Joachim") -> None:
        """Someone unlocked at the door: lock entity first, then the record (as the integration does)."""
        self.hass.states.async_set(LOCK, "unlocked")
        self.event(description, operator)

    def auto_locked(self) -> None:
        self.hass.states.async_set(LOCK, "locked")
        self.event("Auto Lock")

    def set_lock_state(self, state: str) -> None:
        self.hass.states.async_set(LOCK, state)

    def set_switch(self, on: bool, seconds: int = 30) -> None:
        self.hass.states.async_set(SWITCH, "on" if on else "off", {"seconds": seconds if on else 0})

    def set_passage(self, on: bool) -> None:
        """Force the sensor regardless of the held schedule (a stale or foreign window)."""
        self.hass.states.async_set(PASSAGE, "on" if on else "off")

    # ---- assertions ----
    def calls_of(self, name: str) -> list[dict]:
        return [data for n, data in self.calls if n == name]

    def reset_calls(self) -> None:
        self.calls.clear()
```

- [ ] **Step 4: Rewrite `tests/conftest.py`**

```python
"""Shared fixtures: a real HA core, the blueprint installed in a temp config dir, a fake lock, two helpers."""

from __future__ import annotations

import asyncio
import pathlib
import shutil
from datetime import datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .fakes import LOCK, OPERATOR, PASSAGE, SWITCH, TRIGGER, FakeTTLock

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "cabin_auto_lock.yaml"
BLUEPRINT_PATH = "jmgiaever/cabin_auto_lock.yaml"

HELPER = "input_datetime.hytta_vacancy"
PASSAGE_HELPER = "input_datetime.hytta_passage_until"
STATE = "input_select.hytta_state"
KITCHEN = "binary_sensor.kitchen_motion"
LIVING = "binary_sensor.living_motion"
BEDROOM = "binary_sensor.bedroom_motion"
JOACHIM = "person.joachim"
LUKAS = "person.lukas"
AUTOMATION = "automation.hytta_auto_lock_policy"

W_NONE_BEFORE = 978307200.0        # 2001-01-01T00:00:00Z: any W before this means "no window" (D29)

# ---- expected service calls ----
LOCK_CALL = ("lock.lock", {"entity_id": [LOCK]})
CLEAR = ("ttlock.configure_passage_mode", {"entity_id": [LOCK], "enabled": False})
VACATE = [LOCK_CALL, CLEAR]        # a settle from an unlocked door with a live window and auto-lock still armed


def arm(seconds: int = 30) -> tuple[str, dict]:
    return ("ttlock.configure_autolock", {"entity_id": [LOCK], "enabled": True, "seconds": seconds})


def open_data(start: str, end: str, day: str) -> dict:
    """The data of one opening passage write (what calls_of() returns)."""
    return {"entity_id": [LOCK], "enabled": True, "auto_unlock": False, "all_day": False,
            "start_time": start, "end_time": end, "days": [day]}


def open_call(start: str, end: str, day: str) -> tuple[str, dict]:
    return ("ttlock.configure_passage_mode", open_data(start, end, day))


def local_ts(*args: int) -> float:
    """datetime(*args) in the harness time zone as a UTC timestamp."""
    return datetime(*args, tzinfo=dt_util.DEFAULT_TIME_ZONE).timestamp()


def at(hour: int, minute: int, second: int = 30, microsecond: int = 123456, day: int = 23) -> datetime:
    """A fixed wall clock on Wednesday 2026-09-23 (local); policy() keeps it when the minute is a multiple of 5."""
    return datetime(2026, 9, day, hour, minute, second, microsecond, tzinfo=dt_util.DEFAULT_TIME_ZONE)


DEFAULT_INPUTS: dict = {
    "lock_entity": LOCK,
    "last_trigger_sensor": TRIGGER,
    "auto_lock_switch": SWITCH,
    "last_operator_sensor": OPERATOR,
    "passage_mode_sensor": PASSAGE,
    "vacancy_helper": HELPER,
    "passage_helper": PASSAGE_HELPER,
    "motion_delay": 45,
    "presence_delay": 20,
    "passage_slack": 15,
    "armed_seconds": 30,
    "resting_lock_bolt": True,
    "motion_sensors": [KITCHEN, LIVING],
    "resting_sensors": [BEDROOM],
    "presence_entities": [JOACHIM, LUKAS],
    "trusted_operators": [],
    "night_enabled": False,
    "night_time": "23:00:00",
    "stale_countdown_unlock": True,
    "stale_countdown_window": 90,
    "notify_actions": [{"action": "test.notify"}],
    "state_select": STATE,
    "on_occupied": [{"action": "test.on_occupied"}],
    "on_resting": [{"action": "test.on_resting"}],
    "on_vacant": [{"action": "test.on_vacant"}],
}


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Temp HA config dir with the blueprint installed where HA looks for it."""
    dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "automation" / "jmgiaever"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, dest / "cabin_auto_lock.yaml")
    return hass_tmp_config_dir


@pytest.fixture
def fake(hass: HomeAssistant) -> FakeTTLock:
    return FakeTTLock(hass)


@pytest.fixture
def hooks(hass: HomeAssistant) -> dict[str, list]:
    return {name: async_mock_service(hass, "test", name) for name in ("notify", "on_occupied", "on_resting", "on_vacant")}


@pytest.fixture
def notifications(hass: HomeAssistant) -> dict[str, list]:
    return {
        "create": async_mock_service(hass, "persistent_notification", "create"),
        "dismiss": async_mock_service(hass, "persistent_notification", "dismiss"),
    }


@pytest.fixture
def clock(hass: HomeAssistant, freezer):
    """Advance fake time in steps, firing HA timers (time triggers, delays, wait timeouts) on the way."""

    async def advance(seconds: float, step: float = 60) -> None:
        # Never call hass.async_block_till_done() here: a run parked in a delay/wait_template
        # waits on a timer that only the next tick fires, and block_till_done would hang on it
        # (time.monotonic is frozen too). Yielding a few loop iterations per tick is enough
        # for due runs to progress to their next timer or to completion.
        remaining = float(seconds)
        while remaining > 0:
            d = min(step, remaining)
            freezer.tick(timedelta(seconds=d))
            async_fire_time_changed(hass, dt_util.utcnow())
            for _ in range(20):
                await asyncio.sleep(0)
            remaining -= d

    return advance


def helper_ts(hass: HomeAssistant) -> float:
    return float(hass.states.get(HELPER).attributes["timestamp"])


def w_ts(hass: HomeAssistant) -> float:
    return float(hass.states.get(PASSAGE_HELPER).attributes["timestamp"])


def w_is_none(hass: HomeAssistant) -> bool:
    return w_ts(hass) < W_NONE_BEFORE


async def set_helper(hass: HomeAssistant, ts: float) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": HELPER, "timestamp": ts}, blocking=True)


async def set_w_none(hass: HomeAssistant) -> None:
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": PASSAGE_HELPER, "datetime": "2000-01-01 00:00:00"}, blocking=True)


@pytest.fixture
async def policy(hass: HomeAssistant, fake: FakeTTLock, hooks, notifications, clock, freezer):
    """Set up helpers + the blueprint automation. Scene after setup: VACANT, no window, grace passed, calls cleared."""

    async def _setup(grace: bool = True, **overrides) -> None:
        # Deterministic position in the 5-minute safety-net cycle: start at M0:30.123456 of the current
        # 5-minute block (the frozen clock moves back by at most five minutes). The grace then ends at
        # +3:00, the first safety-net tick lands at +4:30, and the non-zero microsecond keeps an explicit
        # lock's H := now in the past for HA's whole-second time trigger.
        now = dt_util.now()
        freezer.move_to(now.replace(minute=(now.minute // 5) * 5, second=30, microsecond=123456))
        inputs = {**DEFAULT_INPUTS, **overrides}
        for entity in (KITCHEN, LIVING, BEDROOM):
            hass.states.async_set(entity, "off")
        for person in (JOACHIM, LUKAS):
            hass.states.async_set(person, "not_home")
        assert await async_setup_component(
            hass, "input_datetime",
            {"input_datetime": {
                "hytta_vacancy": {"name": "Hytta vacancy", "has_date": True, "has_time": True},
                "hytta_passage_until": {"name": "Hytta passage until", "has_date": True, "has_time": True},
            }},
        )
        assert await async_setup_component(
            hass, "input_select",
            {"input_select": {"hytta_state": {"options": ["occupied", "resting", "vacant"], "initial": "vacant"}}},
        )
        await set_helper(hass, dt_util.utcnow().timestamp())
        await set_w_none(hass)
        fake.passage_helper_entity = PASSAGE_HELPER
        assert await async_setup_component(
            hass, "automation",
            {"automation": [{"id": "hytta", "alias": "Hytta auto-lock policy",
                             "use_blueprint": {"path": BLUEPRINT_PATH, "input": inputs}}]},
        )
        await hass.async_block_till_done()
        assert hass.states.get(AUTOMATION).state == "on"
        # Re-register the notification mocks now: if HA loaded the real persistent_notification
        # component while setting up automation, it replaced the handlers registered earlier.
        notifications["create"] = async_mock_service(hass, "persistent_notification", "create")
        notifications["dismiss"] = async_mock_service(hass, "persistent_notification", "dismiss")
        if grace:
            await clock(180)
        # A safety-net tick during the grace may have relabelled the cabin; the documented
        # scene after setup is 'vacant' (the door rules never read this helper).
        await hass.services.async_call("input_select", "select_option", {"entity_id": STATE, "option": "vacant"}, blocking=True)
        await hass.async_block_till_done()
        fake.reset_calls()
        fake.helper_at_call.clear()
        for calls in hooks.values():
            calls.clear()
        notifications["create"].clear()
        notifications["dismiss"].clear()

    yield _setup

    if hass.states.get(AUTOMATION) is not None:
        await hass.services.async_call("automation", "turn_off", {"entity_id": AUTOMATION}, blocking=True)
        await hass.async_block_till_done()
```

(The suite-wide "never disarmed" assertion is added to this teardown in Task 2, when the blueprint stops disarming.)

- [ ] **Step 5: Blueprint interface (inputs + variables only, no behaviour yet)**

In `automation/cabin_auto_lock.yaml`:

1. `passage_mode_sensor` input: delete the `default: ""` line and set
   `name: Passage mode sensor` and
   `description: The lock's "Passage Mode" binary sensor. This automation writes the lock's passage schedule; the sensor shows whether the window it wrote is live.`
2. In the `timers` section, after `vacancy_helper`, add:

```yaml
        passage_helper:
          name: Passage window helper
          description: >-
            A second input_datetime helper WITH date and time, one per lock. It stores "passage window until",
            the end of the window this automation last wrote to the lock, and survives restarts.
            2000-01-01 00:00 means "no window"; never edit it by hand.
          selector:
            entity:
              filter:
                - domain: input_datetime
```

   and after `presence_delay` add:

```yaml
        passage_slack:
          name: Passage slack
          description: >-
            Minutes past the vacancy timer at which the lock's own deadline is written. Bounds how long a dead
            Home Assistant leaves the door open past the timer, and the write rate (at most one write per slack
            while people move).
          default: 15
          selector:
            number:
              min: 5
              max: 60
              unit_of_measurement: min
              mode: box
```

3. Change `armed_seconds`'s description to
   `Auto-lock countdown re-armed when the automation finds auto-lock disabled at a settle. The automation never disables auto-lock.`
4. In `resting_policy`, delete the `resting_arm_auto_lock` and `resting_armed_seconds` inputs entirely and give
   `resting_lock_bolt` the description
   `Off leaves an unlocked door unlocked while the household is here but quiet: no window, and no countdown until the next unlock.`
5. In `variables:` add `passage_mode_sensor: !input passage_mode_sensor`, `passage_helper: !input passage_helper`,
   `passage_slack: !input passage_slack`, `night_time: !input night_time`; delete
   `resting_arm_auto_lock: !input resting_arm_auto_lock` and `resting_armed_seconds: !input resting_armed_seconds`.
6. Because step 4 removed two inputs the apply block still references, replace, in the apply block's `variables:`,
   `want_arm: "{{ policy == 'vacant' or resting_arm_auto_lock }}"` with `want_arm: "{{ true }}"` and
   `want_seconds: "{{ (armed_seconds if policy == 'vacant' else resting_armed_seconds) | int }}"` with
   `want_seconds: "{{ armed_seconds | int }}"`. (Task 2 replaces this block wholesale; this keeps Task 1 loadable.)
7. Keep the `trigger_variables:` block as it is and simplify the `passage_off` trigger's template to
   `"{{ is_state(passage_mode_sensor, 'off') }}"` (the `!= ''` test goes away: the input is required). Task 2 removes
   the trigger and the block.
8. `passage_on: "{{ passage_mode_sensor != '' and is_state(passage_mode_sensor, 'on') }}"` →
   `passage_on: "{{ is_state(passage_mode_sensor, 'on') }}"`.

- [ ] **Step 6: Run the whole suite and see the interface-only fallout**

Run: `uv run pytest -q`
Expected: all of `test_00_harness.py` passes. HA silently ignores unknown blueprint inputs (verified in this task), so
a test that passes the removed inputs is RED only when its assertions depended on the removed resting arm/seconds
behaviour: `test_05_settle.py::test_t24_resting_policy_off_off_leaves_door_free_then_vacates_when_phones_leave`,
`::test_t24_person_in_a_zone_inside_the_home_zone_is_present`, `::test_t24_resting_policy_lock_only`,
`::test_t26_resting_arms_at_its_own_seconds_only_when_off` and
`::test_t19_bedroom_motion_makes_it_resting_when_phones_are_invisible` (five tests). `test_t24_person_in_a_zone_elsewhere_is_not_present`,
both parameters of `test_t25_*` and `test_t24_resting_policy_arm_only` still pass. Every other test is green. Paste the
failing test ids into the report; if anything else fails, stop and report BLOCKED with the output.

To keep this task green on its own, mark those tests with
`@pytest.mark.xfail(reason="Task 2 rewrites the resting policy (D33)", strict=True)` (add `import pytest` where
missing). Task 2 deletes the markers together with the tests.

- [ ] **Step 7: ruff + commit**

```bash
uv run ruff check .
git add tests/fakes.py tests/conftest.py tests/test_00_harness.py tests/test_05_settle.py automation/cabin_auto_lock.yaml
git commit -m "test(cabin-auto-lock): harness for passage-window occupancy (fake passage mode, raise semantics, second helper)"
```

---

### Task 2: The window is the occupancy (R1 opens it, settles end it, R5 follows the sensor)

**Why:** amendment §4.1–4.3, D28, D29 (write order), D30 (geometry), D32 (never disarm), D33 (resting policy = bolt
only), D34 (sensor never suppresses a settle), D35 (R5 guard). After this task the blueprint has the new occupancy
model with the R1 write path and the safety-net repair/extension; Task 3 adds the R0 extension, Task 4 the failure
projection and boot clear.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (everything below the `input:` section)
- Create: `tests/test_10_window.py`
- Modify: `tests/test_01_classification.py`, `tests/test_03_occupy.py`, `tests/test_04_explicit_lock.py`,
  `tests/test_05_settle.py`, `tests/test_06_night.py`, `tests/test_07_stale_countdown.py`, `tests/test_08_label.py`,
  `tests/test_09_failures.py`

**Interfaces:**
- Consumes: Task 1's fake and fixtures; the `input_datetime.set_datetime` service (`timestamp:` and `datetime:` forms).
- Produces: action-level variables `w_ts`, `w_none`, `live` (read at execution time, never at trigger time),
  `h_now`, `start_ts`, `end_ts`, `start_hhmm`, `end_hhmm`, `today_key`, `extend`, `repair`, `window_due` (R1 and
  safety-net branches); the window-write action block; the clear block inside the apply default branch
  (`clear_due`); `need_arm` = switch off only; R5 on `is_state(passage_mode_sensor, 'on')`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_10_window.py`:

```python
"""Task 2: the window is the occupancy (D28–D30, D32, D34, D35): geometry, clamps, W recorded before/after."""

from .conftest import CLEAR, KITCHEN, LOCK_CALL, VACATE, arm, at, local_ts, open_data, w_is_none, w_ts
from .fakes import LOCK, PASSAGE, SWITCH, FakeTTLock

MIN = 60


async def test_t28_arrival_writes_one_window_with_w_recorded_before_the_call(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123456 after the grace
    fake.unlocked_by("unlock by passcode", "Lukas")       # two runs: lock entity, then the string
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "15:19", "wed")]
    assert fake.calls_of("ttlock.configure_autolock") == []        # never disarmed (D32)
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(PASSAGE).state == "on"
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 19)             # H = 15:03:31 + 15 min, ceiled to the minute
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 15, 19)]  # W was written BEFORE the call (D29)


async def test_t28_settle_locks_then_clears_the_window_then_forgets_w(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.helper_at_call.clear()
    await clock(46 * MIN)                                 # H = 15:03:31: settle (nobody home, bedroom quiet)
    assert fake.calls == VACATE
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 15, 19)]  # W still held when the clear was sent (D29)
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(LOCK).state == "locked"


async def test_t30_window_end_is_clamped_to_2359(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("23:43", "23:59", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)


async def test_t30_no_window_when_the_end_would_not_be_after_the_start(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 55))
    await policy()                                        # 23:58:30
    await clock(60)                                       # 23:59:30: start = 23:59, end clamps to 23:59
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == []
    assert w_is_none(hass)
    assert hass.states.get(PASSAGE).state == "off"
    fake.auto_locked()                                    # the countdown relocks; R5 stays silent (sensor off)
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t30_night_time_ahead_clamps_the_window_and_night_clears_it(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # the door is open during the stay
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("22:23", "23:00", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    fake.reset_calls()
    await clock(37 * MIN)                                 # crosses 23:00: R4 vacates
    assert fake.calls == VACATE
    assert w_is_none(hass)


async def test_t30_night_time_already_passed_does_not_clamp(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy(night_enabled=True, night_time="23:00:00")   # 23:13:30
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("23:13", "23:59", "wed")]


async def test_t35_settle_rearms_auto_lock_only_when_it_finds_it_off(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.set_switch(on=False)                             # someone disabled auto-lock in the TTLock app
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == [LOCK_CALL, CLEAR, arm(30)]
    assert hass.states.get(SWITCH).state == "on" and hass.states.get(SWITCH).attributes["seconds"] == 30
    assert fake.disarms == 0


async def test_t37_a_second_unlock_during_a_live_window_writes_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(5 * MIN)
    fake.reset_calls()
    fake.unlocked_by("unlock by passcode", "Lukas")       # H moves 5 min, still inside the written window
    await hass.async_block_till_done()
    assert fake.calls == []


async def test_t38_motion_after_an_explicit_lock_opens_no_window(hass, fake: FakeTTLock, policy) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    assert fake.calls_of("lock.lock") == [{"entity_id": [LOCK]}]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    fake.reset_calls()
    hass.states.async_set(KITCHEN, "on")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert w_is_none(hass)


async def test_t40_unavailable_passage_sensor_counts_as_unreachable_at_a_settle(hass, fake: FakeTTLock, policy, notifications) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(PASSAGE, "unavailable")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
```

In `tests/conftest.py`, append to the `policy` fixture's teardown (after the `automation.turn_off` block):

```python
    assert fake.disarms == 0, "the automation disabled auto-lock (D32 forbids it)"
```

Rewrite the existing tests as follows.

`tests/test_01_classification.py`: change the import line to
`from .fakes import PASSAGE, SWITCH, TRIGGER, FakeTTLock` (drop `LOCK`), and in
`test_t1_unlock_strings_occupy_from_vacant` replace the body after `await hass.async_block_till_done()` with:

```python
    opens = [c for c in fake.calls_of("ttlock.configure_passage_mode") if c["enabled"]]
    if expected_class(event_id) == "UNLOCK":
        assert len(opens) == 1
        assert hass.states.get(PASSAGE).state == "on"
    else:
        assert opens == []
        assert hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(SWITCH).state == "on"           # auto-lock is never disarmed (D32)
```

In `test_t1_classification_is_case_insensitive` and `test_t3_trusted_list_denies_guest` replace
`len(fake.calls_of("ttlock.configure_autolock")) == 1` with `len(fake.calls_of("ttlock.configure_passage_mode")) == 1`.

`tests/test_03_occupy.py`, whole file:

```python
"""T2 an unlock that repeats the previous string is still seen through the lock entity (D11); one physical unlock = one window."""

from homeassistant.core import HomeAssistant

from .conftest import set_w_none
from .fakes import PASSAGE, FakeTTLock


async def test_t2_repeated_string_occupies_via_lock_entity(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    # Yesterday's last event was a fingerprint unlock; HA settled the door itself later (no echo, window cleared).
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    fake.window = None
    fake.refresh_passage()                                 # the settle cleared the lock's window ...
    await set_w_none(hass)                                 # ... and forgot W; the string is unchanged
    fake.set_lock_state("locked")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.unlocked_by("unlock by fingerprint", "Joachim")   # same string: no sensor event, lock entity changes
    await hass.async_block_till_done()
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t2_one_physical_unlock_makes_one_call(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    fake.unlocked_by("unlock by passcode", "Lukas")     # lock entity AND string change: two runs, one window
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1


async def test_t2_lock_entity_unlock_respects_trusted_list(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy(trusted_operators=["Joachim"])
    fake.unlocked_by("unlock by passcode", "Magnus")
    await hass.async_block_till_done()
    assert fake.calls == []
```

`tests/test_04_explicit_lock.py`, whole file:

```python
"""T4 explicit lock strings vacate now; T14 HA's own lock echo is idempotent; T27 explicit lock ends the activity window."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import CLEAR, KITCHEN, helper_ts, w_is_none
from .fakes import LOCK, PASSAGE, FakeTTLock
from .ttlock_events import EVENTS, expected_class


async def occupied(hass: HomeAssistant, fake: FakeTTLock) -> None:
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    fake.reset_calls()


@pytest.mark.parametrize("event_id", sorted(EVENTS))
async def test_t4_only_explicit_lock_strings_vacate(hass: HomeAssistant, fake: FakeTTLock, policy, event_id) -> None:
    await policy()
    await occupied(hass, fake)
    fake.event(EVENTS[event_id][1])
    await hass.async_block_till_done()
    clears = [c for c in fake.calls_of("ttlock.configure_passage_mode") if not c["enabled"]]
    if expected_class(event_id) == "EXPLICIT_LOCK":
        assert fake.calls_of("lock.lock") == [{"entity_id": [LOCK]}]
        assert clears == [{"entity_id": [LOCK], "enabled": False}]
        assert hass.states.get(LOCK).state == "locked"
        assert hass.states.get(PASSAGE).state == "off" and w_is_none(hass)
    else:
        assert fake.calls_of("lock.lock") == []
        assert clears == []
    assert fake.calls_of("ttlock.configure_autolock") == []          # armed all along, never touched


async def test_t4_explicit_lock_when_already_locked_only_clears_the_window(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    await occupied(hass, fake)
    fake.set_lock_state("locked")                         # someone locked from inside; the window is still live
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.event("lock by app")
    await hass.async_block_till_done()
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)


async def test_t14_echo_of_own_lock_is_idempotent(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    await occupied(hass, fake)
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.event("lock by app")                             # the cloud echoing HA's own lock command
    await hass.async_block_till_done()
    assert fake.calls == []


async def test_t27_explicit_lock_sets_helper_to_now(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    await occupied(hass, fake)
    hass.states.async_set(KITCHEN, "on")
    await hass.async_block_till_done()
    assert helper_ts(hass) > dt_util.utcnow().timestamp() + 40 * 60
    fake.event("lock by passcode")
    await hass.async_block_till_done()
    assert helper_ts(hass) == pytest.approx(dt_util.utcnow().timestamp(), abs=1)
```

`tests/test_05_settle.py`, whole file (drops the `resting_arm_auto_lock`/`resting_armed_seconds` tests, T9 becomes
"the sensor never suppresses a settle", T13 re-arms because the switch was found off):

```python
"""R3: the timer settles the door; presence and the bedroom pick the policy; nothing ever weakens the lock."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed_exact

from .conftest import BEDROOM, CLEAR, JOACHIM, KITCHEN, LIVING, LOCK_CALL, LUKAS, VACATE, arm, helper_ts, set_helper
from .fakes import LOCK, SWITCH, FakeTTLock

MIN = 60


async def occupied_with_motion(hass: HomeAssistant, fake: FakeTTLock) -> float:
    """Arrive, trigger living-area motion, return the time of that motion."""
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "on")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    fake.reset_calls()
    return dt_util.utcnow().timestamp()


async def test_t6_settle_fires_on_the_time_trigger_at_a_fractional_start(hass, fake: FakeTTLock, policy, freezer) -> None:
    """Production-faithful: the time trigger fires at floor(H); settle_due must be true at that instant (final review I1)."""
    await policy()
    freezer.tick(timedelta(microseconds=654321))           # an arbitrary sub-second phase
    await occupied_with_motion(hass, fake)
    h = helper_ts(hass)
    assert h == int(h)
    freezer.move_to(datetime.fromtimestamp(h, tz=timezone.utc) + timedelta(milliseconds=2))
    async_fire_time_changed_exact(hass, dt_util.utcnow())
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert fake.calls == VACATE


async def test_t6_settles_at_h_and_not_before(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    await clock(44 * MIN)
    assert fake.calls == []
    await clock(2 * MIN)
    assert fake.calls == VACATE
    assert hass.states.get(LOCK).state == "locked" and hass.states.get(SWITCH).state == "on"


async def test_t6_activity_at_h_postpones_until_next_off(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    await clock(40 * MIN)
    hass.states.async_set(LIVING, "on")                   # H pushed to +45 from now
    await hass.async_block_till_done()
    await clock(10 * MIN)
    assert fake.calls_of("lock.lock") == []
    hass.states.async_set(LIVING, "off")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t18_default_policy_locks_and_clears_whoever_is_home(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t24_resting_without_the_bolt_ends_the_window_and_leaves_the_door_free(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == [CLEAR]                          # resting: the window ends, the bolt stays open (D33)
    assert hass.states.get(LOCK).state == "unlocked"
    fake.reset_calls()
    hass.states.async_set(JOACHIM, "not_home")            # H = now + 20
    await hass.async_block_till_done()
    await clock(19 * MIN)
    assert fake.calls == []
    await clock(2 * MIN)
    assert fake.calls == [LOCK_CALL]                      # vacant: bolt; no window left to clear


async def test_t24_person_in_a_zone_inside_the_home_zone_is_present(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "Johanne", {"in_zones": ["zone.johanne", "zone.home"]})
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == [CLEAR]                          # resting: Joachim is on the site
    assert hass.states.get(LOCK).state == "unlocked"


async def test_t24_person_in_a_zone_elsewhere_is_not_present(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "Work", {"in_zones": ["zone.work"]})
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == VACATE                           # vacant: a zone outside the home zone is away


@pytest.mark.parametrize("resting_lock_bolt", [False, True])
async def test_t25_explicit_lock_is_never_weakened_by_a_resting_refresh(hass, fake: FakeTTLock, policy, clock, resting_lock_bolt) -> None:
    await policy(resting_lock_bolt=resting_lock_bolt)
    hass.states.async_set(LUKAS, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    fake.event("lock by lock key")                        # locked, window cleared, armed at 30
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(60 * MIN)                                 # many refreshes while classified resting
    assert fake.calls == []
    assert hass.states.get(SWITCH).attributes["seconds"] == 30


async def test_t19_bedroom_motion_makes_it_resting_when_phones_are_invisible(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    await occupied_with_motion(hass, fake)
    await clock(30 * MIN)
    hass.states.async_set(BEDROOM, "on")                  # going to bed, 15 min before H
    await hass.async_block_till_done()
    hass.states.async_set(BEDROOM, "off")
    await hass.async_block_till_done()
    await clock(16 * MIN)
    assert fake.calls == [CLEAR]                          # resting (no bolt), not vacant


async def test_t20_vacant_needs_bedroom_quiet_for_m(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(BEDROOM, "on")
    await hass.async_block_till_done()
    hass.states.async_set(BEDROOM, "off")                 # bedroom quiet from now, BEFORE the last living-area motion
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)                # H = kitchen-off + 45; bedroom quiet slightly longer
    await clock(46 * MIN)                                 # at H the bedroom has been quiet for M: vacant
    assert fake.calls == VACATE


async def test_t22_bedroom_on_at_h_does_not_postpone_the_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_set(BEDROOM, "on")                  # someone in bed, still moving at H
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == VACATE                           # resting policy (default bolt), not postponed


async def test_t7_motion_only_configuration(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(presence_entities=[], resting_sensors=[])
    await occupied_with_motion(hass, fake)
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t7_presence_only_configuration(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(motion_sensors=[], resting_sensors=[])
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(50 * MIN)                                 # H passed (unlock + 45): resting (Joachim home) = bolt + clear
    assert fake.calls == VACATE
    fake.reset_calls()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(JOACHIM, "not_home")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t8_unavailable_sensors_count_as_inactive(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_set(KITCHEN, "unavailable")
    hass.states.async_set(LIVING, "unavailable")
    hass.states.async_set(BEDROOM, "unavailable")
    hass.states.async_set(JOACHIM, "unavailable")
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t9_the_passage_sensor_never_suppresses_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.set_passage(True)                                # a stale window from before this automation existed
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(46 * MIN)
    assert fake.calls == VACATE                           # locked at H, and the window was cleared
    fake.reset_calls()
    fake.set_passage(False)                               # the old passage_off trigger is gone: nothing happens
    await hass.async_block_till_done()
    assert fake.calls == []


async def test_t13_start_grace_then_safety_net(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    fake.set_lock_state("unlocked")                       # occupied before the restart (its run writes a window)
    fake.set_switch(on=False)                             # and someone had disabled auto-lock in the app
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)   # ...and the restored helper says H is long past
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(110)
    assert fake.calls == []                               # inside the 2-minute grace
    await clock(7 * MIN)                                  # a safety-net tick after the grace
    assert fake.calls == [LOCK_CALL, CLEAR, arm(30)]


async def test_t17_lock_unavailable_at_h_notifies_then_settles_when_back(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    fake.set_lock_state("unavailable")
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == []
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
    fake.set_lock_state("unlocked")                       # gateway back
    await hass.async_block_till_done()
    assert fake.calls == VACATE
    assert len(notifications["dismiss"]) == 1


async def test_t28_missing_helper_never_settles(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_remove("input_datetime.hytta_vacancy")
    await hass.async_block_till_done()
    await clock(60 * MIN)
    assert fake.calls == []
```

`tests/test_06_night.py`: replace the local `VACATE = [...]` constant (two lines) with nothing and change the conftest
import to `from .conftest import KITCHEN, VACATE`; drop `LOCK` from the fakes import. Everything else stays.

`tests/test_07_stale_countdown.py`, whole file:

```python
"""T11 an Auto Lock right after occupying is undone once; not outside the window, not when the window failed, not when disabled."""

from homeassistant.core import HomeAssistant

from .fakes import LOCK, PASSAGE, FakeTTLock


async def arrive(hass: HomeAssistant, fake: FakeTTLock) -> None:
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    fake.reset_calls()


async def test_t11_auto_lock_inside_window_is_undone(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == [{"entity_id": [LOCK]}]
    assert hass.states.get(LOCK).state == "unlocked"


async def test_t11_auto_lock_outside_window_is_left_alone(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(120, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t34_no_unlock_when_the_arrival_window_failed(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=2)   # both runs of the physical unlock die at the write
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "off"
    fake.reset_calls()
    await clock(30, step=30)
    fake.auto_locked()                                    # the countdown relocks; the door must stay locked (D35)
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t11_feature_can_be_disabled(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(stale_countdown_unlock=False)
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t11_undo_does_not_ping_pong(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")                       # the cloud echoing HA's own unlock
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 1
    assert fake.calls_of("ttlock.configure_passage_mode") == []   # the window is live: nothing to write
```

`tests/test_08_label.py`: replace the local `VACATE = [...]` constant with nothing and change the conftest import to
`from .conftest import JOACHIM, KITCHEN, STATE, VACATE`; change the fakes import to `from .fakes import FakeTTLock`.

`tests/test_09_failures.py`, whole file:

```python
"""T12 one guarded retry after 10 s, then a persistent notification plus the notify actions; success dismisses."""

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import set_helper
from .fakes import LOCK, PASSAGE, SWITCH, FakeTTLock


async def occupied(hass: HomeAssistant, fake: FakeTTLock) -> None:
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()


async def test_t12_one_failure_is_retried_silently(hass: HomeAssistant, fake: FakeTTLock, policy, clock, notifications, hooks) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=1)
    fake.event("lock by lock key")
    await clock(25, step=5)                               # 10 s wait timeout + 10 s pause + retry
    assert len(fake.calls_of("lock.lock")) == 2
    assert hass.states.get(LOCK).state == "locked"
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(PASSAGE).state == "off"        # the window was cleared after the retry
    assert notifications["create"] == []
    assert hooks["notify"] == []


async def test_t12_two_failures_notify_and_run_notify_actions(hass: HomeAssistant, fake: FakeTTLock, policy, clock, notifications, hooks) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=2)
    fake.event("lock by lock key")
    await clock(40, step=5)
    assert len(fake.calls_of("lock.lock")) == 2
    assert len(notifications["create"]) == 1
    assert notifications["create"][0].data["notification_id"] == "cabin_auto_lock_lock_hytta"
    assert len(hooks["notify"]) == 1


async def test_t12_later_success_dismisses(hass: HomeAssistant, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=2)
    fake.event("lock by lock key")
    await clock(40, step=5)
    assert len(notifications["create"]) == 1
    fake.event("lock by app")                             # try again, lock now healthy
    await clock(5, step=5)
    assert hass.states.get(LOCK).state == "locked"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t12_retry_is_skipped_when_a_newer_event_arrived(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=1)
    fake.event("lock by lock key")
    await clock(12, step=4)                               # first attempt failed, waiting for the retry
    fake.unlocked_by("unlock by fingerprint", "Joachim") # newer lock event: the household came back
    await clock(30, step=5)
    assert len(fake.calls_of("lock.lock")) == 1           # no retry
    assert hass.states.get(PASSAGE).state == "on"         # occupy won: its run wrote a fresh window


async def test_t12_a_silent_occupy_failure_is_repaired_by_the_safety_net(hass: HomeAssistant, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    fake.fail("ttlock.configure_passage_mode", times=1)   # accepted by the cloud, the lock never got it
    fake.event("unlock by fingerprint", operator="Joachim")
    await clock(15, step=5)                               # the 10 s wait for the sensor times out; no in-run retry (D31)
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert hass.states.get(PASSAGE).state == "off"
    assert notifications["create"] == []
    await clock(90)                                       # the next 5-minute tick repairs it
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 2
    assert hass.states.get(PASSAGE).state == "on"


async def test_t12_stale_notification_is_dismissed_when_the_door_heals_out_of_band(hass: HomeAssistant, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=2)
    fake.event("lock by lock key")
    await clock(40, step=5)
    assert len(notifications["create"]) == 1                # could not secure the door
    assert hass.states.get(PASSAGE).state == "off"         # the clear step still ran
    fake.set_lock_state("locked")                          # someone locked it by hand
    fake.reset_calls()
    fake.event("lock by app")                              # the echo / next explicit lock: nothing left to do
    await hass.async_block_till_done()
    assert fake.calls == []
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t12_safety_net_retries_an_unsecured_door(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=2)
    fake.event("lock by lock key")
    await clock(40, step=5)
    assert len(fake.calls_of("lock.lock")) == 2
    assert len(notifications["create"]) == 1
    await clock(3 * 60)                                    # crosses the next 5-minute safety-net tick, not the one after
    assert len(fake.calls_of("lock.lock")) == 3
    assert hass.states.get(LOCK).state == "locked"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t12_a_queued_settle_never_bolts_a_door_unlocked_meanwhile(hass, fake: FakeTTLock, policy, clock) -> None:
    """A settle queued behind a slow vacate must not act on a stale snapshot (final review I4)."""
    await policy()
    await occupied(hass, fake)
    fake.fail("lock.lock", times=2)
    fake.event("lock by lock key")                        # run A: vacate, parked on its waits
    await clock(5, step=5)
    await set_helper(hass, dt_util.utcnow().timestamp() + 4)   # H in 4 s: run B (the time trigger) queues behind A
    await clock(5, step=5)
    fake.unlocked_by("unlock by fingerprint", "Joachim")  # run C: the household comes back while A is still parked
    await clock(40, step=5)
    assert hass.states.get(LOCK).state == "unlocked"
    # The newer event supersedes both A's own retry (the pre-existing guard: D10) and B's whole
    # settle (final review I4): exactly one lock.lock call is ever made, and C wrote a fresh window.
    assert len(fake.calls_of("lock.lock")) == 1
    assert hass.states.get(PASSAGE).state == "on"


async def test_t17_unavailable_switch_posts_settle_pending_and_makes_no_call(hass: HomeAssistant, fake: FakeTTLock, policy, notifications) -> None:
    await policy()
    await occupied(hass, fake)
    hass.states.async_set(SWITCH, "unavailable")
    await hass.async_block_till_done()
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert len(notifications["create"]) == 1
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
```

Note on the last-but-one test: `set_helper` from the test is a service call, not an automation run; run A already
set H := now at its start, and the time trigger re-arms on the helper change.

- [ ] **Step 2: Run the suite and see the new expectations fail**

Run: `uv run pytest -q -x --deselect tests/test_00_harness.py 2>&1 | tail -30` and then without `-x` to list all.
Expected RED: every test of `test_10_window.py`; `test_01`/`test_03`/`test_04`/`test_07` (they now expect passage
writes and an armed switch); `test_05`/`test_06`/`test_08`/`test_09` (they expect `CLEAR` instead of a re-arm). The
first failing assertion is `assert fake.calls_of("ttlock.configure_passage_mode") == [...]` (`[] != [...]`). Also
the `policy` fixture teardown raises `the automation disabled auto-lock (D32 forbids it)` on every occupied test.
Paste the summary line (`N failed, M passed, K errors`) into the report.

- [ ] **Step 3: Implement — replace everything from `mode: queued` to the end of `automation/cabin_auto_lock.yaml`**

Also update the blueprint's `description:` (top of the file) to:

```yaml
  description: >-
    Keeps a TTLock door free while the cabin is in use and secures it when the cabin settles,
    so nobody enters the code more than once per visit.

    OCCUPIED = the lock holds a passage window from the arrival until the vacancy timer plus a
    slack: every unlock stays unlocked, and if Home Assistant dies the lock's own firmware locks
    the door when the window ends (at the latest 23:59, or at the night time). Auto-lock stays
    armed at all times. RESTING = the household is here but quiet: the window ends and the bolt
    follows the resting policy. VACANT = nobody is here: bolt locked, no window. An explicit lock
    (keypad lock key, app, dashboard, voice) vacates at once. Two input_datetime helpers make the
    timers restart-proof. Enabling this blueprint takes over the lock's passage-mode schedule.
    Design and decisions: docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md and
    docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md
    in github.com/jmgiaever/home-assistant-blueprints.
```

The body (this is the whole file below the `input:` section after Task 2; Tasks 3 and 4 change only the blocks they
name):

```yaml
mode: queued
max: 100
max_exceeded: silent

triggers:
  - id: activity_motion
    trigger: state
    entity_id: !input motion_sensors
    from: ["on", "off"]
    to: ["on", "off"]
  - id: activity_presence
    trigger: state
    entity_id: !input presence_entities
    not_from: ["unavailable", "unknown"]
    not_to: ["unavailable", "unknown"]
  - id: lock_event
    trigger: state
    entity_id: !input last_trigger_sensor
    not_from: ["unavailable", "unknown"]
    not_to: ["unavailable", "unknown"]
  - id: unlock_state
    trigger: state
    entity_id: !input lock_entity
    from: ["locked", "locking", "unlocking"]
    to: "unlocked"
  - id: vacancy_time
    trigger: time
    at: !input vacancy_helper
  - id: lock_available
    trigger: state
    entity_id: !input lock_entity
    from: "unavailable"
  - id: safety_net
    trigger: time_pattern
    minutes: "/5"
  - id: ha_start
    trigger: homeassistant
    event: start
  - id: night
    trigger: time
    at: !input night_time

variables:
  lock_entity: !input lock_entity
  last_trigger_sensor: !input last_trigger_sensor
  auto_lock_switch: !input auto_lock_switch
  last_operator_sensor: !input last_operator_sensor
  passage_mode_sensor: !input passage_mode_sensor
  vacancy_helper: !input vacancy_helper
  passage_helper: !input passage_helper
  motion_delay: !input motion_delay
  presence_delay: !input presence_delay
  passage_slack: !input passage_slack
  armed_seconds: !input armed_seconds
  resting_lock_bolt: !input resting_lock_bolt
  motion_sensors: !input motion_sensors
  resting_sensors: !input resting_sensors
  presence_entities: !input presence_entities
  trusted_operators: !input trusted_operators
  night_enabled: !input night_enabled
  night_time: !input night_time
  stale_countdown_unlock: !input stale_countdown_unlock
  stale_countdown_window: !input stale_countdown_window
  state_select: !input state_select
  notification_id: "cabin_auto_lock_{{ lock_entity | replace('.', '_') }}"
  window_notification_id: "cabin_auto_lock_{{ lock_entity | replace('.', '_') }}_window"
  event_is_fresh: "{{ (trigger.from_state is not none and trigger.to_state is not none) if trigger.from_state is defined else true }}"
  event_value: >-
    {{ (trigger.to_state.state | lower) if (trigger.id == 'lock_event' and trigger.to_state is not none) else '' }}
  previous_value: >-
    {{ (trigger.from_state.state | lower) if (trigger.id == 'lock_event' and trigger.from_state is not none) else '' }}
  is_unlock_event: "{{ 'unlock' in event_value and not (event_value is search('fail|try to|expired|passage')) }}"
  is_explicit_lock: "{{ (event_value is match('^(lock by|lock with|locked via)')) and 'fail' not in event_value }}"
  is_auto_lock: "{{ event_value == 'auto lock' }}"
  previous_was_unlock: "{{ 'unlock' in previous_value and not (previous_value is search('fail|try to|expired|passage')) }}"
  occupy_requested: "{{ (trigger.id == 'lock_event' and is_unlock_event and event_is_fresh) or trigger.id == 'unlock_state' }}"
  operator_trusted: >-
    {{ (trusted_operators | count == 0)
       or (last_operator_sensor != ''
           and (states(last_operator_sensor) | lower | trim) in (trusted_operators | map('lower') | map('trim') | list)) }}
  h_ts: "{{ state_attr(vacancy_helper, 'timestamp') | float(0) }}"
  helper_ok: "{{ state_attr(vacancy_helper, 'timestamp') is not none }}"
  now_ts: "{{ now().timestamp() }}"
  event_marker: "{{ expand(last_trigger_sensor) | map(attribute='last_changed') | map('string') | first | default('') }}"
  activity_on: "{{ expand(motion_sensors) | selectattr('state', 'eq', 'on') | list | count > 0 }}"
  persons_present: >-
    {%- set ns = namespace(present=false) -%}
    {%- for s in expand(presence_entities) -%}
      {%- if s.state == 'home' or 'zone.home' in (s.attributes.in_zones | default([])) -%}
        {%- set ns.present = true -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.present }}
  presence_push: >-
    {%- set on_site = namespace(before=false, after=false) -%}
    {%- if trigger.id == 'activity_presence' and trigger.from_state is not none and trigger.to_state is not none -%}
      {%- set on_site.before = trigger.from_state.state == 'home' or 'zone.home' in (trigger.from_state.attributes.in_zones | default([])) -%}
      {%- set on_site.after = trigger.to_state.state == 'home' or 'zone.home' in (trigger.to_state.attributes.in_zones | default([])) -%}
    {%- endif -%}
    {{ on_site.before or on_site.after }}
  resting_recent: >-
    {%- set ns = namespace(recent=false) -%}
    {%- for s in expand(resting_sensors) -%}
      {%- if s.state == 'on' or (s.state == 'off' and (now() - s.last_changed).total_seconds() < motion_delay * 60) -%}
        {%- set ns.recent = true -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.recent }}
  classification: "{{ 'resting' if (persons_present or resting_recent) else 'vacant' }}"
  automation_age: "{{ (now() - as_datetime(this.last_changed)).total_seconds() }}"
  settle_trigger: "{{ trigger.id in ['vacancy_time', 'lock_available', 'safety_net'] }}"
  settle_due: >-
    {{ settle_trigger and helper_ok and now_ts >= h_ts and not activity_on and automation_age >= 120 }}

actions:
  # ---- timer push (R0, R1) ----
  - variables:
      push_delay_minutes: >-
        {%- if trigger.id == 'activity_motion' or (occupy_requested and operator_trusted) -%}{{ motion_delay }}
        {%- elif presence_push -%}{{ presence_delay }}
        {%- else -%}0{%- endif -%}
      push_ts: "{{ (now_ts + (push_delay_minutes | float(0)) * 60) | round(0, 'ceil') | int }}"
  - if:
      - condition: template
        value_template: "{{ (push_delay_minutes | float(0)) > 0 and event_is_fresh and push_ts > h_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ push_ts }}"
  # ---- window state (D29) and geometry (D30), read at execution time: a queued run must not act on its
  #      trigger-time snapshot (a run ahead of it may have opened or cleared the window meanwhile) ----
  - variables:
      w_ts: "{{ state_attr(passage_helper, 'timestamp') | float(0) }}"
      w_none: "{{ w_ts < 978307200 }}"
      live: "{{ is_state(passage_mode_sensor, 'on') }}"
      h_now: "{{ state_attr(vacancy_helper, 'timestamp') | float(0) }}"
      start_ts: "{{ (now_ts // 60 * 60) | int }}"
      end_raw_ts: "{{ (((h_now + passage_slack * 60) / 60) | round(0, 'ceil') * 60) | int }}"
      day_end_ts: "{{ today_at('23:59:00').timestamp() | int }}"
      night_ts: "{{ today_at(night_time).timestamp() | int }}"
      end_ts: >-
        {%- set e = [end_raw_ts, day_end_ts] | min -%}
        {{ ([e, night_ts] | min) if (night_enabled and night_ts > now_ts) else e }}
      start_hhmm: "{{ start_ts | timestamp_custom('%H:%M', true) }}"
      end_hhmm: "{{ end_ts | timestamp_custom('%H:%M', true) }}"
      today_key: "{{ ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'][now().isoweekday() - 1] }}"
      extend: "{{ h_now > w_ts and end_ts > w_ts }}"
      repair: "{{ not w_none and not live and now_ts < w_ts }}"
      night_ended_window: "{{ night_enabled and now_ts >= night_ts and w_ts <= night_ts }}"
      window_due: >-
        {%- if occupy_requested and operator_trusted and event_is_fresh -%}{{ w_none or extend or repair }}
        {%- elif trigger.id == 'safety_net' -%}{{ automation_age >= 120 and now_ts < h_now and not w_none and not night_ended_window and (extend or repair) }}
        {%- else -%}{{ false }}{%- endif -%}
  # ---- write the window (R1 opens, extends or repairs; the safety net extends or repairs); W is recorded BEFORE the call (D29) ----
  - if:
      - condition: template
        value_template: "{{ window_due and end_ts > start_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ passage_helper }}"
        data:
          timestamp: "{{ end_ts }}"
      - action: ttlock.configure_passage_mode
        target:
          entity_id: "{{ lock_entity }}"
        data:
          enabled: true
          auto_unlock: false
          all_day: false
          start_time: "{{ start_hhmm }}"
          end_time: "{{ end_hhmm }}"
          days:
            - "{{ today_key }}"
        continue_on_error: true
      - wait_template: "{{ is_state(passage_mode_sensor, 'on') }}"
        timeout: "00:00:10"
        continue_on_timeout: true
  # ---- policy selection (R2, R3, R4) ----
  - variables:
      policy: >-
        {%- if trigger.id == 'lock_event' and is_explicit_lock and event_is_fresh -%}vacant
        {%- elif trigger.id == 'night' and night_enabled -%}vacant
        {%- elif settle_due -%}{{ classification }}
        {%- else -%}none{%- endif -%}
  # ---- explicit lock ends activity (R2) ----
  - if:
      - condition: template
        value_template: "{{ trigger.id == 'lock_event' and is_explicit_lock and event_is_fresh and h_ts > now_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ now_ts }}"
  # ---- apply policy (strengthen-only, idempotent, guarded retry): bolt, then end the window, then re-arm if off ----
  - if:
      - condition: template
        value_template: >-
          {{ policy != 'none'
             and (expand(last_trigger_sensor) | map(attribute='last_changed') | map('string') | first | default('')) == event_marker }}
    then:
      - variables:
          want_lock: "{{ policy == 'vacant' or resting_lock_bolt }}"
          need_lock: "{{ want_lock and not is_state(lock_entity, 'locked') }}"
          clear_due: "{{ not w_none or live }}"
          need_arm: "{{ is_state(auto_lock_switch, 'off') }}"
          pending_work: "{{ need_lock or need_arm or not w_none or live }}"
      - choose:
          - conditions:
              - condition: template
                value_template: >-
                  {{ pending_work and (is_state(lock_entity, 'unavailable') or is_state(auto_lock_switch, 'unavailable')
                     or is_state(passage_mode_sensor, 'unavailable')) }}
            sequence:
              - action: persistent_notification.create
                data:
                  notification_id: "{{ notification_id }}"
                  title: "Cabin auto-lock: settle pending"
                  message: "{{ lock_entity }} or its auto-lock switch is unreachable. The door will be secured as soon as the lock is back."
        default:
          - if:
              - condition: template
                value_template: "{{ need_lock }}"
            then:
              - action: lock.lock
                target:
                  entity_id: "{{ lock_entity }}"
                continue_on_error: true
              - wait_template: "{{ is_state(lock_entity, 'locked') }}"
                timeout: "00:00:10"
                continue_on_timeout: true
              - if:
                  - condition: template
                    value_template: "{{ not wait.completed }}"
                then:
                  - delay: "00:00:10"
                  # retry only if no newer lock event arrived during the wait and the pause
                  - if:
                      - condition: template
                        value_template: "{{ (expand(last_trigger_sensor) | map(attribute='last_changed') | map('string') | first | default('')) == event_marker }}"
                    then:
                      - action: lock.lock
                        target:
                          entity_id: "{{ lock_entity }}"
                        continue_on_error: true
                      - wait_template: "{{ is_state(lock_entity, 'locked') }}"
                        timeout: "00:00:10"
                        continue_on_timeout: true
          # end the window; W is forgotten only AFTER the call returned (D29)
          - if:
              - condition: template
                value_template: "{{ clear_due }}"
            then:
              - action: ttlock.configure_passage_mode
                target:
                  entity_id: "{{ lock_entity }}"
                data:
                  enabled: false
                continue_on_error: true
              - wait_template: "{{ is_state(passage_mode_sensor, 'off') }}"
                timeout: "00:00:10"
                continue_on_timeout: true
              - action: input_datetime.set_datetime
                target:
                  entity_id: "{{ passage_helper }}"
                data:
                  datetime: "2000-01-01 00:00:00"
          - if:
              - condition: template
                value_template: "{{ need_arm }}"
            then:
              - action: ttlock.configure_autolock
                target:
                  entity_id: "{{ lock_entity }}"
                data:
                  enabled: true
                  seconds: "{{ armed_seconds | int }}"
                continue_on_error: true
              - wait_template: "{{ is_state(auto_lock_switch, 'on') }}"
                timeout: "00:00:10"
                continue_on_timeout: true
              - if:
                  - condition: template
                    value_template: "{{ not wait.completed }}"
                then:
                  - delay: "00:00:10"
                  - if:
                      - condition: template
                        value_template: "{{ (expand(last_trigger_sensor) | map(attribute='last_changed') | map('string') | first | default('')) == event_marker }}"
                    then:
                      - action: ttlock.configure_autolock
                        target:
                          entity_id: "{{ lock_entity }}"
                        data:
                          enabled: true
                          seconds: "{{ armed_seconds | int }}"
                        continue_on_error: true
                      - wait_template: "{{ is_state(auto_lock_switch, 'on') }}"
                        timeout: "00:00:10"
                        continue_on_timeout: true
          - variables:
              superseded: "{{ (expand(last_trigger_sensor) | map(attribute='last_changed') | map('string') | first | default('')) != event_marker }}"
              secure_failed: >-
                {{ not superseded and ((need_lock and not is_state(lock_entity, 'locked'))
                   or (need_arm and not is_state(auto_lock_switch, 'on'))
                   or (clear_due and is_state(passage_mode_sensor, 'on'))) }}
          - choose:
              - conditions:
                  - condition: template
                    value_template: "{{ secure_failed }}"
                sequence:
                  - action: persistent_notification.create
                    data:
                      notification_id: "{{ notification_id }}"
                      title: "Cabin auto-lock: could not secure the door"
                      message: >-
                        {{ lock_entity }} could not be
                        {{ 'locked' if (need_lock and not is_state(lock_entity, 'locked'))
                           else ('armed' if (need_arm and not is_state(auto_lock_switch, 'on')) else 'cleared of its passage window') }}.
                        Check the TTLock gateway and cloud.
                  - sequence: !input notify_actions
              - conditions:
                  - condition: template
                    value_template: "{{ not superseded }}"
                sequence:
                  - action: persistent_notification.dismiss
                    data:
                      notification_id: "{{ notification_id }}"
  # ---- stale countdown (R5): the window write does not cancel a running countdown; undo it once (D35) ----
  - if:
      - condition: template
        value_template: >-
          {{ trigger.id == 'lock_event' and is_auto_lock and event_is_fresh and stale_countdown_unlock
             and is_state(passage_mode_sensor, 'on') and previous_was_unlock
             and (now() - trigger.from_state.last_changed).total_seconds() < stale_countdown_window }}
    then:
      - action: lock.unlock
        target:
          entity_id: "{{ lock_entity }}"
        continue_on_error: true
  # ---- label (projection; never read by the door rules) ----
  - if:
      - condition: template
        value_template: "{{ state_select != '' }}"
    then:
      - variables:
          label: >-
            {%- set h = state_attr(vacancy_helper, 'timestamp') | float(0) -%}
            {{ 'occupied' if now().timestamp() < h else ('resting' if (persons_present or resting_recent) else 'vacant') }}
      - if:
          - condition: template
            value_template: "{{ not is_state(state_select, label) }}"
        then:
          - action: input_select.select_option
            target:
              entity_id: "{{ state_select }}"
            data:
              option: "{{ label }}"
            continue_on_error: true
          - if:
              - condition: template
                value_template: "{{ is_state(state_select, label) }}"
            then:
              - choose:
                  - conditions: "{{ label == 'occupied' }}"
                    sequence: !input on_occupied
                  - conditions: "{{ label == 'resting' }}"
                    sequence: !input on_resting
                  - conditions: "{{ label == 'vacant' }}"
                    sequence: !input on_vacant
```

Ruling (2026-09-23 02:10, Task 2 fix round 1): a bare `false` in a Jinja branch renders as the string `false`,
which HA's native-type parser cannot turn into a boolean (only `False`/`True` parse), so it is truthy; every
boolean-valued branch must emit `{{ false }}` / `{{ true }}` (rendered `False`/`True`). Numbers (`0`) and plain
words (`none`, `vacant`) in the other branches are unaffected. Verified against the engine in the scratch check.

Ruling (2026-09-23 02:25, Task 2 fix round 2): `w_ts`, `w_none` and `live` are action-level variables (read when the
run executes), never automation-level ones (read when the run triggers): in queued mode a run can wait behind a
vacate that clears the window or an unlock that opens one, and a trigger-time snapshot would make it write nothing
(or the wrong thing). Same hazard class as the lock-event marker guard (base final review I4). Residual, parked for
the whole-branch review: `h_ts`, `now_ts` and `activity_on` in `settle_due` and in the push condition are still
trigger-time values (pre-existing in the base design).

Ruling (2026-09-23 02:35, Task 2 fix round 3): at the night minute the night clamp on `end_ts` lapses in the same
instant R4 fires; a safety-net tick coinciding with it (any night time on a 5-minute boundary) would extend the window
R4 is about to end. `night_ended_window` = night enabled, the night time has come, and the recorded W ends at or
before it; the tick (and, from Task 3, R0) never write while it holds. R1 stays ungated: a credentialed unlock after
the night lock re-occupies with a window clamped to 23:59 (D30). The guard also stops a rewrite after a night vacate
that died at the bolt (W kept), where the firmware has already locked at W.

Notes for the implementer:
- Jinja precedence: in `end_raw_ts` the filter `| round(0, 'ceil')` binds to the parenthesised division before
  `* 60`; keep the parentheses exactly.
- `timestamp_custom('%H:%M', true)` renders local time; `today_at()` returns today's local datetime; both use HA's
  time zone (US/Pacific in the harness), so the fake's `dt_util.now()` agrees.
- The `days:` list item is a template; HA renders templates inside lists in service data.
- Do not add a retry to the passage write (D31/D38); do not touch `continue_on_error: true` (it still matters for
  `HomeAssistantError`s such as an unavailable entity).

- [ ] **Step 4: Run the suite and see it pass**

Run: `uv run pytest -q` — expected `… passed` with no failures, no xfails left and no teardown errors (the fixture's
D32 assertion now guards every test that occupies the cabin). Report the exact count (Task 1 ended at 151 passed +
5 xfailed; this task rewrites those and adds ten in `test_10_window.py`). Then `uv run ruff check .`.

- [ ] **Step 5: Commit**

```bash
git add automation/cabin_auto_lock.yaml tests
git commit -m "feat(cabin-auto-lock): occupied = a passage window in the lock; auto-lock never disarmed (D28–D35)"
```

---

### Task 3: R0 extends the window; repair after a failed extension

**Why:** amendment §4.2 (write rule, callers table), D31 (cadence), D38 (rate by structure), scenario 12 (midnight).
R0 extends an existing window only when *H* passed *W* and the new end is later; it never opens one. The 5-minute
tick's extend/repair branch already exists (Task 2); this task pins the whole cadence with tests.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (the window-geometry block and one notification message)
- Create: `tests/test_11_extension.py`

**Interfaces:**
- Consumes: Task 2's `extend`, `repair`, `w_none`, `h_now`, `automation_age` variables and the write block.
- Produces: the final `window_due` with three branches (R1, R0, safety net); R0's is the new one.

- [ ] **Step 0: The geometry block reads the clock at execution time (Task 2 review, minor 1–4)**

Ruling (2026-09-23 02:55): `now_ts` is a trigger-time value; a queued run parked across a minute or day boundary would
write `start` from the old minute (an inverted window after midnight). The whole geometry block therefore uses one
execution-time clock `exec_ts`. `repair` requires the sensor to read `off` (an `unavailable` sensor must not cost a
cloud write every 5 minutes). The "settle pending" message names the sensor. Apply these exact edits to
`automation/cabin_auto_lock.yaml`:

1. First entry of the window-geometry `variables:` step (before `w_ts`):

```yaml
      exec_ts: "{{ now().timestamp() }}"
```

2. `start_ts: "{{ (now_ts // 60 * 60) | int }}"` → `start_ts: "{{ (exec_ts // 60 * 60) | int }}"`
3. In `end_ts`: `(night_enabled and night_ts > now_ts)` → `(night_enabled and night_ts > exec_ts)`
4. `repair: "{{ not w_none and not live and now_ts < w_ts }}"` →
   `repair: "{{ not w_none and is_state(passage_mode_sensor, 'off') and exec_ts < w_ts }}"`
5. `night_ended_window: "{{ night_enabled and now_ts >= night_ts and w_ts <= night_ts }}"` →
   `night_ended_window: "{{ night_enabled and exec_ts >= night_ts and w_ts <= night_ts }}"`
6. In the safety-net branch of `window_due`: `now_ts < h_now` → `exec_ts < h_now` (Step 3 below shows the whole
   final variable; apply it there).
7. The "settle pending" message: `"{{ lock_entity }} or its auto-lock switch is unreachable. The door will be secured as soon as the lock is back."` →
   `"{{ lock_entity }}, its auto-lock switch or its passage-mode sensor is unreachable. The door will be secured as soon as the lock is back."`

Run `uv run pytest -q` after Step 0: still all green (no test observes the difference yet; the new tests below do).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_11_extension.py`:

```python
"""Task 3: R0 extends once per slack, never opens; the tick extends/repairs; midnight reopens the clamped window (D31, D38)."""

from .conftest import KITCHEN, LIVING, LOCK_CALL, at, local_ts, open_data, w_ts
from .fakes import PASSAGE, FakeTTLock


async def test_t39b_no_repair_while_the_passage_sensor_is_unavailable(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the lock dropped off the gateway mid-stay
    await hass.async_block_till_done()
    await clock(11 * MIN)                                 # two safety-net ticks: no cloud writes into the void
    assert fake.calls == []
    fake.set_passage(False)                               # back, and the lock lost its window
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the next tick repairs it once
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"

MIN = 60


async def test_t29_pushes_inside_the_slack_do_not_write_and_the_first_push_past_w_does(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W = 15:19
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(10 * MIN)                                 # 14:28:30
    hass.states.async_set(KITCHEN, "on")                  # H = 15:13:31 < W: no write
    await hass.async_block_till_done()
    assert fake.calls == []
    await clock(6 * MIN)                                  # 14:34:30
    hass.states.async_set(KITCHEN, "off")                 # H = 15:19:31 > W: extend to ceil(15:34:31) = 15:35
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:34", "15:35", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 35)
    assert fake.window["start_time"] == "14:34"           # T36: start is recomputed at every write


async def test_t29_presence_pushes_extend_too(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    from .conftest import JOACHIM
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by passcode", "Lukas")       # W = 15:19
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(41 * MIN)                                 # 14:59:30; H = 15:03:31 still ahead
    hass.states.async_set(JOACHIM, "home", {"in_zones": ["zone.home"]})   # arrival: H = 15:19:31 > W
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:59", "15:35", "wed")]


async def test_t38_r0_never_opens_a_window_after_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(46 * MIN)                                 # settled: locked, window cleared, W none
    fake.reset_calls()
    hass.states.async_set(LIVING, "on")                   # a guest without a code moves inside, or a false trigger
    await hass.async_block_till_done()
    hass.states.async_set(LIVING, "off")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "off"


async def test_t30b_after_the_2359_clamp_the_next_day_reopens_the_window(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W clamped to 23:59; the firmware locks at 23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 00:00:30 Thursday; the 00:00 tick sees H = 00:28:31 > W
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "00:44", "thu")]
    await clock(5 * MIN)                                  # 00:05:30
    hass.states.async_set(KITCHEN, "on")                  # H = 00:50:31 > W = 00:44: extend
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "00:44", "thu"),
                                                             open_data("00:05", "01:06", "thu")]


async def test_t30c_r0_and_the_tick_never_extend_a_window_the_night_rule_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W clamped to 23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("lock.lock", times=1)                   # the night vacate dies at the bolt: W is kept
    await clock(37 * MIN)                                 # 23:00:30: R4 ran and died; the coincident tick wrote nothing
    assert fake.calls == [LOCK_CALL]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    hass.states.async_set(KITCHEN, "on")                  # H = 23:45:31 > W and the 23:59 clamp > W: extend would be true
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the 23:05 tick
    assert fake.calls == [LOCK_CALL]                      # neither R0 nor the tick reopened a window the night rule ended


async def test_t39_a_failed_extension_is_repaired_by_the_tick_once_the_lock_window_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy(passage_slack=60)                        # 14:18:30; W = ceil(15:03:31 + 60 min) = 16:04
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 16, 4)
    fake.reset_calls()
    for _ in range(4):                                    # motion at 14:33, 14:48, 15:03, 15:18: H ≤ 16:03:31 < W
        await clock(15 * MIN)
        hass.states.async_set(KITCHEN, "on")
        await hass.async_block_till_done()
        hass.states.async_set(KITCHEN, "off")
        await hass.async_block_till_done()
    assert fake.calls == []
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(2 * MIN + 30)                             # 15:21:00
    hass.states.async_set(KITCHEN, "on")                  # H = 16:06:00 > W: extension → the run dies at the call
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert w_ts(hass) == local_ts(2026, 9, 23, 17, 7)    # H = 16:06:01, end = ceil(17:06:01); W recorded before the call (D29)
    assert hass.states.get(PASSAGE).state == "on"         # the lock still holds the old window (14:18–16:04)
    await clock(9 * MIN)                                  # 15:30:00: motion keeps H ≤ W, so no extension …
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    for _ in range(3):                                    # … through 15:45, 16:00, 16:15
        await clock(15 * MIN)
        hass.states.async_set(KITCHEN, "on")
        await hass.async_block_till_done()
        hass.states.async_set(KITCHEN, "off")
        await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    fake.refresh_passage()                                # 16:15: the lock's window ended at 16:04 (a poll notices)
    assert hass.states.get(PASSAGE).state == "off"
    hass.states.async_set(KITCHEN, "on")                  # R0 has no repair path
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    await clock(5 * MIN)                                  # 16:20:00 tick: not live and now < W → repair
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("16:20", "18:01", "wed")   # H = 17:00:31 from the 16:15:30 motion
    assert hass.states.get(PASSAGE).state == "on"
```

Timing of the last test: `at(14, 15)` gives 14:18:30.123 after the grace; the four `clock(15 * MIN)` steps land the
motions at 14:33:30, 14:48:30, 15:03:30 and 15:18:30 (H after the last = 16:03:31 < W = 16:04:00, so no extension);
`clock(2 * MIN + 30)` lands at 15:21:00.123, so H = 16:06:01 and end = ceil(17:06:01 to the minute) = 17:07:00; the
motions at 15:45:30, 16:00:30 and 16:15:30 keep H ≤ 17:00:31 < 17:07; the 16:20:00 tick repairs with end =
ceil(17:00:31 + 60 min) = 18:01.

- [ ] **Step 2: Run the new tests and see the right ones fail**

Run: `uv run pytest tests/test_11_extension.py -q`
Expected: `test_t29_*` (both), `test_t30b_*` (its 00:05 motion extension; the 00:00 tick reopen already works) and
`test_t39_*` (its 15:21 extension) FAIL because R0 never writes (`fake.calls == []` where a write is expected);
`test_t38_r0_never_opens_*` and `test_t30c_*` pass already (no R0 branch = no R0 write); `test_t39b_*` FAILS
before Step 0's `repair` change and passes after it (run it before and after Step 0 and record both). Paste the
failing assertions.

- [ ] **Step 3: Implement — the R0 branch of `window_due`**

Replace the `window_due` variable in the window-geometry block with (the middle branch is new):

```yaml
      window_due: >-
        {%- if occupy_requested and operator_trusted and event_is_fresh -%}{{ w_none or extend or repair }}
        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and not night_ended_window and extend }}
        {%- elif trigger.id == 'safety_net' -%}{{ automation_age >= 120 and exec_ts < h_now and not w_none and not night_ended_window and (extend or repair) }}
        {%- else -%}{{ false }}{%- endif -%}
```

- [ ] **Step 4: Run the whole suite and see it pass**

Run: `uv run pytest -q`, then `uv run ruff check .`. Expected: all green; T37 (second unlock during a live window)
and T38 still pass, which shows the R0 branch cannot open a window and the R1 branch cannot double-write.

- [ ] **Step 5: Commit**

```bash
git add automation/cabin_auto_lock.yaml tests/test_11_extension.py
git commit -m "feat(cabin-auto-lock): R0 extends the window once per slack; geometry on the execution clock; no repair while unavailable (D31, D38)"
```

---

### Task 4: Failure handling — raise semantics, the arrival-window notification, the boot clear

**Why:** amendment §4.4, §4.6, D29 (order of writes under a dying run), D36 (boot clear), D37 (lazy notification).
A TTLock call that raises kills the run; the design must be correct for a run that dies at any call, and the next
run (motion, unlock or the 5-minute tick) must be able to finish the job.

Rulings (2026-09-23 03:40, Task 4 fix round 1): (a) the window-notification dismiss runs only in a run that started
with a *stale* window (W recorded, sensor off) and ended with it live or forgotten — `window_stale` — never on an
ordinary tick (a dismiss on every tick was noise and broke exact-list assertions). (b) The boot clear is keyed to a
real HA start: the `ha_start` run (the `homeassistant: start` trigger fires only while HA is starting, never on a
reload or in the harness) records a **boot mark** in the passage helper (`2000-07-01 00:00:00`, still "none" for
every other rule); the first settle that sees the mark ends the window unconditionally and forgets it; while the lock
is unreachable the clear is **deferred** (the mark stays), not skipped. Amendment D36 is amended accordingly.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (three variables, one action block before the write, `clear_due`, one
  action block at the end)
- Create: `tests/test_12_window_failures.py`, `tests/test_13_boot_clear.py`

**Interfaces:**
- Consumes: Task 1's `raise_on()` and `helper_at_call`; Task 3's `window_due`.
- Produces: action-level variables `w_changed_ts`, `window_stale`, `boot_pending`, `window_failed`; the ha_start marking step; the notification id `<notification_id>_window`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_12_window_failures.py`:

```python
"""Task 4: a raising passage write leaves W recorded and the sensor off; the tick repairs and notifies (D29, D37)."""

from .conftest import CLEAR, KITCHEN, STATE, VACATE, at, local_ts, open_data, w_is_none, w_ts
from .fakes import LOCK, PASSAGE, FakeTTLock

MIN = 60
WINDOW_NOTIFICATION = "cabin_auto_lock_lock_hytta_window"


async def test_t31_a_raising_arrival_write_is_repaired_by_the_tick_with_a_notification(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")   # one run: it dies at the write
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "15:19", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 19)   # W was recorded before the call (D29)
    assert hass.states.get(PASSAGE).state == "off"
    assert notifications["create"] == []                  # too early to call it a failure (< 30 s)
    assert hass.states.get(STATE).state == "vacant"       # the label step is after the write: deferred to the next run
    hass.states.async_set(KITCHEN, "on")                  # +0 s: H unchanged, no write, no notification, label fixed
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert notifications["create"] == []
    assert hass.states.get(STATE).state == "occupied" and len(hooks["on_occupied"]) == 1
    await clock(70, step=70)                              # 14:19:40
    hass.states.async_set(KITCHEN, "off")                 # H = 15:04:41 < W: no write; the failure is 70 s old → notify
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert [c.data["notification_id"] for c in notifications["create"]] == [WINDOW_NOTIFICATION]
    assert hooks["notify"] == []                          # notify actions run only from the safety-net tick
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(20, step=20)                              # the 14:20:00 tick: notify, then repair (raises again)
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("14:20", "15:20", "wed")
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 20)   # H = 15:04:41 + 15 min, ceiled
    assert hass.states.get(PASSAGE).state == "off"
    assert len(hooks["notify"]) == 1
    assert notifications["dismiss"] == []
    await clock(5 * MIN)                                  # the 14:25:00 tick: notify, repair succeeds, dismiss
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("14:25", "15:20", "wed")
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 3
    assert hass.states.get(PASSAGE).state == "on"
    assert len(hooks["notify"]) == 2
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == [WINDOW_NOTIFICATION]


async def test_t31_the_dismiss_runs_when_an_unlock_repairs_the_window(hass, fake: FakeTTLock, policy, clock, freezer, notifications) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    await clock(60, step=60)
    hass.states.async_set(KITCHEN, "on")                  # 60 s later: the notification appears
    await hass.async_block_till_done()
    assert [c.data["notification_id"] for c in notifications["create"]] == [WINDOW_NOTIFICATION]
    fake.event("unlock by passcode", operator="Lukas")   # the next unlock repairs it (R1's repair path) and dismisses
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == [WINDOW_NOTIFICATION]


async def test_t32_a_raising_clear_keeps_w_and_the_next_tick_retries(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.helper_at_call.clear()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE                           # the clear was attempted (recorded), then the run died
    assert hass.states.get(LOCK).state == "locked"
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 15, 19)]
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 19)   # W is kept: forgotten only after the call returned (D29)
    assert hass.states.get(PASSAGE).state == "on"         # the lock still holds the window
    await clock(5 * MIN)                                  # the 15:05:00 tick retries the clear
    assert fake.calls == VACATE + [CLEAR]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(STATE).state == "vacant"


async def test_t32_a_silent_clear_failure_notifies_and_the_next_tick_retries(hass, fake: FakeTTLock, policy, clock, freezer, notifications) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.fail("ttlock.configure_passage_mode", times=1)   # the cloud accepts, the lock keeps its window
    await clock(46 * MIN)
    await clock(15, step=5)                               # the 10 s wait for the sensor times out
    assert fake.calls == VACATE
    assert w_is_none(hass)                                # the call returned: W forgotten, the sensor says otherwise
    assert hass.states.get(PASSAGE).state == "on"
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: could not secure the door"
    assert "cleared of its passage window" in notifications["create"][0].data["message"]
    await clock(5 * MIN)                                  # the tick sees the sensor on: clear again
    assert fake.calls == VACATE + [CLEAR]
    assert hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t34_r5_stays_silent_after_a_raising_arrival_write(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls == []                               # no unlock: the door stays locked (fail towards locked)
```

Create `tests/test_13_boot_clear.py`:

```python
"""Task 4: after an HA start the first settle ends the window unconditionally, once; deferred while unreachable (D36)."""

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.util import dt as dt_util

from .conftest import CLEAR, PASSAGE_HELPER, set_helper, w_is_none, w_ts
from .fakes import FakeTTLock

MIN = 60
BOOT_MARK = "2000-07-01 00:00:00"      # what the ha_start run records; "none" for every other rule (< 2001)


async def set_boot_mark(hass) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": PASSAGE_HELPER, "datetime": BOOT_MARK}, blocking=True)


def has_boot_mark(hass) -> bool:
    return 950000000 < w_ts(hass) < 978307200


async def test_t33_the_first_settle_after_an_ha_start_clears_a_window_ha_had_forgotten(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)
    fake.set_passage(True)                                # HA died with a window live and lost its last helper write
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(110)
    assert fake.calls == []                               # inside the 2-minute grace
    await clock(7 * MIN)                                  # the first settle tick after the load
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)
    await clock(10 * MIN)                                 # later ticks: nothing to do
    assert fake.calls == [CLEAR]


async def test_t33_the_boot_clear_is_unconditional(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)                             # sensor off: HA cannot know what the lock holds
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == [CLEAR]                          # one cloud write per start
    assert w_is_none(hass)
    await clock(10 * MIN)
    assert fake.calls == [CLEAR]


async def test_t33_the_boot_clear_is_deferred_while_the_lock_is_unreachable(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)
    fake.set_lock_state("unavailable")
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == []
    assert has_boot_mark(hass)                            # the mark survives: deferred, not dropped
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
    fake.set_lock_state("locked")                         # back: the lock_available settle performs the boot clear
    await hass.async_block_till_done()
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t33_an_ha_start_marks_the_helper_and_the_first_settle_clears(hass, fake: FakeTTLock, policy, clock) -> None:
    """The homeassistant start trigger fires on the started event (a boot fires it once, a reload never)."""
    await policy(grace=False)
    assert not has_boot_mark(hass)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)      # what a booting HA fires once every component is up
    await hass.async_block_till_done()
    assert has_boot_mark(hass)                            # the ha_start run recorded the mark
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)


async def test_t33_a_plain_load_leaves_no_mark_and_clears_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)                             # the harness default: HA is running, as after a reload
    assert w_is_none(hass) and not has_boot_mark(hass)
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == []                               # nothing pending after a plain load
```

Ruling (03:50): HA 2026.8's `homeassistant: start` trigger listens for `EVENT_HOMEASSISTANT_STARTED` on the bus
(not for the core state), so the test fires that event after a normal load; a reload never fires it.

- [ ] **Step 2: Run the new tests and see them fail**

Run: `uv run pytest tests/test_12_window_failures.py tests/test_13_boot_clear.py -q`
Expected RED: `test_t31_*` (both: no notification is ever created, `[] != [WINDOW_NOTIFICATION]`),
`test_t33_the_first_settle_*` passes by accident (the sensor is on, so `clear_due` holds) — note it,
`test_t33_the_boot_clear_is_unconditional` FAILS (`[] != [CLEAR]`), `test_t33_*_deferred_*` FAILS (no clear when
the lock returns), `test_t33_an_ha_start_*` FAILS (no mark is recorded), `test_t33_a_plain_load_*` passes, `test_t32_*` (both) and `test_t34_*` PASS
already (Task 2 implemented the ordering). Paste the failing assertions.

- [ ] **Step 3: Implement**

In `automation/cabin_auto_lock.yaml`:

1. In the window-geometry `variables:` block, after `live:`, add (6-space indent):

```yaml
      w_changed_ts: "{{ expand(passage_helper) | map(attribute='last_changed') | map('as_timestamp') | first | default(0) }}"
      window_stale: "{{ not w_none and not live }}"
      boot_pending: "{{ w_ts > 950000000 and w_ts < 978307200 }}"
```

   (`boot_pending` is true only for the boot mark `2000-07-01 00:00:00`; the "none" sentinel `2000-01-01` lies below
   950000000 in every time zone, the mark above it; both are "none" for `w_none`.)

2. In the same block, after `window_due`, add:

```yaml
      window_failed: >-
        {{ not w_none and exec_ts < w_ts and not live and not is_state(passage_mode_sensor, 'unavailable')
           and (exec_ts - w_changed_ts) >= 30 and automation_age >= 120 }}
```

3. Insert this step immediately **after** the window-geometry `variables:` step (before the notification block of
   item 4):

```yaml
  # ---- HA start: record the boot mark so the first settle ends whatever window the lock still holds (D36) ----
  - if:
      - condition: template
        value_template: "{{ trigger.id == 'ha_start' and w_none }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ passage_helper }}"
        data:
          datetime: "2000-07-01 00:00:00"
```

4. Insert this block **before** the `# ---- write the window` comment line:

```yaml
  # ---- arrival-window failure: a lazy projection, evaluated before the attempt (D37) ----
  - if:
      - condition: template
        value_template: "{{ window_failed }}"
    then:
      - action: persistent_notification.create
        data:
          notification_id: "{{ window_notification_id }}"
          title: "Cabin auto-lock: arrival window failed"
          message: >-
            The passage window for {{ lock_entity }} could not be written (gateway or cloud). The door
            auto-locks after every unlock until it succeeds; retrying every 5 minutes and on every unlock.
      - if:
          - condition: template
            value_template: "{{ trigger.id == 'safety_net' }}"
        then:
          - sequence: !input notify_actions
```

5. In the apply block's `variables:`: `clear_due: "{{ not w_none or live }}"` →
   `clear_due: "{{ not w_none or live or boot_pending }}"` and
   `pending_work: "{{ need_lock or need_arm or not w_none or live }}"` →
   `pending_work: "{{ need_lock or need_arm or not w_none or live or boot_pending }}"`.

6. Append at the very end of `actions:` (after the label block):

```yaml
  # ---- arrival-window failure: dismiss once a stale window is live again or forgotten (D37) ----
  - if:
      - condition: template
        value_template: >-
          {{ window_stale
             and (is_state(passage_mode_sensor, 'on') or (state_attr(passage_helper, 'timestamp') | float(0)) < 978307200) }}
    then:
      - action: persistent_notification.dismiss
        data:
          notification_id: "{{ window_notification_id }}"
```

No `boot_clear` variable exists in this design (an earlier draft had one at the automation level; do not add it).

- [ ] **Step 4: Run the whole suite and see it pass**

Run: `uv run pytest -q`, then `uv run ruff check .`. All green, no teardown errors.

- [ ] **Step 5: Commit**

```bash
git add automation/cabin_auto_lock.yaml tests/test_12_window_failures.py tests/test_13_boot_clear.py
git commit -m "feat(cabin-auto-lock): arrival-window failure projection and the boot clear (D36, D37)"
```

---

### Task 5: Mutation battery, README, spec pointer

**Why:** amendment §7 (mutations), §5 (interface) and the user rule "a test that fails when you break the code is
evidence". Two old mutations lost their anchors (the passage gate and `rest()` re-configuring an armed lock); twelve
new ones cover the window rules.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (Step 0: two `continue_on_error` lines)
- Modify: `tests/test_11_extension.py` (Step 0: comment arithmetic, one import)
- Modify: `scripts/mutation_check.py` (the `MUTATIONS` list only)
- Modify: `README.md` (the cabin auto-lock section)

- [ ] **Step 0: Review follow-ups (Task 3 minors 1–2, Task 4 minor 1)**

1. In `automation/cabin_auto_lock.yaml`, both `- sequence: !input notify_actions` steps (one in the arrival-window
   notification block, one in the "could not secure" branch) get `continue_on_error: true` on the following line,
   aligned with `sequence:`. Reason: the arrival-window block runs before the repair attempt, so a user notify action
   that raises a `HomeAssistantError` (a removed mobile app, a wrong service name) must not abort the run ahead of the
   retry on every tick. Example:

```yaml
          - sequence: !input notify_actions
            continue_on_error: true
```

2. In `tests/test_11_extension.py`: move `from .conftest import JOACHIM` out of `test_t29_presence_pushes_extend_too`
   into the module import line (`from .conftest import JOACHIM, KITCHEN, LIVING, LOCK_CALL, at, local_ts, open_data, w_ts`);
   in `test_t39_*` correct the two comments whose arithmetic is 30 s off: the motion comment reading `H = 16:06:00`
   becomes `H = 16:06:01`, and the final assertion's comment `# H = 17:00:31 from the 16:15:30 motion` becomes
   `# H = 17:00:01 from the 16:15:00 motion` (the `2 * MIN + 30` step moved the clock onto the whole minute).
   No assertion values change. Run `uv run pytest tests/test_11_extension.py -q`: still green.

- [ ] **Step 1: Replace the `MUTATIONS` list**

```python
MUTATIONS: list[tuple[str, str, str]] = [
    ("drop the now >= H check",
     "settle_trigger and helper_ok and now_ts >= h_ts and",
     "settle_trigger and helper_ok and"),
    ("treat Auto Lock as an explicit lock",
     "is_explicit_lock: \"{{ (event_value is match('^(lock by|lock with|locked via)')) and 'fail' not in event_value }}\"",
     "is_explicit_lock: \"{{ (event_value is match('^(lock by|lock with|locked via|auto lock)')) and 'fail' not in event_value }}\""),
    ("replace max with assignment in R0",
     "and event_is_fresh and push_ts > h_ts }}",
     "and event_is_fresh }}"),
    ("remove the lock-entity trigger from R1",
     "or trigger.id == 'unlock_state' }}",
     "or false }}"),
    ("remove the retry guard",
     "| first | default('')) == event_marker }}",
     "| first | default('')) == event_marker or true }}"),
    ("swap the resting/vacant classification",
     "classification: \"{{ 'resting' if (persons_present or resting_recent) else 'vacant' }}\"",
     "classification: \"{{ 'vacant' if (persons_present or resting_recent) else 'resting' }}\""),
    ("count resting sensors as activity",
     "activity_on: \"{{ expand(motion_sensors) |",
     "activity_on: \"{{ expand(motion_sensors + resting_sensors) |"),
    ("make a door rule depend on the state helper",
     "need_lock: \"{{ want_lock and not is_state(lock_entity, 'locked') }}\"",
     "need_lock: \"{{ want_lock and not is_state(lock_entity, 'locked') and is_state(state_select, 'vacant') }}\""),
    ("ignore resting_lock_bolt",
     "want_lock: \"{{ policy == 'vacant' or resting_lock_bolt }}\"",
     "want_lock: \"{{ true }}\""),
    ("drop H := now in R2",
     "is_explicit_lock and event_is_fresh and h_ts > now_ts }}",
     "is_explicit_lock and event_is_fresh and false }}"),
    ("count only the home state as present",
     "{%- if s.state == 'home' or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     "{%- if s.state == 'home' -%}"),
    ("push the timer on moves outside the site too",
     "{{ on_site.before or on_site.after }}",
     "{{ trigger.id == 'activity_presence' }}"),
    ("require the home state for a presence push (ignore nested zones)",
     "'zone.home' in (trigger.",
     "'zone.nowhere' in (trigger."),
    # ---- passage-window occupancy (amendment 1) ----
    ("arm even when auto-lock is already armed",
     "need_arm: \"{{ is_state(auto_lock_switch, 'off') }}\"",
     "need_arm: \"{{ true }}\""),
    ("write the window on every push",
     "extend: \"{{ h_now > w_ts and end_ts > w_ts }}\"",
     "extend: \"{{ end_ts > w_ts }}\""),
    ("let R0 open a window after a settle",
     "{%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and not night_ended_window and extend }}",
     "{%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ w_none or extend }}"),
    ("let R0 extend a window the night rule ended",
     "{{ not w_none and not night_ended_window and extend }}",
     "{{ not w_none and extend }}"),
    ("let the tick extend a window the night rule ended",
     "and not w_none and not night_ended_window and (extend or repair) }}",
     "and not w_none and (extend or repair) }}"),
    ("drop the 23:59 clamp",
     "{%- set e = [end_raw_ts, day_end_ts] | min -%}",
     "{%- set e = end_raw_ts -%}"),
    ("drop the night clamp",
     "{{ ([e, night_ts] | min) if (night_enabled and night_ts > exec_ts) else e }}",
     "{{ e }}"),
    ("repair while the passage sensor is unavailable",
     "repair: \"{{ not w_none and is_state(passage_mode_sensor, 'off') and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and not live and exec_ts < w_ts }}\""),
    ("forget W before the clear call (D29)",
     "              - action: ttlock.configure_passage_mode\n"
     "                target:\n"
     "                  entity_id: \"{{ lock_entity }}\"\n"
     "                data:\n"
     "                  enabled: false\n"
     "                continue_on_error: true\n"
     "              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"\n"
     "                timeout: \"00:00:10\"\n"
     "                continue_on_timeout: true\n"
     "              - action: input_datetime.set_datetime\n"
     "                target:\n"
     "                  entity_id: \"{{ passage_helper }}\"\n"
     "                data:\n"
     "                  datetime: \"2000-01-01 00:00:00\"\n",
     "              - action: input_datetime.set_datetime\n"
     "                target:\n"
     "                  entity_id: \"{{ passage_helper }}\"\n"
     "                data:\n"
     "                  datetime: \"2000-01-01 00:00:00\"\n"
     "              - action: ttlock.configure_passage_mode\n"
     "                target:\n"
     "                  entity_id: \"{{ lock_entity }}\"\n"
     "                data:\n"
     "                  enabled: false\n"
     "                continue_on_error: true\n"
     "              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"\n"
     "                timeout: \"00:00:10\"\n"
     "                continue_on_timeout: true\n"),
    ("skip ending the window at a settle",
     "clear_due: \"{{ not w_none or live or boot_pending }}\"",
     "clear_due: \"{{ false }}\""),
    ("let R5 ignore the passage sensor",
     "and is_state(passage_mode_sensor, 'on') and previous_was_unlock",
     "and previous_was_unlock"),
    ("disarm auto-lock on arrival (D32)",
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n",
     "      - action: ttlock.configure_autolock\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: false\n"
     "        continue_on_error: true\n"
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"),
    ("drop the boot clear",
     "boot_pending: \"{{ w_ts > 950000000 and w_ts < 978307200 }}\"",
     "boot_pending: \"{{ false }}\""),
    ("dismiss the window notification on every settle or tick",
     "          {{ window_stale\n             and (is_state(passage_mode_sensor, 'on')",
     "          {{ (window_due or policy != 'none' or trigger.id == 'safety_net')\n             and (is_state(passage_mode_sensor, 'on')"),
    ("notify at once instead of after 30 s",
     "and (exec_ts - w_changed_ts) >= 30 and automation_age >= 120 }}",
     "and automation_age >= 120 }}"),
    ("write a window that ends before it starts",
     "value_template: \"{{ window_due and end_ts > start_ts }}\"",
     "value_template: \"{{ window_due }}\""),
]
```

Every anchor must occur in the blueprint (the script reports `ANCHOR … not found` otherwise). The two multi-line
anchors must match the blueprint's indentation byte for byte (14 spaces inside the apply block, 6 inside the write
block); the script keeps exact whitespace, so copy them from the file if in doubt.

- [ ] **Step 2: Run the mutation check**

Run: `uv run python scripts/mutation_check.py`
Expected: `all 29 mutations killed`. A `SURVIVED` line means a missing test: add the test that kills it (named in the
amendment §7) before continuing; an `ANCHOR` line means the anchor text drifted: fix the anchor, never the blueprint.

- [ ] **Step 3: README**

Replace the cabin auto-lock section of `README.md` (from the line starting `Keeps a TTLock door free` up to and
including the line `Design and decisions: …`) with:

```markdown
Keeps a TTLock door free while a cabin is in use and secures it when the cabin settles, so nobody types the code
more than once per visit. Requires the [hass-ttlock](https://github.com/jbergler/hass-ttlock) integration (v0.15
or newer) and Home Assistant 2025.4 or newer.

| State | On the lock | When |
|---|---|---|
| **Occupied** | a passage window from the arrival until the vacancy timer plus a slack; auto-lock stays armed | any successful unlock (fingerprint, code, app). The first unlock of a stay still auto-locks once and is undone; every later unlock stays unlocked |
| **Resting** | window ended; bolt locked if "lock the bolt when resting" (default on) | M minutes after the last living-area motion while someone is home or the bedroom was active |
| **Vacant** | window ended, bolt locked | M minutes after the last living-area motion with nobody home and the bedroom quiet, or at once on an explicit lock (keypad lock key, app, dashboard, voice), or at the night time |

Why a passage window: the lock's own firmware ends it, so if Home Assistant, the gateway or the network dies during
a stay the door still locks at the last deadline that was written, at the latest at 23:59 (or at the night time).
Every failure leans towards locked: a failed write leaves the normal auto-lock in force. The blueprint never
disables auto-lock and never unlocks the door except to undo the lock's own countdown within 90 s of an arrival.

**Enabling this blueprint takes over the lock's passage-mode schedule.** Guest hours set in the TTLock app are
overwritten; the lock holds one schedule.

### Before you create the automation

1. **Create two `input_datetime` helpers** with *date and time* (Settings → Devices & services → Helpers → Create
   helper → Date and/or time), one pair per lock: "vacancy not before" and "passage window until". They make the
   timers restart-proof. The second one reads `2000-01-01 00:00` while no window is written; leave it alone.
2. Optional: **create an `input_select` helper** with exactly the options `occupied`, `resting`, `vacant` if you
   want other automations (heating, lights) to follow the cabin state. The blueprint writes it and never reads it.
3. Make sure the TTLock integration's webhook is registered (Settings → Integrations → TTLock → "Webhook registered"),
   otherwise lock events arrive only with the poll.

### Inputs

| Section | Input | Default | Notes |
|---|---|---|---|
| Lock | lock, last-trigger sensor, auto-lock switch, passage-mode sensor | required | the TTLock entities of one lock |
| Lock | last-operator sensor | none | only with a trusted-operator list |
| Timers | vacancy helper, passage window helper | required | the two `input_datetime` helpers from step 1 |
| Timers | motion delay M / presence delay P | 45 min / 20 min | |
| Timers | passage slack | 15 min | how far past the timer the lock's own deadline is written; also the write rate (at most one per slack while people move) |
| Timers | armed seconds S | 30 s | re-armed only when a settle finds auto-lock disabled |
| Resting policy | lock the bolt | on | off leaves an unlocked door unlocked while the household is here but quiet |
| Occupancy | activity motion sensors | none | living areas: keep the door free |
| Occupancy | resting motion sensors | none | bedrooms: mark the cabin as resting, never keep the door free |
| Occupancy | presence | none | persons or trackers; present = home or any zone inside the home zone; a change that starts or ends on the site postpones settling by P; presence marks resting; never keeps the door unlocked |
| Occupancy | trusted operators | none | names as shown by the last-operator sensor; empty = anyone |
| Night | lock at night / night time | off / 23:00 | also caps the window |
| Safety | undo stale countdown / window | on / 90 s | |
| Safety | on failure | none | actions after a failed settle, and every 5 minutes while an arrival window cannot be written (a persistent notification is always created) |
| State output | state helper, on occupied / resting / vacant | none | the `input_select` from step 2 and hooks |

Design and decisions: `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` and
`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1).
```

- [ ] **Step 3b: Hangs are failures (ruling 2026-09-23 14:10)**

A mutant that writes an inverted window (for example "drop the 23:59 clamp" at 23:43) leaves the fake's sensor off,
parks the run on its 10 s `wait_template`, and the test's `async_block_till_done()` then waits forever on the frozen
clock: the mutation battery never terminated. `pyproject.toml` gets `timeout = 120` under `[tool.pytest.ini_options]`
(pytest-timeout ships with the harness) and `run_suite()` in `scripts/mutation_check.py` passes `timeout=1800` to
`subprocess.run`, returning 1 on `TimeoutExpired`. Both belong in this task's commit.

- [ ] **Step 4: Full verification and commit**

```bash
uv run ruff check .
uv run pytest -q
uv run python scripts/mutation_check.py
git add automation/cabin_auto_lock.yaml tests/test_11_extension.py scripts/mutation_check.py README.md
git commit -m "test(cabin-auto-lock): mutation battery for the passage window; docs: README for two helpers and the takeover"
```

---

### Task 6: Deploy to Hytta (controller task, with the user reachable)

**Why:** amendment §8 steps 1–3. Never half-complete: every step below checks before the next destructive one; the
restart uses `docker restart -t 60`. This task runs from the laptop over the SSH master (`ssh -O check` first; if the
master is dead, ask the user for one YubiKey touch and re-open it; never let a command fall back to a fresh
connection) and the HA API (token file `~/.config/hass-lav918-token`, HA at `http://192.168.254.254:8123`).

**Preconditions:** Tasks 1–5 merged into `master` by the user (the branch is reviewed and green); the laptop repo
checkout is on `master` at that commit.

- [ ] **Step 1: Preflight (read-only)**

```bash
ssh -O check -S ~/.ssh/cm/lav918-d giaever-online@192.168.254.254 || echo "MASTER DEAD: ask for a touch, stop"
TOK=$(tr -d '\r\n ' < ~/.config/hass-lav918-token); HA=http://192.168.254.254:8123
for e in lock.joachim_cabin switch.joachim_cabin_auto_lock binary_sensor.joachim_cabin_passage_mode \
         input_datetime.hytta_vacancy_not_before automation.hytta_auto_lock_policy \
         automation.spike_ttlock_idle_write_probe_remove_after_2026_09_24; do
  curl -s -H "Authorization: Bearer $TOK" $HA/api/states/$e | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("entity_id"), d.get("state"))'
done
sha256sum ~/Development/jmgiaever/home-assistant-blueprints/automation/cabin_auto_lock.yaml
```

Expected: lock/switch/passage sensor available (any value but `unavailable`), the vacancy helper present, the policy
automation `on`, the probe automation present (to be removed). If the lock is `unavailable`, wait; do not deploy into
an outage. Also print the live instance's current `input` dict from `automations.yaml` (`$CAB "sudo grep -A40
'id: cabin_auto_lock_hytta' $C/automations.yaml"`) and confirm it carries no `notify_actions` / `on_*` hooks that the
rewrite in step 3 would drop (final review, recommendation 5). If the auto-lock switch reads `off`, the first settle
after the reload must re-arm it: that is the I1 path, fixed in Task 8.

- [ ] **Step 2: Create the passage helper through the WebSocket API (no HA stop needed)**

From the repo root (the venv has aiohttp):

```bash
cd ~/Development/jmgiaever/home-assistant-blueprints && uv run python - <<'PY'
import asyncio, os, aiohttp
TOK = open(os.path.expanduser("~/.config/hass-lav918-token")).read().strip()
async def main():
    async with aiohttp.ClientSession() as s, s.ws_connect("ws://192.168.254.254:8123/api/websocket") as ws:
        assert (await ws.receive_json())["type"] == "auth_required"
        await ws.send_json({"type": "auth", "access_token": TOK})
        assert (await ws.receive_json())["type"] == "auth_ok"
        await ws.send_json({"id": 1, "type": "input_datetime/list"})
        items = (await ws.receive_json())["result"]
        if any(i["id"] == "hytta_passage_until" for i in items):
            print("helper exists:", [i for i in items if i["id"] == "hytta_passage_until"]); return
        await ws.send_json({"id": 2, "type": "input_datetime/create", "name": "Hytta passage until",
                            "has_date": True, "has_time": True, "icon": "mdi:door-open"})
        print("created:", await ws.receive_json())
asyncio.run(main())
PY
TOK=$(tr -d '\r\n ' < ~/.config/hass-lav918-token); HA=http://192.168.254.254:8123
curl -s -o /dev/null -w 'set sentinel: HTTP %{http_code}\n' -X POST -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  $HA/api/services/input_datetime/set_datetime -d '{"entity_id":"input_datetime.hytta_passage_until","datetime":"2000-01-01 00:00:00"}'
curl -s -H "Authorization: Bearer $TOK" $HA/api/states/input_datetime.hytta_passage_until | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["state"], d["attributes"].get("timestamp"))'
```

Expected: the entity exists with state `2000-01-01 00:00:00`.

- [ ] **Step 3: Install the blueprint and rewrite `automations.yaml` (backup first, nothing applied yet)**

```bash
C=/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data
CAB="ssh -S $HOME/.ssh/cm/lav918-d -o ConnectTimeout=10 giaever-online@192.168.254.254"
BP=~/Development/jmgiaever/home-assistant-blueprints/automation/cabin_auto_lock.yaml
ssh -O check -S ~/.ssh/cm/lav918-d giaever-online@192.168.254.254 || exit 1
$CAB "sudo tee $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml >/dev/null" < "$BP"
echo "remote: $($CAB "sudo sha256sum $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml" | cut -c1-16)  local: $(sha256sum $BP | cut -c1-16)"
$CAB "sudo cp -a $C/automations.yaml $C/automations.yaml.bak-\$(date +%Y%m%d-%H%M%S) && sudo docker exec -i homeassistant python3 -" <<'PY'
import yaml
P = "/config/automations.yaml"
autos = yaml.safe_load(open(P)) or []
drop = {"cabin_auto_lock_hytta", "spike_ttlock_idle_write_probe"}
kept = [a for a in autos if str(a.get("id")) not in drop]
kept.append({
    "id": "cabin_auto_lock_hytta",
    "alias": "Hytta auto-lock policy",
    "description": "Blueprint jmgiaever/cabin_auto_lock.yaml — spec docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md",
    "use_blueprint": {"path": "jmgiaever/cabin_auto_lock.yaml", "input": {
        "lock_entity": "lock.joachim_cabin",
        "last_trigger_sensor": "sensor.joachim_cabin_last_trigger",
        "auto_lock_switch": "switch.joachim_cabin_auto_lock",
        "last_operator_sensor": "sensor.joachim_cabin_last_operator",
        "passage_mode_sensor": "binary_sensor.joachim_cabin_passage_mode",
        "vacancy_helper": "input_datetime.hytta_vacancy_not_before",
        "passage_helper": "input_datetime.hytta_passage_until",
        "motion_delay": 45, "presence_delay": 20, "passage_slack": 15, "armed_seconds": 30,
        "resting_lock_bolt": True,
        "motion_sensors": ["binary_sensor.kitchen_motion_detection_location_provided",
                           "binary_sensor.living_room_motion_detection_location_provided"],
        "resting_sensors": ["binary_sensor.bedroom_motion_sensor_motion_detection"],
        "presence_entities": ["person.lav918", "person.lukas_alexander"],
        "night_enabled": False, "stale_countdown_unlock": True, "stale_countdown_window": 90,
        "state_select": "input_select.hytta_state",
    }},
})
yaml.safe_dump(kept, open(P, "w"), allow_unicode=True, sort_keys=False)
print(len(kept), [a["alias"] for a in kept])
PY
$CAB "sudo docker exec homeassistant python3 -m homeassistant --script check_config -c /config 2>&1 | tail -5"
```

Expected: hashes equal; the list shows the Hytta policy and no probe; `check_config` prints no error (a red line means
stop, restore the backup with `sudo cp` and report).

- [ ] **Step 4: Apply with a reload, verify**

```bash
TOK=$(tr -d '\r\n ' < ~/.config/hass-lav918-token); HA=http://192.168.254.254:8123
curl -s -o /dev/null -w 'reload: HTTP %{http_code}\n' -X POST -H "Authorization: Bearer $TOK" $HA/api/services/automation/reload
sleep 5
for e in automation.hytta_auto_lock_policy automation.spike_ttlock_idle_write_probe_remove_after_2026_09_24 \
         input_datetime.hytta_passage_until binary_sensor.joachim_cabin_passage_mode switch.joachim_cabin_auto_lock lock.joachim_cabin; do
  curl -s -H "Authorization: Bearer $TOK" $HA/api/states/$e | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("entity_id", "MISSING"), d.get("state"), d.get("last_changed","")[11:19])'
done
$CAB "sudo grep -E ' (ERROR|WARNING) ' $C/home-assistant.log | tail -5 | cut -c1-200"
```

Expected: the policy automation `on` with a fresh `last_changed`; the probe entity returns 404/MISSING; the helper
present; no new ERROR lines mentioning `hytta_auto_lock` or `blueprint`. Then remove the two orphan registry entries
(`automation.turn_back_on_auto_lock`, the probe) with the WebSocket command
`{"type": "config/entity_registry/remove", "entity_id": …}` (same auth dance as step 2), and confirm they are gone.
A reload leaves no boot mark (only an HA start does), so no clear is expected after the reload: confirm the passage
sensor reads `off` and the new helper reads `2000-01-01 00:00:00`; the boot path is exercised in B4.

If the reload fails: `$CAB "sudo docker restart -t 60 homeassistant"` and re-verify after the boot marker appears.

- [ ] **Step 5: Record the deploy** in `docs/superpowers/acceptance/2026-09-2x-cabin-auto-lock-passage-window.md`
  (new file: blueprint sha256, commit, time, helper creation, reload/restart time, boot-clear time, orphan removal).
  Commit with `docs(cabin-auto-lock): passage-window deploy record`.

---

### Task 7: Acceptance battery B1–B8 (controller task, user at the cabin)

**Why:** amendment §8 step 4–5 and the user's rule: report the actual numbers. Values: temporarily `motion_delay: 2`,
`presence_delay: 1`, `passage_slack: 5` (rewrite the instance as in Task 6 step 3 with these numbers, reload,
confirm in the automation trace), restored in B8. Evidence: lock-clock times from `ttlock.list_records` (via the API
`POST /api/services/ttlock/list_records?return_response` with `{"entity_id": "lock.joachim_cabin", "start_date": "…"}`),
HA times from the recorder (`docker exec -i homeassistant python3 -` with a read-only sqlite query, as in the
2026-09-17 battery), and the automation trace. Cloud calls from the battery scripts ≥ 190 s apart.

| # | Check | Steps | Expected | Record |
|---|---|---|---|---|
| B1 | Arrival | door locked + armed; the user unlocks with the passcode; stands still | passage sensor `on` within ~3 s; W = ceil(H + 5 min); `Auto Lock` at ~+30 s → R5 `lock.unlock` → the door open past the countdown; no `configure_autolock` call | unlock → sensor-on latency; W; R5 latency; the lock record `AUTOMATIC_LOCK_TIMEOUT`, if any, and the following `unlock by gateway` |
| B2 | Extension cadence | the user walks the living areas for 20 min | exactly 4 writes (one per 5 min slack), each `end` = ceil(H + 5) with `start` = the write minute; none in between | list of writes from the trace/recorder |
| B3 | Settle at H | living areas quiet for 2 min | at H: `lock.lock`, then `configure_passage_mode enabled:false` (sensor `off`), W = 2000-01-01; no `configure_autolock` call | times of the three state changes |
| B4 | HA down | occupy (B1), note W; `sudo docker stop -t 60 homeassistant` at least 1 min before H; no motion; wait past W; `sudo docker start homeassistant` | the lock's own record shows `AUTOMATIC_LOCK_TIMEOUT` at W:00 (uploaded lazily, poll `list_records` ≥ 190 s apart); after HA is back: the first tick after the grace performs one `enabled: false` write, label settles | W, the record's lock_date, the boot-clear time |
| B5 | Gateway unplugged at arrival | the user unplugs the gateway, waits 1 min, unlocks with the passcode | the write raises (-3002 in the HA log), W recorded, sensor `off`; the countdown relocks at +30 s and R5 stays silent; the `_window` notification at the next motion or tick ≥ 30 s later; replug; the next tick repairs (sensor `on`) and dismisses. If the cloud keeps answering -3002 after the replug (spike finding), reload the TTLock config entry and note it | times; whether a config-entry reload was needed |
| B6 | Explicit lock while occupied | occupy; the user presses the keypad lock key; then walks the living areas | `lock by lock key` → bolt + `enabled: false` + W none within seconds; the motion afterwards writes no window; the label goes `occupied` (timer) but the door stays locked | times; the trace of the motion run shows `window_due: false` |
| B7 | Night clamp | set `night_enabled: true`, `night_time` = now + 4 min, reload; occupy | the write's `end` = the night time; at the night time R4 locks and clears; disable night again | the write's end; R4 time |
| B8 | Restore | rewrite the instance with M = 45, P = 20, slack = 15, night off; reload | values confirmed in the trace's variables; automation `on`; the probe automation absent | the confirmation |

Report every number measured; anything not measured is reported as not verified. Record the results in the file
from Task 6 step 5 and commit (`docs(cabin-auto-lock): passage-window acceptance B1–B8`). B2's write count and B5's
failure behaviour decide whether the default slack stays 15 (amendment D31) and whether the upstream
`RequestFailed(HomeAssistantError)` PR (D40) is worth doing first.

---

## Appendix A — the complete blueprint after Task 4

The final file is the Task 2 body with:
1. Task 3's Step 0 (`exec_ts` first in the geometry block; `start_ts`, the night clamp, `repair`,
   `night_ended_window` and the tick branch on `exec_ts`; `repair` on the sensor reading `off`; the "settle pending"
   wording) and its three-branch `window_due` in place of the two-branch one;
2. Task 4's `w_changed_ts`, `window_stale`, `boot_pending` (in the geometry block after `live:`), `window_failed`
   (after `window_due`), the ha_start boot-mark step (after the geometry block), the arrival-window notification block
   (before the write block), `clear_due`/`pending_work` with `or boot_pending`, and the dismiss block at the end of
   `actions:`.

Task 5's mutation anchors are written against that assembly; `scripts/mutation_check.py` refuses to run when an
anchor is missing, which is the check that the assembly matches.

## Appendix B — spec coverage map

| Amendment section / decision | Task | Test(s) / mutation |
|---|---|---|
| §4.1 states, D28 occupied = window, D32 never disarm | 2 | T28, T35, fixture teardown assertion; mutation "disarm auto-lock on arrival" |
| §4.2 geometry, D30 (start floor, end ceil, clamps, no write when end ≤ start) | 2 | T28, T30 ×4; mutations "drop the 23:59 clamp", "drop the night clamp", "write a window that ends before it starts" |
| §4.2 write rule, D29 (W before an opening write) | 2 | T28 (`helper_at_call`) |
| §4.2 end rule, D29 (W after a closing write) | 2, 4 | T28 settle, T32 ×2; mutation "forget W before the clear call" |
| §4.2 callers table: R1 open/extend/repair | 2, 4 | T28, T31 (unlock repairs), T37 |
| §4.2 callers table: R0 extend only, never open | 3 | T29 ×2, T38 ×2; mutations "write the window on every push", "let R0 open a window after a settle" |
| §4.2 callers table: safety net extend/repair while occupied | 3, 4 | T30b, T39, T31 |
| §4.3 R3: the sensor never suppresses a settle; `passage_off` removed, D34, D39 | 2 | T9 |
| §4.3 R3: unavailable passage sensor = unreachable | 2 | T40 |
| §4.3 rest()/vacate() end the window; resting = bolt only, D33 | 2 | T24 ×3, T19, T25; mutation "skip ending the window at a settle", "ignore resting_lock_bolt" |
| §4.3 re-arm only when found off, D32 | 2 | T35, T13; mutation "arm even when auto-lock is already armed" |
| §4.3 R5 guard = sensor on, D35 | 2, 4 | T11 ×4, T34 ×2; mutation "let R5 ignore the passage sensor" |
| §4.4 raise semantics (run dies, next run completes) | 1 | harness raise test |
| §4.4 no in-run retry of a passage write, D31/D38 | 2 | T12 silent occupy failure |
| §4.4 arrival-window notification, D37 (dismiss only after a stale window resolves) | 4 | T31 ×2, exact dismiss lists in test_09; mutations "notify at once instead of after 30 s", "dismiss the window notification on every settle or tick" |
| §4.4 failed extension → tick repairs | 3 | T39 |
| §4.4 failed clear keeps W / silent clear notifies | 4 | T32 ×2 |
| §4.6 boot clear, D36 (amended: keyed to an HA start via the boot mark; deferred while unreachable) | 4 | T33 ×5; mutation "drop the boot clear" |
| §4.7 scenario 12 (midnight) | 3 | T30b |
| night rule vs. tick/R0 extension (ruling, fix round 3) | 2, 3 | T30 night-ahead, T30c; mutations "let R0/the tick extend a window the night rule ended" |
| §5 interface (required sensor, two helpers, slack, removed inputs) | 1, 5 | harness load test, README |
| §7 mutations | 5 | `scripts/mutation_check.py` (29) |
| §8 deploy and battery | 6, 7 | B1–B8 |
| Base behaviour kept (R0 push, D27 presence, label, explicit lock, night, trusted operators, queued settle guard) | 2 | test_02, test_04, test_06, test_08, test_09 unchanged in intent |

---

### Task 8: Final-review fix wave (one dispatch)

**Why:** the whole-branch review of 97837ef..6c99126 (2026-09-23 14:52) found no critical path and four important
findings, all adopted: I1 a raising clear skips the re-arm (the deploy is the likeliest trigger: the running blueprint
leaves auto-lock off during a stay); I2 R5 has no structural bound; I3 a persistently raising clear is silent; I4 the
battery can report a hang as a kill and its timeout dependency is transitive. Plus the minors adopted below.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml`, `tests/test_05_settle.py`, `tests/test_07_stale_countdown.py`,
  `tests/test_10_window.py`, `tests/test_12_window_failures.py`, `scripts/mutation_check.py`, `pyproject.toml`,
  `uv.lock`, `README.md`, `docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md`

- [ ] **Step 1: Write the failing tests**

In `tests/test_10_window.py`: in `test_t35_settle_rearms_auto_lock_only_when_it_finds_it_off` change the expected
list to `[LOCK_CALL, arm(30), CLEAR]`, and append:

```python
async def test_t35_a_raising_clear_does_not_skip_the_rearm(hass, fake: FakeTTLock, policy, clock) -> None:
    """Bolt, then re-arm, then end the window: a clear that raises must not leave auto-lock off (final review I1)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.set_switch(on=False)                             # disabled in the app during the stay
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # the settle: bolt, re-arm, then the clear raises
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR]
    assert hass.states.get(SWITCH).state == "on"
    assert not w_is_none(hass) and hass.states.get(PASSAGE).state == "on"
    await clock(5 * MIN)                                  # the next tick retries the clear
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR, CLEAR]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
```

In `tests/test_05_settle.py`, `test_t13_start_grace_then_safety_net`: the expected list becomes
`[LOCK_CALL, arm(30), CLEAR]`.

In `tests/test_07_stale_countdown.py` append:

```python
async def test_t11_repeated_auto_locks_are_undone_only_within_the_window_of_the_arrival(hass, fake: FakeTTLock, policy, clock) -> None:
    """R5 is for the countdown of the arrival unlock; it must not loop for as long as echoes keep coming (final review I2)."""
    await policy()
    await arrive(hass, fake)                              # the passage sensor turned on now
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")                       # the cloud echoing R5's unlock
    await hass.async_block_till_done()
    await clock(30, step=30)                              # +60 s
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 2
    await clock(60, step=30)                              # +120 s: the arrival is older than the stale window
    fake.auto_locked()
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 2         # the previous unlock string is fresh, the arrival is not


async def test_t11_no_undo_when_the_window_vanished_during_the_countdown(hass, fake: FakeTTLock, policy, clock) -> None:
    """The window is gone (sensor off) although it only just turned off: R5 stays silent, the door stays locked (D35)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    fake.reset_calls()
    await clock(10, step=10)
    fake.set_passage(on=False)                            # the lock reports the window gone, 10 s into the countdown
    await hass.async_block_till_done()
    await clock(20, step=20)
    fake.auto_locked()                                    # the countdown relocks
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []             # fail towards locked
```

(Ruling 2026-09-23 15:30, fix round 1: with the I2 clause every earlier R5 test that had the sensor off also had it
long unchanged, so the D35 guard `is_state(passage_mode_sensor, 'on')` was no longer pinned and its mutation survived;
this test pins it.)

In `tests/test_12_window_failures.py` append (add `hooks` to the fixtures it uses):

```python
async def test_t32_a_persistently_raising_clear_is_reported_after_five_minutes(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """A settle older than five minutes with a live window is a stuck clear: notify, retry, dismiss on success (final review I3)."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=3)
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE
    await clock(5 * MIN)                                  # the 15:05 tick: too early to call it stuck; retries (raises)
    assert notifications["create"] == []
    await clock(5 * MIN)                                  # the 15:10 tick: settled for more than 5 min, window live
    assert [c.data["title"] for c in notifications["create"]] == ["Cabin auto-lock: could not end the passage window"]
    assert len(hooks["notify"]) == 1
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 3
    await clock(5 * MIN)                                  # the 15:15 tick: the clear succeeds; the notification goes
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]
```

Run: `uv run pytest tests/test_10_window.py tests/test_05_settle.py tests/test_07_stale_countdown.py tests/test_12_window_failures.py -q`
Expected RED: both T35 tests (call order), T13 (call order), the new T11 test (a third `lock.unlock`), the new T32
test (no notification is ever created). Record the failing assertions.

- [ ] **Step 2: Blueprint**

1. **I1 — order inside the apply default branch:** move the whole `need_arm` block (from `- if:` with
   `value_template: "{{ need_arm }}"` through its retry `wait_template`) to sit **before** the clear block (the one
   introduced by the comment `# end the window; W is forgotten only AFTER the call returned (D29)`). Final order:
   lock (+retry) → arm (+retry) → clear → `superseded`/`secure_failed` variables → `choose`. No text inside the moved
   blocks changes.
2. **I2 — R5 bound:** replace the R5 condition with

```yaml
        value_template: >-
          {{ trigger.id == 'lock_event' and is_auto_lock and event_is_fresh and stale_countdown_unlock
             and is_state(passage_mode_sensor, 'on') and previous_was_unlock
             and (now() - trigger.from_state.last_changed).total_seconds() < stale_countdown_window
             and (now() - (expand(passage_mode_sensor) | map(attribute='last_changed') | first | default(now()))).total_seconds() < stale_countdown_window }}
```

3. **I3 — a stuck clear:** in the window-geometry `variables:` block, after `window_failed`, add

```yaml
      clear_failed: "{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 120 }}"
```

   (Ruling 2026-09-23 15:30, fix round 1: `helper_ok and not activity_on` keep a *blocked* settle — a missing vacancy
   helper, an activity sensor stuck on — from reading as a stuck clear; both were reproduced as false positives.)

   and insert this block immediately after the arrival-window notification block (before the
   `# ---- write the window` comment):

```yaml
  # ---- a settle could not end the window (the clear keeps failing): tell the household (D37) ----
  - if:
      - condition: template
        value_template: "{{ clear_failed }}"
    then:
      - action: persistent_notification.create
        data:
          notification_id: "{{ notification_id }}"
          title: "Cabin auto-lock: could not end the passage window"
          message: >-
            {{ lock_entity }} still holds a passage window although the cabin has settled (gateway or cloud).
            Retrying every 5 minutes; the lock's own schedule ends the window at the latest at its written end.
      - if:
          - condition: template
            value_template: "{{ trigger.id == 'safety_net' }}"
        then:
          - sequence: !input notify_actions
            continue_on_error: true
```

   (It uses the settle notification id on purpose: the next successful settle's secure/dismiss step (D26) dismisses it.)
4. **Minor — the weekday from the execution clock:** `today_key` becomes
   `today_key: "{{ ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'][(exec_ts | timestamp_custom('%u', true) | int) - 1] }}"`.

Run the four test files again: green. Then `uv run pytest -q`: all green (184 expected: 180 + 4 new tests; two of the RED items were edits).

- [ ] **Step 3: Battery tooling (I4) and three mutations**

`pyproject.toml`: add `"pytest-timeout",` to the `dev` group (between the harness pin and `ruff`), and
`addopts = "--strict-config"` under `[tool.pytest.ini_options]` (before `timeout = 120`). Run `uv lock` and
`uv sync --group dev`; commit the updated `uv.lock`.

`scripts/mutation_check.py`: the module docstring line "The anchor must occur exactly once in the blueprint." becomes
"The anchor must occur at least once in the blueprint; every occurrence is replaced."; `run_suite()` returns `None`
on `subprocess.TimeoutExpired` (type `int | None`); in `main()` replace the status line with

```python
            status = "TIMEOUT" if rc is None else ("killed" if rc != 0 else "SURVIVED")
```

(a `TIMEOUT` still counts as not survived). Append to `MUTATIONS`:

```python
    ("record W after the opening write (D29)",
     "      - action: input_datetime.set_datetime\n"
     "        target:\n"
     "          entity_id: \"{{ passage_helper }}\"\n"
     "        data:\n"
     "          timestamp: \"{{ end_ts }}\"\n"
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"
     "          auto_unlock: false\n"
     "          all_day: false\n"
     "          start_time: \"{{ start_hhmm }}\"\n"
     "          end_time: \"{{ end_hhmm }}\"\n"
     "          days:\n"
     "            - \"{{ today_key }}\"\n"
     "        continue_on_error: true\n"
     "      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"\n"
     "        timeout: \"00:00:10\"\n"
     "        continue_on_timeout: true\n",
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"
     "          auto_unlock: false\n"
     "          all_day: false\n"
     "          start_time: \"{{ start_hhmm }}\"\n"
     "          end_time: \"{{ end_hhmm }}\"\n"
     "          days:\n"
     "            - \"{{ today_key }}\"\n"
     "        continue_on_error: true\n"
     "      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"\n"
     "        timeout: \"00:00:10\"\n"
     "        continue_on_timeout: true\n"
     "      - action: input_datetime.set_datetime\n"
     "        target:\n"
     "          entity_id: \"{{ passage_helper }}\"\n"
     "        data:\n"
     "          timestamp: \"{{ end_ts }}\"\n"),
    ("let R5 loop past the arrival",
     "             and (now() - (expand(passage_mode_sensor) | map(attribute='last_changed') | first | default(now()))).total_seconds() < stale_countdown_window }}",
     "             and true }}"),
    ("never report a stuck clear",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 120 }}\"",
     "clear_failed: \"{{ false }}\""),
```

Run `uv run python scripts/mutation_check.py` (about 20 min; run it in the foreground with a long timeout or in
slices, but paste every line): expected `all 32 mutations killed`, no `TIMEOUT` line for a mutant that a test kills
outright (two mutants are legitimately killed by the 120 s test timeout: "drop the 23:59 clamp" and "drop the night
clamp"; they print `killed`, not `TIMEOUT`, because the per-test timeout makes the suite fail normally).

- [ ] **Step 4: Docs**

`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md`:
- line 4: "D28–D39" → "D28–D40".
- §4.3, the `vacate()` definition: "→ `end_window()` → if the auto-lock switch is `off`: `configure_autolock(enabled: true, seconds: S)` (wait ≤ 10 s) → secure/dismiss (D26). Order: bolt first." becomes "→ if the auto-lock switch is `off`: `configure_autolock(enabled: true, seconds: S)` (wait ≤ 10 s) → `end_window()` → secure/dismiss (D26). Order: bolt, re-arm, then end the window: a clear that raises must never skip the re-arm (final review I1)."
- §4.3 R5 row, conditions: append "; the passage sensor turned `on` less than 90 s ago (the arrival's own window), which bounds R5 by construction (final review I2)".
- §4.4: add a bullet "- **Stuck clear (I3):** when a settle is older than 5 min (`exec_ts ≥ H + 300`) and the sensor still reads `on` with *W* recorded, a settle-id notification "could not end the passage window" is created before the retry (`notify_actions` from the tick); the next successful settle dismisses it (D26)."
- D35 row: append to the decision "…, and the passage sensor turned on within the stale window".

`README.md`, in "Before you create the automation", add as item 4: "4. If you update the blueprint file on an
installation whose instance predates the two helpers, the automation shows as `unavailable` (no error is logged)
until the instance is edited to fill the new required inputs."

- [ ] **Step 5: Full verification and commit**

```bash
uv run ruff check .
uv run pytest -q
git add automation/cabin_auto_lock.yaml tests scripts/mutation_check.py pyproject.toml uv.lock README.md docs/superpowers/specs
git commit -m "fix(cabin-auto-lock): re-arm before the clear; R5 bounded by the arrival; report a stuck clear; battery tooling (final review I1–I4)"
```

- [ ] **Round 3 (scoped re-review, 2026-09-23 16:26): two more false positives of `clear_failed`, and `--strict-config`**

Ruling: `clear_failed` also requires `automation_age >= 420` (the first safety-net tick after a (re)load has automation
age 120–420 s and performs the deferred settle itself; reporting a "stuck" clear there is a false push on every
restart with a stale window) and the lock and switch not `unavailable` (an unreachable lock is "settle pending", not a
stuck clear). Final line:

```yaml
      clear_failed: "{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}"
```

Tests (in `tests/test_12_window_failures.py`): a t13-shaped case (`policy(grace=False)`, door unlocked with a live
window, H an hour past) asserting the first tick clears with no "could not end the passage window" notification and
`hooks["notify"] == []`; a t17-shaped case (occupied, lock `unavailable` at H, three ticks) asserting only
"settle pending" titles and `hooks["notify"] == []`. Mutation 34 "report a stuck clear on a restart or an unreachable
lock": the final line → the round-2 line (without the three new terms). `pyproject.toml`: add
`required_plugins = "pytest-timeout pytest-asyncio"` under `[tool.pytest.ini_options]` (an ini-file `--strict-config`
only warns; `required_plugins` errors at startup when a plugin is missing). Spec §4.4 bullet: mention the two guards.
