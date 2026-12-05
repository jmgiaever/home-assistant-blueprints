# Hot tub heater recovery (W-8) implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When the hot tub heater's Z-Wave puck trips on over-current or overheat while the heater is wanted, a
blueprint runs his manual sequence by itself: cool off, reboot, clear, switch off and on, then watch. It retries with
his back-off, messages his phone after the attempt limit, keeps trying hourly, and survives HA restarts and reloads.

**Architecture:**
- One new automation blueprint, `automation/hot_tub_heater_recovery.yaml` (spec approach A, D1).
- One `input_text` helper per instance (max 255) holds the episode as one JSON object (D2). Every transition is one
  `input_text.set_value` of the whole object, followed by a read-back.
- A `time_pattern` tick every minute is the only clock for pauses of a minute or more. The attempt's seconds-long
  waits run inside the run (D13).
- `mode: single`, `max_exceeded: silent`. The attempt watches for faults and for the heater's `off` itself (D42).
- Tests run a real HA core with a `FakePuck` that reproduces the 1 Dec device (spec §2.2), in `tests/hot_tub/`.

**Tech Stack:**
- HA blueprint YAML and Jinja.
- `pytest-homeassistant-custom-component==0.13.375`, which pins HA 2026.10.4. This is unchanged; Hytta runs
  2026.11.1 (spec §2.5).
- uv, Python 3.14, ruff (F rules).
- `scripts/mutation_check_hot_tub.py` (new), which reuses the verdict rules of `scripts/mutation_check.py`.
- Deploy over the SSH ControlMaster to the Hytta Pi, plus the HA REST and WebSocket APIs at
  `https://lav918-1.kgv14.dev` with the token in `~/.config/hass-lav918-token`.

**Spec:** `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md`, approved by Joachim at `c1a55a3`
(branch `spec/w8-hot-tub-recovery`). It holds decisions D1–D56, tests T1–T44 (and T10b), mutations M1–M64 and M66,
and acceptance S1–S11. Before their task, executors read:
- §5, behaviour (the R-table and the attempt);
- §6, the interface;
- the T-rows their task names in §8;
- §10, the D-numbers their task names.

**Provenance, stated narrowly:**
- The code blocks below were **not run** before this plan was written. This slot's brief is a plan, not a build.
  Each task's red and green steps are their first execution. A deviation from an "Expected" line is a finding:
  report it, don't paper over it.
- Checked in the repo's venv (HA 2026.10.4) while writing the plan:
  - `from_json(default=…)` exists (`helpers/template/extensions/serialization.py:104`).
  - A template that renders a JSON object becomes a dict wrapper whose `str()` is the original text
    (`helpers/template/__init__.py:244-284`, `RESULT_WRAPPERS`). So `value: "{{ new | to_json }}"` writes the JSON
    text, and the read-back must compare inside one template (`{{ states(helper_id) == new | to_json }}`), never a
    variable that holds the rendered JSON.
  - A `variables` action assigns up the scope chain (`helpers/script_variables.py:112-122`). A variable defined at
    the top can be set inside an `if:`/`choose` branch.
  - `input_text`'s storage schema has no default for `initial` (`probatio.Optional(CONF_INITIAL, "")` is a message,
    not a default). A helper created without `initial` therefore restores its state (`input_text/__init__.py:242-253`).
  - `system_log.write` takes `message`, `level` and `logger` (`system_log/__init__.py:55-62`).

## Global Constraints

- **Blueprint file and metadata:**
  - The file is `automation/hot_tub_heater_recovery.yaml`. On HA it is installed as
    `jmgiaever/hot_tub_heater_recovery.yaml`.
  - `domain: automation`, `homeassistant.min_version: "2026.10.0"` (D33).
  - It contains no Hytta entity ids. The description names the spec path.
  - No input uses the key `visible:` (spec §11; the 2026.10 schema rejects it).
  - No action-level `enabled:` templates. Optional steps are `if:` or `choose` (D41).
- **Inputs** (§6.1; names exactly as here):

  | Input | Selector | Default | Range |
  |---|---|---|---|
  | `heater_switch` | entity, domain `switch` | required | |
  | `over_current_sensor` | entity, domain `binary_sensor` | required | |
  | `overheat_sensor` | entity, domain `binary_sensor` | `[]` | |
  | `clear_buttons` | entity, domain `button`, multiple | `[]` | |
  | `reboot_switch` | entity, domain `switch` | `[]` | |
  | `node_status_sensor` | entity, domain `sensor` | `[]` | |
  | `wanted_entity` | entity, domains `input_boolean`, `binary_sensor`, `switch` | `[]` | |
  | `state_helper` | entity, domain `input_text` | required | |
  | `cooloff_over_current` | number, s | 60 | 0–600 |
  | `cooloff_overheat` | number, min | 10 | 1–120 |
  | `reboot_settle` | number, s | 10 | 0–120 |
  | `toggle_gap` | number, s | 3 | 1–30 |
  | `watch` | number, s | 60 | 10–600 |
  | `hold_window` | number, min | 60 | 5–240 |
  | `quick_retry` | number, min | 1 | 1–30 |
  | `backoff` | number, min | 10 | 1–120 |
  | `attempt_limit` | number | 3 | 1–10 |
  | `slow_retry` | number, min | 60 | 10–360 |
  | `notify_actions` | action | `[]` | |

- **Fixed constants, not inputs:**
  - `trip_grace` 10 s;
  - `latch_check` 35 s;
  - `stale_margin` 120 s;
  - `repeat_window` 86400 s (D13, D17, D44, D53).
- **Automation settings and triggers** (§6.3):
  - `mode: single`, `max_exceeded: silent`.
  - The triggers, with exactly these ids:
    - `over_current_sensor` `from: "off"` `to: "on"`, id `oc`;
    - `overheat_sensor` the same, id `oh`;
    - `heater_switch` `from: "on"` `to: "off"`, id `off`;
    - `wanted_entity` `from: "on"` `to: "off"`, id `unwanted`;
    - `node_status_sensor` `to: "alive"`, id `alive`;
    - `time_pattern` `minutes: "/1"`, id `tick`.
  - No `homeassistant` start trigger (D13).
- **The helper object** (§5.2): the keys are `p n due c t0 tt st te r told k k0`, all timestamps integer Unix seconds
  (D3).
  - `idle` is written as `{"p":"idle","k":…,"k0":…}`.
  - Every other phase writes all twelve keys.
- **Order within a run** (D43, §6.2):
  1. the helper write and its read-back;
  2. then the persistent notification's create or dismiss;
  3. then `notify_actions`, **last**, as `- sequence: !input notify_actions` with `continue_on_error: true`.
- **Notification ids:**
  - `hot_tub_recovery_{{ heater_id | replace('.', '_') }}` for the episode;
  - the same id with the suffix `_helper` for the helper guard (plan call P3).
- **Message copy** (§6.2; fixed by this plan, the tests compare it verbatim):
  - `recovery_title`: `{heater} recovery`.
  - `limit`: `{heater}: {cause} — {n} restarts failed. Trying again every {slow_retry} min until it works. To end
    it, set {helper} to {"p":"idle"}; turning the automation off only pauses it.`
  - `dead`: `{heater}: {cause}, but the Z-Wave device does not answer. Recovery is paused until it is back, and then
    it switches the heater on again. To end it, set {helper} to {"p":"idle"}; turning the automation off only
    pauses it.`
  - `stop`: `{heater}: switched off, so recovery has stopped.`
  - `recovered`: `{heater} has run for {hold_window} min without a fault after {n} restarts.`
  - `repeat`: `{heater}: {k} faults in the last 24 h. Something keeps tripping it.`
  - Here `{heater}` is the switch's friendly name, `{cause}` is `over-current` or `overheat`, `{helper}` is the
    helper's entity id, and `{n}` and `{k}` are the counts.
- **Harness:**
  - The tests live in `tests/hot_tub/` (D31).
  - The root conftest's autouse `fixed_wall_clock` sets 2026-09-23 14:00. The `recovery` fixture moves the clock to
    second 30 of that minute (or the `second` it is given), so a test's trip at `t` gives these times:
    - the first tick is at `t + 30`;
    - an over-current attempt starts at `t + 90`;
    - the reboot happens at `t + 90`;
    - the clear at `t + 100`;
    - the heater `off` at `t + 135`;
    - the heater `on` at `t + 138`;
    - the watch ends at `t + 198`.
  - A `trips_on_switch_on` trip 27 s after the switch-on comes at attempt start + 75 s.
- **Heavy runs** (the whole suite, the mutation battery) go under `flock -w 3600 /tmp/claude-1000/chim-suites.lock`,
  with a Bash timeout of 600000 ms or in the background. A single module runs as
  `uv run pytest tests/hot_tub/<file> -q`.
- **Read-only on HA, the Pi and Z-Wave** until Joachim gives his deploy go to the session that deploys (Task 13).
- **Plan calls** (not in the spec; the reviewers and Joachim see them in the report):
  1. **P1, a hand stop holds.** §5.6 and D55 promise that setting the helper to `{"p":"idle"}` ends an episode. As
     specified it does not, in exactly the cases the `limit` and `dead` messages are sent for:
     - after a failed attempt, the over-current sensor still reads `on` and the switch still reads `on` (stale,
       §2.2);
     - so the next tick starts a new episode on the tick path (D6);
     - with a dead node, that new episode goes `dead` again and sends the `dead` message again.

     The rule this plan adds: a **bare** idle (`p` = `idle` with no `k` key, as only a hand edit writes it) blocks
     the tick-path start while any fault sensor reads `on`. Once no fault reads `on`, the tick rewrites it as a normal
     idle (`k` 0, `k0` now). A new `off` → `on` trip (the trigger path) still starts an episode. What he sees is
     unchanged: the same message text, the same README instruction, and T19's "`{"p":"idle"}` is usable, `k` = 0".
     Pinned by RF1 and mutation P1.
  2. **P2, an attempt yields to a hand edit.** If the helper no longer holds this attempt's `try` object, the run
     stops without a command or a write:
     - checked at step 4, before the heater `off`;
     - checked again before the outcome write.

     Without this, a stop written during the attempt's ~110 s is overwritten by the outcome. Pinned by RF2 and
     mutation P2.
  6. **P6, an idle that ends an episode keeps its outcome.** R10 writes `{"p":"idle","r":"held","k":…,"k0":…}` and
     a cancel writes `"r":"cancel"`. The reason is that T1 ("`r` history `held`") and T32 ("helper `idle`, `r` =
     `cancel`") read `r` from an idle helper, while §5.2 writes idle as `p`, `k` and `k0` only.
     - D51 wants the recorder to show how each attempt ended, and this keeps that true at an episode's end.
     - An idle from an unusable helper, or P1's rewrite, has no `r`.
  7. **P7, T44 ends its attempt with `notup`.** D49 sets `tt` at a `fault` or `trip` failure, so after the spec's
     step-3 failure the grace from `tt` already covers the reboot's late `off`, and M59 (no `te` grace) would
     survive. Only `notup` leaves `tt` at the old trip, so T44 uses a heater whose `off` and `on` both fail. The
     switch then keeps a stale `on`, and the reboot's `off` comes 6 s after the watch ends. This keeps the spec's
     intent (a late own `off` in `wait` does not cancel) and makes the killer real.
  3. **P3, notification ids follow the heater switch** (the cabin lock builds its ids from the lock entity). There is
     one instance per heater (D27).
  4. **P4, decision order in `probe`.** At a tick past `due`, the order is: R10u (unreachable), then R10 (success,
     which checks the faults), then R10f, and only then R8 (a fault read at any tick, D52). The behaviour is the same
     either way, but this order makes M44 (R10 without its fault check) killable by T29.
  5. **P5, the fake's clear buttons work while the node is dead.** The Z-Wave idle is local (§2.1). Without this,
     T30's attempt would fail at step 3 (`r` = `fault`) and never reach the `r` = `dead` the spec expects.

## Review Focus

These five inputs are implied by the spec, but no T-number exercises them. Each line names the test that pins it, in
the task that owns the code:

1. **He sets the helper to `{"p":"idle"}` while the node is dead and the fault is latched** (the documented stop).
   He expects the episode to end and stay ended: no new `dead` message a minute later, and no switch-on when the node
   returns. Pinned by `test_rf1_a_hand_stop_while_dead_holds` (Task 7; P1).
2. **He sets the helper to `{"p":"idle"}` in the middle of an attempt.** He expects no heater `off`/`on` after his
   edit, and that his idle stays. Pinned by `test_rf2_a_hand_stop_during_an_attempt_wins` (Task 7; P2).
3. **`attempt_limit` set to 1.** He expects the `limit` message at the first failure and hourly tries from then on,
   not a quick retry. Pinned by `test_rf3_a_limit_of_one_messages_at_the_first_failure` (Task 5).
4. **A hand-written `wait` without `n`, `c` or `t0`** (for example `{"p":"wait","due":0}`). He expects the attempt
   to run at the next tick, with *n* = 1 and cause `oc`, and no warning. Pinned by
   `test_rf4_a_hand_written_wait_runs_the_attempt` (Task 4).
5. **The heater switch is renamed or removed** (the input points at an entity that does not exist). He expects the
   automation to stay quiet: no device calls, no template errors and no log line every minute. Pinned by
   `test_rf5_a_missing_heater_switch_is_quiet` (Task 2).

---

## File structure

| File | Change | Task |
|---|---|---|
| `automation/hot_tub_heater_recovery.yaml` | new: inputs, triggers, variables (1); guard, parse, write (2); start (3); attempt (4); schedule and limit (5); dead (6); cancels and P1/P2 (7); messages (8); description (10) | 1–8, 10 |
| `tests/hot_tub/__init__.py` | new, empty | 1 |
| `tests/hot_tub/fakes.py` | new: `FakePuck` | 1 |
| `tests/hot_tub/conftest.py` | new: constants, `Clock`, fixtures `puck`, `seen`, `clock`, `recovery`, helpers | 1 |
| `tests/hot_tub/test_00_harness.py` | fake self-checks, T26, T22 (load) | 1 |
| `tests/hot_tub/test_01_helper.py` | T19, T35, T36, RF5 | 2 |
| `tests/hot_tub/test_02_start.py` | T2, T16 (start), T18, T25, T28 (wait), T34 | 3 |
| `tests/hot_tub/test_03_attempt.py` | T1, T8, T9, T20, T21, T22 (attempt), T37, RF4 | 4 |
| `tests/hot_tub/test_04_schedule.py` | T3, T4, T5, T10, T10b, T23, T29, RF3 | 5 |
| `tests/hot_tub/test_05_dead.py` | T11, T12, T27, T30, T31 | 6 |
| `tests/hot_tub/test_06_cancel.py` | T15, T16 (own `off`), T17, T28 (probe), T32, T33, T43, T44, RF1, RF2 | 7 |
| `tests/hot_tub/test_07_messages.py` | T6, T7, T38, T39, T40, T41, T42 | 8 |
| `tests/hot_tub/test_08_restart.py` | T13, T14, T24 | 9 |
| `tests/hot_tub/test_09_docs.py` | README and description | 10 |
| `README.md` | new section "Hot tub heater recovery" | 10 |
| `scripts/mutation_check_hot_tub.py` | new: M1–M64, M66, P1, P2 with named killers | 11 |
| `tests/test_32_mutation_check.py` | the hot-tub battery's static checks | 11 |

## Before Task 1 (controller)

Make the build worktree from the plan's commit, as the house rule says. Inside the project:

```bash
git worktree add -b feat/w8-hot-tub-recovery .worktrees/w8-build spec/w8-hot-tub-recovery
cd .worktrees/w8-build && uv sync --group dev && uv run pytest -q tests/test_32_mutation_check.py
```

Expected: `13 passed`.

## The blueprint's shape (every task builds into it)

The action list has these blocks, in this order. Each block's `alias:` is fixed, because traces and mutation anchors
use them:

| Block (`alias:`) | What it does |
|---|---|
| `Guard: helper` | D40: if the helper is missing, `unavailable` or its `max` is below 255, create the `…_helper` notification and `stop`. There is no log line |
| `Read` | the `variables` below, computed once per run |
| `Unusable helper` | D4/R13: one `system_log.write` (level `warning`, logger `blueprints.jmgiaever.hot_tub_heater_recovery`); `new` = the idle object |
| `Decide` | the R-table for this trigger and phase: sets `new`, `event` and `go`. Holds the grace wait after an `off` (Task 7) |
| `Write` | if `new is mapping`: `input_text.set_value` with `{{ new | to_json }}`, then the read-back. On a mismatch: `stop` with `error: true` |
| `Tell` | if `event != ''`: the message variables, then the persistent notification create (for `limit`, `dead`) or dismiss (for `recovered`, `stop`), then `notify_actions` last |
| `Attempt` | if `go`: steps 1–5 of §5.3 → `r`, then the outcome's `new` and `event`, then a second copy of `Write` and `Tell` (the same text, so a mutation replaces both) |

The variables, with their names fixed (later tasks and the mutation list use them):

| Variable | Value |
|---|---|
| `heater_id`, `oc_id`, `helper_id` | the required entity inputs |
| `oh_id`, `reboot_id`, `node_id`, `wanted_id` | the optional entity inputs normalised: `"{{ x if x is string else '' }}"` on the raw `!input` |
| `clear_ids` | `"{{ ([x] if x else []) if x is string else (x or []) | list }}"` |
| `heater` | `"{{ state_attr(heater_id, 'friendly_name') or heater_id }}"` (the message variable of §6.2) |
| `cool_oc_s`, `cool_oh_s`, `settle_s`, `gap_s`, `watch_s`, `hold_s`, `quick_s`, `backoff_s`, `slow_s`, `limit` | inputs in seconds (minutes × 60), as integers |
| `trip_grace`, `latch_check`, `stale_margin`, `repeat_window` | 10, 35, 120, 86400 |
| `note_id` | `"hot_tub_recovery_{{ heater_id | replace('.', '_') }}"`; the helper guard uses `note_id ~ '_helper'` |
| `now_ts` | `"{{ now().timestamp() | int }}"` |
| `parsed` | `"{{ states(helper_id) | from_json(default=none) }}"` |
| `usable` | see below |
| `s` | the normalised object (see below) |
| `bare` | `"{{ usable and parsed.get('k') is none and s.p == 'idle' }}"` (P1) |
| `fault_oc`, `fault_oh`, `fault_on`, `cause_now` | `is_state(oc_id, 'on')`; `oh_id != '' and is_state(oh_id, 'on')`; either; `'oh' if fault_oh else 'oc'` (D7) |
| `reachable` | `"{{ states(heater_id) not in ['unavailable', 'unknown'] and (node_id == '' or not is_state(node_id, 'dead')) }}"` (D18) |
| `wanted_set`, `wanted_tick`, `wanted_trig` | see below (D5, D48, D20) |
| `new`, `event`, `go` | `none`, `''`, `false`: set by `Decide` |
| `n_fail`, `c_fail`, `fail_delay`, `limit_now` | the R9 schedule (see below); defined before each use |

The templates the tests and mutations depend on. They are given in full here because they are the spec's rules, not
something an implementer should re-derive:

```yaml
usable: >-
  {{ parsed is mapping and parsed.get('p') in ['idle', 'wait', 'try', 'probe', 'dead']
     and (parsed.get('p') in ['idle', 'dead'] or parsed.get('due') is number) }}
s: >-
  {% set d = parsed if usable else {'p': 'idle'} %}
  {{ {'p': d.p, 'n': d.get('n', 0) | int(0), 'due': d.get('due', 0) | int(0), 'c': d.get('c', 'oc'),
      't0': d.get('t0', 0) | int(0), 'tt': d.get('tt', 0) | int(0), 'st': d.get('st', 0) | int(0),
      'te': d.get('te', 0) | int(0), 'r': d.get('r', ''), 'told': d.get('told', []) | list,
      'k': d.get('k', 0) | int(0), 'k0': d.get('k0', now_ts) | int(now_ts)} }}
wanted_set: "{{ wanted_id != '' }}"
wanted_tick: "{{ is_state(wanted_id, 'on') if wanted_set else is_state(heater_id, 'on') }}"
wanted_trig: >-
  {{ is_state(wanted_id, 'on') if wanted_set else
     (is_state(heater_id, 'on') or (is_state(heater_id, 'off')
      and now_ts - as_timestamp(states[heater_id].last_changed) <= trip_grace)) }}
own_off: "{{ now_ts - s.tt <= trip_grace or now_ts - s.te <= trip_grace }}"
fail_delay: >-
  {% set base = slow_s if n_fail >= limit else (quick_s if n_fail == 1 else backoff_s) %}
  {{ [base, cool_oh_s] | max if c_fail == 'oh' else base }}
limit_now: "{{ n_fail >= limit and 'limit' not in s.told }}"
```

`fail_delay` and `limit_now` are defined twice with the same text:
- in `Decide`, after `n_fail: "{{ s.n }}"` and `c_fail: "{{ cause_now if fault_on else s.c }}"`;
- after the attempt, with `n_fail` equal to the attempt's *n*.

`Decide`, in this order (each rule is the spec's R-row; the task that adds it is in brackets):

1. `s.p in ['wait', 'probe', 'dead']`, `wanted_set` and `is_state(wanted_id, 'off')` → cancel (R5) [7].
2. Trigger `off`, `s.p in ['wait', 'probe', 'dead']`, not `own_off` → wait up to `trip_grace` for a fault. A fault
   is a trip (rule 3 for this phase, with `cause_now` read again); none is a cancel (R5, D49) [7].
3. Trigger `oc`/`oh`:
   - `idle` → R1 if `wanted_trig`, else nothing (R2) [3];
   - `wait`/`dead` → R5b [3];
   - `probe` → R8 [5].
4. Trigger `tick`:
   - `idle`:
     - `bare` and `fault_on` → nothing (P1) [7];
     - `bare` and not `fault_on` → normal idle [7];
     - `fault_on` and `wanted_tick` → R1 [3].
   - `wait`, `now_ts >= s.due` → R3 (`go`) if `reachable`, else R4 [4, 6].
   - `probe`:
     - `now_ts >= s.due` → R10u, R10, R10f, in that order (P4) [4, 6];
     - else `fault_on` → R8 [5].
   - `dead` → R11 if `reachable` [6].
   - `try`, `now_ts >= s.due` → R12 [9].
5. Trigger `alive`, `dead`, `reachable` → R11 [6].

The `try` object written at R3 is `s` with `p` = `try`, `n` + 1, `st` = `now_ts`, `due` = `now_ts + settle_s +
latch_check + gap_s + watch_s + stale_margin`, `r` = `''`. The attempt keeps it in the variable `try_obj` for P2's
check (`states(helper_id) == try_obj | to_json`).

---

### Task 1: Harness, `FakePuck` and the blueprint skeleton (D1, D31, D33, D41; T22 load, T26)

**Files:**
- Create: `tests/hot_tub/__init__.py` (empty), `tests/hot_tub/fakes.py`, `tests/hot_tub/conftest.py`,
  `tests/hot_tub/test_00_harness.py`, `automation/hot_tub_heater_recovery.yaml`

**Interfaces:**
- Produces, in `tests/hot_tub/fakes.py`:
  - the constants `HEATER = "switch.hot_tub_heater"`, `REBOOT = "switch.hot_tub_heater_device_reboot"`,
    `OC = "binary_sensor.hot_tub_heater_over_current_detected"`,
    `OH = "binary_sensor.hot_tub_heater_overheat_detected"`,
    `CLEAR_OC = "button.hot_tub_heater_idle_over_current_status"`,
    `CLEAR_OH = "button.hot_tub_heater_idle_heat_alarm_status"` and
    `NODE = "sensor.hot_tub_heater_node_status"`;
  - `class FakePuck`, described below.
- Produces, in `tests/hot_tub/conftest.py`:
  - the constants `REPO`, `BLUEPRINT`, `HELPER = "input_text.hot_tub_heater_recovery"`,
    `WANTED = "input_boolean.hot_tub_wanted"`, `AUTOMATION = "automation.hot_tub_heater_recovery"`,
    `NOTE = "hot_tub_recovery_switch_hot_tub_heater"`, `HELPER_NOTE = NOTE + "_helper"`,
    `IDLE = '{"p":"idle","k":0,"k0":0}'`, `FULL: dict`, `MINIMAL: dict` and `NOTIFY: list`;
  - the functions `settle()`, `helper(hass) -> dict`, `set_helper(hass, value: dict | str)`,
    `trip(puck, sensor=OC)`, `rel(puck, t0) -> list[tuple[int, str, str]]`,
    `starts(puck) -> list[float]`, `switch_ons(puck) -> list[float]`, `events(seen) -> list[str]`,
    `episode(**kw) -> dict`, `reload_automation(hass)` and `blueprint() -> tuple[dict, dict]`;
  - the fixtures `puck`, `seen`, `clock` and `recovery`.

**`FakePuck(hass)`** (spec §8, D31, P5). It mirrors the 1 Dec device. Implement every method below. The body is
yours; scheduled events use `homeassistant.helpers.event.async_track_point_in_utc_time`, so `async_fire_time_changed`
fires them.

| Member | Behaviour |
|---|---|
| `__init__` | Registers `switch.turn_on`, `switch.turn_off` and `button.press`. Sets `HEATER` `on` (`friendly_name` "Hot tub heater"), `REBOOT` `on` (as at Hytta since 1 Dec), `OC` and `OH` `off`, `NODE` `alive`, and both buttons `unknown` |
| `calls: list[tuple[float, str, str]]` | Every call as (utc timestamp, `turn_on`/`turn_off`/`press`, entity id), one row per entity in the target, recorded **before** any failure |
| `trip(sensor=OC)` | The sensor goes `on` and is latched. The switch is unchanged (§2.2). While latched and the node is alive, the sensor is set `on` again every 30 s |
| `press` (service) | Always works, even while dead (local, P5). `CLEAR_OC` sets `OC` `off`, `CLEAR_OH` sets `OH` `off`; the button's state becomes the time. If the sensor is latched, its next repeat is rescheduled 30 s after the press |
| `turn_on` on `REBOOT` | The reboot: every latched sensor not in `latch_survives_reboot` is unlatched and its repeats stop (its state is unchanged). If `reboot_off_delay` is set, `HEATER` goes `off` that long after |
| `turn_on`/`turn_off` on `HEATER` | Sets the state. A `turn_on` with pending `trip_on_switch_on` trips decrements the count and schedules `trip(sensor)` after the given delay |
| `latch_survives_reboot: set[str]` | Empty by default (T37 adds `OH`) |
| `reboot_off_delay: float \| None` | `None` by default (T44) |
| `trip_on_switch_on(count=1, sensor=OC, after=27.0)` | The next `count` heater switch-ons trip `after` seconds later |
| `dead(mode="raise", unavailable=False)` | `NODE` goes `dead`. In mode `raise`, every switch call raises `HomeAssistantError` (never a plain `Exception`, D31) and changes nothing. In mode `silent`, calls return and change nothing. Repeats pause. With `unavailable`, `HEATER`, `REBOOT`, `OC` and `OH` go `unavailable` |
| `die_at_next_call(mode="raise")` | The next switch call already fails in `mode`, and after it `NODE` goes `dead` (T30) |
| `alive(returning: dict[str, str] \| None = None)` | `NODE` goes `alive`, calls work again, and every latch ends (a power cycle, §2.1). Entities that are `unavailable` come back with the state in `returning`, else the state they had before |
| `fail(service, entity_id)` | That call raises `HomeAssistantError` and changes nothing, until the test ends (T20) |
| `set(entity_id, state)` | An outside change (his `off`, a power return), keeping the entity's attributes. No call is recorded |
| `next_event() -> float \| None` | The earliest pending scheduled event's timestamp |

**The `Clock`** (in `conftest.py`). The algorithm, because the tests' timing depends on it:

```python
class Clock:
    """Moves the frozen clock in steps that land on every whole minute (the tick) and on every FakePuck event, and in
    1-s steps while the automation has a run in progress. Never calls hass.async_block_till_done() (a run parked in
    a wait would hang it)."""

    def __init__(self, hass: HomeAssistant, freezer, puck: FakePuck) -> None:
        self.hass, self.freezer, self.puck = hass, freezer, puck

    def now(self) -> float:
        return dt_util.utcnow().timestamp()

    def busy(self) -> bool:
        state = self.hass.states.get(AUTOMATION)
        return state is not None and (state.attributes.get("current") or 0) > 0

    async def step(self, end: float) -> None:
        t = self.now()
        nxt = min(end, math.floor(t / 60) * 60 + 60)
        event = self.puck.next_event()
        if event is not None and event > t:
            nxt = min(nxt, event)
        if self.busy():
            nxt = min(nxt, t + 1)
        when = dt_util.utc_from_timestamp(nxt)
        self.freezer.move_to(when)
        async_fire_time_changed(self.hass, when)
        await settle()

    async def advance(self, seconds: float) -> None:
        end = self.now() + seconds
        while self.now() < end:
            await self.step(end)

    async def until(self, cond, limit: float, what: str = "the condition") -> float:
        """Advance until cond() holds; return the time it first held."""
        end = self.now() + limit
        while not cond():
            assert self.now() < end, f"{what} not reached within {limit} s"
            await self.step(end)
        return self.now()
```

**The `recovery` fixture:**
`await recovery(*, inputs=None, helper_value=IDLE, helper_max=255, helper=True, boot=False, second=30, initial=None,
**overrides)`. It does this, in order:
1. Moves the frozen clock to `second` of the current minute (microsecond 0).
2. Applies `initial` (an entity → state dict) through `hass.states.async_set`.
3. Sets up `input_boolean` with `hot_tub_wanted` (initial `on`).
4. If `helper`, sets up `input_text` with `hot_tub_heater_recovery` (`name` "Hot tub heater recovery",
   `max: helper_max`, no `initial`). If `helper_value` is not `None`, it writes it with `input_text.set_value`.
5. If `boot`, `hass.set_state(CoreState.not_running)`.
6. Sets up `automation` with `{"id": "hot_tub_heater_recovery", "alias": "Hot tub heater recovery", "use_blueprint":
   {"path": BLUEPRINT_PATH, "input": (inputs or FULL) | overrides}}`, and keeps the config in
   `hass.data["hot_tub_config"]` for `reload_automation`.
7. If `boot`, `await hass.async_start()`.
8. Calls `settle()`.
9. Asserts the automation is `on`. The assertion is in the test body, so a blueprint that fails to load is FAILED,
   not ERROR.
10. Re-registers `seen`'s mocks. The automation setup can load the real `persistent_notification`.

**The `seen` fixture** is a `types.SimpleNamespace` with:
- `notify` = `async_mock_service(hass, "test", "notify")`;
- `create` and `dismiss` for `persistent_notification`;
- `log` for `system_log.write`.

`events(seen)` returns `[c.data["event"] for c in seen.notify]`.

**The other conftest values:**
- `NOTIFY` passes every message variable to the mock:

```python
NOTIFY = [{"action": "test.notify", "data": {
    "event": "{{ recovery_event }}", "title": "{{ recovery_title }}", "message": "{{ recovery_message }}",
    "attempts": "{{ attempts }}", "cause": "{{ cause }}", "heater": "{{ heater }}"}}]
FULL = {"heater_switch": HEATER, "over_current_sensor": OC, "overheat_sensor": OH,
        "clear_buttons": [CLEAR_OC, CLEAR_OH], "reboot_switch": REBOOT, "node_status_sensor": NODE,
        "state_helper": HELPER, "notify_actions": NOTIFY}
MINIMAL = {"heater_switch": HEATER, "over_current_sensor": OC, "state_helper": HELPER}
```

- The helper functions:
  - `settle()` yields 50 times with `asyncio.sleep(0)`.
  - `rel(puck, t0)` gives `[(round(ts - t0), service, entity) for ts, service, entity in puck.calls]`.
  - `starts(puck)` gives the timestamps of `("turn_off", REBOOT)`.
  - `switch_ons(puck)` gives those of `("turn_on", HEATER)`.
  - `episode(**kw)` returns a `wait` object at now, with all twelve keys: `n` 0, `c` `oc`, `told` `[]`, `k` 1,
    `k0` now, updated with `kw`.
  - `set_helper` writes a dict as `json.dumps(value, separators=(",", ":"))`.
  - `reload_automation` writes `configuration.yaml` with the stored config and a new `description`, calls
    `automation.reload` with `blocking=True`, then `settle()`.
  - `blueprint()` loads the YAML with `!input` as a scalar and returns `(document, inputs)`. `inputs` is flattened
    over input sections: a value that has an `input:` key is a section.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_00_harness.py`:

```python
"""Harness self-checks (the FakePuck is the 1 Dec device, spec §2.2) and the blueprint's interface (T22, T26)."""

import json
import logging

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import AUTOMATION, BLUEPRINT, IDLE, MINIMAL, blueprint, helper, settle
from .fakes import CLEAR_OC, HEATER, NODE, OC, REBOOT, FakePuck

DEFAULTS = {"cooloff_over_current": (60, 0, 600), "cooloff_overheat": (10, 1, 120), "reboot_settle": (10, 0, 120),
            "toggle_gap": (3, 1, 30), "watch": (60, 10, 600), "hold_window": (60, 5, 240),
            "quick_retry": (1, 1, 30), "backoff": (10, 1, 120), "attempt_limit": (3, 1, 10),
            "slow_retry": (60, 10, 360)}
OPTIONAL = ("overheat_sensor", "clear_buttons", "reboot_switch", "node_status_sensor", "wanted_entity",
            "notify_actions")


async def press(hass: HomeAssistant, button: str) -> None:
    await hass.services.async_call("button", "press", {"entity_id": [button]}, blocking=True)


async def switch(hass: HomeAssistant, service: str, entity: str) -> None:
    await hass.services.async_call("switch", service, {"entity_id": entity}, blocking=True)


async def test_fake_puck_latches_repeats_and_reboots(hass: HomeAssistant, puck: FakePuck, clock) -> None:
    puck.trip(OC)
    await settle()
    assert hass.states.get(OC).state == "on" and hass.states.get(HEATER).state == "on"   # §2.2: switch stays on
    await press(hass, CLEAR_OC)
    assert hass.states.get(OC).state == "off"                                           # the clear is local
    await clock.advance(30)
    assert hass.states.get(OC).state == "on"                                            # re-sent 30 s after it
    await switch(hass, "turn_off", REBOOT)
    await switch(hass, "turn_on", REBOOT)
    await press(hass, CLEAR_OC)
    await clock.advance(120)
    assert hass.states.get(OC).state == "off"                                           # the reboot ended the latch
    assert [(s, e) for _, s, e in puck.calls] == [
        ("press", CLEAR_OC), ("turn_off", REBOOT), ("turn_on", REBOOT), ("press", CLEAR_OC)]


async def test_fake_puck_switch_on_trips_and_dead_modes(hass: HomeAssistant, puck: FakePuck, clock) -> None:
    puck.trip_on_switch_on(1, after=27)
    await switch(hass, "turn_on", HEATER)
    await clock.advance(26)
    assert hass.states.get(OC).state == "off"
    await clock.advance(1)
    assert hass.states.get(OC).state == "on"
    puck.dead("raise")
    with pytest.raises(HomeAssistantError):
        await switch(hass, "turn_off", HEATER)
    assert hass.states.get(HEATER).state == "on" and hass.states.get(NODE).state == "dead"
    puck.dead("silent")
    await switch(hass, "turn_off", HEATER)
    assert hass.states.get(HEATER).state == "on"
    await press(hass, CLEAR_OC)
    assert hass.states.get(OC).state == "off"                                           # local, works while dead (P5)
    puck.alive()
    await switch(hass, "turn_off", HEATER)
    assert hass.states.get(HEATER).state == "off" and hass.states.get(NODE).state == "alive"


def test_t26_defaults_are_his_numbers() -> None:
    document, inputs = blueprint()
    meta = document["blueprint"]
    assert meta["homeassistant"]["min_version"] == "2026.10.0"
    assert document["mode"] == "single" and document["max_exceeded"] == "silent"
    for name, (default, low, high) in DEFAULTS.items():
        number = inputs[name]["selector"]["number"]
        assert (inputs[name]["default"], number["min"], number["max"]) == (default, low, high), name
    for name in OPTIONAL:
        assert inputs[name]["default"] == [], name
    assert "visible:" not in BLUEPRINT.read_text()


async def test_t22_loads_without_optional_inputs(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                 caplog) -> None:
    await recovery(inputs=MINIMAL)
    await clock.advance(180)
    assert hass.states.get(AUTOMATION).state == "on"
    assert helper(hass) == json.loads(IDLE)
    assert puck.calls == [] and seen.log == []
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == []
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_00_harness.py -q`. Expected: FAIL. With no `fakes.py`,
  collection fails. Once the harness exists, T26 fails on the missing blueprint file.
- [ ] **Step 3: Write `fakes.py` and `conftest.py`** to the interfaces above. Then the blueprint skeleton:
  - the `blueprint:` metadata;
  - every input of the Global Constraints table, with sections allowed;
  - the six triggers;
  - `mode` and `max_exceeded`;
  - a top-level `variables:` block with the Read table's input variables and constants;
  - `actions:` holding only the `Guard: helper` block (Task 2 fills it). For now it is a `variables` step that sets
    `now_ts`.
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub/test_00_harness.py -q`. Expected: `4 passed`. Then
  `uv run ruff check tests/hot_tub`: no findings.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub
git commit -m "feat(hot-tub-recovery): blueprint skeleton, FakePuck and harness (W-8 T22, T26)"
```

---

### Task 2: The helper guard, the parse and the write (D2–D4, D40; T19, T35, T36, RF5)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_01_helper.py`

**Interfaces:**
- Consumes: Task 1's fixtures, plus the `Read` variables of "The blueprint's shape".
- Produces these blocks:
  - `Guard: helper`, `Read` and `Unusable helper`;
  - `Decide`, empty for now;
  - `Write` (with the read-back). Later tasks only set `new`, `event` and `go`.

- [ ] **Step 1: Write the failing tests:**

```python
"""The helper: the guard (D40), unusable values (D4, R13), a missing heater switch (RF5)."""

import json
import logging

import pytest
from homeassistant.core import HomeAssistant

from .conftest import HELPER_NOTE, IDLE, helper, trip
from .fakes import FakePuck

CORPUS = ["not json", "unknown", "", "[]", "42", '{"p":"wait"}', '{"p":"bogus"}']


def loud(caplog, level: int = logging.WARNING) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= level]


@pytest.mark.parametrize("value", CORPUS)
async def test_t19_an_unusable_helper_is_idle_with_one_warning(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                               recovery, caplog, value: str) -> None:
    await recovery(helper_value=value)
    await clock.advance(180)                                    # three ticks
    state = helper(hass)
    assert state["p"] == "idle" and state["k"] == 0 and set(state) == {"p", "k", "k0"}
    assert len(seen.log) == 1 and seen.log[0].data["level"] == "warning"
    assert puck.calls == [] and loud(caplog, logging.ERROR) == []


async def test_t19_a_bare_idle_is_usable(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(helper_value='{"p":"idle"}')
    await clock.advance(180)
    assert seen.log == [] and helper(hass)["p"] == "idle" and helper(hass).get("k", 0) == 0


async def test_t35_a_short_helper_touches_nothing(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                  caplog) -> None:
    await recovery(helper_max=100)
    await trip(puck)
    await clock.advance(300)
    assert puck.calls == [] and seen.log == [] and seen.notify == []
    assert {c.data["notification_id"] for c in seen.create} == {HELPER_NOTE}
    assert helper(hass) == json.loads(IDLE) and loud(caplog) == []


async def test_t36_a_missing_helper_touches_nothing(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                    caplog) -> None:
    await recovery(helper=False, state_helper="input_text.missing")
    await trip(puck)
    await clock.advance(300)
    assert puck.calls == [] and seen.log == [] and seen.notify == []
    assert {c.data["notification_id"] for c in seen.create} == {HELPER_NOTE}
    assert loud(caplog) == []


async def test_rf5_a_missing_heater_switch_is_quiet(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                   caplog) -> None:
    await recovery(heater_switch="switch.renamed")
    await trip(puck)
    await clock.advance(300)
    assert puck.calls == [] and seen.log == [] and seen.notify == []
    assert helper(hass) == json.loads(IDLE) and loud(caplog) == []
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_01_helper.py -q`. Expected: T19 (the corpus), T35 and
  T36 FAIL. There is no warning, no `…_helper` notification, and the helper is unchanged. `test_t19_a_bare_idle…`
  and RF5 may already pass, since the skeleton does nothing.
- [ ] **Step 3: Implement the guard, the parse and the write:**
  - `Guard: helper`: if not `helper_ok`, `persistent_notification.create` with `notification_id: "{{ note_id
    }}_helper"`, then `stop`. `helper_ok` is
    `"{{ states(helper_id) != 'unavailable' and (state_attr(helper_id, 'max') | int(0)) >= 255 }}"`.
    The notification's message names the helper and asks for max length 255.
  - `Read`: the variables of "The blueprint's shape", using the `usable` and `s` templates given there.
  - `Unusable helper`: if not `usable`, `system_log.write` once, and `new` = `{'p': 'idle', 'k': s.k, 'k0': s.k0}`.
  - `Write`: as in the shape table.

  Templates must not fail on a missing heater (RF5). Read `states[heater_id].last_changed` only behind
  `is_state(heater_id, 'off')`.
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass (11 + Task 1's 4).
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_01_helper.py
git commit -m "feat(hot-tub-recovery): helper guard, parse and read-back write (W-8 D4, D40; T19, T35, T36, RF5)"
```

---

### Task 3: Starting an episode (R1, R2, R5b; D5–D7, D26, D36, D48, D53 counter; T2, T16 start, T18, T25, T28 wait, T34)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_02_start.py`

**Interfaces:**
- Consumes: `Decide` and `Write` from Task 2.
- Produces in `Decide`:
  - rule 3 for `idle` (R1/R2) and for `wait`/`dead` (R5b);
  - rule 4 for `idle` (R1, tick path).

  The R1 object is
  `{'p': 'wait', 'n': 0, 'due': now_ts + (cool_oh_s if c == 'oh' else cool_oc_s), 'c': c, 't0': now_ts,
  'tt': now_ts, 'st': 0, 'te': 0, 'r': '', 'told': [], 'k': k_new, 'k0': k0_new}`, with `c` = `cause_now`.
  The counter is
  `k_new: "{{ 1 if now_ts - s.k0 >= repeat_window else s.k + 1 }}"` and
  `k0_new: "{{ now_ts if now_ts - s.k0 >= repeat_window else s.k0 }}"`.
  The `repeat` message comes in Task 8.

- [ ] **Step 1: Write the failing tests:**

```python
"""Starting an episode: R1 (trigger and tick paths), R2, the trip grace (D5, D48), the cause (D7), R5b (D36)."""

import json

from homeassistant.core import HomeAssistant

from .conftest import IDLE, helper, settle, trip
from .fakes import HEATER, OC, OH, FakePuck


async def test_t2_a_heater_off_at_the_trip_is_never_switched(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                             recovery) -> None:
    await recovery()
    puck.set(HEATER, "off")
    await clock.advance(11)
    await trip(puck)
    await clock.advance(7200)
    assert puck.calls == [] and helper(hass) == json.loads(IDLE)


async def test_t16_an_off_2_s_before_the_trip_still_starts_the_episode(hass: HomeAssistant, puck: FakePuck, seen,
                                                                       clock, recovery) -> None:
    await recovery()
    puck.set(HEATER, "off")
    await clock.advance(2)
    t = int(clock.now())
    await trip(puck)
    state = helper(hass)
    assert (state["p"], state["n"], state["c"], state["t0"], state["due"]) == ("wait", 0, "oc", t, t + 60)


async def test_t18_a_missed_trip_starts_on_the_tick(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                    recovery) -> None:
    await recovery(initial={OC: "on"})                          # on before the automation existed: no trigger
    t = int(clock.now())
    assert helper(hass) == json.loads(IDLE)
    await clock.advance(31)                                     # the tick at t + 30
    state = helper(hass)
    assert (state["p"], state["t0"], state["due"], state["k"], state["k0"]) == ("wait", t + 30, t + 90, 1, t + 30)


async def test_t25_overheat_wins_when_both_read_on(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                   recovery) -> None:
    await recovery()
    t = int(clock.now())
    puck.trip(OH)
    puck.trip(OC)
    await settle()
    state = helper(hass)
    assert (state["p"], state["c"], state["due"]) == ("wait", "oh", t + 600)


async def test_t28_trips_during_wait(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(cooloff_over_current=300)
    t = int(clock.now())
    await trip(puck)
    await clock.advance(60)
    puck.set(OC, "off")
    await trip(puck)                                            # another over-current: tt only
    state = helper(hass)
    assert (state["c"], state["due"], state["tt"]) == ("oc", t + 300, t + 60)
    await clock.advance(60)
    await trip(puck, OH)                                        # an overheat: c = oh, due ≥ now + 10 min
    state = helper(hass)
    assert (state["c"], state["due"], state["tt"]) == ("oh", t + 720, t + 120)


async def test_t34_no_grace_on_the_tick_path(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(second=55, initial={HEATER: "off", OC: "on"})  # HA "starts" at :55 with the switch off
    await clock.advance(65)                                     # the tick 5 s later, and the next
    assert helper(hass) == json.loads(IDLE) and puck.calls == []
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_02_start.py -q`. Expected: T16, T18, T25 and T28
  FAIL (the helper stays idle). T2 and T34 pass already: nothing starts yet.
- [ ] **Step 3: Implement rules 3 and 4 for `idle`, and R5b, in `Decide`.**
  - The trigger path uses `wanted_trig`; the tick path uses `wanted_tick` (D48).
  - R5b sets `tt` = `now_ts`. For an overheat (the trigger id is `oh`, or `cause_now` is `oh`), it also sets `c` =
    `oh` and, in `wait`, `due = [s.due, now_ts + cool_oh_s] | max`.
  - Nothing switches anything yet.
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_02_start.py
git commit -m "feat(hot-tub-recovery): episode start, trip grace, cause and R5b (W-8 R1, R2, R5b; T2, T16, T18, T25, T28, T34)"
```

---

### Task 4: The attempt (§5.3; R3, R6, R7, R10; D8–D12, D34, D38, D44; T1, T8, T9, T20, T21, T22 attempt, T37, RF4)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_03_attempt.py`

**Interfaces:**
- Consumes: R1 from Task 3.
- Produces:
  - `Decide` rule 4 for `wait` (R3: `go` when `reachable`; nothing else yet) and for `probe` past `due` (R10 only:
    `reachable`, no fault and the switch `on` → `{"p":"idle","r":"held","k":s.k,"k0":s.k0}`, P6).
  - The `Attempt` block:
    1. If `reboot_id != ''`: `switch.turn_off` then `switch.turn_on` on it, then `delay` of `settle_s`.
    2. If `clear_ids`: `button.press` on them.
    3. `delay` of `latch_check`, then the fault check. A fault `on` gives `r` = `fault`, with no heater command.
    4. `t_off: "{{ now().timestamp() }}"`, `switch.turn_off` the heater, `delay` of `gap_s`, `switch.turn_on`.
    5. `wait_for_trigger` on the two fault sensors (`from: "off"`, `to: "on"`) with timeout `watch_s`. Then:
       - re-read the faults (→ `trip`);
       - else `fresh_on` (→ `held`);
       - else `notup`.
  - Every service call in steps 1–4 has `continue_on_error: true`.
  - `fresh_on` is `"{{ is_state(heater_id, 'on') and as_timestamp(states[heater_id].last_changed) > t_off }}"`.
  - The outcome:
    - `held` → R7 (`p` `probe`, `due` = `st + hold_s`);
    - `trip`/`fault` → R6 with `tt` = `te` = now and `c` = the sensor's cause;
    - `notup` → R6 with `te` = now.
  - R6's `due` = now + `fail_delay`. In this task `fail_delay` is `"{{ quick_s }}"`; Task 5 puts in the full
    template.
  - Then the second `Write` (the `Tell` copy comes in Task 5).

- [ ] **Step 1: Write the failing tests:**

```python
"""The attempt (§5.3): reboot, settle, clear, latch check, off and on, watch; R3, R6, R7, R10."""

from homeassistant.core import HomeAssistant

from .conftest import MINIMAL, events, helper, rel, starts, switch_ons, trip
from .fakes import CLEAR_OC, CLEAR_OH, HEATER, OC, OH, REBOOT, FakePuck


async def test_t1_happy_path_over_current(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    t = clock.now()
    await trip(puck)
    await clock.advance(59)
    assert puck.calls == []                                     # nothing before the cool-off
    await clock.advance(141)                                    # to t + 200, past the watch
    assert rel(puck, t) == [(90, "turn_off", REBOOT), (90, "turn_on", REBOOT), (100, "press", CLEAR_OC),
                            (100, "press", CLEAR_OH), (135, "turn_off", HEATER), (138, "turn_on", HEATER)]
    state = helper(hass)
    assert (state["p"], state["n"], state["r"], state["due"]) == ("probe", 1, "held", int(t) + 90 + 3600)
    await clock.advance(3600)
    assert helper(hass) == {"p": "idle", "r": "held", "k": 1, "k0": int(t)}
    assert len(puck.calls) == 6 and events(seen) == []


async def test_t8_an_overheat_waits_10_min(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    t = clock.now()
    await trip(puck, OH)
    a1 = await clock.until(lambda: starts(puck), 700, "attempt 1")
    assert t + 600 <= a1 < t + 660


async def test_t9_a_fault_still_on_after_the_reboot_blocks_the_switch_on(hass: HomeAssistant, puck: FakePuck,
                                                                         seen, clock, recovery) -> None:
    await recovery(clear_buttons=[CLEAR_OC])                    # no clear button for the overheat
    await trip(puck, OH)
    await clock.until(lambda: helper(hass).get("r") == "fault", 720, "r = fault")
    assert [(s, e) for _, s, e in puck.calls] == [("turn_off", REBOOT), ("turn_on", REBOOT), ("press", CLEAR_OC)]
    assert helper(hass)["p"] == "wait"


async def test_t37_the_latch_check_waits_for_the_devices_repeat(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                recovery) -> None:
    await recovery()
    puck.latch_survives_reboot.add(OH)                          # the device still holds it (V6-negative, N6)
    await trip(puck, OH)
    await clock.until(lambda: helper(hass).get("r") == "fault", 720, "r = fault")
    assert [e for _, s, e in puck.calls if e == HEATER] == []


async def test_t20_a_raising_turn_on_is_notup(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                              caplog) -> None:
    await recovery()
    puck.fail("turn_on", HEATER)
    await trip(puck)
    await clock.advance(200)
    state = helper(hass)
    assert (state["p"], state["r"], state["n"]) == ("wait", "notup", 1)
    assert hass.states.get(HEATER).state == "off" and state["due"] == state["te"] + 60
    assert "Error executing script" not in caplog.text and "Unexpected error" not in caplog.text


async def test_t21_a_reboot_switch_already_on_is_written_off_then_on(hass: HomeAssistant, puck: FakePuck, seen,
                                                                    clock, recovery) -> None:
    await recovery()
    assert hass.states.get(REBOOT).state == "on"
    await trip(puck)
    await clock.advance(200)
    assert [(s, e) for _, s, e in puck.calls if e == REBOOT] == [("turn_off", REBOOT), ("turn_on", REBOOT)]


async def test_t22_an_attempt_without_optional_inputs(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                      recovery) -> None:
    await recovery(inputs=MINIMAL)
    t = clock.now()
    puck.set(OC, "on")                                          # a device that idles the alarm itself
    await clock.advance(20)
    puck.set(OC, "off")
    await clock.advance(180)
    assert rel(puck, t) == [(125, "turn_off", HEATER), (128, "turn_on", HEATER)]
    assert helper(hass)["p"] == "probe"


async def test_rf4_a_hand_written_wait_runs_the_attempt(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                       recovery) -> None:
    await recovery(helper_value='{"p":"wait","due":0}')
    t = clock.now()
    await clock.advance(31)
    assert starts(puck) == [t + 30]
    state = helper(hass)
    assert (state["p"], state["n"], state["c"]) == ("try", 1, "oc") and seen.log == []
    await clock.advance(200)
    assert helper(hass)["p"] == "probe" and len(switch_ons(puck)) == 1
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_03_attempt.py -q`. Expected: FAIL, because no attempt
  runs (`starts(puck)` stays empty, so `until` raises its assertion).
- [ ] **Step 3: Implement R3, the `Attempt` block, R6 (quick only), R7 and R10.**
  - R3 writes the `try` object (see "The blueprint's shape") **through `Write` before the first command**. Keep it
    as `try_obj` for Task 7's P2.
  - The attempt's `n` is the `try` object's `n`.
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_03_attempt.py
git commit -m "feat(hot-tub-recovery): the attempt — reboot, clear, 35-s latch check, off/on, watch (W-8 §5.3; T1, T8, T9, T20–T22, T37, RF4)"
```

---

### Task 5: Failures, the schedule and the limit (R6, R8, R9; D14–D16, D26, D28, D37, P4; T3–T5, T10, T10b, T23, T29, RF3)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_04_schedule.py`

**Interfaces:**
- Consumes: the attempt from Task 4.
- Produces:
  - the full `fail_delay` and `limit_now` templates (see "The blueprint's shape"), in both places;
  - R8 in `Decide`:
    - trigger `oc`/`oh` in `probe`;
    - and a tick in `probe` that reads a fault, after the `due` branch (P4);
  - R10 now needs no fault `on`;
  - the `Tell` block (both copies) for `event` = `limit`:
    - `told` gets `limit` in the same write;
    - the message variables of §6.2;
    - `persistent_notification.create` with `notification_id: "{{ note_id }}"`, `title: "{{ recovery_title }}"` and
      `message: "{{ recovery_message }}"`;
    - then `- sequence: !input notify_actions` with `continue_on_error: true`, last.
  - `recovery_message` for every event is one `choose`-free template keyed on `event`, with the Global Constraints
    copy. Write all five texts now; later tasks only set the event.

- [ ] **Step 1: Write the failing tests:**

```python
"""Failures and the schedule: R6, R8, R9 (D14–D16, D26, D28, D37), the limit message."""

from homeassistant.core import HomeAssistant

from .conftest import events, helper, starts, trip
from .fakes import OC, OH, FakePuck


async def test_t3_one_retrip_retries_after_quick_retry(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                       recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: len(starts(puck)) == 2, 400, "attempt 2")
    a1, a2 = starts(puck)
    assert a1 + 75 + 60 <= a2 < a1 + 75 + 120
    await clock.advance(200)
    assert helper(hass)["p"] == "probe"


async def test_t4_two_failures_back_off_10_min(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                               recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(2)
    await trip(puck)
    await clock.until(lambda: len(starts(puck)) == 3, 1200, "attempt 3")
    _, a2, a3 = starts(puck)
    assert a2 + 75 + 600 <= a3 < a2 + 75 + 660


async def test_t5_one_limit_message_then_hourly(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(5)
    await trip(puck)
    await clock.until(lambda: len(starts(puck)) == 3, 1200, "attempt 3")
    a3 = starts(puck)[2]
    await clock.advance(a3 + 74 - clock.now())
    assert events(seen) == []                                   # not before failure 3
    await clock.advance(2)
    assert events(seen) == ["limit"] and helper(hass)["told"] == ["limit"]
    await clock.until(lambda: len(starts(puck)) == 5, 2 * 3700, "attempt 5")
    _, _, a3, a4, a5 = starts(puck)
    assert a3 + 75 + 3600 <= a4 < a3 + 75 + 3660 and a4 + 75 + 3600 <= a5 < a4 + 75 + 3660
    await clock.advance(120)
    assert events(seen) == ["limit"]


async def test_t23_an_overheat_failure_waits_10_min(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                    recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(1, sensor=OH)
    await trip(puck)
    await clock.until(lambda: len(starts(puck)) == 2, 1000, "attempt 2")
    a1, a2 = starts(puck)
    assert a1 + 75 + 600 <= a2 < a1 + 75 + 660 and helper(hass)["c"] == "oh"


async def test_t10_a_trip_in_the_probe_is_a_failure(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                    recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(1, after=180)
    await trip(puck)
    a1 = await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(48 + 180 + 1)
    state = helper(hass)
    assert (state["p"], state["n"], state["r"], state["tt"]) == ("wait", 1, "trip", int(a1) + 228)
    a2 = await clock.until(lambda: len(starts(puck)) == 2, 200, "attempt 2")
    assert a1 + 228 + 60 <= a2 < a1 + 228 + 120


async def test_t10b_a_recover_trip_cycle_reaches_the_limit(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                           recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(10, after=1800)                      # every attempt passes the watch, trips 30 min later
    await trip(puck)
    await clock.until(lambda: "limit" in events(seen), 4 * 3600, "the limit message")
    assert helper(hass)["n"] == 3 and events(seen) == ["limit"]
    await clock.advance(3 * 3600)
    assert events(seen) == ["limit"] and helper(hass)["n"] >= 5


async def test_t29_a_fault_back_at_the_end_of_the_hold_is_a_failure(hass: HomeAssistant, puck: FakePuck, seen,
                                                                    clock, recovery) -> None:
    await recovery()
    await trip(puck)
    a1 = await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(a1 + 3600 - 30 - clock.now())           # 30 s before the hold window ends
    puck.set(OC, "unavailable")
    puck.set(OC, "on")                                          # back as unavailable → on: no trigger (D35)
    await clock.advance(31)
    state = helper(hass)
    assert (state["p"], state["r"], state["n"]) == ("wait", "trip", 1)


async def test_rf3_a_limit_of_one_messages_at_the_first_failure(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                recovery) -> None:
    await recovery(attempt_limit=1)
    puck.trip_on_switch_on(2)
    await trip(puck)
    a1 = await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(76)
    assert events(seen) == ["limit"]
    a2 = await clock.until(lambda: len(starts(puck)) == 2, 3700, "attempt 2")
    assert a1 + 75 + 3600 <= a2 < a1 + 75 + 3660
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_04_schedule.py -q`. Expected: T4, T5, T10, T10b, T23,
  T29 and RF3 FAIL. T3 passes already (Task 4 retries after `quick_retry`).
- [ ] **Step 3: Implement the full R9 schedule, R8 (P4 order), R10's fault check and the `Tell` block for `limit`.**
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_04_schedule.py
git commit -m "feat(hot-tub-recovery): failure schedule, probe trips and the limit message (W-8 R8, R9; T3–T5, T10, T10b, T23, T29, RF3)"
```

---

### Task 6: Reachability and the dead node (R4, R6d, R10u, R10f, R11; D18, D19, D35, D38, D39; T11, T12, T27, T30, T31)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_05_dead.py`

**Interfaces:**
- Consumes: the `Tell` block from Task 5.
- Produces:
  - R4 (`wait` past `due`, not `reachable` → `{… 'p': 'dead', 'due': 0}`, plus event `dead` if `'dead' not in
    s.told`).
  - R6d: the attempt's time-out branch checks `reachable` **before** `fresh_on` → `r` = `dead`, `p` = `dead`, the
    `dead` event once.
  - R10u: `probe` past `due`, not reachable → no write, except event `dead` once when `'limit' in s.told and 'dead'
    not in s.told`.
  - R10f: reachable, no fault, switch not `on` → R6-like failure with `r` = `notup`.
  - R11: `dead` and `reachable`, on a tick or on the `alive` trigger → `wait` with `due` = `now_ts`. *n* is kept.
  - The `Tell` block creates the persistent notification for `dead` too.

- [ ] **Step 1: Write the failing tests:**

```python
"""Reachability and the dead node: R4, R6d, R10u, R10f, R11 (D18, D19, D35, D38, D39)."""

import pytest
from homeassistant.core import HomeAssistant

from .conftest import events, helper, starts, switch_ons, trip
from .fakes import HEATER, OC, FakePuck


async def to_dead(hass: HomeAssistant, puck: FakePuck, clock, unavailable: bool = False) -> None:
    """Attempt 1 trips; the node dies before attempt 2 is due (R4)."""
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise", unavailable=unavailable)
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")


async def test_t11_a_dead_node_at_the_due_time(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    await to_dead(hass, puck, clock)
    await clock.advance(3 * 3600)
    assert len(puck.calls) == 6 and events(seen) == ["dead"]    # attempt 1's six calls, none since
    puck.alive()
    back = clock.now()
    a2 = await clock.until(lambda: len(starts(puck)) == 2, 120, "attempt 2")
    assert a2 < back + 60
    await clock.advance(200)
    assert (helper(hass)["p"], helper(hass)["n"]) == ("probe", 2)


async def test_t12_an_unavailable_switch_is_unreachable(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                        recovery) -> None:
    await recovery(node_status_sensor=[])
    await to_dead(hass, puck, clock, unavailable=True)
    await clock.advance(3 * 3600)
    assert len(puck.calls) == 6 and events(seen) == ["dead"]
    puck.alive()
    back = clock.now()
    a2 = await clock.until(lambda: len(starts(puck)) == 2, 180, "attempt 2")
    assert a2 < back + 120


async def test_t27_the_node_back_after_a_power_cut(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                   recovery) -> None:
    await recovery()
    await to_dead(hass, puck, clock, unavailable=True)
    tt = helper(hass)["tt"]
    puck.set(HEATER, "off")
    puck.set(OC, "on")                                          # the power-failure state, back from unavailable
    await clock.advance(15)                                     # past trip_grace
    state = helper(hass)
    assert (state["p"], state["tt"]) == ("dead", tt) and events(seen) == ["dead"]
    puck.alive()
    await clock.until(lambda: len(switch_ons(puck)) == 2, 200, "attempt 2's switch-on")


@pytest.mark.parametrize("mode", ["raise", "silent"])
async def test_t30_the_node_dies_at_the_first_command(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                      mode: str) -> None:
    await recovery()
    puck.die_at_next_call(mode)
    await trip(puck)
    await clock.until(lambda: helper(hass)["p"] == "dead", 300, "dead")
    state = helper(hass)
    assert (state["r"], state["n"]) == ("dead", 1) and events(seen) == ["dead"]
    assert hass.states.get(HEATER).state == "on"                # the stale on (§2.1)
    await clock.advance(1800)
    assert helper(hass)["p"] == "dead" and events(seen) == ["dead"]
    puck.alive()
    await clock.until(lambda: helper(hass)["p"] == "probe", 300, "attempt 2 holds")


async def test_t31_the_node_dies_in_the_probe(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    await trip(puck)
    a1 = await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(600)
    puck.dead("silent", unavailable=True)                       # a driver restart while dead: no on → off report
    await clock.advance(a1 + 3600 + 600 - clock.now())          # 10 min past the hold window
    assert helper(hass)["p"] == "probe" and events(seen) == []
    puck.alive({HEATER: "off"})                                 # unavailable → off: no cancel (D35)
    await clock.advance(61)
    assert (helper(hass)["p"], helper(hass)["r"]) == ("wait", "notup")
    await clock.until(lambda: len(switch_ons(puck)) == 2, 200, "attempt 2's switch-on")
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_05_dead.py -q`. Expected: FAIL. Without R4 the attempt
  runs against the dead node, and T30's watch ends `notup`, not `dead`.
- [ ] **Step 3: Implement R4, R6d, R10u, R10f, R11 and the `dead` notification.**
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_05_dead.py
git commit -m "feat(hot-tub-recovery): reachability and the dead node (W-8 R4, R6d, R10u, R10f, R11; T11, T12, T27, T30, T31)"
```

---

### Task 7: Cancels and hand stops (R5; D20, D21, D42, D49, D50, D55, P1, P2, P6; T15, T16 own `off`, T17, T28 probe, T32, T33, T43, T44, RF1, RF2)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_06_cancel.py`

**Interfaces:**
- Consumes: everything so far.
- Produces:
  - `Decide` rule 1 (`wanted_entity` reads `off`, by trigger or tick, in `wait`/`probe`/`dead`).
  - Rule 2: the `off` trigger, not `own_off` → `wait_for_trigger` on the faults for `trip_grace`. A fault is a trip
    for this phase: R5b in `wait`/`dead`, R8 in `probe`, with `cause_now` read again. Otherwise cancel.
  - The cancel writes `{"p":"idle","r":"cancel","k":s.k,"k0":s.k0}` (P6). It sets event `stop` if `'limit' in
    s.told or 'dead' in s.told`, and `Tell` dismisses the notification for `stop`.
  - Rule 4 for a bare idle (P1).
  - R3 also needs `wanted_tick` when `wanted_set`.
  - The attempt:
    - at step 4, before the heater `off`, it checks `wanted_entity` (`off` → cancel) and P2
      (`states(helper_id) == try_obj | to_json`, else `stop` with no write);
    - in step 5, a second `wait_for_trigger` trigger is the heater `from: "on"` `to: "off"`. A heater `off` waits up
      to `trip_grace` for a fault (→ `trip`), else cancels;
    - before the outcome write it checks P2 again.

- [ ] **Step 1: Write the failing tests:**

```python
"""Cancels and hand stops: R5 with the two-sided grace (D21, D42, D49, D50), wanted_entity (D20), P1, P2."""

import json

from homeassistant.core import HomeAssistant

from .conftest import IDLE, NOTE, WANTED, episode, events, helper, set_helper, settle, starts, switch_ons, trip
from .fakes import HEATER, OC, OH, FakePuck

WANT = {"wanted_entity": WANTED}


async def wanted(hass: HomeAssistant, state: str) -> None:
    await hass.services.async_call("input_boolean", f"turn_{state}", {"entity_id": WANTED}, blocking=True)
    await settle()


def outcome(hass: HomeAssistant) -> tuple[str, str | None]:
    return helper(hass)["p"], helper(hass).get("r")


async def test_t15_a_manual_off_in_wait_cancels_silently(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                         recovery) -> None:
    await recovery(cooloff_over_current=600)
    await trip(puck)
    await clock.advance(300)
    puck.set(HEATER, "off")
    await clock.advance(15)
    assert outcome(hass) == ("idle", "cancel")
    await clock.advance(7200)
    assert puck.calls == [] and events(seen) == []


async def test_t15_a_manual_off_after_the_limit_sends_stop(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                           recovery) -> None:
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(n=3, due=now + 3600, tt=now - 600, te=now - 600, r="trip", told=["limit"]))
    puck.set(HEATER, "off")
    await clock.advance(15)
    assert events(seen) == ["stop"] and [c.data["notification_id"] for c in seen.dismiss] == [NOTE]
    assert outcome(hass) == ("idle", "cancel")


async def test_t16_the_devices_off_3_s_after_the_trip_does_not_cancel(hass: HomeAssistant, puck: FakePuck, seen,
                                                                      clock, recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.advance(3)
    puck.set(HEATER, "off")
    await clock.advance(15)
    assert helper(hass)["p"] == "wait"
    await clock.until(lambda: switch_ons(puck), 200, "the attempt's switch-on")


async def test_t17_wanted_off_means_no_episode(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(**WANT)
    await wanted(hass, "off")
    await trip(puck)
    await clock.advance(7200)
    assert puck.calls == [] and helper(hass) == json.loads(IDLE)


async def test_t17_wanted_on_with_a_latched_fault_starts_on_the_tick(hass: HomeAssistant, puck: FakePuck, seen,
                                                                     clock, recovery) -> None:
    await recovery(initial={HEATER: "off", OC: "on"}, **WANT)
    await clock.advance(31)
    assert helper(hass)["p"] == "wait"


async def test_t17_wanted_off_in_wait_cancels(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(cooloff_over_current=600, **WANT)
    await trip(puck)
    await clock.advance(120)
    await wanted(hass, "off")
    assert outcome(hass) == ("idle", "cancel")
    await clock.advance(3600)
    assert puck.calls == []


async def test_t17_wanted_off_during_steps_1_to_3_blocks_the_switch_on(hass: HomeAssistant, puck: FakePuck, seen,
                                                                       clock, recovery) -> None:
    await recovery(**WANT)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(20)
    await wanted(hass, "off")
    await clock.advance(200)
    assert switch_ons(puck) == [] and outcome(hass) == ("idle", "cancel")


async def test_t28_the_devices_off_after_a_trip_in_the_probe_does_not_cancel(hass: HomeAssistant, puck: FakePuck,
                                                                            seen, clock, recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(300)                                    # in the probe
    await trip(puck)
    await clock.advance(3)
    puck.set(HEATER, "off")
    await clock.advance(15)
    assert outcome(hass) == ("wait", "trip")


async def test_t32_a_manual_off_in_the_watch_cancels(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                     recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.until(lambda: switch_ons(puck), 200, "the switch-on")
    await clock.advance(20)
    puck.set(HEATER, "off")
    await clock.advance(3600)
    assert len(switch_ons(puck)) == 1 and outcome(hass) == ("idle", "cancel")


async def test_t33_wanted_off_in_the_watch_cancels_at_the_next_tick(hass: HomeAssistant, puck: FakePuck, seen,
                                                                    clock, recovery) -> None:
    await recovery(**WANT)
    await trip(puck)
    await clock.until(lambda: switch_ons(puck), 200, "the switch-on")
    await clock.advance(10)
    await wanted(hass, "off")                                   # the trigger is dropped: the run is busy
    await clock.advance(120)
    assert outcome(hass) == ("idle", "cancel")
    calls = len(puck.calls)
    await clock.advance(3600)
    assert len(puck.calls) == calls


async def test_t33_wanted_off_in_probe_and_in_dead_cancels(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                           recovery) -> None:
    await recovery(**WANT)
    await trip(puck)
    await clock.until(lambda: helper(hass)["p"] == "probe", 300, "probe")
    await wanted(hass, "off")
    await clock.advance(1)
    assert outcome(hass) == ("idle", "cancel")
    await wanted(hass, "on")
    puck.dead("raise")
    now = int(clock.now())
    await set_helper(hass, episode(p="dead", due=0, tt=now - 600, te=now - 600, told=["dead"]))
    await wanted(hass, "off")
    await clock.advance(61)
    assert outcome(hass) == ("idle", "cancel") and events(seen) == ["stop"]


async def test_t43_an_off_4_s_before_an_overheat_does_not_cancel(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                 recovery) -> None:
    await recovery(cooloff_over_current=600)
    await trip(puck)
    await clock.advance(120)
    puck.set(HEATER, "off")
    await clock.advance(4)
    await trip(puck, OH)
    await clock.advance(10)
    assert (helper(hass)["p"], helper(hass)["c"]) == ("wait", "oh")


async def test_t44_the_reboots_late_off_does_not_cancel(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                        recovery) -> None:
    await recovery()
    puck.fail("turn_off", HEATER)
    puck.fail("turn_on", HEATER)                                # the switch keeps a stale on: notup (P7)
    puck.reboot_off_delay = 114                                 # the reboot's own off, 6 s after the watch ends
    await trip(puck)
    await clock.until(lambda: helper(hass).get("r") == "notup", 300, "r = notup")
    await clock.advance(20)
    assert helper(hass)["p"] == "wait" and hass.states.get(HEATER).state == "off"


async def test_rf1_a_hand_stop_while_dead_holds(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise")
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    await set_helper(hass, '{"p":"idle"}')                      # his stop (§5.6)
    await clock.advance(600)
    assert helper(hass) == {"p": "idle"} and events(seen) == ["dead"]
    calls = len(puck.calls)
    puck.alive()                                                # the fault and the switch still read on
    await clock.advance(600)
    assert len(puck.calls) == calls
    puck.set(OC, "off")
    await clock.advance(61)
    assert helper(hass)["p"] == "idle" and helper(hass)["k"] == 0
    await trip(puck)
    assert helper(hass)["p"] == "wait"                          # a new trip still starts an episode


async def test_rf2_a_hand_stop_during_an_attempt_wins(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                      recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(20)                                     # steps 1–3
    await set_helper(hass, '{"p":"idle"}')
    await clock.advance(7200)
    assert [e for _, s, e in puck.calls if e == HEATER] == [] and events(seen) == []
    assert helper(hass)["p"] == "idle"
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_06_cancel.py -q`. Expected:
  - FAIL: T15 (both), T17 (wait cancel, steps 1–3), T32, T33, RF1 and RF2.
  - Already pass: T16, T28, T43 and T44 (nothing cancels yet). Task 11's mutations M26, M43, M60 and M59 are their
    real proof.
- [ ] **Step 3: Implement rules 1 and 2, the bare-idle rule (P1), the `wanted` checks, the watch's heater `off`,
  P2's two checks and the `stop` event.**
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_06_cancel.py
git commit -m "feat(hot-tub-recovery): cancels, wanted_entity, the hand stop holds (W-8 R5, D42, D49, D50, P1, P2; T15–T17, T28, T32, T33, T43, T44, RF1, RF2)"
```

---

### Task 8: Messages (D23, D24, D43, D53, D54; T6, T7, T38, T39, T40, T41, T42)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_07_messages.py`

**Interfaces:**
- Consumes: `Tell` (Task 5) and the R1 counter (Task 3).
- Produces:
  - event `recovered` at R10 when `'limit' in s.told or 'dead' in s.told`, and `Tell` dismisses for it;
  - event `repeat` at R1 when `k_new == limit` (no persistent notification).

  Everything else these tests check may already hold. Any red test here is a finding against Tasks 5–7, fixed in
  this task.

- [ ] **Step 1: Write the failing tests:**

```python
"""Messages: limit, dead, stop, recovered, repeat (§6.2; D23, D24, D43, D53, D54)."""

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .conftest import HELPER, NOTE, events, helper, starts, trip
from .fakes import HEATER, FakePuck

LIMIT_TEXT = ("Hot tub heater: over-current — 3 restarts failed. Trying again every 60 min until it works. "
              f'To end it, set {HELPER} to {{"p":"idle"}}; turning the automation off only pauses it.')
DEAD_TEXT = ("Hot tub heater: over-current, but the Z-Wave device does not answer. Recovery is paused until it is "
             f'back, and then it switches the heater on again. To end it, set {HELPER} to {{"p":"idle"}}; '
             "turning the automation off only pauses it.")


def ids(calls: list[ServiceCall]) -> list[str]:
    return [c.data["notification_id"] for c in calls]


async def held_idle(hass: HomeAssistant, clock, limit: float = 2 * 3600) -> None:
    await clock.until(lambda: helper(hass)["p"] == "idle" and helper(hass).get("r") == "held", limit, "held")


async def to_dead_and_back(hass: HomeAssistant, puck: FakePuck, clock) -> None:
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise")
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    puck.alive()
    await held_idle(hass, clock)


async def test_t6_recovered_after_the_limit(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(3)
    await trip(puck)
    await clock.until(lambda: len(starts(puck)) == 4, 3 * 3700, "attempt 4")
    a4 = starts(puck)[3]
    await clock.advance(a4 + 3600 - 1 - clock.now())
    assert events(seen) == ["limit"]                            # none before the hold window ends
    await clock.advance(2)
    assert events(seen) == ["limit", "recovered"] and helper(hass)["p"] == "idle"
    assert ids(seen.dismiss) == [NOTE]


async def test_t7_a_silent_recovery(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == [] and seen.create == [] and seen.dismiss == []


@pytest.mark.parametrize("action", ["test.missing", "test.raising"])
async def test_t38_a_failing_notify_changes_nothing_else(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery,
                                                         caplog, action: str) -> None:
    async def raising(call: ServiceCall) -> None:
        raise HomeAssistantError("the phone is unreachable")

    hass.services.async_register("test", "raising", raising)
    await recovery(notify_actions=[{"action": action}])
    puck.trip_on_switch_on(4)
    await trip(puck)
    await clock.until(lambda: "limit" in helper(hass).get("told", []), 1500, "the limit transition")
    assert ids(seen.create) == [NOTE]
    await clock.until(lambda: len(starts(puck)) == 5, 2 * 3700, "attempt 5")
    _, _, a3, a4, a5 = starts(puck)
    assert a3 + 75 + 3600 <= a4 < a3 + 75 + 3660 and a4 + 75 + 3600 <= a5 < a4 + 75 + 3660
    assert ids(seen.create) == [NOTE]
    await held_idle(hass, clock, 3700)
    assert ids(seen.dismiss) == [NOTE] and "TemplateError" not in caplog.text


async def test_t39_recovered_after_only_dead(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    await to_dead_and_back(hass, puck, clock)
    assert events(seen) == ["dead", "recovered"]


async def test_t40_created_at_the_limit_and_dismissed_at_stop(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(3)
    await trip(puck)
    await clock.until(lambda: "limit" in events(seen), 1500, "limit")
    (create,) = seen.create
    assert (create.data["notification_id"], create.data["title"], create.data["message"]) == (
        NOTE, "Hot tub heater recovery", LIMIT_TEXT)
    await clock.advance(300)
    puck.set(HEATER, "off")
    await clock.advance(15)
    assert events(seen) == ["limit", "stop"] and ids(seen.dismiss) == [NOTE]


async def test_t40_created_at_dead_and_dismissed_at_recovered(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery) -> None:
    await recovery()
    await to_dead_and_back(hass, puck, clock)
    (create,) = seen.create
    assert (create.data["notification_id"], create.data["message"]) == (NOTE, DEAD_TEXT)
    assert ids(seen.dismiss) == [NOTE]


async def test_t41_message_variables(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    puck.trip_on_switch_on(3)
    await trip(puck)
    await clock.until(lambda: "recovered" in events(seen), 3 * 3700, "recovered")
    limit, recovered = (c.data for c in seen.notify)
    assert limit == {"event": "limit", "title": "Hot tub heater recovery", "message": LIMIT_TEXT,
                     "attempts": 3, "cause": "over-current", "heater": "Hot tub heater"}
    assert recovered == {"event": "recovered", "title": "Hot tub heater recovery",
                         "message": "Hot tub heater has run for 60 min without a fault after 4 restarts.",
                         "attempts": 4, "cause": "over-current", "heater": "Hot tub heater"}


async def test_t42_repeat_trips(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    t0 = int(clock.now())
    for _ in range(2):
        await trip(puck)
        await held_idle(hass, clock)
    assert events(seen) == [] and helper(hass)["k"] == 2
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == ["repeat"] and helper(hass)["k"] == 3
    assert seen.notify[0].data["message"] == "Hot tub heater: 3 faults in the last 24 h. Something keeps tripping it."
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == ["repeat"]
    await clock.advance(t0 + 86400 - clock.now())
    await trip(puck)
    assert (helper(hass)["k"], helper(hass)["k0"]) == (1, int(clock.now()))
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_07_messages.py -q`. Expected: FAIL for T6, T39, T41
  (no `recovered`) and T42 (no `repeat`). T7, T38 and T40 may already pass.
- [ ] **Step 3: Implement `recovered` and `repeat`.**
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_07_messages.py
git commit -m "feat(hot-tub-recovery): recovered and repeat messages (W-8 D23, D53, D54; T6, T7, T38–T42)"
```

---

### Task 9: Restart, reload and one run at a time (R12; D1, D13, D17; T13, T14, T24)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml` (R12)
- Test: `tests/hot_tub/test_08_restart.py`

**Interfaces:**
- Consumes: `load_restore_state(hass, hass_storage, *states)` from `tests/template_helpers.py` (W-10, `4c4833b`) and
  `reload_automation` from Task 1.
- Produces: `Decide` rule 4 for `try` (R12):
  - the object becomes `wait` with `r` = `stale` and `te` = now;
  - `due` = now + `fail_delay`, with `n_fail` = `s.n` and `c_fail` = `s.c`;
  - `limit` if `limit_now`.

- [ ] **Step 1: Write the failing tests:**

```python
"""Restart, reload and one run at a time (§5.5; D1, D13, D17)."""

import json

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from ..template_helpers import load_restore_state
from .conftest import AUTOMATION, HELPER, episode, helper, reload_automation, starts, switch_ons, trip
from .fakes import OC, FakePuck


async def test_t13_a_restart_in_wait_resumes(hass: HomeAssistant, hass_storage, puck: FakePuck, seen, clock,
                                             recovery) -> None:
    now0 = int(clock.now())                                     # 14:00:00; recovery() moves to 14:00:30
    seeded = episode(due=now0 + 150, t0=now0 - 600, tt=now0 - 600, k0=now0 - 600)
    # the helper's registry entry outlives a restart, as on a live instance (W-10)
    er.async_get(hass).async_get_or_create("input_text", "input_text", "hot_tub_heater_recovery",
                                           suggested_object_id="hot_tub_heater_recovery")
    await load_restore_state(hass, hass_storage, (State(HELPER, json.dumps(seeded, separators=(",", ":"))), None))
    puck.trip(OC)                                               # still latched, as the device left it
    await recovery(boot=True, helper_value=None)
    assert helper(hass) == seeded
    await clock.advance(149)
    assert starts(puck) == []
    await clock.advance(1)                                      # the first tick at or after due
    assert starts(puck) == [now0 + 180]


async def test_t14_a_reload_in_try_counts_as_stale(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                   recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.advance(90 + 60)                                # attempt 1 is in its watch
    state = helper(hass)
    assert state["p"] == "try"
    await reload_automation(hass)
    stale_at = await clock.until(lambda: helper(hass).get("r") == "stale", 400, "r = stale")
    assert state["st"] + 228 <= stale_at < state["st"] + 228 + 60
    a2 = await clock.until(lambda: len(starts(puck)) == 2, 200, "attempt 2")
    assert stale_at + 60 <= a2 < stale_at + 120


async def test_t24_one_run_at_a_time(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery()
    seen_current: list[int] = []

    @callback
    def record(event) -> None:
        seen_current.append(event.data["new_state"].attributes.get("current", 0))

    async_track_state_change_event(hass, [AUTOMATION], record)
    puck.trip_on_switch_on(1)                                   # a trip trigger inside the watch
    await trip(puck)
    await clock.advance(400)                                    # attempt 1 spans a tick; attempt 2 follows
    assert seen_current and max(seen_current) == 1
    assert len(switch_ons(puck)) == 2                           # both attempts ran to their switch-on
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_08_restart.py -q`. Expected: T14 FAIL (stuck in `try`,
  so `until` raises). T13 and T24 may pass already; M21 and M35 are their proof in Task 11.
- [ ] **Step 3: Implement R12.**
- [ ] **Step 4: Run them.** `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q` (the whole suite).
  Expected: all pass. The count is the master count plus this branch's tests; record it in the commit message
  body.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_08_restart.py
git commit -m "feat(hot-tub-recovery): stale guard after a reload or restart (W-8 R12; T13, T14, T24)"
```

---

### Task 10: README section and blueprint description (D55, D56)

**Files:**
- Modify: `README.md`, inserting before `## Development`, and `automation/hot_tub_heater_recovery.yaml` (the
  `description:`)
- Test: `tests/hot_tub/test_09_docs.py`

**Interfaces:**
- Consumes: `REPO`, `BLUEPRINT` and `blueprint()` from Task 1.

- [ ] **Step 1: Write the failing tests:**

```python
"""The README section and the blueprint description (D55, D56)."""

from .conftest import REPO, blueprint

HEADING = "## Hot tub heater recovery (`automation/hot_tub_heater_recovery.yaml`)"
BADGE = ("https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2F"
         "jmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fhot_tub_heater_recovery.yaml")


def section() -> str:
    return (REPO / "README.md").read_text().split(HEADING)[1].split("\n## ")[0]


def test_readme_has_the_import_badge_and_the_helper_rule() -> None:
    text = section()
    assert BADGE in text and "max length 255" in text and "no initial value" in text


def test_readme_says_how_to_stop_an_episode() -> None:
    text = section()
    assert '{"p":"idle"}' in text and "only pauses" in text


def test_readme_lists_every_input() -> None:
    _, inputs = blueprint()
    text = section()
    assert [name for name, spec in inputs.items() if spec["name"] not in text] == []


def test_the_description_names_the_spec() -> None:
    document, _ = blueprint()
    assert "docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md" in document["blueprint"]["description"]
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_09_docs.py -q`. Expected: FAIL (`IndexError`: no
  section).
- [ ] **Step 3: Write the section.** Use this text. The table's input names must be the blueprint's `name:` values:
  give every input a `name:` that matches its row here.

````markdown
## Hot tub heater recovery (`automation/hot_tub_heater_recovery.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fhot_tub_heater_recovery.yaml)

Brings a heater back after its Z-Wave relay trips on over-current or overheat (built for a Shelly Wave 1PM Mini).
Home Assistant 2026.10 or newer.

- **His manual sequence, by itself.** After a cool-off (60 s for over-current, 10 min for overheat), it reboots the
  device, presses its "Idle … status" buttons, waits 35 s to see whether the device reports the fault again, then
  switches the heater off and on and watches it for 60 s.
- **Back-off.** One quick retry after a minute, then every 10 minutes. After 3 failed restarts it sends one message
  and keeps trying every 60 minutes until a restart holds for an hour. Then it sends one more message.
- **Never on by itself.** It recovers only a heater that was on when it tripped. Switching the heater off ends the
  episode.
- **A dead Z-Wave node** gets no commands. You get one message, and recovery resumes when the node answers again.
- **Restart-proof.** The episode lives in a helper, so an HA restart or an automation reload picks it up again.

### Before you create the automation

Create a **Text** helper (Settings → Devices & services → Helpers) with **max length 255**, mode text, and no
initial value. One helper per heater. If the helper is shorter, the automation does nothing and shows a notification
saying so.

### Stopping an episode

Set the helper to `{"p":"idle"}` (Developer tools → States, or the helper's dialog). That ends the episode, even
while the device does not answer. Turning the automation off only pauses it: the next attempt can switch the heater
on when you turn the automation on again. If *Wanted* is set, turning it off also ends the episode.

| Input | Default | Notes |
|---|---|---|
| Heater switch | required | the relay |
| Over-current sensor | required | |
| Overheat sensor | none | |
| Clear buttons | none | the device's "Idle … status" buttons, the heat-alarm one included (enable it first; enabling it reloads Z-Wave JS) |
| Reboot switch | none | Z-Wave "Device Reboot" |
| Node status sensor | none | Z-Wave "Node status"; `dead` = no commands |
| Wanted | none | an entity that says whether the heater should be on (a thermostat); empty = the switch at the trip decides |
| Episode helper | required | the Text helper above |
| Over-current cool-off | 60 s | |
| Overheat cool-off | 10 min | also the shortest pause after an overheat |
| Reboot settle | 10 s | |
| Off/on gap | 3 s | |
| Watch | 60 s | |
| Hold window | 60 min | how long a restart must hold before the episode ends |
| Quick retry | 1 min | after the first failure |
| Back-off | 10 min | after later failures |
| Attempt limit | 3 | the message after this many failures; also 3 episodes in 24 h send one "keeps tripping" message |
| Slow retry | 60 min | after the limit |
| Messages | none | actions run for each message, with `recovery_event`, `recovery_title`, `recovery_message`, `attempts`, `cause` and `heater` |

Every attempt's outcome is kept in the helper's history (`r`: `held`, `trip`, `fault`, `notup`, `dead`, `stale`,
`cancel`).

Design and decisions: `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md`.
````

  Add to `## Development` the line `uv run python scripts/mutation_check_hot_tub.py` (Task 11 creates it). Extend
  the blueprint `description:` with one paragraph that ends "Design and decisions:
  docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md in github.com/jmgiaever/home-assistant-blueprints."
- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add README.md automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_09_docs.py
git commit -m "docs(hot-tub-recovery): README section and blueprint description (W-8 D55, D56)"
```

---

### Task 11: The mutation battery, each mutation killed by a named test (spec §8, D56)

**Files:**
- Create: `scripts/mutation_check_hot_tub.py`
- Modify: `tests/test_32_mutation_check.py`, appending the hot-tub checks

**Interfaces:**
- Consumes from `scripts/mutation_check.py`: `run_tests(repo_copy, killers) -> (rc, output)` and
  `judge(name, killers, rc, output) -> (verdict, kill)`. Only a FAILED named test is a kill.
- Produces, in `scripts/mutation_check_hot_tub.py`:
  - `MUTATIONS: list[tuple[str, Anchor, Anchor, tuple[str, ...]]]`. The name starts with its id (`M1`…`M66`, `P1`,
    `P2`). The anchor and replacement are strings, or tuples applied at once.
  - `problems_in_list(text: str) -> list[str]`.
  - `main() -> int` with `--only NAME` (repeatable).

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_32_mutation_check.py`:

```python
# ---- the hot tub recovery battery (W-8, spec §8, D56) ----
_hot_spec = importlib.util.spec_from_file_location("mutation_check_hot_tub",
                                                   REPO / "scripts" / "mutation_check_hot_tub.py")
hot = importlib.util.module_from_spec(_hot_spec)
_hot_spec.loader.exec_module(hot)

HOT_IDS = {f"M{i}" for i in range(1, 65)} | {"M66", "P1", "P2"}


def test_hot_tub_battery_has_every_spec_mutation_once() -> None:
    ids = [name.split()[0] for name, *_ in hot.MUTATIONS]
    assert sorted(ids) == sorted(HOT_IDS)


def test_hot_tub_battery_anchors_are_in_the_blueprint() -> None:
    assert hot.problems_in_list(hot.BLUEPRINT.read_text()) == []


def test_hot_tub_killers_are_named_tests_in_tests_hot_tub() -> None:
    for name, _, _, killers in hot.MUTATIONS:
        assert killers, name
        for killer in killers:
            path, test = killer.split("::", 1)
            assert path.startswith("tests/hot_tub/test_"), (name, killer)
            assert f"def {test.split('[')[0]}(" in (REPO / path).read_text(), (name, killer)
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_32_mutation_check.py -q`. Expected: FAIL (`FileNotFoundError`:
  there is no `scripts/mutation_check_hot_tub.py`).
- [ ] **Step 3: Write the runner.** The module shell is below. Its `MUTATIONS` list has one entry per row of the
  table after it.
  - Each anchor is the **exact text of the built blueprint** at the place the row names. Pick a slice unique enough
    that the replacement changes only what the row says.
  - Where the row's change is in a template that "The blueprint's shape" gives verbatim, use that text.
  - `problems_in_list` reports:
    - an anchor that is not found;
    - a replacement equal to its anchor;
    - the replacement already present in the original. That is a no-op, because the "mutant" is the original.

```python
#!/usr/bin/env python3
"""Mutation check for automation/hot_tub_heater_recovery.yaml (W-8 spec §8, D56; plan calls P1, P2).

Each mutation is (name, anchor, replacement, killers). The name starts with its id (M1…M66, P1, P2). anchor and
replacement are strings, or tuples of the same length applied at once. Every occurrence of an anchor is replaced: the
Write and Tell blocks appear twice, and a mutation must reach both. Only the named killers run, and only a FAILED
named test is a kill (scripts/mutation_check.judge). The named killers must first be green on the real blueprint.
"""

from __future__ import annotations

import argparse
import importlib.util
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "hot_tub_heater_recovery.yaml"
_spec = importlib.util.spec_from_file_location("mutation_check", REPO / "scripts" / "mutation_check.py")
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)

Anchor = str | tuple[str, ...]
T = "tests/hot_tub/"

MUTATIONS: list[tuple[str, Anchor, Anchor, tuple[str, ...]]] = [
    ("M6 the first failure uses backoff",
     "(quick_s if n_fail == 1 else backoff_s)", "(backoff_s if n_fail == 1 else backoff_s)",
     (T + "test_04_schedule.py::test_t3_one_retrip_retries_after_quick_retry",)),
    ("M7 every failure uses quick_retry",
     "(quick_s if n_fail == 1 else backoff_s)", "(quick_s if n_fail == 1 else quick_s)",
     (T + "test_04_schedule.py::test_t4_two_failures_back_off_10_min",)),
    # … one entry per row of the table below …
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


def problems_in_list(text: str) -> list[str]:
    problems = []
    for name, anchor, replacement, _ in MUTATIONS:
        pairs = pairs_of(anchor, replacement)
        if any(a not in text for a, _ in pairs):
            problems.append(f"ANCHOR    {name}: not found in the blueprint (list drifted)")
        elif mutate(text, pairs) == text:
            problems.append(f"NO-OP     {name}: the mutant equals the blueprint")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Mutation check for automation/hot_tub_heater_recovery.yaml")
    parser.add_argument("--only", action="append", metavar="NAME", help="run only this mutation (its id or full name)")
    args = parser.parse_args()
    mutations = [m for m in MUTATIONS if not args.only or m[0] in args.only or m[0].split()[0] in args.only]
    if args.only and not mutations:
        print("no such mutation: " + "; ".join(args.only), file=sys.stderr)
        return 2
    original = BLUEPRINT.read_text()
    problems = problems_in_list(original)
    if problems:
        print("\n".join(problems))
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".worktrees", ".pytest_cache",
                                                                  "__pycache__"))
        target = copy / "automation" / "hot_tub_heater_recovery.yaml"
        killers = list(dict.fromkeys(k for m in mutations for k in m[3]))
        if not mc.baseline(copy, killers, f"{len(killers)} named killers"):
            return 1
        for name, anchor, replacement, named in mutations:
            target.write_text(mutate(original, pairs_of(anchor, replacement)))
            try:
                rc, out = mc.run_tests(copy, list(named))
            finally:
                target.write_text(original)
            verdict, kill = mc.judge(name, list(named), rc, out)
            print(verdict, flush=True)
            if not kill:
                problems.append(verdict)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(mutations)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

  The mutations and their killers. Each killer is `tests/hot_tub/<file>::<test>`, and the file is the one the test
  sits in above:

  | Id | The change | Killer (test) |
  |---|---|---|
  | M1 | the reboot step's `if:` is false | `test_t1_happy_path_over_current` |
  | M2 | the clear (step 2) moves before the reboot (step 1) | `test_t1_happy_path_over_current` |
  | M3 | R1's `due` is `now_ts` (no cool-off) | `test_t1_happy_path_over_current` |
  | M4 | the heater `switch.turn_off` of step 4 is removed | `test_t1_happy_path_over_current` |
  | M5 | R1's trigger-path condition `wanted_trig` → `true` | `test_t2_a_heater_off_at_the_trip_is_never_switched` |
  | M6, M7 | as in the shell above | T3, T4 |
  | M8 | `limit_now` without `and 'limit' not in s.told` | `test_t5_one_limit_message_then_hourly` |
  | M9 | `n_fail >= limit` → `n_fail > limit` (in `fail_delay` and `limit_now`, as a tuple) | `test_t5_one_limit_message_then_hourly` |
  | M10 | `slow_s if n_fail >= limit` → `backoff_s if n_fail >= limit` | `test_t5_one_limit_message_then_hourly` |
  | M11 | the `recovered` event is never set | `test_t6_recovered_after_the_limit` |
  | M12 | R7 sets event `recovered` when told (and R10 does not) | `test_t6_recovered_after_the_limit` |
  | M13 | the `recovered` event without its told condition | `test_t7_a_silent_recovery` |
  | M14 | R1's overheat cool-off `cool_oh_s` → `cool_oc_s` | `test_t8_an_overheat_waits_10_min` |
  | M15 | step 3's fault check is false | `test_t9_a_fault_still_on_after_the_reboot_blocks_the_switch_on` |
  | M16 | R7 writes the R10 idle instead of `probe` | `test_t10_a_trip_in_the_probe_is_a_failure` |
  | M17 | R3 runs without `reachable` | `test_t11_a_dead_node_at_the_due_time` |
  | M18 | `dead` and unreachable at a tick sets event `dead` | `test_t11_a_dead_node_at_the_due_time` |
  | M19 | R11 sets `n` to 0 | `test_t11_a_dead_node_at_the_due_time` |
  | M20 | `reachable` without the switch-state clause | `test_t12_an_unavailable_switch_is_unreachable` |
  | M21 | a `homeassistant` `start` trigger (id `start`) is added, and `usable` is false for it (tuple) | `test_t13_a_restart_in_wait_resumes` |
  | M22 | R12's branch is removed | `test_t14_a_reload_in_try_counts_as_stale` |
  | M23 | rule 2's cancel does nothing | `test_t15_a_manual_off_in_wait_cancels_silently` |
  | M24 | `stop` without its told condition | `test_t15_a_manual_off_in_wait_cancels_silently` |
  | M25 | `wanted_trig` without the `off`-within-grace clause | `test_t16_an_off_2_s_before_the_trip_still_starts_the_episode` |
  | M26 | `own_off` → `false` | `test_t16_the_devices_off_3_s_after_the_trip_does_not_cancel` |
  | M27 | `wanted_set` → `false` | `test_t17_wanted_off_means_no_episode` |
  | M28 | step 4's `wanted` check is removed | `test_t17_wanted_off_during_steps_1_to_3_blocks_the_switch_on` |
  | M29 | rule 4's idle R1 branch is removed | `test_t18_a_missed_trip_starts_on_the_tick` |
  | M30 | `s` uses `parsed` without the `usable` fallback | `test_t19_an_unusable_helper_is_idle_with_one_warning` |
  | M61 | `usable` is only `parsed is mapping` | `test_t19_an_unusable_helper_is_idle_with_one_warning` |
  | M31 | the heater `turn_on` loses `continue_on_error` | `test_t20_a_raising_turn_on_is_notup` |
  | M39 | `fresh_on` → `true` | `test_t20_a_raising_turn_on_is_notup` |
  | M32 | the reboot `switch.turn_off` is removed | `test_t21_a_reboot_switch_already_on_is_written_off_then_on` |
  | M33 | `oh_id` without normalisation (`"{{ oh_in }}"`) | `test_t22_loads_without_optional_inputs` |
  | M62 | `overheat_sensor`'s default `[]` → `""` | `test_t22_loads_without_optional_inputs` |
  | M34 | `fail_delay`'s `if c_fail == 'oh'` → `if false` | `test_t23_an_overheat_failure_waits_10_min` |
  | M35 | `mode: single` → `mode: queued` | `test_t24_one_run_at_a_time` |
  | M36 | `cause_now` → `'oc' if fault_oc else 'oh'` | `test_t25_overheat_wins_when_both_read_on` |
  | M37 | the `watch` default 60 → 30 | `test_t26_defaults_are_his_numbers` |
  | M38 | the `hold_window` default 60 → 5 | `test_t10b_a_recover_trip_cycle_reaches_the_limit` |
  | M40 | the heater trigger loses `from: "on"` | `test_t27_the_node_back_after_a_power_cut` |
  | M41 | the `oc` trigger loses `from: "off"` | `test_t27_the_node_back_after_a_power_cut` |
  | M42 | R5b's branch is removed | `test_t28_trips_during_wait` |
  | M43 | `own_off`'s `s.tt` → `s.t0` | `test_t28_the_devices_off_after_a_trip_in_the_probe_does_not_cancel` |
  | M44 | R10 without `not fault_on` | `test_t29_a_fault_back_at_the_end_of_the_hold_is_a_failure` |
  | M45 | the watch's time-out: `held` if the switch reads `on` (no freshness, no reachability) | `test_t30_the_node_dies_at_the_first_command` |
  | M46 | R10 without `reachable` and the switch check | `test_t31_the_node_dies_in_the_probe` |
  | M47 | the watch's heater `off` trigger is removed | `test_t32_a_manual_off_in_the_watch_cancels` |
  | M48 | rule 1 only on trigger `unwanted` | `test_t33_wanted_off_in_the_watch_cancels_at_the_next_tick` |
  | M54 | rule 1's phases `['wait', 'probe', 'dead']` → `['wait']` | `test_t33_wanted_off_in_probe_and_in_dead_cancels` |
  | M49 | the idle tick branch uses `wanted_trig` | `test_t34_no_grace_on_the_tick_path` |
  | M50 | `helper_ok` → `true` | `test_t35_a_short_helper_touches_nothing`, `test_t36_a_missing_helper_touches_nothing` |
  | M52 | the guard also writes a `system_log` warning | `test_t36_a_missing_helper_touches_nothing` |
  | M53 | `latch_check` 35 → 2 | `test_t37_the_latch_check_waits_for_the_devices_repeat` |
  | M51 | `notify_actions` runs before `Write` (both copies) | `test_t38_a_failing_notify_changes_nothing_else` |
  | M66 | the persistent notification moves after `notify_actions` (both copies) | `test_t38_a_failing_notify_changes_nothing_else` |
  | M55 | `recovered` needs `limit` (the `dead` clause removed) | `test_t39_recovered_after_only_dead` |
  | M56 | the persistent notification create is removed | `test_t40_created_at_the_limit_and_dismissed_at_stop` |
  | M63 | the dismiss is skipped for `stop` | `test_t40_created_at_the_limit_and_dismissed_at_stop` |
  | M58 | `attempts` is `n - 1` | `test_t41_message_variables` |
  | M57 | `k_new` is always 1 | `test_t42_repeat_trips` |
  | M64 | `k_new == limit` → `k_new >= limit` | `test_t42_repeat_trips` |
  | M60 | rule 2 cancels without the grace wait | `test_t43_an_off_4_s_before_an_overheat_does_not_cancel` |
  | M59 | `own_off` without the `s.te` clause | `test_t44_the_reboots_late_off_does_not_cancel` |
  | P1 | the bare-idle rule is removed (a bare idle is a normal idle) | `test_rf1_a_hand_stop_while_dead_holds` |
  | P2 | both P2 checks → `true` | `test_rf2_a_hand_stop_during_an_attempt_wins` |

- [ ] **Step 4: Run them.** `uv run pytest tests/test_32_mutation_check.py -q`. Expected: `16 passed`. Then the
  battery: `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run python scripts/mutation_check_hot_tub.py`, in the
  background (67 mutations, each running one to three tests).
  - Expected: `baseline  … named killers: green`, 67 `killed` lines, and `all 67 mutations killed`.
  - A `SURVIVED` or `ERRORED` line is a finding. Strengthen the named test (red first on the mutant, green on the
    real blueprint), or report a mutant that cannot be killed with its reason. Never rename a killer to one that
    happens to fail.
- [ ] **Step 5: Commit**, with the battery's last 70 lines in the commit body.

```bash
git add scripts/mutation_check_hot_tub.py tests/test_32_mutation_check.py
git commit -m "test(hot-tub-recovery): mutation battery M1–M64, M66, P1, P2, each with a named killer (W-8 D56)"
```

---

### Task 12: Whole-branch review, fix wave, scoped re-review, merge `master` in (controller)

- [ ] **Step 1:** Run a whole-branch review of `git diff master...HEAD` with a fresh reviewer, against the spec, the
  Global Constraints and the plan calls P1–P7. Name P1, P2 and P6 for explicit review: they go beyond the spec's
  text.
- [ ] **Step 2:** Run one fix wave for the adopted findings, with a failing test first for each behaviour change and a
  battery entry for each new rule. Then run a scoped re-review of the fix commits.
- [ ] **Step 3:** Merge `master` into the branch. Resolve by adapting this branch to master's shape. Never restructure
  another blueprint's files to fit this one. Then run, all under the lock, and all must be green:
  - `uv run ruff check .`;
  - `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run pytest -q`;
  - `flock … uv run python scripts/mutation_check_hot_tub.py`.
- [ ] **Step 4:** Hand the branch to Joachim through the controller for review and merge-out. **Do not merge into
  `master`.** Report:
  - the head commit;
  - the test count and the mutation count, with the command output;
  - the review findings and their resolutions;
  - P1–P7.

---

### Task 13: Deploy to Hytta (controller; only on Joachim's explicit deploy go to the session that deploys)

**Why:** spec §9, deploy steps 1–6. Never half-complete: every step either completes or restores what it changed and
stops.

- [ ] **Step 0: Ask for his deploy go.** His merge-out is a code decision, not a go to change things at the cabin. Put
  one pick-one question on the card. It carries:
  - the merge commit;
  - the instance values (§9.1, the default timings, and the notify action copied from the cabin lock's instance);
  - **that enabling `button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status` reloads the whole
    Z-Wave JS config entry about 30 s later.** Every Z-Wave entity at Hytta goes `unavailable` and comes back, the
    door lock's included (spec deploy step 4, N7);
  - that S3–S9 switch the real heater off and on, and reboot the puck, several times over about four hours.

  The options are "deploy now" and "not yet". Do nothing on the Pi or in HA, not even the preflight, until he
  answers "deploy now". If the node is `dead` when he says yes, say so and wait for it to be `alive`.
- [ ] **Step 1: The SSH master.** Run `ssh -S ~/.ssh/cm/lav918-d -O check giaever-online@192.168.254.254`. If it is
  dead, offer him the reopen through `offer_command` (one YubiKey touch). Gate every later use on the check with
  `&&`. Never ask for a touch in any other way.
- [ ] **Step 2: Preflight (read-only).** Write `<scratchpad>/w8_ws.py`:

```python
"""One Home Assistant WebSocket command at Hytta, printed as JSON. Usage: uv run python w8_ws.py '<json>'"""

import asyncio
import json
import pathlib
import sys

import aiohttp

URL = "wss://lav918-1.kgv14.dev/api/websocket"


async def main(command: dict) -> None:
    token = (pathlib.Path.home() / ".config" / "hass-lav918-token").read_text().strip()
    async with aiohttp.ClientSession() as session, session.ws_connect(URL) as ws:
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": token})
        if (await ws.receive_json())["type"] != "auth_ok":
            raise SystemExit("auth failed")
        await ws.send_json({"id": 1, **command})
        print(json.dumps(await ws.receive_json(), indent=1))


asyncio.run(main(json.loads(sys.argv[1])))
```

  Then record, in the deploy record:
  - the HA version (`GET /api/config`). If it is not 2026.11.x, **stop** and report: the harness pin must follow.
  - The state and `last_changed` of every §9.1 entity (`GET /api/states/<id>`). None may be missing, and the node
    must be `alive`.
  - `{"type":"config/entity_registry/get","entity_id":"button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status"}`
    shows `disabled_by: integration`.
  - `{"type":"input_text/list"}` has no `hot_tub_heater_recovery`.
  - `automations.yaml` has no instance with this blueprint. Also record the cabin lock instance's `notify_actions`
    (read over the master: `sudo docker exec homeassistant cat /config/automations.yaml`; print only that
    instance's `notify_actions`).
  - Expected: all present, nothing created yet.
- [ ] **Step 3: Install the blueprint** (deploy step 2):
  - Back up any existing file first.
  - Copy `automation/hot_tub_heater_recovery.yaml` from the merge commit to
    `/config/blueprints/automation/jmgiaever/hot_tub_heater_recovery.yaml` through
    `sudo docker exec -i homeassistant sh -c 'cat > …'`.
  - Compare `sha256sum` on both sides. Expected: equal.
- [ ] **Step 4: Create the helper** (deploy step 3):
  - Send `{"type":"input_text/create","name":"Hot tub heater recovery","max":255,"mode":"text"}`, with no `initial`.
  - Read back with `input_text/list`. Expected: `max` 255 and no `initial` key.
  - `GET /api/states/input_text.hot_tub_heater_recovery` exists.
- [ ] **Step 5: Enable the heat-alarm idle button** (deploy step 4; covered by his go):
  - Send `{"type":"config/entity_registry/update","entity_id":"button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status","disabled_by":null}`.
  - Wait until Z-Wave JS has reloaded and **every** §9.1 entity reads something other than `unavailable`. Poll
    every 30 s, for at most 10 min.
  - If they are not back by then, stop and report. The automation does not exist yet, so nothing acts on the
    heater.
- [ ] **Step 6: Acceptance S1** (deploy step 5, before the instance exists). See Task 14. Record which instance S3–S9
  use.
- [ ] **Step 7: Add the instance** (deploy step 6):
  - Back up `automations.yaml` on the Pi as `automations.yaml.w8-<stamp>`.
  - Append the instance: id `hot_tub_heater_recovery`, alias "Hot tub heater recovery", the §9.1 inputs (or the test
    inputs if S1 failed, D46), and `notify_actions` = the cabin lock's notify action with its title and message
    replaced by `{{ recovery_title }}` and `{{ recovery_message }}`.
  - Run `POST /api/config/core/check_config`. On anything but `valid`, restore the backup, check again and stop.
  - Otherwise `automation.reload`.
  - Expected: `automation.hot_tub_heater_recovery` is `on`.
- [ ] **Step 8: Record the deploy** in `docs/superpowers/acceptance/<deploy date>-hot-tub-heater-recovery.md`: the
  merge commit, the blueprint sha256, the stamp, the preflight state, the HA version and S1's outcome. Commit it with
  `docs(hot-tub-recovery): deploy record`.

**Rollback** (only on his word):
- restore the `automations.yaml` backup, then `check_config` and `automation.reload`;
- the helper may stay, or goes with `input_text/delete`;
- re-disabling the button is another Z-Wave JS reload, so ask first.

---

### Task 14: Acceptance S1–S11 (controller; S8 and S10 are his)

Spec §9.2 is binding. Trips are simulated by `POST /api/states/<sensor>` with `on`. The attempt itself is real.

**Before each step from S3 on:**
- the helper reads `{"p":"idle",…}`;
- every simulated sensor reads `off` (D47).

**After each step:**
- the heater switch reads `on`, with power when the tub calls for heat. If not, switch it on before going further;
- read the trace at once (`trace/list`, `trace/get` over `w8_ws.py`; the tick pushes traces out within minutes), or
  the reboot and heater switches' logbook.

Outputs go to the scratchpad. Record the results in the Task 13 file.

| # | Tag | Step | Expected |
|---|---|---|---|
| S1 | agent | Before the instance exists: post `on` to the over-current sensor, press its idle button, record whether HA returns it to `off`; if not, post `off` | Either outcome is recorded. Not reset → the test instance of D46: an `input_boolean`, a template binary sensor over it, and a template button that turns it `off` (created with the template helper config flow), with `overheat_sensor` `[]` |
| S2 | agent | After the deploy: the automation, the helper and the log | instance `on`; helper `{"p":"idle",…}` (after its first tick: the empty helper is unusable once, one warning, D4) with `max` 255; no repair issue, no blueprint or template error |
| S3 | agent | Over-current trip with the heater on and the node alive | attempt after 60–120 s: reboot 0 → 1, clear, the 35-s latch check, off, on; a fresh `on`; helper `probe` with `r` = `held`, then `idle` 60 min after the attempt; no message |
| S4 | agent | Switch the heater off (his OK on the card first, about 2 min), wait 30 s, trip | no call; the heater stays off; helper `idle`. Post the sensor `off` before switching the heater back on |
| S5 | agent | Trip, then `automation.reload` in `wait` | the attempt at the first tick after `due`, as in S3; let it reach `idle` before S6 |
| S6 | agent | Trip; reload during the attempt's watch | a tick writes `r` = `stale` within the stale guard plus one tick; the next attempt 1 min later; let it reach `idle` |
| S7 | agent | Trip, and a re-trip (post `on`) in the watch of attempts 1–3 | pauses ≈ 1 and ≈ 10 min; one `limit` message after attempt 3; helper `wait` with `due` ≈ +60 min; the persistent notification present |
| S8 | **his (yours)** | The `limit` message from S7 arrives on his phone and reads clearly, including how to stop | his eyes on his phone |
| S9 | agent | Let attempt 4 run without a trip | one `recovered` message 60 min after attempt 4; notification dismissed; helper `idle` |
| S10 | **his (yours)** | The `recovered` message arrives on his phone | his eyes on his phone |
| S11 | agent | Only if S1 failed: point the instance at the real sensor and the real idle button, reload, repeat S2; delete the test helpers | as S2 |

Not acceptance steps, recorded as card follow-ups:
- a real over-current trip;
- a real dead-node episode;
- the first real overheat (V2, V6);
- the first power return mid-episode (D39).

Each is checked from the helper's `r` history and the switches' logbook (D51).

---

## Appendix — spec coverage map

| Spec | Task | Where |
|---|---|---|
| D1 approach A, `mode: single` | 1, 9 | triggers, mode; T24 |
| D2, D3 helper JSON, Unix seconds | 2 | `Write`, `s`; T19 |
| D4 unusable → idle | 2 | `usable`, `Unusable helper`; T19 |
| D5, D48 wanted, grace on the trigger path only | 3, 7 | `wanted_trig`, `wanted_tick`, `own_off`; T2, T16, T34 |
| D6 tick starts episodes | 3 | rule 4 idle; T18 |
| D7 overheat wins | 3 | `cause_now`; T25 |
| D8 reboot 0 then 1 | 4 | step 1; T21 |
| D9 order | 4 | steps 1–5; T1 |
| D10 off then on | 4 | step 4; T1 |
| D11, D44 the 35-s latch check | 4 | step 3; T9, T37 |
| D12, D28 watch and probe | 4, 5 | R7, R8, R10; T10, T10b |
| D13 the tick is the clock | 1, 4 | `time_pattern`; every timing assertion |
| D14–D16 schedule and limit | 5 | `fail_delay`, `limit_now`; T3–T5, RF3 |
| D17 stale guard | 4, 9 | the `try` object's `due`; R12; T14 |
| D18 reachable | 6 | `reachable`; T11, T12 |
| D19 dead | 6 | R4, R11; T11 |
| D20 W-9 seam | 7 | `wanted_*`; T17 |
| D21 cancel and its known gap | 7 | rules 1–2; T15, T32 |
| D22 over-voltage out | — | no trigger |
| D23 at most one of each message | 5–8 | `told`; T5, T7, T11, T42 |
| D24 notify input + persistent notification | 5, 8 | `Tell`; T40 |
| D25, D51 the helper's history is the record | 4–7 | `r` codes; P6 |
| D26 overheat cool-off | 3, 5 | R1, `fail_delay`; T8, T23 |
| D27 one instance per heater | 13 | §9.1 |
| D29 on only inside an attempt | 4 | step 4 only; T2 |
| D30, D46, D47 acceptance by REST posts, S1, from idle | 14 | S1–S11 |
| D31 FakePuck | 1 | `fakes.py` |
| D32 reload stands in for a restart | 14 | S5, S6 |
| D33 min_version | 1 | T26 |
| D34, D38 fresh `on` | 4, 6 | `fresh_on`; T20, T30 |
| D35 `from:` filters | 1, 6 | triggers; T27, T31 |
| D36 R5b | 3 | T28 |
| D37 fault check at the probe's end | 5 | R10; T29 (P4) |
| D39 R10u, R10f | 6 | T31 |
| D40 helper guard and read-back | 2 | T35, T36 |
| D41 `[]` defaults, no `enabled:` templates | 1 | T22, T26 |
| D42 the watch's `off`, `wanted` checks | 7 | T32, T33, T17 |
| D43 write before message, notify last | 5, 8 | `Tell` order; T38 |
| D45 heat-alarm clear button | 13 | deploy step 5; `clear_buttons` |
| D49, D50 two-sided grace, `te` | 7 | T43, T44 (P7) |
| D52 probe reads faults every tick | 5 | R8 tick; T29 |
| D53 repeat counter | 3, 8 | `k_new`; T42 |
| D54 recovered message | 8 | T6 |
| D55 how to stop | 7, 10 | P1, P2; README; RF1, RF2 |
| D56 README and battery | 10, 11 | `test_09_docs.py`; `mutation_check_hot_tub.py` |
| §5.5 restart table | 9 | T13, T14 |
| T1–T44, T10b | 1–9 | the File structure table |
| M1–M64, M66 | 11 | the battery table |
| S1–S11 | 13, 14 | |
| V1–V6 | 14 | follow-ups; V4 by S2 and S6, V5 by S1 |
