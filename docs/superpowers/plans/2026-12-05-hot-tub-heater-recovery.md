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
(branch `spec/w8-hot-tub-recovery`), with **amendment 1** at `ff72704` (D57–D61: the plan calls P1, P2,
P6, P7 and P8 as decisions) and **amendment 2** at `83805bc` (D57 corrected after the re-review, A1: a hand
stop also ends when the heater is switched on) and **amendment 3** at `32e18db` (the stop's tick release needs
the faults to read `off`; a note for W-9). It holds decisions D1–D61, tests T1–T44 (and T10b),
mutations M1–M64 and M66, and acceptance S1–S11. Before their task, executors read:
- §5, behaviour (the R-table and the attempt);
- §6, the interface;
- the T-rows their task names in §8;
- §10, the D-numbers their task names.

**Provenance, stated narrowly** (this revision answers the re-review's round 2 on `b572e44` (fix wave 3), and before
it round 1 on `3feb52a` (fix wave 2) and the plan review of `ff03816` (fix wave 1); the three maps are the next
sections):
- **Every code block below was run** in a scratch copy of the repo (`git archive` of this branch) with the repo's
  venv (HA 2026.10.4, `pytest-homeassistant-custom-component` 0.13.375). The blueprint, `fakes.py`, `conftest.py`,
  the ten test modules, the README section, `scripts/mutation_check_hot_tub.py` and the `test_32` additions are the
  files that ran, copied into this plan by a script, not retyped.
  - On the finished blueprint: `tests/hot_tub` **82 passed**; `tests/test_32_mutation_check.py` **16 passed**;
    `ruff check` on `tests/hot_tub`, the script and `test_32` clean.
  - The battery: **`all 74 mutations killed`, 74 `killed` lines** (baseline: the 59 named killers green first).
  - Each task's red and green steps were **replayed**: the blueprint was cut into the task segments shown in each
    Step 3, the file after task *N*−1 was built, and task *N*'s tests were run on it (the red line), then every test
    module up to *N* on the file after task *N* (the green line). The "Expected" lines quote that replay.
  - Not run: Task 12's review, Task 13's deploy commands and Task 14's acceptance (they act on Hytta), and the
    whole-repo suite (`uv run pytest -q`) of the build branch; the builder runs those.
- Checked in the repo's venv (HA 2026.10.4) while writing the plan:
  - `from_json(default=…)` exists (`helpers/template/extensions/serialization.py:104`).
  - A template that renders a JSON object becomes a dict wrapper whose `str()` is the original text
    (`helpers/template/__init__.py:244-284`, `RESULT_WRAPPERS`). So `value: "{{ new | to_json }}"` writes the JSON
    text, and the read-back must compare inside one template (`{{ states(helper_id) != new | to_json }}`), never a
    variable that holds the rendered JSON.
  - A `variables` action assigns up the scope chain (`helpers/script_variables.py:112-122`). A variable defined at
    the top can be set inside an `if:`/`choose` branch.
  - `input_text`'s YAML and storage schemas give `initial` no default, so a helper created without `initial`
    restores its state (`input_text/__init__.py:61, 100, 243-253`).
  - `system_log.write` takes `message`, `level` and `logger` (`system_log/__init__.py:55-62`).
  - HA logs "Error executing script" at ERROR for every step that raises, `continue_on_error` or not
    (`helpers/script.py:621-622`), so a test checks only "Unexpected error" (review I3).
  - The frozen clock's jumps make asyncio log "Executing <Task …> took 30.000 seconds" at WARNING. The tests' `loud()`
    therefore counts only `homeassistant.*` loggers, the house filter of `tests/motion_lights/test_02_countdown.py`.

## Re-review round 2, fix wave 3: finding → change

Round 2 of the re-review: `docs/superpowers/reviews/2026-12-05-w8-plan-rereview.md` ("Round 2" onward), branch
`review/w8-spec`, `415e7aa`. It confirmed fix wave 2's trigger and withdrew its `last_changed` reading; amendment 2
re-approved with one required change (B1, Important); plan `b572e44` *approve_with_changes*; b2 and b3 Minor. I
verified B1 by running the reviewer's window test on `b572e44`'s blueprint: `['dead', 'dead']`, the stop gone in
the window.

| Finding | Verified | Change |
|---|---|---|
| B1 a restart's `unavailable` window ends a stop through "no fault reads `on`" | Yes (above). HA writes `unavailable` at `EVENT_HOMEASSISTANT_START` for entities not yet loaded (`helpers/entity_registry.py:2827-2837`) | Spec amendment 3 at `32e18dbb6c9f3292034485284fdca8d2a8a34433`, its own commit (D57, §5.5 idle row, §5.6). Option P1 (Task 7): `bare and ((tid == 'tick' and is_state(oc_id, 'off') and (oh_id == '' or is_state(oh_id, 'off'))) or rearmed)`. New test `test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop` (the reviewer's scratch test). Mutation B1 (`'off'` → `not fault_on`), killed; mutation A1's anchor is now ` or rearmed) }}` → `) }}`. `test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on` now asserts the stop itself holds (`{"p": "idle"}`) through the node's `unavailable` spell |
| b2 the residual is not in the README | Yes | "Stopping an episode" adds: "If you switch the heater on while Home Assistant is down or the automation is off, switch it off and on again once it is back."; `test_readme_says_how_to_stop_an_episode` asserts it. The README's release reads "until the fault sensors read off" |
| b3 with *Wanted* set, his own heater `on` does not end a stop | Yes (A1w pins it) | No behaviour change. Spec §7 notes it for W-9's review (amendment 3) |

## Re-review fix wave 2: finding → change

The re-review: `docs/superpowers/reviews/2026-12-05-w8-plan-rereview.md`, branch `review/w8-spec`, `f70f380`.
Amendment 1: D58–D61 re-approved, D57 not (A1, Important; a1, Minor). Plan `3feb52a`: *approve_with_changes*
(p1–p3, Minor). The controller ruled option (a) for A1. I verified each finding by running the code.

| Finding | Verified | Change |
|---|---|---|
| A1 a hand stop disarms the safeguard until a clear | Yes: the reviewer's scratch test (`test_zz_reviewer_disarm.py`) passes on `3feb52a`'s blueprint (no episode, no command, no message after a later real trip) and fails on this plan's | Spec amendment 2 at `83805bcd7f043fe84119abf4686934af8f5f03c1`, its own commit: D57's stop also ends when the heater switch (or `wanted_entity`) goes `off` → `on` after it; §5.5, §5.6, §6.3, §7. Blueprint (Task 7): triggers `rearm_heater` and `rearm_wanted`, `Read`'s `rearmed`, and option P1 `bare and ((tid == 'tick' and not fault_on) or rearmed)`; the next tick starts one normal episode (D48). Tests (Task 7): `test_a1_switching_the_heater_on_after_a_stop_rearms` (the reviewer's case, inverted), `test_a1_with_wanted_only_wanted_switched_on_ends_the_stop`, `test_a1_a_restart_does_not_end_a_stop`, `test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on`. Mutations A1, A1w and A1r, killed (Task 11) |
| A1's mechanism: "`last_changed` later than the helper's" | Pushed back, with evidence (below) | An `off` → `on` state trigger instead. The ruling's outcome (his `on` after the stop re-arms) is unchanged |
| p1 P1's rule, RF1 and the README follow A1 | Yes | P1's rule (plan calls). RF1 checked against it: unchanged and green, because its heater never goes `off` → `on` after the stop, so the stop holds until the fault reads `off`. README "Stopping an episode" says when a stop ends; `test_readme_says_how_to_stop_an_episode` asserts it |
| p2 T12's bound is not recorded | Yes | Plan call P9 |
| p3 Task 13 Step 1 gives no reopen command | Yes | Step 1 names the exact command the deploying session offers through `offer_command` |
| a1 §8 read as the complete mutation list | Yes | Spec §17's last paragraph names the plan-only ids (amendment 2's commit) |

**Why not `last_changed` (A1's mechanism).** An HA restart writes every state afresh. `input_text` restores its value
with a new `last_changed` (`input_text/__init__.py:243-254`; `helpers/restore_state.py` keeps no `last_changed`),
and the Z-Wave entities are written later, when Z-Wave JS has connected. Spec D48 already records the same reset. A
Z-Wave entity stays available while its node is dead (spec §2, `entity.py:243-249`), so after a stop while the node
is dead, the switch and the stale fault still read `on`. With the ruling's reading, the restart then ends the stop,
the next tick starts an episode, it goes `dead` and sends `dead` again. That is the loop D57 exists to stop, and the
cabin's restarts often come with the power cuts that kill the node. Reproduced on this plan's harness, with the
restart's writes as `async_set(…, force_update=True)` on the helper and then, 20 s later, the switch and the fault:
`after restart {'p': 'dead', …, 'told': ['dead'], …} ['dead', 'dead']`. Mutation A1r is exactly the ruling's reading
(`states[w].last_changed > states[helper_id].last_changed`); `test_a1_a_restart_does_not_end_a_stop` kills it. A state
trigger with `from: "off"` fires for his `on` and for W-9's, but not for a restart (no old state) and not for a node
coming back (`unavailable` → `on`; its faults then read `unavailable`, not `on`, so the stop has already ended at a
tick). **Residual** (spec D57): an `on` while HA is down, while the automation is off, or during a run (`mode:
single`; while a stop holds, runs are ticks of milliseconds) is not seen; the stop then lasts until no fault reads `on`
or the next `off` → `on`.

## Plan review fix wave: finding → change

The review: `docs/superpowers/reviews/2026-12-05-w8-plan-review.md`, branch `review/w8-spec`, `8a477c6` (verdict
*revise*: 0 Critical, 6 Important, 9 Minor). I verified each finding against the code by building and running
everything (Provenance). I agree with all fifteen; where I found more, it is listed after the table.

| Finding | Verified | Change |
|---|---|---|
| I1 M36 survives T25 | Yes: two back-to-back `async_set` calls run the first trigger's run inside the first write (the reviewer's E1) | T25 sets both sensors `on` before the automation exists and lets the tick read them in one evaluation; asserts `due` = t + 30 + 600. M36 killed in the battery |
| I2 M60 survives T43 | Yes: a cancel followed by a new episode gives the same `p`, `c` | T43 asserts `(p, c, t0, k)` = `("wait", "oh", t, 1)`. M60 killed |
| I3 T20 cannot pass | Yes: `script.py:621-622` logs before it checks `continue_on_error` | T20 checks only `"Unexpected error"`. Green in the replay |
| I4 RF3 red at Task 8 (repeat at limit 1) | Yes | The controller's call P8 (option a): `repeat` when `k_new == [limit, 2] \| max`. RF3 keeps `events == ["limit"]`; new test `test_p8_a_limit_of_one_repeats_at_the_second_fault`; mutant P8 (`== limit`), killed by both. Spec D61 |
| I5 no teardown, blueprint not installed | Yes | `recovery` is a yield fixture that turns the automation off; `puck` cancels the FakePuck's events; `hass_config_dir` installs the blueprint; `BLUEPRINT_PATH` defined (Task 1, `conftest.py` in full) |
| I6 no implementation code | Yes | Every Step 3 carries the YAML it adds or replaces (cut from the verified blueprint); `fakes.py`, `conftest.py` and the mutation script are whole, with all 70 rows written out |
| m1 P1, P2, P6, P7 only in the plan | Yes, and P1's §7 side effect was unstated | Spec amendment 1 at `ff72704aab4b3a642e3b6c412e8d1a6f8f0932cb`, its own commit: D57 (P1, with the side effect on §5.5 and §7), D58 (P2), D59 (P6), D60 (P7), D61 (P8) |
| m2 P4 "the same either way" not exact | Yes: at the due tick a stale fault on a dead node is R10u under P4, R8 the other way | P4 reworded: P4's order is the safer reading |
| m3 R10u's `dead` after `limit` and R12's `limit` untested | Yes | `test_t31_the_hold_ends_while_dead_after_the_limit` (Task 6) and `test_t14_a_stale_third_attempt_sends_the_limit` (Task 9); mutants M67 and M68 (plan-added ids, not in the spec's §8), killed |
| m4 Global Constraints contradict P6 | Yes | The idle line says "plus `r` after R10 or a cancel (P6, D59)" |
| m5 R10's fault check assigned twice | Yes | Task 4's R10 has no fault check; Task 5 adds it (T29, M44) |
| m6 Task 8 mislabels two reds | Yes, and more: Task 8's reds are now the replayed list | Every task's red line is the replay's |
| m7 `problems_in_list` prose | Yes | The prose now says what the code checks (an anchor not found; a mutant equal to the blueprint). A replacement text that occurs elsewhere is not a no-op, so that check is not added |
| m8 deploy Step 5's stop | Yes | The stop reports what is installed, gives Steps 6–8 as exact commands, and says re-disabling the button is another Z-Wave JS reload, his call |
| m9 README overstates "switching off ends it" | Yes | The bullet names both exceptions (the first ~45 s without *Wanted*; a dead node) and points to "Stopping an episode" |

Found while building, beyond the review:
- **The README test could never pass**: the plan's text broke "no initial value" across two lines. The section is
  re-wrapped; `test_readme_has_the_import_badge_and_the_helper_rule` is green.
- **T11 and T12's bounds were too strict**: a node that returns on a tick gets R11 at once (`alive`) and the attempt
  at the next tick, `back` + 60 s, inside the spec's "within 60 s". They now assert `<=`.
- **T22's warning check counted asyncio's frozen-clock warnings**: `loud()` (Provenance).
- **Rule 2 must not count a fault that already reads `on`**: T15's manual `off` comes while the latched over-current
  still reads `on`, so only a fault that *turns* `on` within the grace is a trip (spec R5: "no fault turns `on`").
  The attempt's own `off` check re-reads the sensors, because they were cleared at step 2.
- **Task 4's red needed a defined `fail_delay`**: Task 4 writes `fail_delay: "{{ quick_s }}"` and
  `limit_now: false`, and Task 5 replaces both (shown in Task 5's Step 3).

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
    - `heater_switch` and `wanted_entity` `from: "off"` `to: "on"`, ids `rearm_heater` and `rearm_wanted` (P1, D57
      amendment 2; Task 7);
    - `node_status_sensor` `to: "alive"`, id `alive`;
    - `time_pattern` `minutes: "/1"`, id `tick`.
  - No `homeassistant` start trigger (D13).
- **The helper object** (§5.2): the keys are `p n due c t0 tt st te r told k k0`, all timestamps integer Unix seconds
  (D3).
  - `idle` is written as `{"p":"idle","k":…,"k0":…}`, plus `r` after R10 or a cancel (P6, D59). P1's rewrite and an
    unusable helper's idle have no `r`.
  - Every other phase writes all twelve keys, in this order.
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
  - `repeat`: `{heater}: {k} faults in the last 24 h. Something keeps tripping it.` Sent when `k` reaches
    max(`attempt_limit`, 2) (P8, D61).
  - Here `{heater}` is the switch's friendly name, `{cause}` is `over-current` or `overheat`, `{helper}` is the
    helper's entity id, and `{n}` and `{k}` are the counts.
- **Harness:**
  - The tests live in `tests/hot_tub/` (D31). `conftest.py` overrides the root `hass_config_dir` (to install this
    blueprint) and `clock`.
  - No test leaves a timer behind: `recovery` turns the automation off at teardown and `puck` cancels its events
    (pytest-homeassistant-custom-component fails a test with a lingering timer, review I5).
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
- **Plan calls** (not in the approved spec text; P1, P2, P6, P7 and P8 are now spec D57–D61, amendments 1–3):
  1. **P1, a hand stop holds (D57).** §5.6 and D55 promise that setting the helper to `{"p":"idle"}` ends an episode.
     As draft 4 specified it, it did not, in exactly the cases the `limit` and `dead` messages are sent for:
     - after a failed attempt, the over-current sensor still reads `on` and the switch still reads `on` (stale,
       §2.2);
     - so the next tick starts a new episode on the tick path (D6);
     - with a dead node, that new episode goes `dead` again and sends the `dead` message again.

     The rule: a **bare** idle (`p` = `idle` with no `k` key, as only a hand edit writes it) blocks the tick-path
     start while any fault sensor reads `on` and nobody switches the heater on. Option P1 rewrites it as a normal idle
     (`k` 0, `k0` now) at a tick at which the fault sensors read `off` (over-current, and overheat when set; an
     `unavailable` sensor does not release it, re-review B1, amendment 3), **or** when the heater switch (with `wanted_entity`
     set: that entity) goes `off` → `on` after the stop (triggers `rearm_heater`, `rearm_wanted`; re-review A1, the
     controller's ruling, spec amendment 2). Then the normal idle rules apply: a fault that still reads `on` with the
     heater `on` starts one normal episode at the next tick (D48), which clears the stale copy and re-arms recovery.
     A new trip starts an episode only through its sensor's `off` → `on`. A restart does not end a stop (Fix wave 2,
     "Why not `last_changed`"). **Side effect** (spec D57, §7): after his hand stop, the tick-path start (§5.5's idle
     row, §7's W-9 path while a fault is latched) waits for that `off` → `on`, or for the fault to read `off`. Pinned
     by RF1, the four `test_a1_…` tests, the B1 window test and mutations P1, A1, A1w, A1r and B1.
  2. **P2, an attempt yields to a hand edit (D58).** If the helper no longer holds this attempt's `try` object, the
     run stops without a command or a write: checked at step 4, before the heater `off`, and again before the
     outcome write. Pinned by RF2 and mutation P2.
  3. **P3, notification ids follow the heater switch** (the cabin lock builds its ids from the lock entity). There is
     one instance per heater (D27).
  4. **P4, decision order in `probe`.** At a tick past `due`, the order is R10u (unreachable), then R10 (success,
     which checks the faults), then R10f, and only then R8 (a fault read at any tick, D52). This order makes M44 (R10
     without its fault check) killable by T29. It is not the same as R8 first in one case (review m2): at the due
     tick, a dead node whose fault sensor still holds a stale `on` gets R10u (no decision) instead of an immediate
     failure. That is the safer reading of a sensor the node cannot update.
  5. **P5, the fake's clear buttons work while the node is dead.** The Z-Wave idle is local (§2.1). Without this,
     T30's attempt would fail at step 3 (`r` = `fault`) and never reach the `r` = `dead` the spec expects.
  6. **P6, an idle that ends an episode keeps its outcome (D59).** R10 writes `{"p":"idle","r":"held","k":…,
     "k0":…}` and a cancel writes `"r":"cancel"`, because T1 and T32 read `r` from an idle helper. An idle from an
     unusable helper, or P1's rewrite, has no `r`.
  7. **P7, T44 ends its attempt with `notup` (D60).** D49 sets `tt` at a `fault` or `trip` failure, so after the
     spec's step-3 failure the grace from `tt` already covers the reboot's late `off`, and M59 would survive. Only
     `notup` leaves `tt` at the old trip, so T44's heater fails both `off` and `on`; the reboot's `off` comes 6 s after
     the watch ends.
  8. **P8, `repeat` needs at least 2 faults (D61; the controller's call on review I4, option a).** The rule is
     `k_new == [limit, 2] | max`, so `attempt_limit` 1 never sends "1 faults in the last 24 h" at the first trip.
     Pinned by RF3, `test_p8_a_limit_of_one_repeats_at_the_second_fault` and mutation P8.
  9. **P9, T12's bound is `back` + 120 s (re-review p2).** Spec T12 says "same as T11" (within 60 s). Without a node
     status sensor there is no `alive` trigger, so R11 itself waits for a tick (the R-table: "the attempt runs at the
     next tick"), and the attempt comes at the tick after that: `test_t12_an_unavailable_switch_is_unreachable`
     asserts the attempt at most `back` + 120 s. Behaviour is unchanged.

## Review Focus

These five inputs are implied by the spec, but no T-number exercises them. Each line names the test that pins it, in
the task that owns the code:

1. **He sets the helper to `{"p":"idle"}` while the node is dead and the fault is latched** (the documented stop).
   He expects the episode to end and stay ended: no new `dead` message a minute later, and no switch-on when the node
   returns. Pinned by `test_rf1_a_hand_stop_while_dead_holds` (Task 7; P1).
2. **He sets the helper to `{"p":"idle"}` in the middle of an attempt.** He expects no heater `off`/`on` after his
   edit, and that his idle stays. Pinned by `test_rf2_a_hand_stop_during_an_attempt_wins` (Task 7; P2).
3. **`attempt_limit` set to 1.** He expects the `limit` message at the first failure and hourly tries from then on,
   not a quick retry, and no "1 faults … keeps tripping" message (P8). Pinned by
   `test_rf3_a_limit_of_one_messages_at_the_first_failure` (Task 5) and `test_p8_a_limit_of_one_repeats_at_the_second_fault`
   (Task 8).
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
| `tests/hot_tub/fakes.py` | new: `FakePuck` (whole file in Task 1) | 1 |
| `tests/hot_tub/conftest.py` | new: constants, `Clock`, fixtures `hass_config_dir`, `puck`, `seen`, `clock`, `recovery`, helpers (whole file in Task 1) | 1 |
| `tests/hot_tub/test_00_harness.py` | fake self-checks, T26, T22 (load) | 1 |
| `tests/hot_tub/test_01_helper.py` | T19, T35, T36, RF5 | 2 |
| `tests/hot_tub/test_02_start.py` | T2, T16 (start), T18, T25, T28 (wait), T34 | 3 |
| `tests/hot_tub/test_03_attempt.py` | T1, T8, T9, T20, T21, T22 (attempt), T37, RF4 | 4 |
| `tests/hot_tub/test_04_schedule.py` | T3, T4, T5, T10, T10b, T23, T29, RF3 | 5 |
| `tests/hot_tub/test_05_dead.py` | T11, T12, T27, T30, T31 (two) | 6 |
| `tests/hot_tub/test_06_cancel.py` | T15, T16 (own `off`), T17, T28 (probe), T32, T33, T43, T44, RF1, RF2 | 7 |
| `tests/hot_tub/test_07_messages.py` | T6, T7, T38, T39, T40, T41, T42, P8 | 8 |
| `tests/hot_tub/test_08_restart.py` | T13, T14 (two), T24 | 9 |
| `tests/hot_tub/test_09_docs.py` | README and description | 10 |
| `README.md` | new section "Hot tub heater recovery" | 10 |
| `scripts/mutation_check_hot_tub.py` | new: M1–M64, M66, M67, M68, P1, P2, P8, A1, A1w, A1r, B1 with named killers | 11 |
| `tests/test_32_mutation_check.py` | the hot-tub battery's static checks | 11 |


## Before Task 1 (controller)

Make the build worktree from the plan's commit, as the house rule says. Inside the project:

```bash
git worktree add -b feat/w8-hot-tub-recovery .worktrees/w8-build spec/w8-hot-tub-recovery
cd .worktrees/w8-build && uv sync --group dev && uv run pytest -q tests/test_32_mutation_check.py
```

Expected: `13 passed`.

## The blueprint's shape (every task builds into it)

The action list has these blocks, in this order. Every block is at the top level of `actions:`, so the two copies of
`Write` and `Tell` are the same text and a mutation reaches both. The aliases are fixed, because traces and the
mutation anchors use them:

| Block (`alias:`) | Task | What it does |
|---|---|---|
| `Guard: helper` | 2 | D40: if the helper is `unavailable` or its `max` is below 255 (a missing helper has none), create the `…_helper` notification and `stop`. No log line |
| `Read` | 2 | every variable a decision reads, once per run (the table below) |
| `Decide: the heater's off` | 7 | rule 2 (D49): the `off` trigger in `wait`/`probe`/`dead`, not `own_off` → wait up to `trip_grace` for a fault that **turns** `on`; `tid` becomes its id, or `cancel` |
| `Decide` (variables) | 5 | `n_fail`, `c_fail`, `fail_delay`, `limit_now` for R8, R10f, R12 |
| `Decide`'s `choose` | 2–9 | the R-table, one option per rule, in this order: R13, P1, R5, R1, R5b, R3, R4, R10u, R10, R10f, R8, R11, R12. Each option sets `new`, `event` and (R3) `go` |
| `Write` | 2 | if `new is mapping`: `input_text.set_value` with `{{ new \| to_json }}`, then the read-back; a mismatch is `stop` with `error: true` |
| `Tell` | 5 | if `event != ''`: the message variables, the persistent notification's create (`limit`, `dead`) or dismiss (`recovered`, `stop`), then `notify_actions` last |
| `Attempt` | 4 | `stop` unless `go`; then `try_obj` and `s` = the `try` object just written |
| `Step 1: reboot` … `Step 4: off and on, step 5: watch` | 4, 6, 7 | §5.3 steps 1–5, with P2's first check and step 4's `wanted` check (Task 7) between steps 3 and 4 |
| `P2: a hand edit wins` (second), `Outcome` | 4, 5, 7 | P2's second check; the failure schedule for the attempt's *n*, then one option per outcome: R7, R5, R6d, R6 |
| `Write`, `Tell` (second copies) | 4, 5 | the same text as the first copies |

`Read`'s variables, with their names fixed (the mutation list uses them):

| Variable | Value |
|---|---|
| `heater_id`, `oc_id`, `helper_id` | the required entity inputs (top-level `variables:`) |
| `oh_id`, `reboot_id`, `node_id`, `wanted_id` | the optional entity inputs normalised: `"{{ x if x is string else '' }}"` |
| `clear_ids` | `"{{ ([x] if x else []) if x is string else (x or []) \| list }}"` |
| `heater`, `note_id` | the switch's friendly name; `hot_tub_recovery_<heater id with _>` (P3) |
| `cool_oc_s` … `slow_s`, `limit` | the timing inputs in seconds, as integers; `limit` = `attempt_limit` |
| `trip_grace`, `latch_check`, `stale_margin`, `repeat_window` | 10, 35, 120, 86400 |
| `tid` | `trigger.id`; rule 2 may set it to `oc`, `oh` or `cancel` |
| `now_ts`, `parsed`, `usable`, `s`, `bare` | the clock and the helper (D2–D4, P1) |
| `rearmed` | the trigger is `rearm_wanted` (with `wanted_entity` set) or `rearm_heater` (without): his `on` after a stop (P1, D57; Task 7) |
| `fault_oc`, `fault_oh`, `fault_on`, `cause_now` | the fault sensors; overheat wins (D7) |
| `reachable` | the switch is not `unavailable`/`unknown` and the node is not `dead` (D18) |
| `wanted_set`, `wanted_tick`, `wanted_trig`, `unwanted` | D5, D20, D48 |
| `own_off` | the `off` within `trip_grace` of `tt` or `te` (D5, D50) |
| `new`, `event`, `go` | `null`, `''`, `false`; set by `Decide` and `Outcome` |

The `try` object written at R3 is `s` with `p` = `try`, `n` + 1, `st` = `now_ts`, `r` = `''` and `due` = `now_ts +
settle_s + latch_check + gap_s + watch_s + stale_margin`. The attempt keeps it as `try_obj` for P2's check
(`states(helper_id) != try_obj | to_json`).

---

### Task 1: Harness, `FakePuck` and the blueprint skeleton (D1, D31, D33, D41; T22 load, T26)

**Files:**
- Create: `tests/hot_tub/__init__.py` (empty), `tests/hot_tub/fakes.py`, `tests/hot_tub/conftest.py`,
  `tests/hot_tub/test_00_harness.py`, `automation/hot_tub_heater_recovery.yaml`

**Interfaces:**
- Produces, in `tests/hot_tub/fakes.py`: the entity constants and `class FakePuck` (whole file below).
  - `FakePuck(hass)`: `calls`, `trip(sensor=OC)`, `trip_on_switch_on(count=1, sensor=OC, after=27.0)`,
    `dead(mode="raise", unavailable=False)`, `die_at_next_call(mode="raise")`, `alive(returning=None)`,
    `fail(service, entity_id)`, `set(entity_id, state)`, `next_event()`, `cancel()`, and the flags
    `latch_survives_reboot` and `reboot_off_delay`.
- Produces, in `tests/hot_tub/conftest.py` (whole file below):
  - the constants `REPO`, `BLUEPRINT`, `BLUEPRINT_PATH`, `HELPER`, `WANTED`, `AUTOMATION`, `NOTE`, `HELPER_NOTE`,
    `IDLE`, `NOTIFY`, `FULL`, `MINIMAL`;
  - the functions `settle()`, `loud(caplog, level=WARNING)`, `helper(hass)`, `set_helper(hass, value)`,
    `trip(puck, sensor=OC)`, `rel(puck, t0)`, `starts(puck)`, `switch_ons(puck)`, `events(seen)`, `episode(**kw)`,
    `blueprint()`, `reload_automation(hass)`, and `class Clock`;
  - the fixtures `hass_config_dir`, `puck`, `seen`, `clock` and `recovery(*, inputs=None, helper_value=IDLE,
    helper_max=255, helper=True, boot=False, second=30, initial=None, **overrides)`.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_00_harness.py`:

```python
"""Harness self-checks (the FakePuck is the 1 Dec device, spec §2.2) and the blueprint's interface (T22, T26)."""

import json

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import AUTOMATION, BLUEPRINT, IDLE, MINIMAL, blueprint, helper, loud, settle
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
    assert loud(caplog) == []
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_00_harness.py -q`. Expected: collection fails (no
  `fakes.py`). With the harness written but no blueprint, the replay gives `1 failed, 3 errors`: the fixtures cannot copy a
  missing blueprint.
- [ ] **Step 3: Write `fakes.py`, `conftest.py` and the blueprint skeleton.**

  `tests/hot_tub/fakes.py`:

```python
"""FakePuck: the Shelly Wave 1PM Mini that drives the hot tub heater, as it behaved on 1 Dec (spec §2.1, §2.2, D31).

- A trip latches its fault sensor `on`. While the node is alive the device sends it again every 30 s; the heater
  switch keeps reading `on` (§2.2).
- The idle buttons are local to Z-Wave JS: they set the sensor `off` and work while the node is dead (P5).
- The reboot (the reboot switch's `turn_on`) ends every latch the device does not keep (`latch_survives_reboot`).
- A dead node fails switch calls (`raise`: HomeAssistantError, never a plain Exception, D31) or ignores them
  (`silent`). A node that comes back has been power-cycled: every latch is gone.

Every scheduled event goes through async_track_point_in_utc_time, so async_fire_time_changed fires it, and
`next_event()` tells the Clock where to stop. `cancel()` removes the pending ones (the puck fixture's teardown).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

HEATER = "switch.hot_tub_heater"
REBOOT = "switch.hot_tub_heater_device_reboot"
OC = "binary_sensor.hot_tub_heater_over_current_detected"
OH = "binary_sensor.hot_tub_heater_overheat_detected"
CLEAR_OC = "button.hot_tub_heater_idle_over_current_status"
CLEAR_OH = "button.hot_tub_heater_idle_heat_alarm_status"
NODE = "sensor.hot_tub_heater_node_status"

CLEARS = {CLEAR_OC: OC, CLEAR_OH: OH}
REPEAT = 30.0                       # the device re-sends a latched alarm every 30 s (§2.2)
RADIO = (HEATER, REBOOT, OC, OH)    # the entities that go unavailable with the node


class FakePuck:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[tuple[float, str, str]] = []
        self.latch_survives_reboot: set[str] = set()
        self.reboot_off_delay: float | None = None
        self.mode: str | None = None                 # None: alive; "raise" or "silent": dead
        self._die_next: str | None = None
        self._failing: set[tuple[str, str]] = set()
        self._on_trips: list[tuple[str, float]] = []
        self._saved: dict[str, str] = {}
        self._timers: dict[CALLBACK_TYPE, float] = {}
        self._repeats: dict[str, CALLBACK_TYPE] = {}
        hass.services.async_register("switch", "turn_on", self._turn_on)
        hass.services.async_register("switch", "turn_off", self._turn_off)
        hass.services.async_register("button", "press", self._press)
        hass.states.async_set(HEATER, "on", {"friendly_name": "Hot tub heater"})
        hass.states.async_set(REBOOT, "on")          # as at Hytta since 1 Dec
        hass.states.async_set(OC, "off")
        hass.states.async_set(OH, "off")
        hass.states.async_set(NODE, "alive")
        hass.states.async_set(CLEAR_OC, "unknown")
        hass.states.async_set(CLEAR_OH, "unknown")

    # ---- what a test does to the device ----
    def trip(self, sensor: str = OC) -> None:
        """The device reports a fault: the sensor goes on and stays latched; the switch is unchanged (§2.2)."""
        self.set(sensor, "on")
        self._repeat_in(sensor, REPEAT)

    def trip_on_switch_on(self, count: int = 1, sensor: str = OC, after: float = 27.0) -> None:
        """The next `count` heater switch-ons trip `after` seconds later."""
        self._on_trips.extend([(sensor, after)] * count)

    def dead(self, mode: str = "raise", unavailable: bool = False) -> None:
        self.mode = mode
        self.hass.states.async_set(NODE, "dead")
        if unavailable:
            for entity_id in RADIO:
                self._saved[entity_id] = self.hass.states.get(entity_id).state
                self.set(entity_id, "unavailable")

    def die_at_next_call(self, mode: str = "raise") -> None:
        self._die_next = mode

    def alive(self, returning: dict[str, str] | None = None) -> None:
        """The node answers again after a power cycle: every latch has ended; unavailable entities come back."""
        self.mode = None
        self.hass.states.async_set(NODE, "alive")
        for sensor in list(self._repeats):
            self._unlatch(sensor)
        for entity_id, before in self._saved.items():
            if self.hass.states.get(entity_id).state == "unavailable":
                self.set(entity_id, (returning or {}).get(entity_id, before))
        self._saved.clear()

    def fail(self, service: str, entity_id: str) -> None:
        """That call raises HomeAssistantError and changes nothing, until the test ends (T20)."""
        self._failing.add((service, entity_id))

    def set(self, entity_id: str, state: str) -> None:
        """An outside change (his off, a power return), keeping the attributes. No call is recorded."""
        old = self.hass.states.get(entity_id)
        self.hass.states.async_set(entity_id, state, old.attributes if old else None)

    def next_event(self) -> float | None:
        return min(self._timers.values(), default=None)

    def cancel(self) -> None:
        for unsub in list(self._timers):
            unsub()
        self._timers.clear()
        self._repeats.clear()

    # ---- the clock ----
    def _at(self, delay: float, action: Callable[[], None]) -> CALLBACK_TYPE:
        when = dt_util.utcnow() + timedelta(seconds=delay)
        unsub: CALLBACK_TYPE | None = None

        @callback
        def fire(_now: datetime) -> None:
            self._timers.pop(unsub, None)
            action()

        unsub = async_track_point_in_utc_time(self.hass, fire, when)
        self._timers[unsub] = when.timestamp()
        return unsub

    def _drop(self, unsub: CALLBACK_TYPE) -> None:
        if unsub in self._timers:
            del self._timers[unsub]
            unsub()

    def _repeat_in(self, sensor: str, delay: float) -> None:
        if sensor in self._repeats:
            self._drop(self._repeats[sensor])

        def repeat() -> None:
            if self.mode is None:
                self.set(sensor, "on")
            self._repeat_in(sensor, REPEAT)

        self._repeats[sensor] = self._at(delay, repeat)

    def _unlatch(self, sensor: str) -> None:
        unsub = self._repeats.pop(sensor, None)
        if unsub is not None:
            self._drop(unsub)

    # ---- services ----
    def _record(self, call: ServiceCall, service: str) -> list[str]:
        ids = call.data.get("entity_id", [])
        ids = [ids] if isinstance(ids, str) else list(ids)
        now = dt_util.utcnow().timestamp()
        self.calls.extend((now, service, entity_id) for entity_id in ids)
        return ids

    def _answers(self, service: str, entity_id: str) -> bool:
        """Whether the node carries out this switch call; raises like a Z-Wave call to a dead node."""
        if (service, entity_id) in self._failing:
            raise HomeAssistantError(f"{entity_id}: {service} failed")
        if self._die_next is not None:
            mode, self._die_next = self._die_next, None
            self.dead(mode)
        if self.mode == "raise":
            raise HomeAssistantError(f"{entity_id}: the node is dead")
        return self.mode is None

    async def _turn_on(self, call: ServiceCall) -> None:
        for entity_id in self._record(call, "turn_on"):
            if not self._answers("turn_on", entity_id):
                continue
            self.set(entity_id, "on")
            if entity_id == REBOOT:
                for sensor in list(self._repeats):
                    if sensor not in self.latch_survives_reboot:
                        self._unlatch(sensor)
                if self.reboot_off_delay is not None:
                    self._at(self.reboot_off_delay, lambda: self.set(HEATER, "off"))
            elif entity_id == HEATER and self._on_trips:
                sensor, after = self._on_trips.pop(0)
                self._at(after, lambda sensor=sensor: self.trip(sensor))

    async def _turn_off(self, call: ServiceCall) -> None:
        for entity_id in self._record(call, "turn_off"):
            if self._answers("turn_off", entity_id):
                self.set(entity_id, "off")

    async def _press(self, call: ServiceCall) -> None:
        for button in self._record(call, "press"):
            sensor = CLEARS.get(button)
            self.hass.states.async_set(button, dt_util.utcnow().isoformat())
            if sensor is None or self.hass.states.get(sensor).state == "unavailable":
                continue
            self.set(sensor, "off")
            if sensor in self._repeats:
                self._repeat_in(sensor, REPEAT)
```

  `tests/hot_tub/conftest.py`:

```python
"""Hot tub recovery suite (W-8): a real HA core with this blueprint installed, the FakePuck, and a clock that stops
at every minute tick and every puck event.

Overrides the root conftest's `hass_config_dir` (which installs the cabin blueprint) and `clock`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import pathlib
import shutil
import types

import pytest
import yaml
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .fakes import CLEAR_OC, CLEAR_OH, HEATER, NODE, OC, OH, REBOOT, FakePuck

REPO = pathlib.Path(__file__).resolve().parents[2]
BLUEPRINT = REPO / "automation" / "hot_tub_heater_recovery.yaml"
BLUEPRINT_PATH = "jmgiaever/hot_tub_heater_recovery.yaml"

HELPER = "input_text.hot_tub_heater_recovery"
WANTED = "input_boolean.hot_tub_wanted"
AUTOMATION = "automation.hot_tub_heater_recovery"
NOTE = "hot_tub_recovery_switch_hot_tub_heater"
HELPER_NOTE = NOTE + "_helper"
IDLE = '{"p":"idle","k":0,"k0":0}'

NOTIFY = [{"action": "test.notify", "data": {
    "event": "{{ recovery_event }}", "title": "{{ recovery_title }}", "message": "{{ recovery_message }}",
    "attempts": "{{ attempts }}", "cause": "{{ cause }}", "heater": "{{ heater }}"}}]
FULL = {"heater_switch": HEATER, "over_current_sensor": OC, "overheat_sensor": OH,
        "clear_buttons": [CLEAR_OC, CLEAR_OH], "reboot_switch": REBOOT, "node_status_sensor": NODE,
        "state_helper": HELPER, "notify_actions": NOTIFY}
MINIMAL = {"heater_switch": HEATER, "over_current_sensor": OC, "state_helper": HELPER}


async def settle() -> None:
    """Let HA process what is pending (state changes, service calls, a run up to its next wait) without moving time."""
    for _ in range(50):
        await asyncio.sleep(0)


def loud(caplog, level: int = logging.WARNING) -> list[str]:
    """Home Assistant's log lines at `level` or above. asyncio's "Executing <Task …> took 30.000 seconds" warnings
    come from the frozen clock's jumps, not from the blueprint, so only homeassistant.* loggers count (the house
    filter, tests/motion_lights/test_02_countdown.py)."""
    return [r.getMessage() for r in caplog.records if r.levelno >= level and r.name.startswith("homeassistant")]


def helper(hass: HomeAssistant) -> dict:
    return json.loads(hass.states.get(HELPER).state)


async def set_helper(hass: HomeAssistant, value: dict | str) -> None:
    text = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
    await hass.services.async_call("input_text", "set_value", {"entity_id": HELPER, "value": text}, blocking=True)
    await settle()


async def trip(puck: FakePuck, sensor: str = OC) -> None:
    puck.trip(sensor)
    await settle()


def rel(puck: FakePuck, t0: float) -> list[tuple[int, str, str]]:
    return [(round(ts - t0), service, entity) for ts, service, entity in puck.calls]


def starts(puck: FakePuck) -> list[float]:
    """The attempts' start times: the reboot switch's turn_off (step 1)."""
    return [ts for ts, service, entity in puck.calls if (service, entity) == ("turn_off", REBOOT)]


def switch_ons(puck: FakePuck) -> list[float]:
    return [ts for ts, service, entity in puck.calls if (service, entity) == ("turn_on", HEATER)]


def events(seen: types.SimpleNamespace) -> list[str]:
    return [c.data["event"] for c in seen.notify]


def episode(**kw) -> dict:
    """A `wait` helper object at now, with all twelve keys."""
    now = int(dt_util.utcnow().timestamp())
    return {"p": "wait", "n": 0, "due": now, "c": "oc", "t0": now, "tt": now, "st": 0, "te": 0, "r": "",
            "told": [], "k": 1, "k0": now} | kw


class _InputLoader(yaml.SafeLoader):
    pass


_InputLoader.add_constructor("!input", lambda loader, node: loader.construct_scalar(node))


def blueprint() -> tuple[dict, dict]:
    """The blueprint document and its inputs, flattened over input sections."""
    document = yaml.load(BLUEPRINT.read_text(), Loader=_InputLoader)
    inputs: dict = {}
    for name, spec in document["blueprint"]["input"].items():
        if isinstance(spec, dict) and "input" in spec:
            inputs.update(spec["input"])
        else:
            inputs[name] = spec
    return document, inputs


async def reload_automation(hass: HomeAssistant) -> None:
    """automation.reload with the same instance and a new description (as an edit in the UI does)."""
    config = dict(hass.data["hot_tub_config"], description="reloaded")
    pathlib.Path(hass.config.path("configuration.yaml")).write_text(yaml.safe_dump({"automation": [config]}))
    await hass.services.async_call("automation", "reload", blocking=True)
    await settle()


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


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Temp HA config dir with this blueprint installed where HA looks for it (review I5)."""
    dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "automation" / "jmgiaever"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, dest / "hot_tub_heater_recovery.yaml")
    return hass_tmp_config_dir


@pytest.fixture
def puck(hass: HomeAssistant):
    """The device; its pending events are cancelled at teardown, so no timer outlives the test (review I5)."""
    fake = FakePuck(hass)
    yield fake
    fake.cancel()


def _mocks(hass: HomeAssistant, seen: types.SimpleNamespace) -> None:
    seen.notify = async_mock_service(hass, "test", "notify")
    seen.create = async_mock_service(hass, "persistent_notification", "create")
    seen.dismiss = async_mock_service(hass, "persistent_notification", "dismiss")
    seen.log = async_mock_service(hass, "system_log", "write")


@pytest.fixture
def seen(hass: HomeAssistant) -> types.SimpleNamespace:
    """The calls the blueprint makes besides the device: notify_actions, persistent notifications, the log."""
    calls = types.SimpleNamespace()
    _mocks(hass, calls)
    return calls


@pytest.fixture
def clock(hass: HomeAssistant, freezer, puck: FakePuck) -> Clock:
    return Clock(hass, freezer, puck)


@pytest.fixture
async def recovery(hass: HomeAssistant, freezer, puck: FakePuck, seen: types.SimpleNamespace):
    """Set up the helpers and the automation; turn the automation off at teardown, so its tick does not outlive the
    test (review I5).

    recovery(inputs=FULL, helper_value=IDLE, helper_max=255, helper=True, boot=False, second=30, initial=None,
    **overrides): `overrides` replace single inputs; `initial` sets entity states first; `boot` sets up before HA
    starts; `helper_value=None` leaves the helper as set up (restored, or empty)."""
    created: list[bool] = []

    async def _setup(*, inputs: dict | None = None, helper_value: str | None = IDLE, helper_max: int = 255,
                     helper: bool = True, boot: bool = False, second: int = 30, initial: dict | None = None,
                     **overrides) -> None:
        freezer.move_to(dt_util.utcnow().replace(second=second, microsecond=0))
        for entity_id, state in (initial or {}).items():
            puck.set(entity_id, state)
        assert await async_setup_component(hass, "input_boolean",
                                           {"input_boolean": {"hot_tub_wanted": {"initial": True}}})
        if helper:
            assert await async_setup_component(hass, "input_text", {"input_text": {"hot_tub_heater_recovery": {
                "name": "Hot tub heater recovery", "max": helper_max}}})
            if helper_value is not None:
                await hass.services.async_call("input_text", "set_value",
                                               {"entity_id": HELPER, "value": helper_value}, blocking=True)
        if boot:
            hass.set_state(CoreState.not_running)
        config = {"id": "hot_tub_heater_recovery", "alias": "Hot tub heater recovery",
                  "use_blueprint": {"path": BLUEPRINT_PATH, "input": (inputs or FULL) | overrides}}
        hass.data["hot_tub_config"] = config
        assert await async_setup_component(hass, "automation", {"automation": [config]})
        if boot:
            await hass.async_start()
        await settle()
        state = hass.states.get(AUTOMATION)
        assert state is not None and state.state == "on", state
        created.append(True)
        _mocks(hass, seen)       # the automation setup can load the real persistent_notification

    yield _setup

    if created:
        await hass.services.async_call("automation", "turn_off", {"entity_id": AUTOMATION}, blocking=True)
```

  `automation/hot_tub_heater_recovery.yaml`: the metadata, every input, the triggers, the top-level variables, and a
  placeholder `actions:` that Task 2 replaces. Task 10 adds the description's last paragraph.

```yaml
blueprint:
  name: Hot tub heater recovery
  description: >-
    Brings a heater back after its Z-Wave relay trips on over-current or overheat (built for a Shelly Wave 1PM
    Mini). After a cool-off it reboots the device, presses its idle buttons, waits 35 s to see whether the device
    reports the fault again, switches the heater off and on, and watches it. It retries after 1 min, then every
    10 min; after the attempt limit it sends one message and tries hourly until a restart holds for an hour. It
    recovers only a heater that was on (or wanted) when it tripped, sends no command to a dead node, and keeps the
    episode in a Text helper (max length 255, no initial value), so a restart or reload picks it up again. To end an
    episode, set the helper to {"p":"idle"}.
  domain: automation
  author: Joachim M. G. Giæver
  homeassistant:
    min_version: "2026.10.0"
  input:
    device:
      name: Device
      icon: mdi:hot-tub
      input:
        heater_switch:
          name: Heater switch
          description: The relay that drives the heater.
          selector:
            entity:
              domain: switch
        over_current_sensor:
          name: Over-current sensor
          selector:
            entity:
              domain: binary_sensor
        overheat_sensor:
          name: Overheat sensor
          default: []
          selector:
            entity:
              domain: binary_sensor
        clear_buttons:
          name: Clear buttons
          description: The device's "Idle … status" buttons, pressed at every attempt (the heat-alarm one included).
          default: []
          selector:
            entity:
              domain: button
              multiple: true
        reboot_switch:
          name: Reboot switch
          description: The Z-Wave "Device Reboot" switch. Empty = no reboot step.
          default: []
          selector:
            entity:
              domain: switch
        node_status_sensor:
          name: Node status sensor
          description: The Z-Wave "Node status" sensor; dead = no commands.
          default: []
          selector:
            entity:
              domain: sensor
        wanted_entity:
          name: Wanted
          description: An entity that says whether the heater should be on (a thermostat). Empty = the switch at the trip decides.
          default: []
          selector:
            entity:
              domain:
                - input_boolean
                - binary_sensor
                - switch
        state_helper:
          name: Episode helper
          description: A Text helper with max length 255 and no initial value, one per heater.
          selector:
            entity:
              domain: input_text
    timing:
      name: Timing
      icon: mdi:timer-outline
      collapsed: true
      input:
        cooloff_over_current:
          name: Over-current cool-off
          default: 60
          selector:
            number:
              min: 0
              max: 600
              unit_of_measurement: s
              mode: box
        cooloff_overheat:
          name: Overheat cool-off
          default: 10
          selector:
            number:
              min: 1
              max: 120
              unit_of_measurement: min
              mode: box
        reboot_settle:
          name: Reboot settle
          default: 10
          selector:
            number:
              min: 0
              max: 120
              unit_of_measurement: s
              mode: box
        toggle_gap:
          name: Off/on gap
          default: 3
          selector:
            number:
              min: 1
              max: 30
              unit_of_measurement: s
              mode: box
        watch:
          name: Watch
          default: 60
          selector:
            number:
              min: 10
              max: 600
              unit_of_measurement: s
              mode: box
        hold_window:
          name: Hold window
          default: 60
          selector:
            number:
              min: 5
              max: 240
              unit_of_measurement: min
              mode: box
        quick_retry:
          name: Quick retry
          default: 1
          selector:
            number:
              min: 1
              max: 30
              unit_of_measurement: min
              mode: box
        backoff:
          name: Back-off
          default: 10
          selector:
            number:
              min: 1
              max: 120
              unit_of_measurement: min
              mode: box
        attempt_limit:
          name: Attempt limit
          default: 3
          selector:
            number:
              min: 1
              max: 10
              mode: box
        slow_retry:
          name: Slow retry
          default: 60
          selector:
            number:
              min: 10
              max: 360
              unit_of_measurement: min
              mode: box
    messages:
      name: Messages
      icon: mdi:message-alert-outline
      input:
        notify_actions:
          name: Messages
          description: >-
            Actions run for each message, with recovery_event, recovery_title, recovery_message, attempts, cause
            and heater.
          default: []
          selector:
            action: {}

mode: single
max_exceeded: silent

triggers:
  - trigger: state
    entity_id: !input over_current_sensor
    from: "off"
    to: "on"
    id: oc
  - trigger: state
    entity_id: !input overheat_sensor
    from: "off"
    to: "on"
    id: oh
  - trigger: state
    entity_id: !input heater_switch
    from: "on"
    to: "off"
    id: "off"
  - trigger: state
    entity_id: !input wanted_entity
    from: "on"
    to: "off"
    id: unwanted
  - trigger: state
    entity_id: !input node_status_sensor
    to: alive
    id: alive
  - trigger: time_pattern
    minutes: "/1"
    id: tick

variables:
  heater_id: !input heater_switch
  oc_id: !input over_current_sensor
  helper_id: !input state_helper
  oh_in: !input overheat_sensor
  reboot_in: !input reboot_switch
  node_in: !input node_status_sensor
  wanted_in: !input wanted_entity
  clear_in: !input clear_buttons
  cooloff_over_current: !input cooloff_over_current
  cooloff_overheat: !input cooloff_overheat
  reboot_settle: !input reboot_settle
  toggle_gap: !input toggle_gap
  watch: !input watch
  hold_window: !input hold_window
  quick_retry: !input quick_retry
  backoff: !input backoff
  attempt_limit: !input attempt_limit
  slow_retry: !input slow_retry
  oh_id: "{{ oh_in if oh_in is string else '' }}"
  reboot_id: "{{ reboot_in if reboot_in is string else '' }}"
  node_id: "{{ node_in if node_in is string else '' }}"
  wanted_id: "{{ wanted_in if wanted_in is string else '' }}"
  clear_ids: "{{ ([clear_in] if clear_in else []) if clear_in is string else (clear_in or []) | list }}"
  heater: "{{ state_attr(heater_id, 'friendly_name') or heater_id }}"
  cool_oc_s: "{{ cooloff_over_current | int }}"
  cool_oh_s: "{{ (cooloff_overheat * 60) | int }}"
  settle_s: "{{ reboot_settle | int }}"
  gap_s: "{{ toggle_gap | int }}"
  watch_s: "{{ watch | int }}"
  hold_s: "{{ (hold_window * 60) | int }}"
  quick_s: "{{ (quick_retry * 60) | int }}"
  backoff_s: "{{ (backoff * 60) | int }}"
  slow_s: "{{ (slow_retry * 60) | int }}"
  limit: "{{ attempt_limit | int }}"
  trip_grace: 10
  latch_check: 35
  stale_margin: 120
  repeat_window: 86400
  note_id: "hot_tub_recovery_{{ heater_id | replace('.', '_') }}"

actions:
  - alias: Read
    variables:
      now_ts: "{{ now().timestamp() | int }}"
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub/test_00_harness.py -q`. Expected (replayed): `4 passed`. Then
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
- Consumes: Task 1's fixtures.
- Produces: `Guard: helper`, `Read` (every variable of the shape table), `Decide`'s `choose` with R13 only, and `Write`. Later tasks add options that set `new`, `event` and `go`.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_01_helper.py`:

```python
"""The helper: the guard (D40), unusable values (D4, R13), a missing heater switch (RF5)."""

import json
import logging

import pytest
from homeassistant.core import HomeAssistant

from .conftest import HELPER_NOTE, IDLE, helper, loud, trip
from .fakes import FakePuck

CORPUS = ["not json", "unknown", "", "[]", "42", '{"p":"wait"}', '{"p":"bogus"}']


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

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_01_helper.py -q`. Expected (replayed, see Provenance): `9 failed, 2 passed`. Red: `test_t19_an_unusable_helper_is_idle_with_one_warning[42]`, `test_t19_an_unusable_helper_is_idle_with_one_warning[[]]`, `test_t19_an_unusable_helper_is_idle_with_one_warning[]`, `test_t19_an_unusable_helper_is_idle_with_one_warning[not`, `test_t19_an_unusable_helper_is_idle_with_one_warning[unknown]`, `test_t19_an_unusable_helper_is_idle_with_one_warning[{"p":"bogus"}]`, `test_t19_an_unusable_helper_is_idle_with_one_warning[{"p":"wait"}]`, `test_t35_a_short_helper_touches_nothing`, `test_t36_a_missing_helper_touches_nothing`. The bare idle and RF5 pass already: the skeleton does nothing.
- [ ] **Step 3: Replace the placeholder with the guard, `Read`, `Decide` (R13) and `Write`.**

  Replace Task 1's placeholder `actions:` (from `actions:` to the end of the file) with:

```yaml
actions:
  # ---- D40: no usable helper, no device command; a fixed notification id, no log line ----
  - alias: "Guard: helper"
    if:
      - condition: template
        value_template: >-
          {{ not (states(helper_id) != 'unavailable' and (state_attr(helper_id, 'max') | int(0)) >= 255) }}
    then:
      - action: persistent_notification.create
        data:
          notification_id: "{{ note_id }}_helper"
          title: "{{ heater }} recovery"
          message: >-
            {{ heater }} recovery needs the Text helper {{ helper_id }} with max length 255. It does nothing until
            that helper exists with that length.
      - stop: "the helper is missing or shorter than 255"

  # ---- Read: everything a decision uses, once per run ----
  - alias: Read
    variables:
      tid: "{{ trigger.id }}"
      now_ts: "{{ now().timestamp() | int }}"
      parsed: "{{ states(helper_id) | from_json(default=none) }}"
      usable: >-
        {{ parsed is mapping and parsed.get('p') in ['idle', 'wait', 'try', 'probe', 'dead']
           and (parsed.get('p') in ['idle', 'dead'] or parsed.get('due') is number) }}
      s: >-
        {% set d = parsed if usable else {'p': 'idle'} %}
        {{ {'p': d.p, 'n': d.get('n', 0) | int(0), 'due': d.get('due', 0) | int(0), 'c': d.get('c', 'oc'),
            't0': d.get('t0', 0) | int(0), 'tt': d.get('tt', 0) | int(0), 'st': d.get('st', 0) | int(0),
            'te': d.get('te', 0) | int(0), 'r': d.get('r', ''), 'told': d.get('told', []) | list,
            'k': d.get('k', 0) | int(0), 'k0': d.get('k0', now_ts) | int(now_ts)} }}
      bare: "{{ usable and parsed.get('k') is none and s.p == 'idle' }}"
      fault_oc: "{{ is_state(oc_id, 'on') }}"
      fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
      fault_on: "{{ fault_oc or fault_oh }}"
      cause_now: "{{ 'oh' if fault_oh else 'oc' }}"
      reachable: >-
        {{ states(heater_id) not in ['unavailable', 'unknown']
           and (node_id == '' or not is_state(node_id, 'dead')) }}
      wanted_set: "{{ wanted_id != '' }}"
      wanted_tick: "{{ is_state(wanted_id, 'on') if wanted_set else is_state(heater_id, 'on') }}"
      wanted_trig: >-
        {{ is_state(wanted_id, 'on') if wanted_set else
           (is_state(heater_id, 'on') or (is_state(heater_id, 'off')
            and now_ts - as_timestamp(states[heater_id].last_changed) <= trip_grace)) }}
      unwanted: "{{ wanted_set and is_state(wanted_id, 'off') }}"
      own_off: "{{ now_ts - s.tt <= trip_grace or now_ts - s.te <= trip_grace }}"
      new: null
      event: ""
      go: false

  # ---- Decide: the R-table (spec §5.2) for this trigger and phase; sets new, event and go ----
  - choose:
      - alias: "R13 unusable helper"
        conditions:
          - condition: template
            value_template: "{{ not usable }}"
        sequence:
          - action: system_log.write
            data:
              level: warning
              logger: blueprints.jmgiaever.hot_tub_heater_recovery
              message: >-
                {{ helper_id }} held {{ states(helper_id)[:100] }}, which is not an episode; it is reset to idle.
          - variables:
              new: "{{ {'p': 'idle', 'k': s.k, 'k0': s.k0} }}"
  # ---- Write (D2, D40): the whole object, then the read-back; a mismatch stops before any command ----
  - alias: Write
    if:
      - condition: template
        value_template: "{{ new is mapping }}"
    then:
      - action: input_text.set_value
        target:
          entity_id: "{{ helper_id }}"
        data:
          value: "{{ new | to_json }}"
      - if:
          - condition: template
            value_template: "{{ states(helper_id) != new | to_json }}"
        then:
          - stop: "the helper does not hold what was written"
            error: true
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `15 passed`.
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
- Produces: options R1 (trigger path with `wanted_trig`, tick path with `wanted_tick` and `not bare`) and R5b. R1 advances `k`/`k0`; its `repeat` event comes in Task 8.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_02_start.py`:

```python
"""Starting an episode: R1 (trigger and tick paths), R2, the trip grace (D5, D48), the cause (D7), R5b (D36)."""

import json

from homeassistant.core import HomeAssistant

from .conftest import IDLE, helper, trip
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
    # Both on before the automation exists, so one evaluation (the tick) reads both (review I1: two back-to-back
    # trips run the first trigger's run inside the first state write, before the second sensor is on).
    await recovery(initial={OH: "on", OC: "on"})
    t = int(clock.now())
    await clock.advance(31)                                     # the tick at t + 30
    state = helper(hass)
    assert (state["p"], state["c"], state["due"]) == ("wait", "oh", t + 30 + 600)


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

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_02_start.py -q`. Expected (replayed, see Provenance): `4 failed, 2 passed`. Red: `test_t16_an_off_2_s_before_the_trip_still_starts_the_episode`, `test_t18_a_missed_trip_starts_on_the_tick`, `test_t25_overheat_wins_when_both_read_on`, `test_t28_trips_during_wait`. T2 and T34 pass already: nothing starts yet.
- [ ] **Step 3: Add R1 and R5b to `Decide`.**

  Insert after option `R13 unusable helper`:

```yaml
      - alias: "R1 an episode starts"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'idle' and ((tid in ['oc', 'oh'] and wanted_trig)
                 or (tid == 'tick' and not bare and fault_on and wanted_tick)) }}
        sequence:
          - variables:
              k_new: "{{ 1 if now_ts - s.k0 >= repeat_window else s.k + 1 }}"
              k0_new: "{{ now_ts if now_ts - s.k0 >= repeat_window else s.k0 }}"
              c_new: "{{ 'oh' if (tid == 'oh' or cause_now == 'oh') else 'oc' }}"
          - variables:
              new: >-
                {{ {'p': 'wait', 'n': 0, 'due': now_ts + (cool_oh_s if c_new == 'oh' else cool_oc_s), 'c': c_new,
                    't0': now_ts, 'tt': now_ts, 'st': 0, 'te': 0, 'r': '', 'told': [], 'k': k_new, 'k0': k0_new} }}
      - alias: "R5b a trip in wait or dead"
        conditions:
          - condition: template
            value_template: "{{ tid in ['oc', 'oh'] and s.p in ['wait', 'dead'] }}"
        sequence:
          - variables:
              new: >-
                {% set oh = tid == 'oh' or cause_now == 'oh' %}
                {{ dict(s, tt=now_ts, c='oh' if oh else s.c,
                        due=[s.due, now_ts + cool_oh_s] | max if (oh and s.p == 'wait') else s.due) }}
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `21 passed`.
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
- Produces: option R3 (writes the `try` object through `Write` before the first command), option R10 without its fault check (m5: Task 5 adds it), the attempt steps 1–5 (no heater-`off` watch yet), `Outcome` with R7 and R6 (`fail_delay` = `quick_s`, `limit_now` false until Task 5), and the second `Write`. Every service call in steps 1–4 has `continue_on_error: true`.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_03_attempt.py`:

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
    # HA logs "Error executing script" at ERROR for every raising step, continue_on_error or not
    # (helpers/script.py:621-622, review I3); an unhandled one is "Unexpected error".
    assert "Unexpected error" not in caplog.text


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

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_03_attempt.py -q`. Expected (replayed, see Provenance): `8 failed`. Red: `test_rf4_a_hand_written_wait_runs_the_attempt`, `test_t1_happy_path_over_current`, `test_t20_a_raising_turn_on_is_notup`, `test_t21_a_reboot_switch_already_on_is_written_off_then_on`, `test_t22_an_attempt_without_optional_inputs`, `test_t37_the_latch_check_waits_for_the_devices_repeat`, `test_t8_an_overheat_waits_10_min`, `test_t9_a_fault_still_on_after_the_reboot_blocks_the_switch_on`.
- [ ] **Step 3: Add R3, R10 (no fault check yet), the attempt, `Outcome` and the second `Write`.**

  Insert after option `R5b a trip in wait or dead`:

```yaml
      - alias: "R3 the attempt is due"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'wait' and tid == 'tick' and now_ts >= s.due and reachable
                 and (not wanted_set or wanted_tick) }}
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='try', n=s.n + 1, st=now_ts, r='',
                        due=now_ts + settle_s + latch_check + gap_s + watch_s + stale_margin) }}
              go: true
      - alias: "R10 the restart held"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'probe' and tid == 'tick' and now_ts >= s.due and reachable
                 and is_state(heater_id, 'on') }}
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'r': 'held', 'k': s.k, 'k0': s.k0} }}"
```

  Insert after the first `Write`:

```yaml
  # ---- Attempt (§5.3): only when R3 wrote the try object ----
  - alias: Attempt
    if:
      - condition: template
        value_template: "{{ not go }}"
    then:
      - stop: "no attempt is due"
  - variables:
      try_obj: "{{ new }}"
      s: "{{ new }}"
      watched: ""
  - alias: "Step 1: reboot"
    if:
      - condition: template
        value_template: "{{ reboot_id != '' }}"
    then:
      - action: switch.turn_off
        target:
          entity_id: "{{ reboot_id }}"
        continue_on_error: true
      - action: switch.turn_on
        target:
          entity_id: "{{ reboot_id }}"
        continue_on_error: true
      - delay:
          seconds: "{{ settle_s }}"
  - alias: "Step 2: clear"
    if:
      - condition: template
        value_template: "{{ clear_ids | length > 0 }}"
    then:
      - action: button.press
        target:
          entity_id: "{{ clear_ids }}"
        continue_on_error: true
  - alias: "Step 3: latch check"
    delay:
      seconds: "{{ latch_check }}"
  - variables:
      fault_oc: "{{ is_state(oc_id, 'on') }}"
      fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
      fault_on: "{{ fault_oc or fault_oh }}"
      r: "{{ 'fault' if fault_on else '' }}"
  - alias: "Step 4: off and on, step 5: watch"
    if:
      - condition: template
        value_template: "{{ r == '' }}"
    then:
      - variables:
          t_off: "{{ now().timestamp() }}"
      - alias: Heater off
        action: switch.turn_off
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - delay:
          seconds: "{{ gap_s }}"
      - alias: Heater on
        action: switch.turn_on
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - alias: "Step 5: watch"
        wait_for_trigger:
          - trigger: state
            entity_id: !input over_current_sensor
            from: "off"
            to: "on"
            id: oc
          - trigger: state
            entity_id: !input overheat_sensor
            from: "off"
            to: "on"
            id: oh
        timeout:
          seconds: "{{ watch_s }}"
        continue_on_timeout: true
      - variables:
          watched: "{{ wait.trigger.id if wait.trigger else '' }}"
      - variables:
          fault_oc: "{{ is_state(oc_id, 'on') }}"
          fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
          fault_on: "{{ fault_oc or fault_oh }}"
          fresh_on: >-
            {{ is_state(heater_id, 'on') and as_timestamp(states[heater_id].last_changed) > t_off }}
          r: >-
            {{ 'trip' if watched in ['oc', 'oh'] or fault_on else
               'notup' if not fresh_on else 'held' }}
  - alias: Outcome
    variables:
      now_ts: "{{ now().timestamp() | int }}"
      n_fail: "{{ s.n }}"
      c_fail: "{{ 'oh' if (watched == 'oh' or fault_oh) else ('oc' if (watched == 'oc' or fault_oc) else s.c) }}"
      fail_delay: "{{ quick_s }}"
      limit_now: false
  - choose:
      - alias: "R7 the watch passed"
        conditions:
          - condition: template
            value_template: "{{ r == 'held' }}"
        sequence:
          - variables:
              new: "{{ dict(s, p='probe', r='held', te=now_ts, due=s.st + hold_s) }}"
              event: ""
      - alias: "R6 the attempt failed"
        conditions:
          - condition: template
            value_template: "{{ r in ['trip', 'fault', 'notup'] }}"
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='wait', r=r, te=now_ts, tt=now_ts if r in ['trip', 'fault'] else s.tt, c=c_fail,
                        due=now_ts + fail_delay, told=s.told + (['limit'] if limit_now else [])) }}
              event: "{{ 'limit' if limit_now else '' }}"

  # ---- Write (D2, D40): the whole object, then the read-back; a mismatch stops before any command ----
  - alias: Write
    if:
      - condition: template
        value_template: "{{ new is mapping }}"
    then:
      - action: input_text.set_value
        target:
          entity_id: "{{ helper_id }}"
        data:
          value: "{{ new | to_json }}"
      - if:
          - condition: template
            value_template: "{{ states(helper_id) != new | to_json }}"
        then:
          - stop: "the helper does not hold what was written"
            error: true
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `29 passed`.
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
- Produces: the `Decide` variables (the full `fail_delay` and `limit_now`), the same two templates in `Outcome`, option R8 (a fault trigger, or a tick that reads a fault, after the due branches: P4), R10's fault check, and both `Tell` copies with all five message texts.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_04_schedule.py`:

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

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_04_schedule.py -q`. Expected (replayed, see Provenance): `7 failed, 1 passed`. Red: `test_rf3_a_limit_of_one_messages_at_the_first_failure`, `test_t10_a_trip_in_the_probe_is_a_failure`, `test_t10b_a_recover_trip_cycle_reaches_the_limit`, `test_t23_an_overheat_failure_waits_10_min`, `test_t29_a_fault_back_at_the_end_of_the_hold_is_a_failure`, `test_t4_two_failures_back_off_10_min`, `test_t5_one_limit_message_then_hourly`. T3 passes already: Task 4 retries after `quick_retry`.
- [ ] **Step 3: Add the schedule, R8, R10's fault check and `Tell`.**

  Insert after the `# ---- Decide` comment:

```yaml
  - alias: Decide
    variables:
      n_fail: "{{ s.n }}"
      c_fail: "{{ cause_now if fault_on else s.c }}"
      fail_delay: >-
        {% set base = slow_s if n_fail >= limit else (quick_s if n_fail == 1 else backoff_s) %}
        {{ [base, cool_oh_s] | max if c_fail == 'oh' else base }}
      limit_now: "{{ n_fail >= limit and 'limit' not in s.told }}"
```

  Replace option `R10 the restart held` with this, which also adds option `R8 a trip in the probe` in file order:

```yaml
      - alias: "R10 the restart held"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'probe' and tid == 'tick' and now_ts >= s.due and reachable and not fault_on
                 and is_state(heater_id, 'on') }}
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'r': 'held', 'k': s.k, 'k0': s.k0} }}"
      - alias: "R8 a trip in the probe"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'probe' and (tid in ['oc', 'oh'] or (tid == 'tick' and fault_on)) }}"
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='wait', r='trip', tt=now_ts, c=c_fail, due=now_ts + fail_delay,
                        told=s.told + (['limit'] if limit_now else [])) }}
              event: "{{ 'limit' if limit_now else '' }}"
```

  Insert after the first `Write`:

```yaml
  # ---- Tell (§6.2, D43): after the write, the persistent notification, then notify_actions last ----
  - alias: Tell
    if:
      - condition: template
        value_template: "{{ event != '' }}"
    then:
      - variables:
          recovery_event: "{{ event }}"
          recovery_title: "{{ heater }} recovery"
          attempts: "{{ (new if 'n' in new else s).n }}"
          cause: "{{ 'overheat' if (new if 'c' in new else s).c == 'oh' else 'over-current' }}"
          recovery_message: >-
            {%- set stop_hint = 'To end it, set ' ~ helper_id ~ ' to {"p":"idle"}; turning the automation off only pauses it.' -%}
            {%- if event == 'limit' -%}
            {{ heater }}: {{ cause }} — {{ attempts }} restarts failed. Trying again every {{ slow_retry | int }} min until it works. {{ stop_hint }}
            {%- elif event == 'dead' -%}
            {{ heater }}: {{ cause }}, but the Z-Wave device does not answer. Recovery is paused until it is back, and then it switches the heater on again. {{ stop_hint }}
            {%- elif event == 'stop' -%}
            {{ heater }}: switched off, so recovery has stopped.
            {%- elif event == 'recovered' -%}
            {{ heater }} has run for {{ hold_window | int }} min without a fault after {{ attempts }} restarts.
            {%- else -%}
            {{ heater }}: {{ new.k }} faults in the last 24 h. Something keeps tripping it.
            {%- endif -%}
      - choose:
          - conditions:
              - condition: template
                value_template: "{{ event in ['limit', 'dead'] }}"
            sequence:
              - action: persistent_notification.create
                data:
                  notification_id: "{{ note_id }}"
                  title: "{{ recovery_title }}"
                  message: "{{ recovery_message }}"
          - conditions:
              - condition: template
                value_template: "{{ event in ['recovered', 'stop'] }}"
            sequence:
              - action: persistent_notification.dismiss
                data:
                  notification_id: "{{ note_id }}"
      - sequence: !input notify_actions
        continue_on_error: true
```

  Replace `Outcome` with this (the whole block, with its change):

```yaml
  - alias: Outcome
    variables:
      now_ts: "{{ now().timestamp() | int }}"
      n_fail: "{{ s.n }}"
      c_fail: "{{ 'oh' if (watched == 'oh' or fault_oh) else ('oc' if (watched == 'oc' or fault_oc) else s.c) }}"
      fail_delay: >-
        {% set base = slow_s if n_fail >= limit else (quick_s if n_fail == 1 else backoff_s) %}
        {{ [base, cool_oh_s] | max if c_fail == 'oh' else base }}
      limit_now: "{{ n_fail >= limit and 'limit' not in s.told }}"
```

  Insert after the second `Write`:

```yaml
  # ---- Tell (§6.2, D43): after the write, the persistent notification, then notify_actions last ----
  - alias: Tell
    if:
      - condition: template
        value_template: "{{ event != '' }}"
    then:
      - variables:
          recovery_event: "{{ event }}"
          recovery_title: "{{ heater }} recovery"
          attempts: "{{ (new if 'n' in new else s).n }}"
          cause: "{{ 'overheat' if (new if 'c' in new else s).c == 'oh' else 'over-current' }}"
          recovery_message: >-
            {%- set stop_hint = 'To end it, set ' ~ helper_id ~ ' to {"p":"idle"}; turning the automation off only pauses it.' -%}
            {%- if event == 'limit' -%}
            {{ heater }}: {{ cause }} — {{ attempts }} restarts failed. Trying again every {{ slow_retry | int }} min until it works. {{ stop_hint }}
            {%- elif event == 'dead' -%}
            {{ heater }}: {{ cause }}, but the Z-Wave device does not answer. Recovery is paused until it is back, and then it switches the heater on again. {{ stop_hint }}
            {%- elif event == 'stop' -%}
            {{ heater }}: switched off, so recovery has stopped.
            {%- elif event == 'recovered' -%}
            {{ heater }} has run for {{ hold_window | int }} min without a fault after {{ attempts }} restarts.
            {%- else -%}
            {{ heater }}: {{ new.k }} faults in the last 24 h. Something keeps tripping it.
            {%- endif -%}
      - choose:
          - conditions:
              - condition: template
                value_template: "{{ event in ['limit', 'dead'] }}"
            sequence:
              - action: persistent_notification.create
                data:
                  notification_id: "{{ note_id }}"
                  title: "{{ recovery_title }}"
                  message: "{{ recovery_message }}"
          - conditions:
              - condition: template
                value_template: "{{ event in ['recovered', 'stop'] }}"
            sequence:
              - action: persistent_notification.dismiss
                data:
                  notification_id: "{{ note_id }}"
      - sequence: !input notify_actions
        continue_on_error: true
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `37 passed`.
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
- Consumes: `Tell` from Task 5 (it already creates the notification for `dead`).
- Produces: options R4, R10u (with its one `dead` message after `limit`, D39), R10f and R11 (on a tick or the `alive` trigger), the watch's reachability (`r` = `dead`) and the outcome option R6d.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_05_dead.py`:

```python
"""Reachability and the dead node: R4, R6d, R10u, R10f, R11 (D18, D19, D35, D38, D39)."""

import pytest
from homeassistant.core import HomeAssistant

from .conftest import NOTE, episode, events, helper, set_helper, starts, switch_ons, trip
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
    assert a2 <= back + 60                                      # R11 at once (alive), the attempt at the next tick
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
    assert a2 <= back + 120                                     # R11 at the next tick, the attempt at the one after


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


async def test_t31_the_hold_ends_while_dead_after_the_limit(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                           recovery) -> None:
    """R10u's one message (D39, review m3): he was told "trying again every 60 min", and that has stopped."""
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(p="probe", n=4, due=now + 60, st=now - 3540, r="held", told=["limit"]))
    puck.dead("raise")
    await clock.advance(91)                                     # the tick at due (now + 90)
    state = helper(hass)
    assert (state["p"], state["told"]) == ("probe", ["limit", "dead"])
    assert events(seen) == ["dead"] and [c.data["notification_id"] for c in seen.create] == [NOTE]
    await clock.advance(120)
    assert events(seen) == ["dead"] and puck.calls == []
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_05_dead.py -q`. Expected (replayed, see Provenance): `7 failed`. Red: `test_t11_a_dead_node_at_the_due_time`, `test_t12_an_unavailable_switch_is_unreachable`, `test_t27_the_node_back_after_a_power_cut`, `test_t30_the_node_dies_at_the_first_command[raise]`, `test_t30_the_node_dies_at_the_first_command[silent]`, `test_t31_the_hold_ends_while_dead_after_the_limit`, `test_t31_the_node_dies_in_the_probe`.
- [ ] **Step 3: Add R4, R10u, R10f, R11, the watch's `dead` and R6d.**

  Insert after option `R3 the attempt is due`:

```yaml
      - alias: "R4 the node is unreachable when the attempt is due"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'wait' and tid == 'tick' and now_ts >= s.due and not reachable }}"
        sequence:
          - variables:
              new: "{{ dict(s, p='dead', due=0, told=s.told + ([] if 'dead' in s.told else ['dead'])) }}"
              event: "{{ '' if 'dead' in s.told else 'dead' }}"
      - alias: "R10u the hold window ended while the node is unreachable"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'probe' and tid == 'tick' and now_ts >= s.due and not reachable }}"
        sequence:
          - variables:
              event: "{{ 'dead' if ('limit' in s.told and 'dead' not in s.told) else '' }}"
          - variables:
              new: "{{ dict(s, told=s.told + ['dead']) if event == 'dead' else none }}"
```

  Insert after option `R10 the restart held`:

```yaml
      - alias: "R10f the heater is not on at the end of the hold window"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'probe' and tid == 'tick' and now_ts >= s.due and reachable and not fault_on }}"
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='wait', r='notup', c=c_fail, due=now_ts + fail_delay,
                        told=s.told + (['limit'] if limit_now else [])) }}
              event: "{{ 'limit' if limit_now else '' }}"
```

  Insert after option `R8 a trip in the probe`:

```yaml
      - alias: "R11 the node is back"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'dead' and tid in ['tick', 'alive'] and reachable }}"
        sequence:
          - variables:
              new: "{{ dict(s, p='wait', due=now_ts) }}"
```

  Replace `Step 4: off and on, step 5: watch` with this (the whole block, with its change):

```yaml
  - alias: "Step 4: off and on, step 5: watch"
    if:
      - condition: template
        value_template: "{{ r == '' }}"
    then:
      - variables:
          t_off: "{{ now().timestamp() }}"
      - alias: Heater off
        action: switch.turn_off
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - delay:
          seconds: "{{ gap_s }}"
      - alias: Heater on
        action: switch.turn_on
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - alias: "Step 5: watch"
        wait_for_trigger:
          - trigger: state
            entity_id: !input over_current_sensor
            from: "off"
            to: "on"
            id: oc
          - trigger: state
            entity_id: !input overheat_sensor
            from: "off"
            to: "on"
            id: oh
        timeout:
          seconds: "{{ watch_s }}"
        continue_on_timeout: true
      - variables:
          watched: "{{ wait.trigger.id if wait.trigger else '' }}"
      - variables:
          fault_oc: "{{ is_state(oc_id, 'on') }}"
          fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
          fault_on: "{{ fault_oc or fault_oh }}"
          reachable: >-
            {{ states(heater_id) not in ['unavailable', 'unknown']
               and (node_id == '' or not is_state(node_id, 'dead')) }}
          fresh_on: >-
            {{ is_state(heater_id, 'on') and as_timestamp(states[heater_id].last_changed) > t_off }}
          r: >-
            {{ 'trip' if watched in ['oc', 'oh'] or fault_on else
               'dead' if not reachable else
               'notup' if not fresh_on else 'held' }}
```

  Insert after outcome option `R7 …`:

```yaml
      - alias: "R6d the node is unreachable at the end of the watch"
        conditions:
          - condition: template
            value_template: "{{ r == 'dead' }}"
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='dead', r='dead', te=now_ts, due=0,
                        told=s.told + ([] if 'dead' in s.told else ['dead'])) }}
              event: "{{ '' if 'dead' in s.told else 'dead' }}"
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `44 passed`.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_05_dead.py
git commit -m "feat(hot-tub-recovery): reachability and the dead node (W-8 R4, R6d, R10u, R10f, R11; T11, T12, T27, T30, T31)"
```

---

### Task 7: Cancels and hand stops (R5; D20, D21, D42, D49, D50, D55, P1, P2, P6; T15, T16 own `off`, T17, T28 probe, T32, T33, T43, T44, RF1, RF2, A1, B1)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_06_cancel.py`

**Interfaces:**
- Consumes: everything so far.
- Produces: the triggers `rearm_heater` and `rearm_wanted` (`from: "off"`, `to: "on"`), `Read`'s `rearmed`, `Decide: the heater's off` (rule 2), options P1 and R5, P2's two checks, `Step 4: wanted`, the watch's heater-`off` trigger with its grace, and the outcome option R5. The cancel writes `{"p":"idle","r":"cancel","k":…,"k0":…}` (P6) and sets `stop` only if `limit` or `dead` was told.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_06_cancel.py`:

```python
"""Cancels and hand stops: R5 with the two-sided grace (D21, D42, D49, D50), wanted_entity (D20), P1 (D57), P2."""

import json

from homeassistant.core import HomeAssistant

from .conftest import HELPER, IDLE, NOTE, WANTED, episode, events, helper, set_helper, settle, starts, switch_ons, trip
from .fakes import HEATER, NODE, OC, OH, FakePuck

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
    t = int(clock.now())
    await trip(puck)
    await clock.advance(120)
    puck.set(HEATER, "off")
    await clock.advance(4)
    await trip(puck, OH)
    await clock.advance(10)
    state = helper(hass)
    # the same episode (t0, k), not a cancel followed by a new one (review I2)
    assert (state["p"], state["c"], state["t0"], state["k"]) == ("wait", "oh", t, 1)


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


async def test_a1_switching_the_heater_on_after_a_stop_rearms(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery) -> None:
    """Re-review A1, the controller's ruling (a), D57: the reviewer's case, inverted. A stop after the limit, HA's
    over-current copy still on; he switches the heater off and on without the clear. One normal episode runs (D48),
    and a later real trip starts another."""
    await recovery()
    puck.trip_on_switch_on(3)
    await trip(puck)
    await clock.until(lambda: "limit" in helper(hass).get("told", []) and helper(hass)["p"] == "wait", 4000, "limit")
    await set_helper(hass, '{"p":"idle"}')                      # his stop
    await clock.advance(300)
    assert helper(hass) == {"p": "idle"} and hass.states.get(OC).state == "on"   # held; the copy is stale
    attempts = len(starts(puck))
    puck.set(HEATER, "off")
    await clock.advance(5)
    puck.set(HEATER, "on")                                      # he wants it again
    await clock.until(lambda: helper(hass)["p"] == "wait", 200, "a normal episode")
    assert helper(hass)["c"] == "oc" and helper(hass)["told"] == [] and helper(hass)["n"] == 0
    await clock.advance(3700)
    assert len(starts(puck)) == attempts + 1 and helper(hass)["p"] == "idle" and helper(hass)["r"] == "held"
    assert events(seen) == ["limit"]                            # no new message: one attempt held
    await trip(puck)                                            # a later real trip
    assert helper(hass)["p"] == "wait"


async def test_a1_a_restart_does_not_end_a_stop(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    """D57 after A1: an HA restart writes every state afresh (the helper first, the Z-Wave entities later), so
    last_changed cannot tell his on from a restart. Only an off → on ends the stop; a stop while dead stays held."""
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise")
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    await set_helper(hass, '{"p":"idle"}')                      # his stop
    await clock.advance(600)
    calls = len(puck.calls)
    for group in ((HELPER,), (HEATER, OC)):                     # the restart's writes, 20 s apart
        for entity_id in group:
            state = hass.states.get(entity_id)
            hass.states.async_set(entity_id, state.state, state.attributes, force_update=True)
        await clock.advance(20)
    await clock.advance(3 * 3600)
    assert helper(hass) == {"p": "idle"} and events(seen) == ["dead"] and len(puck.calls) == calls


async def test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop(hass: HomeAssistant, puck: FakePuck, seen,
                                                                         clock, recovery) -> None:
    """D57 after re-review B1: at HA's start the registry writes `unavailable` for entities Z-Wave JS has not loaded
    yet. A tick in that window must not end a stop (the faults read unavailable, not off); when the dead node's
    entities come back `on`, nothing runs and `dead` is not sent again."""
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise")
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    await set_helper(hass, '{"p":"idle"}')                      # his stop
    await clock.advance(600)
    calls = len(puck.calls)
    before = {entity_id: hass.states.get(entity_id) for entity_id in (HEATER, OC, NODE)}
    state = hass.states.get(HELPER)
    hass.states.async_set(HELPER, state.state, state.attributes, force_update=True)      # restored first
    for entity_id, old in before.items():
        hass.states.async_set(entity_id, "unavailable", old.attributes)                    # the registry's placeholders
    await clock.advance(61)                                                                # one tick in the window
    assert helper(hass) == {"p": "idle"}
    for entity_id, old in before.items():
        hass.states.async_set(entity_id, old.state, old.attributes)                        # Z-Wave JS loaded, node dead
    await clock.advance(3 * 3600)
    assert helper(hass) == {"p": "idle"} and events(seen) == ["dead"] and len(puck.calls) == calls


async def test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on(hass: HomeAssistant, puck: FakePuck, seen,
                                                                       clock, recovery) -> None:
    """D57 after A1 and B1, a node that goes unavailable: its faults read unavailable, not off, so the stop holds. The
    node comes back with the heater off and the stale fault on: nothing runs until he switches the heater on; then
    one normal episode."""
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("raise", unavailable=True)
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    await set_helper(hass, '{"p":"idle"}')                      # his stop
    await clock.advance(600)
    puck.alive(returning={HEATER: "off", OC: "on"})
    await clock.advance(600)
    calls = len(puck.calls)
    assert helper(hass) == {"p": "idle"} and hass.states.get(OC).state == "on" and events(seen) == ["dead"]
    puck.set(HEATER, "on")
    await clock.until(lambda: helper(hass)["p"] == "wait", 200, "a normal episode")
    await clock.until(lambda: len(puck.calls) > calls, 200, "the attempt")


async def test_a1_with_wanted_only_wanted_switched_on_ends_the_stop(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                     recovery) -> None:
    """D57 after A1, with *Wanted*: the heater's own on does not end the stop; *Wanted* switched on does."""
    await recovery(helper_value='{"p":"idle"}', initial={OC: "on"}, **WANT)
    await clock.advance(600)
    puck.set(HEATER, "off")
    await clock.advance(5)
    puck.set(HEATER, "on")
    await clock.advance(600)
    assert helper(hass) == {"p": "idle"} and puck.calls == []
    await wanted(hass, "off")
    await clock.advance(120)
    await wanted(hass, "on")
    await clock.until(lambda: helper(hass)["p"] == "wait", 200, "a normal episode")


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

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_06_cancel.py -q`. Expected (replayed, see Provenance): `12 failed, 8 passed`. Red: `test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on`, `test_a1_switching_the_heater_on_after_a_stop_rearms`, `test_a1_with_wanted_only_wanted_switched_on_ends_the_stop`, `test_rf1_a_hand_stop_while_dead_holds`, `test_rf2_a_hand_stop_during_an_attempt_wins`, `test_t15_a_manual_off_after_the_limit_sends_stop`, `test_t15_a_manual_off_in_wait_cancels_silently`, `test_t17_wanted_off_during_steps_1_to_3_blocks_the_switch_on`, `test_t17_wanted_off_in_wait_cancels`, `test_t32_a_manual_off_in_the_watch_cancels`, `test_t33_wanted_off_in_probe_and_in_dead_cancels`, `test_t33_wanted_off_in_the_watch_cancels_at_the_next_tick`. T16, T28, T43 and T44 pass already, since nothing cancels yet. Task 11's mutations M26, M43, M60 and M59 are their real proof. `test_a1_a_restart_does_not_end_a_stop` and `test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop` pass already, since nothing ends a stop yet; mutations A1r and B1 are their real proof.
- [ ] **Step 3: Add the `rearm` triggers, `rearmed`, rule 2, P1, R5, P2's checks, step 4's `wanted` check and the watch's `off`.**

  Insert after the `unwanted` trigger:

```yaml
  - trigger: state
    entity_id: !input heater_switch
    from: "off"
    to: "on"
    id: rearm_heater
  - trigger: state
    entity_id: !input wanted_entity
    from: "off"
    to: "on"
    id: rearm_wanted
```

  Insert after `Read`'s `unwanted:` variable:

```yaml
      rearmed: "{{ tid == ('rearm_wanted' if wanted_set else 'rearm_heater') }}"
```

  Insert after `Read`'s `own_off:` … `go:`:

```yaml
  # ---- rule 2 (D49): the heater's off in wait, probe or dead is a trip if a fault turns on within the grace ----
  - alias: "Decide: the heater's off"
    if:
      - condition: template
        value_template: "{{ usable and tid == 'off' and s.p in ['wait', 'probe', 'dead'] and not own_off }}"
    then:
      - wait_for_trigger:
          - trigger: state
            entity_id: !input over_current_sensor
            from: "off"
            to: "on"
            id: oc
          - trigger: state
            entity_id: !input overheat_sensor
            from: "off"
            to: "on"
            id: oh
        timeout:
          seconds: "{{ trip_grace }}"
        continue_on_timeout: true
      - variables:
          now_ts: "{{ now().timestamp() | int }}"
          fault_oc: "{{ is_state(oc_id, 'on') }}"
          fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
          fault_on: "{{ fault_oc or fault_oh }}"
          cause_now: "{{ 'oh' if fault_oh else 'oc' }}"
          tid: "{{ wait.trigger.id if wait.trigger else 'cancel' }}"
```

  Insert after option `R13 unusable helper`:

```yaml
      - alias: "P1 a bare idle whose faults read off, or switched on since, becomes a normal idle"
        conditions:
          - condition: template
            value_template: "{{ bare and ((tid == 'tick' and is_state(oc_id, 'off') and (oh_id == '' or is_state(oh_id, 'off'))) or rearmed) }}"
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'k': s.k, 'k0': s.k0} }}"
      - alias: "R5 cancel"
        conditions:
          - condition: template
            value_template: "{{ tid == 'cancel' or (unwanted and s.p in ['wait', 'probe', 'dead']) }}"
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'r': 'cancel', 'k': s.k, 'k0': s.k0} }}"
              event: "{{ 'stop' if ('limit' in s.told or 'dead' in s.told) else '' }}"
```

  Replace `Step 4: off and on, step 5: watch` with this, which also adds the first `P2: a hand edit wins`, `Step 4: wanted`, the second `P2: a hand edit wins` in file order:

```yaml
  - alias: "P2: a hand edit wins"
    if:
      - condition: template
        value_template: "{{ states(helper_id) != try_obj | to_json }}"
    then:
      - stop: "the helper was changed during the attempt"
  - alias: "Step 4: wanted"
    if:
      - condition: template
        value_template: "{{ r == '' and wanted_set and is_state(wanted_id, 'off') }}"
    then:
      - variables:
          r: cancel
  - alias: "Step 4: off and on, step 5: watch"
    if:
      - condition: template
        value_template: "{{ r == '' }}"
    then:
      - variables:
          t_off: "{{ now().timestamp() }}"
      - alias: Heater off
        action: switch.turn_off
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - delay:
          seconds: "{{ gap_s }}"
      - alias: Heater on
        action: switch.turn_on
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
      - alias: "Step 5: watch"
        wait_for_trigger:
          - trigger: state
            entity_id: !input over_current_sensor
            from: "off"
            to: "on"
            id: oc
          - trigger: state
            entity_id: !input overheat_sensor
            from: "off"
            to: "on"
            id: oh
          - trigger: state
            entity_id: !input heater_switch
            from: "on"
            to: "off"
            id: "off"
        timeout:
          seconds: "{{ watch_s }}"
        continue_on_timeout: true
      - variables:
          watched: "{{ wait.trigger.id if wait.trigger else '' }}"
      - if:
          - condition: template
            value_template: "{{ watched == 'off' }}"
        then:
          - wait_for_trigger:
              - trigger: state
                entity_id: !input over_current_sensor
                from: "off"
                to: "on"
                id: oc
              - trigger: state
                entity_id: !input overheat_sensor
                from: "off"
                to: "on"
                id: oh
            timeout:
              seconds: "{{ trip_grace }}"
            continue_on_timeout: true
          - variables:
              watched: "{{ wait.trigger.id if wait.trigger else 'off' }}"
      - variables:
          fault_oc: "{{ is_state(oc_id, 'on') }}"
          fault_oh: "{{ oh_id != '' and is_state(oh_id, 'on') }}"
          fault_on: "{{ fault_oc or fault_oh }}"
          reachable: >-
            {{ states(heater_id) not in ['unavailable', 'unknown']
               and (node_id == '' or not is_state(node_id, 'dead')) }}
          fresh_on: >-
            {{ is_state(heater_id, 'on') and as_timestamp(states[heater_id].last_changed) > t_off }}
          r: >-
            {{ 'trip' if watched in ['oc', 'oh'] or fault_on else
               'cancel' if watched == 'off' else
               'dead' if not reachable else
               'notup' if not fresh_on else 'held' }}
  - alias: "P2: a hand edit wins"
    if:
      - condition: template
        value_template: "{{ states(helper_id) != try_obj | to_json }}"
    then:
      - stop: "the helper was changed during the attempt"
```

  Insert after outcome option `R7 …`:

```yaml
      - alias: "R5 cancel"
        conditions:
          - condition: template
            value_template: "{{ r == 'cancel' }}"
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'r': 'cancel', 'k': s.k, 'k0': s.k0} }}"
              event: "{{ 'stop' if ('limit' in s.told or 'dead' in s.told) else '' }}"
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `64 passed`.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_06_cancel.py
git commit -m "feat(hot-tub-recovery): cancels, wanted_entity, the hand stop holds until he switches on (W-8 R5, D42, D49, D50, D57, P1, P2; T15–T17, T28, T32, T33, T43, T44, RF1, RF2, A1, B1)"
```

---

### Task 8: Messages (D23, D24, D43, D53, D54, P8; T6, T7, T38, T39, T40, T41, T42, P8)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml`
- Test: `tests/hot_tub/test_07_messages.py`

**Interfaces:**
- Consumes: `Tell` (Task 5) and the R1 counter (Task 3).
- Produces: R10's `recovered` event (when `limit` or `dead` was told; `Tell` dismisses for it) and R1's `repeat` event at `k_new == [limit, 2] | max` (P8; no persistent notification).

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_07_messages.py`:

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


async def test_p8_a_limit_of_one_repeats_at_the_second_fault(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery) -> None:
    """P8 (review I4): repeat needs at least 2 faults, so attempt_limit 1 never says "1 faults … keeps tripping"."""
    await recovery(attempt_limit=1)
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == [] and helper(hass)["k"] == 1
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == ["repeat"] and helper(hass)["k"] == 2
    assert seen.notify[0].data["message"] == "Hot tub heater: 2 faults in the last 24 h. Something keeps tripping it."
    await trip(puck)
    await held_idle(hass, clock)
    assert events(seen) == ["repeat"]
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_07_messages.py -q`. Expected (replayed, see Provenance): `8 failed, 2 passed`. Red: `test_p8_a_limit_of_one_repeats_at_the_second_fault`, `test_t38_a_failing_notify_changes_nothing_else[test.missing]`, `test_t38_a_failing_notify_changes_nothing_else[test.raising]`, `test_t39_recovered_after_only_dead`, `test_t40_created_at_dead_and_dismissed_at_recovered`, `test_t41_message_variables`, `test_t42_repeat_trips`, `test_t6_recovered_after_the_limit`. The rest already hold (Tasks 5–7).
- [ ] **Step 3: Add `recovered` and `repeat`.**

  Replace option `R1 an episode starts` with this (the whole block, with its change):

```yaml
      - alias: "R1 an episode starts"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'idle' and ((tid in ['oc', 'oh'] and wanted_trig)
                 or (tid == 'tick' and not bare and fault_on and wanted_tick)) }}
        sequence:
          - variables:
              k_new: "{{ 1 if now_ts - s.k0 >= repeat_window else s.k + 1 }}"
              k0_new: "{{ now_ts if now_ts - s.k0 >= repeat_window else s.k0 }}"
              c_new: "{{ 'oh' if (tid == 'oh' or cause_now == 'oh') else 'oc' }}"
          - variables:
              new: >-
                {{ {'p': 'wait', 'n': 0, 'due': now_ts + (cool_oh_s if c_new == 'oh' else cool_oc_s), 'c': c_new,
                    't0': now_ts, 'tt': now_ts, 'st': 0, 'te': 0, 'r': '', 'told': [], 'k': k_new, 'k0': k0_new} }}
              event: "{{ 'repeat' if k_new == [limit, 2] | max else '' }}"
```

  Replace option `R10 the restart held` with this (the whole block, with its change):

```yaml
      - alias: "R10 the restart held"
        conditions:
          - condition: template
            value_template: >-
              {{ s.p == 'probe' and tid == 'tick' and now_ts >= s.due and reachable and not fault_on
                 and is_state(heater_id, 'on') }}
        sequence:
          - variables:
              new: "{{ {'p': 'idle', 'r': 'held', 'k': s.k, 'k0': s.k0} }}"
              event: "{{ 'recovered' if ('limit' in s.told or 'dead' in s.told) else '' }}"
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `74 passed`.
- [ ] **Step 5: Commit.**

```bash
git add automation/hot_tub_heater_recovery.yaml tests/hot_tub/test_07_messages.py
git commit -m "feat(hot-tub-recovery): recovered and repeat messages (W-8 D23, D53, D54, P8; T6, T7, T38–T42)"
```

---

### Task 9: Restart, reload and one run at a time (R12; D1, D13, D17; T13, T14, T24)

**Files:**
- Modify: `automation/hot_tub_heater_recovery.yaml` (R12)
- Test: `tests/hot_tub/test_08_restart.py`

**Interfaces:**
- Consumes: `load_restore_state(hass, hass_storage, *states)` from `tests/template_helpers.py` (W-10, `4c4833b`) and `reload_automation` from Task 1.
- Produces: option R12: the `try` object past its stale guard becomes `wait` with `r` = `stale`, `te` = now, the R9 schedule for `n` = `s.n`, and `limit` if `limit_now`.

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_08_restart.py`:

```python
"""Restart, reload and one run at a time (§5.5; D1, D13, D17)."""

import json

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from ..template_helpers import load_restore_state
from .conftest import AUTOMATION, HELPER, episode, events, helper, reload_automation, set_helper, starts, switch_ons, trip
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


async def test_t14_a_stale_third_attempt_sends_the_limit(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                       recovery) -> None:
    """R12 counts the cut-off attempt as failure n, with R9's limit (review m3)."""
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(p="try", n=3, due=now + 60, st=now - 228, r=""))
    await clock.advance(91)                                     # the tick at due (now + 90)
    state = helper(hass)
    assert (state["p"], state["r"], state["n"], state["told"]) == ("wait", "stale", 3, ["limit"])
    assert state["due"] == state["te"] + 3600 and events(seen) == ["limit"]
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_08_restart.py -q`. Expected (replayed, see Provenance): `2 failed, 2 passed`. Red: `test_t14_a_reload_in_try_counts_as_stale`, `test_t14_a_stale_third_attempt_sends_the_limit`. T13 and T24 pass already; M21 and M35 are their proof in Task 11.
- [ ] **Step 3: Add R12.**

  Insert after option `R11 the node is back`:

```yaml
      - alias: "R12 the attempt was cut off"
        conditions:
          - condition: template
            value_template: "{{ s.p == 'try' and tid == 'tick' and now_ts >= s.due }}"
        sequence:
          - variables:
              new: >-
                {{ dict(s, p='wait', r='stale', te=now_ts, c=c_fail, due=now_ts + fail_delay,
                        told=s.told + (['limit'] if limit_now else [])) }}
              event: "{{ 'limit' if limit_now else '' }}"
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `78 passed`.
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

- [ ] **Step 1: Write the failing tests** in `tests/hot_tub/test_09_docs.py`:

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
    assert "is switched on again" in text and "one normal attempt runs" in text     # D57 after re-review A1
    assert "switch it off and on again once it is back" in text                     # the residual (re-review b2)


def test_readme_lists_every_input() -> None:
    _, inputs = blueprint()
    text = section()
    assert [name for name, spec in inputs.items() if spec["name"] not in text] == []


def test_the_description_names_the_spec() -> None:
    document, _ = blueprint()
    assert "docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md" in document["blueprint"]["description"]
```

- [ ] **Step 2: Run them.** `uv run pytest tests/hot_tub/test_09_docs.py -q`. Expected (replayed, see Provenance): `4 failed`. Red: `test_readme_has_the_import_badge_and_the_helper_rule`, `test_readme_lists_every_input`, `test_readme_says_how_to_stop_an_episode`, `test_the_description_names_the_spec`. The README tests fail with `IndexError` (no section).
- [ ] **Step 3: Write the section and the description.** Insert before `## Development` in `README.md`:

```markdown
## Hot tub heater recovery (`automation/hot_tub_heater_recovery.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fhot_tub_heater_recovery.yaml)

Brings a heater back after its Z-Wave relay trips on over-current or overheat (built for a Shelly Wave 1PM Mini).
Home Assistant 2026.10 or newer.

- **The manual sequence, by itself.** After a cool-off (60 s for over-current, 10 min for overheat), it reboots the
  device, presses its "Idle … status" buttons, waits 35 s to see whether the device reports the fault again, then
  switches the heater off and on and watches it for 60 s.
- **Back-off.** One quick retry after a minute, then every 10 minutes. After 3 failed restarts it sends one message
  and keeps trying every 60 minutes until a restart holds for an hour. Then it sends one more message.
- **Never on by itself.** It recovers only a heater that was on when it tripped. Switching the heater off ends the
  episode, with two exceptions: without *Wanted*, an off in the first ~45 s of an attempt is followed by the
  attempt's own off and on; and a device that does not answer cannot report the off. See "Stopping an episode".
- **A dead Z-Wave node** gets no commands. You get one message, and recovery resumes when the node answers again.
- **Restart-proof.** The episode lives in a helper, so an HA restart or an automation reload picks it up again.

### Before you create the automation

Create a **Text** helper (Settings → Devices & services → Helpers) with **max length 255**, mode text and
no initial value. One helper per heater. If the helper is shorter, the automation does nothing and shows a
notification saying so.

### Stopping an episode

Set the helper to `{"p":"idle"}` (Developer tools → States, or the helper's dialog). That ends the episode, even
while the device does not answer. Turning the automation off only pauses it: the next attempt can switch the heater
on when you turn the automation on again. If *Wanted* is set, turning it off also ends the episode. A stop lasts
until the heater (or *Wanted*, if set) is switched on again, or until the fault sensors read off. Then recovery is
armed again: if HA still shows a fault when you switch the heater on, one normal attempt runs (reboot, clear, off and
on). If you switch the heater on while Home Assistant is down or the automation is off,
switch it off and on again once it is back.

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
| Attempt limit | 3 | the message after this many failures; also this many episodes in 24 h (at least 2) send one "keeps tripping" message |
| Slow retry | 60 min | after the limit |
| Messages | none | actions run for each message, with `recovery_event`, `recovery_title`, `recovery_message`, `attempts`, `cause` and `heater` |

Every attempt's outcome is kept in the helper's history (`r`: `held`, `trip`, `fault`, `notup`, `dead`, `stale`,
`cancel`).

Design and decisions: `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md`.
```

  In `## Development`, after `uv run python scripts/mutation_check_templates.py`, add the line
  `uv run python scripts/mutation_check_hot_tub.py` (Task 11 creates it). In the blueprint's `description:`, after
  the paragraph that ends `set the helper to {"p":"idle"}.`, add:

```yaml
    Design and decisions: docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md
    in github.com/jmgiaever/home-assistant-blueprints.
```

- [ ] **Step 4: Run them.** `uv run pytest tests/hot_tub -q`. Expected (replayed): `82 passed`.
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
- Consumes from `scripts/mutation_check.py`: `run_tests(repo_copy, killers) -> (rc, output)`,
  `judge(name, killers, rc, output) -> (verdict, kill)` and `baseline(copy, killers, what) -> bool`. Only a FAILED
  named test is a kill.
- Produces, in `scripts/mutation_check_hot_tub.py`: `MUTATIONS` (74 rows: M1–M64, M66, M67, M68, P1, P2, P8, A1, A1w, A1r, B1),
  `pairs_of`, `mutate`, `problems_in_list(text) -> list[str]` (an anchor not found; a mutant equal to the
  blueprint) and `main()` with `--only NAME` (repeatable).

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_32_mutation_check.py`:

```python
# ---- the hot tub recovery battery (W-8, spec §8, D56; plan calls P1, P2, P8; plan review m3; re-review A1, B1) ----
_hot_spec = importlib.util.spec_from_file_location("mutation_check_hot_tub",
                                                   REPO / "scripts" / "mutation_check_hot_tub.py")
hot = importlib.util.module_from_spec(_hot_spec)
_hot_spec.loader.exec_module(hot)

HOT_IDS = {f"M{i}" for i in range(1, 65)} | {"M66", "M67", "M68", "P1", "P2", "P8", "A1", "A1w", "A1r", "B1"}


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

- [ ] **Step 2: Run them.** `uv run pytest tests/test_32_mutation_check.py -q`. Expected: the module fails to import
  (`FileNotFoundError`: there is no `scripts/mutation_check_hot_tub.py`).
- [ ] **Step 3: Write the runner.** Every anchor is the exact text of the blueprint as Tasks 1–10 leave it. An
  anchor that occurs twice (the `Write`/`Tell` copies, the fault reads, `reachable`, the schedule templates) is
  replaced in both places, on purpose.

```python
#!/usr/bin/env python3
"""Mutation check for automation/hot_tub_heater_recovery.yaml (W-8 spec §8, D56; plan calls P1, P2, P8; review m3, A1, B1).

Each mutation is (name, anchor, replacement, killers). The name starts with its id (M1…M68, P1, P2, P8, A1, A1w, A1r, B1). anchor and
replacement are strings, or tuples of the same length applied at once. Every occurrence of an anchor is replaced: the
Write and Tell blocks, the fault reads and the schedule templates appear twice, and a mutation must reach both. Only
the named killers run, and only a FAILED named test is a kill (scripts/mutation_check.judge). The named killers must
first be green on the real blueprint.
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
HARNESS, HELPER, START, ATTEMPT, SCHEDULE = (T + "test_00_harness.py::", T + "test_01_helper.py::",
                                             T + "test_02_start.py::", T + "test_03_attempt.py::",
                                             T + "test_04_schedule.py::")
DEAD, CANCEL, MESSAGES, RESTART = (T + "test_05_dead.py::", T + "test_06_cancel.py::", T + "test_07_messages.py::",
                                   T + "test_08_restart.py::")

STEP_1 = '''  - alias: "Step 1: reboot"
    if:
      - condition: template
        value_template: "{{ reboot_id != '' }}"
    then:
      - action: switch.turn_off
        target:
          entity_id: "{{ reboot_id }}"
        continue_on_error: true
      - action: switch.turn_on
        target:
          entity_id: "{{ reboot_id }}"
        continue_on_error: true
      - delay:
          seconds: "{{ settle_s }}"
'''
STEP_2 = '''  - alias: "Step 2: clear"
    if:
      - condition: template
        value_template: "{{ clear_ids | length > 0 }}"
    then:
      - action: button.press
        target:
          entity_id: "{{ clear_ids }}"
        continue_on_error: true
'''
HEATER_OFF = '''      - alias: Heater off
        action: switch.turn_off
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
'''
HEATER_ON = '''      - alias: Heater on
        action: switch.turn_on
        target:
          entity_id: "{{ heater_id }}"
        continue_on_error: true
'''
REBOOT_OFF = '''      - action: switch.turn_off
        target:
          entity_id: "{{ reboot_id }}"
        continue_on_error: true
'''
NOTIFY = '''      - sequence: !input notify_actions
        continue_on_error: true
'''
NOTE_CHOICE = '''      - choose:
          - conditions:
              - condition: template
                value_template: "{{ event in ['limit', 'dead'] }}"
            sequence:
              - action: persistent_notification.create
                data:
                  notification_id: "{{ note_id }}"
                  title: "{{ recovery_title }}"
                  message: "{{ recovery_message }}"
          - conditions:
              - condition: template
                value_template: "{{ event in ['recovered', 'stop'] }}"
            sequence:
              - action: persistent_notification.dismiss
                data:
                  notification_id: "{{ note_id }}"
'''
RECOVERED = "'recovered' if ('limit' in s.told or 'dead' in s.told) else ''"
LIMIT_NOW = "\"{{ n_fail >= limit and 'limit' not in s.told }}\""
R10_TAIL = '''now_ts >= s.due and reachable and not fault_on
                 and is_state(heater_id, 'on') }}'''
UNWANTED = "(unwanted and s.p in ['wait', 'probe', 'dead'])"
USABLE = '''{{ parsed is mapping and parsed.get('p') in ['idle', 'wait', 'try', 'probe', 'dead']
           and (parsed.get('p') in ['idle', 'dead'] or parsed.get('due') is number) }}'''
R12_TELL = '''{{ dict(s, p='wait', r='stale', te=now_ts, c=c_fail, due=now_ts + fail_delay,
                        told=s.told + (['limit'] if limit_now else [])) }}
              event: "{{ 'limit' if limit_now else '' }}"'''

MUTATIONS: list[tuple[str, Anchor, Anchor, tuple[str, ...]]] = [
    ("M1 the reboot step never runs",
     "value_template: \"{{ reboot_id != '' }}\"", "value_template: \"{{ false }}\"",
     (ATTEMPT + "test_t1_happy_path_over_current",)),
    ("M2 the clear runs before the reboot",
     (STEP_1, STEP_2), (STEP_2, STEP_1),
     (ATTEMPT + "test_t1_happy_path_over_current",)),
    ("M3 R1 has no cool-off",
     "'due': now_ts + (cool_oh_s if c_new == 'oh' else cool_oc_s)", "'due': now_ts",
     (ATTEMPT + "test_t1_happy_path_over_current",)),
    ("M4 the heater is only switched on (no off)",
     HEATER_OFF, "",
     (ATTEMPT + "test_t1_happy_path_over_current",)),
    ("M5 R1's trigger path ignores wanted",
     "(tid in ['oc', 'oh'] and wanted_trig)", "(tid in ['oc', 'oh'] and true)",
     (START + "test_t2_a_heater_off_at_the_trip_is_never_switched",)),
    ("M6 the first failure uses backoff",
     "(quick_s if n_fail == 1 else backoff_s)", "(backoff_s if n_fail == 1 else backoff_s)",
     (SCHEDULE + "test_t3_one_retrip_retries_after_quick_retry",)),
    ("M7 every failure uses quick_retry",
     "(quick_s if n_fail == 1 else backoff_s)", "(quick_s if n_fail == 1 else quick_s)",
     (SCHEDULE + "test_t4_two_failures_back_off_10_min",)),
    ("M8 the limit message at every failure from the limit on",
     LIMIT_NOW, "\"{{ n_fail >= limit }}\"",
     (SCHEDULE + "test_t5_one_limit_message_then_hourly",)),
    ("M9 the limit is off by one",
     ("slow_s if n_fail >= limit", LIMIT_NOW),
     ("slow_s if n_fail > limit", "\"{{ n_fail > limit and 'limit' not in s.told }}\""),
     (SCHEDULE + "test_t5_one_limit_message_then_hourly",)),
    ("M10 slow_retry is not applied",
     "slow_s if n_fail >= limit", "backoff_s if n_fail >= limit",
     (SCHEDULE + "test_t5_one_limit_message_then_hourly",)),
    ("M11 no recovered message",
     RECOVERED, "''",
     (MESSAGES + "test_t6_recovered_after_the_limit",)),
    ("M12 the recovered message at the watch end instead of after the probe",
     ("due=s.st + hold_s) }}\"\n              event: \"\"", RECOVERED),
     ("due=s.st + hold_s) }}\"\n              event: \"{{ " + RECOVERED + " }}\"", "''"),
     (MESSAGES + "test_t6_recovered_after_the_limit",)),
    ("M13 the recovered message without a prior limit or dead",
     RECOVERED, "'recovered'",
     (MESSAGES + "test_t7_a_silent_recovery",)),
    ("M14 an overheat uses the over-current cool-off",
     "(cool_oh_s if c_new == 'oh' else cool_oc_s)", "(cool_oc_s if c_new == 'oh' else cool_oc_s)",
     (ATTEMPT + "test_t8_an_overheat_waits_10_min",)),
    ("M15 no step-3 fault check",
     "r: \"{{ 'fault' if fault_on else '' }}\"", "r: \"{{ '' }}\"",
     (ATTEMPT + "test_t9_a_fault_still_on_after_the_reboot_blocks_the_switch_on",)),
    ("M16 success at the watch end (no probe)",
     "new: \"{{ dict(s, p='probe', r='held', te=now_ts, due=s.st + hold_s) }}\"",
     "new: \"{{ {'p': 'idle', 'r': 'held', 'k': s.k, 'k0': s.k0} }}\"",
     (SCHEDULE + "test_t10_a_trip_in_the_probe_is_a_failure",)),
    ("M17 the attempt runs while the node is unreachable",
     "now_ts >= s.due and reachable\n                 and (not wanted_set or wanted_tick)",
     "now_ts >= s.due\n                 and (not wanted_set or wanted_tick)",
     (DEAD + "test_t11_a_dead_node_at_the_due_time",)),
    ("M18 the dead message at every tick",
     ("\"{{ s.p == 'wait' and tid == 'tick' and now_ts >= s.due and not reachable }}\"",
      "event: \"{{ '' if 'dead' in s.told else 'dead' }}\""),
     ("\"{{ s.p in ['wait', 'dead'] and tid == 'tick' and now_ts >= s.due and not reachable }}\"",
      "event: \"{{ 'dead' }}\""),
     (DEAD + "test_t11_a_dead_node_at_the_due_time",)),
    ("M19 R11 resets n",
     "new: \"{{ dict(s, p='wait', due=now_ts) }}\"", "new: \"{{ dict(s, p='wait', due=now_ts, n=0) }}\"",
     (DEAD + "test_t11_a_dead_node_at_the_due_time",)),
    ("M20 reachability ignores an unavailable switch",
     "states(heater_id) not in ['unavailable', 'unknown']", "true",
     (DEAD + "test_t12_an_unavailable_switch_is_unreachable",)),
    ("M21 a start trigger resets the episode",
     ("  - trigger: time_pattern\n", "{{ parsed is mapping and parsed.get('p') in"),
     ("  - trigger: homeassistant\n    event: start\n    id: start\n  - trigger: time_pattern\n",
      "{{ trigger.id != 'start' and parsed is mapping and parsed.get('p') in"),
     (RESTART + "test_t13_a_restart_in_wait_resumes",)),
    ("M22 R12 removed (stuck in try)",
     "\"{{ s.p == 'try' and tid == 'tick' and now_ts >= s.due }}\"", "\"{{ false }}\"",
     (RESTART + "test_t14_a_reload_in_try_counts_as_stale",)),
    ("M23 rule 2's cancel does nothing",
     "tid == 'cancel' or (unwanted", "false or (unwanted",
     (CANCEL + "test_t15_a_manual_off_in_wait_cancels_silently",)),
    ("M24 the stop message although nothing was told",
     "'stop' if ('limit' in s.told or 'dead' in s.told) else ''", "'stop'",
     (CANCEL + "test_t15_a_manual_off_in_wait_cancels_silently",)),
    ("M25 no trip grace on R1's trigger path",
     "(is_state(heater_id, 'on') or (is_state(heater_id, 'off')\n"
     "            and now_ts - as_timestamp(states[heater_id].last_changed) <= trip_grace))",
     "is_state(heater_id, 'on')",
     (START + "test_t16_an_off_2_s_before_the_trip_still_starts_the_episode",)),
    ("M26 no own-off grace in rule 2",
     "own_off: \"{{ now_ts - s.tt <= trip_grace or now_ts - s.te <= trip_grace }}\"", "own_off: \"{{ false }}\"",
     (CANCEL + "test_t16_the_devices_off_3_s_after_the_trip_does_not_cancel",)),
    ("M27 wanted_entity is ignored",
     "wanted_set: \"{{ wanted_id != '' }}\"", "wanted_set: \"{{ false }}\"",
     (CANCEL + "test_t17_wanted_off_means_no_episode",)),
    ("M28 step 4 does not re-check wanted",
     "value_template: \"{{ r == '' and wanted_set and is_state(wanted_id, 'off') }}\"",
     "value_template: \"{{ false }}\"",
     (CANCEL + "test_t17_wanted_off_during_steps_1_to_3_blocks_the_switch_on",)),
    ("M29 the tick does not start episodes",
     "or (tid == 'tick' and not bare and fault_on and wanted_tick))", "or false)",
     (START + "test_t18_a_missed_trip_starts_on_the_tick",)),
    ("M30 no fallback for an unusable helper",
     "{% set d = parsed if usable else {'p': 'idle'} %}", "{% set d = parsed %}",
     (HELPER + "test_t19_an_unusable_helper_is_idle_with_one_warning",)),
    ("M31 the heater's turn_on without continue_on_error",
     HEATER_ON, HEATER_ON.replace("        continue_on_error: true\n", ""),
     (ATTEMPT + "test_t20_a_raising_turn_on_is_notup",)),
    ("M32 the reboot is only a turn_on",
     REBOOT_OFF, "",
     (ATTEMPT + "test_t21_a_reboot_switch_already_on_is_written_off_then_on",)),
    ("M33 an empty overheat input is not normalised",
     "oh_id: \"{{ oh_in if oh_in is string else '' }}\"", "oh_id: \"{{ oh_in }}\"",
     (HARNESS + "test_t22_loads_without_optional_inputs",)),
    ("M34 R9 ignores the cause",
     "if c_fail == 'oh' else base", "if false else base",
     (SCHEDULE + "test_t23_an_overheat_failure_waits_10_min",)),
    ("M35 mode queued",
     "mode: single\n", "mode: queued\n",
     (RESTART + "test_t24_one_run_at_a_time",)),
    ("M36 over-current wins",
     "cause_now: \"{{ 'oh' if fault_oh else 'oc' }}\"", "cause_now: \"{{ 'oc' if fault_oc else 'oh' }}\"",
     (START + "test_t25_overheat_wins_when_both_read_on",)),
    ("M37 a default changed (watch 60 → 30)",
     "          name: Watch\n          default: 60\n", "          name: Watch\n          default: 30\n",
     (HARNESS + "test_t26_defaults_are_his_numbers",)),
    ("M38 a short hold window (60 → 5 min)",
     "          name: Hold window\n          default: 60\n", "          name: Hold window\n          default: 5\n",
     (SCHEDULE + "test_t10b_a_recover_trip_cycle_reaches_the_limit",)),
    ("M39 success judged by the fault sensors only",
     "{{ is_state(heater_id, 'on') and as_timestamp(states[heater_id].last_changed) > t_off }}", "{{ true }}",
     (ATTEMPT + "test_t20_a_raising_turn_on_is_notup",)),
    ("M40 the heater trigger without from: on",
     "    entity_id: !input heater_switch\n    from: \"on\"\n    to: \"off\"\n",
     "    entity_id: !input heater_switch\n    to: \"off\"\n",
     (DEAD + "test_t27_the_node_back_after_a_power_cut",)),
    ("M41 the over-current trigger without from: off",
     "  - trigger: state\n    entity_id: !input over_current_sensor\n    from: \"off\"\n",
     "  - trigger: state\n    entity_id: !input over_current_sensor\n",
     (DEAD + "test_t27_the_node_back_after_a_power_cut",)),
    ("M42 R5b missing",
     "\"{{ tid in ['oc', 'oh'] and s.p in ['wait', 'dead'] }}\"", "\"{{ false }}\"",
     (START + "test_t28_trips_during_wait",)),
    ("M43 the own-off grace measured from t0",
     "now_ts - s.tt <= trip_grace", "now_ts - s.t0 <= trip_grace",
     (CANCEL + "test_t28_the_devices_off_after_a_trip_in_the_probe_does_not_cancel",)),
    ("M44 R10 without the fault check",
     R10_TAIL, R10_TAIL.replace(" and not fault_on", ""),
     (SCHEDULE + "test_t29_a_fault_back_at_the_end_of_the_hold_is_a_failure",)),
    ("M45 the watch's time-out judged on the switch state alone",
     "'dead' if not reachable else\n               'notup' if not fresh_on else 'held' }}",
     "'held' if is_state(heater_id, 'on') else 'notup' }}",
     (DEAD + "test_t30_the_node_dies_at_the_first_command",)),
    ("M46 R10 without the reachability and switch checks",
     R10_TAIL, "now_ts >= s.due and not fault_on }}",
     (DEAD + "test_t31_the_node_dies_in_the_probe",)),
    ("M47 the watch ignores the switch",
     "          - trigger: state\n            entity_id: !input heater_switch\n            from: \"on\"\n"
     "            to: \"off\"\n            id: \"off\"\n", "",
     (CANCEL + "test_t32_a_manual_off_in_the_watch_cancels",)),
    ("M48 R5 by the unwanted trigger only",
     UNWANTED, "(tid == 'unwanted' and s.p in ['wait', 'probe', 'dead'])",
     (CANCEL + "test_t33_wanted_off_in_the_watch_cancels_at_the_next_tick",)),
    ("M49 the trip grace on the tick path",
     "fault_on and wanted_tick))", "fault_on and wanted_trig))",
     (START + "test_t34_no_grace_on_the_tick_path",)),
    ("M50 the helper guard removed",
     "{{ not (states(helper_id) != 'unavailable' and (state_attr(helper_id, 'max') | int(0)) >= 255) }}",
     "{{ false }}",
     (HELPER + "test_t35_a_short_helper_touches_nothing", HELPER + "test_t36_a_missing_helper_touches_nothing")),
    ("M51 notify_actions before the helper write",
     ("  - alias: Write\n", NOTIFY),
     ("  - if:\n      - condition: template\n        value_template: \"{{ event != '' }}\"\n    then:\n"
      "      - sequence: !input notify_actions\n        continue_on_error: true\n  - alias: Write\n", ""),
     (MESSAGES + "test_t38_a_failing_notify_changes_nothing_else",)),
    ("M52 the guard logs a warning at every run",
     "      - stop: \"the helper is missing or shorter than 255\"\n",
     "      - action: system_log.write\n        data:\n          level: warning\n          message: no helper\n"
     "      - stop: \"the helper is missing or shorter than 255\"\n",
     (HELPER + "test_t36_a_missing_helper_touches_nothing",)),
    ("M53 the latch check 2 s after the clear",
     "latch_check: 35\n", "latch_check: 2\n",
     (ATTEMPT + "test_t37_the_latch_check_waits_for_the_devices_repeat",)),
    ("M54 wanted off cancels only from wait",
     UNWANTED, "(unwanted and s.p in ['wait'])",
     (CANCEL + "test_t33_wanted_off_in_probe_and_in_dead_cancels",)),
    ("M55 recovered requires limit",
     RECOVERED, "'recovered' if 'limit' in s.told else ''",
     (MESSAGES + "test_t39_recovered_after_only_dead",)),
    ("M56 the persistent notification is never created",
     "\"{{ event in ['limit', 'dead'] }}\"", "\"{{ false }}\"",
     (MESSAGES + "test_t40_created_at_the_limit_and_dismissed_at_stop",)),
    ("M57 no repeat counter",
     "k_new: \"{{ 1 if now_ts - s.k0 >= repeat_window else s.k + 1 }}\"", "k_new: \"{{ 1 }}\"",
     (MESSAGES + "test_t42_repeat_trips",)),
    ("M58 attempts is n - 1",
     "attempts: \"{{ (new if 'n' in new else s).n }}\"", "attempts: \"{{ (new if 'n' in new else s).n - 1 }}\"",
     (MESSAGES + "test_t41_message_variables",)),
    ("M59 no te grace",
     " or now_ts - s.te <= trip_grace", "",
     (CANCEL + "test_t44_the_reboots_late_off_does_not_cancel",)),
    ("M60 rule 2 cancels without waiting for a fault",
     "        timeout:\n          seconds: \"{{ trip_grace }}\"\n", "        timeout:\n          seconds: 0\n",
     (CANCEL + "test_t43_an_off_4_s_before_an_overheat_does_not_cancel",)),
    ("M61 only parse errors fall back",
     USABLE, "{{ parsed is mapping }}",
     (HELPER + "test_t19_an_unusable_helper_is_idle_with_one_warning",)),
    ("M62 an optional entity defaults to an empty string",
     "          name: Overheat sensor\n          default: []\n", "          name: Overheat sensor\n          default: \"\"\n",
     (HARNESS + "test_t22_loads_without_optional_inputs",)),
    ("M63 no dismiss at stop",
     "\"{{ event in ['recovered', 'stop'] }}\"", "\"{{ event in ['recovered'] }}\"",
     (MESSAGES + "test_t40_created_at_the_limit_and_dismissed_at_stop",)),
    ("M64 a repeat message at every episode past the threshold",
     "k_new == [limit, 2] | max", "k_new >= [limit, 2] | max",
     (MESSAGES + "test_t42_repeat_trips",)),
    ("M66 the persistent notification after notify_actions",
     (NOTE_CHOICE, NOTIFY), (NOTIFY, NOTE_CHOICE),
     (MESSAGES + "test_t38_a_failing_notify_changes_nothing_else",)),
    ("M67 R10u never sends the dead message (review m3)",
     "event: \"{{ 'dead' if ('limit' in s.told and 'dead' not in s.told) else '' }}\"", "event: \"{{ '' }}\"",
     (DEAD + "test_t31_the_hold_ends_while_dead_after_the_limit",)),
    ("M68 R12 never sends the limit message (review m3)",
     R12_TELL, R12_TELL.replace("(['limit'] if limit_now else [])", "[]").replace(
         "\"{{ 'limit' if limit_now else '' }}\"", "\"\""),
     (RESTART + "test_t14_a_stale_third_attempt_sends_the_limit",)),
    ("P1 a bare idle is a normal idle",
     "bare: \"{{ usable and parsed.get('k') is none and s.p == 'idle' }}\"", "bare: \"{{ false }}\"",
     (CANCEL + "test_rf1_a_hand_stop_while_dead_holds",)),
    ("P2 an attempt overwrites a hand edit",
     "value_template: \"{{ states(helper_id) != try_obj | to_json }}\"", "value_template: \"{{ false }}\"",
     (CANCEL + "test_rf2_a_hand_stop_during_an_attempt_wins",)),
    ("P8 repeat at the limit even when the limit is 1",
     "k_new == [limit, 2] | max", "k_new == limit",
     (SCHEDULE + "test_rf3_a_limit_of_one_messages_at_the_first_failure",
      MESSAGES + "test_p8_a_limit_of_one_repeats_at_the_second_fault")),
    ("A1 the hold ignores the heater switched on after the stop (re-review A1)",
     " or rearmed) }}", ") }}",
     (CANCEL + "test_a1_switching_the_heater_on_after_a_stop_rearms",)),
    ("A1w the re-arm reads the heater even when Wanted is set (re-review A1)",
     "tid == ('rearm_wanted' if wanted_set else 'rearm_heater')", "tid == 'rearm_heater'",
     (CANCEL + "test_a1_with_wanted_only_wanted_switched_on_ends_the_stop",)),
    ("A1r the re-arm reads last_changed, so a restart ends the stop (re-review A1)",
     "rearmed: \"{{ tid == ('rearm_wanted' if wanted_set else 'rearm_heater') }}\"",
     "rearmed: \"{% set w = wanted_id if wanted_set else heater_id %}{{ is_state(w, 'on') and "
     "states[w].last_changed > states[helper_id].last_changed }}\"",
     (CANCEL + "test_a1_a_restart_does_not_end_a_stop",)),
    ("B1 the stop ends when no fault reads on, so a restart's unavailable window ends it (re-review B1)",
     "is_state(oc_id, 'off') and (oh_id == '' or is_state(oh_id, 'off'))", "not fault_on",
     (CANCEL + "test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop",)),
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
    """An anchor that is not in the blueprint (the list drifted), or a mutant equal to the blueprint (a no-op)."""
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

  The rows, for review (the same list as `MUTATIONS`; killers are in `tests/hot_tub/`):

  | Id | The change | Killer (test) |
  |---|---|---|
  | M1 | the reboot step never runs | `test_t1_happy_path_over_current` |
  | M2 | the clear runs before the reboot | `test_t1_happy_path_over_current` |
  | M3 | R1 has no cool-off | `test_t1_happy_path_over_current` |
  | M4 | the heater is only switched on (no off) | `test_t1_happy_path_over_current` |
  | M5 | R1's trigger path ignores wanted | `test_t2_a_heater_off_at_the_trip_is_never_switched` |
  | M6 | the first failure uses backoff | `test_t3_one_retrip_retries_after_quick_retry` |
  | M7 | every failure uses quick_retry | `test_t4_two_failures_back_off_10_min` |
  | M8 | the limit message at every failure from the limit on | `test_t5_one_limit_message_then_hourly` |
  | M9 | the limit is off by one | `test_t5_one_limit_message_then_hourly` |
  | M10 | slow_retry is not applied | `test_t5_one_limit_message_then_hourly` |
  | M11 | no recovered message | `test_t6_recovered_after_the_limit` |
  | M12 | the recovered message at the watch end instead of after the probe | `test_t6_recovered_after_the_limit` |
  | M13 | the recovered message without a prior limit or dead | `test_t7_a_silent_recovery` |
  | M14 | an overheat uses the over-current cool-off | `test_t8_an_overheat_waits_10_min` |
  | M15 | no step-3 fault check | `test_t9_a_fault_still_on_after_the_reboot_blocks_the_switch_on` |
  | M16 | success at the watch end (no probe) | `test_t10_a_trip_in_the_probe_is_a_failure` |
  | M17 | the attempt runs while the node is unreachable | `test_t11_a_dead_node_at_the_due_time` |
  | M18 | the dead message at every tick | `test_t11_a_dead_node_at_the_due_time` |
  | M19 | R11 resets n | `test_t11_a_dead_node_at_the_due_time` |
  | M20 | reachability ignores an unavailable switch | `test_t12_an_unavailable_switch_is_unreachable` |
  | M21 | a start trigger resets the episode | `test_t13_a_restart_in_wait_resumes` |
  | M22 | R12 removed (stuck in try) | `test_t14_a_reload_in_try_counts_as_stale` |
  | M23 | rule 2's cancel does nothing | `test_t15_a_manual_off_in_wait_cancels_silently` |
  | M24 | the stop message although nothing was told | `test_t15_a_manual_off_in_wait_cancels_silently` |
  | M25 | no trip grace on R1's trigger path | `test_t16_an_off_2_s_before_the_trip_still_starts_the_episode` |
  | M26 | no own-off grace in rule 2 | `test_t16_the_devices_off_3_s_after_the_trip_does_not_cancel` |
  | M27 | wanted_entity is ignored | `test_t17_wanted_off_means_no_episode` |
  | M28 | step 4 does not re-check wanted | `test_t17_wanted_off_during_steps_1_to_3_blocks_the_switch_on` |
  | M29 | the tick does not start episodes | `test_t18_a_missed_trip_starts_on_the_tick` |
  | M30 | no fallback for an unusable helper | `test_t19_an_unusable_helper_is_idle_with_one_warning` |
  | M31 | the heater's turn_on without continue_on_error | `test_t20_a_raising_turn_on_is_notup` |
  | M32 | the reboot is only a turn_on | `test_t21_a_reboot_switch_already_on_is_written_off_then_on` |
  | M33 | an empty overheat input is not normalised | `test_t22_loads_without_optional_inputs` |
  | M34 | R9 ignores the cause | `test_t23_an_overheat_failure_waits_10_min` |
  | M35 | mode queued | `test_t24_one_run_at_a_time` |
  | M36 | over-current wins | `test_t25_overheat_wins_when_both_read_on` |
  | M37 | a default changed (watch 60 → 30) | `test_t26_defaults_are_his_numbers` |
  | M38 | a short hold window (60 → 5 min) | `test_t10b_a_recover_trip_cycle_reaches_the_limit` |
  | M39 | success judged by the fault sensors only | `test_t20_a_raising_turn_on_is_notup` |
  | M40 | the heater trigger without from: on | `test_t27_the_node_back_after_a_power_cut` |
  | M41 | the over-current trigger without from: off | `test_t27_the_node_back_after_a_power_cut` |
  | M42 | R5b missing | `test_t28_trips_during_wait` |
  | M43 | the own-off grace measured from t0 | `test_t28_the_devices_off_after_a_trip_in_the_probe_does_not_cancel` |
  | M44 | R10 without the fault check | `test_t29_a_fault_back_at_the_end_of_the_hold_is_a_failure` |
  | M45 | the watch's time-out judged on the switch state alone | `test_t30_the_node_dies_at_the_first_command` |
  | M46 | R10 without the reachability and switch checks | `test_t31_the_node_dies_in_the_probe` |
  | M47 | the watch ignores the switch | `test_t32_a_manual_off_in_the_watch_cancels` |
  | M48 | R5 by the unwanted trigger only | `test_t33_wanted_off_in_the_watch_cancels_at_the_next_tick` |
  | M49 | the trip grace on the tick path | `test_t34_no_grace_on_the_tick_path` |
  | M50 | the helper guard removed | `test_t35_a_short_helper_touches_nothing`, `test_t36_a_missing_helper_touches_nothing` |
  | M51 | notify_actions before the helper write | `test_t38_a_failing_notify_changes_nothing_else` |
  | M52 | the guard logs a warning at every run | `test_t36_a_missing_helper_touches_nothing` |
  | M53 | the latch check 2 s after the clear | `test_t37_the_latch_check_waits_for_the_devices_repeat` |
  | M54 | wanted off cancels only from wait | `test_t33_wanted_off_in_probe_and_in_dead_cancels` |
  | M55 | recovered requires limit | `test_t39_recovered_after_only_dead` |
  | M56 | the persistent notification is never created | `test_t40_created_at_the_limit_and_dismissed_at_stop` |
  | M57 | no repeat counter | `test_t42_repeat_trips` |
  | M58 | attempts is n - 1 | `test_t41_message_variables` |
  | M59 | no te grace | `test_t44_the_reboots_late_off_does_not_cancel` |
  | M60 | rule 2 cancels without waiting for a fault | `test_t43_an_off_4_s_before_an_overheat_does_not_cancel` |
  | M61 | only parse errors fall back | `test_t19_an_unusable_helper_is_idle_with_one_warning` |
  | M62 | an optional entity defaults to an empty string | `test_t22_loads_without_optional_inputs` |
  | M63 | no dismiss at stop | `test_t40_created_at_the_limit_and_dismissed_at_stop` |
  | M64 | a repeat message at every episode past the threshold | `test_t42_repeat_trips` |
  | M66 | the persistent notification after notify_actions | `test_t38_a_failing_notify_changes_nothing_else` |
  | M67 | R10u never sends the dead message (review m3) | `test_t31_the_hold_ends_while_dead_after_the_limit` |
  | M68 | R12 never sends the limit message (review m3) | `test_t14_a_stale_third_attempt_sends_the_limit` |
  | P1 | a bare idle is a normal idle | `test_rf1_a_hand_stop_while_dead_holds` |
  | P2 | an attempt overwrites a hand edit | `test_rf2_a_hand_stop_during_an_attempt_wins` |
  | P8 | repeat at the limit even when the limit is 1 | `test_rf3_a_limit_of_one_messages_at_the_first_failure`, `test_p8_a_limit_of_one_repeats_at_the_second_fault` |
  | A1 | the hold ignores the heater switched on after the stop (re-review A1) | `test_a1_switching_the_heater_on_after_a_stop_rearms` |
  | A1w | the re-arm reads the heater even when Wanted is set (re-review A1) | `test_a1_with_wanted_only_wanted_switched_on_ends_the_stop` |
  | A1r | the re-arm reads last_changed, so a restart ends the stop (re-review A1) | `test_a1_a_restart_does_not_end_a_stop` |
  | B1 | the stop ends when no fault reads on, so a restart's unavailable window ends it (re-review B1) | `test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop` |

- [ ] **Step 4: Run them.** `uv run pytest tests/test_32_mutation_check.py -q`. Expected: `16 passed` (13 + 3). Then
  the battery, in the background: `flock -w 3600 /tmp/claude-1000/chim-suites.lock uv run python
  scripts/mutation_check_hot_tub.py`.
  - Expected (the run in Provenance): `baseline  59 named killers: green`, 74 `killed` lines, and
    `all 74 mutations killed`.
  - A `SURVIVED` or `ERRORED` line is a finding. Strengthen the named test (red first on the mutant, green on the
    real blueprint), or report a mutant that cannot be killed with its reason. Never rename a killer to one that
    happens to fail.
- [ ] **Step 5: Commit**, with the battery's last 76 lines in the commit body.

```bash
git add scripts/mutation_check_hot_tub.py tests/test_32_mutation_check.py
git commit -m "test(hot-tub-recovery): mutation battery M1–M68, P1, P2, P8, A1, A1w, A1r, B1, each with a named killer (W-8 D56)"
```

---

### Task 12: Whole-branch review, fix wave, scoped re-review, merge `master` in (controller)

- [ ] **Step 1:** Run a whole-branch review of `git diff master...HEAD` with a fresh reviewer, against the spec, the
  Global Constraints and the plan calls P1–P9 (P1, P2, P6, P7, P8: spec D57–D61). Name P1 (with its `rearm`
  triggers), P2 and P6 for explicit review: they go beyond the approved draft's text.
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
  - P1–P9 and amendments 1 and 2 (D57–D61).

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
  dead, offer him this reopen through `offer_command` (one YubiKey touch; GNOME's agent refuses the key, hence
  `IdentityAgent=none`; re-review p3):

  ```bash
  ssh -fNM -S ~/.ssh/cm/lav918-d -o IdentityAgent=none -o IdentitiesOnly=yes -o PreferredAuthentications=publickey -o ControlPersist=yes -o ServerAliveInterval=30 -i ~/.ssh/id_ed25519_sk giaever-online@192.168.254.254
  ```

  Then run the check again. Gate every later use on the check with `&&`. Never ask for a touch in any other way.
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
  - If they are not back by then, stop and report (review m8). The automation does not exist yet, so nothing acts
    on the heater. The report says what is installed (the blueprint file with its sha256, the helper, the enabled
    button), and hands over the remainder as exact commands for when the entities are back:
    - Step 6 (S1): `uv run python <scratchpad>/w8_ws.py '{"type":"get_states"}'` filtered to the §9.1 entities, then
      S1 as Task 14 states it;
    - Step 7: `ssh -S ~/.ssh/cm/lav918-d -O check giaever-online@192.168.254.254 && ssh -S ~/.ssh/cm/lav918-d
      giaever-online@192.168.254.254 'sudo docker exec homeassistant cp /config/automations.yaml
      /config/automations.yaml.w8-<stamp>'`, the append, `POST /api/config/core/check_config`, `automation.reload`;
    - Step 8: the deploy record.
    - Re-disabling the button (`{"type":"config/entity_registry/update","entity_id":"button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status","disabled_by":"user"}`)
      is another Z-Wave JS reload of the whole entry, the door lock included: his call, not part of the stop.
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
| D57 a hand stop holds until he switches on or the faults read off (P1; amendments 2, 3) | 7 | triggers `rearm_heater`, `rearm_wanted`, `rearmed`, option P1 (release on `off`), R1's `not bare`; RF1, the four `test_a1_…`, the B1 window test; mutations P1, A1, A1w, A1r, B1 |
| D58 an attempt yields to a hand edit (P2) | 7 | the two P2 checks; RF2; mutation P2 |
| D59 an ending idle keeps `r` (P6) | 4, 7 | R10, R5; T1, T32 |
| D60 T44 ends `notup` (P7) | 7 | T44; M59 |
| D61 `repeat` needs 2 faults (P8) | 8 | R1's event; RF3, `test_p8_…`; mutation P8 |
| §5.5 restart table | 9 | T13, T14 |
| T1–T44, T10b | 1–9 | the File structure table |
| M1–M64, M66, M67, M68, P1, P2, P8, A1, A1w, A1r, B1 | 11 | the battery table |
| S1–S11 | 13, 14 | |
| V1–V6 | 14 | follow-ups; V4 by S2 and S6, V5 by S1 |
