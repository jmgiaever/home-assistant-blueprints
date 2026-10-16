# Cabin auto-lock — one day window per arrival (amendment 2) implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop the cabin door from relocking itself during a stay. The blueprint writes the lock's passage window once
per arrival, running to 23:59 (or the night time), and never writes while the lock shows a live window; Home
Assistant's settle still ends the window when the cabin goes quiet.

**Architecture:** Only `automation/cabin_auto_lock.yaml` changes behaviour:
- the window's end no longer depends on the vacancy timer *H*;
- R0 (motion, presence) never writes to the lock;
- R1 (an unlock) and the 5-minute tick write only when the passage sensor shows no live window: to open the window,
  repair a failed write, or renew yesterday's day window after midnight;
- the `passage_slack` input goes;
- the two failure notifications get bounded lifetimes.

The test fake learns to behave like the lock where the new rules depend on it: a webhook recomputes the passage
sensor, and a live-write counter makes the whole suite fail on any write onto a live window.

**Tech Stack:**
- HA blueprint YAML and Jinja.
- `pytest-homeassistant-custom-component==0.13.357` (HA 2026.8.3) via uv, Python 3.14; ruff (F rules).
- `scripts/mutation_check.py`.
- Deployment over the SSH ControlMaster to the cabin Pi 5, plus the HA REST/WebSocket API with the long-lived token in
  `~/.config/hass-lav918-token`.

**Spec:** `docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (amendment 2, D41–D49).
- It amends `docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1, D28–D40),
  which amends `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` (base, D1–D27).
- The amendment's §2 holds the field evidence; §12 holds the review record.

**Spike provenance:** every code block below was run in a throwaway copy of this worktree before the plan was written.
- **Red/green:** each task's tests were seen failing on the previous task's code and passing on this task's code.
- **Mutations:** each of the 23 new mutations of Task 4 planned before execution, and the re-anchored night clamp,
  was seen killed. The 24th (T50b's) came from the Task 2 review, which saw it killed by its probe.
- **Field tool:** Task 5's field-week tool reproduced the hand analysis of the amendment-1 week (14 unexplained
  relocks).
- **Expected outcomes:** the "Expected" lines quote those runs.
- **Plan review:** an independent review applied the plan's literal text stage by stage and confirmed every anchor
  and count. Its findings are adopted here: T58's late tick, five more mutations, T44b, the field tools, and the
  deploy scripts.

## Global Constraints

- **Blueprint:**
  - File `automation/cabin_auto_lock.yaml`, installed on HA as `jmgiaever/cabin_auto_lock.yaml`.
  - `homeassistant.min_version: "2025.4.0"`. The cabin runs HA 2026.8.3 with `hass-ttlock` v0.15.0.
  - It contains no entity ids, names or site specifics. The only such literals are `zone.home` (D27), the sentinel
    `2000-01-01 00:00:00` / `978307200` (D29) and the boot mark `2000-07-01 00:00:00` (D36).
- **Test harness:**
  - Pin `pytest-homeassistant-custom-component==0.13.357`; `requires-python = ">=3.14.2"`.
  - The harness time zone is US/Pacific (`dt_util.DEFAULT_TIME_ZONE`).
  - Fixed-clock tests freeze **Wednesday 2026-09-23** local time.
- **HA never disarms auto-lock** (D32): the `policy` fixture fails the test on any `configure_autolock(enabled: false)`.
- **Order of writes** (D29): *W* is written **before** an opening `configure_passage_mode` and **after** a closing one.
- **Window** (D41):
  - `start` = now floored to the minute.
  - *E* = today's 23:59. When night is enabled and the configured night time (with its seconds) is still ahead today,
    *E* is the night time rounded **down** to the minute instead.
  - `auto_unlock: false`, `all_day: false`, `days: [today]`.
  - No write when *E* ≤ `start`.
- **Writers** (D43). `sensor_off` means the passage sensor reads `off`, not `unavailable`.
  - **R1** writes when (*W* none and the sensor is not `on`) or (*W* recorded and `sensor_off`).
  - **The tick**, while `now < H` and loaded ≥ 2 min, writes on `repair` or `renew`:
    - `repair` = *W* recorded, `sensor_off`, now < *W*;
    - `renew` = *W* equals yesterday's 23:59 (today's 23:59 minus one calendar day), `sensor_off`, and not (night
      enabled and the configured night time has passed today).
  - **R0** never writes.
- **No enabling write onto the fake's own live window** (D46): the `policy` fixture fails the test on any.
- **Notifications** (D49):
  - The arrival-failure notification appears only while `now < H`.
  - The stuck-clear projection also counts the boot mark, and starts at the first tick whose minute is ≥ *H* + 5 min.
  - Its `notify_actions` run once: at the tick whose minute lies in `[H + 5 min, H + 10 min)`.
  - "The tick's minute" is the run's start time floored to the minute (`start_ts`). This is exact unless a queued
    run starts 60 s or more after its tick, an accepted limit (spec D49).
- **Input `passage_slack` is removed** (D44).
- **Cloud discipline:** no test or script loops against the TTLock cloud faster than every 190 s.
- **Secrets:** never commit them (the HA token file, `list_records` output with passcodes).
- **Cabin:** the config dir is `/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data`; the Pi
  host has no `python3`.
- **Git:**
  - Branch `worktree-fix+auto-lock` in the worktree `.claude/worktrees/fix+auto-lock`.
  - Commit prefixes: `feat(cabin-auto-lock): …`, `test(cabin-auto-lock): …`, `docs(cabin-auto-lock): …`.
  - Never push to `master`; the user merges out.

## Review Focus

Five inputs the spec implies but no T-test in the spec pins. Each, with the behaviour a person would expect, gets a
test in Task 2 (`tests/test_11_day_window.py`, `test_rf1…`–`test_rf5…`):

1. **The nights around a DST change.** The midnight renewal must still find yesterday's 23:59, which is not 24 hours
   back on a 23- or 25-hour day. Expected: the 00:10 tick renews on both sides of both 2026 US/Pacific transitions.
   The rows for the morning after each transition are controls: a 24-hours-back calculation passes them, and the
   mutation "find yesterday's day end 24 h back" is killed by the other two rows.
2. **The passage sensor `unavailable` across midnight** (the gateway drops out). Expected: no renewal while it is
   unavailable, then one renewal once it reads `off`.
3. **An HA start event in the middle of a stay, with *W* restored intact.** Expected: the start run writes no boot
   mark (its `w_none` guard), nothing is written, and the settle clears as usual. The test fires only the start event;
   it does not model a reload or restored states.
4. **A second unlock in the minute 23:59** by someone already inside today's window. Expected: no write
   (*E* ≤ `start`); the 00:00 tick renews.
5. **An unlock while the passage sensor is `unavailable` and *W* is ahead** (a gateway hiccup mid-stay). Expected: no
   write, because the lock's own window keeps the door open; nothing happens when the sensor returns.

---

## File structure

| File | Responsibility | Change |
|---|---|---|
| `automation/cabin_auto_lock.yaml` | the blueprint | Task 2: description, `passage_helper` and `night_time` descriptions, `passage_slack` input and variable removed, window variables (`night_raw_ts`, `night_ts`, `prev_day_end_ts`, `end_ts`, `sensor_off`, `repair`, `renew`, `window_due`; `end_raw_ts`, `extend`, `night_ended_window` removed), write-section comment. Task 3: `window_failed`, `clear_failed`, the stuck-clear push condition |
| `tests/fakes.py` | TTLock service double | Task 1: `live_writes` counter, `event()` recomputes the sensor, `lose_window()` |
| `tests/conftest.py` | fixtures | Task 2: `passage_slack` out of `DEFAULT_INPUTS`; teardown asserts `live_writes == 0` |
| `tests/test_00_harness.py` | harness facts | Task 1: three fake tests |
| `tests/test_05_settle.py` | settle tests | Task 2: T9 with a real foreign window |
| `tests/test_07_stale_countdown.py` | R5 tests | Task 1: `lose_window()` in the "window vanished" test |
| `tests/test_10_window.py` | window geometry | Task 2: T28 end values |
| `tests/test_11_extension.py` → `tests/test_11_day_window.py` | the day window | Task 1: `lose_window()` in T39b. Task 2: renamed and rewritten (T30b, T38, T39b, T41–T54, T44b, RF1–RF5) |
| `tests/test_12_window_failures.py` | failure handling | Task 2: T31/T32 end values and one stale comment. Task 3: T55–T58 |
| `scripts/mutation_check.py` | mutation battery | Task 4: 5 retired, 5 re-anchored, 24 added (53 total) |
| `README.md` | user docs | Task 4: states table, failure paragraph, inputs table, design pointer |
| `scripts/cabin_field/field_week.py`, `scripts/cabin_field/fetch.py` | the field-week instrument (B10) | Task 5: new |
| `tests/test_30_cabin_field_week.py` | the field-week metrics on a synthetic day | Task 5: new |
| `docs/superpowers/acceptance/<deploy date YYYY-MM-DD>-cabin-auto-lock-day-window.md` | deploy and battery record | Tasks 7/8: new, named after the day of the deploy |

## Test harness conventions (used by every task)

- **Running tests:** run `uv run pytest -q` from the worktree root. A focused run looks like
  `uv run pytest tests/test_11_day_window.py -q -k t41`. The full suite takes about 2–3 min.
- **`policy()`** (conftest):
  - aligns the frozen clock to **M0:30.123456** of the current 5-minute block;
  - sets *H* := now and *W* := none, then sets up the automation;
  - advances 3 min of grace (`grace=True`), resets the label to `vacant` and clears the fake's calls.

  After `policy()` the next safety-net tick is 90 s away, then one every 5 min. The tick runs fire at :00:30.123 past
  the minute in fixed-clock tests, because `clock()` steps in 60 s from :30.123.
- **Clock position:**
  - `fixed_wall_clock` (autouse) moves every test to Wednesday 2026-09-23 14:00 before the harness has set its time
    zone, so a test that does not move the clock again runs at **07:00 local** (US/Pacific). Any test that asserts a
    start time or another wall-clock value calls `freezer.move_to(at(h, m))` **before** `await policy()`. (Found
    while validating this plan: an assertion of "14:03" failed with "07:03".)
  - `at(h, m)` = `datetime(2026, 9, 23, h, m, 30, 123456)` local.
  - An arrival after `policy()` at `at(14, 15)` happens at 14:18:30.
- **`clock(seconds, step=60)`** advances the frozen time in steps and fires due timers. It never calls
  `hass.async_block_till_done()`.
- **The fake:**
  - `fake.unlocked_by(...)` = the lock entity turns `unlocked`, then the record (two runs). `fake.event("…")` = one
    record (one run). `fake.auto_locked()` = the lock entity turns `locked` plus the record `Auto Lock`.
  - **From Task 1**, `event()` (and so `unlocked_by()` and `auto_locked()`) first recomputes the passage sensor from
    the schedule the fake holds, as a webhook's coordinator update does; a sensor the test set to `unavailable` stays
    so.
  - `fake.refresh_passage()` = a poll. `fake.lose_window()` = the lock no longer holds a schedule. `fake.set_passage(on)`
    forces the sensor; use it only to model a stale value, never a foreign window (put a real schedule in
    `fake.window` instead).
  - `fake.fail(service, n)` = the cloud accepts but nothing changes. `fake.raise_on(service, n)` = the call raises like
    `RequestFailed`, so the run dies at the call.
- **Times in expectations** are local `HH:MM` strings and local timestamps from `local_ts(2026, 9, 23, 23, 59)`.

---

### Task 1: Harness — the fake behaves like the lock where amendment 2 depends on it (D46, part 1)

**Why:** amendment 2's writers read the passage sensor, so the fake must refresh it where the integration does (on
every webhook). D46's suite-wide check needs a counter of enabling writes made while the fake's own schedule covers
now. Two tests model "the lock lost its window" by forcing the sensor `off` while the fake still holds a schedule;
they need `lose_window()` so that the schedule and the sensor agree. This task does not touch the blueprint, so the
whole suite must stay green.

**Files:**
- Modify: `tests/fakes.py`
- Modify: `tests/test_00_harness.py` (append three tests)
- Modify: `tests/test_07_stale_countdown.py` (one line in `test_t11_no_undo_when_the_window_vanished_during_the_countdown`)
- Modify: `tests/test_11_extension.py` (one line in `test_t39b_no_repair_while_the_passage_sensor_is_unavailable`)

**Interfaces:**
- Produces:
  - `FakeTTLock.live_writes: int` (never reset);
  - `FakeTTLock.lose_window() -> None`;
  - `FakeTTLock.event(description: str, operator: str | None = None)` now recomputes the passage sensor first.

- [ ] **Step 1: Write the failing tests** — append to `tests/test_00_harness.py`:

```python


async def test_fake_counts_enabling_writes_onto_its_live_window(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    """D46: writes made while the fake's own schedule covers now are counted, before the outcome is decided."""
    from datetime import datetime

    import pytest
    from homeassistant.util import dt as dt_util

    from .fakes import RequestFailed
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))   # a Wednesday
    window = {"entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
              "start_time": "14:18", "end_time": "23:59", "days": ["wed"]}
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 0                              # nothing held yet: an opening write
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    with pytest.raises(RequestFailed):
        await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 1                              # onto the live window, counted although it raised
    await hass.services.async_call("ttlock", "configure_passage_mode", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert fake.live_writes == 1                              # a clear is not an enabling write
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    freezer.move_to(datetime(2026, 9, 23, 23, 59, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 1                              # the held window ended at 23:59: not live


async def test_fake_webhook_recomputes_the_passage_sensor(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    """A webhook is a coordinator update: the sensor follows the held schedule, unless a test made it unavailable."""
    from datetime import datetime

    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "15:19", "days": ["wed"]}, blocking=True)
    freezer.move_to(datetime(2026, 9, 23, 15, 19, 5, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    assert hass.states.get(PASSAGE).state == "on"             # stale until a coordinator update
    fake.auto_locked()                                        # the firmware's relock record arrives
    assert hass.states.get(PASSAGE).state == "off"
    hass.states.async_set(PASSAGE, "unavailable")
    fake.event("unlock by fingerprint", "Joachim")
    assert hass.states.get(PASSAGE).state == "unavailable"    # an outage the test set up is kept


async def test_fake_lose_window_drops_the_schedule(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    from datetime import datetime

    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "23:59", "days": ["wed"]}, blocking=True)
    assert hass.states.get(PASSAGE).state == "on"
    fake.lose_window()
    assert fake.window is None and hass.states.get(PASSAGE).state == "off"
```

(The inline imports follow the style of the existing `test_fake_passage_mode_mirrors_the_schedule_and_the_clock` in
the same file.)

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_00_harness.py -q`
Expected: 3 failed, 5 passed. `live_writes` and `lose_window` raise `AttributeError`; the webhook test fails at
`assert hass.states.get(PASSAGE).state == "off"`.

- [ ] **Step 3: Implement in `tests/fakes.py`**

In `FakeTTLock.__init__`, after the line `self.disarms = 0 …`, add:

```python
        self.live_writes = 0                             # enabling passage writes while the held window covers now; never reset (D46)
```

In `_configure_passage_mode`, between the `helper_at_call` block and `if not self._accept(...)`, add the count, so that
writes that raise or fail silently are counted too. The method becomes:

```python
    async def _configure_passage_mode(self, call: ServiceCall) -> None:
        if self.passage_helper_entity:
            state = self.hass.states.get(self.passage_helper_entity)
            self.helper_at_call.append(float(state.attributes["timestamp"]) if state and "timestamp" in state.attributes else None)
        if call.data.get("enabled") and self._window_active():
            self.live_writes += 1
        if not self._accept("ttlock.configure_passage_mode", call):
            return
        if call.data.get("enabled"):
            self.window = {k: call.data.get(k) for k in ("start_time", "end_time", "days", "auto_unlock", "all_day")}
        else:
            self.window = None
        self.refresh_passage()
```

Replace the method `event`:

```python
    def event(self, description: str, operator: str | None = None) -> None:
        """A webhook record: a coordinator update recomputes the passage sensor, then the last-operator and
        last-trigger sensors update. A sensor a test made unavailable stays so."""
        if self.hass.states.get(PASSAGE).state != "unavailable":
            self.refresh_passage()
        if operator is not None:
            self.hass.states.async_set(OPERATOR, operator)
        self.hass.states.async_set(TRIGGER, description)
```

Insert directly above `def set_passage`:

```python
    def lose_window(self) -> None:
        """The lock no longer holds a schedule (lost, or never stored): drop it and recompute the sensor."""
        self.window = None
        self.refresh_passage()

```

- [ ] **Step 4: Two tests model "the lock lost its window": make the fake agree**

In `tests/test_07_stale_countdown.py` (`test_t11_no_undo_when_the_window_vanished_during_the_countdown`) replace

```python
    fake.set_passage(on=False)                            # the lock reports the window gone, 10 s into the countdown
```

with

```python
    fake.lose_window()                                    # the lock reports the window gone, 10 s into the countdown
```

In `tests/test_11_extension.py` (`test_t39b_no_repair_while_the_passage_sensor_is_unavailable`) replace

```python
    fake.set_passage(False)                               # back, and the lock lost its window
```

with

```python
    fake.lose_window()                                    # back, and the lock lost its window
```

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q` and `uv run ruff check .`
Expected: `357 passed` (354 before + 3) and `All checks passed!`. Only the fake changed: the 188 existing cabin tests
stay green on the amendment-1 blueprint (verified in the spike).

- [ ] **Step 6: Commit**

```bash
git add tests/fakes.py tests/test_00_harness.py tests/test_07_stale_countdown.py tests/test_11_extension.py
git commit -m "test(cabin-auto-lock): the fake recomputes the passage sensor on webhooks, counts writes onto its live window, can lose its window (D46)"
```

---

### Task 2: The day window — R0 never writes, R1 and the tick only without a live window, the midnight renewal (D41–D44, D46)

**Why:**
- **D41:** *E* no longer depends on *H*.
- **D42:** R0 never writes.
- **D43:** R1 and the tick write only while the sensor shows no live window; the tick renews only yesterday's 23:59
  window, and never after today's night time.
- **D44:** `passage_slack` goes.
- **D46:** the suite fails on any write onto the fake's live window.

The tests come first. The suite-wide assertion turns every amendment-1 extension in the existing tests into a failure,
which is the point.

**Files:**
- Modify: `tests/conftest.py` (`DEFAULT_INPUTS`; the `policy` fixture's teardown)
- Rename and rewrite: `tests/test_11_extension.py` → `tests/test_11_day_window.py`
- Modify: `tests/test_10_window.py` (T28 values)
- Modify: `tests/test_12_window_failures.py` (T31/T32 values, one stale comment)
- Modify: `tests/test_05_settle.py` (T9)
- Modify: `automation/cabin_auto_lock.yaml`

**Interfaces:**
- Consumes (from Task 1): `fake.live_writes`, `fake.lose_window()`, and `fake.event()` recomputing the sensor.
- Produces, in the blueprint's action-level `variables:` step (read by Task 3 and Task 4's anchors):
  - `night_raw_ts`, `night_ts`, `prev_day_end_ts`, `end_ts`;
  - `sensor_off`, `repair`, `renew`, `window_due`.
- The test helpers `motion()`, `set_w()` and `late_arrival_then_relock()` live in `tests/test_11_day_window.py`.

- [ ] **Step 1: conftest — drop the slack input, assert "no write onto a live window" at teardown**

In `tests/conftest.py` delete the line

```python
    "passage_slack": 15,
```

and, at the end of the `policy` fixture, below the existing last line
`    assert fake.disarms == 0, "the automation disabled auto-lock (D32 forbids it)"`, add:

```python
    assert fake.live_writes == 0, "the automation wrote onto a live window (D43/D46 forbid it)"
```

In the same file, correct the first sentence of the `fixed_wall_clock` docstring. Replace

```python
    """Every test starts on Wednesday 2026-09-23 14:00 local. The suite must never depend on the real clock:
```

with

```python
    """Every test starts on Wednesday 2026-09-23 at 14:00 in the time zone in force when this fixture runs, which is
    before the harness sets US/Pacific: a test that does not move the clock again runs at 07:00 local. The suite must
    never depend on the real clock:
```

- [ ] **Step 2: Rename the extension tests' file and replace its content**

```bash
git mv tests/test_11_extension.py tests/test_11_day_window.py
```

Replace the whole content of `tests/test_11_day_window.py` with:

```python
"""Amendment 2: one day window per arrival. R0 never writes; R1 and the tick write only while the lock shows no live
window; the 00:00 tick carries an occupied cabin across midnight (D41–D44, D46)."""

from datetime import datetime

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.util import dt as dt_util

from .conftest import (BLUEPRINT, CLEAR, JOACHIM, KITCHEN, LIVING, PASSAGE_HELPER, VACATE, at, local_ts, open_data,
                       w_is_none, w_ts)
from .fakes import LOCK, PASSAGE, FakeTTLock

MIN = 60
BOOT_MARK = "2000-07-01 00:00:00"      # what the ha_start run records; "none" for every other rule (D36)


async def motion(hass, entity: str = KITCHEN) -> None:
    hass.states.async_set(entity, "on")
    await hass.async_block_till_done()
    hass.states.async_set(entity, "off")
    await hass.async_block_till_done()


async def set_w(hass, ts: float) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": PASSAGE_HELPER, "timestamp": ts}, blocking=True)


async def late_arrival_then_relock(hass, fake: FakeTTLock, clock) -> None:
    """Arrival at 23:43:30 (window 23:43–23:59, W = 23:59); at 23:59:10 the firmware's relock record arrives (field:
    23:59:05–13 on all four nights), a webhook that recomputes the sensor to off."""
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(15 * MIN + 40, step=20)                   # 23:59:10
    fake.auto_locked()
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "off"


async def test_t47_the_blueprint_has_no_passage_slack_input() -> None:
    assert "passage_slack" not in BLUEPRINT.read_text()


async def test_t41_a_long_active_stay_writes_the_window_once(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]
    fake.reset_calls()
    for i in range(48):                                   # 8 h: living-area motion every 10 min, presence every hour
        await clock(10 * MIN)
        await motion(hass, LIVING if i % 2 else KITCHEN)
        if i % 6 == 0:
            hass.states.async_set(JOACHIM, "home" if (i // 6) % 2 == 0 else "not_home")
            await hass.async_block_till_done()
    assert fake.calls == []                               # 22:18:30: H tracked all day, the lock was never rewritten
    assert hass.states.get(PASSAGE).state == "on"
    await clock(46 * MIN)                                 # quiet from 22:18:30: the settle at 23:03:31
    assert fake.calls == VACATE
    assert w_is_none(hass)


async def test_t42_r0_never_writes_not_even_to_repair_a_failed_arrival_write(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")   # the arrival write raises: W = 23:59 recorded, sensor off
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    fake.reset_calls()
    await motion(hass, KITCHEN)
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await motion(hass, LIVING)
    assert fake.calls == []                               # the repair belongs to R1 and the tick
    await clock(90, step=90)                              # the 14:20 tick repairs
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:20", "23:59", "wed")]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t42_r0_never_writes_late_at_night(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:13–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 23:30:30
    await motion(hass)                                    # H = 00:15:31 > W = 23:59: nothing to extend
    await clock(29 * MIN)                                 # 23:59:30: W has passed
    fake.refresh_passage()                                # a poll: the window ended
    await motion(hass)
    assert fake.calls == []


async def test_t30b_the_0000_tick_renews_the_day_window_once_the_relock_record_arrived(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    await late_arrival_then_relock(hass, fake, clock)     # 23:59:10, sensor off, H = 00:28:31
    await clock(60, step=50)                              # the 00:00 tick: W is yesterday's day end, the sensor off
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu")]
    assert w_ts(hass) == local_ts(2026, 9, 24, 23, 59)
    assert fake.window["start_time"] == "00:00"           # T36: start is recomputed at every write
    await clock(5 * MIN)
    await motion(hass)                                    # R0 writes nothing
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1


async def test_t30b_no_renewal_while_the_sensor_still_reads_on(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 00:00:30: no coordinator update since 23:43, the sensor is stale on
    assert fake.calls == []
    fake.refresh_passage()                                # a poll at 00:03
    await clock(5 * MIN)                                  # the 00:05 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:05", "23:59", "thu")]


async def test_t48_a_failed_renewal_is_repaired_by_the_next_tick(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()
    await late_arrival_then_relock(hass, fake, clock)
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(60, step=50)                              # the 00:00 renewal raises: W = Thu 23:59 recorded, sensor off
    assert w_ts(hass) == local_ts(2026, 9, 24, 23, 59)
    assert hass.states.get(PASSAGE).state == "off"
    await clock(5 * MIN)                                  # the 00:05 tick repairs
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu"),
                                                             open_data("00:05", "23:59", "thu")]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t49_the_renewal_ends_at_the_night_time(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy(night_enabled=True, night_time="23:00:00")   # arrival after the night time: E = 23:59
    await late_arrival_then_relock(hass, fake, clock)
    await clock(60, step=50)
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:00", "thu")]


async def test_t50_a_cabin_that_settled_before_midnight_gets_no_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # H = 23:58:31
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(47 * MIN)                                 # 00:00:30: settled at 23:58:31, the 00:00 tick finds W none
    assert fake.calls == VACATE
    assert w_is_none(hass)

async def test_t50b_a_settled_cabin_whose_clear_raised_gets_no_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    """The tick renews only while the cabin is occupied (D43: now < H), even with yesterday's day end in W."""
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # H = 23:58:31, window 23:13–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # 23:59:30: settled at 23:58:31; the clear raised (W = 23:59 kept)
    assert fake.calls == VACATE
    fake.refresh_passage()                                # a poll: the window ended at 23:59
    await clock(6 * MIN)                                  # the 00:00 and 00:05 ticks: settled, so no renewal
    assert fake.calls == VACATE + [CLEAR]                 # the 00:00 settle only retried the clear


async def test_t51_a_restored_older_w_never_rewrites_the_live_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()
    await late_arrival_then_relock(hass, fake, clock)
    await clock(60, step=50)                              # 00:00:00 renewal: the lock holds 00:00–23:59 thu, live
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    await set_w(hass, local_ts(2026, 9, 23, 23, 59))      # a restart restored W from before the renewal
    await motion(hass)                                    # someone is up: still occupied
    await clock(10 * MIN)                                 # the 00:05 and 00:10 ticks
    fake.event("unlock by fingerprint", operator="Joachim")   # and an unlock (the webhook recomputes: on)
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1   # neither the tick nor R1 wrote onto it


async def test_t52_only_yesterdays_day_end_is_renewed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(0, 5))
    await policy()                                        # Wed 00:08:30, no window
    await motion(hass)                                    # occupied (H = 00:53:31) without a window
    await set_w(hass, local_ts(2026, 9, 21, 23, 59))      # a stale W from Monday (HA was down across a midnight)
    await clock(5 * MIN)                                  # the 00:10 tick
    assert fake.calls == []                               # motion never opens a window, also not via a stale W
    await set_w(hass, local_ts(2026, 9, 22, 23, 59))      # yesterday's day end: a stay carried across midnight
    await clock(5 * MIN)                                  # the 00:15 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:15", "23:59", "wed")]


async def test_t53_no_renewal_once_todays_night_time_has_passed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy(night_enabled=True, night_time="00:00:00")
    await late_arrival_then_relock(hass, fake, clock)     # E = 23:59 (the night time was not ahead at the arrival)
    await motion(hass)                                    # someone is up: H = 00:44:11
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(60, step=50)                              # 00:00: R4 (door already locked) clears; the clear raises
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)    # W kept, the sensor off: yesterday's day end
    await clock(5 * MIN)                                  # the 00:05 tick: the night time 00:00 has passed
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [False]   # R4's clear, no renewal


async def test_t54_a_night_time_with_seconds_ends_the_window_on_the_minute(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="22:30:30")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("22:23", "22:30", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 22, 30)    # W is what the lock holds (D41)
    fake.reset_calls()
    await clock(6 * MIN + 40, step=20)                    # 22:30:10: the window ended; the night time is still ahead
    fake.event("unlock by fingerprint", operator="Joachim")   # W passed, sensor off, but E = 22:30 ≤ start: no write
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == []


async def test_t43_an_unlock_writes_a_new_window_when_w_has_passed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 22:23–23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(37 * MIN)                                 # 23:00:30: R4 locked, the clear raised (W = 23:00 kept)
    assert fake.calls == VACATE
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    await motion(hass)                                    # someone is up: H = 23:45:31, no settle
    fake.refresh_passage()                                # the lock's window ended at 23:00 (a poll notices)
    await clock(29 * MIN)                                 # 23:29:30: no tick wrote anything (T45)
    assert fake.calls == VACATE
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("23:29", "23:59", "wed")
    assert hass.states.get(PASSAGE).state == "on"


async def test_t44_an_unlock_leaves_a_live_window_alone_when_ha_lost_its_record(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # the lock holds 14:18–23:59
    await hass.async_block_till_done()
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": PASSAGE_HELPER, "datetime": BOOT_MARK}, blocking=True)
    fake.reset_calls()                                    # a restart restored W from before the arrival; the start run marked it
    await clock(20 * MIN)                                 # 14:38:30
    fake.event("unlock by fingerprint", operator="Joachim")   # the door opens inside the live window
    await hass.async_block_till_done()
    await clock(30, step=30)
    assert fake.calls == []                               # no rewrite onto the live window (D43)
    assert hass.states.get(PASSAGE).state == "on"
    await clock(46 * MIN)                                 # the settle at 15:23:31: lock, then the boot clear
    assert fake.calls == VACATE
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"


async def test_t44b_an_arrival_writes_although_the_sensor_is_unavailable(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30, W none
    hass.states.async_set(PASSAGE, "unavailable")         # the sensor glitched; HA has no window on record
    await hass.async_block_till_done()
    fake.event("unlock by fingerprint", operator="Joachim")   # W none and the sensor not on: R1 writes (D43)
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]


async def test_t45_the_tick_never_renews_a_window_the_night_time_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 22:23–23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(37 * MIN)                                 # 23:00:30: R4 locked, the clear raised (W = 23:00 kept)
    assert fake.calls == VACATE
    fake.refresh_passage()                                # the lock's window ended at 23:00
    for _ in range(9):                                    # someone is up until 00:30: H stays ahead, no settle
        await motion(hass)
        await clock(10 * MIN)
    assert fake.calls == VACATE                           # the 23:05 … 00:30 ticks renewed nothing, also after midnight
    fake.event("unlock by fingerprint", operator="Joachim")   # 00:30:30: only an unlock reopens
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("00:30", "23:00", "thu")


async def test_t46_the_tick_never_writes_while_the_window_is_live(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    for _ in range(8):                                    # 2 h of ticks with W ahead and the sensor on
        await clock(15 * MIN)
        await motion(hass)
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "on"


async def test_t38_r0_never_opens_a_window_after_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(46 * MIN)                                 # settled: locked, window cleared, W none
    fake.reset_calls()
    await motion(hass, LIVING)                            # a guest without a code moves inside, or a false trigger
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "off"


async def test_t39b_no_repair_while_the_passage_sensor_is_unavailable(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the lock dropped off the gateway mid-stay
    await hass.async_block_till_done()
    await clock(11 * MIN)                                 # two safety-net ticks: no cloud writes into the void
    assert fake.calls == []
    fake.lose_window()                                    # back, and the lock lost its window
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the next tick repairs it once
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"
    assert hass.states.get(LOCK).state == "unlocked"
    assert CLEAR not in fake.calls


# ---- Review Focus (plan): inputs the spec implies but no T-test pinned ----

@pytest.mark.parametrize(("now", "w_day", "day"), [
    (datetime(2026, 3, 8, 0, 5), (2026, 3, 7), "sun"),    # the night the clocks spring forward (US/Pacific)
    (datetime(2026, 3, 9, 0, 5), (2026, 3, 8), "mon"),    # control: the morning after the 23-hour day
    (datetime(2026, 11, 1, 0, 5), (2026, 10, 31), "sun"), # the night the clocks fall back
    (datetime(2026, 11, 2, 0, 5), (2026, 11, 1), "mon"),  # control: the morning after the 25-hour day
])
async def test_rf1_the_renewal_finds_yesterdays_day_end_across_dst(hass, fake: FakeTTLock, policy, clock, freezer, now, w_day, day) -> None:
    freezer.move_to(now.replace(second=30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await policy()                                        # 00:08:30
    await motion(hass)                                    # occupied (H ahead), no window yet
    await set_w(hass, local_ts(*w_day, 23, 59))           # a stay carried across that midnight
    await clock(5 * MIN)                                  # the 00:10 tick
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:10", "23:59", day)]


async def test_rf2_no_renewal_while_the_sensor_is_unavailable_then_one_once_it_reads_off(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:43–23:59, H = 00:28:31
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(15 * MIN + 40, step=20)                   # 23:59:10
    hass.states.async_set(PASSAGE, "unavailable")         # the gateway drops out around midnight
    await hass.async_block_till_done()
    await clock(9 * MIN, step=30)                         # 00:08:10: the 00:00 and 00:05 ticks
    assert fake.calls == []                               # no renewal into the void
    fake.refresh_passage()                                # back: the window ended, the sensor reads off
    await hass.async_block_till_done()
    await clock(2 * MIN)                                  # the 00:10 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:10", "23:59", "thu")]


async def test_rf3_an_ha_start_mid_stay_with_w_intact_writes_nothing_and_the_settle_clears(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()                                        # 07:03:30 (the clock is not moved: see the conventions)
    fake.unlocked_by("unlock by fingerprint", "Joachim")  # window 07:03–23:59, W = 23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)      # an HA start with W restored intact: the start run writes no boot mark
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    await motion(hass)
    await clock(30 * MIN)
    assert fake.calls == []
    await clock(46 * MIN)                                 # the settle
    assert fake.calls == VACATE and w_is_none(hass)


async def test_rf4_an_unlock_in_the_minute_2359_writes_nothing_and_the_0000_tick_renews(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:43–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(16 * MIN, step=30)                        # 23:59:30: the window has ended
    fake.event("unlock by fingerprint", operator="Joachim")   # W passed, sensor off, but E = 23:59 ≤ start
    await hass.async_block_till_done()
    assert fake.calls == []
    await clock(60, step=30)                              # the 00:00 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu")]


async def test_rf5_an_unlock_while_the_sensor_is_unavailable_writes_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")  # the lock holds the day window
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the gateway hiccups
    await hass.async_block_till_done()
    fake.event("unlock by passcode", operator="Lukas")    # the lock's own window keeps the door open
    await hass.async_block_till_done()
    assert fake.calls == []
    fake.refresh_passage()                                # back: still on
    await hass.async_block_till_done()
    await clock(10 * MIN)
    assert fake.calls == []
```

- [ ] **Step 3: Existing tests whose expected end was *H* + slack**

In `tests/test_10_window.py`:
- replace `open_data("14:18", "15:19", "wed")` (1×) with `open_data("14:18", "23:59", "wed")`;
- replace the line
  `    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 19)             # H = 15:03:31 + 15 min, ceiled to the minute`
  with
  `    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)             # E: the end of the day, independent of H (D41)`;
- then replace the remaining `local_ts(2026, 9, 23, 15, 19)` (2×) with `local_ts(2026, 9, 23, 23, 59)`.

In `tests/test_12_window_failures.py`:
- replace `open_data("14:18", "15:19", "wed")` → `open_data("14:18", "23:59", "wed")`;
- replace `open_data("14:20", "15:20", "wed")` → `open_data("14:20", "23:59", "wed")`;
- replace `open_data("14:25", "15:20", "wed")` → `open_data("14:25", "23:59", "wed")`;
- replace the line
  `    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 20)   # H = 15:04:41 + 15 min, ceiled`
  with
  `    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # the same E: rewriting the helper changes nothing`;
- then replace the remaining `local_ts(2026, 9, 23, 15, 19)` (3×) with `local_ts(2026, 9, 23, 23, 59)`;
- in T31, replace the comment `# H = 15:04:41 < W: no write; the failure is 70 s old → notify` with
  `# R0 never writes; the failure is 70 s old → notify`.

- [ ] **Step 4: T9 models the foreign window with a real schedule**

The webhook refresh from Task 1 would erase a forced sensor, and amendment 2's point here is that the unlock leaves a
live window alone. The old tail (a forced `off` after the clear) was already a no-op.

In `tests/test_05_settle.py`, replace the body of `test_t9_the_passage_sensor_never_suppresses_a_settle`:

```python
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
```

with

```python
    await policy()
    fake.window = {"start_time": "00:00", "end_time": "23:59", "days": ["wed"], "auto_unlock": False, "all_day": False}
    fake.refresh_passage()                                # a foreign window HA has no record of (W none), live
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)                # the unlock leaves the live window alone (D43)
    assert fake.window["start_time"] == "00:00"
    await clock(46 * MIN)
    assert fake.calls == VACATE                           # locked at H, and the window was cleared
    assert fake.window is None
```

- [ ] **Step 5: Run the suite and see it fail**

Run: `uv run pytest -q tests/test_0*.py tests/test_1*.py`
Expected: **26 failed, 187 passed, 6 errors.**
- The failures are:
  - T9;
  - T28 ×2;
  - in `test_11_day_window.py`: T47, T41, T42 (failed arrival), T30b ×2, T48, T49, T51, T52, T54, T44, T44b, T45,
    T46, RF1 ×4, RF2, RF3, RF4. T44b fails on its value: amendment 1 writes end "15:19", where the test expects
    "23:59";
  - T31 and T32 (raising clear) in `test_12_window_failures.py`.
- The errors are the new teardown assertion (`the automation wrote onto a live window`) in
  `test_t6_activity_at_h_postpones_until_next_off`, T9, T51, T44, T45 and T46. These are amendment 1's extensions
  rewriting the live window.
- T42 (late night), T43, T50, T50b, T53, T38, T39b and RF5 already pass on amendment 1. They guard the new rules, and
  Task 4's mutations make them bite.

- [ ] **Step 6: Implement in `automation/cabin_auto_lock.yaml`** (seven replacements; each old text occurs exactly once)

(a) The description paragraph. Replace from `    OCCUPIED = the lock holds a passage window from the arrival until the vacancy timer plus a`
through `    in github.com/jmgiaever/home-assistant-blueprints.` with:

```yaml
    OCCUPIED = the lock holds a passage window from the arrival until 23:59 (or the night time):
    every unlock stays unlocked, and Home Assistant ends the window as soon as the cabin settles. If
    Home Assistant dies or cannot reach the lock, the lock's own firmware locks the door when the
    window ends. Auto-lock stays armed at all times. RESTING = the household is here but quiet: the
    window ends and the bolt follows the resting policy. VACANT = nobody is here: bolt locked, no
    window. An explicit lock (keypad lock key, app, dashboard, voice) vacates at once. Two
    input_datetime helpers make the timers restart-proof. Enabling this blueprint takes over the
    lock's passage-mode schedule.
    Design and decisions: docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md,
    docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md and
    docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md
    in github.com/jmgiaever/home-assistant-blueprints.
```

(b) The passage helper's description. Replace

```yaml
            the end of the window this automation last wrote to the lock, and survives restarts.
```

with

```yaml
            the end of the window this automation last wrote to the lock (23:59 or the night time), and
            survives restarts.
```

(c) Delete the whole `passage_slack:` input: the 13 lines from `        passage_slack:` through the `mode: box` that
follows it, directly above `        armed_seconds:`.

(d) Delete the variable line `  passage_slack: !input passage_slack`.

(e) In the action-level `variables:` step, replace

```yaml
      start_ts: "{{ (exec_ts // 60 * 60) | int }}"
      end_raw_ts: "{{ (((h_now + passage_slack * 60) / 60) | round(0, 'ceil') * 60) | int }}"
      day_end_ts: "{{ today_at('23:59:00').timestamp() | int }}"
      night_ts: "{{ today_at(night_time).timestamp() | int }}"
      end_ts: >-
        {%- set e = [end_raw_ts, day_end_ts] | min -%}
        {{ ([e, night_ts] | min) if (night_enabled and night_ts > exec_ts) else e }}
      start_hhmm: "{{ start_ts | timestamp_custom('%H:%M', true) }}"
      end_hhmm: "{{ end_ts | timestamp_custom('%H:%M', true) }}"
      today_key: "{{ ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'][(exec_ts | timestamp_custom('%u', true) | int) - 1] }}"
      extend: "{{ h_now > w_ts and end_ts > w_ts }}"
      repair: "{{ not w_none and is_state(passage_mode_sensor, 'off') and exec_ts < w_ts }}"
      night_ended_window: "{{ night_enabled and exec_ts >= night_ts and w_ts <= night_ts }}"
      window_due: >-
        {%- if occupy_requested and operator_trusted and event_is_fresh -%}{{ w_none or extend or repair }}
        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and not night_ended_window and extend }}
        {%- elif trigger.id == 'safety_net' -%}{{ automation_age >= 120 and exec_ts < h_now and not w_none and not night_ended_window and (extend or repair) }}
        {%- else -%}{{ false }}{%- endif -%}
```

with

```yaml
      start_ts: "{{ (exec_ts // 60 * 60) | int }}"
      day_end_ts: "{{ today_at('23:59:00').timestamp() | int }}"
      night_raw_ts: "{{ today_at(night_time).timestamp() }}"
      night_ts: "{{ (night_raw_ts // 60 * 60) | int }}"
      prev_day_end_ts: "{{ (today_at('23:59:00') - timedelta(days=1)).timestamp() | int }}"
      end_ts: "{{ ([day_end_ts, night_ts] | min) if (night_enabled and night_raw_ts > exec_ts) else day_end_ts }}"
      start_hhmm: "{{ start_ts | timestamp_custom('%H:%M', true) }}"
      end_hhmm: "{{ end_ts | timestamp_custom('%H:%M', true) }}"
      today_key: "{{ ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'][(exec_ts | timestamp_custom('%u', true) | int) - 1] }}"
      sensor_off: "{{ is_state(passage_mode_sensor, 'off') }}"
      repair: "{{ not w_none and sensor_off and exec_ts < w_ts }}"
      renew: "{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}"
      window_due: >-
        {%- if occupy_requested and operator_trusted and event_is_fresh -%}{{ (w_none and not live) or (not w_none and sensor_off) }}
        {%- elif trigger.id == 'safety_net' -%}{{ automation_age >= 120 and exec_ts < h_now and (repair or renew) }}
        {%- else -%}{{ false }}{%- endif -%}
```

Why each piece:
- `night_raw_ts` decides "still ahead" on the configured time, and `night_ts` is *E* rounded down to the minute
  (D41).
- `prev_day_end_ts` uses calendar arithmetic. `today_at` is zone-aware, so subtracting one day keeps the wall clock
  across DST; that is RF1.
- `renew` replaces amendment 1's `night_ended_window`. A window the night time ended has *W* = that night time, never
  yesterday's 23:59.
- R1's condition is "no live window": with *W* recorded the sensor must read `off`, and with *W* none it must not
  read `on` (D43).

(f) The write section's comment. Replace

```yaml
  # ---- write the window (R1 opens, extends or repairs; the safety net extends or repairs); W is recorded BEFORE the call (D29) ----
```

with

```yaml
  # ---- write the window: R1 opens or repairs it, the tick repairs it or renews yesterday's after midnight, R0 never
  #      writes, and nobody writes while the sensor shows a live window (D41–D43); W is recorded BEFORE the call (D29) ----
```

(g) The `night_time` input gets a description (spec §5). Replace

```yaml
        night_time:
          name: Night time
          default: "23:00:00"
```

with

```yaml
        night_time:
          name: Night time
          description: >-
            When night is on, the door locks at this time and the passage window ends then (rounded down to the
            minute). It is the only setting that ends the window before 23:59.
          default: "23:00:00"
```

- [ ] **Step 7: Run the suite and see it pass**

Run: `uv run pytest -q` and `uv run ruff check .`
Expected: `379 passed` (357 − the 7 tests of the old `test_11_extension.py` + 29 in `test_11_day_window.py`), and
`All checks passed!`.

- [ ] **Step 8: Commit**

```bash
git add automation/cabin_auto_lock.yaml tests/conftest.py tests/test_11_day_window.py tests/test_10_window.py tests/test_12_window_failures.py tests/test_05_settle.py
git commit -m "feat(cabin-auto-lock): one day window per arrival — no write onto a live window, midnight renewal, slack input removed (D41–D44, D46)"
```

---

### Task 3: Notification lifetimes (D49)

**Why:** with *E* at the end of the day a failure can last hours. Three changes follow:
- The stuck-clear projection would otherwise push `notify_actions` every 5 min until 23:59. It now pushes once,
  judged on the tick's minute, so a late run neither skips nor repeats the push.
- The arrival-failure projection would keep saying "retrying" after the settle, when nothing retries.
- A stuck boot clear now leaves a window up to a day long and must be reported.

**Files:**
- Modify: `tests/test_12_window_failures.py` (append four tests)
- Modify: `automation/cabin_auto_lock.yaml` (three replacements)

**Interfaces:**
- Consumes (from Task 2): the variables `start_ts`, `h_now`, `boot_pending`, `w_none` and `live` of the action-level
  `variables:` step.

- [ ] **Step 1: Write the failing tests** — append to `tests/test_12_window_failures.py` (its imports already cover
`at`, `set_helper`, `dt_util`, `PASSAGE`, `FakeTTLock`, `MIN` and `WINDOW_NOTIFICATION`):

```python


STUCK_CLEAR = "Cabin auto-lock: could not end the passage window"


async def test_t55_a_stuck_clear_pushes_the_notify_actions_once(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """With the window running to 23:59 a clear can stay stuck for hours: notify once, keep the notification (D49)."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.raise_on("ttlock.configure_passage_mode", times=100)   # the cloud keeps failing the clear
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    await clock(60 * MIN)                                 # twelve more ticks, every one retries and raises
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert len(hooks["notify"]) == 1                      # the 15:10 tick only
    assert hass.states.get(PASSAGE).state == "on"


async def test_t56_an_arrival_failure_is_reported_only_while_occupied(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.raise_on("ttlock.configure_passage_mode", times=100)   # gateway offline for good: every write raises
    fake.event("unlock by fingerprint", operator="Joachim")   # W = 23:59 recorded, sensor off, H = 15:03:31
    await hass.async_block_till_done()
    await clock(45 * MIN)                                 # 15:03:30: repairs raised every tick while occupied
    created = len([c for c in notifications["create"] if c.data["notification_id"] == WINDOW_NOTIFICATION])
    pushed = len(hooks["notify"])
    assert created > 0 and pushed > 0
    await clock(60 * MIN)                                 # settled at 15:03:31 (the clear raises); an hour of ticks
    assert len([c for c in notifications["create"] if c.data["notification_id"] == WINDOW_NOTIFICATION]) == created
    assert len(hooks["notify"]) == pushed                 # no "retrying" message once nothing is retried


async def test_t57_a_stuck_boot_clear_is_reported(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    """HA lost W (boot mark) while the lock held the day window, and the boot clear keeps failing (D49)."""
    await policy(grace=False)
    fake.set_lock_state("unlocked")                       # occupied before the restart: its run writes the day window
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": "input_datetime.hytta_passage_until", "datetime": "2000-07-01 00:00:00"}, blocking=True)
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)   # the restored H is long past
    fake.raise_on("ttlock.configure_passage_mode", times=100)
    await clock(15 * MIN)                                 # the first settle tick tries the boot clear; later ticks too
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]


async def test_t58_the_stuck_clear_push_happens_once_however_late_the_tick_runs(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """The push is judged on the tick's minute, not on the run's clock: a late run neither skips nor repeats it (D49)."""
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(6 * MIN + 39.877, step=60)                # 14:25:10.000
    fake.raise_on("ttlock.configure_passage_mode", times=100)
    fake.event("lock by lock key")                        # R2: H := 14:25:10, bolt; the clear raises, the window stays live
    await hass.async_block_till_done()
    await clock(305, step=305)                            # the 14:30 tick runs late, at 14:30:15: past H + 5 min by the run's clock, not by its minute
    assert hooks["notify"] == []
    await clock(300, step=300)                            # the 14:35 tick runs late, at 14:35:15: past H + 10 min by the run's clock
    assert len(hooks["notify"]) == 1
    await clock(30 * MIN)
    assert len(hooks["notify"]) == 1
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_12_window_failures.py -q -k "t55 or t56 or t57 or t58"`
Expected: 4 failed:
- T55: one push per tick;
- T56: the "retrying" notification and pushes continue after the settle;
- T57: the stuck-clear title is absent;
- T58: one push per tick.

- [ ] **Step 3: Implement in `automation/cabin_auto_lock.yaml`** (three replacements)

(a) `window_failed`: replace

```yaml
        {{ not w_none and exec_ts < w_ts and not live and not is_state(passage_mode_sensor, 'unavailable')
```

with

```yaml
        {{ not w_none and exec_ts < w_ts and exec_ts < h_now and not live and not is_state(passage_mode_sensor, 'unavailable')
```

(b) `clear_failed`: replace

```yaml
      clear_failed: "{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}"
```

with

```yaml
      clear_failed: "{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}"
```

(c) The stuck-clear push. Below the `could not end the passage window` notification, replace

```yaml
      - if:
          - condition: template
            value_template: "{{ trigger.id == 'safety_net' }}"
        then:
          - sequence: !input notify_actions
            continue_on_error: true
  # ---- write the window: R1 opens or repairs it,
```

with

```yaml
      - if:
          - condition: template
            value_template: "{{ trigger.id == 'safety_net' and start_ts < h_now + 600 }}"
        then:
          - sequence: !input notify_actions
            continue_on_error: true
  # ---- write the window: R1 opens or repairs it,
```

Only that block changes. The arrival-failure block above it has the same four lines and keeps them.

- [ ] **Step 4: Run the suite and see it pass**

Run: `uv run pytest -q` and `uv run ruff check .`
Expected: `383 passed` and `All checks passed!`.

- [ ] **Step 5: Commit**

```bash
git add automation/cabin_auto_lock.yaml tests/test_12_window_failures.py
git commit -m "feat(cabin-auto-lock): bounded failure notifications — arrival failure only while occupied, stuck clear incl. boot mark, one push (D49)"
```

---

### Task 4: Mutation battery and README

**Why:**
- Spec §7 lists the mutations: each must turn the suite red. Five of amendment 1's target removed code; five
  anchors changed text.
- The README tells installers what the window does and which inputs exist.

**Files:**
- Modify: `scripts/mutation_check.py` (the `MUTATIONS` list only)
- Modify: `README.md`

**Interfaces:**
- Consumes: the exact blueprint text after Task 3. Every anchor below must occur at least once; the script reports
  `ANCHOR … not found` otherwise.

- [ ] **Step 1: Retire the five mutations whose code is gone** — delete these whole tuples from `MUTATIONS`:
  - `("write the window on every push", …)`
  - `("let R0 open a window after a settle", …)`
  - `("let R0 extend a window the night rule ended", …)`
  - `("let the tick extend a window the night rule ended", …)`
  - `("drop the 23:59 clamp", …)`

- [ ] **Step 2: Re-anchor five mutations whose text changed** — replace these tuples as a whole (the night clamp,
  the repair mutation and the three stuck-clear mutations):

```python
    ("drop the night clamp",
     "{{ ([day_end_ts, night_ts] | min) if (night_enabled and night_raw_ts > exec_ts) else day_end_ts }}",
     "{{ day_end_ts }}"),
```

```python
    ("repair while the passage sensor is unavailable",
     "repair: \"{{ not w_none and sensor_off and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and not live and exec_ts < w_ts }}\""),
```

```python
    ("never report a stuck clear",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ false }}\""),
    ("report a stuck clear while the settle is merely blocked",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending)",
     "clear_failed: \"{{ (not w_none or boot_pending)"),
    ("report a stuck clear on a restart or an unreachable lock",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 120 }}\""),
```

- [ ] **Step 3: Add the twenty-four amendment-2 mutations** — append to `MUTATIONS`, before the closing `]`:

```python
    # ---- one day window per arrival (amendment 2) ----
    ("let R0 open a window when W is none",
     "        {%- elif trigger.id == 'safety_net' -%}",
     "        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ w_none and end_ts > start_ts }}\n"
     "        {%- elif trigger.id == 'safety_net' -%}"),
    ("let R0 write when H passes W",
     "        {%- elif trigger.id == 'safety_net' -%}",
     "        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and h_now > w_ts and end_ts > start_ts }}\n"
     "        {%- elif trigger.id == 'safety_net' -%}"),
    ("make the window end track H again",
     "end_ts: \"{{ ([day_end_ts, night_ts] | min) if (night_enabled and night_raw_ts > exec_ts) else day_end_ts }}\"",
     "end_ts: \"{{ ([(((h_now + 900) / 60) | round(0, 'ceil') * 60) | int, day_end_ts] | min) }}\""),
    ("keep the night time's seconds",
     "night_ts: \"{{ (night_raw_ts // 60 * 60) | int }}\"",
     "night_ts: \"{{ night_raw_ts | int }}\""),
    ("judge 'still ahead' on the rounded night time",
     "if (night_enabled and night_raw_ts > exec_ts) else day_end_ts",
     "if (night_enabled and night_ts > exec_ts) else day_end_ts"),
    ("repair while the window is live",
     "repair: \"{{ not w_none and sensor_off and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and exec_ts < w_ts }}\""),
    ("never renew at midnight",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ false }}\""),
    ("renew while the sensor reads on",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and not (night_enabled and night_raw_ts <= exec_ts) }}\""),
    ("renew any earlier day end",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | timestamp_custom('%H:%M', true)) == '23:59' and exec_ts >= w_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\""),
    ("renew after today's night time",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off }}\""),
    ("let R1 rewrite a live window HA lost track of",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ w_none or (not w_none and sensor_off) }}"),
    ("let R1 write whenever W is recorded",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and not live) or not w_none }}"),
    ("let R1 ignore a passed window",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and not live) or repair }}"),
    ("let R1 write on every fresh unlock",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ true }}"),
    ("report an arrival failure after the settle",
     "not w_none and exec_ts < w_ts and exec_ts < h_now and not live",
     "not w_none and exec_ts < w_ts and not live"),
    ("push a stuck clear on every tick",
     "value_template: \"{{ trigger.id == 'safety_net' and start_ts < h_now + 600 }}\"",
     "value_template: \"{{ trigger.id == 'safety_net' }}\""),
    ("time the stuck-clear push on the run's clock",
     "value_template: \"{{ trigger.id == 'safety_net' and start_ts < h_now + 600 }}\"",
     "value_template: \"{{ trigger.id == 'safety_net' and exec_ts < h_now + 600 }}\""),
    ("never report a stuck boot clear",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live"),
    ("judge the stuck-clear start on the run's clock",
     "and live and start_ts >= h_now + 300 and",
     "and live and exec_ts >= h_now + 300 and"),
    ("find yesterday's day end 24 h back",
     "prev_day_end_ts: \"{{ (today_at('23:59:00') - timedelta(days=1)).timestamp() | int }}\"",
     "prev_day_end_ts: \"{{ day_end_ts - 86400 }}\""),
    ("renew while the sensor is unavailable",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and not live and"),
    ("write the boot mark on every start",
     "value_template: \"{{ trigger.id == 'ha_start' and w_none }}\"",
     "value_template: \"{{ trigger.id == 'ha_start' }}\""),
    ("let R1 open only when the sensor reads off",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and sensor_off) or (not w_none and sensor_off) }}"),
    ("renew or repair after the cabin settled",
     "{{ automation_age >= 120 and exec_ts < h_now and (repair or renew) }}",
     "{{ automation_age >= 120 and (repair or renew) }}"),
```

The five before the last guard the Review Focus tests and T44b; the last one guards T50b (Task 2 review). Without them, RF1, RF2, RF3 and T44b would each be the only
test of a rule that no mutation exercises.

- [ ] **Step 4: Run the battery** (takes long: run it in the background)

Run: `uv run python scripts/mutation_check.py`
Expected: every line `killed`, and the last line `all 53 mutations killed`.
- **A `SURVIVED` line is a missing test, not a bad mutation.** Stop, report the name, and add the test that kills
  it.
- **An `ANCHOR … not found` line means the blueprint text drifted from this plan.** Stop and report.

- [ ] **Step 5: README** (`README.md`, the cabin auto-lock section)

(a) Replace the Occupied row of the states table:

```markdown
| **Occupied** | a passage window from the arrival until the vacancy timer plus a slack; auto-lock stays armed | any successful unlock (fingerprint, code, app). The first unlock of a stay still auto-locks once and is undone; every later unlock stays unlocked |
```

with

```markdown
| **Occupied** | a passage window from the arrival until 23:59 (or the night time); auto-lock stays armed | any successful unlock (fingerprint, code, app). The first unlock of a stay still auto-locks once and is undone; every later unlock that day stays unlocked |
```

(b) Replace the paragraph

```markdown
Why a passage window: the lock's own firmware ends it, so if Home Assistant, the gateway or the network dies during
a stay the door still locks at the last deadline that was written, at the latest at 23:59 (or at the night time).
Every failure leans towards locked: a failed write leaves the normal auto-lock in force. The blueprint never
disables auto-lock and never unlocks the door except to undo the lock's own countdown within 90 s of an arrival.
```

with

```markdown
Why a passage window: the lock's own firmware ends it, so if Home Assistant, the gateway or the network fails during
a stay the door still locks when the window ends, at 23:59 (or at the night time). Home Assistant ends it earlier,
at the settle, once the cabin goes quiet. If Home Assistant cannot end it (it is down, or the gateway is unplugged),
an unlocked door stays unlocked until 23:59 or the night time. The window is written once per arrival and never
rewritten while it is live: rewriting a live window sometimes made the lock relock an open door. A failed write
leaves the normal auto-lock in force. The blueprint never disables auto-lock and never unlocks the door except to
undo the lock's own countdown within 90 s of an arrival.
```

(c) Delete the inputs-table row that starts with `| Timers | passage slack |`.

(d) Replace the Night row

```markdown
| Night | lock at night / night time | off / 23:00 | also caps the window |
```

with

```markdown
| Night | lock at night / night time | off / 23:00 | also ends the window (rounded down to the minute) |
```

(e) Replace the Safety row

```markdown
| Safety | on failure | none | actions after a failed settle, and every 5 minutes while an arrival window cannot be written (a persistent notification is always created) |
```

with

```markdown
| Safety | on failure | none | actions after a failed settle, every 5 minutes while an arrival window cannot be written during a stay, and once when a settle cannot end the window (a persistent notification is always created) |
```

(f) Replace the design pointer

```markdown
Design and decisions: `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` and
`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1).
```

with

```markdown
Design and decisions: `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md`,
`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1) and
`docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (amendment 2).
```

- [ ] **Step 6: Full checks**

Run: `uv run ruff check .` and `uv run pytest -q`
Expected: `All checks passed!` and `383 passed`.

- [ ] **Step 7: Commit**

```bash
git add scripts/mutation_check.py README.md
git commit -m "test(cabin-auto-lock): mutation battery for the day window (53 killed); README"
```

---

### Task 5: The field-week instrument (D48, acceptance B10)

**Why:** B10 is a passive week of field data after the deploy, and it is the success measure for the user's
complaint (spec D48). Its metrics must be computed the same way every time and survive this session, so the read-only
fetcher and the analysis are committed and the analysis is tested. Run in the spike on the amendment-1 week
(2026-10-04 → 10-14), the analysis reported:
- 14 unexplained relocks, the same 14 the hand analysis found (spec §2);
- 199 changes of *W* made while the sensor read `on`;
- 7 midnight renewals.

Metric (a), the relocks, is the measure of the complaint. Metrics (b) and (c) count changes of *W* and are a proxy
only. Under amendment 2 every write within a day sets *W* to the value it already holds, and the recorder keeps no
state change for that. So a rewrite of a live window can be invisible to (b); its code-level guarantee is D46's
suite-wide test, and B2/B7 check it directly in automation traces.

**Files:**
- Create: `tests/test_30_cabin_field_week.py`
- Create: `scripts/cabin_field/field_week.py`
- Create: `scripts/cabin_field/fetch.py`

**Interfaces:**
- Produces:
  - `field_week.analyse(history: list, records: list, night: str | None = None, tz: tzinfo = OSLO) -> dict[str, list]`,
    returning the keys `unexplained_relocks`, `w_changes_while_on`, `w_changes_per_stay` and `renewals`;
  - `fetch.redact(recs: list) -> list`;
  - the CLIs `uv run python scripts/cabin_field/fetch.py {history|records} OUT.json START END` and
    `uv run python scripts/cabin_field/field_week.py HISTORY.json RECORDS.json [--night HH:MM]`.

- [ ] **Step 1: Write the failing tests** — create `tests/test_30_cabin_field_week.py`:

```python
"""scripts/cabin_field/: the B10 field-week metrics on a synthetic day, and passcode redaction (amendment 2, D48)."""

import importlib.util
import pathlib
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

REPO = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("field_week", REPO / "scripts" / "cabin_field" / "field_week.py")
field_week = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(field_week)

_fetch_spec = importlib.util.spec_from_file_location("fetch", REPO / "scripts" / "cabin_field" / "fetch.py")
fetch = importlib.util.module_from_spec(_fetch_spec)
_fetch_spec.loader.exec_module(fetch)

OSLO = ZoneInfo("Europe/Oslo")


def utc(day: int, hh: int, mm: int, ss: float = 0) -> str:
    """A recorder timestamp (UTC ISO) for an Oslo wall time on 2026-10-<day>."""
    whole = int(ss)
    local = datetime(2026, 10, day, hh, mm, whole, int((ss - whole) * 1_000_000), tzinfo=OSLO)
    return local.astimezone(timezone.utc).isoformat()


def lock_clock(day: int, hh: int, mm: int, ss: int = 0) -> str:
    """A record's lock_date as the integration returns it (Oslo wall time with offset)."""
    return datetime(2026, 10, day, hh, mm, ss, tzinfo=OSLO).isoformat()


def history(passage: list, w: list) -> list:
    return [[{"entity_id": field_week.PASSAGE, "state": s, "last_changed": t} for t, s in passage],
            [{"entity_id": field_week.W, "state": s, "last_changed": t} for t, s in w]]


PASSAGE = [(utc(17, 0, 0), "off"), (utc(17, 8, 0, 2), "on"), (utc(17, 9, 0, 1), "off"),
           (utc(17, 10, 0, 2), "on"), (utc(17, 15, 59, 59), "unavailable"), (utc(17, 16, 1), "on"),
           (utc(17, 23, 59, 8), "off"), (utc(18, 0, 0, 2), "on"), (utc(18, 1, 0, 1), "off")]
W = [(utc(17, 0, 0), "2000-01-01 00:00:00"),           # the state at the start of the period
     (utc(17, 8, 0, 1), "2026-10-17 23:59:00"),       # stay 1: arrival (sensor off)
     (utc(17, 8, 30), "2026-10-17 22:00:00"),         # a write onto the live window: what amendment 2 forbids
     (utc(17, 9, 0, 0.5), "2000-01-01 00:00:00"),     # settle
     (utc(17, 10, 0, 1), "2026-10-17 23:59:00"),      # stay 2: arrival
     (utc(18, 0, 0, 0.5), "2026-10-18 23:59:00"),     # midnight renewal (sensor off since the 23:59 relock)
     (utc(18, 1, 0, 0.5), "2000-01-01 00:00:00")]     # settle
RECORDS = [
    {"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 8, 0, 0)},
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 8, 0, 30)},   # countdown
    {"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 10, 0, 0)},
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 10, 0, 30)},  # countdown
    {"record_type": "GATEWAY_UNLOCK", "success": True, "lock_date": lock_clock(17, 10, 0, 40)},          # R5
    {"record_type": "PASSWORD_UNLOCK", "success": False, "lock_date": lock_clock(17, 9, 30, 0)},         # wrong code, no window
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 9, 30, 20)},  # not its countdown
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 14, 0, 12)},  # the complaint
    {"record_type": "FINGERPRINT_UNLOCK", "success": True, "lock_date": lock_clock(17, 16, 0, 5)},       # sensor unavailable
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 16, 0, 35)},  # its countdown
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 23, 59, 0)},  # window end
]


def test_field_week_metrics_on_a_synthetic_day() -> None:
    result = field_week.analyse(history(PASSAGE, W), RECORDS)
    assert result["unexplained_relocks"] == [lock_clock(17, 9, 30, 20), lock_clock(17, 14, 0, 12)]   # a wrong code explains nothing
    assert result["w_changes_while_on"] == [datetime(2026, 10, 17, 8, 30, tzinfo=OSLO).isoformat()]
    assert result["w_changes_per_stay"] == [2, 2]
    assert result["renewals"] == [datetime(2026, 10, 18, 0, 0, 0, 500000, tzinfo=OSLO).isoformat()]


def test_field_week_the_night_time_is_a_window_end() -> None:
    records = RECORDS + [{"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 22, 0, 0)}]
    assert lock_clock(17, 22, 0, 0) in field_week.analyse(history(PASSAGE, W), records)["unexplained_relocks"]
    assert lock_clock(17, 22, 0, 0) not in field_week.analyse(history(PASSAGE, W), records, night="22:00")["unexplained_relocks"]


def test_field_week_the_first_w_value_is_the_state_at_the_start_not_a_write() -> None:
    w = [(utc(17, 10, 30), "2026-10-17 23:59:00"),    # the period starts in the middle of a stay, sensor on
         (utc(17, 12, 0), "2000-01-01 00:00:00")]
    result = field_week.analyse(history(PASSAGE, w), [])
    assert result["w_changes_while_on"] == []
    assert result["w_changes_per_stay"] == [0]


def test_fetch_redacts_every_passcode() -> None:
    recs = [{"record_type": "PASSWORD_UNLOCK", "keyboard_pwd": "112233"},
            {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "keyboard_pwd": ""},
            {"record_type": "FINGERPRINT_UNLOCK"}]
    assert [r.get("keyboard_pwd") for r in fetch.redact(recs)] == ["<redacted>", "", None]
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_30_cabin_field_week.py -q`
Expected: 1 error while collecting `tests/test_30_cabin_field_week.py`: `FileNotFoundError` for
`scripts/cabin_field/field_week.py`.

- [ ] **Step 3: Implement the analysis** — create `scripts/cabin_field/field_week.py`:

```python
#!/usr/bin/env python3
"""Field-week metrics for the cabin auto-lock (amendment 2, acceptance B10), from saved read-only data.

    uv run python scripts/cabin_field/field_week.py HISTORY.json RECORDS.json [--night HH:MM]

HISTORY.json is the recorder history written by `fetch.py history`, RECORDS.json the lock's own records written by
`fetch.py records`. Prints:
(a) firmware relocks (AUTOMATIC_LOCK_TIMEOUT) the rules do not explain: not at a window's end (23:59:00, or the night
    time given with --night) and not within 40 s after a successful unlock made while the passage sensor did not read
    on (no window was live, so the countdown is allowed). Target 0. This is the measure of the complaint;
(b) changes of the passage helper W made while the passage sensor read on. A PROXY only: W is written before every
    enabling call, but a rewrite with the value W already holds (every write within a day under amendment 2) leaves
    no state change in the recorder, so a rewrite of a live window can be invisible here;
(c) W changes per stay (W none → times → none), with the same blind spot;
(e) the midnight renewals (W moved from yesterday's 23:59 to a time on the new day).
"""

from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

PASSAGE = "binary_sensor.joachim_cabin_passage_mode"
W = "input_datetime.hytta_passage_until"
COUNTDOWN = timedelta(seconds=40)       # the lock's auto-lock countdown (30 s) plus upload and clock slack
OSLO = ZoneInfo("Europe/Oslo")


def _series(history: list, entity_id: str) -> list[tuple[datetime, str]]:
    for series in history:
        if series and series[0]["entity_id"] == entity_id:
            return [(datetime.fromisoformat(x["last_changed"]), x["state"]) for x in series]
    return []


def _state_at(series: list[tuple[datetime, str]], t: datetime) -> str | None:
    i = bisect_right([ts for ts, _ in series], t) - 1
    return series[i][1] if i >= 0 else None


def _is_none(w: str) -> bool:
    return w.startswith("2000-")         # the sentinel 2000-01-01 and the boot mark 2000-07-01 (D29, D36)


def analyse(history: list, records: list, night: str | None = None, tz: tzinfo = OSLO) -> dict[str, list]:
    passage = _series(history, PASSAGE)
    window_ends = {"23:59:00"} | ({f"{night}:00"} if night else set())
    recs = sorted(records, key=lambda r: r["lock_date"])
    unlocks_without_window = [datetime.fromisoformat(r["lock_date"]) for r in recs
                              if r["record_type"].endswith("_UNLOCK") and r.get("success", True)
                              and _state_at(passage, datetime.fromisoformat(r["lock_date"])) != "on"]
    unexplained = []
    for r in recs:
        if r["record_type"] != "AUTOMATIC_LOCK_TIMEOUT":
            continue
        t = datetime.fromisoformat(r["lock_date"])
        if t.astimezone(tz).strftime("%H:%M:%S") in window_ends:
            continue
        if any(timedelta(0) <= t - u <= COUNTDOWN for u in unlocks_without_window):
            continue
        unexplained.append(r["lock_date"])

    w_changes_while_on: list[str] = []
    per_stay: list[int] = []
    renewals: list[str] = []
    stay: int | None = None
    prev: str | None = None
    for i, (t, v) in enumerate(_series(history, W)):
        if i == 0:                       # the state at the start of the period, not a write
            prev = v
            stay = None if _is_none(v) else 0
            continue
        if v in ("unavailable", "unknown") or v == prev:
            continue
        if _is_none(v):
            if stay is not None:
                per_stay.append(stay)
            stay = None
        else:
            stay = (stay or 0) + 1
            if _state_at(passage, t - timedelta(milliseconds=500)) == "on":
                w_changes_while_on.append(t.astimezone(tz).isoformat())
            yesterday_end = f"{(t.astimezone(tz).date() - timedelta(days=1)).isoformat()} 23:59:00"
            if prev == yesterday_end:
                renewals.append(t.astimezone(tz).isoformat())
        prev = v
    if stay is not None:
        per_stay.append(stay)
    return {"unexplained_relocks": unexplained, "w_changes_while_on": w_changes_while_on,
            "w_changes_per_stay": per_stay, "renewals": renewals}


def main() -> int:
    ap = argparse.ArgumentParser(description="Field-week metrics for the cabin auto-lock (B10).")
    ap.add_argument("history")
    ap.add_argument("records")
    ap.add_argument("--night", help="the night time HH:MM, when night was enabled during the week")
    args = ap.parse_args()
    result = analyse(json.load(open(args.history)), json.load(open(args.records)), args.night)
    print(f"(a) unexplained firmware relocks: {len(result['unexplained_relocks'])}  {result['unexplained_relocks']}")
    print(f"(b) W changes while the sensor read on (proxy; same-value rewrites are invisible): "
          f"{len(result['w_changes_while_on'])}  {result['w_changes_while_on']}")
    print(f"(c) W changes per stay (same blind spot): {result['w_changes_per_stay']}")
    print(f"(e) midnight renewals: {result['renewals']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Implement the fetcher** — create `scripts/cabin_field/fetch.py`. It is read-only against HA, and
`redact()` is the only part that can be tested offline:

```python
#!/usr/bin/env python3
"""Read-only data pulls from the cabin's Home Assistant for the field week (amendment 2, acceptance B10).

    uv run python scripts/cabin_field/fetch.py history OUT.json START END
    uv run python scripts/cabin_field/fetch.py records OUT.json START END

START and END are ISO times with an offset (2026-10-17T00:00:00+02:00).
history: the recorder (REST /api/history/period, every state change) for the entities below.
records: the lock's own records (ttlock.list_records, page size 200). This is one cloud call: never run it more
often than every 190 s. Every passcode is replaced by "<redacted>" before anything is written or printed.
The HA token is read from ~/.config/hass-lav918-token and never printed.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

HA = "http://192.168.254.254:8123"
LOCK = "lock.joachim_cabin"
ENTITIES = [
    "sensor.joachim_cabin_last_trigger",
    "sensor.joachim_cabin_last_operator",
    LOCK,
    "binary_sensor.joachim_cabin_passage_mode",
    "switch.joachim_cabin_auto_lock",
    "input_datetime.hytta_vacancy_not_before",
    "input_datetime.hytta_passage_until",
    "input_select.hytta_state",
    "binary_sensor.kitchen_motion_detection_location_provided",
    "binary_sensor.living_room_motion_detection_location_provided",
    "binary_sensor.bedroom_motion_sensor_motion_detection",
    "binary_sensor.hytta_status",
    "person.lav918",
    "person.lukas_alexander",
    "automation.hytta_auto_lock_policy",
]


def _token() -> str:
    return open(os.path.expanduser("~/.config/hass-lav918-token")).read().strip()


def history(start: str, end: str) -> list:
    query = urllib.parse.urlencode({"filter_entity_id": ",".join(ENTITIES), "end_time": end,
                                    "significant_changes_only": "0"})
    req = urllib.request.Request(f"{HA}/api/history/period/{urllib.parse.quote(start)}?{query}",
                                 headers={"Authorization": f"Bearer {_token()}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def redact(recs: list) -> list:
    """Replace every passcode by "<redacted>": the lock's records carry them in clear text."""
    for rec in recs:
        if rec.get("keyboard_pwd"):
            rec["keyboard_pwd"] = "<redacted>"
    return recs


def records(start: str, end: str) -> list:
    body = json.dumps({"entity_id": LOCK, "start_date": start, "end_date": end, "page_size": 200, "page_no": 1}).encode()
    req = urllib.request.Request(f"{HA}/api/services/ttlock/list_records?return_response", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        recs = redact(json.load(r)["service_response"]["records"][LOCK])
    if len(recs) >= 200:
        print("WARNING: 200 records, the page is full; split the period", file=sys.stderr)
    return recs


def main() -> int:
    kind, out, start, end = sys.argv[1:5]
    data = history(start, end) if kind == "history" else records(start, end)
    json.dump(data, open(out, "w"), indent=1)
    print(f"{kind}: {len(data)} {'series' if kind == 'history' else 'records'} → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 5: Run the tests and the suite**

Run: `uv run pytest tests/test_30_cabin_field_week.py -q`, then `uv run pytest -q` and `uv run ruff check .`
Expected: `4 passed`, then `387 passed`, and `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add scripts/cabin_field/field_week.py scripts/cabin_field/fetch.py tests/test_30_cabin_field_week.py
git commit -m "test(cabin-auto-lock): field-week instrument for acceptance B10 (fetch, redact, metrics) (D48)"
```

---

### Task 6: Whole-branch review, fix wave, merge `master` in (controller)

**Why:** the user's sequence, steps 6–7: the user reviews what will actually land.

- [ ] **Step 1:** Run a whole-branch review of `git diff master...HEAD` against the spec, with a fresh reviewer.
- [ ] **Step 2:** Make one fix wave for the adopted findings, with a test first for each behaviour change, then a
  scoped re-review.
- [ ] **Step 3:** Merge `master` into the branch. Resolve by adapting this branch to master's shape, never the
  reverse. Re-run `uv run ruff check .`, `uv run pytest -q` and `uv run python scripts/mutation_check.py`; all must
  be green.
- [ ] **Step 4:** Hand the branch to the user for review and merge-out. Do not merge into `master`. Report the
  commit, the test count, the mutation count, and the review findings with their resolutions.

---

### Task 7: Deploy to Hytta (controller, user reachable; after the user merged the branch into `master`)

**Why:** spec §8, deploy steps 1–3. Never half-complete: the deploy runs as three scripts with strict error
handling.
- **Stage** backs up both files, installs the blueprint and changes the instance.
  - On any error or signal (INT, TERM, HUP) it restores the backups before anything is applied.
  - It reports `RESTORED` or `RESTORE FAILED`, so a dropped SSH master cannot pass for a clean state.
  - It compares the whole `check_config` output with a run made before it changed anything, so an existing site
    problem is not blamed on this deploy. It reads the whole output, not its tail, because on a failure HA prints the
    errors first and then the failing domain's whole config.
- **Apply** reloads and verifies.
  - A failure before the reload stops it with `STOPPED before the reload`: nothing was reloaded, and the staged
    files remain until it is re-run or rolled back.
  - The automation must be `on` and re-created by the reload: its `last_changed` must differ from the value read
    before the reload. Both values come from HA's own clock, so the laptop's clock plays no part. HA skips a reload on
    invalid YAML and still shows `on`.
  - It reads only the log lines written after the reload, counted by line, not by time. It counts only lines about
    this automation, its blueprint and HA's config loader, so a warning from another automation does not block.
  - On any failure, error or signal after the reload it rolls back and reloads again.
- **Rollback** stands alone, takes the printed stamp, and requires the automation to be `on` afterwards. A failed
  step prints `ROLLBACK FAILED at line N`.
- **The traps act only in the top-level shell.** With errtrace (`-E`) bash also runs the ERR trap inside command
  substitutions. Without the guard a rollback could run unseen inside a substitution, and `APPLIED OK` could follow
  with the old config loaded (found in the plan review).
- **Dry-run evidence:** the scripts were driven against stub `ssh`, `curl` and `sleep` in 20 failure scenarios
  (stage, apply and rollback paths). Each gave the expected verdict, with one restore copy where one was expected.

Run stage and apply with an explicit Bash timeout of at least 600000 ms: stage runs `check_config` twice, and the
default 120 s would kill it.

All four scripts run against the laptop checkout on `master` at the merged commit. They use the SSH ControlMaster
(`~/.ssh/cm/lav918-d`) and the HA API (token `~/.config/hass-lav918-token`). If `ssh -O check` reports the master
dead, ask the user for one YubiKey touch to reopen it, and do nothing on the Pi until it is open.

- [ ] **Step 1: Write the four scripts** to this session's scratchpad (`deploy_preflight.sh`, `deploy_stage.sh`,
  `deploy_apply.sh`, `deploy_rollback.sh`) and lint them: `shellcheck -S warning <the four files>` must print nothing.

```bash
#!/usr/bin/env bash
# Amendment 2 deploy, step 1 of 3: read-only preflight. Changes nothing anywhere.
set -euo pipefail
REPO="$HOME/Development/jmgiaever/home-assistant-blueprints"
SOCK="$HOME/.ssh/cm/lav918-d"
HOST=giaever-online@192.168.254.254
HA=http://192.168.254.254:8123
TOK=$(tr -d '\r\n ' < "$HOME/.config/hass-lav918-token")

git -C "$REPO" status --short --branch
echo "HEAD $(git -C "$REPO" rev-parse HEAD)"
sha256sum "$REPO/automation/cabin_auto_lock.yaml"
ssh -O check -S "$SOCK" "$HOST"
for e in lock.joachim_cabin switch.joachim_cabin_auto_lock binary_sensor.joachim_cabin_passage_mode \
         input_datetime.hytta_vacancy_not_before input_datetime.hytta_passage_until automation.hytta_auto_lock_policy; do
  curl -sf --max-time 20 -H "Authorization: Bearer $TOK" "$HA/api/states/$e" \
    | python3 -c 'import sys, json; d = json.load(sys.stdin); print(d["entity_id"], d["state"], d["last_changed"])'
done
echo "instance inputs (record them: B9 restores M, P, night and the night time from here):"
ssh -S "$SOCK" -o ConnectTimeout=10 "$HOST" "sudo docker exec -i homeassistant python3 -" <<'PY'
import yaml
autos = yaml.safe_load(open("/config/automations.yaml")) or []
for a in autos:
    if str(a.get("id")) == "cabin_auto_lock_hytta":
        for k, v in sorted(a["use_blueprint"]["input"].items()):
            print(f"  {k}: {v}")
PY
```

```bash
#!/usr/bin/env bash
# Amendment 2 deploy, step 2 of 3: back up, install the blueprint, drop passage_slack from the instance, check_config.
# Applies nothing (no reload). Prints STAMP=...; on any failure or signal after the backups it restores both and says
# whether the restore worked. Run it with a timeout of at least 600 s (check_config runs twice).
#   bash deploy_stage.sh ~/Development/jmgiaever/home-assistant-blueprints/automation/cabin_auto_lock.yaml
set -Eeuo pipefail
BP=$1
C=/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data
SOCK="$HOME/.ssh/cm/lav918-d"
HOST=giaever-online@192.168.254.254
cab() { ssh -S "$SOCK" -o ConnectTimeout=10 "$HOST" "$@"; }
# The whole output: on a failure check_config prints the errors and then the failing domain's whole config.
check_config() { cab "sudo docker exec homeassistant python3 -m homeassistant --script check_config -c /config 2>&1"; }
problems() { grep -iE 'error|invalid|failed' | sort -u || true; }

ssh -O check -S "$SOCK" "$HOST"
baseline=$(check_config)
STAMP=$(date +%Y%m%d-%H%M%S)
echo "STAMP=$STAMP"
cab "sudo cp -a $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml.bak-$STAMP && sudo cp -a $C/automations.yaml $C/automations.yaml.bak-$STAMP"

# Acts only in the top-level shell: with errtrace (-E) the ERR trap also fires inside command substitutions, where it
# must just fail the substitution so that the parent sees the failure and restores once.
restore() {
  if (( BASH_SUBSHELL > 0 )); then exit 1; fi
  trap - ERR INT TERM HUP
  if cab "sudo cp -a $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml.bak-$STAMP $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml && sudo cp -a $C/automations.yaml.bak-$STAMP $C/automations.yaml"; then
    echo "FAILED; RESTORED the backups bak-$STAMP. Nothing was reloaded."
  else
    echo "FAILED; RESTORE FAILED. Do not reload anything on HA; run deploy_rollback.sh $STAMP as soon as the SSH master is back."
  fi
  exit 1
}
trap restore ERR INT TERM HUP

cab "sudo tee $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml >/dev/null" < "$BP"
remote=$(cab "sudo sha256sum $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml" | cut -c1-64)
local_hash=$(sha256sum "$BP" | cut -c1-64)
echo "remote $remote"
echo "local  $local_hash"
[ "$remote" = "$local_hash" ]

cab "sudo docker exec -i homeassistant python3 -" <<'PY'
import yaml
P = "/config/automations.yaml"
autos = yaml.safe_load(open(P)) or []
hits = [a for a in autos if str(a.get("id")) == "cabin_auto_lock_hytta"]
assert len(hits) == 1, f"expected exactly one cabin_auto_lock_hytta, found {len(hits)}"
inst = hits[0]
inst["use_blueprint"]["input"].pop("passage_slack", None)
inst["description"] = ("Blueprint jmgiaever/cabin_auto_lock.yaml — spec "
                       "docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md")
yaml.safe_dump(autos, open(P, "w"), allow_unicode=True, sort_keys=False)
print("instance inputs:", sorted(inst["use_blueprint"]["input"]))
PY

after=$(check_config)
tail -20 <<<"$after"
new_problems=$(comm -13 <(problems <<<"$baseline") <(problems <<<"$after"))
if [ -n "$new_problems" ]; then
  echo "check_config reports new problems:"
  echo "$new_problems"
  false
fi
trap - ERR INT TERM HUP
echo "STAGED OK, STAMP=$STAMP. Nothing is applied yet: next, bash deploy_apply.sh $STAMP."
echo "If you stop here instead, run deploy_rollback.sh $STAMP: any later automation reload would apply the staged files."
```

```bash
#!/usr/bin/env bash
# Amendment 2 deploy, step 3 of 3: reload and verify. Before the reload, any failure stops with a message (nothing is
# reloaded; the staged files remain). From the reload on, any failed check, error or signal runs
# deploy_rollback.sh STAMP and exits 1. Run it with a timeout of at least 600 s.
#   bash deploy_apply.sh STAMP        (STAMP as printed by deploy_stage.sh)
set -Eeuo pipefail
STAMP=$1
HA=http://192.168.254.254:8123
TOK=$(tr -d '\r\n ' < "$HOME/.config/hass-lav918-token")
DOOR="lock.joachim_cabin switch.joachim_cabin_auto_lock binary_sensor.joachim_cabin_passage_mode input_datetime.hytta_passage_until"
api() { curl -sf --max-time 20 -H "Authorization: Bearer $TOK" "$@"; }
state() { api "$HA/api/states/$1" | python3 -c 'import sys, json; d = json.load(sys.stdin); print(d["state"], d["last_changed"])'; }

# The handlers act only in the top-level shell: with errtrace (-E) the ERR trap also fires inside command
# substitutions, where it must just fail the substitution so that the parent sees the failure and acts once.
stopped() {
  if (( BASH_SUBSHELL > 0 )); then exit 1; fi
  trap - ERR INT TERM HUP
  echo "STOPPED before the reload: nothing was reloaded and the staged files remain."
  echo "Rerun deploy_apply.sh $STAMP, or run deploy_rollback.sh $STAMP."
  exit 1
}
rollback() {
  if (( BASH_SUBSHELL > 0 )); then exit 1; fi
  trap - ERR INT TERM HUP
  echo "CHECK FAILED: restoring bak-$STAMP and reloading"
  bash "$(dirname "$0")/deploy_rollback.sh" "$STAMP" || echo "ROLLBACK FAILED: see the lines above"
  exit 1
}
trap stopped ERR INT TERM HUP

before=""
for e in $DOOR; do s=$(state "$e"); before+="$e $s"$'\n'; done
auto_before=$(state automation.hytta_auto_lock_policy)
logtxt=$(api "$HA/api/error_log")
log_lines_before=$(wc -l <<<"$logtxt")

trap rollback ERR INT TERM HUP
api -o /dev/null -X POST "$HA/api/services/automation/reload"
sleep 15
after=""
for e in $DOOR; do s=$(state "$e"); after+="$e $s"$'\n'; done
auto=$(state automation.hytta_auto_lock_policy)
logtxt=$(api "$HA/api/error_log")
# Only this automation, its blueprint and HA's config loader: a warning from an unrelated automation must not block.
log=$(tail -n +"$((log_lines_before + 1))" <<<"$logtxt" | grep -E ' (ERROR|WARNING) ' \
        | grep -iE 'hytta_auto_lock|cabin_auto_lock|hytta auto-lock|cabin auto-lock|blueprint|homeassistant\.config' || true)
echo "automation: $auto"
echo "door entities before the reload:"; printf '%s' "$before"
echo "door entities after the reload:"; printf '%s' "$after"
echo "new log lines: ${log:-none}"
# The instance changed, so a real reload re-creates the entity: its last_changed must differ from the one read before
# the reload (HA's own clock on both sides; HA skips a reload on invalid YAML and the old entity stays "on").
python3 -c '
import sys
state, changed = sys.argv[1].split(" ", 1)
fresh = changed != sys.argv[2].split(" ", 1)[1]
print("automation re-created by the reload:", fresh)
sys.exit(0 if state == "on" and fresh else 1)
' "$auto" "$auto_before"
[ -z "$log" ]
trap - ERR INT TERM HUP
if [ "$before" != "$after" ]; then
  echo "NOTE: a door entity changed during the reload window; look at the automation trace before going on"
fi
echo "APPLIED OK"
```

```bash
#!/usr/bin/env bash
# Restore the backups bak-STAMP (blueprint and automations.yaml), reload, and require the automation to be on.
#   bash deploy_rollback.sh STAMP
set -Eeuo pipefail
STAMP=$1
C=/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data
SOCK="$HOME/.ssh/cm/lav918-d"
HOST=giaever-online@192.168.254.254
HA=http://192.168.254.254:8123
TOK=$(tr -d '\r\n ' < "$HOME/.config/hass-lav918-token")
restored=0
failed() {
  if (( BASH_SUBSHELL > 0 )); then exit 1; fi
  trap - ERR INT TERM HUP
  if (( restored )); then
    echo "ROLLBACK FAILED at line $1: the bak-$STAMP files ARE restored; reload automations and check the automation is on"
  else
    echo "ROLLBACK FAILED at line $1: restore both bak-$STAMP files by hand, then reload automations"
  fi
  exit 1
}
trap 'failed $LINENO' ERR INT TERM HUP

ssh -O check -S "$SOCK" "$HOST"
ssh -S "$SOCK" -o ConnectTimeout=10 "$HOST" \
  "sudo cp -a $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml.bak-$STAMP $C/blueprints/automation/jmgiaever/cabin_auto_lock.yaml && sudo cp -a $C/automations.yaml.bak-$STAMP $C/automations.yaml"
restored=1
curl -sf --max-time 20 -o /dev/null -X POST -H "Authorization: Bearer $TOK" "$HA/api/services/automation/reload"
sleep 15
st=$(curl -sf --max-time 20 -H "Authorization: Bearer $TOK" "$HA/api/states/automation.hytta_auto_lock_policy" \
       | python3 -c 'import sys, json; d = json.load(sys.stdin); print(d["state"], d["last_changed"])')
echo "automation after the rollback: $st"
if [[ $st == on* ]]; then
  echo "ROLLED BACK to bak-$STAMP"
else
  echo "ROLLBACK INCOMPLETE: the files are restored but the automation is not on; check HA before anything else"
  exit 1
fi
```

- [ ] **Step 2: Preflight (read-only).** Run `bash <scratchpad>/deploy_preflight.sh`.
  Expected:
  - `## master` with no changed files, and `HEAD` equal to the merge commit the user named;
  - the master check prints `Master running`;
  - the lock, the switch and the passage sensor are not `unavailable`;
  - both helpers are present and the automation is `on`;
  - the instance inputs are printed.

  Record *W*, *H*, the door, the sensor and the instance inputs in the acceptance file. B9 restores from these. Prefer a moment with
  *W* = `2000-01-01 00:00:00` (cabin settled). If an amendment-1 window is live, the first entry after its old end
  costs one credential (spec §8 step 1): note it; it is not a reason to stop.
- [ ] **Step 3: Stage (nothing applied).** Run
  `bash <scratchpad>/deploy_stage.sh ~/Development/jmgiaever/home-assistant-blueprints/automation/cabin_auto_lock.yaml`.
  Expected:
  - `STAMP=…` (record it);
  - the remote and local hashes are equal;
  - `instance inputs:` lists no `passage_slack`;
  - `check_config` reports no new problems;
  - the output ends with `STAGED OK`.

  If the output says `FAILED; RESTORED`, nothing changed and nothing was reloaded: stop and report. (The comparison
  with the baseline fails safe: an existing problem whose message quotes a line number in `automations.yaml` can
  shift with the rewrite and read as new. Compare the two outputs before retrying.) If it says
  `RESTORE FAILED`, the staged files are still on the Pi: reload nothing, and run `deploy_rollback.sh <STAMP>` as soon
  as the SSH master is back. If you stop after `STAGED OK` for any reason, run `deploy_rollback.sh <STAMP>`.
- [ ] **Step 4: Apply.** Run `bash <scratchpad>/deploy_apply.sh <STAMP>`.
  Expected:
  - `automation: on …`;
  - `automation re-created by the reload: True`;
  - no new log lines;
  - the door entities are the same before and after the reload, so no lock call happened at the reload;
  - `APPLIED OK`.

  On `STOPPED before the reload`, nothing was reloaded: fix the cause and re-run apply, or run
  `deploy_rollback.sh <STAMP>`. On `CHECK FAILED` the script has already rolled back and reloaded: stop and report
  what `ROLLED BACK`, `ROLLBACK INCOMPLETE` or `ROLLBACK FAILED at line N` says. A `NOTE` about a changed door
  entity means somebody used the door during the 15 s window: read the automation trace before going on.
- [ ] **Step 5: Record the deploy** in a new `docs/superpowers/acceptance/<deploy date YYYY-MM-DD>-cabin-auto-lock-day-window.md`.
  Include the blueprint sha256, the merged commit, the stamp, the times and the preflight state. Commit it with
  `docs(cabin-auto-lock): day-window deploy record`.

---

### Task 8: Acceptance battery B1–B9, field week B10 (controller; user at the cabin for B1–B8)

**Why:** spec §8 and the user's rule: report the actual numbers.

**Setup:**
- Record the instance's preflight values of `motion_delay`, `presence_delay`, `night_enabled` and `night_time`.
- Temporarily set `motion_delay: 2` and `presence_delay: 1`, with night off unless stated. To do it:
  - make a copy of `deploy_stage.sh` whose Python sets these keys instead of popping `passage_slack`;
  - run it, then reload with `deploy_apply.sh` and the new stamp;
  - confirm the values in a trace.
- Lock-clock times: `uv run python scripts/cabin_field/fetch.py records OUT.json START END`. Keep calls ≥ 190 s
  apart; passcodes are redacted by the script.
- HA times: `uv run python scripts/cabin_field/fetch.py history OUT.json START END` and the automation traces.
  The instance keeps only its last 5 traces, so pull the trace of a check (WebSocket `trace/list` and `trace/get`)
  within a minute of it.
- Write the outputs to this session's scratchpad, never into the repository.

| # | Check | Steps | Expected |
|---|---|---|---|
| B1 | Arrival | door locked; the user unlocks with the passcode and stands still | sensor `on` ≤ 3 s; *W* = today 23:59; `Auto Lock` at ~+30 s → R5 `lock.unlock` → the door open past the countdown; exactly one `configure_passage_mode` |
| B2 | No rewrites | the user walks the living areas for 20 min with the door unlocked | zero `configure_passage_mode` calls; no `AUTOMATIC_LOCK_TIMEOUT` record in the span; the door still `unlocked` at the end |
| B3 | Settle at *H* | living areas quiet for 2 min | `lock.lock`, then `enabled: false` (sensor `off`), *W* = `2000-01-01`; no `configure_autolock` |
| B4 | HA down | night on at now + 15 min, reload, occupy; make sure the door is `unlocked` (R5 worked, or open it again); `docker stop -t 60 homeassistant` before *H*; no motion; wait past the night time; `docker start homeassistant` | the lock's record shows `AUTOMATIC_LOCK_TIMEOUT` at the night time :00; after the start the first settle clears the window (one `enabled: false`) and the label settles |
| B5 | Gateway unplugged at arrival | unplug, wait 1 min, unlock with the passcode; keep the living areas active until after the replug and the next tick | the write raises, *W* = 23:59, sensor `off`; the countdown relocks, R5 silent; the `_window` notification ≥ 30 s later; replug → the next tick repairs (sensor `on`), notification dismissed; the next entry stays open without a countdown. If the cloud keeps answering -3002 after the replug, reload the TTLock config entry and note it |
| B6 | Explicit lock while occupied | occupy; keypad lock key; then walk the living areas | bolt + `enabled: false` + *W* none within seconds; the motion writes nothing |
| B7 | Second unlock | occupy; then a fingerprint unlock while the window is live | no write (the trace shows `window_due` false); the door stays open; no `Auto Lock` |
| B8 | Gateway unplugged at the settle | occupy with the door unlocked; no automation reload in the 10 min before *H*; unplug; stay quiet | at *H* the bolt call raises (or "settle pending"); the stuck-clear notification from the first tick at or after *H* + 5 min, with exactly one push; replug → the next tick locks, clears and dismisses |
| B9 | Restore | the instance back to its preflight `motion_delay`, `presence_delay`, `night_enabled` and `night_time` (45, 20, off, 23:00:00 at the 2026-09-23 deploy); reload | the values confirmed in a trace; `passage_slack` absent |
| B10 | Field week (passive; the 7 days after the day B9 completes) | `fetch.py history` and `fetch.py records` for those 7 days (records in pages if the script warns of a full page), then `uv run python scripts/cabin_field/field_week.py HISTORY.json RECORDS.json` (add `--night HH:MM` if night was on). First check V11: on records after 2026-10-25, `server_date − lock_date` is seconds, not an hour. Then inspect each (a) hit | (a) unexplained relocks: **0** (the amendment-1 week: 14). This is the measure. (b) *W* changes while the sensor read `on`: 0 (the amendment-1 week: 199). Report it as a proxy: same-value rewrites are invisible to it. (c) *W* changes per stay, with the same blind spot. (d) `notify_actions` pushes with their causes, from the HA log; none expected, because the Hytta instance has no `notify_actions`. (e) the renewal times after 23:59 (V10) |

Report every number measured; anything not measured is reported as not verified. Record the results in the Task 7
file and commit:
- `docs(cabin-auto-lock): day-window acceptance B1–B9`;
- later, `… field week B10`.

---

## Appendix — spec coverage map

| Spec | Task | Where |
|---|---|---|
| D41 *E*, night time rounded, judged unrounded | 2 | `night_raw_ts`, `night_ts`, `end_ts`; the `night_time` description; T28, T30, T49, T54 |
| D42 R0 never writes | 2 | `window_due` (no activity branch); T38, T41, T42 |
| D43 writers need no live window; `renew` | 2 | `sensor_off`, `repair`, `renew`, `window_due`; T9, T30b, T43–T46, T44b, T48, T50–T53, RF1–RF5 |
| D44 `passage_slack` removed | 2, 7 | input and variable deleted; T47; the instance rewrite in `deploy_stage.sh` |
| D45 accepted cost | 4, 8 | README paragraph; B4, B8 |
| D46 fake fidelity, suite-wide assertion | 1, 2 | `live_writes`, `event()` refresh, `lose_window()`; conftest teardown |
| D47 out of scope | — | nothing built |
| D48 acceptance | 5, 7, 8 | the field-week instrument; B1–B10 |
| D49 notification lifetimes | 3 | `window_failed`, `clear_failed`, the push; T55–T58 |
| §5 interface | 2, 4 | descriptions; README |
| §7 tests and mutations | 1–4 | T9 … T58, T44b, T50b, RF1–RF5; `scripts/mutation_check.py` (53) |
| §8 deploy | 7 | backup, install, check, apply, rollback |
