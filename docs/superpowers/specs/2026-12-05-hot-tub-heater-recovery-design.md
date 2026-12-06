# Hot tub heater recovery after over-current or overheat (W-8): design

**Status:** draft 4, 2026-12-05, after the builder check (§13), the independent spec review
(`docs/superpowers/reviews/2026-12-05-w8-spec-review.md`, branch `review/w8-spec`, `bc15d09`, verdict *revise*; every
finding is answered in §14, finding → change) and its scoped re-review of draft 3 (`…-w8-spec-rereview.md`, `24fd6a0`,
*approve with changes*; N1–N12 answered in §16). Q4 and Q5 are answered (card decisions 4 and 5; §15). Branch
`spec/w8-hot-tub-recovery`, based on `master` at `ec2ddb0`.
**Amendment 1** (after his approval at `c1a55a3`; §17): D57–D61 record the plan's calls P1, P2, P6, P7 and P8, as
the plan review asked (`docs/superpowers/reviews/2026-12-05-w8-plan-review.md`, `8a477c6`, m1 and I4). They need
the controller's re-approval; nothing else in the approved text changes.
**Amendment 2** (§18): D57 corrected after the re-review (`docs/superpowers/reviews/2026-12-05-w8-plan-rereview.md`,
`f70f380`, finding A1), as the controller ruled (option a): a hand stop also ends when the heater switch (or
`wanted_entity`) is switched on after it. §17 names the plan-only ids (re-review a1). Reviewer slot 4 re-approves it.
**Amendment 3** (§19): after the re-review's round 2 (`…-w8-plan-rereview.md`, `415e7aa`, B1, b3): the stop's other
release is "the fault sensors read `off`", not "no fault reads `on`", so a restart's `unavailable` window does not end
it; §7 notes the *Wanted* case for W-9.
**Classification:** bounded. One new automation blueprint and one helper. Existing files change only for the house
style: a README section (import badge, inputs, how to stop an episode) and this blueprint's mutation list beside
`tests/test_32_mutation_check.py` (m8).
**Target:** `automation/hot_tub_heater_recovery.yaml`, one instance at Hytta for the hot tub's heater puck.
**Sources:** his words on the W-8 card (2026-12-03), his answers Q1–Q3 (card decisions 1–3), and the controller's
proposals in its Q1 message, which he did not correct (marked *controller's proposal* below). The evidence in §2 is
read-only: HA history over REST, the zwave-js-ui journal and network cache over the SSH master, and the HA source in
the repo's venv. Calls I made myself are marked *(my call)*. Decisions are D1–D61 (D57–D61: amendment 1; D57 corrected by amendments 2 and 3), tests T1–T44
and acceptance steps S1–S11.

## 1. Why

The hot tub stands outside at the cabin. Its heater is switched by a Z-Wave puck. When the puck trips on
over-current (on 1 Dec, with the bubbles and the lights on at the same time), the heater stops and stays off until
someone clears the fault, reboots the puck and switches the heater off and on again. In mild weather that costs a
cold bath. In a cold spell with nobody at the cabin, an outdoor tub without heat can freeze. He is moving the bubbles
and the lights off the puck, so over-current should become rare. He wants this blueprint as a **cold-weather
safeguard**: whenever the puck trips, it runs his manual sequence by itself, retries with growing pauses, tells his
phone when it cannot get the heater back, and keeps trying.

What would make it a failure even if it "works":
- It switches the heater on when it was off on purpose.
- It floods his phone. One fault episode should produce at most a handful of messages.
- It hammers a puck that is dead on the network (which happens often, §2.4) or loops on a fault that does not clear.
- An HA restart or automation reload in the middle of an episode silently ends it and leaves the heater off.
- It reports the heater as running again when the heater has no power or the puck does not answer.

## 2. Evidence (read-only, 2026-12-05)

### 2.1 The device

| Item | Fact | Source |
|---|---|---|
| Model | Shelly Europe **Wave 1PM Mini, QMSW-0A1P8**, firmware 14.3.0, Z-Wave node 10, device name "Heating" | HA device registry (template API); zwave-js config `devices/0x0460/qmsw-0A1P8.json` (config DB 15.32.2) |
| Rated load | The Wave 1PM Mini is an **8 A** relay. The heater ran at 1032–1319 W through the evening. It tripped at **1673 W** and later held at 1651.8 W, i.e. at about 7.2 A and close to the limit | HA history §2.2. The 8 A rating is from the model name, not checked against a datasheet |
| Over-current | Notification CC, Power Management (type 8), "Over-current status": 0 idle, **6** over-current detected | zwave-js-ui metadata, node 10 |
| Overheat | Notification CC, **Heat Alarm** (type 4), "Heat sensor status": 0 idle, 2 overheat detected. Never fired in 30 days | same; HA history |
| Over-voltage | Power Management event 7. Not in scope (D22) | same |
| "Device Reboot" | Configuration parameter **117**, 0–1, "Reboot the module". The device reports this parameter itself (`isFromConfig: false`); it is not in the zwave-js config file. HA exposes it as `switch.…_device_reboot`, whose turn-on writes 1 and turn-off writes 0 | network cache metadata; `components/zwave_js/switch.py:184-191` |
| Reboot switch state | Stays **1** (shown as `on`) after a reboot. The driver keeps the written value and nothing reports it back | HA history: on since 2026-12-01 23:50:11Z |
| "Clear" button | `button.…_idle_power_management_over_current_status` calls `node.async_manually_idle_notification_value` (`components/zwave_js/button.py:118-122`). That is the driver's manual idle: it sets the cached value to idle **locally**, without radio traffic. On 1 Dec the binary sensor went `off` 4 ms after the press | HA source; HA history. "No radio traffic" is from the zwave-js API's purpose, not from a sniffer |
| Overheat clear | HA creates "Idle …" buttons for every notification value with an idle state, but **disabled by default** (`components/zwave_js/discovery.py:1189-1199`). The over-current and over-voltage buttons are enabled at Hytta. The heat-alarm one exists **disabled** (`button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status`, `disabled_by: integration`). *Corrected in draft 3 (review I5): draft 2 said none existed, because the template API's `device_entities` leaves disabled entries out (`entity_registry.async_entries_for_device`, `include_disabled_entities=False`)* | HA source; `core.entity_registry` read over the SSH master |
| Protections (manufacturer) | "Overheat protection: switch off its own relay; sends the Notification Report to the Gateway (Overheat detected) … Any of next activities reset this alarm: power cycle, short press on S button, press any switch-push button connected to any SW … terminal. NOTE: The Overheat protection is always active and cannot be disabled." The same wording, with "Over-current detected", for over-current; its notification table gives "Device reaction - Switch OFF all outputs and send notification" for overheat. Max switching current AC **8 A**. The over-current text says "16A+10% … for more than 5s", which does not match the 8 A rating or the 1 Dec trip at about 7.3 A, so it reads as copied from a 16 A model (V3) | Shelly, *Wave 1PM Mini* documentation, https://us.shelly.com/blogs/documentation/wave-1pm-mini (read 2026-12-05) |
| A failed command | `ZWaveSwitch.is_on` reads the driver's value (`switch.py:74-79`), and `async_turn_on` ignores the set result, so a command the node never gets leaves the switch's state as it was. zwave-js marks a node dead only after a command to it fails | HA source (review C1) |
| Node dead ≠ unavailable | zwave_js entities stay **available while the node is dead** (`entity.py:243-249`: client connected, node ready). From 4 Dec 18:43Z to 5 Dec 13:05Z the node status was `dead` while `switch.ground_floor_hot_tub_heating` still read `on`. After a driver restart with the node dead, the entities become `unavailable` (2 Dec 08:18Z, 5 Dec 18:06Z) | HA source; HA history |

### 2.2 The 1 Dec episode (UTC; HA history and the zwave-js-ui journal agree to the millisecond)

| Time | Event |
|---|---|
| 23:23:37.9 | Power 3.1 → **1673 W** |
| 23:24:01.2 | Over-current status 0 → 6; `binary_sensor.…_over_current_detected` → `on`. `alarm_type`/`alarm_level` report 0 |
| 23:24:02.9 | Power → 0 W. **The switch did not report off**: Binary Switch `currentValue` stayed `true` and HA kept showing `on` |
| 23:24:31 … 23:48:02 | The device **re-reported over-current every 30 s** (6 ⇒ 6) for 24 minutes. HA does not record a state change for these |
| 23:48:19.2 | His attempt 1: reboot parameter 0 → 1 |
| 23:48:26.6 | Heater switch → `off` (the device answered 7 s after the reboot write) |
| — | **The 30-s repeats stopped**: none at 23:48:32 or later. The reboot cleared the device's latch |
| 23:49:15.4 | Clear pressed: status 6 → 0, sensor → `off` |
| 23:49:22.0 | Heater switch → `on`; 23:49:26 power **1635 W** |
| 23:49:49.1 | Over-current again (**27 s** after switching on); power → 0 |
| 23:50:06.4 | His attempt 2: clear (sensor → `off`) |
| 23:50:09.3 / 23:50:11.5 | Reboot parameter 1 → **0** → **1** |
| 23:50:34.8 / 23:50:37.8 | Heater switch `off` → `on` |
| 23:50:39.6 | Power **1651.8 W**. It held: next morning the meter was still climbing |

What this tells the design:
1. The trip leaves the switch reading `on` although no current flows. "Was the heater on when it tripped" can be read
   from the switch at the trip. After a trip, `on` does not mean heating: the heater must be switched **off and on**
   to close the relay again (D10).
2. While latched, the device re-sends over-current every 30 s, and only a reboot stops it. Clearing before the
   reboot can be undone by the next repeat, so the blueprint reboots first and clears after (D9).
3. A trip after switching on came in 27 s. A watch window of 60 s would have caught it (D12).
4. The load that tripped (1673 W) and the load that held (1652 W) are almost the same. A retry under the same load
   can fail or succeed by a small margin. Retrying is worthwhile, and so is giving up loudly (D14–D16).
5. Writing the reboot parameter again after it already reads 1 needs a write of 0 first. On 1 Dec he did 0 then 1. I
   did not verify whether a bare second write of 1 reboots the device (D8).

### 2.3 Overheat

No overheat in 30 days of history. Its sensor is the Heat Alarm. Its clear button exists but is disabled (§2.1); the
deploy enables it (Q4.a1). Per Shelly's documentation (§2.1) the puck's overheat protection is **local and always
active**: it switches its own relay off and reports, and the alarm resets only by a power cycle or a press on the
puck's own buttons, never by a Z-Wave notification idle. The reboot (parameter 117) behaved like a power cycle for
over-current on 1 Dec (the repeats stopped and the relay closed again). I do not know whether the device re-sends a
held overheat every 30 s (V6). The design never switches the heater on while the overheat sensor reads `on` after the
latch check (D11, D44), and D45 says what happens if it does not re-send.

### 2.4 Dead node

Node status history: dead 30 Nov 20:22–21:25Z, 2 Dec 08:19–22:07Z, 4 Dec 18:43Z–5 Dec 13:05Z, and dead since 5 Dec
18:06Z (a tripped fuse cut the power). A dead node is common, and a command to it fails. The blueprint does not try
while the node is dead. It tells him once per episode and resumes when the node is alive (D18, D19).

### 2.5 HA versions

The repo's harness runs HA **2026.10.4** (`pytest-homeassistant-custom-component==0.13.375`). Hytta runs
**2026.11.1** (REST `/api/config`; W-11 is about the gap). The design relies only on long-standing parts: an
`input_text` helper restored by `RestoreEntity` (2026.10.4: `components/input_text/__init__.py:242-253`; 2026.11.1:
`components/input_text/entity.py`, same behaviour; it restores only when the helper has no `initial`), `time_pattern`
and `state` triggers, `wait_for_trigger`, `continue_on_error`, `from_json`/`to_json`, the `action` selector and
automation `mode: single`. The independent review diffed these between 2026.10.4 and 2026.11.1 and found the same
behaviour, with **one exception: action-level `enabled:` templates** render without run variables on 2026.10.4
(`helpers/script.py:567`) and with them on 2026.11.1. The design therefore uses none (D41). Not run on 2026.11 in a
harness; S2 and S6 check it on Hytta.

Two more facts the design relies on (both versions): `continue_on_error` swallows only `HomeAssistantError`; it
re-raises `ServiceNotFound`, `TemplateError` and `vol.Invalid` (`helpers/script.py:140-147, 633`; D43). An
`input_text.set_value` longer than the helper's `max` logs a warning and writes nothing (`input_text/__init__.py:257-268`;
D40).
**Harness note:** on 2026.11 the plugin's `mock_restore_cache` writes the 2026.10 `RestoreStateData` shape (W-10). The
restart test T13 seeds the restored helper through HA's own `RestoreStateData` load, as W-10's d6 fix does (commit
`4c4833b`), so it holds on both versions.

## 3. Goals, non-goals, anti-goals

**Goals**
- G1. After an over-current or overheat while the heater is wanted, run his sequence automatically: cool off,
  reboot, clear, switch off and on, then watch.
- G2. Retry with his back-off: one quick retry after about a minute, then about 10 minutes. After the attempt limit
  (default 3), message his phone and keep trying **once an hour** until it works. Message him again when it recovers
  (Q2.a1).
- G3. Overheat recovers too, but its first attempt waits 10 minutes (Q1.a1).
- G4. Survive HA restarts and automation reloads mid-episode (Q3.a1).
- G5. All delays and the limit are inputs.
- G6. Generic: one instance per heater device; nothing Hytta-specific in the blueprint.

**Non-goals**
- Preventing the trip (moving the bubbles and the lights is his plan) or changing the puck's configuration.
- Over-voltage (D22), and other faults such as mains disconnected.
- Reviving a dead node (pinging, re-interviewing, healing). That is the Z-Wave network's problem, not this blueprint's.
- Power-cut recovery: if the whole cabin or the puck loses power **outside an episode**, the puck's own "state after
  power failure" applies. Inside an episode the episode wins: when the node is back, the attempt restores the heater
  (D35).
- Deciding whether the heater should be on. W-9's thermostat will own that (D20).
- The filter puck. The blueprint is generic, but only the heater gets an instance now (*controller's proposal*).
- A notification system. Messages go through an action input until W-7 exists (D24).

**Anti-goals** (each has a test in §8)
- A1. Turning the heater on when it was off at the trip, or after someone switched it off during the episode (T2, T15,
  T16, T32, T33, T34).
- A2. Message spam: at most one limit message, one dead-node message, one stop message and one recovered message per
  episode, and at most one repeat-trips message a day (T5, T7, T11, T42).
- A3. Commands to a dead node, or retries faster than the schedule (T11, T4, T5, T35).
- A4. Switching the heater on while a fault still reads `on` (T9, T37).
- A5. Losing an episode to a restart or a reload (T13, T14).
- A6. Declaring a recovery while the heater has no power or the node does not answer (T30, T31).

## 4. Approaches

Asked as Q3 (card decision 3). His pick in bold.

| | Approach | Trade-off |
|---|---|---|
| **A** | **One blueprint plus one helper that holds the episode (phase, attempts so far, when the next step is due), checked by a per-minute tick.** A restart or reload resumes where it left off, as the cabin lock keeps its timers | One helper to create per instance; the state machine is explicit and testable |
| B | One blueprint, no helper: one long run per episode (delays inside the run) | Simpler to set up, but a restart or reload ends the run. With hourly retries an episode can last hours, and HA at the cabin restarts often (the fuse on 5 Dec, the brown-out in November). The heater could stay off with no more tries and no message |

He picked **A**: "Blueprint plus a helper that survives restarts". Considered and dropped before the question: a
script plus an automation (two artefacts and the same restart problem), and timers (`timer` helpers restore only
with `restore: true` and still need a second helper for the count).

## 5. Behaviour

### 5.1 Terms

- **Fault sensors**: the over-current binary sensor (required) and the overheat binary sensor (optional).
- **Trip**: a fault sensor going `off` → `on` (the trigger has `from: "off"`, D35), or a fault sensor read as `on` by
  a tick in `idle` (D6) or `probe` (D52). `tt` is the time of the latest trip.
- **Wanted**: whether the heater should be on.
  - With `wanted_entity` set (W-9's seam, D20): that entity reads `on`, read again at every tick and before the
    attempt's only `turn_on` (D42).
  - Without it, **on the trigger path** (a fault trigger): the heater switch reads `on`, or it reads `off` with
    `last_changed` no more than `trip_grace` (10 s, fixed) before the trigger (D5). A template cannot see that the
    `off` came from `on`; the residual (an `unavailable → off` in the 10 s before a real `off → on` fault, which needs
    current through an open relay) is accepted as negligible (review N10). **On the tick path** (D6): the switch reads `on`; no
    grace, because `last_changed` is reset by an HA start or a node return (D48). Once an episode has started, *wanted*
    is latched, and only a cancel (R5) ends it.
- **Reachable**: the heater switch is neither `unavailable` nor `unknown`, and, if `node_status_sensor` is set, that
  sensor does not read `dead` (D18).
- **Fresh `on`**: the heater switch reads `on` and its `last_changed` is later than the moment the attempt sent its
  `turn_off` (step 4). Only a node that answered both commands can produce it, because a command the node never
  received leaves the switch's state unchanged (§2.1; D38).
- **Episode**: from the first trip while wanted until a success (the end of the hold window, R10), a cancel or a
  corrupt-helper reset. A trip during the hold window belongs to the same episode (D28).
- **Attempt**: one run of the sequence (§5.3). *n* is the number of attempts started in the episode.
- **Cause**: `oc` (over-current) or `oh` (overheat), set by the latest trip. When both read `on`, `oh` wins (D7).
- **Own `off`**: a heater `on` → `off` within `trip_grace` after `tt` or after `te` (the end of the latest attempt).
  It is the device's, not his, and never cancels (D5, D50).

### 5.2 The helper and the state machine

**Helper:** one `input_text` per instance, created with **max length 255**, no initial value and mode text. It holds
one JSON object (D2, D3):

```json
{"p":"wait","n":2,"due":1796170210,"c":"oc","t0":1796168641,"tt":1796169985,"st":1796169970,"te":1796170085,"r":"trip","told":["limit"],"k":1,"k0":1796168641}
```

| Key | Meaning |
|---|---|
| `p` | phase: `idle`, `wait`, `try`, `probe`, `dead` |
| `n` | attempts started in this episode |
| `due` | Unix seconds. `wait`: the next attempt. `probe`: the end of the hold window. `try`: the stale guard (D17). `dead`: unused (0) |
| `c` | cause of the latest trip, `oc` or `oh` |
| `t0` | episode start (the first trip) |
| `tt` | the latest trip; a reference for the own-`off` grace (D5) |
| `st` | start of the current or latest attempt |
| `te` | end of the latest attempt; the other reference for the own-`off` grace (D50) |
| `r` | outcome of the latest attempt: `trip` (a fault in the watch or the probe), `fault` (a fault still `on` at step 3), `notup` (no fresh `on`), `dead` (unreachable at the end of the watch), `stale` (cut off, R12), `held` (success), `cancel` (D51) |
| `told` | messages already sent this episode: any of `limit`, `dead`, `stop`. Each is sent once (D23) |
| `k`, `k0` | episodes started since `k0`, the start of the current 24-h window. Kept in `idle` too (D53) |

`idle` is written as `{"p":"idle","k":…,"k0":…}`, plus `r` after R10 or a cancel (D59). The longest object, with `n` = 12, all three `told` entries and
`r` = `cancel`, is about 180 characters, under the 255 the helper must allow (D40). A `k` or `k0` that is missing
(as in a hand-written `{"p":"idle"}`, §5.6) means 0 and now (review N8).

**Unusable helper.** Anything that is not a JSON object with a known `p` and, for `wait`, `try` and `probe`, a numeric
`due` (an empty or `unknown` state, `not json`, `[]`, `42`, `{"p":"wait"}`, `{"p":"bogus"}`) is treated as `idle`,
with one `system_log` warning (D4).

**Helper guard (every run, before anything else; D40).** If the helper is missing, `unavailable`, or its `max`
attribute is below 255, the run creates the persistent notification `hot_tub_recovery_<instance>_helper` (fixed id,
so it is written again and again without piling up and without a log line), touches no device, and stops. After every
`input_text.set_value` the run reads the helper back. If it does not hold what was written, the run stops with an
error **before** any device command.

**Transitions.** Every write is one `input_text.set_value` of the whole object. Every write that goes with a message
happens **before** the message (D43). R-numbers are referenced by tests.

| # | From | Event | Condition | To | Effects |
|---|---|---|---|---|---|
| R1 | idle | trip (trigger path, or a tick that reads a fault `on`) | wanted (trigger path or tick path, §5.1) | wait | `n`=0, `c`=cause, `t0`=`tt`=now, `due`=now + cool-off(c): `oc` → `cooloff_over_current` (60 s), `oh` → `cooloff_overheat` (10 min). `k`/`k0` advance; message `repeat` when `k` reaches max(`attempt_limit`, 2) (D53, D61) |
| R2 | idle | trip | not wanted | idle | nothing. **Never** switches anything (A1) |
| R3 | wait | tick, now ≥ `due` | reachable and wanted | try | runs the attempt (§5.3) |
| R4 | wait | tick, now ≥ `due` | not reachable | dead | message `dead` if not told (D19) |
| R5 | wait, probe, dead | **cancel**: the heater switch goes `on` → `off` and it is not an own `off`, and no fault turns `on` within `trip_grace` after it (D49); or `wanted_entity` reads `off` (trigger `from: "on"`, or any tick; D42) | — | idle | `r`=`cancel`; message `stop` only if `limit` or `dead` was told (D23). If a fault does turn `on` within the grace, it is a trip instead (R5b or R8) |
| R5b | wait, dead | trip | — | same | `tt` = now. If the trip is an overheat: `c` = `oh` and, in `wait`, `due` = max(`due`, now + `cooloff_overheat`). Otherwise nothing (D36) |
| R6 | try | the attempt fails: `r` = `trip`, `fault` or `notup` (§5.3) | — | wait | `te`=now; on `trip`/`fault` also `tt`=now and `c`=the sensor's cause (D49); failure schedule (R9) |
| R6d | try | the attempt ends with the node unreachable (`r` = `dead`) | — | dead | `te`=now; *n* stays counted; message `dead` if not told (D38) |
| R7 | try | the attempt passes the watch with a fresh `on`, no fault and the node reachable (`r` = `held`) | — | probe | `te`=now, `due` = `st` + `hold_window` (60 min) |
| R8 | probe | trip: a fault trigger, or any tick that reads a fault `on` (D52) | — | wait | `tt`=now, `c`=cause, `r`=`trip`; failure schedule (R9). Covers his "triggered again within a few minutes of starting", and later re-trips too (D28) |
| R9 | (schedule) | after failure number *n* | — | — | delay = `quick_retry` (1 min) if *n* = 1, else `backoff` (10 min); if `c` = `oh`: delay ≥ `cooloff_overheat`. If *n* ≥ `attempt_limit` (3): delay = `slow_retry` (60 min), and message `limit` if not told. `due` = now + delay |
| R10 | probe | tick, now ≥ `due` | reachable, no fault `on`, switch reads `on` | idle | success. Message `recovered` if `limit` or `dead` was told (D23); dismiss the persistent notification |
| R10u | probe | tick, now ≥ `due` | **not reachable** | probe | no decision; decided at the first tick at which it is reachable. No message, unless `limit` was told and `dead` was not: then message `dead` once, because he was told "trying again every 60 min" and that has stopped (D39) |
| R10f | probe | tick, now ≥ `due` | reachable, no fault, switch does not read `on` | wait | `r`=`notup`; failure schedule (R9). This is how a power return mid-episode (`unavailable → off`) restores the heater (D35) |
| R11 | dead | tick or node-status change | reachable | wait | `due` = now (the attempt runs at the next tick). `n` is kept (D19) |
| R12 | try | tick, now ≥ `due` (stale guard) | — | wait | `r`=`stale`; the attempt was cut off by a restart or reload: counted as a failure (R9) (D17) |
| R13 | any | helper unusable | — | idle | `system_log` warning (D4) |

There is no transition out of `try` other than R6, R6d, R7, R12 and the cancel inside step 5 (§5.3). While a run is
in `try`, `mode: single` drops every other trigger (D1). The attempt therefore watches for the heater's `off` itself
(step 5), and the ticks after it re-read `wanted_entity` (D42).

### 5.3 The attempt (phase `try`)

At R3 the run checks reachability and *wanted* first. Then it writes the helper **before** the first command:
`p`=`try`, `n`=*n*+1, `st`=now, `due`=now + `reboot_settle` + 35 s + `toggle_gap` + `watch` + 120 s (the stale
guard, D17), and reads it back (D40). Then:

1. **Reboot** (only if `reboot_switch` is set; an `if:`, D41): `switch.turn_off`, then `switch.turn_on` on the reboot
   switch (writes 0, then 1; D8). Wait `reboot_settle` (10 s).
2. **Clear**: press every `clear_buttons` entity, over-current and heat alarm (D9, D45).
3. **Latch check**: wait **35 s** (fixed), longer than the device's 30-s repeat of a fault it still holds (§2.2). If a
   fault sensor reads `on` now, the attempt fails with `r` = `fault`, and the heater is **not** switched on (A4,
   D11, D44).
4. **Off and on**: if the helper no longer holds this attempt's `try` object (a hand edit), stop with no command
   and no write; checked again before the outcome write (D58). If `wanted_entity` is set and reads `off`, cancel
   (R5) and stop. Otherwise note `t_off` = now,
   `switch.turn_off` the heater, wait `toggle_gap` (3 s), and switch it on.
5. **Watch** for `watch` (60 s), with one `wait_for_trigger` on (a) the fault sensors going `on` and (b) the heater
   switch going `on` → `off` (D42):
   - (a) a fault: the attempt fails, `r` = `trip` (R6).
   - (b) the heater's `off`: wait up to `trip_grace` (10 s) for a fault. If one comes, it is (a). If none comes, the
     `off` was his: cancel (R5) and stop, so the heater stays off.
   - Time-out: read the sensors again, to catch an `on` that came while the wait was being set up (→ `trip`). Then:
     if the node is not reachable → `r` = `dead` (R6d). If there is no **fresh `on`** → `r` = `notup` (R6).
     Otherwise → `r` = `held` (R7).

   Power is **not** a success signal: the tub's own thermostat cycles the heater, so 0 W for minutes is normal
   (§2.2: 0–3 W between 1030–1320 W bursts). A fresh `on` with no fault from a reachable node is the best the
   blueprint can see (D34, D38).

Every service call in 1–4 has `continue_on_error: true`, so a call that raises `HomeAssistantError` (a node that just
died) does not end the run. The attempt is then judged by the sensors, the fresh `on` and reachability. A node that
never received the commands produces no fresh `on`, whether the calls raised or failed silently, so the attempt fails
or goes to `dead`; it is never `held`.

**What his `off` can still not stop** (D21, stated as a known gap): without `wanted_entity`, an `off` he sends during
steps 1–3 (about `reboot_settle` + 35 s, ~45 s) is followed by the attempt's own off and on. An `off` sent while HA is
down or reloading is not seen at all. With `wanted_entity` set, step 4 reads it just before the `turn_on`, so the gap
is only `toggle_gap`.

### 5.4 Timings with the defaults

Over-current with the same load every time (it trips again within the watch at every attempt):

| t | Event | Phase after |
|---|---|---|
| 0:00 | trip | wait (due 1:00) |
| 1:00–2:00 | tick: attempt 1 (about 110 s: 10 s settle, 35 s latch check, 3 s gap, the trip within the 60-s watch), trips | wait (due +1 min) |
| ≈ 5:00 | attempt 2, trips | wait (due +10 min) |
| ≈ 17:00 | attempt 3, trips; **limit message** | wait (due +60 min) |
| ≈ 1:19:00 | attempt 4 … and hourly from then on | |
| when one holds 60 min | probe ends; **recovered message** | idle |

A due time *t* is acted on at the first tick in [*t*, *t* + 60 s): a tick at second 0 with now = `due` acts (D13).

### 5.5 Restart and reload

| Phase when HA restarts or the automation reloads | What happens |
|---|---|
| idle | Nothing. If a fault reads `on` after the restart and the switch reads `on` (or `wanted_entity` does), the next tick starts an episode (R1, tick path, no grace: D48), unless the helper holds a hand-written `{"p":"idle"}` (D57). A restart does not end that stop: only the switch (or `wanted_entity`) going `off` → `on` does, or the fault sensors reading `off` (a sensor that reads `unavailable` while Z-Wave JS loads does not, D57) |
| wait | The helper is restored. The next tick after `due` runs the attempt (R3) |
| try | The run was killed, possibly with the heater switched off. The stale guard runs out at most `reboot_settle` + 35 s + `toggle_gap` + `watch` + 120 s after the attempt started; the next tick (up to 60 s later) counts it as a failure and schedules the next attempt (R12) |
| probe | Every tick reads the faults (R8, D52). The first tick after `due` decides (R10, R10u, R10f) |
| dead | The next tick checks reachability (R11) |
| any, with the node back after a power cut or driver restart | The entities come back from `unavailable`. `unavailable → off` on the switch does not cancel (trigger `from: "on"`), and `unavailable → on` on a fault sensor is not a trip trigger (`from: "off"`); the ticks read the states. The episode continues, and the next attempt or R10f restores the heater (D35) |

The tick (`time_pattern`, every minute) is the only clock. There is no start trigger: the first tick after start
handles everything a start trigger would (D13).

### 5.6 How to stop an episode

R5 needs an `on` → `off` from the heater, which a dead node cannot report, and in `wait` after a step-3 failure the
switch may already read `off`. An episode in `dead` has no time bound: when the node returns days later, the next
attempt switches the heater on (D35). So the `limit` and `dead` messages and the README say how to stop it (D55):
**set the helper to `{"p":"idle"}`**, which ends the episode. The stop holds while a fault still reads `on` and nobody
switches the heater on: the tick does not start a new episode from it. It ends when the fault sensors read `off`, or
when the heater switch (or `wanted_entity`, when set) goes `off` → `on` after the stop. Then the normal idle rules apply, so a
fault that still reads `on` with the heater `on` starts one normal episode at the next tick (D48), which clears the
stale copy and re-arms recovery. A new trip during the stop starts one only if its sensor goes `off` → `on`, which a
stale `on` cannot (D57). **Turning the automation off only pauses it**: the
helper keeps the episode, and when the automation is turned on again the next attempt can switch the heater on. With
`wanted_entity` set, turning that `off` also ends it.

## 6. Interface

### 6.1 Inputs (all in the blueprint; Hytta values in §9)

Every optional entity input defaults to `[]`. An empty list validates as a trigger entity and never fires, and the
templates treat `[]`, `""` and none alike. Optional steps are `if:`/`choose` conditions, never action-level
`enabled:` templates (D41).

| Input | Selector | Default | Notes |
|---|---|---|---|
| `heater_switch` | entity, domain `switch` | required | The heater relay |
| `over_current_sensor` | entity, domain `binary_sensor` | required | |
| `overheat_sensor` | entity, domain `binary_sensor` | `[]` (none) | |
| `clear_buttons` | entity, domain `button`, multiple | `[]` | Pressed at step 2. The Z-Wave "Idle … status" buttons, the heat-alarm one included (Q4.a1, D45) |
| `reboot_switch` | entity, domain `switch` | `[]` (no reboot step) | Z-Wave "Device Reboot" |
| `node_status_sensor` | entity, domain `sensor` | `[]` | Z-Wave "Node status"; `dead` means unreachable |
| `wanted_entity` | entity, domains `input_boolean`, `binary_sensor`, `switch` | `[]` | W-9's seam (D20). Empty: the switch at the trip decides |
| `state_helper` | entity, domain `input_text` | required | One per instance, max length 255 (D40) |
| `cooloff_over_current` | number, s, 0–600 | **60** | His "30 or 60 seconds" |
| `cooloff_overheat` | number, min, 1–120 | **10** | Q1.a1. Also the minimum pause after an overheat failure (R9) |
| `reboot_settle` | number, s, 0–120 | **10** | The device answered 7 s after the reboot write on 1 Dec |
| `toggle_gap` | number, s, 1–30 | **3** | His off/on gap on 1 Dec was 3 s |
| `watch` | number, s, 10–600 | **60** | His "30 or 60". The re-trip on 1 Dec came 27 s after switch-on |
| `hold_window` | number, min, 5–240 | **60** | How long an attempt must hold before the episode ends. Covers his "within a few minutes of starting" and later re-trips (D28). Counted from the attempt's start |
| `quick_retry` | number, min, 1–30 | **1** | His "wait about a minute and run the restart sequence once more" |
| `backoff` | number, min, 1–120 | **10** | His "wait around 10 minutes" |
| `attempt_limit` | number, 1–10 | **3** | His "three or five". The controller's question used 3. Also the `repeat` threshold (D53) |
| `slow_retry` | number, min, 10–360 | **60** | Q2.a1 "once an hour" |
| `notify_actions` | action | `[]` | Run for each message, with the variables in §6.2 |

Fixed, not inputs: the trip grace (10 s), the latch check (35 s), the 120-s stale-guard margin and the 24-h
`repeat` window (D13, D17, D44, D53).

### 6.2 Messages

For each message the run first writes the helper (with `told`), then sets the variables `recovery_event` (`limit`,
`dead`, `stop`, `recovered`, `repeat`), `recovery_title`, `recovery_message`, `attempts` (*n*), `cause`
(`over-current` or `overheat`) and `heater` (the switch's friendly name), and runs `notify_actions` with
`continue_on_error` (D43). Order within the run: the helper write, then the persistent notification's create or
dismiss, then anything else, and **`notify_actions` last**. A notify action that raises `ServiceNotFound` ends the
**run** (`continue_on_error` re-raises it), and that is harmless only because it is the run's last action and the
helper already holds the transition (review N5).

One persistent notification per instance (id `hot_tub_recovery_<instance>`, the cabin lock's pattern, D24): created
at `limit` and at `dead` (the latest text replaces the earlier one), dismissed at `recovered` and at `stop`. `repeat`
does not create one. The helper guard's notification (`…_helper`, D40) is separate.

| Event | When | Text (English, as the cabin lock's) |
|---|---|---|
| `limit` | the attempt-limit-th failure, once | "{heater}: {cause} — {n} restarts failed. Trying again every {slow_retry} min until it works. To end it, set {helper} to {"p":"idle"}; turning the automation off only pauses it." |
| `dead` | first time an episode finds the node unreachable, once | "{heater}: {cause}, but the Z-Wave device does not answer. Recovery is paused until it is back, and then it switches the heater on again. To end it, set {helper} to {"p":"idle"}; turning the automation off only pauses it." |
| `stop` | episode cancelled, only if `limit` or `dead` was told | "{heater}: switched off, so recovery has stopped." |
| `recovered` | success, only if `limit` or `dead` was told | "{heater} has run for {hold_window} min without a fault after {n} restarts." (D54; Q5.a1) |
| `repeat` | the max(`attempt_limit`, 2)-th episode within 24 h, once per window (D61) | "{heater}: {k} faults in the last 24 h. Something keeps tripping it." (counted at each episode start, cancelled ones and ones that reached the limit included; review N8) |

There is no early "back on" note: Q5.a1 (card decision 5) chose one message after an hour without a fault.

An episode that recovers before the limit sends **nothing** (A2). Every transition writes the helper, with the
outcome code `r`, so the helper's history in the recorder is the record of every attempt, silent ones included
(D25, D51). Traces are not the record: the per-minute tick fills them (`stored_traces` stays at the default).

### 6.3 Automation settings

`mode: single`, `max_exceeded: silent` (D1). Triggers: each fault sensor `from: "off"` `to: "on"` (ids `oc`, `oh`),
the heater switch `from: "on"` `to: "off"` (id `off`), `wanted_entity` `from: "on"` `to: "off"` (id `unwanted`),
`node_status_sensor` `to: "alive"` (id `alive`), the heater switch and `wanted_entity` `from: "off"` `to: "on"`
(ids `rearm_heater`, `rearm_wanted`; they end a hand stop, D57), and `time_pattern` `minutes: "/1"` (id `tick`). The
`from:` filters
mean that an entity coming back from `unavailable` fires none of them (D35). An empty optional input gives a trigger
with `entity_id: []`, which validates and never fires (D41).

## 7. The W-9 seam

The coming thermostat (W-9, parked) will decide whether the heater should be on. This blueprint must never decide
that itself (*controller's proposal*):
- With `wanted_entity` set, *wanted* is that entity. Recovery starts only while it is `on`. An `off`, by trigger or
  read at any tick, cancels the episode (R5). The attempt checks it at R3 and again just before its only `turn_on`
  (D42).
- The blueprint switches the heater **off and back on** only inside an attempt, to restore the wanted state after a
  trip. It never turns on a heater that is off and wanted for any reason other than recovery: a heater that is off
  without a fault is the thermostat's business.
- When the thermostat lands it sets `wanted_entity` on this instance. Nothing else here changes. If W-9 turns the
  heater off while a fault is latched and later wants it on, the fault still reads `on` (it was never cleared), so
  the next tick starts a new episode (R1, tick path) and recovery runs. A cancel writes a normal idle, so this path
  is unchanged by D57. **After his hand stop** (`{"p":"idle"}`, D57), the tick does not start that episode while the
  fault reads `on` and nobody switches the heater on. W-9 switching `wanted_entity` (or, without it, the heater) `off` →
  `on` ends the stop, and the next tick starts the episode, so recovery runs.
- **Note for W-9** (re-review b3; no behaviour change now): with `wanted_entity` set, only *Wanted*'s `off` → `on`
  ends a stop, not his own heater `off` → `on` (test A1w pins it). A thermostat that keeps wanting heat through a
  cold spell never gives an `off` → `on`, so after his stop and his fix by hand, recovery stays off until the
  thermostat cycles or the faults read `off`. Accepting either trigger costs nothing (with *Wanted* `off` the normal
  idle starts no episode). `wanted_entity` stays empty at deploy (§9.1), so W-9's own review decides.

## 8. Tests

The harness is the repo's (real HA core through `pytest-homeassistant-custom-component`, frozen clock). The tests
live in `tests/hot_tub/` (`test_01_…`), as the motion blueprint's do in `tests/motion_lights/`, because
`test_30`–`test_32` are taken (D31).

**`FakePuck`** registers `switch.turn_on`/`turn_off` for the heater and the reboot switch and `button.press` for the
clear buttons, and records every call with a timestamp. It mirrors the device as seen on 1 Dec. A trip sets the
fault sensor `on` and leaves the switch `on`. While latched, the fault is re-sent every 30 s (it is set `on` again 30 s
after a clear), and the reboot write ends the latch, unless the fault's flag `latch_survives_reboot` is set (the
V2/V6-negative case, used by T37; review N6). A `trips_on_switch_on` counter makes the next *k* switch-ons trip
after a given delay. `dead()`/`alive()` set the node status sensor. A dead node has two modes: **raise** (every call
raises `HomeAssistantError`, as zwave_js does, never a plain `Exception`, which `continue_on_error` would re-raise) and
**silent** (calls return and change nothing). It can also make the switch `unavailable`.

Each test names the mutations it must kill. The plan adds a mutation list for this blueprint, as
`scripts/mutation_check_motion.py` does for the motion blueprint, and adds it to `tests/test_32_mutation_check.py`
(D56). Every pause is checked against the tick: an action due at *t* happens in [*t*, *t* + 60 s).

| # | Test | Must kill |
|---|---|---|
| T1 | **Happy path, over-current.** Heater on, trip. No call before `cooloff_over_current`. Then exactly: reboot off, reboot on, settle, clear, 35-s latch check, heater off, gap, heater on, in that order. Fresh `on`, no trip in watch and probe → helper `idle`, `r` history `held`. No message | M1 drop the reboot; M2 clear before the reboot; M3 attempt before the cool-off; M4 heater only `turn_on` (no off) |
| T2 | **Heater off at the trip** (switch `off` for > 10 s). No call to anything, ever (advance 2 h). Helper stays `idle` | M5 drop the wanted condition in R1 |
| T3 | **One re-trip in the watch** → next attempt `quick_retry` after the failure; it succeeds | M6 the first failure uses `backoff` |
| T4 | **Two failures** → the third attempt comes `backoff` after the second failure, not earlier | M7 every failure uses `quick_retry` |
| T5 | **Limit.** Every attempt trips. Exactly one `limit` message, at failure 3. Attempt 4 is `slow_retry` after failure 3, attempt 5 another `slow_retry` later. Still one message after attempt 5 | M8 message at every failure; M9 limit off by one (`>` for `≥`); M10 `slow_retry` not applied |
| T6 | **Recovered after the limit.** Attempt 4 holds → exactly one `recovered` message after the hold window (60 min), none before; the persistent notification is dismissed | M11 no recovered message; M12 recovered message sent at the watch end instead of after the probe |
| T7 | **Silent recovery.** Attempt 2 holds → no message of any kind | M13 recovered message without a prior `limit`/`dead` |
| T8 | **Overheat cool-off.** Overheat trip → first attempt not before `cooloff_overheat` (10 min) | M14 overheat uses the over-current cool-off |
| T9 | **Fault still on after the reboot.** The fake's overheat stays `on` and there is no clear button for it. The attempt fails at step 3 (`r` = `fault`) and the heater is **not** switched on (only the reboot and clear calls) | M15 drop the step-3 check |
| T10 | **Trip in the probe.** The attempt passes the watch, then trips at 3 min → counts as failure *n* with the R9 schedule; helper `wait` | M16 success at the watch end (no probe) |
| T10b | **Recover-trip cycle.** Every attempt passes the watch and trips 30 min later → *n* keeps counting, one `limit` message at failure 3, then hourly. No `recovered` message | M38 `hold_window` short (5 min): each cycle ends the episode and *n* restarts, so the limit is never reached |
| T11 | **Dead node at the due time.** The node is dead when attempt 2 is due: no heater, reboot or clear calls while dead (advance 3 h); one `dead` message; the node becomes alive → the attempt runs within 60 s, *n* continues | M17 attempt while dead; M18 `dead` message every tick; M19 *n* reset on resume |
| T12 | **Unavailable switch** (driver restarted while the node is dead): same as T11 with no node status sensor configured | M20 reachability ignores `unavailable` |
| T13 | **Restart in `wait`.** Seed the helper through HA's `RestoreStateData` load (W-10 pattern) with `p: wait`, `due` in 2 min; start HA → the attempt runs at the first tick after `due` | M21 a start-time reset (a start trigger, or the first tick after load writing `idle`) |
| T14 | **Reload in `try`.** `automation.reload` during the watch → after the stale guard the next tick counts the failure (`r` = `stale`) and schedules R9 | M22 R12 removed (stuck in `try`) |
| T15 | **Manual off in `wait`.** Switch `on` → `off` 5 min after the trip (later than the grace), no fault follows → `idle`, no further calls, no message (nothing told); with `limit` told → one `stop` message | M23 R5 removed; M24 `stop` sent although nothing was told |
| T16 | **Trip grace.** The fake reports the switch `off` 2 s **before** the trip → episode starts (wanted). The device's own `off` report 3 s **after** the trip does not cancel it | M25 grace removed from R1; M26 grace removed from R5 |
| T17 | **`wanted_entity` set.** Entity `off`, switch `on`, trip → no episode. Entity `on` with a latched fault → the tick starts an episode. Entity → `off` during the wait → cancel. Entity → `off` during steps 1–3 → no `turn_on` at step 4 | M27 ignore `wanted_entity`; M28 step 4 switches on without re-checking |
| T18 | **Missed trip.** Helper `idle`, fault already `on`, switch reads `on`, no trigger → the next tick starts an episode (R1) | M29 the tick does not start episodes |
| T19 | **Unusable helper**, the corpus `not json`, `unknown`, empty, `[]`, `42`, `{"p":"wait"}` (no `due`), `{"p":"bogus"}` → each treated as `idle`, one warning, no exception. `{"p":"idle"}` (no `k`/`k0`) is **usable**: no warning, `k` = 0 | M30 no fallback (template error); M61 only parse errors fall back (wrong shapes do not) |
| T20 | **Raising `turn_on`.** The fake raises `HomeAssistantError` on the heater's `turn_on` only (the `off` worked) → the run completes, the switch reads `off`, `r` = `notup`, the next attempt is scheduled; no unhandled error | M31 drop `continue_on_error`; M39 success judged by the fault sensors only |
| T21 | **Reboot switch already `on`** (as at Hytta since 1 Dec) → still off then on (two calls) | M32 only `turn_on` |
| T22 | **No optional inputs** (all `[]`) → the blueprint loads on the harness, and the attempt is just latch check, off/on and watch | M33 template errors on empty inputs; M62 an optional entity defaulting to `""` (fails validation) |
| T23 | **Overheat failure pause.** An overheat trip in the watch of attempt 1 → the next attempt is ≥ `cooloff_overheat` later, not `quick_retry` | M34 R9 ignores the cause |
| T24 | **Single run.** Trips and ticks during an attempt start no second run: the automation's `current` attribute stays ≤ 1 throughout (the killer). Traces of dropped triggers, marked `failed_single`, are allowed | M35 `mode: queued`, `parallel` or `restart` |
| T25 | **Fault cause precedence.** Both sensors `on` → `c` = `oh` and the 10-min cool-off | M36 `oc` wins |
| T26 | **Defaults are his numbers.** Parse the blueprint: the defaults in §6.1 and `min_version` 2026.10.0 | M37 any default changed |
| T27 | **Node back after a power cut.** Episode in `dead`; the switch and the fault sensor go `unavailable`, then come back as switch `off` and fault `on` (power-failure state) → no `stop` message, no cancel, `tt` unchanged by the return; the next tick runs the attempt, which switches the heater on | M40 the switch trigger without `from: "on"` (cancels); M41 the fault trigger without `from: "off"` (`tt` moves) |
| T28 | **Trips during `wait`.** An over-current repeat during `wait` changes nothing; an overheat during `wait` sets `c` = `oh` and moves `due` to ≥ now + 10 min. The device's own `off` 3 s after a later trip in `probe` does not cancel | M42 R5b missing; M43 the grace measured from `t0` instead of `tt` |
| T29 | **Fault still on at the end of the hold window** (it came back as `unavailable → on`, no trigger) → failure, not success | M44 R10 without the fault check |
| T30 | **Node dies at the attempt's first command**, twice: (a) every call raises `HomeAssistantError`; (b) every call silently does nothing. The switch keeps its stale `on`; the node status goes `dead` after the first call. Expect never `probe` or `idle`, `r` = `dead`, no `recovered`, one `dead` message; when `alive`, the next attempt runs and holds | M45 success judged on the switch's state without freshness or reachability |
| T31 | **Node dies during `probe`**, then returns with the switch `off` after `due`. Expect no decision while dead (R10u), no message; on return R10f, and the next attempt switches the heater on | M46 R10 without the reachability and switch checks |
| T32 | **Manual off 20 s into the watch**, no fault follows → cancel; no later `turn_on`; helper `idle`, `r` = `cancel` | M47 the watch ignores the switch |
| T33 | **`wanted_entity` → `off` during the watch** (the trigger is dropped by `mode: single`) → the attempt may hold, but the first tick after it cancels; no further reboot or `turn_on`. Also from `probe` and from `dead` | M48 R5 by trigger only; M54 cancel only from `wait` |
| T34 | **No grace on the tick path.** HA starts at hh:mm:55 with the switch `off`, the fault latched `on`, no `wanted_entity` → the tick at hh:mm+1:00 starts no episode | M49 the grace on the tick path |
| T35 | **Helper with max 100** → no device call ever, the `…_helper` notification present, no per-minute log line | M50 the helper guard removed |
| T36 | **Missing helper** (entity id that does not exist) → same as T35 | M50; M52 a warning logged at every tick |
| T37 | **Latch check.** A heat alarm the device still holds across the reboot (`latch_survives_reboot`), with an idle button in `clear_buttons`: the clear sets it `off`, the fake re-sends it 30 s later → the attempt fails at step 3 and the heater is never switched on | M53 the check 2 s after the clear (draft 2) |
| T38 | **Notify fails.** `notify_actions` calls a service that does not exist; a second variant raises `HomeAssistantError`. The limit transition is in the helper (`told` has `limit`), attempts continue on schedule, the message is not repeated, no tick errors, and the persistent notification exists although the notify failed; at R10 with a failing notify it is dismissed | M51 the notify before the helper write; M66 the persistent notification after the notify |
| T39 | **Recovered after only `dead`.** An episode goes `dead` (message), returns, and holds → one `recovered` message | M55 `recovered` requires `limit` |
| T40 | **Persistent notification.** Created at `limit` and at `dead` with the §6.2 text (including the stop hint), dismissed at `recovered` and at `stop`; none for a silent recovery | M56 never created; M63 not dismissed at `stop` |
| T41 | **Message variables.** `notify_actions` records its variables: `recovery_event`, `recovery_message`, `attempts`, `cause` and `heater` hold the expected values for `limit` and `recovered` | M58 a variable missing or wrong |
| T42 | **Repeat trips.** Three episodes within 24 h, each recovering silently → one `repeat` message at the third, none at the fourth; a trip 24 h after `k0` starts a new window | M57 no counter; M64 a `repeat` message at every episode past the threshold |
| T43 | **Off before the fault (two-sided grace).** In `wait`, the switch reports `off` 4 s **before** an overheat trip → no cancel; the trip updates `c` (R5b) | M60 cancel without waiting `trip_grace` for a fault |
| T44 | **The reboot's late `off`.** An attempt that ends `notup` (D60; draft 4 said a step-3 failure); the device's `off` (from the reboot) arrives 6 s after the attempt ends, in `wait` → no cancel | M59 no `te` grace |

## 9. Deployment and acceptance at Hytta

Deploying needs his direct go (Chim). The node was dead on 5 Dec (§2.4). Deploy only when it is alive again, or the
acceptance steps that switch the heater must wait.

**Deploy** (the cabin lock's procedure: back up, install, `check_config`, restore both and stop on any error,
otherwise reload):
1. Preflight, read-only: HA version, the entities of §9.1 exist, the node is `alive`.
2. Install `automation/hot_tub_heater_recovery.yaml` under `/config/blueprints/automation/jmgiaever/`.
3. Create the helper `input_text.hot_tub_heater_recovery` (name "Hot tub heater recovery", **max 255**, mode text, no
   initial value) through the helper storage collection (the same websocket call the UI makes). Read back its `max`.
4. Enable `button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status` (an entity-registry change,
   covered by the deploy go; Q4.a1, D45). **This reloads the whole Z-Wave JS config entry 30 s later**
   (`EntityRegistryDisabledHandler`, `RELOAD_AFTER_UPDATE_DELAY`): every Z-Wave entity at Hytta, the door lock's
   included, goes `unavailable` and comes back. The deploy go must cover that. Wait until the hot tub entities are
   back before S1, or S1's posted state can be overwritten mid-check (review N7).
5. Run acceptance step S1 (the simulation preflight) **before** the instance exists.
6. Add the instance to `automations.yaml` with the §9.1 inputs, or with the test inputs if S1 failed (D46),
   `check_config`, `automation.reload`.

### 9.1 Hytta inputs

| Input | Value |
|---|---|
| `heater_switch` | `switch.ground_floor_hot_tub_heating` |
| `over_current_sensor` | `binary_sensor.ground_floor_hot_tub_heating_over_current_detected` |
| `overheat_sensor` | `binary_sensor.ground_floor_hot_tub_heating_overheat_detected` |
| `clear_buttons` | `button.ground_floor_hot_tub_heating_idle_power_management_over_current_status`, `button.ground_floor_hot_tub_heating_idle_heat_alarm_heat_sensor_status` (Q4.a1) |
| `reboot_switch` | `switch.ground_floor_hot_tub_heating_device_reboot` |
| `node_status_sensor` | `sensor.ground_floor_hot_tub_heating_node_status` |
| `wanted_entity` | `[]` until W-9 |
| `state_helper` | `input_text.hot_tub_heater_recovery` |
| `notify_actions` | his phone through the notify script or service the cabin lock's instance uses (the deploy reads it from `automations.yaml`) |
| timings | the defaults |

### 9.2 Acceptance

A trip is simulated by writing a fault sensor's state with `POST /api/states/<sensor>` (`on`). The attempt itself is
real: it reboots the puck and switches the heater off and on, as he does by hand. The review found (from upstream
zwave-js source, not tested) that the Z-Wave "Idle" button probably does **not** reset a state posted over REST,
because the driver never saw the trip. If so, step 3 would see the posted `on`, fail without switching on, and leave the
heater off at the cabin in December. Hence S1, and the test instance as a fallback (D46).

**Every step from S3 on starts from the helper reading `{"p":"idle",…}` and every simulated sensor back at `off`**
(D47). After each step, check that the heater switch reads `on` with power when the tub calls for heat. If it does not,
switch it on before going further.

| # | Step | Expected |
|---|---|---|
| S1 | **Agent:** simulation preflight, before the instance exists. Post `on` to the over-current sensor, press its idle button, and record whether HA returns it to `off`. If it does not, post `off` | Either outcome is recorded. If HA returned it to `off`, S3–S9 run on the real instance. If not, they run on a **test instance**: its `over_current_sensor` is a template binary sensor backed by an `input_boolean`, `clear_buttons` is a template button that turns that boolean `off`, `overheat_sensor` is empty (`[]`), and the heater, reboot switch and node status are the real ones. After S9 the instance gets the real sensors (S11) |
| S2 | **Agent:** after the deploy, check the automation, the helper and the log | instance `on`; helper `{"p":"idle",…}` with `max` 255; no repair issue, and no blueprint or template error in the log |
| S3 | **Agent:** simulate an over-current trip with the heater on and the node alive | attempt after 60–120 s; read the trace at once (later traces push it out within minutes), or the reboot and heater switches' logbook: reboot 0 → 1, clear, the 35-s latch check, off, on; a fresh `on`; helper `probe` with `r` = `held`, then `idle` 60 min after the attempt; no message |
| S4 | **Agent:** switch the heater off (his OK, about 2 min), wait 30 s (more than `trip_grace`), simulate a trip | no call in the trace; heater stays off; helper `idle`. Post the sensor `off` **before** switching the heater back on, so the switch-on starts no episode (D6) |
| S5 | **Agent:** simulate a trip, then `automation.reload` while the helper is in `wait` | the attempt runs at the first tick after `due`, as in S3. Let the episode reach `idle` (60 min) before S6 |
| S6 | **Agent:** simulate a trip; reload during the attempt's watch | at most the stale guard (`reboot_settle` + 35 s + `toggle_gap` + `watch` + 120 s) plus one tick after the attempt started, a tick writes `r` = `stale`; the next attempt runs `quick_retry` (1 min) later. Let it reach `idle` |
| S7 | **Agent:** simulate a trip, and a re-trip in the watch of attempts 1–3 (post `on` after each switch-on) | pauses ≈ 1 and ≈ 10 min; one `limit` message after attempt 3; helper `wait` with `due` ≈ +60 min; the persistent notification is present |
| S8 | **Him:** the `limit` message from S7 arrives on his phone and reads clearly, including how to stop it | (yours) |
| S9 | **Agent:** let attempt 4 run without a simulated trip | one `recovered` message 60 min after attempt 4; persistent notification dismissed; helper `idle` |
| S10 | **Him:** the `recovered` message arrives on his phone | (yours) |
| S11 | **Agent:** only if S1 failed: point the instance at the real sensor and the real idle button, reload, and repeat S2 | as S2; the test helpers are deleted |

Not acceptance steps: a real over-current trip and a real dead-node episode. Both are recorded as follow-ups on the
card, to be checked from the **helper's history** (`r` codes) and the heater and reboot switches' logbook the first
time they happen (D51).

## 10. Decisions record

| # | Decision | Reason |
|---|---|---|
| D1 | **Approach A: one automation blueprint, one `input_text` helper per instance, a per-minute tick. `mode: single`, `max_exceeded: silent`** | His Q3 pick. Single: an attempt is a critical section (reboot, toggle, watch) and must not overlap a second run. Triggers dropped during an attempt are not all recovered by themselves: faults are caught by the attempt's watch, scheduling by the next tick, and the cancels by the watch's own `off` wait and the ticks' re-reading of `wanted_entity` (D42). *Rewritten in draft 4 (review N12)* |
| D2 | **The helper is an `input_text` holding a JSON object, created with max 255** *(my call)* | One helper, as he picked. One `set_value` writes the whole episode at once, so a restart can never see half an update (two helpers, e.g. `input_datetime` + `input_number`, could). `input_text` restores its last state (§2.5). JSON is readable on a dashboard and parsable with `from_json`. The longest object is about 180 characters (draft 4, review N12); the UI's default max of 100 is too short |
| D3 | **Timestamps are integer Unix seconds** *(my call)* | Timezone-free and DST-free. Compared with `as_timestamp(now())` |
| D4 | **An unparsable helper means `idle`, with one `system_log` warning** *(my call)* | A hand edit or a corrupt restore must not wedge the automation in a template error. Falling to `idle` is safe: a latched fault is re-detected by the tick (D6) |
| D5 | **Wanted without `wanted_entity`, on the trigger path = the switch reads `on`, or reads `off` with `last_changed` at most 10 s before the trigger (D48: trigger path only). An `off` within 10 s after `tt` or `te` is the device's own and does not cancel; an `off` that is not followed by a fault within 10 s is his (D49, D50)** *(my call)* | *Controller's proposal*: recover only if the heater was on when it tripped. At Hytta the switch keeps reading `on` (§2.2). Other devices may report the relay off together with the alarm, in either order. 10 s covers that without treating a deliberate off as a trip. *Draft 4 (review N12): the bold text no longer says `t0`* |
| D6 | **The tick also starts an episode when idle, a fault reads `on` and the heater is wanted** *(my call)* | Covers a trip during a restart (the device re-sends every 30 s, but HA records no change on 6 ⇒ 6), a trip while the automation was off, and a heater switched on by hand or by W-9 while the fault is latched (§7) |
| D7 | **When both faults read `on`, the cause is overheat** *(my call)* | The more cautious timings win |
| D8 | **The reboot is written as 0 then 1 (`turn_off`, `turn_on`) at every attempt** *(my call)* | The switch keeps reading `on` after a reboot (§2.1). On 1 Dec the attempt that held wrote 0 then 1. Whether a bare second 1 reboots is unverified, and writing 0 ("Idle") does nothing to the device |
| D9 | **Order: reboot, settle, clear, check, off, gap, on. His spoken order was clear → reboot → toggle** *(my call, from the evidence)* | While latched the device re-sends over-current every 30 s until it reboots (§2.2). A clear before the reboot can be undone by the next repeat and then read as a re-trip. His successful second attempt also cleared first, but its repeats had already stopped at the first reboot. The order differs from his words in timing only: all three of his steps run, each one once |
| D10 | **The heater is switched off, then on (`toggle_gap` 3 s), never only on** | The trip leaves the switch reading `on` with the relay open (§2.2). His words: "toggle it off and on". A bare `turn_on` on a switch HA thinks is on may not close the relay |
| D11 | **If a fault sensor reads `on` at the latch check, 35 s after the clear, the attempt fails without switching on** *(my call; amended in draft 3, review I5)* | Anti-goal A4. The clear is local (§2.1): a sensor that has a clear button reads `off` at once, and a device that still holds the fault re-asserts it only at its next 30-s repeat. Draft 2's check 2 s after the clear could therefore see only sensors without a clear button. Waiting 35 s makes the check mean "the device re-asserted" for every sensor (D44) |
| D12 | **Watch 60 s, then a probe until `hold_window` after the attempt started; a trip in either counts as a failure** | His "check within 30 or 60 seconds" and "triggered again within a few minutes of starting". The 1 Dec re-trip came after 27 s |
| D13 | **The tick is the only clock for pauses of a minute or more; the attempt's seconds-long waits (`reboot_settle`, the 35-s latch check, `toggle_gap`, the watch) run inside the run. A due time *t* is acted on in [*t*, *t* + 60 s)** *(my call)* | One path for every scheduled step, so restart behaviour is the same for all (§5.5). The cost is up to 60 s of extra pause, which is well within his "about". Seconds-long waits cannot be resumed after a restart anyway, and R12 covers losing them |
| D14 | **Failure 1 → `quick_retry` (1 min); failures 2 to limit−1 → `backoff` (10 min); from the limit on → `slow_retry` (60 min)** | His sequence (card details 3–5) and Q2.a1. My reading of "triggered again within a few minutes of starting" is that every failure after the quick retry backs off. A trip inside the probe counts like one in the watch |
| D15 | **`attempt_limit` default 3, range 1–10** | His "three or five"; the controller's Q2 used 3 and he did not object |
| D16 | **After the limit: one message, then attempts every `slow_retry` without end, while the node is reachable** | Q2.a1 "Message, then retry hourly until it works". A freezing tub is worse than a puck rebooted once an hour |
| D17 | **The `try` phase carries a stale guard: `st` + `reboot_settle` + 35 s + `toggle_gap` + `watch` + 120 s. A tick past it counts the attempt as failed (`r` = `stale`)** *(my call; the 35 s added in draft 3)* | A restart or reload kills the run, possibly with the heater off. Counting it as a failure keeps the schedule bounded and the limit honest even if HA crashes during every attempt |
| D18 | **Unreachable = switch `unavailable`/`unknown`, or `node_status_sensor` reads `dead`** | §2.1: the entities stay available while the node is dead, so the switch alone cannot tell. The node status sensor is optional to keep the blueprint generic |
| D19 | **Dead: no attempts and no retries; one `dead` message per episode; resume at the next tick once reachable, keeping *n*** | *Controller's proposal* ("a dead Z-Wave node gets no retries, he gets a message instead, and recovery resumes when the node is alive again"). Keeping *n* stops a flapping node from resetting the limit. The `alive` trigger only makes the resume prompt; the tick alone would also do it |
| D20 | **`wanted_entity` is the W-9 seam; empty means the switch decides (D5)** | *Controller's proposal*: the thermostat will own the heater's wanted state, and recovery restores it, never forcing `on` on its own authority |
| D21 | **Cancel (R5): in `wait`, `probe` or `dead`, the heater switch going `on` → `off` that is not an own `off` and is not followed by a fault within `trip_grace`; or `wanted_entity` going or reading `off`. Inside `try` the attempt watches the `off` itself (D42). Known gap: without `wanted_entity`, an `off` during steps 1–3 (~45 s) is overridden, and an `off` while HA is down or reloading is not seen** *(my call; restated in draft 3, review I1)* | Anti-goal A1. During steps 1–4 the blueprint cannot tell its own `off` from his. Draft 2 named only the 3-s gap; the review showed the whole attempt was blind, which D42 fixes for the watch |
| D22 | **Over-voltage is out of scope** *(my call)* | He named over-current and overheat. Over-voltage is a mains condition that a reboot does not fix. A restart into it only stresses the relay |
| D23 | **At most one `limit`, one `dead`, one `stop` and one `recovered` message per episode. `stop` and `recovered` are sent only after a `limit` or `dead` message** *(my call)* | Anti-goal A2. He asked to hear about failures; if he was never told, a recovery or a cancel needs no message |
| D24 | **Messages go through a `notify_actions` action input plus one persistent notification, until W-7 exists** | Brief; the cabin lock's pattern (`notify_actions`, `continue_on_error`). W-7 (the unified notification blueprint) is parked |
| D25 | **No logbook lines; the helper's recorded history, with the outcome code `r`, is the record** *(my call; reason restated in draft 3, review m3)* | Every transition writes the helper, so its history shows every attempt and why it ended, silent ones included (A2). Traces cannot be the record: the per-minute tick pushes an attempt's trace out within the stored limit. `logbook.log` would add a second record of the same facts |
| D26 | **Overheat recovers automatically; the first attempt waits `cooloff_overheat` (10 min), and every overheat failure waits at least that long** | Q1.a1. The "at least" for later failures is *(my call)*: a heater that just overheated again needs the long cool-off too |
| D27 | **One instance per device; only the heater at Hytta now** | *Controller's proposal* (the filter puck never tripped). The blueprint is generic |
| D28 | **The episode ends after a probe of `hold_window` (60 min) from the attempt's start, not at the watch end** *(my call on the length; changed after the builder check)* | His "triggered again within a few minutes" must belong to the same episode, keep *n* and back off. The builder check found that a short probe (draft 1: 5 min) lets a heater that trips again every 10–30 min loop forever without a message: each episode "recovers" before the limit. The 1 Dec loads (1673 W tripped, 1652 W held) make that cycle plausible. A recover-trip cycle inside the window reaches the limit because trips in the window keep *n* (review m8). Cycles longer than the window are D53's |
| D29 | **The heater is switched on only inside an attempt** | W-9 seam (§7) and A1 |
| D30 | **Acceptance simulates trips by writing the sensor's state over REST; the attempt itself runs for real. Whether the Z-Wave idle button resets a REST-posted state is tested first (S1), with a test instance as the fallback (D46)** *(my call; amended in draft 3, review I7)* | Nobody wants to provoke a real 8-A over-current. Draft 2 assumed the clear writes the posted state `off`; the review found in upstream zwave-js that it probably does not (the driver never saw the trip) |
| D31 | **The tests live in `tests/hot_tub/`; a `FakePuck` reproduces §2.2 (latched 30-s repeats, the switch stays `on`, the reboot ends the latch) and raises `HomeAssistantError`, with a silent-failure mode for a dead node** *(my call; amended in draft 3, review m4, m5)* | The repeats make T37 meaningful. A plain `Exception` would be re-raised by `continue_on_error` and test the wrong thing |
| D32 | **No HA restart is part of acceptance; `automation.reload` stands in for it (S5, S6)** *(my call)* | Both kill the run and both restore the helper (a reload does not even need the restore). A cabin restart is disruptive, and T13 covers the restore path on the harness |
| D33 | **The blueprint's `min_version` is the harness's (2026.10.0)** *(my call)* | It is tested only there. Hytta's 2026.11.1 is newer |
| D34 | **An attempt succeeds only with no fault in the watch, a reachable node and a fresh `on` (D38); power is not a criterion** *(my call; after the builder check, tightened in draft 3)* | Without a switch check, a heater `turn_on` that raises would count as a success and leave the heater off for good. Power cannot help, because the tub's thermostat leaves the heater at 0 W for minutes at a time (§2.2) |
| D35 | **The fault triggers have `from: "off"`, the switch's cancel trigger `from: "on"`. A node coming back after a power cut or driver restart neither trips nor cancels; inside an episode the attempt restores the heater** *(my call; after the builder check)* | An `unavailable → off` is the puck's power-failure state, not a person switching off, and must not send a false "switched off" message. The episode exists because the heater was wanted, so restoring it is recovery's job (§3 non-goal amended: the power-failure state rules only outside an episode). A fault that comes back `on` is read by the tick (D6, R10) |
| D36 | **A trip during `wait` or `dead` updates `tt`; an overheat also sets `c` = `oh` and, in `wait`, postpones `due` to at least now + `cooloff_overheat`** *(my call; after the builder check)* | The cautious timing wins (D7, D26), and the grace (D5) follows the latest trip, so the device's own `off` after a later trip does not cancel |
| D37 | **The probe's end also checks the fault sensors: a fault reading `on` then is a failure** *(my call; after the builder check)* | A fault that came back as `unavailable → on` fires no trigger (D35), and must not be declared a success |
| D38 | **"Fresh `on`": the switch reads `on` with `last_changed` later than the attempt's `turn_off`. R7 needs a fresh `on`, no fault and a reachable node; an attempt that ends unreachable counts and goes to `dead` (R6d)** *(review C1, accepted)* | A command the node never gets leaves the switch's stale `on` (§2.1), and zwave-js marks a node dead only after a command fails. So a node that died with the power after the trip looks `alive` at R3 and `on` at the watch's end. The local clear still works, and draft 2 would have declared it recovered with the heater unpowered: a silent permanent stop in a cold spell. Only a node that answered both commands produces the off → on change |
| D39 | **R10 decides only when the node is reachable: reachable, no fault, switch `on` → success; reachable, switch not `on` → failure (R10f); unreachable → no decision and no message until reachable (R10u)** *(review C1, accepted; "no message" is my call)* | A node dying during the probe must not be "recovered". It must not cost a reboot either, if the heater runs. The puck goes dead often while the heater works (§2.4: 4–5 Dec), so a message would be noise. R10f is also how a power return mid-episode restores the heater (D35) *Draft 4 (review N4):* one `dead` message in R10u if `limit` was told, since he was promised hourly attempts. After a return, a switch reading `on` is trusted because the puck reports its relay state when it comes back; §2.2 shows that for a reboot (`off` 7 s after the write), not yet for a power return (a follow-up for the first one) |
| D40 | **Helper guard at every run (missing, `unavailable` or `max` < 255 → one fixed-id persistent notification, no device call, no log line), and a read-back after every write (mismatch → stop with an error before any device command)** *(review I3, accepted)* | `input_text.set_value` drops a too-long value with only a warning (verified on both versions). With the UI's default `max` of 100 the first `try` write is dropped, and every tick would start a new attempt with *n* stuck at 0: a reboot every 2 min with no limit and no message. That breaks A3 |
| D41 | **Optional entity inputs default to `[]`; optional steps are `if:`/`choose`; no action-level `enabled:` templates** *(review I4, accepted)* | A state trigger with `entity_id: ""` fails validation even when disabled (the review ran the schema). `[]` validates and never fires. Draft 2's "the cabin lock's `enabled:` templates" do not exist there; its optional entities are lists with `[]`. Action-level `enabled:` templates render without run variables on 2026.10.4 and with them on 2026.11.1, so the harness and Hytta would differ |
| D42 | **The watch also waits for the heater's `on` → `off` (his `off` → cancel, unless a fault follows within the grace). With `wanted_entity` set: every tick in `wait`/`probe`/`dead` cancels when it reads `off`, R3 and step 4 check it, and its trigger has `from: "on"`** *(review I1, accepted)* | `mode: single` drops both cancel triggers during an attempt. Draft 2 then read his `off` as a failed attempt and switched the heater on again a minute later, which is anti-goal A1. `from: "on"` keeps a template `wanted_entity` coming back `unavailable → off` from cancelling **Known limit (my call, review N3; the alternative was to cancel only on an `off` with a user or parent context):** a device-originated `off` with no fault (for example a relay that refuses the `on` on a device with optimistic reports) cancels the episode and leaves the heater off, with a `stop` message only if something was told. The re-review says the Shelly at Hytta uses Supervision, which makes this unlikely there (not checked by me). I kept the simpler rule because the context rule would override an `off` from the puck's own button, which he may use at the tub |
| D43 | **Every transition writes the helper before its message; messages are best-effort** *(review I6, accepted)* | `continue_on_error` re-raises `ServiceNotFound` (`helpers/script.py:140-147`). A renamed notify service would otherwise abort the run before the write, and R12 would re-send the limit message and abort again every minute |
| D44 | **Step 3 waits 35 s (fixed) after the clear before it checks the faults** *(review I5; my call)* | Longer than the device's 30-s repeat of a fault it still holds (§2.2), so the check means "the device re-asserted", whether or not the sensor has a clear button. It costs 33 s per attempt. A still-latched over-current now fails before the heater is switched on, instead of during the watch |
| D45 | **The heat-alarm idle button goes into `clear_buttons`; at Hytta the deploy enables it** *(review I5; his answer Q4.a1, card decision 4: "Clear it, wait 35 s, then restart")* | With it, an overheat the device has stopped reporting can recover, as he chose in Q1. **The heater is protected whatever HA does with the notification:** per Shelly's documentation the overheat protection switches the puck's own relay off, is always active and cannot be disabled, and the alarm resets only by a power cycle or the puck's own buttons, not by the idle button (§2.1, §2.3). So the clear changes only HA's view. What it cannot tell is whether a puck that is still hot after the reboot will refuse the `on`: **if the puck re-sends a held overheat every 30 s (V6), D44's check catches it before the `on`; if it does not, the attempt switches the heater on, the puck's own protection re-detects the overheat, opens the relay and reports it, and the watch, the probe or the fresh-`on` check fails the attempt.** Either way the relay is never held closed in an overheat by this blueprint. Without the button (his option 2), overheat would recover only if the device idled the alarm itself (V2, unknown) |
| D46 | **Acceptance first tests whether the idle button resets a REST-posted trip (S1); if not, S3–S9 run on a test instance whose fault sensor is a template binary sensor over an `input_boolean`, with a template button as its clear, and the real heater, reboot switch and node status** *(review I7, accepted)* | A posted `on` that the clear does not reset makes step 3 fail and leaves the heater off at the cabin. The fallback keeps every real device command in the test |
| D47 | **Every acceptance step from S3 starts from `idle` with the simulated sensors `off`, and checks the heater afterwards. S4 waits 30 s after the `off` and posts the sensor `off` before switching back on. S6's expectations follow from R12** *(review I7, accepted)* | Draft 2's S3 left a simulated `on` in place, so switching the heater back on started an episode by design. Its S4 assumed a fresh episode while the first part still held the episode in `probe` |
| D48 | **The trip grace applies only on the trigger path; the tick path (D6) needs the switch to read `on` (or `wanted_entity` `on`)** *(review I2, accepted)* | `last_changed` is reset when HA starts and when the node returns. A first tick within 10 s of the switch entity's creation would otherwise read a heater he had switched off as "turned off 4 s ago" and switch it on |
| D49 | **R6 and R8 set `tt` and `c`; an `on` → `off` in `wait`/`probe`/`dead` waits up to `trip_grace` for a fault before it cancels** *(review m1, accepted)* | A device that reports the relay `off` just before the alarm would otherwise cancel the episode, and the alarm would start a new one at *n* = 0, which defeats D28 |
| D50 | **`te`, the end of the latest attempt, is a second reference for the own-`off` grace** *(review m2, accepted)* | After a step-3 failure the reboot's own `off` can arrive in `wait` on a weak mesh (1 Dec: 7 s after the reboot) and would read as his `off` |
| D51 | **Each attempt's outcome is kept in the helper as `r`** *(review m3, accepted)* | The recorder keeps why each attempt ended. The follow-ups for the first real trip and dead-node episode read the helper's history, not traces |
| D52 | **In `probe`, every tick reads the fault sensors; a fault `on` is a trip (R8)** *(review m4, accepted)* | Catches a fault that came back as `unavailable → on` at once, not only at the hold window's end, and gives M41 a killer through T27's `tt` |
| D53 | **A 24-h episode counter (`k`, `k0`) kept in `idle`, counted at each episode start (cancelled and limit-reaching episodes included); one `repeat` message, with a neutral text, when the `attempt_limit`-th episode starts within the window. A missing `k`/`k0` means 0 and now** (the threshold has a floor of 2: D61) *(review m6; my call; text and counting stated in draft 4, review N8)* | A heater that trips every 61–70 min recovers silently every time (each episode ends before the next trip). This bounds that loop to one message a day without changing the episode rules. Draft 3's text ("each one recovered by itself") was not always true |
| D54 | **One `recovered` message, once the heater has run for `hold_window` min without a fault; the text says so. No early "back on" note** *(review m6; his answer Q5.a1, card decision 5: "One message after an hour without a fault")* | Q2 says to message him "when it recovers". The hold window delays the message by an hour, so the text says what it means, and "fixed" then means fixed |
| D55 | **The `limit` and `dead` texts and the README say how to end an episode: set the helper to `{"p":"idle"}`. Turning the automation off only pauses it** *(review m7, N9)* | A dead node cannot report the `off` that R5 needs, and `dead` has no time bound: the next attempt after a return switches the heater on (D35). A paused episode resumes when the automation is turned on again |
| D56 | **The work includes a README section (import badge, inputs, stopping an episode) and this blueprint's mutation list run by `tests/test_32_mutation_check.py`** *(review m8, accepted)* | The house style. Draft 2's "nothing existing changes" was wrong |
| D57 | **A hand-written `{"p":"idle"}` (an idle without `k`, which only a hand edit writes) holds while a fault reads `on` and nobody switches the heater on: the tick path does not start an episode from it. The stop ends (the helper becomes a normal idle, `k` 0, `k0` now) at the first tick at which the fault sensors read `off` (over-current `off`, and overheat `off` when set), or when the heater switch (or `wanted_entity`, when set) goes `off` → `on` after it (triggers `rearm_heater`, `rearm_wanted`). Then the normal idle rules apply: a fault that still reads `on` with the heater `on` starts one normal episode at the next tick (D48). A new trip starts an episode only through its sensor's `off` → `on`** *(amendment 1: plan call P1; plan review m1. Amendment 2: the controller's ruling on re-review A1, option a. Amendment 3: re-review B1)* | As draft 4 specified it, his stop (§5.6, D55) did not hold in exactly the cases the `limit` and `dead` messages are sent for. After a failed attempt the over-current sensor still reads `on` (stale, §2.2) and so does the switch, so the next tick started a new episode (D6); with a dead node that episode went `dead` again and sent `dead` again. **Amendment 1 went too far (re-review A1, reproduced):** after `limit` (or `dead`), his stop, HA's over-current copy still `on` (it goes `off` only at a clear), he switches the heater off and on by hand without the clear, and later the device trips for real. The sensor already reads `on`, so the trip fires no trigger, and the tick saw the stop: no episode, no command and no message, the heater unprotected until someone pressed the clear. Now his `on` ends the stop, the next tick starts one normal episode (D48), which clears the stale copy, and the later trip starts an episode as usual (the plan's A1 tests; mutations A1, A1w). **Why a trigger and not `last_changed`:** the ruling reads "switched on after the stop" as the switch's `last_changed` being later than the helper's. An HA restart writes every state afresh (the helper restores its value with a new `last_changed`, and the Z-Wave entities come later; D48 notes the same reset), so after a stop while the node is dead, a restart would end the stop and start an episode that goes `dead` and sends `dead` again: the loop this decision exists to stop (reproduced on the plan's harness, `['dead', 'dead']`; the plan's restart test and mutation A1r pin it). An `off` → `on` trigger fires for his `on` and W-9's, but not for a restart (no old state) or a node coming back (`unavailable` → `on`). **Why `off` and not "no fault reads `on`" (amendment 3, re-review B1, reproduced):** at HA's start the entity registry writes `unavailable` for every entity not yet loaded (`helpers/entity_registry.py`, `_write_unavailable_states`), so until Z-Wave JS has loaded, the faults read `unavailable`. A tick in that window would end the stop; when the dead node's switch and stale fault come back `on`, the tick would start an episode that goes `dead` and sends `dead` again. Releasing only on `off` keeps the stop through that window, and through a node that goes `unavailable` (the plan's window test and mutation B1 pin it). A fault sensor that never reads `off` again (removed, or stuck `unknown`) then holds the stop until his `on`. **Residual:** an `on` while HA is down, while the automation is off, or during a run (`mode: single`; while a stop holds, runs are ticks of milliseconds) is not seen, and the stop then lasts until the faults read `off` or the next `off` → `on`; the README tells him to switch the heater off and on again once HA is back (re-review b2). **Side effect on §5.5 and §7:** after a hand stop, the tick-path start (the §5.5 idle row, and §7's path where W-9 wants the heater on while a fault is still latched) waits until the switch or `wanted_entity` goes `off` → `on`, or the fault reads `off`. A cancel (R5) writes a normal idle with `k`, so §7's path after a W-9 `off` is unchanged |
| D58 | **An attempt yields to a hand edit: if the helper no longer holds this attempt's `try` object, the run stops with no command and no write. Checked at step 4, before the heater `off`, and again before the outcome write** *(amendment 1: plan call P2)* | Only a hand edit can change the helper during `try` (`mode: single`). Without the check, a stop written during the attempt's ~110 s is overwritten by the outcome, and the heater is switched off and on after his stop |
| D59 | **An idle that ends an episode keeps its outcome: R10 writes `{"p":"idle","r":"held","k":…,"k0":…}`, a cancel `"r":"cancel"`. An idle from an unusable helper (R13) or from D57's rewrite has no `r`** *(amendment 1: plan call P6)* | T1 ("`r` history `held`") and T32 ("`r` = `cancel`") read `r` from an idle helper, while §5.2 wrote idle as `p`, `k` and `k0` only. D51 wants the recorder to show how each attempt ended, and this keeps that true at an episode's end. The longest object stays under 255 |
| D60 | **T44's attempt ends `notup` (the heater's `off` and `on` both fail), not with a step-3 failure** *(amendment 1: plan call P7)* | D49 sets `tt` at a `fault` or `trip` failure, so after a step-3 failure the grace from `tt` already covers the reboot's late `off`, and M59 (no `te` grace) would survive. Only `notup` leaves `tt` at the old trip. T44's intent (a late own `off` in `wait` does not cancel) is unchanged |
| D61 | **The `repeat` message needs at least 2 faults: it is sent when `k` reaches max(`attempt_limit`, 2)** *(amendment 1: plan call P8, the controller's call on plan review I4, option a)* | With `attempt_limit` 1, D53 as written sent "1 faults in the last 24 h. Something keeps tripping it." at the first trip of every day, the noise A2 is meant to prevent. With the floor, a limit of 1 sends it at the second fault in 24 h |

## 11. Left to the builder

- Do not use 2026.11's new blueprint input key `visible:`. The 2026.10 schema rejects it, and `min_version` is
  2026.10.0 (review N12).
- The exact wording of the messages and the persistent notification title.
- The JSON key order and how variables are laid out in the action sequence.
- The fake's internals, provided it reproduces §2.2.

## 12. To verify (not verified in this session)

- V1. Whether a write of 1 to parameter 117 while the cache already holds 1 reboots the device (D8 sidesteps it).
- V2. Whether a reboot ends an overheat latch the way it ended the over-current repeats (no overheat on record).
- V3. The over-current threshold. Shelly's documentation gives 8 A max switching current, but its over-current text
  says "16A+10% … for more than 5s"; on 1 Dec it tripped at about 7.3 A, 23 s after the load rose (§2.1).
- V4. The 2026.11 behaviour of the parts listed in §2.5 (the review diffed the source; S2 and S6 check it on Hytta).
- V5. Whether the Z-Wave idle button resets a state posted over REST (the review read upstream zwave-js: probably
  not). S1 tests it before the instance exists (D46).
- V6. Whether the puck repeats a held heat alarm every 30 s as it repeats over-current. D44 assumes the same firmware
  behaviour. Shelly's documentation does not say. If it does not repeat, the latch check cannot see a held overheat:
  with the clear (Q4.a1) the heater is switched on, and the puck's always-active local protection opens the relay
  again and reports it (D45). Recorded as a follow-up for the first real overheat.

## 13. Builder check (2026-12-05, a fresh subagent on draft 1, `1f96ce0`)

Three questions, all settled as my calls (none needed him), plus smaller gaps:

| # | Question | Settled |
|---|---|---|
| 1 | A trip just after a recovery: same episode or new? With a 5-min probe a heater that re-trips every 10–30 min loops forever with no message | Same episode for `hold_window` (60 min) after the attempt started: D28, T10b. This follows his own rule ("notify after N failures") |
| 2 | Does an attempt succeed if the heater never came back on (a raising `turn_on`)? | No: the switch must read `on` at the end of the watch (D34, T20). Power is not used, because the tub's thermostat cycles it |
| 3 | Does `unavailable → off` after a power return cancel, and who wins after a power return mid-episode? | No cancel (`from:` filters); the episode wins and the attempt restores the heater (D35, T27; non-goal amended) |
| — | Test numbering clashes with `test_30`–`test_32` | `tests/hot_tub/` (D31) |
| — | `logbook.log` needs an integration the harness does not load | Dropped; the helper's history is the record (D25) |
| — | Grace at later trips; trips during `wait`/`dead`; fault state at the probe's end | `tt` (D5, D36), R5b, D37, T28, T29 |

## 14. Independent spec review (draft 2, `d09e6b6`; review `bc15d09`, verdict *revise*): finding → change

I checked each finding against the source before changing anything. C1: `switch.py:74-79` (`is_on` reads the
driver's value) and the review's `entity.py:421-436`. I3: `input_text/__init__.py:257-268`. I4: `helpers/script.py:567`.
I6: `helpers/script.py:140-147, 633`. I5: the entity registry at Hytta (the heat-alarm idle button exists, disabled).
I accepted every finding; there is no pushback. I7's premise (the idle button vs a REST post) I could not test
read-only, so S1 tests it.

| Finding | Accepted? | Change |
|---|---|---|
| C1 stale `on` after a node dies mid-attempt or in the probe | yes | "Fresh `on`" (§5.1); R6d, R7, R10, R10u, R10f; D38, D39; anti-goal A6; T30 (M45), T31 (M46); FakePuck silent mode |
| I1 `mode: single` drops the cancels during an attempt | yes | Step 5 watches the heater's `off`; `wanted_entity` read at R3, step 4 and every tick; `unwanted` `from: "on"`; D21 restated with the real gap; D1, D42; T32 (M47), T33 (M48, M54) |
| I2 trip grace on the tick path | yes | Grace on the trigger path only; D48; T34 (M49) |
| I3 too-short or missing helper | yes | Helper guard and read-back; D40; T35, T36 (M50, M52) |
| I4 `""` defaults and `enabled:` templates | yes | `[]` defaults, `if:`/`choose`; D41; §6.1, §6.3, §11; T22 (M62) |
| I5 the clear makes the 2-s check blind; heat-alarm button | yes, rule his | 35-s latch check (D44, D11 amended, T37/M53); the button is Q4 (D45); §2.1 corrected (the button exists, disabled); deploy step 4 |
| I6 `ServiceNotFound` aborts the run | yes | Write before notify (D43, §6.2); T38 (M51) |
| I7 acceptance leaves the heater off | yes | S1 preflight and the test-instance fallback (D46); every step from `idle`, S4 and S6 corrected (D47); D30 amended |
| m1 grace references, two-sided grace, `tt`/`c` in R6/R8 | yes | R5, R6, R8; D49; T43 (M60); T28 keeps M43 |
| m2 the reboot's late `off` | yes | `te`; D50; T44 (M59) |
| m3 traces are not the record | yes | Outcome code `r`; D25 reason restated, D51; `stored_traces` default; follow-ups read the helper's history |
| m4 mutations without a killer (M21, M35, M41) | yes | M21 redefined as a start-time reset (T13); T24 asserts `current` ≤ 1 (M35); probe reads faults at every tick (D52) and T27 asserts `tt` (M41) |
| m5 test gaps | yes | T19 corpus (M61); T39 recovered after `dead` (M55); T40 persistent notification (M56, M63); T41 variables (M58); R5 from `probe`/`dead` in T33; window [t, t + 60 s); FakePuck raises `HomeAssistantError` |
| m6 the `recovered` message comes an hour late; 61–70-min cycles | yes | Text says it (D54); an early note is Q5; the 24-h `repeat` counter (D53, T42: M57, M64) |
| m7 no way to stop a `dead` episode | yes | §5.6; D55; stop hint in the `limit` and `dead` texts (T40) |
| m8 small text fixes | yes | No `homeassistant` trigger in §2.5; README and mutation list (D56, status line); D28 reason; S6 bound plus one tick; §2.5's 2026.11 file path |

Mutations M1–M64, each with its killing test in §8. The numbers are not contiguous: M45–M51 are the review's, and
M52–M64 are new in draft 3.

## 15. Open questions (on the W-8 card, to him)

- **Q4 (D45): the overheat clear button. Answered** (card decision 4, Q4.a1): option 1, "Clear it, wait 35 s, then
  restart".
- **Q5 (D54): the `recovered` message. Answered** (card decision 5, Q5.a1): option 1, "One message after an hour
  without a fault".

## 16. Scoped re-review (draft 3, `0cf5e1c`; re-review `24fd6a0`, *approve with changes*): finding → change

| Finding | Change |
|---|---|
| N1 Q4's option 1 hid the V6 unknown | Looked up Shelly's documentation (§2.1, cited): the overheat protection switches the puck's own relay off, is always active and cannot be disabled, and resets only by a power cycle or the puck's buttons. D45 now states that the heater is protected whatever HA does, and what happens on each side of V6; §2.3 and V6 rewritten. Because the puck protects itself, no new question to him |
| N2 Q5 option 2 unspecified | §6.2 paragraph "If Q5 is answered 2": event `back`, at R7 only after `limit`/`dead`, once per episode via `told`, the A2 bound, T45/M65. The spec stays on option 1 (D54) *After Q5.a1 (option 1) the paragraph was replaced by a one-line note, and T45/M65 dropped* |
| N3 a device-originated `off` cancels | Kept as a known limit in D42 *(my call)*, with the reason (the context rule would override the puck's own button) |
| N4 R10u silent after `limit` | R10u sends `dead` once if `limit` was told; D39 states the trust in a switch `on` after a return, and its evidence gap |
| N5 a failing notify ends the run | §6.2 fixes the order (helper, persistent notification, then `notify_actions` last); T38 asserts the persistent notification (M66) |
| N6 T37 unbuildable | FakePuck flag `latch_survives_reboot`; T37 uses it |
| N7 enabling the button reloads Z-Wave JS | Deploy step 4 says so, says the go must cover it, and waits for the entities before S1 |
| N8 `repeat` text overstates; `{"p":"idle"}` without `k` | Neutral text and the counting rule (D53); missing `k`/`k0` = 0 and now (§5.2); T19 has `{"p":"idle"}` as usable |
| N9 turning the automation off only pauses | §5.6, the `limit` and `dead` texts and D55: set the helper to `{"p":"idle"}` to end; turning off pauses |
| N10 "went `on` → `off`" not readable | §5.1 says `off` with `last_changed` within 10 s, and accepts the residual |
| N11 traces short-lived | S3 reads the trace at once or the logbook; T24 allows `failed_single` traces, `current` ≤ 1 is the killer |
| N12 stale text | D2 (180 chars), D5 bold text, D1 rewritten, D13 (35-s check), D32 (S5, S6), §2.3 (button exists), S1 (`overheat_sensor` empty), §11 `visible:` tip |

## 17. Amendment 1 (after his approval at `c1a55a3`): the plan's calls as decisions

The plan review (`docs/superpowers/reviews/2026-12-05-w8-plan-review.md`, branch `review/w8-spec`, `8a477c6`, finding
m1) asked for the plan's behaviour calls to be recorded here, and the controller chose option (a) of finding I4 as
plan call P8. They are D57–D61 (§10). The controller re-approves them; the rest of the approved text is unchanged.

| Plan call | Decision | What changed in this file |
|---|---|---|
| P1 a hand stop holds | D57 | §5.5 idle row, §5.6, §7 (the side effect) |
| P2 an attempt yields to a hand edit | D58 | §5.3 step 4 |
| P6 an idle that ends an episode keeps `r` | D59 | §5.2 (`idle` shape) |
| P7 T44 ends `notup` | D60 | T44 |
| P8 `repeat` needs at least 2 faults | D61 | R1, §6.2 `repeat` row, D53 |

P3 (notification ids from the heater switch), P4 (decision order in `probe`) and P5 (the fake's clear buttons work
while dead) stay plan calls: they fill builder latitude (§11) or the test fake, and change no behaviour he would see.

The plan also adds tests and mutations of its own, beyond §8's lists: RF1–RF5, the A1 tests, the T31 and T14
variants and the P8 test; mutations M67, M68, P1, P2, P8, A1, A1w and A1r. §8 is therefore not the complete list;
the plan's battery is (re-review a1).

## 18. Amendment 2 (after the re-review of amendment 1): D57 corrected

The re-review (`docs/superpowers/reviews/2026-12-05-w8-plan-rereview.md`, branch `review/w8-spec`, `f70f380`)
re-approved D58–D61 and not D57 (finding A1, Important): after a hand stop with a stale fault `on`, recovery stayed
off until someone pressed the clear, silently. The controller ruled option (a). Reviewer slot 4 re-approves this
amendment; nothing else in the approved text changes.

| Finding | Decision | What changed in this file |
|---|---|---|
| A1 a stop disarms the safeguard until a clear | D57: the stop also ends at the switch's (or `wanted_entity`'s) `off` → `on`, by trigger, not by `last_changed` (the restart reason is in D57) | Status line, §5.5 idle row, §5.6, §6.3 triggers, §7, D57 |
| a1 §8 read as the complete mutation list | — | §17's last paragraph |

## 19. Amendment 3 (after the re-review's round 2): the stop releases on `off`

The re-review's round 2 (`docs/superpowers/reviews/2026-12-05-w8-plan-rereview.md`, branch `review/w8-spec`,
`415e7aa`) confirmed amendment 2's trigger and re-approved it with one required change (B1, Important) and two minors.
Reviewer slot 4 re-approves this amendment; nothing else in the approved text changes.

| Finding | Decision | What changed in this file |
|---|---|---|
| B1 a restart's `unavailable` window ends a stop through "no fault reads `on`" | D57: the stop's tick release needs the fault sensors to read `off` | Status line, §5.5 idle row, §5.6, D57 |
| b2 the residual is not where he reads it | — (the README's "Stopping an episode", in the plan) | D57's residual sentence |
| b3 with *Wanted* set, his own heater `on` does not end a stop | No behaviour change; left to W-9's review | §7's note for W-9 |
