# Hot tub heater recovery after over-current or overheat (W-8): design

**Status:** draft 2, 2026-12-05, after the builder check (§13), for his review. Branch `spec/w8-hot-tub-recovery`, based on
`master` at `ec2ddb0`.
**Classification:** bounded. One new automation blueprint and one helper. Nothing existing changes.
**Target:** `automation/hot_tub_heater_recovery.yaml`, one instance at Hytta for the hot tub's heater puck.
**Sources:** his words on the W-8 card (2026-12-03), his answers Q1–Q3 (card decisions 1–3), and the controller's
proposals in its Q1 message, which he did not correct (marked *controller's proposal* below). The evidence in §2 is
read-only: HA history over REST, the zwave-js-ui journal and network cache over the SSH master, and the HA source in
the repo's venv. Calls I made myself are marked *(my call)*. Decisions are D1–D37, tests T1–T29 and acceptance steps
S1–S8.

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
| Overheat clear | HA creates "Idle …" buttons for every notification value with an idle state, but **disabled by default** (`components/zwave_js/discovery.py:1189-1199`). The over-current and over-voltage buttons are enabled at Hytta. No heat-alarm idle button is in the device's entity list | HA source; template API |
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

No overheat in 30 days of history. Its sensor is the Heat Alarm. Its clear button is disabled or absent (§2.1). I do
not know whether the device re-sends it or idles it by itself after a reboot. The design therefore never switches
the heater on while the overheat sensor still reads `on` (D11).

### 2.4 Dead node

Node status history: dead 30 Nov 20:22–21:25Z, 2 Dec 08:19–22:07Z, 4 Dec 18:43Z–5 Dec 13:05Z, and dead since 5 Dec
18:06Z (a tripped fuse cut the power). A dead node is common, and a command to it fails. The blueprint does not try
while the node is dead. It tells him once per episode and resumes when the node is alive (D18, D19).

### 2.5 HA versions

The repo's harness runs HA **2026.10.4** (`pytest-homeassistant-custom-component==0.13.375`). Hytta runs
**2026.11.1** (REST `/api/config`; W-11 is about the gap). The design relies only on long-standing parts: an
`input_text` helper restored by `RestoreEntity` (`components/input_text/__init__.py:242-253`; it restores only when the
helper has no `initial`), `time_pattern`, `state` and `homeassistant` triggers, `wait_for_trigger`,
`continue_on_error`, `from_json`/`to_json`, the `action` selector and automation `mode: single`. I know of no change
to these between 2026.10 and 2026.11. Not verified on 2026.11 in a harness; S1 and S4 check it on Hytta.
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
- A1. Turning the heater on when it was off at the trip, or after someone switched it off during the episode (T2, T15, T16).
- A2. Message spam: at most one limit message, one dead-node message, one stop message and one recovered message per
  episode (T5, T7, T11).
- A3. Commands to a dead node, or retries faster than the schedule (T11, T4, T5).
- A4. Switching the heater on while a fault still reads `on` (T9).
- A5. Losing an episode to a restart or a reload (T13, T14).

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
- **Trip**: a fault sensor going `off` → `on` (the trigger has `from: "off"`, D35). The tick also counts a fault
  sensor that already reads `on` (D6). `tt` is the time of the latest trip.
- **Wanted**: whether the heater should be on. With `wanted_entity` set (W-9's seam, D20): that entity reads `on`.
  Without it: the heater switch reads `on`, or it turned `off` no more than `trip_grace` (10 s, fixed) before the
  trip (D5). Without `wanted_entity`, *wanted* is latched at the episode start and only a cancel (R5) ends it.
- **Reachable**: the heater switch is neither `unavailable` nor `unknown`, and, if `node_status_sensor` is set, that
  sensor does not read `dead` (D18).
- **Episode**: from the first trip while wanted until a success (the end of the hold window, R10), a cancel or a
  corrupt-helper reset. A trip during the hold window belongs to the same episode (D28).
- **Attempt**: one run of the sequence (§5.3). *n* is the number of attempts started in the episode.
- **Cause**: `oc` (over-current) or `oh` (overheat), set by the latest trip. When both read `on`, `oh` wins (D7).

### 5.2 The helper and the state machine

**Helper:** one `input_text` per instance, created with **max length 255**, no initial value and mode text. It holds
one JSON object (D2, D3):

```json
{"p":"wait","n":2,"due":1796170210,"c":"oc","t0":1796168641,"tt":1796169985,"st":1796169970,"told":["limit"]}
```

| Key | Meaning |
|---|---|
| `p` | phase: `idle`, `wait`, `try`, `probe`, `dead` |
| `n` | attempts started in this episode |
| `due` | Unix seconds. `wait`: the next attempt. `probe`: the end of the hold window. `try`: the stale guard (D17). `dead`: unused (0) |
| `c` | cause of the latest trip, `oc` or `oh` |
| `t0` | episode start (the first trip) |
| `tt` | the latest trip; the reference for `trip_grace` (D5) |
| `st` | start of the current or latest attempt |
| `told` | messages already sent this episode: any of `limit`, `dead`, `stop`. Each is sent once (D23) |

`idle` is written as `{"p":"idle"}`. An empty, `unknown` or unparsable helper is treated as `idle` after one
`system_log` warning (D4).

**Transitions** (every write is one `input_text.set_value` of the whole object; R-numbers are referenced by tests):

| # | From | Event | Condition | To | Effects |
|---|---|---|---|---|---|
| R1 | idle | trip (trigger, or the tick sees a fault `on`) | wanted | wait | `n`=0, `c`=cause, `t0`=now, `due`=now + cool-off(c): `oc` → `cooloff_over_current` (60 s), `oh` → `cooloff_overheat` (10 min) |
| R2 | idle | trip | not wanted | idle | nothing. **Never** switches anything (A1) |
| R3 | wait | tick, now ≥ `due` | reachable | try | runs the attempt (§5.3) |
| R4 | wait | tick, now ≥ `due` | not reachable | dead | message `dead` if not told (D19) |
| R5 | wait, probe, dead | wanted turns false: the heater switch goes `on` → `off` later than `tt` + 10 s, or `wanted_entity` goes `off` (D21) | — | idle | message `stop` only if `limit` or `dead` was told (D23) |
| R5b | wait, dead | trip | — | same | `tt` = now. If the trip is an overheat: `c` = `oh` and, in `wait`, `due` = max(`due`, now + `cooloff_overheat`). Otherwise nothing (D36) |
| R6 | try | attempt ends with a trip in the watch, a fault still `on` before switch-on, or the heater switch not reading `on` at the end of the watch (D34) | — | wait | failure schedule (R9) |
| R7 | try | attempt ends with no trip in the watch and the switch reading `on` | — | probe | `due` = `st` + `hold_window` (60 min) |
| R8 | probe | trip | — | wait | failure schedule (R9). Covers his "triggered again within a few minutes of starting", and later re-trips too (D28) |
| R9 | (schedule) | after failure number *n* | — | — | delay = `quick_retry` (1 min) if *n* = 1, else `backoff` (10 min); if `c` = `oh`: delay ≥ `cooloff_overheat`. If *n* ≥ `attempt_limit` (3): delay = `slow_retry` (60 min), and message `limit` if not told. `due` = now + delay |
| R10 | probe | tick, now ≥ `due` | no fault reads `on` (else R8) | idle | success. Message `recovered` if `limit` or `dead` was told (D23); dismiss the persistent notification |
| R11 | dead | tick or node-status change | reachable | wait | `due` = now (the attempt runs at the next tick). `n` is kept (D19) |
| R12 | try | tick, now ≥ `due` (stale guard) | — | wait | the attempt was cut off by a restart or reload: counted as a failure (R9) (D17) |
| R13 | any | helper unparsable | — | idle | `system_log` warning (D4) |

There is no transition out of `try` other than R6, R7 and R12. While a run is in `try`, `mode: single` drops
every other trigger (D1).

### 5.3 The attempt (phase `try`)

Written to the helper **before** the first command: `p`=`try`, `n`=*n*+1, `st`=now,
`due`=now + `reboot_settle` + `toggle_gap` + `watch` + 120 s (the stale guard, D17). Then:

1. **Reboot** (if `reboot_switch` is set): `switch.turn_off`, then `switch.turn_on` on the reboot switch (writes 0,
   then 1; D8). Wait `reboot_settle` (10 s).
2. **Clear**: press every `clear_buttons` entity (D9).
3. Wait 2 s (fixed). If a fault sensor reads `on` now, the attempt **fails** (R6) without switching the heater on
   (A4, D11). Its cause is the sensor that reads `on`.
4. **Off and on**: `switch.turn_off` the heater, wait `toggle_gap` (3 s), then switch it on, but only if it is still
   wanted (D21). If it is no longer wanted, the episode is cancelled (R5) and the heater stays off.
5. **Watch** for `watch` (60 s) with `wait_for_trigger` on the fault sensors going `on`. After the wait, also check the
   sensors' state, to catch an `on` that came while the wait was being set up, and check that the heater switch reads
   `on`. A trip, or a switch that does not read `on`, means the attempt failed (R6); otherwise go to `probe` (R7).

   Power is **not** a success signal: the tub's own thermostat cycles the heater, so 0 W for minutes is normal
   (§2.2: 0–3 W between 1030–1320 W bursts). An `on` switch with no fault is the best the blueprint can see (D34).

Every service call in 1–4 has `continue_on_error: true`. A call that raises (for example because the node just died)
does not end the run. The attempt then fails or succeeds on what the sensors and the switch show (a heater
`turn_on` that raises leaves the switch `off`, so the attempt fails), and the next scheduled step checks
reachability (D18).

### 5.4 Timings with the defaults

Over-current with the same load every time (it trips again within the watch at every attempt):

| t | Event | Phase after |
|---|---|---|
| 0:00 | trip | wait (due 1:00) |
| 1:00–2:00 | tick: attempt 1 (about 75 s), trips | wait (due +1 min) |
| ≈ 4:30 | attempt 2, trips | wait (due +10 min) |
| ≈ 16:00 | attempt 3, trips; **limit message** | wait (due +60 min) |
| ≈ 1:17:00 | attempt 4 … and hourly from then on | |
| when one holds 60 min | probe ends; **recovered message** | idle |

Due times are checked by a per-minute tick, so every pause runs up to 60 s longer than set (D13).

### 5.5 Restart and reload

| Phase when HA restarts or the automation reloads | What happens |
|---|---|
| idle | Nothing. If a fault reads `on` after the restart while the heater is wanted, the next tick starts an episode (R1 via D6) |
| wait | The helper is restored. The next tick after `due` runs the attempt (R3) |
| try | The run was killed, possibly with the heater switched off. The stale guard runs out at most `reboot_settle` + `toggle_gap` + `watch` + 120 s after the attempt started. The next tick counts it as a failure and schedules the next attempt (R12) |
| probe | The next tick after `due` declares success (R10). A trip during the probe still fails it (R8) |
| any, with the node back after a power cut or driver restart | The entities come back from `unavailable`. `unavailable → off` on the switch does not cancel (the trigger has `from: "on"`), and `unavailable → on` on a fault sensor is not a trip trigger (`from: "off"`); the tick reads the states. The episode continues, and the attempt restores the heater (D35) |
| dead | The next tick checks reachability (R11) |

The tick (`time_pattern`, every minute) is the only clock. There is no separate start trigger: the first tick after
start handles everything a start trigger would (D13).

## 6. Interface

### 6.1 Inputs (all in the blueprint; Hytta values in §9)

| Input | Selector | Default | Notes |
|---|---|---|---|
| `heater_switch` | entity, domain `switch` | required | The heater relay |
| `over_current_sensor` | entity, domain `binary_sensor` | required | |
| `overheat_sensor` | entity, domain `binary_sensor` | `""` (none) | |
| `clear_buttons` | entity, domain `button`, multiple | `[]` | Pressed at step 2. Use the Z-Wave "Idle … status" buttons |
| `reboot_switch` | entity, domain `switch` | `""` (no reboot step) | Z-Wave "Device Reboot" |
| `node_status_sensor` | entity, domain `sensor` | `""` | Z-Wave "Node status"; `dead` means unreachable |
| `wanted_entity` | entity, domains `input_boolean`, `binary_sensor`, `switch` | `""` | W-9's seam (D20). Empty: the switch at the trip decides |
| `state_helper` | entity, domain `input_text` | required | One per instance, max length 255 |
| `cooloff_over_current` | number, s, 0–600 | **60** | His "30 or 60 seconds" |
| `cooloff_overheat` | number, min, 1–120 | **10** | Q1.a1. Also the minimum pause after an overheat failure (R9) |
| `reboot_settle` | number, s, 0–120 | **10** | The device answered 7 s after the reboot write on 1 Dec |
| `toggle_gap` | number, s, 1–30 | **3** | His off/on gap on 1 Dec was 3 s |
| `watch` | number, s, 10–600 | **60** | His "30 or 60". The re-trip on 1 Dec came 27 s after switch-on |
| `hold_window` | number, min, 5–240 | **60** | How long an attempt must hold before the episode ends. Covers his "within a few minutes of starting" and later re-trips (D28). Counted from the attempt's start |
| `quick_retry` | number, min, 1–30 | **1** | His "wait about a minute and run the restart sequence once more" |
| `backoff` | number, min, 1–120 | **10** | His "wait around 10 minutes" |
| `attempt_limit` | number, 1–10 | **3** | His "three or five". The controller's question used 3 |
| `slow_retry` | number, min, 10–360 | **60** | Q2.a1 "once an hour" |
| `notify_actions` | action | `[]` | Run for each message, with the variables in §6.2 |

The trip grace (10 s), the 2-s pause in step 3 and the 120-s stale-guard margin are fixed, not inputs (D13, D17).

### 6.2 Messages

For each message the automation sets the variables `recovery_event` (`limit`, `dead`, `stop`, `recovered`),
`recovery_title`, `recovery_message`, `attempts` (*n*), `cause` (`over-current` or `overheat`) and `heater`
(the switch's friendly name). It runs `notify_actions` with `continue_on_error`, and writes or dismisses one
persistent notification per instance (id `hot_tub_recovery_<helper object id>`), as the cabin lock does (D24).

| Event | When | Text (English, as the cabin lock's) |
|---|---|---|
| `limit` | the attempt-limit-th failure, once | "{heater}: {cause} — {n} restarts failed. Trying again every {slow_retry} min until it works." |
| `dead` | first time an episode finds the node unreachable, once | "{heater}: {cause}, but the Z-Wave device does not answer. Recovery is paused until it is back." |
| `stop` | episode cancelled, only if `limit` or `dead` was told | "{heater}: switched off, so recovery has stopped." |
| `recovered` | success, only if `limit` or `dead` was told | "{heater} is running again after {n} restarts." |

An episode that recovers before the limit sends **nothing** (A2). Every transition writes the helper, so the helper's
state history in the recorder is the record of a silent recovery (D25).

### 6.3 Automation settings

`mode: single`, `max_exceeded: silent` (D1). `trace: stored_traces: 20` (my call: a long episode spans many runs).
Triggers: each fault sensor `to: "on"` (ids `oc`, `oh`), the heater switch `to: "off"` (id `off`),
`wanted_entity` `to: "off"` (id `unwanted`, only when set), `node_status_sensor` `to: "alive"` (id `alive`, only when
set), and `time_pattern` `minutes: "/1"` (id `tick`). The fault triggers have `from: "off"` and the switch trigger
`from: "on"`, so an entity coming back from `unavailable` fires none of them (D35). Triggers on empty inputs are disabled with `enabled:` templates
(the cabin lock's pattern) or left out by a template guard. The builder chooses how.

## 7. The W-9 seam

The coming thermostat (W-9, parked) will decide whether the heater should be on. This blueprint must never decide
that itself (*controller's proposal*):
- With `wanted_entity` set, *wanted* is that entity. Recovery starts only while it is `on`, an `off` cancels the
  episode (R5), and the heater is switched on in step 4 only if it is still `on`.
- The blueprint switches the heater **off and back on** only inside an attempt, to restore the wanted state after a
  trip. It never turns on a heater that is off and wanted for any reason other than recovery: a heater that is off
  without a fault is the thermostat's business.
- When the thermostat lands it sets `wanted_entity` on this instance. Nothing else here changes. If W-9 turns the
  heater off while a fault is latched and later wants it on, the fault still reads `on` (it was never cleared), so
  the next tick starts a new episode (R1 via D6) and recovery runs.

## 8. Tests

The harness is the repo's (real HA core through `pytest-homeassistant-custom-component`, frozen clock). A new fake,
`FakePuck`, registers `switch.turn_on`/`turn_off` for the heater and the reboot switch and `button.press` for the
clear buttons, and records every call with a timestamp. It mirrors the device as seen on 1 Dec: a trip sets the fault
sensor `on` and leaves the switch `on`. While latched it re-sends the fault every 30 s, which it models by setting
`on` again after a clear. The reboot write ends the latch. A `trips_on_switch_on` counter makes the next *k*
switch-ons trip after a given delay, and `dead()`/`alive()` set the node status sensor (and optionally make the
switch `unavailable` and the services raise). The tests live in `tests/hot_tub/` (`test_01_…`), as the motion
blueprint's do in `tests/motion_lights/`, because `test_30`–`test_32` are taken.

Each test names the mutations it must kill. The plan adds a mutation list for this blueprint, as
`scripts/mutation_check_motion.py` does for the motion blueprint.

| # | Test | Must kill |
|---|---|---|
| T1 | **Happy path, over-current.** Heater on, trip. No call before `cooloff_over_current`. Then exactly: reboot off, reboot on, settle, clear, heater off, gap, heater on, in that order. No trip in watch and probe → helper `idle`. No message | M1 drop the reboot; M2 clear before the reboot; M3 attempt before the cool-off; M4 heater only `turn_on` (no off) |
| T2 | **Heater off at the trip** (switch `off` for > 10 s). No call to anything, ever (advance 2 h). Helper stays `idle` | M5 drop the wanted condition in R1 |
| T3 | **One re-trip in the watch** → next attempt `quick_retry` after the failure (±60 s tick); it succeeds | M6 the first failure uses `backoff` |
| T4 | **Two failures** → the third attempt comes `backoff` after the second failure, not earlier | M7 every failure uses `quick_retry` |
| T5 | **Limit.** Every attempt trips. Exactly one `limit` message, at failure 3. Attempt 4 is `slow_retry` after failure 3, attempt 5 another `slow_retry` later. Still one message after attempt 5 | M8 message at every failure; M9 limit off by one (`>` for `≥`); M10 `slow_retry` not applied |
| T6 | **Recovered after the limit.** Attempt 4 holds → exactly one `recovered` message after the hold window (60 min), none before; the persistent notification is dismissed | M11 no recovered message; M12 recovered message sent at the watch end instead of after the probe |
| T7 | **Silent recovery.** Attempt 2 holds → no message of any kind | M13 recovered message without a prior `limit`/`dead` |
| T8 | **Overheat cool-off.** Overheat trip → first attempt not before `cooloff_overheat` (10 min) | M14 overheat uses the over-current cool-off |
| T9 | **Fault still on after the reboot.** The fake's overheat stays `on` (no clear button). The attempt fails at step 3 and the heater is **not** switched on (only the reboot and clear calls) | M15 drop the step-3 check |
| T10 | **Trip in the probe.** The attempt passes the watch, then trips at 3 min → counts as failure *n* with the R9 schedule; helper `wait` | M16 success at the watch end (no probe) |
| T10b | **Recover-trip cycle.** Every attempt passes the watch and trips 30 min later → *n* keeps counting, one `limit` message at failure 3, then hourly. No `recovered` message | M38 `hold_window` short (5 min): each cycle ends the episode and *n* restarts, so the limit is never reached |
| T11 | **Dead node at the due time.** The node is dead when attempt 2 is due: no heater, reboot or clear calls while dead (advance 3 h); one `dead` message; the node becomes alive → the attempt runs within 60 s, *n* continues | M17 attempt while dead; M18 `dead` message every tick; M19 *n* reset on resume |
| T12 | **Unavailable switch** (driver restarted while the node is dead): same as T11 with no node status sensor configured | M20 reachability ignores `unavailable` |
| T13 | **Restart in `wait`.** Seed the helper through HA's `RestoreStateData` load (W-10 pattern) with `p: wait`, `due` in 2 min; start HA → the attempt runs at the first tick after `due` | M21 helper given an initial value / reset at start |
| T14 | **Reload in `try`.** `automation.reload` during the watch → after the stale guard the next tick counts the failure and schedules R9 | M22 R12 removed (stuck in `try`) |
| T15 | **Manual off in `wait`.** Switch → `off` 5 min after the trip (later than the grace) → `idle`, no further calls, no message (nothing told); with `limit` told → one `stop` message | M23 R5 removed; M24 `stop` sent although nothing was told |
| T16 | **Trip grace.** The fake reports the switch `off` 2 s **before** the trip → episode starts (wanted). The device's own `off` report 3 s **after** the trip does not cancel it | M25 grace removed from R1; M26 grace removed from R5 |
| T17 | **`wanted_entity` set.** Entity `off`, switch `on`, trip → no episode. Entity `on` with a latched fault → the tick starts an episode. Entity → `off` during the wait → cancel. Entity → `off` during the gap of step 4 → heater stays off | M27 ignore `wanted_entity`; M28 step 4 switches on without re-checking |
| T18 | **Missed trip.** Helper `idle`, fault already `on`, heater wanted, no trigger → the next tick starts an episode (R1) | M29 the tick does not start episodes |
| T19 | **Corrupt helper** (`not json`, `unknown`, empty) → treated as `idle`, one warning, no exception | M30 no fallback (template error) |
| T20 | **Raising calls.** The fake raises on `switch.turn_on` of the heater during an attempt → the run completes, the switch reads `off`, the attempt **fails** (R6) and the next one is scheduled; no unhandled error | M31 drop `continue_on_error`; M39 success judged by the fault sensors only |
| T21 | **Reboot switch already `on`** (as at Hytta since 1 Dec) → still off then on (two calls) | M32 only `turn_on` |
| T22 | **No optional inputs** (no reboot switch, no clear buttons, no overheat, no node status, no wanted entity) → the blueprint loads, and the attempt is just off/on and watch | M33 template errors on empty inputs |
| T23 | **Overheat failure pause.** An overheat trip in the watch of attempt 1 → the next attempt is ≥ `cooloff_overheat` later, not `quick_retry` | M34 R9 ignores the cause |
| T24 | **Single run.** Trips and ticks during an attempt start no second run (one attempt's calls only) | M35 `mode: queued`/`parallel` |
| T25 | **Fault cause precedence.** Both sensors `on` → `c` = `oh` and the 10-min cool-off | M36 `oc` wins |
| T26 | **Defaults are his numbers.** Parse the blueprint: the defaults in §6.1 | M37 any default changed |
| T27 | **Node back after a power cut.** Episode in `dead`; the switch and the fault sensor go `unavailable`, then come back as switch `off` and fault `on` (power-failure state) → no `stop` message, no cancel; the next tick runs the attempt, which switches the heater on | M40 the switch trigger without `from: "on"` (cancels); M41 the fault trigger without `from: "off"` (double counting) |
| T28 | **Trips during `wait`.** An over-current repeat during `wait` changes nothing; an overheat during `wait` sets `c` = `oh` and moves `due` to ≥ now + 10 min. The device's own `off` 3 s after a later trip in `probe` does not cancel | M42 R5b missing; M43 the grace measured from `t0` instead of `tt` |
| T29 | **Fault still on at the end of the hold window** (it came back as `unavailable → on`, no trigger) → failure, not success | M44 R10 without the fault check |

Every pause in the tests is checked against the tick: an action due at *t* happens in (*t*, *t* + 60 s].

## 9. Deployment and acceptance at Hytta

Deploying needs his direct go (Chim). The node is dead today (§2.4). Deploy only when it is alive again, or the
acceptance steps that switch the heater must wait.

**Deploy** (the cabin lock's procedure: back up, install, `check_config`, restore both and stop on any error,
otherwise reload):
1. Preflight, read-only: HA version, the entities of §9.1 exist, the node is `alive`.
2. Install `automation/hot_tub_heater_recovery.yaml` under `/config/blueprints/automation/jmgiaever/`.
3. Create the helper `input_text.hot_tub_heater_recovery` (name "Hot tub heater recovery", max 255, mode text, no
   initial value) through the helper storage collection (the same websocket call the UI makes).
4. Add the instance to `automations.yaml` with the §9.1 inputs, `check_config`, `automation.reload`.
5. Check whether the device has a disabled heat-alarm idle button. If it has, enable it and add it to
   `clear_buttons` (this changes the entity registry, covered by the deploy go).

### 9.1 Hytta inputs

| Input | Value |
|---|---|
| `heater_switch` | `switch.ground_floor_hot_tub_heating` |
| `over_current_sensor` | `binary_sensor.ground_floor_hot_tub_heating_over_current_detected` |
| `overheat_sensor` | `binary_sensor.ground_floor_hot_tub_heating_overheat_detected` |
| `clear_buttons` | `button.ground_floor_hot_tub_heating_idle_power_management_over_current_status` (+ the heat-alarm idle button if step 5 finds one) |
| `reboot_switch` | `switch.ground_floor_hot_tub_heating_device_reboot` |
| `node_status_sensor` | `sensor.ground_floor_hot_tub_heating_node_status` |
| `wanted_entity` | empty until W-9 |
| `state_helper` | `input_text.hot_tub_heater_recovery` |
| `notify_actions` | his phone through the notify script or service the cabin lock's instance uses (the deploy reads it from `automations.yaml`) |
| timings | the defaults |

### 9.2 Acceptance

A trip is simulated by writing the fault sensor's state with `POST /api/states/<sensor>` (`on`). Z-Wave JS
overwrites it at the next real report. The attempt itself is real: it reboots the puck and switches the heater off
and on, as he does by hand.

| # | Step | Expected |
|---|---|---|
| S1 | **Agent:** after the deploy, check the automation, the helper and the log | instance `on`; helper `{"p":"idle"}`; no repair issue and no blueprint or template error in the log |
| S2 | **Agent:** simulate an over-current trip with the heater on and the node alive | attempt after 60–120 s; trace shows reboot 0 → 1, clear, off, on; power returns (> 500 W within a minute, if the tub calls for heat); helper `probe`, then `idle` 60 min after the attempt; no message |
| S3 | **Agent:** simulate a trip with the heater switched off (with his OK to switch it off for 5 min) | no call in the trace; heater stays off; helper `idle`. Switch the heater back on |
| S4 | **Agent:** simulate a trip, then `automation.reload` before the attempt; then a second trip and a reload during the watch | first: the attempt runs after the reload. Second: after at most `reboot_settle` + `toggle_gap` + `watch` + 120 s, a tick counts the failure and the next attempt runs 1 min later |
| S5 | **Agent:** simulate a trip in the watch of attempts 1–3 (re-posting `on` after each switch-on) | pauses ≈ 1 and ≈ 10 min; one `limit` message after attempt 3; helper `wait` with `due` ≈ +60 min |
| S6 | **Him:** the `limit` message from S5 arrives on his phone, and reads clearly | (yours) |
| S7 | **Agent:** let attempt 4 run without a simulated trip | `recovered` message once, 60 min after attempt 4; persistent notification dismissed |
| S8 | **Him:** the `recovered` message arrives on his phone | (yours) |

Not acceptance steps: a real over-current trip and a real dead-node episode. Both are recorded as follow-ups on the
card, to be checked from the trace the first time they happen.

## 10. Decisions record

| # | Decision | Reason |
|---|---|---|
| D1 | **Approach A: one automation blueprint, one `input_text` helper per instance, a per-minute tick. `mode: single`, `max_exceeded: silent`** | His Q3 pick. Single: an attempt is a critical section (reboot, toggle, watch) and must not overlap a second run. Everything an overlapping trigger would do is either seen by the attempt's own watch or picked up by the next tick |
| D2 | **The helper is an `input_text` holding a JSON object, created with max 255** *(my call)* | One helper, as he picked. One `set_value` writes the whole episode at once, so a restart can never see half an update (two helpers, e.g. `input_datetime` + `input_number`, could). `input_text` restores its last state (§2.5). JSON is readable on a dashboard and parsable with `from_json`. The longest object is about 120 characters; the default max of 100 is too short |
| D3 | **Timestamps are integer Unix seconds** *(my call)* | Timezone-free and DST-free. Compared with `as_timestamp(now())` |
| D4 | **An unparsable helper means `idle`, with one `system_log` warning** *(my call)* | A hand edit or a corrupt restore must not wedge the automation in a template error. Falling to `idle` is safe: a latched fault is re-detected by the tick (D6) |
| D5 | **Wanted without `wanted_entity` = the switch reads `on` at the trip, or it went `off` at most 10 s before the trip; and an `off` within 10 s after `t0` does not cancel** *(my call)* | *Controller's proposal*: recover only if the heater was on when it tripped. At Hytta the switch keeps reading `on` (§2.2). Other devices may report the relay off together with the alarm, in either order. 10 s covers that without treating a deliberate off as a trip |
| D6 | **The tick also starts an episode when idle, a fault reads `on` and the heater is wanted** *(my call)* | Covers a trip during a restart (the device re-sends every 30 s, but HA records no change on 6 ⇒ 6), a trip while the automation was off, and a heater switched on by hand or by W-9 while the fault is latched (§7) |
| D7 | **When both faults read `on`, the cause is overheat** *(my call)* | The more cautious timings win |
| D8 | **The reboot is written as 0 then 1 (`turn_off`, `turn_on`) at every attempt** *(my call)* | The switch keeps reading `on` after a reboot (§2.1). On 1 Dec the attempt that held wrote 0 then 1. Whether a bare second 1 reboots is unverified, and writing 0 ("Idle") does nothing to the device |
| D9 | **Order: reboot, settle, clear, check, off, gap, on. His spoken order was clear → reboot → toggle** *(my call, from the evidence)* | While latched the device re-sends over-current every 30 s until it reboots (§2.2). A clear before the reboot can be undone by the next repeat and then read as a re-trip. His successful second attempt also cleared first, but its repeats had already stopped at the first reboot. The order differs from his words in timing only: all three of his steps run, each one once |
| D10 | **The heater is switched off, then on (`toggle_gap` 3 s), never only on** | The trip leaves the switch reading `on` with the relay open (§2.2). His words: "toggle it off and on". A bare `turn_on` on a switch HA thinks is on may not close the relay |
| D11 | **If a fault sensor reads `on` after the reboot and clear, the attempt fails without switching on** *(my call)* | Anti-goal A4. Matters most for overheat, whose clear button may be absent (§2.3): the heater is not switched on into an overheat the device still reports |
| D12 | **Watch 60 s, then a probe until `hold_window` after the attempt started; a trip in either counts as a failure** | His "check within 30 or 60 seconds" and "triggered again within a few minutes of starting". The 1 Dec re-trip came after 27 s |
| D13 | **The tick is the only clock for pauses of a minute or more; the attempt's seconds-long waits (`reboot_settle`, gap, 2-s check, watch) run inside the run** *(my call)* | One path for every scheduled step, so restart behaviour is the same for all (§5.5). The cost is up to 60 s of extra pause, which is well within his "about". Seconds-long waits cannot be resumed after a restart anyway, and R12 covers losing them |
| D14 | **Failure 1 → `quick_retry` (1 min); failures 2 to limit−1 → `backoff` (10 min); from the limit on → `slow_retry` (60 min)** | His sequence (card details 3–5) and Q2.a1. My reading of "triggered again within a few minutes of starting" is that every failure after the quick retry backs off. A trip inside the probe counts like one in the watch |
| D15 | **`attempt_limit` default 3, range 1–10** | His "three or five"; the controller's Q2 used 3 and he did not object |
| D16 | **After the limit: one message, then attempts every `slow_retry` without end, while the node is reachable** | Q2.a1 "Message, then retry hourly until it works". A freezing tub is worse than a puck rebooted once an hour |
| D17 | **The `try` phase carries a stale guard: `st` + `reboot_settle` + `toggle_gap` + `watch` + 120 s. A tick past it counts the attempt as failed** *(my call)* | A restart or reload kills the run, possibly with the heater off. Counting it as a failure keeps the schedule bounded and the limit honest even if HA crashes during every attempt |
| D18 | **Unreachable = switch `unavailable`/`unknown`, or `node_status_sensor` reads `dead`** | §2.1: the entities stay available while the node is dead, so the switch alone cannot tell. The node status sensor is optional to keep the blueprint generic |
| D19 | **Dead: no attempts and no retries; one `dead` message per episode; resume at the next tick once reachable, keeping *n*** | *Controller's proposal* ("a dead Z-Wave node gets no retries, he gets a message instead, and recovery resumes when the node is alive again"). Keeping *n* stops a flapping node from resetting the limit. The `alive` trigger only makes the resume prompt; the tick alone would also do it |
| D20 | **`wanted_entity` is the W-9 seam; empty means the switch decides (D5)** | *Controller's proposal*: the thermostat will own the heater's wanted state, and recovery restores it, never forcing `on` on its own authority |
| D21 | **Cancel: in `wait`, `probe` or `dead`, the heater switch going `on` → `off` later than `tt` + 10 s, or `wanted_entity` going `off`, ends the episode. Inside `try` the switch's `off` is the attempt's own and is ignored; step 4 re-checks wanted before switching on** *(my call)* | Anti-goal A1. During `try` the blueprint cannot tell its own `off` from his, so it checks just before the only `on` it sends. Known gap: without `wanted_entity`, an `off` he sends during the 3-s gap is followed by the attempt's `on` |
| D22 | **Over-voltage is out of scope** *(my call)* | He named over-current and overheat. Over-voltage is a mains condition that a reboot does not fix. A restart into it only stresses the relay |
| D23 | **At most one `limit`, one `dead`, one `stop` and one `recovered` message per episode. `stop` and `recovered` are sent only after a `limit` or `dead` message** *(my call)* | Anti-goal A2. He asked to hear about failures; if he was never told, a recovery or a cancel needs no message |
| D24 | **Messages go through a `notify_actions` action input plus one persistent notification, until W-7 exists** | Brief; the cabin lock's pattern (`notify_actions`, `continue_on_error`). W-7 (the unified notification blueprint) is parked |
| D25 | **No logbook lines; the helper's recorded history is the record** *(my call; changed after the builder check)* | Every transition writes the helper, so its history shows a silent recovery without a message (A2). `logbook.log` would need the logbook integration, which the harness does not load |
| D26 | **Overheat recovers automatically; the first attempt waits `cooloff_overheat` (10 min), and every overheat failure waits at least that long** | Q1.a1. The "at least" for later failures is *(my call)*: a heater that just overheated again needs the long cool-off too |
| D27 | **One instance per device; only the heater at Hytta now** | *Controller's proposal* (the filter puck never tripped). The blueprint is generic |
| D28 | **The episode ends after a probe of `hold_window` (60 min) from the attempt's start, not at the watch end** *(my call on the length; changed after the builder check)* | His "triggered again within a few minutes" must belong to the same episode, keep *n* and back off. The builder check found that a short probe (draft 1: 5 min) lets a heater that trips again every 10–30 min loop forever without a message: each episode "recovers" before the limit. The 1 Dec loads (1673 W tripped, 1652 W held) make that cycle plausible. 60 min equals `slow_retry`, so a recover-trip cycle reaches the limit, and a `recovered` message means the heater has held for an hour |
| D29 | **The heater is switched on only inside an attempt** | W-9 seam (§7) and A1 |
| D30 | **Acceptance simulates trips by writing the sensor's state over REST; the attempt itself runs for real** *(my call)* | Nobody wants to provoke a real 8-A over-current. The simulated state is overwritten by the next real report, and the clear writes it `off` anyway |
| D31 | **The tests live in `tests/hot_tub/`; a `FakePuck` reproduces §2.2 (latched 30-s repeats, the switch stays `on`, the reboot ends the latch)** *(my call)* | The fake must fail M2 (clear before the reboot) the way the device would |
| D32 | **No HA restart is part of acceptance; `automation.reload` stands in for it (S4)** *(my call)* | Both kill the run and both restore the helper (a reload does not even need the restore). A cabin restart is disruptive, and T13 covers the restore path on the harness |
| D33 | **The blueprint's `min_version` is the harness's (2026.10.0)** *(my call)* | It is tested only there. Hytta's 2026.11.1 is newer |
| D34 | **An attempt succeeds only if no fault trips in the watch and the heater switch reads `on` at its end; power is not a criterion** *(my call; after the builder check)* | Without the switch check, a heater `turn_on` that raises (swallowed by `continue_on_error`) would count as a success and leave the heater off for good: no fault reads `on`, so nothing restarts it. Power cannot help, because the tub's thermostat leaves the heater at 0 W for minutes at a time (§2.2). At Hytta the switch reports `on` after a real `turn_on` (journal, §2.2) |
| D35 | **The fault triggers have `from: "off"`, the switch's cancel trigger `from: "on"`. A node coming back after a power cut or driver restart neither trips nor cancels; inside an episode the attempt restores the heater** *(my call; after the builder check)* | An `unavailable → off` is the puck's power-failure state, not a person switching off, and must not send a false "switched off" message. The episode exists because the heater was wanted, so restoring it is recovery's job (§3 non-goal amended: the power-failure state rules only outside an episode). A fault that comes back `on` is read by the tick (D6, R10) |
| D36 | **A trip during `wait` or `dead` updates `tt`; an overheat also sets `c` = `oh` and, in `wait`, postpones `due` to at least now + `cooloff_overheat`** *(my call; after the builder check)* | The cautious timing wins (D7, D26), and the grace (D5) follows the latest trip, so the device's own `off` after a later trip does not cancel |
| D37 | **The probe's end also checks the fault sensors: a fault reading `on` then is a failure** *(my call; after the builder check)* | A fault that came back as `unavailable → on` fires no trigger (D35), and must not be declared a success |

## 11. Left to the builder

- How to disable the triggers of empty inputs (the cabin lock's `enabled:` templates or template guards).
- The exact wording of the messages and the persistent notification title.
- The JSON key order and how variables are laid out in the action sequence.
- The fake's internals, provided it reproduces §2.2.

## 12. To verify (not verified in this session)

- V1. Whether a write of 1 to parameter 117 while the cache already holds 1 reboots the device (D8 sidesteps it).
- V2. Whether a reboot ends an overheat latch the way it ended the over-current repeats (no overheat on record).
- V3. Whether the Wave 1PM Mini's limit is 8 A (from the model name, not a datasheet).
- V4. The 2026.11 behaviour of the parts listed in §2.5 (S1 and S4 check it on Hytta).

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
