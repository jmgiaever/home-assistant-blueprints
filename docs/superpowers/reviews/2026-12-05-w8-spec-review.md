# Spec review: W-8 hot tub heater recovery (draft 2, d09e6b6)

**Reviewed:** `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md` at
`d09e6b602a94e9555348797a65cd519ed9552aec` (branch `spec/w8-hot-tub-recovery`). Line numbers below are that file's.
**Reviewer:** independent spec reviewer, 2026-12-05. Read-only: no code written, nothing sent to HA, the Pi or Hytta.
**Binding inputs while reviewing:** his W-8 card words, Q1 (both faults recover; overheat waits 10 min first), Q2
(limit 3, adjustable; message, then hourly until it works; message on recovery), Q3 (one blueprint plus a helper and
a per-minute tick; restart or reload resumes), and the proposals he did not object to (heater only; recover only if
it was on at the trip; dead node: no retries, one message, resume when alive; W-9 seam; notify through an action
input).

**Verdict: revise.** The approach holds: a JSON `input_text`, a per-minute tick, `mode: single` and an explicit state
machine are the right shape for Q3, and nothing in the spec contradicts his answers. But C1 shows that the success
check can end an episode as recovered while the heater has no power and the node is dead: a silent permanent stop,
which is anti-goal 4 (line 27) in the exact cold-weather case the blueprint exists for. Seven Important findings follow,
three of them about A1 or A3. Every fix below keeps the approach and changes rules, guards and tests.

Counts: **Critical 1 · Important 7 · Minor 8.**

## What I verified, and how

| Claim | Result | Evidence |
|---|---|---|
| Spec's source citations (`zwave_js/switch.py:184-191`, `entity.py:243-249`, `button.py:118-122`, `discovery.py:1189-1199`, `input_text/__init__.py:242-253`) | **Correct for 2026.10.4** | read in the repo `.venv` (HA 2026.10.4). On 2026.11.1 the input_text code moved to `components/input_text/entity.py`, with the same behaviour |
| A zwave_js command that fails leaves the switch's state unchanged | **Confirmed** | `ZWaveSwitch.is_on` reads `primary_value.value` (driver-reported); `async_turn_on` ignores the `SetValueResult`; `_async_set_value` turns `BaseZwaveJSServerError` into `HomeAssistantError` (`entity.py:421-436`). Used in C1 |
| A service call on an `unavailable` or missing entity is a silent no-op (a warning only) | **Confirmed** | `helpers/service.py:726` filters `e.available`; `helpers/target.py:139-158` `log_missing` only warns |
| `input_text.set_value` longer than `max` is dropped with a log warning, not an error | **Confirmed, both versions** | 2026.10.4 `input_text/__init__.py:257-268`; 2026.11.1 `input_text/entity.py`, same code. UI default `max` is 100 (`CONF_MAX_VALUE`). `max` is a state attribute (`text` capability attributes). Used in I3 |
| A state trigger with `entity_id: ""` is invalid even with `enabled: false` | **Confirmed** | `uv run python`: `TRIGGER_STATE_SCHEMA({... 'entity_id': '', 'enabled': False})` → "Entity  is neither a valid entity ID nor a valid UUID"; `[]` validates. `async_validate_trigger_config` validates every trigger before `enabled` is looked at (`helpers/trigger/__init__.py:478-500` vs `674`). Used in I4 |
| The cabin lock disables empty-input triggers with `enabled:` templates (line 312, line 471) | **Refuted** | `grep enabled automation/cabin_auto_lock.yaml`: only `enabled: true/false` data keys and action flags; its optional trigger entities are multi-select lists defaulting to `[]` (`motion_sensors`, `resting_sensors`, `presence_entities`) |
| Action-level `enabled:` templates behave the same on 2026.10 and 2026.11 | **Refuted** | `helpers/script.py:567` on 2026.10.4 renders `enabled.async_render(limited=True)` with **no variables**; 2026.11.1 renders with `self._variables`. Used in I4 |
| `continue_on_error` swallows every error from a notify action | **Refuted** | `helpers/script.py:140-147, 633`: `ServiceNotFound`, `TemplateError`, `vol.Invalid` and others are re-raised even with `continue_on_error`; only `HomeAssistantError` is swallowed. Used in I6 |
| `time_pattern` `minutes: "/1"` fires at second 0 | **Confirmed, both versions** | `triggers/time_pattern.py:79-83` (identical in 2026.11.1) |
| Condition-failed and no-op runs are stored as traces | **Confirmed** | `automation` `async_trigger`: all run inside `trace_automation`, which stores in the `runs` bucket; only trigger-level "not triggered" traces go to the separate bucket (`trace/util.py:82-99`). Used in m3 |
| `from_json(default=…)` exists | **Confirmed** | `helpers/template/extensions/serialization.py:104` |
| Parts the spec relies on, 2026.10.4 vs 2026.11.1 | **Same behaviour, except action-level `enabled:`** | diffed state and time_pattern triggers, trigger helper, script, input_text, text, persistent_notification, system_log, serialization, zwave_js entity/switch/button/binary_sensor/discovery/sensor between the repo venv and HA 2026.11.1 installed `--no-deps --offline` into my scratchpad. Mostly refactors (input_text and persistent_notification split into modules; state-trigger keys renamed to a `StrEnum`) |
| A Z-Wave "Idle" button press resets a state written by `POST /api/states` | **Probably not (unverified)** | upstream zwave-js `node/CCHandlers/NotificationCC.ts` `manuallyIdleNotificationValueInternal`: it writes idle only when the stored value equals `prevValue`, which the public `manuallyIdleNotificationValue(valueId)` reads from the driver's own value DB (`Node.ts`). The driver never saw a REST-simulated trip, so its value is 0, and 0 is not a resettable state: an early return, no value event, and HA keeps the posted `on`. Read from zwave-js `master`, not the version at Hytta. Used in I7 |
| Longest helper object | 118 chars with `n` = 12 and `told` = `["limit","dead"]`; the **first `try` write is 101 chars** | computed with compact JSON as `to_json` writes it |

Not checked: nothing at Hytta, no zwave-js-ui runtime behaviour, no harness run on 2026.11.1 (source diff only).

## 1. Against his words and answers

No decision contradicts his answers. These go beyond his words and change behaviour. They are acceptable, but he
should see them as decisions:

| Spec | Beyond his words | Assessment |
|---|---|---|
| D9 (line 439) | Order reboot → clear → toggle instead of his clear → reboot → toggle | Sound: §2.2 shows the latched repeats; all three steps run once |
| D26 (line 456) | Every overheat failure waits ≥ 10 min, not only the first | More cautious than Q1; fine |
| D28 (line 458) | The `recovered` message comes 60 min after the heater is back | Q2 says "message him again when it recovers": see m6 |
| D35 (line 465) | Inside an episode, a power return switches the heater on, overriding the puck's power-failure state | His recover-if-it-was-on rule extended to power cuts. Fine, but combined with an unbounded `dead` it can switch on days later: m7 |
| D23 `stop` (line 453) | A fourth message type | Only after `limit`/`dead`; fine |

## Critical

### C1. A node that dies during an attempt is declared recovered: the episode ends, the heater has no power, and nothing retries (lines 200, 220-222, 227-230, 448, 464; R7, R10, D18, D34)

**Mechanism.** zwave-js marks a node dead only after a command to it fails. Entities stay available while the node is
dead (§2.1, line 44). So:
1. R3 (line 192) checks reachability at the due time. A puck that lost power after the trip (5 Dec: "a tripped fuse
   cut the power", line 86) still reads `alive`, because nothing has been sent to it since.
2. The attempt's first command fails and the node is marked dead. Each later call raises `HomeAssistantError`
   (swallowed by `continue_on_error`) or returns a failed `SetValueResult` that the switch ignores. **The heater switch
   keeps its stale `on`** (verified: state comes only from driver reports). §5.3 says "a heater `turn_on` that raises
   leaves the switch `off`" (line 229), but that holds only if the preceding `turn_off` worked.
3. The clear is the driver's **local** manual idle (line 42), so it still works and sets the over-current sensor `off`.
4. The watch sees no trip (the node is silent) and the switch reads `on`, so R7 moves to `probe`.
5. After 60 min, R10 checks only "no fault reads `on`" and declares success. If `limit` was told, he gets "is running
   again". Nothing checks reachability or the switch at R10.
6. When power returns, the puck applies its power-failure state. On 1 Dec the switch reported `off` after the reboot,
   so the heater is off, no fault reads `on`, and no episode exists. **The tub stays unheated with no further
   attempt.** That is anti-goal 4 (line 27) in a cold spell, and possibly with a false `recovered` message.

D34 (line 464) was added to prevent exactly this ("would count as a success and leave the heater off for good"), but
it tests the switch's *state*, not that the node *reported* that state after the attempt's `turn_on`. T20 (line 364)
covers only a raising `turn_on` after a working `turn_off`.

The same hole opens without any attempt: a node that dies during `probe` (often, §2.4) is "recovered" at R10.

**Required change.**
- R7: the attempt succeeds only if no fault reads `on`, **and the heater switch reads `on` with `last_changed` at or
  after the attempt's `turn_on`** (a fresh report: the node answered), **and the node is reachable**. If it is
  unreachable at the end of the watch, the attempt counts (n stays incremented) and the phase becomes `dead` (R4 rules,
  one message).
- R10: success needs no fault `on`, **reachable**, and the switch reading `on`. If it is unreachable, do not decide:
  stay in `probe` (or mark the `dead` phase "probe pending") and decide once it is reachable. That way an unrelated
  dead spell does not reboot a heater that runs. If it is reachable and the switch does not read `on` (for example a
  power return as `unavailable → off`), that is a failure under R9, which is what D35 promises.
- New tests. **T30:** the FakePuck's node dies at the attempt's first command, in two variants: calls raise
  `HomeAssistantError`, or calls silently change nothing. The switch stays `on` and the node status goes `dead`. Expect
  never `probe` or `idle`, no `recovered`, one `dead` message, and the attempt runs when `alive`. Kills **M45** (success
  judged on the switch state without freshness or reachability). **T31:** the node dies during `probe`, then returns
  with the switch `off`. Expect no success and no `recovered` message; the next attempt switches the heater on. Kills
  **M46** (R10 without the reachability and switch checks).

## Important

### I1. A1 has a wider hole than D21 admits: a manual off during the attempt is overridden (lines 194, 205-206, 218-222, 431, 451; D1, D21)

D21 names one known gap: an `off` during the 3-s toggle gap. But `mode: single` drops **every** trigger for the whole
attempt (reboot settle 10 s, the 2-s check, gap 3 s, watch 60 s), and R5 is triggered only. If he switches the heater
off 20 s into the watch:
- the `off` trigger is dropped (D1);
- the watch ends with the switch reading `off`, so D34 calls it a failure (R6), and R9 schedules the next attempt;
- one minute later, step 4 switches the heater **on** again. Without `wanted_entity`, "still wanted" (line 219) is
  latched, so the step-4 check is a no-op.

With `wanted_entity` set, the same holds for an `off` of that entity during the attempt. It is dropped, and if the
attempt passes, the heater stays on for the 60-min probe. D1's claim (line 431) that everything an overlapping
trigger would do "is either seen by the attempt's own watch or picked up by the next tick" is false for both cancel
triggers. The `unwanted` trigger also lacks `from: "on"` (line 310), unlike the switch trigger (D35), so a template
`wanted_entity` coming back `unavailable → off` cancels the episode and sends `stop`.

**Fix.** (a) Step 5 also waits for the heater switch going `on → off`. With no fault within `trip_grace` that is a
cancel (R5, `stop` if told); with a fault, it is a failure. (b) With `wanted_entity` set, every tick in
`wait`/`probe`/`dead` cancels when it reads `off` (state-based), and R3 checks wanted **before** rebooting. (c) Give
`unwanted` the trigger `from: "on"`. (d) Restate D21's gap honestly: without `wanted_entity`, an off within
`reboot_settle` + 2 s + `toggle_gap` (~15 s) of the switch-on is overridden, and an off while HA is down or reloading
is not seen. **Tests:** T32, a manual off 20 s into the watch: no later `turn_on`, helper `idle` (kills **M47**, a
watch that ignores the switch). T33, `wanted_entity` → `off` during the watch: cancel at the next tick, no further
reboot (kills **M48**, R5 by trigger only).

### I2. On the tick path the trip grace can make a heater that is off on purpose "wanted" after a restart or a node return (lines 154-155, 190, 251, 435-436; D5, D6)

§5.1 defines *wanted* as "the switch reads `on`, or it turned `off` no more than `trip_grace` before the trip". R1 also
fires from "the tick sees a fault `on`" (D6), where there is no trip time. A builder will use
`now − states[heater].last_changed ≤ 10 s`. But `last_changed` is reset when HA starts and when the node returns
(`unavailable → off`). Take a heater he switched off at a trip (R2), with the fault still latched (it is never cleared
in R2), and a first tick after a restart within 10 s of the switch entity's creation (about 1 in 6 restarts). That tick
sees a latched fault and a switch "turned off 4 s ago", starts an episode, and **switches on a heater he turned off**.

**Fix.** State that the grace applies only on the trigger path (a fault trigger `from: "off"`). The tick path (D6)
requires the switch to **read `on`** (or `wanted_entity` `on`). **Test** T34: start HA at hh:mm:55 with the switch
`off`, the fault latched `on` and no `wanted_entity`; the tick at hh:mm+1:00 starts no episode. Kills **M49**, grace
on the tick path.

### I3. A helper with a short `max`, or a missing helper, drops writes silently; with the UI default of 100 the blueprint hammers the puck (lines 165, 183-184, 274, 432; D2, D4)

`input_text.set_value` with a value longer than `max` logs a warning and **returns without writing** (verified, both
versions). The UI default `max` is 100. The first `try` write is **101 characters**. With such a helper, R1 writes
`wait` (93 chars, fits). R3's `try` write and R6's `wait` write are dropped, so the helper keeps the old `wait` with
the old `due`. Every tick then starts another attempt, about every 2 min, forever: a reboot and an over-current
switch-on each time, with `n` stuck at 0, so the limit is never reached and no message is sent. That breaks A3 badly.
G6 makes this a generic blueprint, and D2 itself notes the default is too short. A missing or `unavailable` helper is
safe (no device call), but D4's "one warning" becomes one warning per minute.

**Fix.** At the start of every run, if the helper is missing or `unavailable`, or `state_attr(helper, 'max') < 255`,
do nothing to the devices and write one persistent notification with a fixed id (`…_helper`, idempotent, no log
line). After every `set_value`, read the state back; on a mismatch, stop the run (`stop` with `error: true`)
**before** any device command. **Tests:** T35 with a max-100 helper and T36 with a missing helper: no device calls,
the notification is present, no per-minute warning. Kills **M50**, the guard removed.

### I4. As written the inputs cannot be built: `""` defaults cannot be trigger entities, the cited "cabin lock pattern" does not exist, and action-level `enabled:` differs between 2026.10 and 2026.11 (lines 269, 271-273, 310-313, 471)

`overheat_sensor`, `node_status_sensor` and `wanted_entity` default to `""`, and each feeds a trigger (§6.3) or the
watch's `wait_for_trigger`. A state trigger with `entity_id: ""` fails validation **even with `enabled: false`**
(verified), so the automation will not load with any of them empty. That breaks T22, and T22 will catch it. The
cabin lock has no `enabled:` templates on triggers; its optional trigger entities are multi-select lists with
`default: []`. If the builder then disables optional *steps* with action-level `enabled: "{{ reboot_switch != '' }}"`,
that template renders **without run variables on 2026.10.4** (`helpers/script.py:567`) and with them on 2026.11.1. The
harness and Hytta would then disagree.

**Fix.** Default every optional entity input to `[]`, which validates and is the cabin lock's real pattern. Templates
treat `[]`, `""` and none alike. Express optional steps with `if:`/`choose` conditions, never action-level `enabled:`
templates. Replace line 312-313 and §11's first bullet with this.

### I5. D11 relies on the overheat sensor having no clear button, while deploy step 5 adds one; and the 2-s check is a no-op for any sensor that has a clear (lines 42-43, 79-81, 216-217, 389-390, 441, 479; D11, V2)

The clear is the driver's local manual idle: the sensor reads `off` milliseconds after the press (line 42), and a
still-latched device re-asserts only at its next 30-s repeat. So step 3's check, 2 s after the clear, cannot see a
fault on any sensor that has a clear button. D11 protects only sensors without one. §2.3 says this is why the design
"never switches the heater on while the overheat sensor still reads `on`". But deploy step 5 enables the heat-alarm
idle button and adds it to `clear_buttons`. Then step 3 clears the overheat locally and switches the heater on into an
overheat the device may still hold. The reverse case is also unresolved. With no button, if the device never idles the
heat alarm itself (V2, open), every attempt fails at step 3 for good. The hourly attempts reboot the puck, opening a
relay that may have recovered on its own, and the heater stays off. Separately, §2.1 says HA creates such buttons
"disabled by default" and also that none is "in the device's entity list". A disabled entity is still in the registry,
so one of these two statements needs re-checking against the registry, disabled entries included.

**Fix.** Pick one rule and give the reason. My recommendation: keep heat-alarm idle buttons **out** of `clear_buttons`
and drop deploy step 5. Say in D11 that over-current relies on the watch catching the device's repeat within 30 s, not
on step 3. State V2's consequence plainly: if the device never idles the heat alarm, overheat does not recover by itself,
and the `limit` message says the overheat sensor still reads `on`. If he prefers clearing, make step 3 wait at least
35 s after the clear, longer than the 30-s repeat, so the check means "the device re-asserted". **Test** T37: the
overheat stays latched with an idle button configured; the heater is not switched on before 35 s.

### I6. A notify action that raises `ServiceNotFound` aborts the run, so the order of notify and helper write decides whether recovery continues (lines 291-294, 454; D23, D24)

`continue_on_error` does not swallow `ServiceNotFound` (verified, `helpers/script.py:140-147, 633`), the error a
renamed mobile-app notify service gives. If the `limit` message runs before the helper write that records
`told: ["limit"]` and the new `wait`, the run aborts and the helper stays `try`. At every tick after the stale guard,
R12 re-counts the failure, re-sends the limit message, and aborts again. Recovery halts, with an error and a repair
issue every minute. The spec does not fix the order.

**Fix.** A rule: every transition writes the helper (including `told`) **before** running `notify_actions` and the
persistent notification. Messages are best-effort. **Test** T38: `notify_actions` calls a non-existent service, and in
a second variant raises `HomeAssistantError`. The limit transition is persisted, attempts continue on schedule, and the
message is not repeated. Kills **M51**, notify before the write.

### I7. The acceptance trip simulation probably leaves the heater off, and two expected outcomes are wrong (lines 409-411, 416-419, 460; D30)

- **S2, S4, S5.** The clear button almost certainly does not reset a REST-posted `on` (zwave-js returns early on a
  value its DB holds as idle; table above). Step 3 then sees `on` after the reboot has opened the relay. The attempt
  fails without switching on, and the episode loops with the heater **off at the cabin in December** until someone
  posts `off`. D30's "the clear writes it `off` anyway" is the unverified premise.
- **S3** leaves a simulated `on` in place, so "Switch the heater back on" starts an episode by design (D6, §7) and
  reboots the puck. It also does not say to wait longer than `trip_grace` after switching off before posting, so an
  agent who posts within 10 s triggers A1's own exception.
- **S4.** The first part leaves the episode in `probe` for 60 min. A "second trip" inside that hour is R8 (failure 1),
  and the reload kills attempt 2. R12 is then failure 2, so the next attempt is `backoff` (10 min) later, not "1 min
  later". S5 also assumes a fresh episode.

**Fix.** Add a preflight step **before the instance exists**: post `on` to the over-current sensor, press its clear
button, and record whether HA returns to `off`. If it does not, run S2–S5 on a test instance whose fault sensor is a
template binary sensor backed by an `input_boolean`, with a template `button` that resets it as the clear. Keep the
real heater and reboot switches. Then swap in the real entities. Each step starts with the helper `{"p":"idle"}` and
every simulated sensor back at `off`. S3 waits 30 s after the off. Correct S4's expectation, or wait out the hold
window first.

## Minor

**m1. Grace wording and one-sided grace (lines 194, 196, 198, 435).** D5 says an off "within 10 s after `t0`" does
not cancel, which is mutant M43; R5 and D36 use `tt`. R6 and R8 do not say they set `tt` and `c`. A trip caught by
the watch must set `tt`, or a device that reports `off` just after the alarm cancels in `wait`. And the grace is one-sided. D5 says
devices may report the relay off "in either order", but an `off` that **precedes** the alarm in `wait`/`probe` cancels
the episode, the alarm then starts a new one at `n` = 0, and D28's anti-loop is defeated for such devices. Fix: on
`off` in `wait`/`probe`, wait up to `trip_grace` for a fault before cancelling, and put `tt`/`c` in R6 and R8.

**m2. The reboot's own late `off` can cancel (lines 194, 216-217).** After a step-3 failure the run ends about
`reboot_settle` + 2 s after the reboot write. On 1 Dec the device answered after 7 s. On a weak mesh a slower answer
lands in `wait`, after `tt` + 10 s, and is read as his off, so the episode is cancelled with a `stop` message.
Fix: store the attempt's end `te` and ignore an `off` within `trip_grace` of it.

**m3. Traces will not hold an attempt (lines 308, 424-425; D25).** The tick stores a trace every minute; failed
conditions and no-op runs go into the same `runs` bucket. With `stored_traces: 20`, the attempt's trace is gone after
about 20 min. §6.3's reason is wrong, and the follow-up "checked from the trace the first time they happen" will find
nothing. Fix: add a short outcome code to the helper (for example `r`: `trip`, `fault_before_on`, `not_on`, `dead`,
`stale`) so the recorder keeps why each attempt failed, and point the follow-ups at the helper history and the
heater's and reboot switch's logbook. D25's reason for dropping `logbook.log` (the harness does not load it) is a
test-convenience reason, not a product one.

**m4. Mutations without a killer (lines 337-339, 357, 368, 371).** **M35**: T24 cannot tell `queued` or `parallel`
from `single`, because the state machine makes extra runs no-ops. Assert the automation's `current` attribute stays ≤ 1
and that no second trace is stored; `restart` would be caught. **M41**: in `dead`, R5b only updates `tt`, so dropping
`from: "off"` changes nothing T27 observes, and the "double counting" it names does not happen. Either assert `tt`, or
make `probe` fail at once on a fault `on` read at any tick (state-based R8), which is better anyway and makes M41
moot. **M21** "helper given an initial value" is a fixture setting, not a blueprint mutation. D31's reason that the fake
must fail M2 is moot, since T1's call-order assertion kills M2.

**m5. Test gaps (lines 342-375).** No test for: R5 from `probe` and from `dead` (via `wanted_entity`); `recovered`
after only `dead` was told (D23); the persistent notification being *created* at `limit`/`dead`, and what `stop` does
to it (§6.2 says only "writes or dismisses"); the message variables (`recovery_event`, `attempts`, `cause`, `heater`);
T19's corpus without valid-JSON-wrong-shape cases (`[]`, `42`, `{"p":"wait"}` with no `due`, `{"p":"bogus"}`), all of
which D4 must treat as unparsable. Line 375's window should be **[t, t + 60 s)**: a tick at second 0 with `now == due`
acts at *t*. The FakePuck must raise `HomeAssistantError`, as zwave_js does; the cabin fake's default `RequestFailed`
is a plain `Exception`, which `continue_on_error` re-raises. It also needs a silent-failure mode (C1).

**m6. The `recovered` message comes an hour late (lines 243, 301, 458).** Q2 says to message him "when it recovers",
but the hold window delays the message by 60 min after the heater is back. Keep the window, but have the text say so
("… has held for 60 min after {n} restarts"), or ask him whether he wants an early "back on, watching" note. Related:
a heater that trips every 61–70 min recovers silently forever. Say so as an accepted limit, or keep a per-day episode
count in the idle object.

**m7. No way to cancel while the node is dead, and `dead` has no bound (lines 193, 201, 299, 465).** R5 needs an
`on → off`, which a dead node cannot produce. In `wait` after a step-3 failure the switch already reads `off`, so he
cannot switch it off either. An episode can sit in `dead` for days, then switch the heater on when the node returns
(D35). Document the cancels (turn the automation off, or set the helper to `{"p":"idle"}`), and put the first one in
the `limit` and `dead` texts.

**m8. Small text fixes.** Line 94 lists `homeassistant` triggers, but D13 and §6.3 use none. Line 5 says "nothing
existing changes", yet the house style needs a README section (import badge, inputs table, cancel paths) and a
mutation list in `test_32_mutation_check.py`; say so. D28 (line 458): the limit is reached because trips inside
`hold_window` keep `n`, not because 60 min equals `slow_retry`. S4 (line 418): the bound is the stale guard **plus up
to one tick**. §2.5's input_text citation is 2026.10.4's file; on 2026.11.1 it is `components/input_text/entity.py`
(behaviour unchanged).

## 4. Decision and mutation coverage

| Decision | Test | Note |
|---|---|---|
| D1 | T24 | M35 has no killer (m4) |
| D2, D4 | T13, T19 | add T35/T36 (I3) and the wrong-shape corpus (m5) |
| D3, D22, D25, D27, D30, D32 | — | nothing to test in the harness; D30's premise needs the preflight (I7) |
| D5, D21 | T15, T16, T17 | add T32–T34 (I1, I2) |
| D6 | T18 | add T34 (I2) |
| D7–D10, D12, D14–D17 | T1, T3–T5, T8, T14, T21, T25 | killers present |
| D11 | T9 | T37 (I5) |
| D18, D19 | T11, T12 | add T30, T31 (C1) and recovered-after-dead (m5) |
| D20, D29 | T2, T17 | T33 (I1) |
| D23, D24 | T5–T7, T15 | add notification creation, message variables (m5), T38 (I6) |
| D26, D28, D36, D37 | T8, T10, T10b, T23, T28, T29 | killers present |
| D33 | — | T26 can also assert `min_version` |
| D34 | T20 | insufficient without T30 (C1) |
| D35 | T27 | M41 has no killer (m4) |

Mutations without a killer as specified: **M21** (not a blueprint mutation), **M35**, **M41**. Proposed new ones:
M45–M51 above.

## 5. Gaps a builder would have to ask about

1. What R10 does when the node is unreachable, or the switch is not `on` (C1).
2. Whether the trip grace applies at the tick (I2).
3. How to express optional trigger entities (I4).
4. Helper write versus notify order (I6).
5. Whether the heat-alarm idle button belongs in `clear_buttons` (I5).
6. What the persistent notification says and when `stop` dismisses it (m5).
7. Which exception the FakePuck raises (m5).
8. Whether `tt` and `c` are set by R6 and R8 (m1).
