# Cabin auto-lock — room- and presence-aware occupancy (W-5) implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The cabin door stays free while someone is up in the kitchen or living room (M, Hytta 120 min). It settles
15 min (R) after he goes to bed. It locks 5 min (D) after the last tracked phone leaves unless something moves or
unlocks inside. A motion sensor stuck `on` no longer keeps the door free indefinitely.

**Architecture:** Only `automation/cabin_auto_lock.yaml` changes behaviour (spec approach A, D71). There is still one
deadline *H*, now moved per room:
- living motion pushes it by *A* (M, or V once a departure is confirmed);
- the first bedroom motion pulls it to now + R and never later;
- an unlock pushes it by U, an arrival by P;
- a lazy read of each living sensor's `last_reported` blocks the settle while a stuck sensor still reports motion.

A new rule, R6, locks on a confirmed departure (a state trigger with `for: D`, plus the tick and `lock_available`).
When R6 does not lock, it caps *H* at now + V. No helper is added. The harness learns re-reports, restored states,
reloads and exact wall-clock steps.

**Tech Stack:**
- HA blueprint YAML and Jinja.
- `pytest-homeassistant-custom-component==0.13.375`, which pins HA 2026.10.4 (Task 1; D94). The cabin runs 2026.11.1,
  which the plugin cannot load; 2026.10.4 shares its `continue_on_error` script semantics (spec D94, §11.1).
- uv, Python 3.14, ruff (F rules).
- `scripts/mutation_check.py`.
- The field tool in `scripts/cabin_field/`.
- Deploy over the SSH ControlMaster to the cabin Pi, plus the HA REST API at `https://lav918-1.kgv14.dev` with the
  token in `~/.config/hass-lav918-token`.

**Spec:** `docs/superpowers/specs/2026-11-17-cabin-auto-lock-room-occupancy-design.md`:
- revision 3 (9f185ef), approved by Joachim on 2026-11-18 ("Approve, and go on to the plan");
- its Q4 line is updated in f7a2a50 (D = 5 min; nothing else changed);
- decisions D70–D93, cases K1–K24, tests T80–T114, acceptance B19–B26, checks V20–V28.

It amends `docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (amendment 2), which amends
amendment 1 and the base spec. Executors read the spec's §5 (behaviour), §7 (tests and mutations) and §11 (decisions)
before their task.

**Provenance, stated narrowly:**
- The code blocks below were **not run** before this plan was written; the brief for this slot forbids building.
  Each task's red/green steps are their first execution. A deviation from an "Expected" line is a finding: report
  it, don't paper over it.
- Checked while writing the plan:
  - No `pytest-homeassistant-custom-component` release pins 2026.11.1. On PyPI on 2026-11-18 the newest is 0.13.375,
    which pins 2026.10.4.
  - `uv lock` on a scratch copy of `pyproject.toml` with 0.13.375 and `override-dependencies =
    ["homeassistant==2026.11.1"]` resolves (homeassistant 2026.11.1 in the lock).
  - Whether the suite passes on it is Task 1's first finding.
  - **Found in the build (2026-11-18, plan revision 3):** it does not. Under 2026.11.1 the plugin cannot start (it
    imports `respx`/`httpx` before HA's `httpx2` alias; past that, `_clear_logger_overwrites` is gone from HA). On
    2026.10.4 the suite is 14 failed / 379 passed / 7 errors, all from one HA change that the cabin's 2026.11.1 shares
    (spec D94). Joachim chose to fold the fix into W-5 (W-5 Q6, card decision 5): Task 1 pins 2026.10.4 and Task 1b
    restores D29.
- The suite has 393 tests at f7a2a50 (`uv run pytest --collect-only -q`).

## Global Constraints

- **Blueprint:**
  - File `automation/cabin_auto_lock.yaml`, installed on HA as `jmgiaever/cabin_auto_lock.yaml`;
    `homeassistant.min_version: "2025.4.0"`.
  - It contains no entity ids, names or site specifics. The only literals are:
    - `zone.home` (D27);
    - the sentinels `2000-01-01 00:00:00` / `978307200` (D29) and `2000-07-01 00:00:00` (D36);
    - the constants b = 45 s (D73, D78), c = 120 s (D81), the 60 s Heiman hold in t_B (D78), the 5 s re-report gap
      (P2), the 5 s co-revival window (D82), and the 120 s load grace (existing).
- **HA never disarms auto-lock** (D32) and never unlocks except R5 (D12). Policies only strengthen (D23). Motion
  never opens a window (D42). The `policy` fixture's teardown already fails a test on a disarm or a live write.
- **Safe direction (spec §3, binding):** a door wrongly kept free is worse than one locked early. Where a sensor or
  presence reading is ambiguous, the rule must fail towards locked. No rule may keep the door free longer than V
  after the last motion or unlock once nobody tracked is present (D91).
- **Input values:**

  | Input | Range | Default | Hytta |
  |---|---|---|---|
  | `motion_delay` M | 1–720 | 45 | 120 |
  | `vacancy_delay` V | 1–720 | 45 | 45 |
  | `unlock_delay` U | 1–720 | 45 | 45 |
  | `resting_delay` R | 1–720 | 15 | 15 |
  | `departure_lock` | — | true | true |
  | `departure_delay` D | **0**–60 | 5 | 5 (Q4, settled 2026-11-18) |
  | `presence_delay` P | — | 20 (unchanged) | 20 |
- **Test harness:**
  - The harness time zone is US/Pacific (`dt_util.DEFAULT_TIME_ZONE`). New tests run on Wednesday 2026-09-23 local,
    at the spec's wall-clock times (spec §7 "every time is local, Wednesday"). The `policy` fixture starts at the
    `MM:30.123456` of a 5-minute block, so a test that starts `freezer.move_to(at(14, 0))` is set up at 14:00:30.123
    and leaves the grace at 14:03:30.123.
  - The existing default is both persons `not_home`, and `departure_lock: False` (D88). New tests use
    `**HYTTA` and `present=(JOACHIM,)`, so they run with Joachim `home` and Lukas `not_home`, as in spec §7.
  - **Spec §7's premise about the existing tests is wrong** (review m6; recorded here, the approved spec is not
    edited).
    - It says the existing tests keep their timing because "Joachim `home`" by default gives *A* = M. The `policy`
      fixture actually sets both persons `not_home`.
    - So in existing tests the departure is confirmed 7 min after load (load + 120 s + D). From then on the cap,
      *A* = V and the label's departure clause all apply, even with `departure_lock: False`.
    - They still change no existing outcome, because V = M = 45 by default. The plan reviewer checked this:
      - every `set_helper` is in the past or 4 s ahead;
      - no existing test overrides `motion_delay`;
      - every `occupied` expectation in `test_08_label.py` follows motion or an unlock after *t_d*.
    - `test_12_window_failures.py`'s labels were not traced one by one. The full suite in Tasks 3–6 is the proof,
      and a failure there is reported, not re-anchored.
  - `until` and `clock` fire timers through `async_fire_time_changed`, which looks 0.5 s ahead. A timer due at a whole
    second X fires when `until` lands on X, not on X − 1. While it runs, the template's `now()` reads the frozen clock,
    not X.
- **Heavy runs** (the full suite, the mutation battery) go under `flock -w 3600 /tmp/claude-1000/chim-suites.lock`.
  Give them a Bash timeout of 600000 ms, or run them in the background.
- **Plan calls** (not in the spec; the reviewer and Joachim see them in the report):
  1. **RF1:** a bedroom sensor reading `unavailable`/`unknown` counts in t_B as an on-edge at its `last_changed`.
     That fails towards locked: living reports from before it stop counting. The spec's "unavailable gives no
     evidence" (D81) is about R6's motion test, which this plan keeps.
  2. **R6 tolerance:** "departure confirmed" uses `now + 1 s ≥ t_d + D`. The `for` timer runs on the loop's
     monotonic clock, so it can fire up to a little under a second before the template's wall-clock `now()` reaches
     t_d + D. Without the tolerance, R6 would then wait for the next tick (up to 5 min). With it, a lock comes at
     most 1 s early.
     - Pinned by T91b (review m4), which fires the 14:06:00 `departure` timer with the clock frozen at 14:05:59.6.
     - The mutation "drop the 1 s tolerance" must fail it.
  3. **P2:** a re-report counts only when `last_reported − last_changed ≥ 5 s` (the Shelly's blind time). This was the
     reviewer's minor in a3f0007 and is carried here.
  4. **The reload test forces a config change.** A reload re-creates only automations whose config changed, so the
     harness reload changes the instance's `description`. The previous deploy scripts relied on the same fact. K24's
     premise ("every automation reloads") therefore holds only for a changed instance, such as a UI save of this
     automation or a deploy. The tests pin the changed case. The plan reviewer agrees, and adds that saving
     *another* automation in the UI does not touch this one, so K24's premise errs in the safe direction.
  5. **B26 reads no `last_reported`** (review m1). This deviates from spec §8, which says B26 reads `last_reported`
     "where the recorder keeps it, else W-6's journal".
     - The recorder does store `last_reported_ts` per state row, but HA's history API never returns it
       (`include_last_reported=False`). So `fetch.py`, which reads the REST API, cannot see re-reports.
     - B26 (a) and (d) are therefore blind to them: a settle after a false bedroom onset while a stuck living sensor
       reports (K21) does not show.
     - The way to close the gap without building it now is a read-only query of `states.last_reported_ts` in the
       recorder on the Pi (`sudo docker exec … sqlite3 file:/config/home-assistant_v2.db?mode=ro`), or W-6's
       journal. Task 13 uses one of them for each (a) or (d) candidate, and reports any case it could not check as
       not verified.
- **K24 as corrected by P3** (a3f0007): a reload loses the `departure` `for` timer and clamps *t_d* to
  reload + 120 s. A pending departure lock therefore moves to the first tick at or after reload + 120 s + D (up to
  about 2 min + D + 5 min later; T115: a reload at 14:04 moves the 14:06 lock to the 14:15 tick). A departure R6 had cancelled is judged afresh from the new *t_d*: someone
  untracked who has been still since before the reload is locked by R6 (T116, the safe direction).
- **W-6 addendum:** W-6's 48 h driver log ends 2026-11-19T12:14Z. If its addendum contradicts S9 or V27 (a Shelly
  idle without a detection), stop before Task 12 (deploy) and report to the orchestrator: D73 and D81 rest on S9.

## Review Focus

These five inputs are implied by the spec but no T-number exercises them. Each line names the test that pins it, in
the task that owns the code:

1. **The bedroom sensor goes `unavailable` after the bedtime on-edge** (a zwave-js reconnect, audit C3). A
   reasonable person expects the bedtime settle to stand. If t_B ignored the sensor, a stuck living sensor's report
   from before bedtime would count again and keep the door free for up to M at night. Pinned by
   `test_rf1_an_unavailable_bedroom_sensor_still_marks_bedtime` (Task 4; plan call 1).
2. **A living sensor makes an availability round trip while someone is up and moving.** It comes back `on` with a
   fresh `last_changed` and no edge trigger. The person's next re-report must count again within seconds. Pinned by
   `test_rf2_a_living_sensor_back_from_unavailable_counts_from_its_next_report` (Task 4).
3. **Two bedroom sensors, one stuck `on` with an old on-edge** while the other fires at bedtime. The veto and t_B
   must use the latest on-edge across sensors. Pinned by `test_rf3_two_bedroom_sensors_use_the_latest_on_edge`
   (Task 3).
4. **A presence entity disappears** (removed or renamed in HA). It must count as not present and must never keep
   the door free longer than V. Pinned by `test_rf4_a_vanished_tracker_bounds_the_door_by_v` (Task 6).
5. **A second tracked person arrives while R6 is pending** (between *t_d* and *t_d* + D). There must be no lock, and
   an arrival from a short absence must not push. Pinned by `test_rf5_a_tracked_arrival_inside_d_cancels_r6`
   (Task 5).

---

## File structure

| File | Change | Task |
|---|---|---|
| `pyproject.toml`, `uv.lock` | plugin 0.13.375 (HA 2026.10.4), no override | 1 |
| `automation/cabin_auto_lock.yaml`, `tests/fakes.py`, `tests/test_00_harness.py`, `tests/test_12_window_failures.py` | D94: the two passage writes lose `continue_on_error`; the stuck-clear message names an open bolt; `raise_on(error=)`; T122 replaces the old HA-fact pin; T119–T121, T123 | 1b |
| `tests/test_00_harness.py` | HA version pin; `report`, `restore_fresh`, `reload_automation`, `until` harness tests | 1, 2 |
| `tests/conftest.py` | `HYTTA`, `BEDROOM2`, `hm`, `ticks`, `put`, `report`, `arrive`, `restore_fresh`, `reload_automation`, the `until` fixture; `policy(present=, initial=)`; the new default inputs | 2 |
| `automation/cabin_auto_lock.yaml` | inputs and descriptions (2); H moves (3); lazy activity, t_B, label activity (4); R6 (5); *A* = V, cap, label departure clause (6); blueprint description (7) | 2–7 |
| `tests/test_14_rooms.py` | T80, T80b, T81–T86, T84b–d, T89, T90a–d, RF3 | 3 |
| `tests/test_15_activity.py` | T87, T87b–d, T88, T88b–f, RF1, RF2 | 4 |
| `tests/test_16_departure.py` | T91, T91b, T92, T93b, T93c, T94, T95, T96, T96b, T97–T101, T103–T106, T108–T110, T113, T115, RF5 | 5 |
| `tests/test_17_departure_bound.py` | T93, T95 label, T96c, T102, T107, T111, T112, T114, T116, RF4 | 6 |
| `tests/test_18_room_interface.py` | T117 (inputs), T118 (README and description) | 2, 7 |
| `tests/test_02_timer.py`, `test_05_settle.py`, `test_08_label.py`, `test_12_window_failures.py` | re-anchored (D76, D77, D78) | 3, 4 |
| `README.md` | the rooms-and-departures paragraph, the input table | 7 |
| `scripts/mutation_check.py` | `--only` (1); 4 D94 mutations (1b); named killers, 50 new mutations, 2 re-anchored (8) | 1, 1b, 8 |
| `tests/test_32_mutation_check.py` | new: the runner's verdict rules | 8 |
| `scripts/cabin_field/fetch.py` | HTTPS base; `presence` kind (on-site flag only) | 9 |
| `scripts/cabin_field/occupancy.py` | new: B26 metrics (a)–(e) | 9 |
| `tests/test_31_cabin_field_occupancy.py` | new: the field tool on synthetic data | 9 |

## Test harness conventions (used by every task)

- New test modules import from `.conftest` what they use. The shared helpers are defined once in Task 2:
  - `put(hass, entity, state, attributes=None)` sets a state and waits;
  - `report(hass, entity)` is a same-state write: it moves `last_reported` only and fires no trigger;
  - `arrive(hass, fake)` is a fingerprint unlock by Joachim, after which the calls are cleared;
  - `hm(h, m, s=0, day=23)` gives a local timestamp;
  - `until(h, m, s=0, day=23)` steps the frozen clock to exactly that time, firing timers on the way;
  - `ticks(h0, m0, h1, m1)` gives the 5-minute marks.
- Assert *H* with `helper_ts(hass) == hm(...)`. Pushes are whole seconds and `until` lands exactly, so equality
  holds. R6's *H* := now is not a whole second; assert it with `pytest.approx(..., abs=1)`.
- "No lock" asserts `fake.calls_of("lock.lock") == []` when a window write or other calls may happen, and
  `fake.calls == []` when nothing may happen.
- A settle or R6 lock from an unlocked door with a live window asserts `fake.calls == VACATE` (lock, then clear).
- Run single modules with `uv run pytest tests/<file> -q`. Run the full suite with
  `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q`.

---

### Task 1: Harness pin — HA 2026.10.4 (D88 as amended by D94, m5)

**Why:** D14 requires the cabin's version (2026.11.1), but no `pytest-homeassistant-custom-component` release can
load it (spec D94). 2026.10.4 (plugin 0.13.375) is the newest the plugin runs, and it shares 2026.11.1's
`continue_on_error` script semantics (helpers/script.py 2026.10.4:1096–1101, 2026.11.1:1101–1106), which D94 rests
on. D78's `last_reported` semantics read the same in 2026.8.3 and 2026.11.1 (review, Task 1 section), so also in
2026.10.4. **The live version stays 2026.11.1**; Task 12's version check is unchanged.

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `scripts/mutation_check.py` (the `--only` filter, Step 5)
- Test: `tests/test_00_harness.py`

**Interfaces:** Produces: the environment every later task runs in, and `mutation_check.py --only NAME`, which Tasks
1b and 8 use.

- [ ] **Step 1: Write the failing test** (append to `tests/test_00_harness.py`):

```python
def test_harness_runs_ha_2026_10_4() -> None:
    """D88/D94: the harness runs HA 2026.10.4, the newest the test plugin loads. The cabin runs 2026.11.1, which
    shares 2026.10's continue_on_error script semantics (spec D94); the plugin cannot load 2026.11.1."""
    from homeassistant.const import __version__
    assert __version__ == "2026.10.4"
```

- [ ] **Step 2: Run it.** `uv run pytest tests/test_00_harness.py::test_harness_runs_ha_2026_10_4 -q`.
  Expected: FAIL, `'2026.8.3' == '2026.10.4'`.
- [ ] **Step 3: Bump.** In `pyproject.toml` set `"pytest-homeassistant-custom-component==0.13.375"`, with **no**
  `override-dependencies`. Then `uv lock && uv sync`. `grep -A1 '^name = "homeassistant"$' uv.lock` must show
  `version = "2026.10.4"`.
- [ ] **Step 4: Run the test, then the whole suite** (in the background: six tests hang until the 120 s timeout).
  - `uv run pytest tests/test_00_harness.py::test_harness_runs_ha_2026_10_4 -q`: passes.
  - `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q -rfE`. Expected: `14 failed, 380 passed,
    7 errors` — exactly these 14 (the 7 errors are lingering-task teardowns of the 7 marked †):
    `test_00_harness.py::test_harness_a_raising_service_aborts_the_run_and_the_next_run_completes`;
    `test_07_stale_countdown.py::test_t34_no_unlock_when_the_arrival_window_failed` †;
    `test_11_day_window.py::` `test_t42_r0_never_writes_not_even_to_repair_a_failed_arrival_write` †,
    `test_t43_an_unlock_writes_a_new_window_when_w_has_passed` †,
    `test_t50b_a_settled_cabin_whose_clear_raised_gets_no_renewal`,
    `test_t53_no_renewal_once_todays_night_time_has_passed`;
    `test_12_window_failures.py::` `test_t31_a_raising_arrival_write_is_repaired_by_the_tick_with_a_notification`,
    `test_t31_the_dismiss_runs_when_an_unlock_repairs_the_window` †,
    `test_t34_r5_stays_silent_after_a_raising_arrival_write` †,
    `test_t32_a_persistently_raising_clear_is_reported_after_five_minutes`,
    `test_t55_a_stuck_clear_pushes_the_notify_actions_once`,
    `test_t56_an_arrival_failure_is_reported_only_while_occupied` †,
    `test_t57_a_stuck_boot_clear_is_reported`,
    `test_t58_the_stuck_clear_push_happens_once_however_late_the_tick_runs` †.
    This is Task 1b's RED. Any other failure: stop and report it verbatim; do not touch the blueprint in this task.
  - `uv run ruff check .`: clean.
- [ ] **Step 5: Add the `--only` filter** (review m5) to `scripts/mutation_check.py`: `argparse`, with `--only` taking
  the action `append`. When it is given, `main()` runs only the entries whose name is in the list, and errors if a
  name matches none. Without flags it behaves as before. **Do not run mutants in this task:** with 14 red tests every
  mutant would count as killed. Task 1b runs the m5 check once the suite is green. Check the filter only for its
  error path: `uv run python scripts/mutation_check.py --only "no such mutation"` exits non-zero and names it.
- [ ] **Step 6: Commit.**

```bash
git add pyproject.toml uv.lock tests/test_00_harness.py scripts/mutation_check.py
git commit -m "test(harness): pin HA 2026.10.4 (plugin 0.13.375), the newest the plugin loads; mutation --only (W-5 D88/D94) — 14 known reds are Task 1b's RED"
```

---

### Task 1b: D94 — a raising passage write ends the run again (D29 under HA ≥ 2026.10)

**Why:** spec D94 and §11.1. Since HA 2026.10 a plain `Exception` from a `continue_on_error` call is continued past,
so a raising clear forgets *W* (no retry, the window stays on, the stuck-clear notice is lost) and a raising arrival
write runs the label and the notices early. Dropping `continue_on_error` from the two `configure_passage_mode` calls
restores amendment 1's "a raising write ends the run". Checked in a scratch copy before this plan revision: the
suite is then `1 failed, 392 passed` on 2026.10.4, the one failure being the harness pin of the old HA fact.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (two lines, plus one clause in the stuck-clear message), `tests/fakes.py`
  (`raise_on(…, error=)`), `tests/test_00_harness.py` (T122 replaces the old pin), `tests/test_12_window_failures.py`
  (T119–T121, T123), `scripts/mutation_check.py` (four entries)

**Interfaces:**
- Consumes: Task 1's environment and `--only`.
- Produces: `FakeTTLock.raise_on(service: str, times: int = 1, error: type[Exception] = RequestFailed)`; the four D94
  mutation entries, named in Task 8.

**Binding:** the seven † tests and the other six blueprint tests from Task 1 Step 4 are **not edited** (review m1); they go
green from the blueprint change alone. The only assertion change is `test_00`'s old pin, which pins an HA fact (its
own probe automation, no blueprint) that 2026.10 changed; T122 replaces it. If any other existing test needs an edit
to pass, stop and report.

- [ ] **Step 1: Write the tests.**
  - `tests/fakes.py`: `raise_on` gains `error: type[Exception] = RequestFailed`; `_accept` raises
    `error(<the -3002 message>)`. Existing calls are unchanged.
  - `tests/test_00_harness.py`: delete `test_harness_a_raising_service_aborts_the_run_and_the_next_run_completes`
    and add **T122** `test_harness_a_raising_service_ends_the_run_only_without_continue_on_error` with the same probe
    automation shape, run twice: with `continue_on_error: True` on the raising `ttlock.configure_passage_mode` step,
    the run continues and the following `lock.lock` runs (calls end with `lock.lock`, the lock reads `locked`);
    without it, the run ends at the raise (calls are only the raising write, the lock stays `unlocked`, the log has
    "Unexpected error while executing automation"), and the next run completes. Docstring: spec D94, script.py lines.
  - `tests/test_12_window_failures.py`, from the spec's §7 rows:
    - **T119** `test_t119_a_home_assistant_error_at_the_arrival_write_ends_the_run`: as T31's first half with
      `raise_on(..., error=HomeAssistantError)`: one write, *W* = 23:59 recorded, sensor `off`, no notice, label still
      `vacant` (deferred); the next tick ≥ 30 s later raises the arrival-window notice and repairs the window.
    - **T120** `test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried`: as T32 with
      `error=HomeAssistantError`: `VACATE` at the settle (the bolt locked), *W* kept; the 15:10 tick raises "could not
      end the passage window" with one push, and its message does **not** contain "The door is also unlocked." (the
      bolt is locked); the clear that succeeds forgets *W* and dismisses the notice.
    - **T121** `test_t121_a_clear_that_raises_while_the_window_is_already_off`: the passage sensor reads `off`
      before the settle (the lock's own schedule ended it, or the clear took effect before the raise); the clear
      raises once → *W* kept after that run; the next tick ends the window and forgets *W*; no stuck-clear notice.
      The clear is always called while *W* is recorded (`clear_due: "{{ not w_none or live or boot_pending }}"`).
      Setup hint (review m2): turn the sensor off after the last tick before *H*, so no repair (which needs
      `exec_ts < h_now`) rewrites the window first.
    - **T123** `test_t123_gateway_offline_the_bolt_and_the_clear_both_raise` (review I1): before the settle,
      `raise_on("lock.lock", times=100)` and `raise_on("ttlock.configure_passage_mode", times=100)`. At *H*: the lock
      reads `unlocked`, *W* is kept, no notice. At the first tick ≥ *H* + 5 min: "could not end the passage window"
      with exactly one push, and its message ends "The door is also unlocked.". Then let both calls succeed (reset the
      fake's raise counters through a small fake method if none exists): the next tick locks the door, clears the
      window, forgets *W* and dismisses the notice.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_00_harness.py tests/test_12_window_failures.py -q -k "t119 or
  t120 or t121 or t122"` (in the background; a failing one may hang for 120 s). Expected: T119, T120 and T121 FAIL
  (hang or assertion) on the current blueprint, and so does T123; T122 PASSES at once (it pins HA, not the blueprint; its mutation
  proof is that the deleted test it replaces failed in Task 1).
- [ ] **Step 3: Implement.** In `automation/cabin_auto_lock.yaml` delete the `continue_on_error: true` line of the
  arrival write (`ttlock.configure_passage_mode` with `enabled: true`, before the `wait_template` on `'on'`) and of
  the settle's clear (`enabled: false`, before the `wait_template` on `'off'`). Add one comment at each: "no
  continue_on_error: a raising write must end the run (D29, D94)". Then, in the stuck-clear notice ("Cabin auto-lock:
  could not end the passage window"), append to the end of its `message` the clause
  `{{ ' The door is also unlocked.' if not is_state(lock_entity, 'locked') else '' }}` (review I1, the controller's
  decision; the title stays, so T32/T55/T57/T58 keep passing). Change nothing else.
- [ ] **Step 4: Run the window modules, then the suite.**
  - `uv run pytest tests/test_00_harness.py tests/test_07_stale_countdown.py tests/test_10_window.py
    tests/test_11_day_window.py tests/test_12_window_failures.py -q`: all pass, no lingering-task error.
  - `git diff HEAD -- tests/test_07_stale_countdown.py tests/test_11_day_window.py` is empty, and in
    `tests/test_12_window_failures.py` the diff only adds T119–T121 and T123.
  - `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q`. Expected: `398 passed` (394 − the old pin
    + T122 + T119–T121 + T123). `uv run ruff check .`: clean.
- [ ] **Step 5: Mutations** (four new entries in the existing `(name, anchor, replacement)` form; Task 8 names their
  killers). The two message mutants anchor on the clause as implemented: "D94: the stuck-clear message never names
  the open bolt" (the clause → nothing) and "D94: the stuck-clear message names the bolt even when it is locked"
  (`if not is_state(lock_entity, 'locked')` → `if true`). The two `continue_on_error` mutants:

```python
    # ---- D94: a raising passage write ends the run (2026-11-17 spec D94) ----
    ("D94: the clear keeps continue_on_error",
     "                  enabled: false\n              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"",
     "                  enabled: false\n                continue_on_error: true\n              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\""),
    ("D94: the arrival write keeps continue_on_error",
     "            - \"{{ today_key }}\"\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"",
     "            - \"{{ today_key }}\"\n        continue_on_error: true\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\""),
```

  If Step 3's comment lines sit between these anchors' lines, extend the anchors to include them; each anchor must
  match exactly once. Then, with the suite green, run the m5 check and the two new ones:

```bash
flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run python scripts/mutation_check.py \
  --only "drop the now >= H check" \
  --only "replace max with assignment in R0" \
  --only "renew or repair after the cabin settled" \
  --only "D94: the clear keeps continue_on_error" \
  --only "D94: the arrival write keeps continue_on_error" \
  --only "D94: the stuck-clear message never names the open bolt" \
  --only "D94: the stuck-clear message names the bolt even when it is locked"
```

  Expected: seven `killed` lines and `all 7 mutations killed`. A `SURVIVED` line: stop and report.
- [ ] **Step 6: Commit.** The message names the single assertion change (the old HA-fact pin → T122) and why.

```bash
git add automation/cabin_auto_lock.yaml tests/fakes.py tests/test_00_harness.py tests/test_12_window_failures.py scripts/mutation_check.py
git commit -m "fix(cabin-auto-lock): a raising passage write ends the run again under HA >= 2026.10 (W-5 D94, D29 restored)"
```

---

### Task 2: Harness and interface — re-reports, restored states, reloads, wall-clock steps; the new inputs (D88, §6)

**Why:** every later test needs these helpers. The inputs exist first so that the default inputs can name them.
This task changes no behaviour.

**Files:**
- Modify: `tests/conftest.py`, `automation/cabin_auto_lock.yaml` (the `input:` section only)
- Test: `tests/test_00_harness.py`, `tests/test_18_room_interface.py` (new)

**Interfaces:**
- Produces (in `tests/conftest.py`):
  - `HYTTA: dict = {"motion_delay": 120, "vacancy_delay": 45, "unlock_delay": 45, "resting_delay": 15,
    "departure_lock": True, "departure_delay": 5}`
  - `BEDROOM2 = "binary_sensor.bedroom2_motion"`
  - `def hm(hour: int, minute: int, second: int = 0, day: int = 23) -> float` (= `local_ts(2026, 9, day, …)`)
  - `def ticks(h0: int, m0: int, h1: int, m1: int) -> list[tuple[int, int]]`: every 5-minute mark from h0:m0 to
    h1:m1 inclusive; m0 and m1 are multiples of 5.
  - `async def put(hass, entity: str, state: str, attributes: dict | None = None) -> None`
  - `async def report(hass, entity: str) -> None`: `async_set` with the current state **and attributes**, then
    `async_block_till_done`.
  - `async def arrive(hass, fake) -> None`: `fake.unlocked_by("unlock by fingerprint", "Joachim")`, block, then
    `fake.reset_calls()`.
  - `def restore_fresh(hass, entity: str, state: str, attributes: dict | None = None) -> None`: `async_remove`, then
    `async_set` (P2: `last_reported == last_changed`).
  - `async def reload_automation(hass) -> None`: writes `configuration.yaml` into `hass.config.config_dir` holding
    `{"automation": [the policy's config with description "reload <utcnow iso>"]}` (`yaml.safe_dump`), calls
    `automation.reload` blocking, then waits. The policy fixture stores its config dict in
    `hass.data["test_policy_config"]`.
  - fixture `until(hass, freezer)` returning `async def _until(hour, minute, second=0, day=23) -> None`. It asserts
    the target is in the future. Then, in steps of at most 60 s: `freezer.move_to(next)`,
    `async_fire_time_changed(hass, next)`, 20 × `await asyncio.sleep(0)`. It lands exactly on the target (never
    `async_block_till_done`, as in `clock`).
  - `policy(grace=True, present=(), initial=None, **overrides)`:
    - setup sets `{KITCHEN: "off", LIVING: "off", BEDROOM: "off", **(initial or {})}`;
    - each person is `"home"` if in `present`, else `"not_home"`;
    - all of this happens before the automation loads.
  - `DEFAULT_INPUTS` gains `"vacancy_delay": 45, "unlock_delay": 45, "resting_delay": 15, "departure_lock": False,
    "departure_delay": 5`.
- Produces (blueprint inputs): `vacancy_delay`, `unlock_delay`, `resting_delay` (group `timers`); a new group
  `departure` (icon `mdi:home-export-outline`) with `departure_lock` and `departure_delay`; variables
  `vacancy_delay`, `unlock_delay`, `resting_delay`, `departure_lock`, `departure_delay` (`!input`).

- [ ] **Step 1: Write the failing tests.** In `tests/test_00_harness.py`:

```python
async def test_report_moves_last_reported_only_and_fires_no_trigger(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await put(hass, KITCHEN, "on")
    # HA updates the State object in place on a same-state write (core.py, review I1): keep the values, not the object
    s = hass.states.get(KITCHEN)
    lc0, lr0, h = s.last_changed, s.last_reported, helper_ts(hass)
    await clock(30, step=30)
    await report(hass, KITCHEN)
    after = hass.states.get(KITCHEN)
    assert after.last_changed == lc0
    assert (after.last_reported - lr0).total_seconds() == pytest.approx(30, abs=0.01)
    assert helper_ts(hass) == h                           # no trigger, so no push


async def test_restore_fresh_has_last_reported_equal_to_last_changed(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(initial={LIVING: "on"})
    await clock(30, step=30)
    restore_fresh(hass, LIVING, "on")
    s = hass.states.get(LIVING)
    assert s.state == "on" and s.last_reported == s.last_changed == dt_util.utcnow()


async def test_reload_automation_recreates_the_automation(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    before = hass.states.get(AUTOMATION).last_changed
    await clock(60, step=60)
    await reload_automation(hass)
    after = hass.states.get(AUTOMATION)
    assert after.state == "on" and after.last_changed > before


async def test_until_lands_exactly_and_fires_timers(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(10, 30))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(10, 35)
    assert dt_util.utcnow().timestamp() == hm(10, 35)
    fake.set_lock_state("unlocked")                       # an occupied door (its unlock push is overwritten next)
    await hass.async_block_till_done()
    await set_helper(hass, hm(10, 40, 7))
    fake.reset_calls()
    await until(10, 40, 6)
    assert fake.calls == []
    await until(10, 40, 7)                                # the vacancy_time trigger fires at H exactly
    assert LOCK_CALL in fake.calls
```

  Extend `test_00_harness.py`'s imports with `pytest`, `dt_util` and, from `.conftest`: `HYTTA`, `JOACHIM`,
  `KITCHEN`, `LIVING`, `LOCK_CALL`, `at`, `helper_ts`, `hm`, `put`, `reload_automation`, `report`, `restore_fresh`
  and `set_helper`.

In the new `tests/test_18_room_interface.py`:

```python
"""W-5 interface (spec §6): the new inputs, their ranges and defaults, the awake-delay warning (P4)."""

import pytest
import yaml

from .conftest import BLUEPRINT


def blueprint_inputs() -> dict:
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_constructor("!input", lambda loader, node: loader.construct_scalar(node))
    groups = yaml.load(BLUEPRINT.read_text(), Loader=Loader)["blueprint"]["input"]
    return {name: spec for group in groups.values() for name, spec in group["input"].items()}


@pytest.mark.parametrize("name, default, low, high", [
    ("motion_delay", 45, 1, 720), ("vacancy_delay", 45, 1, 720), ("unlock_delay", 45, 1, 720),
    ("resting_delay", 15, 1, 720), ("departure_delay", 5, 0, 60)])
def test_t117_delays_have_the_spec_ranges_and_defaults(name, default, low, high) -> None:
    spec = blueprint_inputs()[name]
    assert spec["default"] == default
    assert (spec["selector"]["number"]["min"], spec["selector"]["number"]["max"]) == (low, high)


def test_t117_departure_lock_is_a_boolean_on_by_default() -> None:
    spec = blueprint_inputs()["departure_lock"]
    assert spec["default"] is True and "boolean" in spec["selector"]


def test_t117_the_awake_delay_warns_below_75_minutes() -> None:
    """P4 (W-6): the living-room sensor was silent 60 min while Joachim lay still on the couch 2 m away."""
    spec = blueprint_inputs()["motion_delay"]
    assert spec["name"] == "Awake delay (M)"
    assert "75 min" in spec["description"]


def test_t117_resting_lock_bolt_off_names_its_cost() -> None:
    assert "indefinitely" in blueprint_inputs()["resting_lock_bolt"]["description"]      # K23
```

- [ ] **Step 2: Run them.**
  `uv run pytest tests/test_00_harness.py tests/test_18_room_interface.py -q`.
  Expected: FAIL. The new names (`put`, `report`, `HYTTA`, `until` …) do not import, and the inputs are missing.
- [ ] **Step 3: Implement the conftest helpers and fixture changes** listed under Interfaces. `import yaml` in
  conftest. `reload_automation` reuses the exact dict the fixture passed to `async_setup_component`, with
  `"description"` added or replaced.
- [ ] **Step 4: Add the inputs and descriptions to the blueprint** (exact copy; selectors in the file's style, all
  `number` selectors `mode: box`, `unit_of_measurement: min`):

  | Input | name | description | default | range |
  |---|---|---|---|---|
  | `motion_delay` | `Awake delay (M)` | Minutes the door stays free after the last kitchen or living-room motion while someone tracked is present. Values below about 75 min risk locking the door on someone who sits still: a motion sensor can stay silent for up to an hour while a person lies still a few metres away. | 45 | 1–720 |
  | `vacancy_delay` | `Vacancy delay (V)` | Minutes the door stays free after the last motion or unlock once nobody tracked has been present for the departure delay. Nothing keeps the door free longer then. | 45 | 1–720 |
  | `unlock_delay` | `Unlock delay (U)` | Minutes an unlock keeps the door free when nothing moves after it. | 45 | 1–720 |
  | `resting_delay` | `Resting delay (R)` | Minutes after the first bedroom motion (after kitchen or living-room motion) before the door settles. Bedroom motion can only bring the settle earlier, never later. | 15 | 1–720 |
  | `departure_lock` | `Lock when everyone has left` | When no tracked person has been on the site for the departure delay, and nothing moved and nobody unlocked inside since, lock the door and end the window at once. If something moved or unlocked, the vacancy delay applies instead. | true | boolean |
  | `departure_delay` | `Departure delay (D)` | Minutes nobody tracked must be present before the departure lock. 0 locks at once, also on a GPS jump out of the zone. | 5 | **0**–60 |
  | `presence_delay` | unchanged | Minutes an arrival on the site keeps the door free. Departures, moves between zones inside the home zone and returns within the departure delay postpone nothing. | 20 | unchanged |
  | `resting_lock_bolt` | unchanged | Off leaves an unlocked door unlocked while the household is here but quiet: no window, and no countdown until the next unlock. Off also means a phone left at the cabin, or a bedroom sensor stuck on, keeps the door free indefinitely. | unchanged | — |
  | `resting_sensors` | unchanged | Bedroom sensors. The first bedroom motion after kitchen or living-room motion brings the settle forward to R minutes later; bedroom motion never keeps the door free. Recent bedroom motion marks the cabin as resting rather than vacant. | unchanged | — |
  | `presence_entities` | unchanged | Persons or device trackers. Present = "home" or any zone inside the home zone (HA lists it in the in_zones attribute). An arrival postpones settling by P. When nobody has been present for the departure delay, the departure lock applies. Presence marks the cabin as resting rather than vacant. | unchanged | — |

  The new group goes after `resting_policy`, exactly as below; Task 8's mutation "departure_delay 0 rejected"
  anchors on its `min: 0` / `max: 60` lines:

```yaml
    departure:
      name: Departure
      icon: mdi:home-export-outline
      input:
        departure_lock:
          name: Lock when everyone has left
          description: >-
            When no tracked person has been on the site for the departure delay, and nothing moved and nobody
            unlocked inside since, lock the door and end the window at once. If something moved or unlocked, the
            vacancy delay applies instead.
          default: true
          selector:
            boolean: {}
        departure_delay:
          name: Departure delay (D)
          description: >-
            Minutes nobody tracked must be present before the departure lock. 0 locks at once, also on a GPS jump
            out of the zone.
          default: 5
          selector:
            number:
              min: 0
              max: 60
              unit_of_measurement: min
              mode: box
```

  Then add the five `!input` variables after `motion_delay: !input motion_delay` in `variables:`.
- [ ] **Step 5: Run the tests, then the full suite.** The two modules pass. The full suite (under `flock`) gives
  `410 passed` (398 after Task 1b + 4 harness + 5 parametrized T117 delays + 3 other T117). Ruff is clean.
- [ ] **Step 6: Commit.**

```bash
git add tests/conftest.py tests/test_00_harness.py tests/test_18_room_interface.py automation/cabin_auto_lock.yaml
git commit -m "test(harness)+feat(cabin-auto-lock): re-reports, restored states, reloads, exact clock; W-5 inputs (D88, §6)"
```

---

### Task 3: Rooms — how *H* moves (D72–D74, D76, D77)

**Why:** R-a and R-b, and the presence push rule. *A* is M in this task; Task 6 makes it V after a confirmed
departure.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (the trigger list, the `presence_push` variable, the
  `# ---- timer push (R0, R1) ----` block)
- Test: `tests/test_14_rooms.py` (new); re-anchor `tests/test_02_timer.py`, `tests/test_05_settle.py`,
  `tests/test_08_label.py`

**Interfaces:**
- Consumes: Task 2's helpers and inputs.
- Produces:
  - the trigger `resting_motion`;
  - the variables `awake_minutes` (minutes; `motion_delay` here) and `arrival_push` (bool; replaces
    `presence_push`);
  - the action variables `bed_veto`, `push_delay_minutes`, `push_ts`, `pull_ts`.

- [ ] **Step 1: Write the failing tests.** In the new `tests/test_14_rooms.py`:

```python
"""W-5 rooms (D72–D77): living motion pushes H by A, the first bedroom motion pulls it to now + R, an unlock pushes
by U, an arrival by P; departures, on-site moves and flips push nothing. Values: spec §7 (HYTTA), Joachim home."""

from .conftest import (BEDROOM, BEDROOM2, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm,
                       put, report)
from .fakes import FakeTTLock


async def start(freezer, policy, hour: int, minute: int, **overrides) -> None:
    freezer.move_to(at(hour, minute))                     # set up at hh:mm:30.123, grace until hh:mm+3:30.123
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})


async def test_t80_awake_after_kitchen_motion_keeps_the_door_free_for_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 10, 30)
    await until(10, 35); await arrive(hass, fake)
    await until(10, 38, 1); await put(hass, KITCHEN, "on")
    await until(10, 39, 33); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(12, 39, 33)
    await until(11, 24, 34)                               # the deployed design locked here on 11-17
    assert fake.calls == []
    await until(12, 39, 32)
    assert fake.calls == []
    await until(12, 39, 33)
    assert fake.calls == VACATE                           # resting (he is home): bolt and clear


async def test_t80b_an_hour_of_living_room_silence_does_not_settle_with_m_120(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P4 (W-6): node 3 sent nothing from 10:38 to 11:38 on 11-17 while he lay still on the couch 2 m away."""
    await start(freezer, policy, 10, 30)
    await until(10, 35); await arrive(hass, fake)
    await until(10, 38, 0); await put(hass, LIVING, "on")
    await until(10, 38, 20); await put(hass, LIVING, "off")
    await until(11, 38, 20)
    assert fake.calls == []
    assert hass.states.get(STATE).state == "occupied"
    assert helper_ts(hass) == hm(12, 38, 20)


async def bedtime_scene(hass, fake, freezer, policy, until) -> None:
    """21:45 arrival (H 22:30); living 21:59:30–22:00:00 (H 00:00:00)."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 59, 30); await put(hass, LIVING, "on")
    await until(22, 0, 0); await put(hass, LIVING, "off")
    assert helper_ts(hass) == hm(0, 0, 0, day=24)


async def test_t81_the_first_bedroom_motion_brings_the_settle_to_now_plus_r(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await bedtime_scene(hass, fake, freezer, policy, until)
    await until(22, 10, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)
    await until(22, 24, 59)
    assert fake.calls == []
    await until(22, 25, 0)
    assert fake.calls == VACATE


async def test_t82_a_restless_night_never_extends_h(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await bedtime_scene(hass, fake, freezer, policy, until)
    await until(22, 10, 0); await put(hass, BEDROOM, "on")
    await until(22, 11, 6); await put(hass, BEDROOM, "off")
    await until(22, 20, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)
    await until(22, 21, 6); await put(hass, BEDROOM, "off")
    await until(22, 24, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)


async def test_t83_the_bedroom_never_moves_an_earlier_h_later(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 10)
    await until(21, 20); await arrive(hass, fake)         # H 22:05 (U)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 5, 0)


async def test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, KITCHEN, "on")       # H 00:00:00
    await until(22, 0, 20); await put(hass, BEDROOM, "on")      # H 22:15:20
    await until(22, 0, 52); await put(hass, KITCHEN, "off")     # 32 s after the onset: no push
    assert helper_ts(hass) == hm(22, 15, 20)


async def test_t84b_a_bedroom_off_edge_does_nothing(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")       # H 22:15
    await until(22, 5, 0); await put(hass, KITCHEN, "on")       # H 00:05
    await until(22, 6, 0); await put(hass, BEDROOM, "off")
    assert helper_ts(hass) == hm(0, 5, 0, day=24)


async def test_t84c_an_idle_after_a_long_silence_is_motion(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """S9: a received Shelly idle always follows a real detection about 32 s earlier."""
    await start(freezer, policy, 20, 50, initial={KITCHEN: "on"})   # stuck on, no reports
    await until(20, 55); await arrive(hass, fake)
    await until(21, 0, 0); await put(hass, BEDROOM, "on")
    await until(21, 1, 6); await put(hass, BEDROOM, "off")
    await until(22, 0, 0); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(0, 0, 0, day=24)


async def test_t84d_the_veto_needs_a_bedroom_on_edge_not_its_idle(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 6, 50)
    await until(6, 55); await arrive(hass, fake)
    await until(7, 0, 0); await put(hass, BEDROOM, "on")
    await until(7, 1, 6); await put(hass, BEDROOM, "off")
    await until(7, 1, 10); await put(hass, KITCHEN, "on")
    await until(7, 1, 42); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(9, 1, 42)


async def test_t85_an_old_bedroom_on_edge_does_not_veto(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")       # stays on
    await until(22, 5, 0); await put(hass, KITCHEN, "on")
    await until(22, 6, 0); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(0, 6, 0, day=24)


async def test_t86_an_off_edge_after_a_lost_idle_pushes(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 7, 50)
    await until(7, 55); await arrive(hass, fake)
    await until(8, 0, 0); await put(hass, LIVING, "on")
    await until(8, 0, 10); await report(hass, LIVING)           # the last report; the idle is lost
    await until(11, 0, 0); await put(hass, LIVING, "off")
    assert helper_ts(hass) == hm(13, 0, 0)


async def test_t89_an_unlock_pushes_by_u(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    await until(14, 0, 0); await arrive(hass, fake)
    assert helper_ts(hass) == hm(14, 45, 0)
    await until(14, 44, 59)
    assert fake.calls == []
    await until(14, 45, 0)
    assert fake.calls == VACATE


async def test_t90a_an_on_site_move_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0)
    await put(hass, JOACHIM, "Stabburet", {"in_zones": ["zone.stabburet", "zone.home"]})
    assert helper_ts(hass) == before


async def test_t90b_a_departure_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    assert helper_ts(hass) == before


async def test_t90c_an_arrival_after_30_min_pushes_by_p(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 30, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == hm(14, 50, 0)


async def test_t90d_a_return_within_d_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == before


async def test_rf3_two_bedroom_sensors_use_the_latest_on_edge(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 3: one bedroom sensor stuck on since the setup, the other fires at bedtime."""
    await start(freezer, policy, 21, 50, resting_sensors=[BEDROOM, BEDROOM2], initial={BEDROOM: "on", BEDROOM2: "off"})
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, KITCHEN, "on")       # H 00:00:00
    await until(22, 0, 20); await put(hass, BEDROOM2, "on")     # H 22:15:20
    await until(22, 0, 52); await put(hass, KITCHEN, "off")     # vetoed by BEDROOM2's on-edge
    assert helper_ts(hass) == hm(22, 15, 20)
```

  Re-anchor the existing tests whose expectations D76 and D77 change (each keeps its file):
  - `tests/test_02_timer.py`:
    - `test_t5_helper_is_monotonic_max`, new body:
      - after `policy()`: LIVING `on` at t0 (H = t0 + 45);
      - `clock(10 MIN)`, then JOACHIM `home` (an arrival after 13 min away; the candidate t0 + 30 < H): assert
        t0 + 45;
      - `clock(20 MIN)`, then JOACHIM `not_home` at t0 + 30 (a departure never pushes, although t0 + 50 > H):
        assert t0 + 45;
      - `clock(10 MIN)`, then JOACHIM `home` at t0 + 40 (an arrival after 10 min away; the candidate t0 + 60 > H):
        assert t0 + 60.
    - `test_t5_unlock_pushes_by_m` → `test_t5_unlock_pushes_by_u`: `policy(unlock_delay=30)`, assert t0 + 30 min.
    - `test_t5_move_from_home_into_a_nested_zone_pushes_by_p` → `…_never_pushes`: record `before` after the
      `clock(30 MIN)` and assert it is unchanged after the move.
    - `test_t5_move_between_two_nested_zones_pushes_by_p` → `…_never_pushes`, likewise.
    - `test_t5_arrival_into_and_departure_from_a_nested_zone_push_by_p` →
      `test_t5_an_arrival_into_a_nested_zone_pushes_by_p_and_the_departure_does_not`:
      - add `await clock(5 * MIN)` after `policy()` (absent ≥ D);
      - the arrival asserts t0 + 20 with t0 taken after that clock;
      - the departure asserts H unchanged.
    - `test_t5_moves_entirely_outside_the_site_never_push`: add `await clock(10 * MIN)` before `before = …`, so the
      re-anchored mutation (Task 8) meets an absence ≥ D.
  - `tests/test_05_settle.py::test_t24_resting_without_the_bolt_ends_the_window_and_leaves_the_door_free`: replace
    the tail after `hass.states.async_set(JOACHIM, "not_home")` with `await clock(5 * MIN)` and
    `assert fake.calls == [LOCK_CALL]`, commented "a departure no longer pushes P (D77): vacant at the next tick".
  - `tests/test_08_label.py::test_t20_label_flips_resting_to_vacant_on_the_safety_net_without_lock_calls` →
    `test_t20_label_flips_resting_to_vacant_at_the_departure_without_lock_calls`:
    - right after `not_home`, assert the label is `vacant` (no P push, D77);
    - after `clock(26 MIN)`, assert it is still `vacant`, `len(hooks["on_vacant"]) == 1` and `fake.calls == []`.

- [ ] **Step 2: Run them.**
  `uv run pytest tests/test_14_rooms.py tests/test_02_timer.py tests/test_05_settle.py tests/test_08_label.py -q`.
  Expected **FAIL** on the old code:
  - T81, T82, T84 and RF3: the bedroom never moves *H*, and the kitchen's tail pushes;
  - T89: the unlock still pushes M;
  - T90a, T90b and T90d: the old rule pushes on every presence change that starts or ends on the site;
  - re-anchored, failing:
    - `test_t5_helper_is_monotonic_max`: the departure at t0 + 30 pushes to t0 + 50;
    - `test_t5_unlock_pushes_by_u`;
    - both `…nested_zone…never_pushes` tests;
    - `test_t5_an_arrival_into_a_nested_zone…`;
    - `test_t24_resting_without_the_bolt…`;
    - `test_t20_label_flips…`.

  Expected **PASS** already: T80, T80b, T83, T84b, T84c, T84d, T85, T86, T90c and
  `…outside_the_site_never_push`. They are guards; Task 8's mutations prove each one. Record the actual pass/fail
  list in the task report.
- [ ] **Step 3: Implement.**
  - Add the trigger after `activity_motion`:

```yaml
  - id: resting_motion
    trigger: state
    entity_id: !input resting_sensors
    from: "off"
    to: "on"
```

  - Replace the `presence_push` variable with `arrival_push`, and add `awake_minutes` right after
    `persons_present`:

```yaml
  # D72, D91: the awake window A in minutes (Task 6 makes it V once a departure is confirmed)
  awake_minutes: "{{ motion_delay }}"
  # D77: only an arrival (known not present -> present after an absence of at least D) pushes by P
  arrival_push: >-
    {%- set on_site = namespace(before=false, after=false, away_s=0) -%}
    {%- if trigger.id == 'activity_presence' and trigger.from_state is not none and trigger.to_state is not none -%}
      {%- set on_site.before = trigger.from_state.state == 'home' or 'zone.home' in (trigger.from_state.attributes.in_zones | default([])) -%}
      {%- set on_site.after = trigger.to_state.state == 'home' or 'zone.home' in (trigger.to_state.attributes.in_zones | default([])) -%}
      {%- set on_site.away_s = (now() - trigger.from_state.last_changed).total_seconds() -%}
    {%- endif -%}
    {{ on_site.after and not on_site.before and on_site.away_s >= departure_delay * 60 }}
```

  - Replace the whole `# ---- timer push (R0, R1) ----` block (its `variables:` step and its `if:`) with:

```yaml
  # ---- H moves (R0, R1; D72–D77): living motion pushes by A unless it is the tail of a bedroom on-edge less than
  #      45 s old (D73), an unlock by U, an arrival by P; the first bedroom motion pulls H to now + R, never later ----
  - variables:
      bed_veto: >-
        {%- set ns = namespace(v=false) -%}
        {%- for s in expand(resting_sensors) -%}
          {%- if s.state == 'on' and now_ts - as_timestamp(s.last_changed) < 45 -%}{%- set ns.v = true -%}{%- endif -%}
        {%- endfor -%}
        {{ ns.v }}
      push_delay_minutes: >-
        {%- if trigger.id == 'activity_motion' and not (trigger.to_state.state == 'off' and bed_veto) -%}{{ awake_minutes }}
        {%- elif occupy_requested and operator_trusted -%}{{ unlock_delay }}
        {%- elif arrival_push -%}{{ presence_delay }}
        {%- else -%}0{%- endif -%}
      push_ts: "{{ (now_ts + (push_delay_minutes | float(0)) * 60) | round(0, 'ceil') | int }}"
      pull_ts: "{{ (now_ts + resting_delay * 60) | round(0, 'ceil') | int }}"
  - if:
      - condition: template
        value_template: "{{ (push_delay_minutes | float(0)) > 0 and event_is_fresh and push_ts > h_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ push_ts }}"
  # the bedroom pull compares with H as it is now, not as the trigger saw it (a queued run before it may have moved H)
  - if:
      - condition: template
        value_template: "{{ trigger.id == 'resting_motion' and event_is_fresh and helper_ok and pull_ts < (state_attr(vacancy_helper, 'timestamp') | float(0)) }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ pull_ts }}"
```

  - Re-anchored tests: apply the edits listed in Step 1.
- [ ] **Step 4: Run the tests, then the full suite.** The four modules pass. Then the full suite under `flock`
  (the new and re-anchored tests counted): all pass, ruff clean. A failure outside the re-anchored list is a defect
  in this task, not a test to re-anchor. Stop and report it.
- [ ] **Step 5: Commit.**

```bash
git add automation/cabin_auto_lock.yaml tests/test_14_rooms.py tests/test_02_timer.py tests/test_05_settle.py tests/test_08_label.py
git commit -m "feat(cabin-auto-lock): rooms move H — awake by A, the bedroom pulls to now + R, unlock U, arrivals only (W-5 D72–D77)"
```

---

### Task 4: Lazy living activity, t_B, and the label's activity clause (D78, D75, D87 part 1)

**Why:** the reviewer's C1. A stuck sensor's re-reports fire no trigger, so they are read at the settle. A sensor
`on` without reports no longer blocks the settle (the 11-16 incident).

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (`activity_on`, the new `t_bed`, the label)
- Test: `tests/test_15_activity.py` (new); re-anchor
  `tests/test_12_window_failures.py::test_t32_a_blocked_settle_is_not_a_stuck_clear_activity_on`

**Interfaces:**
- Consumes: `awake_minutes` (Task 3).
- Produces: `t_bed` (a timestamp, float) and `activity_on` (bool, new meaning). Both are read by Task 5's label and
  the existing `settle_due` and `clear_failed`.

- [ ] **Step 1: Write the failing tests** in the new `tests/test_15_activity.py`:

```python
"""W-5 lazy activity (D78): a living sensor blocks the settle while it reads on with a genuine re-report (≥ 5 s after
its last change) later than the last bedroom on-edge + 45 s and less than A ago. Values: HYTTA, Joachim home."""

from homeassistant.util import dt as dt_util

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm, put,
                       reload_automation, report, set_helper, ticks)
from .fakes import FakeTTLock


async def start(freezer, policy, hour, minute, **overrides) -> None:
    freezer.move_to(at(hour, minute))
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})


async def test_t87_the_11_17_morning_no_lock_while_he_is_up(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review C1 with W-6's device-side reports (S10): the bedroom's stuck on-edge must not lock him while he is up."""
    await start(freezer, policy, 9, 0, initial={LIVING: "on"})   # living stuck on since 02:21:46, no reports
    await until(9, 5); await arrive(hass, fake)                   # H 09:50
    await until(9, 8, 31); await put(hass, KITCHEN, "on")         # H 11:08:31
    await until(9, 36, 52); await report(hass, KITCHEN)           # before the bedroom onset + 45 s: not activity
    await until(9, 37, 57); await put(hass, BEDROOM, "on")        # S5: stuck from here; H 09:52:57
    assert helper_ts(hass) == hm(9, 52, 57)
    await until(9, 41, 11); await report(hass, LIVING)            # a re-report under the lost idle: no trigger
    for h, m in ticks(9, 45, 10, 20):
        await until(h, m)
        assert fake.calls == [] and hass.states.get(STATE).state == "occupied", f"{h}:{m:02d}"
    await until(10, 20, 5); await put(hass, KITCHEN, "off")      # the bedroom on-edge is 42 min old: no veto
    assert helper_ts(hass) == hm(12, 20, 5)
    for h, m in ticks(10, 25, 12, 20):
        await until(h, m)
        assert fake.calls == [] and hass.states.get(STATE).state == "occupied", f"{h}:{m:02d}"
    await until(12, 20, 4)
    assert fake.calls == []


async def test_t87b_a_report_before_bedtime_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")            # H 23:50
    await until(21, 59, 50); await report(hass, LIVING)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_t87c_getting_up_under_a_stuck_living_sensor(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N1: t_B from on-edges (an off bedroom counts from last_changed − 60 s), so its own idle at 07:01:06 does not
    discard his first reports."""
    await start(freezer, policy, 6, 50, initial={LIVING: "on"})
    await until(6, 55); await arrive(hass, fake)
    await until(7, 0, 0); await put(hass, BEDROOM, "on")          # H 07:15
    for s in (20, 40, 60):
        await until(7, s // 60, s % 60); await report(hass, LIVING)
    await until(7, 1, 6); await put(hass, BEDROOM, "off")         # t_B = 07:00:06
    await until(7, 1, 20); await report(hass, LIVING)
    await until(7, 1, 30); await report(hass, LIVING)             # active until 09:01:30
    await until(7, 15, 0)
    assert fake.calls == []
    await until(9, 4, 59)
    assert fake.calls == []
    await until(9, 5, 0)
    assert fake.calls == VACATE


async def test_t87d_a_bedroom_re_report_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D21/D78: only living sensors are activity (the Heiman re-reports 10 times in 162 episodes, S2)."""
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 5, 0); await report(hass, BEDROOM)
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_t88_continuous_activity_longer_than_m_never_settles(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review I1: no M cap; a sensor that keeps reporting blocks for as long as it reports."""
    await start(freezer, policy, 7, 50)
    await until(7, 55); await arrive(hass, fake)
    await until(8, 0, 0); await put(hass, KITCHEN, "on")          # H 10:00
    for i in range(1, 541):                                       # every 20 s until 11:00:00
        s = 8 * 3600 + 20 * i
        await until(s // 3600, s // 60 % 60, s % 60); await report(hass, KITCHEN)
    await until(11, 0, 32); await put(hass, KITCHEN, "off")      # H 13:00:32
    assert fake.calls == []
    await until(13, 0, 31)
    assert fake.calls == []
    await until(13, 0, 32)
    assert fake.calls == VACATE


async def test_t88b_activity_runs_a_from_the_last_report(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 5, 50)
    await until(6, 0, 0); await put(hass, LIVING, "on")           # stuck from here; H 08:00
    await until(9, 1, 0); await report(hass, LIVING)              # active until 11:01
    await until(9, 15, 0); await arrive(hass, fake)               # H 10:00
    assert helper_ts(hass) == hm(10, 0, 0)
    await until(11, 4, 59)
    assert fake.calls == []
    await until(11, 5, 0)
    assert fake.calls == VACATE


async def restart_scene(hass, fake, policy, freezer) -> None:
    """HA restarts at 10:00:30: living restored on (created fresh, last_reported == last_changed), H long past."""
    freezer.move_to(at(10, 0))
    await policy(grace=False, present=(JOACHIM,), initial={LIVING: "on"}, **HYTTA)
    fake.set_lock_state("unlocked")                               # occupied before the restart
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    fake.reset_calls()


async def test_t88c_a_restored_on_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_scene(hass, fake, policy, freezer)
    s = hass.states.get(LIVING)
    assert s.last_reported == s.last_changed                      # P2: the fixture created it fresh
    await until(10, 4, 59)
    assert fake.calls == []                                       # the grace
    await until(10, 5, 0)
    assert fake.calls == VACATE


async def test_t88f_a_start_up_double_write_within_5_s_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P2: a same-state write 2 s after the restore is no re-report (the Shelly's blind time is 5 s)."""
    await restart_scene(hass, fake, policy, freezer)
    await until(10, 0, 32); await report(hass, LIVING)
    await until(10, 4, 59)
    assert fake.calls == []
    await until(10, 5, 0)
    assert fake.calls == VACATE


async def test_t88d_the_label_reads_occupied_while_a_living_sensor_is_active(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 10, 0)
    await until(10, 5, 0); await put(hass, LIVING, "on")
    await set_helper(hass, hm(10, 6, 0))                          # H passes at 10:06
    await until(10, 8, 0); await report(hass, LIVING)             # active until 12:08
    await until(10, 10, 0)
    assert hass.states.get(STATE).state == "occupied"
    await until(12, 10, 0)
    assert hass.states.get(STATE).state == "resting"


async def test_t88e_a_reload_keeps_earlier_reports(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N6: D78 reads no load time, so a reload does not drop his reports (plan call 4: the reload changes the
    config, as a UI save or a deploy does)."""
    await start(freezer, policy, 9, 50, initial={LIVING: "on"})
    await until(9, 55); await arrive(hass, fake)
    await until(9, 58, 0); await report(hass, LIVING)             # active until 11:58
    await set_helper(hass, hm(9, 58, 30))                         # H passes while active
    await until(10, 0, 0); await reload_automation(hass)
    await until(11, 59, 59)
    assert fake.calls_of("lock.lock") == []
    await until(12, 0, 0)
    assert fake.calls == VACATE


async def test_rf1_an_unavailable_bedroom_sensor_still_marks_bedtime(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 1, plan call 1: an unavailable bedroom sensor counts as an on-edge at its last change (towards
    locked), so a living report from before bedtime cannot keep the door free."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")
    await until(21, 59, 50); await report(hass, LIVING)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 5, 0); await put(hass, BEDROOM, "unavailable")
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_rf2_a_living_sensor_back_from_unavailable_counts_from_its_next_report(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 2: a round trip makes no edge; the next re-report of someone moving counts again."""
    await start(freezer, policy, 10, 0)
    await until(10, 5); await arrive(hass, fake)
    await until(10, 6, 0); await put(hass, LIVING, "on")
    await until(10, 10, 0); await put(hass, LIVING, "unavailable")
    await until(10, 10, 30); await put(hass, LIVING, "on")       # no trigger (from unavailable)
    await until(10, 10, 40); await report(hass, LIVING)
    await set_helper(hass, hm(10, 11, 0))
    await until(12, 5, 0)
    assert fake.calls == []                                       # active until 12:10:40
    await until(12, 15, 0)
    assert fake.calls == VACATE
```

  Re-anchor `tests/test_12_window_failures.py::test_t32_a_blocked_settle_is_not_a_stuck_clear_activity_on`: after
  `hass.states.async_set(KITCHEN, "on")`, replace `await clock(55 * MIN)` with a loop of 165 ×
  (`await clock(20, step=20)`; `await report(hass, KITCHEN)`). Comment it "held on and still reporting (D78)", and
  import `report` from `.conftest`. Its assertions stay.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_15_activity.py tests/test_12_window_failures.py -q`.
  Expected **FAIL** on Task 3's code:
  - T87 and T88d: the old label reads `occupied` only while now < *H*, so it reads `resting` at 09:55 and at 10:10;
  - T87b, T87c, T88b, T88c, T88f, T88e, RF1 and RF2: the old rule blocks every settle while any living sensor reads
    `on`.

  Expected **PASS** already: T87d, T88 and the re-anchored T32. They are guards; Task 8's mutations prove them.
  Record the actual pass/fail list.
- [ ] **Step 3: Implement.**
  - Add after `awake_minutes`:

```yaml
  # D78 (review N1): the latest bedroom on-edge. An off sensor counts from last_changed − 60 s (the Heiman holds on
  # ≥ 60 s after its last detection); any other state, unavailable included, counts at its last_changed (plan call 1)
  t_bed: >-
    {%- set ns = namespace(t=0) -%}
    {%- for s in expand(resting_sensors) -%}
      {%- if s.state == 'off' -%}
        {%- set ns.t = [ns.t, as_timestamp(s.last_changed) - 60] | max -%}
      {%- else -%}
        {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.t }}
```

  - Replace `activity_on` (and move it below `t_bed`; it must come before `settle_due`):

```yaml
  # D78: a living sensor is active while it reads on with a genuine re-report (≥ 5 s after its last change, P2) that
  # came after the last bedroom on-edge + 45 s and less than A ago; a re-report fires no trigger, so it is read here
  activity_on: >-
    {%- set ns = namespace(on=false) -%}
    {%- for s in expand(motion_sensors) -%}
      {%- set rep = as_timestamp(s.last_reported) -%}
      {%- if s.state == 'on' and rep - as_timestamp(s.last_changed) >= 5 and rep > t_bed + 45 and now_ts - rep < awake_minutes * 60 -%}
        {%- set ns.on = true -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.on }}
```

  - In the label step, replace the `label:` template with:

```yaml
          label: >-
            {%- set h = state_attr(vacancy_helper, 'timestamp') | float(0) -%}
            {%- if now().timestamp() < h or activity_on -%}occupied
            {%- else -%}{{ 'resting' if (persons_present or resting_recent) else 'vacant' }}{%- endif -%}
```

- [ ] **Step 4: Run the tests, then the full suite.** All pass under `flock`; ruff is clean. As in Task 3, any other
  failure is a defect to report, not a test to re-anchor.
- [ ] **Step 5: Commit.**

```bash
git add automation/cabin_auto_lock.yaml tests/test_15_activity.py tests/test_12_window_failures.py
git commit -m "feat(cabin-auto-lock): lazy living activity from last_reported, t_B from on-edges, label activity (W-5 D78, D87)"
```

---

### Task 5: R6 — the departure lock (D79–D85, K7–K17, K22)

**Why:** R-c, and the 11-16 incident: the door was free 11.5 h with nobody tracked on the site.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (the trigger list; the variables; the R6 *H* write; `policy`)
- Test: `tests/test_16_departure.py` (new)

**Interfaces:**
- Consumes: `persons_present`, `automation_age`, `now_ts`, `t_bed`, `activity_on`, `awake_minutes`.
- Produces:
  - the trigger `departure`;
  - the variables `load_ts`, `t_depart`, `departure_confirmed`, `motion_since_departure`, `switch_changed_ts`,
    `unlock_since_departure`, `departure_clear`, `r6_trigger`, `r6_lock`, `r6_cap` (all bool except the
    timestamps);
  - the action variables `h_exec` and `cap_ts`.

  Task 6 uses `r6_cap`, `cap_ts`, `departure_confirmed` and `departure_clear`.

- [ ] **Step 1: Write the failing tests** in the new `tests/test_16_departure.py`:

```python
"""W-5 R6 (D79–D85): once nobody tracked has been present for D, lock (vacant) unless something moved or unlocked
since the departure. Values: HYTTA, Joachim home and Lukas not_home unless a test says otherwise."""

import asyncio
from datetime import datetime, timezone

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed_exact

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, LUKAS, STATE, VACATE, arrive, at, helper_ts, hm,
                       open_data, put, reload_automation, report, restore_fresh)
from .fakes import LOCK, PASSAGE, SWITCH, TRIGGER, FakeTTLock

SITE = {"in_zones": ["zone.stabburet", "zone.home"]}


async def scene(hass, fake, freezer, policy, until, **overrides) -> None:
    """13:45 arrival (window live, door unlocked); living 13:49:30–13:50:00 (H 15:50)."""
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})
    await until(13, 45); await arrive(hass, fake)
    await until(13, 49, 30); await put(hass, LIVING, "on")
    await until(13, 50, 0); await put(hass, LIVING, "off")


def no_lock(fake) -> bool:
    return fake.calls_of("lock.lock") == []


async def test_t91_the_last_phone_leaves_and_r6_locks_d_later(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 5, 59)
    assert fake.calls == []                                       # the 14:05 tick is before t_d + D
    await until(14, 6, 0)                                         # the departure trigger (for: D), between ticks
    assert fake.calls == VACATE
    assert helper_ts(hass) == pytest.approx(hm(14, 6, 0), abs=1)
    assert hass.states.get(STATE).state == "vacant"


async def test_t91b_a_departure_timer_that_fires_early_still_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Plan call 2 (review m4): the for-timer runs on the loop's monotonic clock; when it fires while the wall clock
    still reads 14:05:59.6, the 1 s tolerance lets R6 lock instead of waiting for the 14:10 tick."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 5, 59)
    early = datetime.fromtimestamp(hm(14, 5, 59) + 0.6, tz=timezone.utc)
    freezer.move_to(early)                                        # now() reads 14:05:59.6 inside the run
    async_fire_time_changed_exact(hass, datetime.fromtimestamp(hm(14, 6, 0), tz=timezone.utc))   # fires the 14:06:00 timer
    for _ in range(20):
        await asyncio.sleep(0)
    assert fake.calls == VACATE


async def test_t92_a_flip_shorter_than_d_never_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 4, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0); await put(hass, JOACHIM, "home")       # the 14:05 tick fell inside the flip
    await until(14, 30, 0)
    assert fake.calls == []


async def test_t93b_a_sensor_turning_on_after_the_departure_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 1, 30); await put(hass, KITCHEN, "on")        # inside c, no report after it (lost idle)
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t93c_a_re_report_after_t_d_plus_c_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), initial={LIVING: "on"}, **HYTTA)   # stuck on, no reports
    await until(13, 45); await arrive(hass, fake)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 0); await report(hass, LIVING)             # someone moving under the lost idle
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t94_the_tail_of_his_way_out_does_not_cancel(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 0, 50); await put(hass, KITCHEN, "on")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 1, 22); await put(hass, KITCHEN, "off")      # within c of t_d
    await until(14, 5, 59)
    assert no_lock(fake)
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def the_11_16_departure(hass, fake, freezer, policy, until) -> None:
    """11-16 shape: a bedroom change at 09:00, living on from 09:00:30 and kitchen on from 09:34 (lost idles), their
    last reports at 10:40, departure 10:48:54."""
    freezer.move_to(at(8, 50))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(8, 55); await arrive(hass, fake)
    await until(8, 58, 0); await put(hass, BEDROOM, "on")
    await until(9, 0, 0); await put(hass, BEDROOM, "off")
    await until(9, 0, 30); await put(hass, LIVING, "on")
    await until(9, 34, 0); await put(hass, KITCHEN, "on")
    await until(10, 40, 0); await report(hass, LIVING); await report(hass, KITCHEN)
    await until(10, 48, 54); await put(hass, JOACHIM, "not_home")


async def test_t95_stuck_sensors_from_before_the_departure_do_not_cancel(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await the_11_16_departure(hass, fake, freezer, policy, until)
    await until(10, 53, 53)
    assert no_lock(fake)
    await until(10, 53, 54)
    assert fake.calls == VACATE                                   # 11-16 in the field: 23:59


async def test_t96_a_webhook_only_unlock_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # the lock entity stays unlocked (no change)
    await hass.async_block_till_done()
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t96b_a_poll_only_unlock_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); fake.set_lock_state("locked"); await hass.async_block_till_done()   # locked by hand, window live
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); fake.set_lock_state("unlocked"); await hass.async_block_till_done()  # a poll; no record
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t97_someone_else_tracked_present_means_no_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, LUKAS, "home")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 30, 0)
    assert no_lock(fake)


async def test_t98_an_unavailable_person_is_not_present(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, LUKAS, "unavailable")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t99_a_zone_outside_the_home_zone_is_a_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "Work", {"in_zones": ["zone.work"]})
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t100_an_on_site_zone_is_present(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "Stabburet", SITE)
    await until(14, 31, 0)
    assert no_lock(fake)


async def restart_nobody_home(hass, fake, policy, freezer) -> None:
    """The automation loads at 14:00:30 with nobody present; persons and sensors are restored at 14:00:33."""
    freezer.move_to(at(14, 0))
    await policy(grace=False, **HYTTA)
    fake.set_lock_state("unlocked")                               # occupied before the restart: the window is written
    await hass.async_block_till_done()


async def test_t101_after_a_restart_r6_waits_for_load_plus_120_s_plus_d(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_nobody_home(hass, fake, policy, freezer)
    await until(14, 0, 33)
    for entity, state in ((JOACHIM, "not_home"), (LUKAS, "not_home"), (KITCHEN, "off"), (LIVING, "off"), (BEDROOM, "off")):
        restore_fresh(hass, entity, state)
    await hass.async_block_till_done()
    fake.reset_calls()
    await until(14, 9, 59)
    assert no_lock(fake)                                    # t_d = load + 120 s = 14:02:30; + D = 14:07:30
    await until(14, 10, 0)
    assert fake.calls == VACATE


async def test_t101b_after_a_restart_motion_after_the_clamp_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_nobody_home(hass, fake, policy, freezer)
    await until(14, 0, 33)
    for entity, state in ((JOACHIM, "not_home"), (LUKAS, "not_home"), (KITCHEN, "off"), (LIVING, "off"), (BEDROOM, "off")):
        restore_fresh(hass, entity, state)
    await hass.async_block_till_done()
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    fake.reset_calls()
    await until(14, 30, 0)
    assert no_lock(fake)


async def test_t103_no_presence_entities_no_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, presence_entities=[])
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(15, 0, 0)
    assert no_lock(fake)
    assert helper_ts(hass) == hm(15, 50, 0)                       # living pushed by M, no cap


async def test_t104_a_bedroom_on_since_before_the_departure_is_no_evidence(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, BEDROOM, "on")        # H 14:10
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t104b_a_bedroom_on_edge_after_the_departure_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, BEDROOM, "on")         # H 14:17
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t105_r6_on_a_locked_door_with_no_window_makes_no_call(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == []
    assert hass.states.get(STATE).state == "vacant"


async def test_t106_a_co_revival_of_the_lock_is_not_an_unlock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0)
    for entity in (LOCK, SWITCH, PASSAGE, TRIGGER):               # one coordinator update: all unavailable
        hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done()
    await until(14, 6, 0)
    assert fake.calls == []                                       # "settle pending"
    await until(14, 8, 0)                                         # one coordinator update: all back
    fake.set_switch(True)
    fake.refresh_passage()
    hass.states.async_set(TRIGGER, "unlock by fingerprint")       # its old value, with a fresh last_changed
    fake.set_lock_state("unlocked")                               # last: the lock_available run sees the rest back
    await hass.async_block_till_done()
    await until(14, 10, 0)
    assert fake.calls == VACATE


async def test_t108_gps_attribute_updates_neither_fire_nor_restart_the_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    events = async_capture_events(hass, "automation_triggered")
    await scene(hass, fake, freezer, policy, until)
    events.clear()
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home", {"latitude": 1.0})
    for minute in range(2, 11):                                   # attribute-only updates every minute
        await until(14, minute, 0); await put(hass, JOACHIM, "not_home", {"latitude": 1.0 + minute / 1000})
        if minute == 6:
            assert fake.calls == VACATE                           # R6 at t_d + D, not restarted
    await until(14, 20, 0)
    runs = [e for e in events if JOACHIM in str(e.data.get("source", ""))]
    assert len(runs) == 2                                         # activity_presence at 14:01, departure at 14:06


async def test_t109_after_r6_an_arrival_opens_the_window_as_today(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE
    fake.reset_calls()
    await until(15, 0, 0)
    await put(hass, JOACHIM, "home")
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("15:00", "23:59", "wed")]


async def test_t110_night_then_r6_lock_once(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(22, 40))
    await policy(present=(JOACHIM,), night_enabled=True, night_time="23:00:00", **HYTTA)
    await until(22, 45); await arrive(hass, fake)
    await until(22, 49, 30); await put(hass, LIVING, "on")
    await until(22, 50, 0); await put(hass, LIVING, "off")
    await until(22, 58, 0); await put(hass, JOACHIM, "not_home")
    await until(23, 0, 0)
    assert fake.calls == VACATE                                   # R4
    await until(23, 3, 0)
    assert fake.calls == VACATE                                   # R6 finds nothing to do: one bolt, one clear


async def test_t113_d_0_locks_at_the_change_itself(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_delay=0)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    assert fake.calls == VACATE


async def test_t113b_d_0_a_one_minute_flip_also_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_delay=0)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, JOACHIM, "home")
    assert fake.calls == VACATE                                   # K8: the cost of option 3


async def test_t115_a_reload_defers_a_pending_departure_lock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P3: the reload loses the for-timer and clamps t_d to reload + 120 s = 14:06; R6 at the first tick ≥ 14:11, the
    14:15 tick. Without the clamp (t_d 14:01) it would lock at the 14:10 tick (review I2: a reload at 14:03 could not
    tell the two apart)."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 0); await reload_automation(hass)
    await until(14, 10, 0)
    assert no_lock(fake)
    await until(14, 14, 59)
    assert no_lock(fake)
    await until(14, 15, 0)
    assert fake.calls == VACATE


async def test_rf5_a_tracked_arrival_inside_d_cancels_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 5: Lukas (tracked, away since the setup) arrives while R6 is pending."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, LUKAS, "home")         # an arrival after 22 min: P, below H
    assert helper_ts(hass) == hm(15, 50, 0)
    await until(14, 30, 0)
    assert no_lock(fake)
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_16_departure.py -q`.
  Expected **FAIL**: every test that asserts a lock at a departure, namely T91, T91b, T94, T95, T98, T99, T101,
  T104, T106, T108, T109, T113, T113b and T115.

  Expected **PASS** already, because no R6 exists to cancel: T92, T93b, T93c, T96, T96b, T97, T100, T101b, T103,
  T104b, T105, T110 and RF5. Task 8's mutations prove them.
- [ ] **Step 3: Implement.**
  - Add the trigger after `activity_presence`:

```yaml
  - id: departure
    trigger: state
    entity_id: !input presence_entities
    to: null
    for:
      minutes: !input departure_delay
```

  - Add after `persons_present` (move `automation_age` up to here, unchanged, because the new variables read it):

```yaml
  automation_age: "{{ (now() - as_datetime(this.last_changed)).total_seconds() }}"
  load_ts: "{{ as_datetime(this.last_changed).timestamp() }}"
  # D83: the departure time; clamped so that states restored at a start or reload count for nothing
  t_depart: >-
    {%- set ns = namespace(t=load_ts + 120) -%}
    {%- for s in expand(presence_entities) -%}
      {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}
    {%- endfor -%}
    {{ ns.t }}
  # D79/D80/D85: nobody tracked present for D (1 s tolerance between the for-timer and now(), plan call 2)
  departure_confirmed: >-
    {{ presence_entities | count > 0 and not persons_present and automation_age >= 120
       and now_ts + 1 >= t_depart + departure_delay * 60 }}
```

  - Add after `activity_on`:

```yaml
  # D81: motion since the departure (c = 120 s); unavailable/unknown sensors give no evidence, a round trip does
  motion_since_departure: >-
    {%- set ns = namespace(hit=false) -%}
    {%- for s in expand(motion_sensors + resting_sensors) -%}
      {%- set lc = as_timestamp(s.last_changed) -%}
      {%- if s.state == 'on' and lc > t_depart -%}{%- set ns.hit = true -%}{%- endif -%}
      {%- if s.state in ['on', 'off'] and lc > t_depart + 120 -%}{%- set ns.hit = true -%}{%- endif -%}
    {%- endfor -%}
    {%- for s in expand(motion_sensors) -%}
      {%- if s.state == 'on' and as_timestamp(s.last_reported) > t_depart + 120 -%}{%- set ns.hit = true -%}{%- endif -%}
    {%- endfor -%}
    {{ ns.hit }}
  # D82: an unlock since the departure, from the trigger sensor (a) or the lock entity (b); a co-revival (within 5 s of
  # the auto-lock switch's last change) is neither
  switch_changed_ts: "{{ expand(auto_lock_switch) | map(attribute='last_changed') | map('as_timestamp') | first | default(0) }}"
  unlock_since_departure: >-
    {%- set ns = namespace(hit=false) -%}
    {%- for s in expand(last_trigger_sensor) -%}
      {%- set v = s.state | lower -%}
      {%- set t = as_timestamp(s.last_changed) -%}
      {%- if 'unlock' in v and not (v is search('fail|try to|expired|passage')) and t > t_depart and (t - switch_changed_ts) | abs > 5 -%}
        {%- set ns.hit = true -%}
      {%- endif -%}
    {%- endfor -%}
    {%- for s in expand(lock_entity) -%}
      {%- set t = as_timestamp(s.last_changed) -%}
      {%- if s.state == 'unlocked' and t > t_depart and (t - switch_changed_ts) | abs > 5 -%}
        {%- set ns.hit = true -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.hit }}
  departure_clear: "{{ not motion_since_departure and not unlock_since_departure }}"
  # D84: R6 runs on its own trigger, the tick and lock_available
  r6_trigger: "{{ trigger.id in ['departure', 'safety_net', 'lock_available'] }}"
  r6_lock: "{{ r6_trigger and departure_confirmed and departure_clear and departure_lock }}"
  r6_cap: "{{ r6_trigger and departure_confirmed and not (departure_clear and departure_lock) }}"
```

  - After the bedroom-pull `if:` (Task 3), add:

```yaml
  # ---- R6 (D84): a departure lock sets H := now ----
  - variables:
      h_exec: "{{ state_attr(vacancy_helper, 'timestamp') | float(0) }}"
      cap_ts: "{{ (now_ts + vacancy_delay * 60) | round(0, 'ceil') | int }}"
  - if:
      - condition: template
        value_template: "{{ helper_ok and r6_lock and h_exec > now_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ now_ts }}"
```

  - In `policy`, insert `{%- elif r6_lock -%}vacant` after the `night` branch and before `settle_due`.
- [ ] **Step 4: Run the tests, then the full suite.** All pass under `flock`; ruff is clean. If T108's count is not
  2, print `[e.data for e in events]` before changing anything. The count rests on two facts: HA describing a state
  trigger as `state of <entity>`, and `activity_presence` (which has `not_from`) ignoring attribute-only updates.
  Report what the run shows.
- [ ] **Step 5: Commit.**

```bash
git add automation/cabin_auto_lock.yaml tests/test_16_departure.py
git commit -m "feat(cabin-auto-lock): R6 departure lock — confirmed after D, cancelled by motion or an unlock since (W-5 D79–D85)"
```

---

### Task 6: The bound when R6 does not lock — *A* = V, the cap, the label's departure clause (D91, D87 part 2, D86)

**Why:** §3's anti-goal. Nothing may keep the door free longer than V once nobody tracked is present, and the label
must not show `occupied` or `resting` after he left.

**Files:**
- Modify: `automation/cabin_auto_lock.yaml` (`awake_minutes`, the cap write, the label)
- Test: `tests/test_17_departure_bound.py` (new)

**Interfaces:** Consumes: `departure_confirmed`, `departure_clear`, `r6_cap`, `h_exec` and `cap_ts` (Task 5).

- [ ] **Step 1: Write the failing tests** in the new `tests/test_17_departure_bound.py`:

```python
"""W-5 D91: once a departure is confirmed nothing keeps the door free longer than V; D87: the label reads vacant while
the departure is confirmed and clear. Values: HYTTA, Joachim home and Lukas (untracked) moving, unless stated."""

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm, put,
                       reload_automation, report, ticks)
from .fakes import FakeTTLock
from .test_16_departure import scene, the_11_16_departure


async def test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    await until(14, 3, 40); await put(hass, KITCHEN, "off")      # pushed by M (not yet confirmed)
    assert helper_ts(hass) == hm(16, 3, 40)
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)                       # the cap
    await until(14, 50, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 51, 0)
    assert fake.calls == VACATE


async def test_t95_label_vacant_after_the_departure_lock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N2: not occupied from the 10:40 reports, not resting from the 09:00 bedroom change."""
    await the_11_16_departure(hass, fake, freezer, policy, until)
    await until(10, 53, 54)
    assert hass.states.get(STATE).state == "vacant"
    for h, m in ticks(10, 55, 12, 0):
        await until(h, m)
        assert hass.states.get(STATE).state == "vacant", f"{h}:{m:02d}"


async def test_t102_departure_lock_off_still_caps(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_lock=False)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)
    await until(14, 50, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 51, 0)
    assert fake.calls == VACATE


async def test_t107_the_label_keeps_the_bedroom_window_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D86: an untracked sleeper keeps the label resting for M after the last bedroom change, not R."""
    freezer.move_to(at(9, 0))
    await policy(**{**HYTTA, "departure_lock": False})            # nobody tracked present
    await until(9, 20, 0); await put(hass, BEDROOM, "on")
    await until(9, 21, 6); await put(hass, BEDROOM, "off")
    await until(9, 40, 0)                                         # 18:54 after the change
    assert hass.states.get(STATE).state == "resting"


async def test_t111_an_untracked_occupant_after_the_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P1: the 14:03:32 push uses M (not yet confirmed), so H = 16:03:32; the cap at 14:06 sets 14:51:00."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 0, 30); await put(hass, KITCHEN, "on")       # Joachim
    await until(14, 0, 40); await put(hass, KITCHEN, "off")      # H 16:00:40
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")        # Lukas, untracked
    await until(14, 3, 32); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(16, 3, 32)
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)
    await until(14, 20, 0); await put(hass, KITCHEN, "on")
    await until(14, 20, 32); await put(hass, KITCHEN, "off")    # pushed by V now
    assert helper_ts(hass) == hm(15, 5, 32)
    await until(15, 5, 31)
    assert fake.calls_of("lock.lock") == []
    await until(15, 5, 32)
    assert fake.calls == VACATE


async def test_t112_after_a_confirmed_departure_activity_lasts_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(12, 50))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(12, 55); await arrive(hass, fake)                 # H 13:40
    await until(13, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(13, 2, 0); await put(hass, KITCHEN, "on")        # Lukas: R6 is cancelled at 13:05
    await until(13, 2, 32); await put(hass, KITCHEN, "off")
    await until(13, 5, 0)
    assert helper_ts(hass) == hm(13, 50, 0)
    await until(13, 50, 0)
    assert fake.calls == VACATE                                   # the bounded settle
    await until(13, 59, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # H 14:44 (U)
    await hass.async_block_till_done()
    fake.reset_calls()
    await until(14, 0, 0); await put(hass, LIVING, "on")         # A = V: H 14:45; the idle is lost
    await until(14, 10, 0); await report(hass, LIVING)           # active until 14:55, not 16:10
    await until(14, 54, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 55, 0)
    assert fake.calls == VACATE


async def test_t114_a_flip_with_motion_inside_keeps_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N3: A = V only once the departure is confirmed."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 4, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 30); await put(hass, KITCHEN, "on")
    await until(14, 5, 2); await put(hass, KITCHEN, "off")
    await until(14, 6, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == hm(16, 5, 2)


async def test_t116_a_reload_judges_a_cancelled_departure_afresh(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P3: t_d moves to reload + 120 s = 14:22; nothing has moved since, so R6 locks at the 14:30 tick, not at 14:51."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    await until(14, 3, 40); await put(hass, KITCHEN, "off")
    await until(14, 6, 0)
    assert helper_ts(hass) == hm(14, 51, 0)
    await until(14, 20, 0); await reload_automation(hass)
    await until(14, 29, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 30, 0)
    assert fake.calls == VACATE


async def test_t96c_a_cancelling_unlock_still_caps_h(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Spec T96's "the cap applies" (review m3): the 14:03 passcode unlock cancels R6, and H is capped at 14:51."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # H stays 15:50 (U ends 14:48)
    await hass.async_block_till_done()
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)


async def test_rf4_a_vanished_tracker_bounds_the_door_by_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 4: a removed person entity counts as not present. t_d does not move, so the living motion at 13:50
    counts as motion since; R6 is cancelled and the cap bounds the door to V."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); hass.states.async_remove(JOACHIM); await hass.async_block_till_done()
    await until(14, 5, 0)                                         # the tick: confirmed, cancelled, capped
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 50, 0)
    await until(14, 50, 0)
    assert fake.calls == VACATE
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_17_departure_bound.py -q`.
  - Expected **FAIL**:
    - T93, T96c, T102, T111, T112, T116 and RF4: there is no cap;
    - T95 label: it reads `occupied` from the 10:40 reports while *A* = M.
  - Expected **PASS** already: T107 and T114. Task 8's mutations prove them.
- [ ] **Step 3: Implement.**
  - `awake_minutes: "{{ vacancy_delay if departure_confirmed else motion_delay }}"`. Move it below
    `departure_confirmed`; `t_bed` and `activity_on` stay after it.
  - After the R6 *H* := now `if:`, add:

```yaml
  # ---- D91: a confirmed departure R6 does not lock caps H at now + V ----
  - if:
      - condition: template
        value_template: "{{ helper_ok and r6_cap and h_exec > cap_ts }}"
    then:
      - action: input_datetime.set_datetime
        target:
          entity_id: "{{ vacancy_helper }}"
        data:
          timestamp: "{{ cap_ts }}"
```

  - The label template becomes:

```yaml
          label: >-
            {%- set h = state_attr(vacancy_helper, 'timestamp') | float(0) -%}
            {%- if departure_confirmed and departure_clear -%}vacant
            {%- elif now().timestamp() < h or activity_on -%}occupied
            {%- else -%}{{ 'resting' if (persons_present or resting_recent) else 'vacant' }}{%- endif -%}
```

- [ ] **Step 4: Run the tests, then the full suite.** All pass under `flock`; ruff is clean. Existing tests run with
  both persons `not_home` and `departure_lock: False`. In them the cap and *A* = V (45 = M) change no outcome: no
  existing test holds *H* more than 45 min ahead after a confirmed departure. A failure here is a defect. Report it
  with the test's timeline before changing anything.
- [ ] **Step 5: Commit.**

```bash
git add automation/cabin_auto_lock.yaml tests/test_17_departure_bound.py
git commit -m "feat(cabin-auto-lock): bound the door by V after a confirmed departure; label vacant after a clear departure (W-5 D91, D87)"
```

---

### Task 7: README and blueprint description (§6)

**Files:**
- Modify: `README.md` (the cabin section), `automation/cabin_auto_lock.yaml` (`blueprint.description` only)
- Test: `tests/test_18_room_interface.py`

- [ ] **Step 1: Write the failing test** (append; add `REPO` to the module's `.conftest` import):

```python
def test_t118_readme_and_description_explain_rooms_and_departures() -> None:
    readme = (REPO / "README.md").read_text()
    for phrase in ("Awake delay (M)", "Resting delay (R)", "Departure delay (D)", "Vacancy delay (V)",
                   "Unlock delay (U)", "about 75 min", "2026-11-17-cabin-auto-lock-room-occupancy-design.md"):
        assert phrase in readme, phrase
    description = BLUEPRINT.read_text().split("  domain: automation")[0]
    assert "2026-11-17-cabin-auto-lock-room-occupancy-design.md" in description
    assert "departure" in description and "bedroom" in description
```

- [ ] **Step 2: Run it.** `uv run pytest tests/test_18_room_interface.py -q`. Expected: FAIL on `Awake delay (M)`.
- [ ] **Step 3: Write the text.**
  - In `README.md`, rewrite the state table's **Resting** and **Vacant** "When" cells:
    - Resting: "R minutes after the first bedroom motion, or M minutes after the last living-area motion, while
      someone is home or the bedroom was active".
    - Vacant: "D minutes after the last tracked phone left with nothing moving or unlocking inside; V minutes after
      the last motion with nobody home; at once on an explicit lock (keypad lock key, app, dashboard, voice); or at
      the night time".
  - Insert after the state table:

    > **Rooms and departures.** Kitchen or living-room motion means someone is up: the door stays free for the awake
    > delay M after the last such motion. The first bedroom motion after that brings the settle forward to R minutes
    > later; later bedroom motion never postpones it, and the next kitchen or living-room motion makes the cabin awake
    > again. A motion sensor that lost its idle and stays `on` keeps the door free only while it keeps reporting
    > motion, for at most M after its last report. When no tracked person has been on the site for the departure
    > delay D, and nothing moved and nobody unlocked inside since, the door locks and the window ends at once. If
    > something did move or unlock, someone untracked is probably inside: then nothing keeps the door free longer
    > than the vacancy delay V after the last motion. Only arrivals postpone the settle by P; departures, moves
    > between zones on the site and GPS jumps shorter than D do not. Every delay can be changed in the automation's
    > settings. Values of M below about 75 min risk locking the door on someone who sits still: a motion sensor can
    > stay silent for up to an hour while a person lies still a few metres away.

  - In the input table:
    - replace the `motion delay M / presence delay P` row with three rows:
      - `| Timers | Awake delay (M) / Vacancy delay (V) / Unlock delay (U) | 45 / 45 / 45 min | M while someone tracked is present; V once nobody is; U after an unlock |`
      - `| Timers | Resting delay (R) / presence delay P | 15 / 20 min | R after the first bedroom motion; P after an arrival |`
      - `| Departure | lock when everyone has left / Departure delay (D) | on / 5 min | 0 = at once |`
    - update the resting-sensors and presence rows to the input descriptions of Task 2 Step 4.
  - Extend "Design and decisions" with `docs/superpowers/specs/2026-11-17-cabin-auto-lock-room-occupancy-design.md`
    (rooms and departures).
  - In the blueprint `description`:
    - add after the VACANT sentence: "Kitchen or living-room motion keeps the door free for the awake delay; the
      first bedroom motion brings the settle forward to the resting delay; when the last tracked person has left for
      the departure delay with nothing moving inside, the door locks at once.";
    - add the new spec to the "Design and decisions" list.
- [ ] **Step 4: Run it.** The module passes; ruff is clean.
- [ ] **Step 5: Commit.**

```bash
git add README.md automation/cabin_auto_lock.yaml tests/test_18_room_interface.py
git commit -m "docs(cabin-auto-lock): README and description — rooms, departures, the M warning (W-5 §6)"
```

---

### Task 8: The mutation battery, each mutation killed by a named test (spec §7; review I2)

**Why:** his rule. A test that passes is not evidence; a test that fails when the code breaks is. Today's runner runs
the whole suite with `-x`, sends the output to `DEVNULL`, and counts any red run as a kill. So it cannot show which
test killed a mutation, and a fixture error or an unrelated failure would pass for a kill. Two of the first plan's
named killers were wrong (review I2):
- HA does not validate blueprint input values against their selectors (`BlueprintInputs.validate()` checks only for
  missing inputs; read in the installed HA's `components/blueprint/models.py`). So `min: 0` → `min: 1` is killed by
  T117, not by T113.
- T115's reload at 14:03 locked at 14:10 with or without the clamp. It now reloads at 14:04 (Task 5).

**Files:**
- Modify: `scripts/mutation_check.py`
- Test: `tests/test_32_mutation_check.py` (new)

**Interfaces:**
- Consumes: `--only` from Task 1.
- Produces:
  - `MUTATIONS` entries `(name, anchor, replacement)` (the 52 existing ones that name no killer) or
    `(name, anchor, replacement, killers)`, where `killers` is a tuple of pytest node ids;
  - `outcome(output: str) -> tuple[list[str], list[str]]`;
  - `judge(name: str, killers: list[str], rc: int | None, output: str) -> tuple[str, bool]`.

- [ ] **Step 1: Write the failing test** in the new `tests/test_32_mutation_check.py`:

```python
"""scripts/mutation_check.py: only a FAILED test is a kill, and with named killers only a named one (review I2)."""

import importlib.util
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("mutation_check", REPO / "scripts" / "mutation_check.py")
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)

SAMPLE = ("..F.F.E\n=========================== short test summary info ============================\n"
          "FAILED tests/test_16_departure.py::test_t91_x - assert [] == [('lock.lock', {})]\n"
          "FAILED tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60] - assert (1, 60) == (0, 60)\n"
          "ERROR tests/test_14_rooms.py::test_t80_y - AssertionError\n2 failed, 1 error in 3.21s\n")


def test_outcome_reads_pytests_short_summary() -> None:
    assert mc.outcome(SAMPLE) == (
        ["tests/test_16_departure.py::test_t91_x",
         "tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60]"],
        ["tests/test_14_rooms.py::test_t80_y"])


def test_a_named_killer_that_only_errors_is_not_a_kill() -> None:
    assert mc.judge("m", ["tests/test_14_rooms.py::test_t80_y"], 1, SAMPLE) == (
        "ERRORED   m: tests/test_14_rooms.py::test_t80_y", False)


def test_a_parametrized_named_killer_counts() -> None:
    verdict, kill = mc.judge("m", ["tests/test_18_room_interface.py::test_t117_delays"], 1, SAMPLE)
    assert kill
    assert verdict == "killed    m by tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60]"


def test_without_named_killers_the_first_failed_test_is_named() -> None:
    assert mc.judge("m", [], 1, SAMPLE)[0].startswith("killed    m by tests/test_16_departure.py::test_t91_x")


def test_a_green_run_survives_and_a_timeout_is_no_kill() -> None:
    assert mc.judge("m", ["tests/a.py::test_b"], 0, "1 passed") == ("SURVIVED  m (named: tests/a.py::test_b)", False)
    assert mc.judge("m", [], None, "") == ("TIMEOUT   m", False)
```

- [ ] **Step 2: Run it.** `uv run pytest tests/test_32_mutation_check.py -q`. Expected: FAIL (`AttributeError: module
  'mutation_check' has no attribute 'outcome'`).
- [ ] **Step 3: Rewrite the runner** (keep `--only`, the repo copy and the anchor check):

```python
SUMMARY = re.compile(r"^(FAILED|ERROR) (\S+)", re.M)


def outcome(output: str) -> tuple[list[str], list[str]]:
    """The node ids pytest's short summary (-rfE) lists as FAILED and as ERROR."""
    rows = SUMMARY.findall(output)
    return [t for kind, t in rows if kind == "FAILED"], [t for kind, t in rows if kind == "ERROR"]


def run_tests(repo_copy: pathlib.Path, killers: list[str]) -> tuple[int | None, str]:
    """pytest on the named killers, or on the whole suite with -x when none is named; None after 30 minutes."""
    args = [sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", *(killers or ["-x", "tests"])]
    try:
        done = subprocess.run(args, cwd=repo_copy, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        return None, ""
    return done.returncode, done.stdout + done.stderr


def judge(name: str, killers: list[str], rc: int | None, output: str) -> tuple[str, bool]:
    """The printed verdict, and whether it is a kill: only a FAILED test counts, and with named killers only a named one."""
    if rc is None:
        return f"TIMEOUT   {name}", False
    failed, errored = outcome(output)
    hits = [t for t in failed if not killers or any(t == k or t.startswith(k + "[") for k in killers)]
    if hits:
        return f"killed    {name} by {', '.join(hits if killers else hits[:1])}", True
    if rc == 0:
        return f"SURVIVED  {name}" + (f" (named: {', '.join(killers)})" if killers else ""), False
    return f"ERRORED   {name}: {', '.join(errored) or f'no FAILED test (exit {rc})'}", False
```

  `main()`:
  - Each entry unpacks as `name, anchor, replacement, *rest`, with `killers = list(rest[0]) if rest else []`.
  - **Baseline first:** run the union of all named killers on the unmutated copy. If it is not green, print
    `BASELINE RED` and the output's last 40 lines, and return 1: a kill is meaningless when the killer is already
    red.
  - Then, per mutation:
    - print `ANCHOR …` if the anchor is missing;
    - else write the mutant, `rc, out = run_tests(copy, killers)`, and print `judge(...)[0]`;
    - every non-kill is a problem.
  - Restore the blueprint after each mutation.
  - End with `all N mutations killed`, or with the problem lines and return 1.

- [ ] **Step 4: Name the killers of the two re-anchored mutations**, in place in `MUTATIONS`:

```python
    ("count resting sensors as activity",
     "{%- for s in expand(motion_sensors) -%}\n      {%- set rep",
     "{%- for s in expand(motion_sensors + resting_sensors) -%}\n      {%- set rep",
     ("tests/test_15_activity.py::test_t87d_a_bedroom_re_report_is_not_activity",)),
    ("push the timer on moves outside the site too",
     "{{ on_site.after and not on_site.before and on_site.away_s >= departure_delay * 60 }}",
     "{{ trigger.id == 'activity_presence' and on_site.away_s >= departure_delay * 60 }}",
     ("tests/test_02_timer.py::test_t5_moves_entirely_outside_the_site_never_push",)),
```

  "require the home state for a presence push (ignore nested zones)" keeps its anchor (`'zone.home' in (trigger.`),
  which is now in `arrival_push`. It names no killer, so the whole suite runs; the re-anchored nested-zone arrival
  test should be the one printed.
- [ ] **Step 5: Append the W-5 block** (50 entries). It has 46 rows from the spec plus the plan's RF1 and T88f
  guards, with I2's two corrections (50 = 46 + RF1 + T88f + the 2 new below; review n3 corrected "48 rows"):
  - "departure_delay 0 rejected by the selector" is now killed by T117;
  - two entries are new: "treated as at least 1" (T113, behavioural) and "drop the 1 s tolerance" (T91b, review m4).

```python
    # ---- W-5 rooms and departures (2026-11-17 spec §7); the fourth field names the test(s) that must fail ----
    ("living sensors push by R instead of A",
     "bed_veto) -%}{{ awake_minutes }}",
     "bed_veto) -%}{{ resting_delay }}",
     ("tests/test_14_rooms.py::test_t80_awake_after_kitchen_motion_keeps_the_door_free_for_m",)),
    ("the bedroom on-edge pushes with max instead of min",
     "pull_ts < (state_attr(vacancy_helper, 'timestamp') | float(0))",
     "pull_ts > (state_attr(vacancy_helper, 'timestamp') | float(0))",
     ("tests/test_14_rooms.py::test_t82_a_restless_night_never_extends_h", "tests/test_14_rooms.py::test_t83_the_bedroom_never_moves_an_earlier_h_later",)),
    ("drop the bedroom shortening",
     "\"{{ trigger.id == 'resting_motion' and event_is_fresh",
     "\"{{ false and trigger.id == 'resting_motion' and event_is_fresh",
     ("tests/test_14_rooms.py::test_t81_the_first_bedroom_motion_brings_the_settle_to_now_plus_r",)),
    ("the bedroom shortening also on off-edges",
     "    entity_id: !input resting_sensors\n    from: \"off\"\n    to: \"on\"\n",
     "    entity_id: !input resting_sensors\n    from: [\"on\", \"off\"]\n    to: [\"on\", \"off\"]\n",
     ("tests/test_14_rooms.py::test_t84b_a_bedroom_off_edge_does_nothing",)),
    ("drop the off-edge veto",
     "'activity_motion' and not (trigger.to_state.state == 'off' and bed_veto) -%}",
     "'activity_motion' -%}",
     ("tests/test_14_rooms.py::test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed",)),
    ("the veto counts any bedroom change",
     "{%- if s.state == 'on' and now_ts - as_timestamp(s.last_changed) < 45 -%}",
     "{%- if now_ts - as_timestamp(s.last_changed) < 45 -%}",
     ("tests/test_14_rooms.py::test_t84d_the_veto_needs_a_bedroom_on_edge_not_its_idle",)),
    ("veto window 0 s",
     "as_timestamp(s.last_changed) < 45 -%}",
     "as_timestamp(s.last_changed) < 0 -%}",
     ("tests/test_14_rooms.py::test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed",)),
    ("veto window unbounded",
     "and now_ts - as_timestamp(s.last_changed) < 45 -%}",
     " -%}",
     ("tests/test_14_rooms.py::test_t85_an_old_bedroom_on_edge_does_not_veto",)),
    ("the off-edge requires recent reports (the first draft's D73)",
     "not (trigger.to_state.state == 'off' and bed_veto)",
     "not (trigger.to_state.state == 'off' and (now_ts - as_timestamp(trigger.from_state.last_reported)) > 35)",
     ("tests/test_14_rooms.py::test_t86_an_off_edge_after_a_lost_idle_pushes", "tests/test_14_rooms.py::test_t84c_an_idle_after_a_long_silence_is_motion",)),
    ("drop the lazy activity",
     "{%- set ns.on = true -%}",
     "{%- set ns.on = false -%}",
     ("tests/test_15_activity.py::test_t87_the_11_17_morning_no_lock_while_he_is_up",)),
    ("activity ignores t_B + b",
     " and rep > t_bed + 45",
     "",
     ("tests/test_15_activity.py::test_t87b_a_report_before_bedtime_is_not_activity",)),
    ("activity measured from last_changed",
     "now_ts - rep < awake_minutes * 60",
     "now_ts - as_timestamp(s.last_changed) < awake_minutes * 60",
     ("tests/test_15_activity.py::test_t88b_activity_runs_a_from_the_last_report",)),
    ("an M cap on activity",
     "now_ts - rep < awake_minutes * 60 -%}",
     "now_ts - rep < awake_minutes * 60 and now_ts - as_timestamp(s.last_changed) < motion_delay * 60 -%}",
     ("tests/test_15_activity.py::test_t88_continuous_activity_longer_than_m_never_settles",)),
    ("activity drops the re-report test (a restored on counts)",
     "rep - as_timestamp(s.last_changed) >= 5 and ",
     "",
     ("tests/test_15_activity.py::test_t88c_a_restored_on_is_not_activity",)),
    ("activity counts a re-report within 5 s (P2)",
     "rep - as_timestamp(s.last_changed) >= 5",
     "rep - as_timestamp(s.last_changed) > 0",
     ("tests/test_15_activity.py::test_t88f_a_start_up_double_write_within_5_s_is_not_activity",)),
    ("activity clamps reports to the load time + 120 s (revision 2)",
     " and rep > t_bed + 45",
     " and rep > t_bed + 45 and rep > load_ts + 120",
     ("tests/test_15_activity.py::test_t88e_a_reload_keeps_earlier_reports",)),
    ("t_B uses the bedroom's off-edge",
     "as_timestamp(s.last_changed) - 60] | max -%}",
     "as_timestamp(s.last_changed)] | max -%}",
     ("tests/test_15_activity.py::test_t87c_getting_up_under_a_stuck_living_sensor",)),
    ("t_B ignores an unavailable bedroom sensor",
     "      {%- else -%}\n        {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}",
     "      {%- elif s.state == 'on' -%}\n        {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}",
     ("tests/test_15_activity.py::test_rf1_an_unavailable_bedroom_sensor_still_marks_bedtime",)),
    ("the label ignores a confirmed, clear departure",
     "{%- if departure_confirmed and departure_clear -%}vacant",
     "{%- if false -%}vacant",
     ("tests/test_17_departure_bound.py::test_t95_label_vacant_after_the_departure_lock",)),
    ("A = V as soon as nobody is present",
     "awake_minutes: \"{{ vacancy_delay if departure_confirmed else motion_delay }}\"",
     "awake_minutes: \"{{ vacancy_delay if not persons_present else motion_delay }}\"",
     ("tests/test_17_departure_bound.py::test_t114_a_flip_with_motion_inside_keeps_m",)),
    ("the label ignores activity",
     "{%- elif now().timestamp() < h or activity_on -%}occupied",
     "{%- elif now().timestamp() < h -%}occupied",
     ("tests/test_15_activity.py::test_t88d_the_label_reads_occupied_while_a_living_sensor_is_active",)),
    ("the unlock pushes by M",
     "{%- elif occupy_requested and operator_trusted -%}{{ unlock_delay }}",
     "{%- elif occupy_requested and operator_trusted -%}{{ motion_delay }}",
     ("tests/test_14_rooms.py::test_t89_an_unlock_pushes_by_u",)),
    ("on-site zone moves push P again",
     "{{ on_site.after and not on_site.before and on_site.away_s",
     "{{ on_site.after and on_site.away_s",
     ("tests/test_14_rooms.py::test_t90a_an_on_site_move_does_not_push",)),
    ("departures push P again",
     "{{ on_site.after and not on_site.before and on_site.away_s",
     "{{ on_site.after != on_site.before and on_site.away_s",
     ("tests/test_14_rooms.py::test_t90b_a_departure_does_not_push",)),
    ("arrivals do not push",
     "{{ on_site.after and not on_site.before and on_site.away_s >= departure_delay * 60 }}",
     "{{ false }}",
     ("tests/test_14_rooms.py::test_t90c_an_arrival_after_30_min_pushes_by_p",)),
    ("a return within D pushes",
     " and on_site.away_s >= departure_delay * 60 }}",
     " }}",
     ("tests/test_14_rooms.py::test_t90d_a_return_within_d_does_not_push",)),
    ("R6 ignores presence",
     "presence_entities | count > 0 and not persons_present and",
     "presence_entities | count > 0 and",
     ("tests/test_16_departure.py::test_t97_someone_else_tracked_present_means_no_r6", "tests/test_16_departure.py::test_rf5_a_tracked_arrival_inside_d_cancels_r6",)),
    ("R6 ignores D",
     "and now_ts + 1 >= t_depart + departure_delay * 60",
     "",
     ("tests/test_16_departure.py::test_t92_a_flip_shorter_than_d_never_locks",)),
    ("motion since drops the on-after-t_d clause",
     "{%- if s.state == 'on' and lc > t_depart -%}{%- set ns.hit = true -%}{%- endif -%}",
     "",
     ("tests/test_16_departure.py::test_t93b_a_sensor_turning_on_after_the_departure_cancels",)),
    ("motion since drops the on/off-after-t_d+c clause",
     "{%- if s.state in ['on', 'off'] and lc > t_depart + 120 -%}{%- set ns.hit = true -%}{%- endif -%}",
     "",
     ("tests/test_17_departure_bound.py::test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v",)),
    ("motion since drops c",
     "and lc > t_depart + 120 -%}",
     "and lc > t_depart -%}",
     ("tests/test_16_departure.py::test_t94_the_tail_of_his_way_out_does_not_cancel",)),
    ("motion since counts any on sensor",
     "{%- if s.state == 'on' and lc > t_depart -%}",
     "{%- if s.state == 'on' -%}",
     ("tests/test_16_departure.py::test_t95_stuck_sensors_from_before_the_departure_do_not_cancel",)),
    ("motion since ignores re-reports",
     "{%- if s.state == 'on' and as_timestamp(s.last_reported) > t_depart + 120 -%}",
     "{%- if false -%}",
     ("tests/test_16_departure.py::test_t93c_a_re_report_after_t_d_plus_c_cancels",)),
    ("drop D82 clause (a), the trigger sensor",
     "{%- if 'unlock' in v and",
     "{%- if false and 'unlock' in v and",
     ("tests/test_16_departure.py::test_t96_a_webhook_only_unlock_cancels",)),
    ("drop D82 clause (b), the lock entity",
     "{%- if s.state == 'unlocked' and t > t_depart",
     "{%- if false and s.state == 'unlocked' and t > t_depart",
     ("tests/test_16_departure.py::test_t96b_a_poll_only_unlock_cancels",)),
    ("drop the co-revival exclusion",
     " and (t - switch_changed_ts) | abs > 5 -%}",
     " -%}",
     ("tests/test_16_departure.py::test_t106_a_co_revival_of_the_lock_is_not_an_unlock",)),
    ("unavailable persons count as present",
     "{%- if s.state == 'home' or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     "{%- if s.state in ['home', 'unavailable', 'unknown'] or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     ("tests/test_16_departure.py::test_t98_an_unavailable_person_is_not_present",)),
    ("drop the load-time clamp of t_d",
     "namespace(t=load_ts + 120)",
     "namespace(t=0)",
     ("tests/test_17_departure_bound.py::test_t116_a_reload_judges_a_cancelled_departure_afresh", "tests/test_16_departure.py::test_t101_after_a_restart_r6_waits_for_load_plus_120_s_plus_d", "tests/test_16_departure.py::test_t115_a_reload_defers_a_pending_departure_lock",)),
    ("ignore departure_lock",
     "r6_lock: \"{{ r6_trigger and departure_confirmed and departure_clear and departure_lock }}\"",
     "r6_lock: \"{{ r6_trigger and departure_confirmed and departure_clear }}\"",
     ("tests/test_17_departure_bound.py::test_t102_departure_lock_off_still_caps",)),
    ("R6 runs with no presence entities",
     "{{ presence_entities | count > 0 and not persons_present",
     "{{ not persons_present",
     ("tests/test_16_departure.py::test_t103_no_presence_entities_no_r6",)),
    ("R6 does not set H := now",
     "value_template: \"{{ helper_ok and r6_lock and h_exec > now_ts }}\"",
     "value_template: \"{{ false }}\"",
     ("tests/test_16_departure.py::test_t91_the_last_phone_leaves_and_r6_locks_d_later",)),
    ("R6 only on the tick",
     "trigger.id in ['departure', 'safety_net', 'lock_available']",
     "trigger.id in ['safety_net', 'lock_available']",
     ("tests/test_16_departure.py::test_t91_the_last_phone_leaves_and_r6_locks_d_later",)),
    ("the departure trigger without to: null",
     "    to: null\n",
     "",
     ("tests/test_16_departure.py::test_t108_gps_attribute_updates_neither_fire_nor_restart_the_departure",)),
    ("drop the cap",
     "value_template: \"{{ helper_ok and r6_cap and h_exec > cap_ts }}\"",
     "value_template: \"{{ false }}\"",
     ("tests/test_17_departure_bound.py::test_t111_an_untracked_occupant_after_the_departure", "tests/test_17_departure_bound.py::test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v", "tests/test_17_departure_bound.py::test_t102_departure_lock_off_still_caps", "tests/test_17_departure_bound.py::test_t96c_a_cancelling_unlock_still_caps_h",)),
    ("living pushes use M while nobody is tracked present",
     "awake_minutes: \"{{ vacancy_delay if departure_confirmed else motion_delay }}\"",
     "awake_minutes: \"{{ motion_delay }}\"",
     ("tests/test_17_departure_bound.py::test_t111_an_untracked_occupant_after_the_departure",)),
    ("the activity window ignores presence (always M)",
     "now_ts - rep < awake_minutes * 60",
     "now_ts - rep < motion_delay * 60",
     ("tests/test_17_departure_bound.py::test_t112_after_a_confirmed_departure_activity_lasts_v",)),
    ("departure_delay 0 rejected by the selector",
     "              min: 0\n              max: 60\n",
     "              min: 1\n              max: 60\n",
     ("tests/test_18_room_interface.py::test_t117_delays_have_the_spec_ranges_and_defaults",)),
    ("resting_recent uses R",
     "(now() - s.last_changed).total_seconds() < motion_delay * 60) -%}",
     "(now() - s.last_changed).total_seconds() < resting_delay * 60) -%}",
     ("tests/test_17_departure_bound.py::test_t107_the_label_keeps_the_bedroom_window_m",)),
    ("departure_delay treated as at least 1 (behavioural)",
     "now_ts + 1 >= t_depart + departure_delay * 60",
     "now_ts + 1 >= t_depart + ([departure_delay, 1] | max) * 60",
     ("tests/test_16_departure.py::test_t113_d_0_locks_at_the_change_itself", "tests/test_16_departure.py::test_t113b_d_0_a_one_minute_flip_also_locks",)),
    ("drop the 1 s tolerance (plan call 2)",
     "now_ts + 1 >= t_depart",
     "now_ts >= t_depart",
     ("tests/test_16_departure.py::test_t91b_a_departure_timer_that_fires_early_still_locks",)),
]
```

  Two spec rows add no entry, because their edit is already in the list:
  - "R6 counts only the state `home` as present" is the existing "count only the home state as present", which names
    no killer. T100 now kills it too.
  - RF5's guard is "R6 ignores presence", which names both T97 and RF5.
  Also give Task 1b's four D94 entries their named killers (append the fourth field):
  - "D94: the clear keeps continue_on_error" → `tests/test_11_day_window.py::test_t50b_a_settled_cabin_whose_clear_raised_gets_no_renewal`,
    `tests/test_12_window_failures.py::test_t32_a_persistently_raising_clear_is_reported_after_five_minutes`,
    `tests/test_12_window_failures.py::test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried`,
    `tests/test_12_window_failures.py::test_t121_a_clear_that_raises_while_the_window_is_already_off`,
    `tests/test_12_window_failures.py::test_t123_gateway_offline_the_bolt_and_the_clear_both_raise`;
  - "D94: the stuck-clear message never names the open bolt" →
    `tests/test_12_window_failures.py::test_t123_gateway_offline_the_bolt_and_the_clear_both_raise`;
  - "D94: the stuck-clear message names the bolt even when it is locked" →
    `tests/test_12_window_failures.py::test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried`;
  - "D94: the arrival write keeps continue_on_error" →
    `tests/test_12_window_failures.py::test_t31_a_raising_arrival_write_is_repaired_by_the_tick_with_a_notification`,
    `tests/test_12_window_failures.py::test_t119_a_home_assistant_error_at_the_arrival_write_ends_the_run`.

  **Carried from re-review 3cccfaa (checked against the code in the build's pre-flight; both hold):**
  - **n1:** an unnamed entry runs the whole suite with `-x`; a mutant killed only by the `policy` fixture's teardown
    asserts (`tests/conftest.py` 235–236: the D32 disarm and the D43/D46 live writes) shows as an ERROR row, which
    `judge()` would call ERRORED. Count a teardown error whose `E   AssertionError:` line (in the ERRORS section; the
    `-rfE` summary row is cut to the terminal width) carries either of those two messages as a kill, and add a SAMPLE
    row with that real output shape to `tests/test_32_mutation_check.py`.
  - **n2:** before the unnamed entries, run the whole suite once on the real blueprint and require it green
    (`BASELINE RED` otherwise), so one red test cannot count as 52 kills.
- [ ] **Step 6: Run the unit test, then the battery** in the background (108 mutations):

```bash
uv run pytest tests/test_32_mutation_check.py -q
flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run python scripts/mutation_check.py > <scratchpad>/mutations.txt 2>&1
```

  Expected:
  - the unit test passes;
  - no `BASELINE RED`, `ANCHOR`, `SURVIVED`, `ERRORED` or `TIMEOUT` line;
  - 56 `killed … by tests/…` lines that name their killers (50 W-5 + 2 re-anchored + 4 D94), plus 52 that name the
    first failing test of the whole suite;
  - the last line `all 108 mutations killed`.

  If a problem line appears:
  - **SURVIVED:** the named test is missing or too weak. Strengthen it: red against the mutant first (re-run with
    `--only "<name>"`), then green on the real blueprint. Then re-run the battery.
  - **ERRORED:** the named test errors instead of failing on its assertion, for example the fixture or teardown.
    Find out why before counting anything.
  - **ANCHOR:** the implementation drifted from the plan's YAML. Fix the anchor to the implemented text only when
    the implemented text is behaviour-equivalent; otherwise fix the code.
  - **Another test kills an unnamed entry than expected:** that is fine, and the output records it.
- [ ] **Step 7: Commit** the script and its test. Put the battery's summary (the kill count and any line that is not
  a kill) in the message.

```bash
git add scripts/mutation_check.py tests/test_32_mutation_check.py
git commit -m "test(cabin-auto-lock): W-5 mutation battery with named killers — 50 new, 2 re-anchored, 4 D94 named, all 108 killed"
```

---

### Task 9: The field instrument for B26 (D89)

**Why:** B26's measures (a) and (c) are the success measures. They must be computable from saved, read-only data,
without locations in the repository or the scratchpad.

**Files:**
- Modify: `scripts/cabin_field/fetch.py`
- Create: `scripts/cabin_field/occupancy.py`
- Test: `tests/test_31_cabin_field_occupancy.py` (new); `tests/test_30_cabin_field_week.py` must stay green.

**Interfaces:**
- `fetch.py`:
  - `HA = "https://lav918-1.kgv14.dev"` (memory: :8123 times out from the laptop);
  - `PERSONS = ["person.lav918", "person.lukas_alexander"]`;
  - new kind `presence` (`fetch.py presence OUT.json START END`) calling
    `presence(start: str, end: str) -> list[list[dict]]`. It reads the history of `PERSONS` **with** attributes and
    returns per series only `{"entity_id", "state", "last_changed", "on_site"}`, where
    `on_site = state == "home" or "zone.home" in attributes.in_zones`. No coordinate or other attribute is kept.
- `occupancy.py`:
  - `analyse(history: list, presence: list, m: float = 120, r: float = 15, d: float = 5, v: float = 45, tz=OSLO) ->
    dict`;
  - `main()`: `uv run python scripts/cabin_field/occupancy.py HISTORY.json PRESENCE.json [--m 120 --r 15 --d 5
    --v 45]`. It prints a JSON report and returns 2 with `ERROR:` on stderr when the label, the lock or a motion
    series is missing.
  - Entity ids are module constants: `LABEL = "input_select.hytta_state"`, `LOCK = "lock.joachim_cabin"`,
    `PASSAGE = "binary_sensor.joachim_cabin_passage_mode"`, `H = "input_datetime.hytta_vacancy_not_before"`,
    `LIVING = [kitchen, living room]` and `BEDROOM = [bedroom]` (the ids in `fetch.ENTITIES`).
  - Result keys:
    - `"a_settles_while_awake"` (list of ISO times);
    - `"b_departures"` (a list of `{"t_d", "outcome": "locked"|"cancelled"|"returned", "at", "cause":
      "motion"|"round_trip"|"unlock"|None, "false_lock_candidate": bool}`);
    - `"c_free_while_away_s"` (a list of `{"t_d", "seconds"}`);
    - `"d_stale_settles"` (a list of `{"at", "sensor", "on_since"}`);
    - `"e_shortenings"` (a list of `{"at", "spill_candidate": bool}`);
    - `"e_spill_candidates_per_week"` (`{"YYYY-Www": n}`).
- Definitions (the recorder has no `last_reported`, so reports are invisible here; the report says so):
  - **settle:** the label changes from `occupied` to `resting` or `vacant`.
  - **(a):** a settle at *t* while someone is `on_site`, where the last living on/off transition before *t* is less
    than *m* min before *t* and later than the last bedroom on-edge before *t* + 45 s.
  - **departure *t_d*:** the change after which no person is `on_site`, lasting ≥ *d* min (shorter: outcome
    `returned`).
    - `locked`: the lock changes to `locked`, or the passage sensor to `off`, within [*t_d* + *d*, *t_d* + *d* +
      6 min] while nobody is on site; `at` is that time.
    - Otherwise `cancelled`, with `cause` the earliest evidence after *t_d*:
      - `unlock`: the lock changes to `unlocked`;
      - `round_trip`: a motion sensor changes from `unavailable`/`unknown` to `on`/`off` after *t_d* + 120 s;
      - `motion`: an on-edge after *t_d*, or an on/off change after *t_d* + 120 s.
    - `false_lock_candidate`: `locked`, then a motion on-edge before the next `unlocked` and before someone is on
      site again.
  - **(c):** per departure, until someone is on site again, the seconds during which the lock read `unlocked` or the
    passage sensor `on`.
  - **(d):** per settle, every living sensor reading `on` with `last_changed` more than *m* min before the settle.
  - **(e):** a bedroom on-edge at *t* where the *H* helper changes within [*t*, *t* + 5 s] to an earlier time than
    its value before. *H* is parsed from the state string `YYYY-MM-DD HH:MM:SS` as a *tz* local time. It is a
    `spill_candidate` if a living on/off transition follows within *r* min with no other bedroom on-edge in between.
    Count per ISO week of *t*.

- [ ] **Step 1: Write the failing tests** in `tests/test_31_cabin_field_occupancy.py`. Load the modules as
  `test_30` does, and build histories with a `series(eid, [(utc(17, hh, mm, ss), state), …])` helper (`utc()` as in
  `test_30`, for 2026-10-17 Oslo):
  - `test_a_counts_a_settle_less_than_m_after_living_motion_while_present`:
    - Joachim `on_site` all day; kitchen `on` 10:00:00, `off` 10:00:40;
    - the label `occupied` → `resting` at 11:00:00 (60 min < 120): `a_settles_while_awake == [11:00:00]`;
    - the same with a bedroom on-edge at 10:30:00 before the settle: `[]`.
  - `test_b_classifies_locked_cancelled_and_returned_departures`:
    - departure 14:01:00, lock `locked` at 14:06:01: `locked`, `at` 14:06:01;
    - departure 16:00:00, kitchen `on` at 16:03:00, no lock: `cancelled`, cause `motion`;
    - departure 18:00:00, back at 18:02:00: `returned`;
    - departure 20:00:00, kitchen `unavailable` → `off` at 20:04:00: `cancelled`, cause `round_trip`;
    - departure 21:00:00, lock `unlocked` at 21:02:00: `cancelled`, cause `unlock`.
  - `test_b_flags_motion_after_an_r6_lock_without_an_unlock`: the 14:01 departure locked at 14:06:01, kitchen `on`
    at 14:30: `false_lock_candidate is True`.
  - `test_c_measures_the_door_free_while_nobody_is_on_site`: lock `unlocked` from 09:31 until 23:59, departure
    10:48:54, back 22:21:53. The result is 41 579 s (the 11-16 incident's 11.5 h).
  - `test_d_names_a_stale_living_sensor_at_a_settle`: living `on` since 09:00, a settle at 12:00 → one entry with
    `on_since` 09:00.
  - `test_e_marks_a_spill_candidate`:
    - bedroom on 22:00:00; *H* `2026-10-18 00:00:00` → `2026-10-17 22:15:00` at 22:00:01;
    - living `off` at 22:05:00: one shortening with `spill_candidate is True` and one candidate in week
      `2026-W42`;
    - with a second bedroom on-edge at 22:03:00: `spill_candidate is False`.
  - `test_fetch_presence_keeps_only_the_on_site_flag(monkeypatch)`:
    - `urlopen` returns two rows with `latitude`, `longitude`, `gps_accuracy`, `in_zones` (one with `zone.home`);
    - each output row's keys are exactly `{"entity_id", "state", "last_changed", "on_site"}`, and `on_site` is
      `[True, False]`;
    - the request URL starts with `https://lav918-1.kgv14.dev/`.
  - `test_occupancy_refuses_a_history_without_the_label`: `main()` returns 2 with one `ERROR:` line on stderr.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_31_cabin_field_occupancy.py -q`. Expected: FAIL
  (`occupancy.py` does not exist; `presence` is not defined).
- [ ] **Step 3: Implement** `fetch.presence`, the `presence` kind in `fetch.main`, `HA`, and `occupancy.py` per the
  definitions. The module docstring states:
  - each metric, with its blind spots: reports are invisible, and a settle is read from the label;
  - that the data are read-only;
  - that the presence file holds no coordinates.
- [ ] **Step 4: Run them and `test_30`.** `uv run pytest tests/test_31_cabin_field_occupancy.py
  tests/test_30_cabin_field_week.py -q`: all pass; ruff is clean.
- [ ] **Step 5: Commit.**

```bash
git add scripts/cabin_field/fetch.py scripts/cabin_field/occupancy.py tests/test_31_cabin_field_occupancy.py
git commit -m "feat(cabin-field): B26 occupancy metrics (a)–(e) from recorder data; presence as an on-site flag only (W-5 D89)"
```

---

### Task 10: Whole-branch review, fix wave, merge `master` in (controller)

- [ ] **Step 1:** Run a whole-branch review of `git diff master...HEAD` against the spec and this plan's Global
  Constraints, with a fresh reviewer. Name the four plan calls for explicit review.
- [ ] **Step 2:** Run one fix wave for the adopted findings, writing a test first for each behaviour change. Then run
  a scoped re-review.
- [ ] **Step 3:** Merge `master` into the branch. If W-3's amendment 3 (`feat/cabin-lock-amendment-3`) has landed,
  this is where the two meet (spec §9):
  - adapt this branch to master's shape;
  - W-3's revival arrival pushes through R1, which is U here;
  - keep D82's co-revival rule for W-3's webhook revival.

  Then re-run `uv run ruff check .`, the full suite and the mutation battery under `flock`; all must be green.
- [ ] **Step 4:** Hand the branch to Joachim through the orchestrator for review and merge-out. **Do not merge into
  `master`.** Report:
  - the head commit;
  - the test count and the mutation count;
  - the review findings and their resolutions;
  - the four plan calls.

---

### Task 11: Gate before deploy — B19, the V22 walk test (D93; hard gate)

**Why:** with R = 15, a false bedroom onset is a 15-min fuse on someone sitting still (K21). The guard against it is
the sensor's view, not logic. **Task 12 does not start until B19 is recorded as PASS.**

- [ ] **Step 1:** Through the orchestrator, ask Joachim (at the cabin) for a 15-minute slot. The steps:
  1. walk past the bedroom door along his usual path between the kitchen, the living room and the front door, three
     times;
  2. sit on the sofa and in the kitchen for 5 min each, moving normally.

  He sends the start and end times.
- [ ] **Step 2:** Pull the window read-only:
  `uv run python scripts/cabin_field/fetch.py history <scratchpad>/b19.json <start> <end>` (HTTPS since Task 9).
  List every state change of `binary_sensor.bedroom_motion_sensor_motion_detection` in the window.
- [ ] **Step 3: Verdict.**
  - **PASS:** zero bedroom on-edges in the window. Record the evidence (the times and the entity's rows) in the
    deploy record of Task 12.
  - **FAIL:** stop. Report each on-edge with its time and the step he was doing. The fix is the sensor's aim or
    placement (W-6, with Joachim), then B19 again. Never deploy past a FAIL.

---

### Task 12: Deploy to Hytta (controller; only on Joachim's explicit deploy go; B19 PASS recorded)

**Why:** spec §8, deploy steps 1–3. Never half-complete: the same three-script shape as the amendment-2 deploy, whose
scripts were dry-run in 20 failure scenarios.

- [ ] **Step 0: Ask for his deploy go** (review I3). His merge-out is a code decision, not a go to change the door's
  behaviour at the cabin. Through the orchestrator, send him one pick-one question carrying:
  - the B19 evidence (Task 11);
  - the merge commit;
  - the instance values (M 120, V 45, U 45, R 15, D 5, P 20, departure lock on);
  - what changes at the door: the lock 5 min after the last phone leaves, and 15 min after he goes to bed.

  The options are "deploy now" and "not yet". Do nothing on the Pi, not even the preflight, until he answers "deploy
  now".

- [ ] **Step 1: Write the four scripts** to this session's scratchpad. Copy them verbatim from
  `docs/superpowers/plans/2026-10-15-cabin-auto-lock-day-window.md`, Task 7 Step 1 (`deploy_preflight.sh`,
  `deploy_stage.sh`, `deploy_apply.sh`, `deploy_rollback.sh`), with exactly these changes:
  - `HA=https://lav918-1.kgv14.dev` in preflight, apply and rollback (the HA API answers only there).
  - Preflight also prints:
    - the HA version: `curl -sf --max-time 20 -H "Authorization: Bearer $TOK" "$HA/api/config" | python3 -c
      'import sys, json; print("version", json.load(sys.stdin)["version"])'`;
    - the states and `last_changed` of `person.lav918`, `person.lukas_alexander` and the three motion sensors (add
      them to the `for e in …` list).
  - Stage's Python, instead of popping `passage_slack`:

```python
inst["use_blueprint"]["input"].update({
    "motion_delay": 120, "vacancy_delay": 45, "unlock_delay": 45, "resting_delay": 15,
    "departure_lock": True, "departure_delay": 5, "presence_delay": 20,
})
inst["description"] = ("Blueprint jmgiaever/cabin_auto_lock.yaml — spec "
                       "docs/superpowers/specs/2026-11-17-cabin-auto-lock-room-occupancy-design.md")
yaml.safe_dump(autos, open(P, "w"), allow_unicode=True, sort_keys=False)
print("instance inputs:", {k: inst["use_blueprint"]["input"][k] for k in sorted(inst["use_blueprint"]["input"])
                           if k.endswith("_delay") or k == "departure_lock"})
```

  - Every comment saying "Amendment 2" names "W-5 (room occupancy)".

  Lint: `shellcheck -S warning <the four files>` prints nothing.
- [ ] **Step 2: SSH master.** Run `ssh -S ~/.ssh/cm/lav918-d -O check giaever-online@192.168.254.254`. If it is
  dead, offer Joachim via chim `offer_command` (one YubiKey touch):
  `ssh -fNM -S ~/.ssh/cm/lav918-d -o IdentityAgent=none -o IdentitiesOnly=yes -o PreferredAuthentications=publickey -o ControlPersist=yes -o ServerAliveInterval=30 -i ~/.ssh/id_ed25519_sk giaever-online@192.168.254.254`.
  Gate every later use on the check with `&&`, never `;`.
- [ ] **Step 3: Preflight (read-only).** Run `bash <scratchpad>/deploy_preflight.sh`. Expected:
  - `## master` clean at the merge commit he named;
  - `Master running`;
  - the door entities are not `unavailable`; the helpers are present; the automation is `on`;
  - the instance inputs are printed;
  - the version is `2026.11.1`. If it is newer, **stop**. Report through the orchestrator: the harness pin (D88)
    must follow the cabin and the suite must be re-run on it before the deploy.

  Record *W*, *H*, the door, the persons, the sensors and the inputs in the deploy record. B25 restores from them.
  Prefer a moment with the cabin settled (*W* = `2000-01-01 00:00:00`).
- [ ] **Step 4: Stage (nothing applied).** Run
  `bash <scratchpad>/deploy_stage.sh ~/Development/jmgiaever/home-assistant-blueprints/automation/cabin_auto_lock.yaml`
  with a Bash timeout of 600000 ms. Expected:
  - `STAMP=…`;
  - equal hashes;
  - `instance inputs:` shows the seven values above;
  - no new `check_config` problems;
  - `STAGED OK`.

  On `FAILED; RESTORED` stop and report. On `RESTORE FAILED` reload nothing, and run the rollback as soon as the
  master is back. If you stop after `STAGED OK`, run `deploy_rollback.sh <STAMP>`.
- [ ] **Step 5: Apply.** Run `bash <scratchpad>/deploy_apply.sh <STAMP>` (timeout 600000 ms). Expected:
  - `automation: on …`;
  - `automation re-created by the reload: True`;
  - no new log lines;
  - the door entities unchanged across the reload;
  - `APPLIED OK`.

  Act on `STOPPED before the reload`, `CHECK FAILED`, `ROLLED BACK`, `ROLLBACK INCOMPLETE` or `ROLLBACK FAILED at
  line N` exactly as in the amendment-2 plan, Task 7 Step 4.
- [ ] **Step 6: Record the deploy** in `docs/superpowers/acceptance/<deploy date>-cabin-auto-lock-room-occupancy.md`:
  - the B19 evidence;
  - the blueprint sha256, the merge commit and the stamp;
  - the times and the preflight state;
  - the HA version.

  Commit it with `docs(cabin-auto-lock): room-occupancy deploy record`.

---

### Task 13: Acceptance B20–B25, field fortnight B26 (controller; Joachim at the cabin for B20–B23)

**Setup:**
- Temporary values for each check: a copy of `deploy_stage.sh` whose Python sets only the keys the check names. Run
  it, apply with `deploy_apply.sh` and the new stamp, and confirm the values in a trace.
- **Every apply re-creates the automation** (review m2; plan call 4). That clamps *t_d* to apply + 120 s and blocks
  settles for 120 s. Record each apply time, and start each check **at least 2 min after its apply**. In B22 he
  leaves the home zone no earlier than apply + 2 min, or "within D + 1 min" fails for a harness reason.
- **B26 (a) and (d) see no re-reports** (plan call 5). For each (a) or (d) candidate, read the sensors'
  `last_reported_ts` around it with a read-only recorder query on the Pi, or from W-6's journal. Report any candidate
  that neither source covers as not verified.
- The HA side: `fetch.py history` and the automation traces. The instance keeps only 5 traces, so pull each check's
  trace (WebSocket `trace/list`, `trace/get`) within a minute.
- Outputs go to this session's scratchpad, never into the repository.

| # | Check | Temporary values | Expected (report the measured numbers) |
|---|---|---|---|
| B20 | Awake: move in the kitchen, then sit still in the living room out of the sensor's view | M = 10, U = 2 | no settle before the last living transition + 10 min; the settle (resting, bolt, clear) at it |
| B21 | Resting: kitchen, then into the bedroom and lie still; turn over after 2 min; then from the living room walk past the bedroom door and sit still on the sofa | M = 30, R = 3 | the lock at the first bedroom on-edge + 3 min, not later; the walk-past makes no bedroom on-edge (else V22 failed: stop) |
| B22 | Departure: door unlocked with a live window; he leaves the home zone by car; nobody inside | D = 5 | `lock.lock` + clear within D + 1 min of HA's departure record; label `vacant`; note the lag between the last living transition and the departure record (V25) |
| B23 | Departure cancelled: a second person without a tracked phone stays and moves in the kitchen | D = 5, V = 45 | no R6 lock; *H* ≤ the cap; the settle V after their last motion |
| B24 | Stuck sensor | — | not provoked; inspected in B26 (d) |
| B25 | Restore M 120, V 45, U 45, R 15, D 5, P 20, `departure_lock` on | — | confirmed in a trace |
| B26 | Field fortnight from the day after B25: `fetch.py history` and `fetch.py presence` for the 14 days, then `uv run python scripts/cabin_field/occupancy.py HISTORY.json PRESENCE.json` | — | (a) **0** settles while he was up. (b) R6 locks and cancellations with causes; every false-lock candidate inspected. (c) per departure ≤ D + 5 min, or V after the last motion when cancelled (11-16: 11.5 h). (d) stale settles listed. (e) shortenings and spill candidates; **more than 2 in any week reopens the guard question (D74, D93) with Joachim**, via the orchestrator |

Report every number measured; report anything not measured as not verified. Record the results in the Task 12 file
and commit:
- `docs(cabin-auto-lock): room-occupancy acceptance B20–B25`;
- later, `… field fortnight B26`.

---

## Appendix — spec coverage map

| Spec | Task | Where |
|---|---|---|
| D70 numbering, D71 approach A | all | one helper *H*; no new helper |
| D72 M awake, Hytta 120 | 2, 3, 12 | `motion_delay` "Awake delay (M)"; `push_delay_minutes`; T80, T80b (P4); deploy inputs |
| D73 off-edge veto, b = 45 s | 3 | `bed_veto`; T84, T84b–d, T85, T86, RF3 |
| D74 bedroom min, R | 2, 3 | `resting_motion`, the pull; T81–T83 |
| D75 "as long as I'm in the bedroom" | 3, 4 | edges and re-reports end it; T87, T87c |
| D76 U | 2, 3 | `unlock_delay`; T89; `test_t5_unlock_pushes_by_u` |
| D77 arrivals only | 3 | `arrival_push`; T90a–d; re-anchored `test_02`, `test_05`, `test_08` |
| D78 lazy activity, t_B, P2 | 4 | `t_bed`, `activity_on`; T87–T88f, RF1, RF2; re-anchored T32 |
| D79–D85 R6 | 5 | `departure` trigger; `t_depart` … `r6_cap`; T91–T110, T113, T115, RF5 |
| D86 class window M | 6 | `resting_recent` unchanged; T107 |
| D87 label | 4, 6 | the label template; T88d, T95 label |
| D88 harness | 1, 2 | the pin; the conftest helpers; `departure_lock: False` default |
| D89 acceptance | 9, 13 | `occupancy.py`; B20–B26 |
| D90 out of scope | — | nothing built |
| D91 V bound | 6 | `awake_minutes`, the cap; T93, T102, T111, T112, T114, T116, RF4 |
| D92 amended decisions | 7 | README and description |
| D93, V22 gate | 11 | B19 before Task 12 |
| §6 interface | 2, 7 | inputs, descriptions, README; T117, T118 |
| §7 tests and mutations | 3–8 | T80–T116, RF1–RF5; `scripts/mutation_check.py` (108, each new one with a named killer) |
| §8 deploy and acceptance | 11–13 | B19–B26 |
| a3f0007 P1, P2, P3 | 6, 4, 5–6 | T111's H 16:03:32; `>= 5` and T88c/T88f; T115, T116 and the K24 note |
| W-6 P4 | 2, 3, 7 | T80b; the M description and README warning |
| Q4 (D = 5) | 2, 12 | input default and the Hytta value; spec f7a2a50 |

## Plan review, 2026-11-18 (slot 4, review/w5-plan 7640ca9, verdict approve with changes): finding → change

I checked each finding against the code before changing anything:
- I1: in the installed HA's `core.py`, a same-state write sets `old_state.last_reported = now` on the existing
  object.
- I2: `components/blueprint/models.py` `BlueprintInputs.validate()` checks only for missing inputs.
- I2's T115 timing: traced by hand.
- m4: the test kit's `_async_fire_time_changed` runs a timer while the template's `now()` reads the frozen clock, so
  an early-firing `for` timer can be reproduced.

All 9 findings are accepted; none is pushed back.

| Finding | Verdict | Change |
|---|---|---|
| **I1** `test_report_…` compares a State with itself (HA mutates it in place) | accepted | Task 2: the test keeps `lc0`/`lr0` values before `report()` |
| **I2** the battery cannot show named killers; two named killers are wrong | accepted, all four parts | Task 8 rewritten: every W-5 entry names its killer(s) as pytest node ids; the runner runs those (the whole suite with `-x` only for the 52 existing entries that name none), captures the output, counts only a FAILED test (a named one when named), checks a green baseline first, and prints `killed … by <test>`; new `tests/test_32_mutation_check.py`. "departure_delay 0 rejected by the selector" → T117. New behavioural "treated as at least 1" → T113, T113b. "drop the load-time clamp" → T116, T101, T115. T115's reload moved to 14:04 (lock at the 14:15 tick; without the clamp at 14:10). Battery 102 → 104 |
| **I3** deploy without his explicit go | accepted | Task 12 Step 0: a pick-one deploy go through the orchestrator, with the B19 evidence, the merge commit and the instance values; nothing on the Pi before "deploy now" |
| **m1** B26 drops the spec's `last_reported` fallback | accepted | Plan call 5 declares it (the history API omits `last_reported`); Task 13 checks each B26 (a)/(d) candidate with a read-only recorder query or W-6's journal |
| **m2** Task 13's applies reload the automation | accepted | Task 13 setup: record each apply time; start each check ≥ 2 min after its apply |
| **m3** T96 omits "the cap applies" | accepted | Task 6: new T96c asserts *H* = 14:51 at 14:06 after the cancelling unlock |
| **m4** the 1 s tolerance is unpinned | accepted; pinned rather than declared, as the orchestrator asked | Task 5: new T91b fires the 14:06:00 `departure` timer with the clock at 14:05:59.6; mutation "drop the 1 s tolerance" names T91b |
| **m5** show that the override keeps the harness sharp | accepted | Task 1 Step 5: `--only` added to the runner; three timer-driven existing mutants must die on 2026.11.1 |
| **m6** spec §7's "Joachim home by default" premise is wrong | accepted; recorded here only, the approved spec is not edited | Global Constraints, test harness |
| Orchestrator: Task 1 contingency | added | Task 1 Step 4: if red for harness reasons, stop; Joachim picks 1 (recommended) fall back to 2026.10.4 and go on, 2 wait for a plugin release, 3 keep 2026.8.3 |

## Plan revision 3, 2026-11-18 (build finding; W-5 Q6 "Fold the fix into W-5"; spec D94 at e285f8d)

| Change | Where | Why |
|---|---|---|
| The harness pins HA 2026.10.4 (plugin 0.13.375, no override), not 2026.11.1 | Task 1, Tech Stack, file table | The plugin cannot load 2026.11.1 (`httpx2` alias, then a removed HA helper); 2026.10.4 shares the cabin's `continue_on_error` semantics (D94). The live version stays 2026.11.1 (Task 12 unchanged) |
| Task 1 no longer runs the m5 mutants | Task 1 Step 5 → Task 1b Step 5 | On 2026.10.4 the suite is red on 14 known tests until Task 1b, and a red suite kills every mutant |
| New Task 1b: the two passage writes lose `continue_on_error`; T119–T122; two mutations | Task 1b | Spec D94: restores D29 (a raising write ends the run). The 13 blueprint tests that fail on 2026.10.4 go green unedited; the HA-fact pin in `test_00` is replaced by T122 |
| Counts: Task 2 `410 passed`; Task 8 108 mutations (56 named + 52 whole-suite); "48 rows" → 46 (n3); n1/n2 written into Task 8 | Tasks 2, 8, coverage map | Follows from Task 1b; n1–n3 from re-review 3cccfaa, checked against the code in the build's pre-flight |
| The brief's A2 ("adapt the 6 hang-only tests") needs no harness change | Task 1b Binding | They hang only because the run now continues into a 10 s wait under the frozen clock; once the write ends the run again they pass unmodified (checked: full suite on 2026.10.4 with the fix, no harness change) |

## D94 review, 2026-11-18 (slot 6, review/w5-d94 8d63e1a, verdict approve with changes): finding → change

| Finding | Response | Change |
|---|---|---|
| **I1** gateway offline: the bolt and the clear both raise; the "could not be locked" notice is never reached | accepted; the controller chose the optional message fix | Task 1b: T123; the stuck-clear message appends "The door is also unlocked." while the lock is not `locked`; T120 pins its absence; two message mutants; spec §11.1 and D94 |
| **m1** "six † … other seven" | accepted | Task 1b Binding: seven † and six others. (The brief's "6 hang-only" is class (a); the seventh †, t58, is class (b).) |
| **m2** T121's fallback is moot and passes on the mutant | accepted | fallback dropped, setup hint added, T121 named as a killer |
| **m3–m6** spec wording | accepted | §11.1: unavailable entities are skipped; the per-tick lock push on 2026.10+; the notify `sequence` scope; D94 declares D14 amended |
| Counts | follow | Task 1b `398 passed`, 7 mutants; Task 2 `410 passed`; Task 8 108 (56 named + 52) |

## Plan revision 4, 2026-11-18 (whole-branch review, review/w5-branch b82d2df, approve with changes): finding → change

| Finding | Response | Change |
|---|---|---|
| **I1** stuck-clear push lost on a late settle or R6 with *H* past | accepted (reviewer's option 1) | spec D95; blueprint: a policy applied with *H* < now − 300 s sets *H* := now first; T125, T126 (exactly one push); mutant "drop the late-apply *H* := now" |
| **OWN-a / m7** the on-edge veto is unpinned | accepted | T127; mutant "the D73 veto also applies to living on-edges" (killer T127) |
| **m8 / OWN-b** the bedroom's late off-edge as motion since the departure is pinned only by a label | accepted | T128; mutant "clause 2 ignores the bedroom sensors" (killer T128) |
| **m1–m4** docs (occupancy sensors, "at most M (V …)", default 45 versus the 75-min warning, wording) | accepted | input descriptions, blueprint description, README; no behaviour change |
| **m5** no P push through an away zone | accepted as a note | spec D77 build note; no code change |
| **m6** presence churn keeps *A* = M | accepted as a note | spec §5.1 *t_d*; the hardening (leave `unknown`/`unavailable` out of *t_d*) was considered and rejected by the orchestrator: a flapping tracker while he sits still inside is the lock-in case |
| **m9** stale `test_00` docstring | accepted | docstring says the plugin needs two shims for 2026.11.1 |
| Counts | follow | battery 117 (65 named + 52 whole-suite): 112 + OWN-a, OWN-b, the D95 drop, the dropped D95 R6 branch, OWN-g (fix-wave re-review n2) |
