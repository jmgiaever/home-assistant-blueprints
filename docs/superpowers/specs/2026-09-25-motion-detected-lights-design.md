# Motion detected lights blueprint — rework design

**Status:** approved in conversation 2026-09-24/25 (approach A, sections 1–3), awaiting written review
**Repo:** `jmgiaever/home-assistant-blueprints` → `automation/motion_detected_lights.yaml`
**Instance:** the home Home Assistant (2026.9.3, snap `home-assistant-snap`), seven room automations

## 1. Goal

The seven motion-light automations at home were switched off in 2024 because they "were stalling/deadlocking"
(Joachim, 2026-09-25). The blueprint should work properly again: lights follow motion, come back as they were last
left, dim before switching off, respect holds such as housekeeping mode and the bathroom shower, and **never stall
or loop without end**. The rework keeps the blueprint's purpose and replaces its structure.

## 2. Verified context (2026-09-24/25)

| Item | Fact |
|---|---|
| Access | `ssh home-assistant.kgv14.dev` (ProxyJump `kgv14.dev` with a FIDO key, then `ubuntu@192.168.99.2`, control master 8 h). Hostname `home-assistant` |
| Instance | Home Assistant **2026.9.3**, snap `home-assistant-snap` rev 766, config `/var/snap/home-assistant-snap/current` (→ `766`). The config dir, `blueprints/`, `.storage/` files and logs are owned by root (the room files in `setup/` not checked yet), so writes need `sudo` |
| Live blueprint | `blueprints/automation/motion_detected_lights.yaml`, 16 119 bytes, mtime 2023-05-03, sha256 `eba7dd04…6ff2`. It descends from `d675c0d` (2023-04-22) with later edits never committed; imported unchanged as the baseline in `ac099e5` |
| Automations | Seven, as YAML packages in `setup/public/<Room>/` (`packages: !include_dir_named setup`). **All `off`**; last triggered 2024-07-09 … 2024-10-15 (`.storage/core.restore_state`). No saved traces, no log lines 2026-09-19 … 25, no `scene.automation_*` scenes |
| Test HA | `pytest-homeassistant-custom-component==0.13.357` = HA 2026.8.3, shared with the cabin suite |
| HA facts (source, 2026.8.3) | Template condition is true only when the rendering lowercased is `"true"` (`helpers/condition.py:1825`). `is_state_attr` compares with `==` (`helpers/template/extensions/state.py:336`). `supported_color_modes` is a sorted list (`components/light/__init__.py:895`). A `variables` step assigns to the nearest scope that defines the name, else the top level (`helpers/script_variables.py:212-238`). A zero `timeout` on `wait_for_trigger`/`wait_template` times out at once; only a missing timeout waits forever (`helpers/script.py:1283`, `:1339`) |

Live room configurations (inputs as written today):

| Automation | `trigger_sensors` | `synced_lights` | Waits today | `wait_actions_before_dim` | `delay` |
|---|---|---|---|---|---|
| Hallway | `hallway_motion_sensor_motion_detection`, `hallway_stairway_motion_sensor_motion_detection` | `hallway_ceiling_light` | housekeeping off | default (true) | 3 |
| Inner living room | `inner_living_room_motion_sensor_motion_detection` | `inner_living_room_chandelier_light` | housekeeping off; reciprocal living-room wait commented out | `[]` (acts as false) | 1 |
| Living room | `living_room_motion_sensor_motion_detection` | `living_room_chandelier_light`, `living_room_piano_light` | housekeeping off (`after_wait_actions`); inner room `current == 0` (placed in `wait_actions_before_dim`) | an action list (both waits dead, F11) | 15 |
| Laundry room | `laundry_room_motion_sensor_motion_detection` | `laundry_room_ceiling_light` | housekeeping off | default (true) | 3 |
| Master bathroom | `master_bathroom_motion_sensor_motion_detection` | `master_bathroom_ceiling_light` | housekeeping off; `humidity_change < 0` when available; speaker stops playing | default (true) | none: default 3 (the full 66-line, 2880-byte file was read on 2026-09-26; it ends at the speaker wait) |
| Kitchen | `kitchen_motion_sensor_motion_detection` | `kitchen_counter_light`, `kitchen_dining_table_light`, `kitchen_stairway_light` | housekeeping off | `false` | 15 |
| Entrance - Hall | `entrance_motion_sensor_motion_detection`, `entrance_door_sensor_window_door_is_open` | `entrance_ceiling_light` | housekeeping off | `[]` (acts as false) | 1 |

Entity ids above omit their domain (`binary_sensor.`, `light.`); housekeeping is `input_boolean.housekeeping_mode`.
Every config passes `synced_lights` as a YAML list; illuminance inputs are commented out everywhere.

Entity registry and recorder, read 2026-09-26 (planning, read-only): the 2024 files name entities that no longer
exist. `light.inner_living_room_chandelier_light`, `light.living_room_piano_light` and
`binary_sensor.inner_living_room_motion_sensor_motion_detection` have no registry entry and no recorded state;
`light.master_bathroom_ceiling_light`, `light.kitchen_counter_light` and `light.kitchen_stairway_light` are now
`light.master_bathroom_ceiling_lights`, `light.kitchen_counter_lights` and `light.kitchen_stairway_lights`;
`sensor.master_bathroom_humidity_change` is gone (last state `unavailable`, 2026-09-24). There is no "Inner living
room" area any more; the Dining room has `light.dining_room_chandelier_light` and
`binary_sensor.dining_room_motion_sensor_motion_detection`, and Joachim confirmed it is the old inner living room.
Every synced light that exists reports `supported_color_modes: ['brightness']` (V5: all dimmable). The bathroom's
raw humidity, `sensor.master_bathroom_motion_sensor_humidity`, read 40–54 % (median 47) over the ten days to
2026-09-25; Joachim: nobody has showered there for months, so no shower peak is on record. The room files end
without a final newline.

## 3. Audit of the baseline (`ac099e5`)

| # | Finding | Effect |
|---|---|---|
| F1 | The light-change listener is `repeat: while: true` around a `wait_template` that compares stored values with current ones | Any comparison that never matches makes it spin without end: the 2023-04 loop fixed in `d675c0d`. The baseline dropped that fix's guard on the `elif`; it is only quiet because of F2 |
| F2 | `is_state_attr(light, 'supported_color_modes', 'brightness')` compares a list with a string | Always false: brightness changes are never seen, and the dim step counts every light as brightness 100, so it always dims to 100 × `dim_percentage` on the 0–255 scale. (The older `color_mode == 'brightness'` matched only brightness-only lights.) |
| F3 | `synced_lights` and `illuminance_sensors` selectors lack `multiple: true` | A UI-picked single entity is a string; `\|unique\|sort` turns it into a list of characters |
| F4 | The dim step calls `light.turn_on` on **all** synced lights | Lights that were off are switched on dimmed |
| F5 | `states(sensor)\|float` has no default | An unavailable lux sensor raises and aborts the run before the lights turn on |
| F6 | `mode: restart`: every motion `on` reruns the turn-on step | A light switched off by hand invalidates the scene, so the next motion turns everything on; brightness changes (F2) are reverted |
| F7 | `invalid_light` = first light **not** in `synced_lights`, used as a marker in the scene | Undefined when every light is synced (`scene.create` fails); if the "first" light changes, an invalidated scene looks valid and restoring it drives a light in another room |
| F8 | A run cancelled by an HA restart or an automation reload is not resumed | Lights stay on until the next motion |
| F9 | "0.0 or 1.0 will skip" the dim is documented, not implemented | 0.0 sends brightness 0 and switches the lights off at the dim |
| F10 | Wait actions are free-form and unbounded | The bathroom's `humidity_change < 0` never completes while humidity is flat; two rooms waiting on each other's `current == 0` deadlock (the living rooms had both; one is now commented out) |
| F11 | `wait_actions_before_dim` is a boolean rendered in template conditions | The Living room passes an action list: `{{ x }}` and `{{ not x }}` are both false, so neither of its waits ever runs. `[]` (Inner living room, Entrance) acts as false by accident |
| F12 | `platform:`/`service:` syntax, `system_log.write` at warning level on every step | Deprecated (still accepted); log noise |

F1 + F10 are the stall and deadlock classes; F2, F4, F6 and F9 are wrong behaviour; F3, F5 and F7 are latent crashes.

## 4. Behaviour

### 4.1 Triggers and mode

| Trigger id | Trigger |
|---|---|
| `motion` | any `trigger_sensors` entity changes to `on` |
| `start` | `homeassistant` `start` |
| `reloaded` | event `automation_reloaded` (kept only if a test shows the reloaded automation receives it, V3) |

`mode: single`, `max_exceeded: silent`. While a run is active, new triggers are dropped; the run watches the sensors
itself.

### 4.2 One run

```
ENTRY   motion:  no synced light on → lux check (§4.4) → restore memory, or all synced lights on at full
                 brightness (D28) if there is no memory, if it holds a light that is not in synced_lights
                 (D24), or if none of its lights has a value (D29)
                 any synced light on → leave them exactly as they are
        start/reloaded: no synced light on → stop;  some on → straight to the cycle

CYCLE   (repeat; going round again needs a real motion event)
  a. wait until no trigger sensor is 'on'                          (no timeout: the room is in use)
  b. hold   [if hold_before_dim]  (§4.3)                            → motion? next pass
  c. pre-dim: wait ⅔·delay for motion                               → motion? next pass
  d. no synced light on (switched off by hand) → END, memory untouched
  e. snapshot the synced lights that are on → memory scene
  f. remember each on-light's brightness, then dim it to max(1, round(brightness × dim_percentage));
     skipped when dim_percentage is 0 or 1; then, if a trigger sensor is already on, undo at once (D27)
  g. hold   [if not hold_before_dim], lights dimmed                 → motion? undo, next pass
  h. dimmed: wait ⅓·delay for motion                                → motion? undo, next pass
  i. turn off the synced lights that are on → END

undo    = each light the dim changed that is still on gets its remembered brightness back (D26);
          the memory scene is used only at entry
motion  = a trigger sensor changed to 'on' during the wait, or one is 'on' when the wait ends (D23)
```

Consequences:

- **As last left.** The snapshot at step e is taken when the room is judged empty, so it holds whatever was adjusted
  during the stay. The next entry into a dark room restores it. It holds only the lights that were on; the others stay
  off. Without memory (first use, or after an HA restart, because `scene.create` scenes are not persisted) all synced
  lights go on.
- **A manual off stays off until the room is empty.** Within a run nothing turns lights on except undoing the
  blueprint's own dim, and that only for the lights that are still on: a light switched off by hand during the dim
  stays off while the others get their brightness back (D26). A hand-off during the stay ends the run at step d,
  once the room has been empty for the hold and the pre-dim delay; the next motion after that turns the lights on.
- **Lights on at entry are left alone:** a wall-switch or app-on followed by motion is not overridden. The countdown
  then applies to them as usual once the room is quiet.
- **The hold position is per room, not per condition.** The Inner living room holds dimmed (D19), so while only the
  living room is in use its lights dim after ⅔·delay and stay dimmed until the living room is quiet too.
- **Motion before the dim changes nothing** on the lights; the countdown starts again from step a.

### 4.3 Holds

A hold keeps the countdown from advancing while **any** of `hold_conditions` is true:

```
hold_until = now + max_hold
repeat while: any hold condition true  and  now < hold_until  and  no motion yet
    wait up to 30 s for motion
```

The conditions are re-checked every 30 s, so a hold releases at most 30 s after its conditions turn false. A hold
always ends by `max_hold`. Motion ends it at once and returns to step a (from step g: restore first). No
`hold_conditions` means no hold. Coupling two open rooms is a state condition on the other room's motion sensor; it
depends on a sensor, not on the other automation's run, so two rooms holding each other cannot deadlock.

### 4.4 Lux

Only at entry, only when no synced light is on, and only when `illuminance_threshold` ≠ −1: the average of the
`illuminance_sensors` readings that are numbers is compared with the threshold; above it, the lights stay off and the
run ends (the next motion `on` checks again). No numeric reading → lux is ignored and the lights go on.

### 4.5 Why it cannot loop without end

- The only wait without a timeout is step a, which waits for a real room to fall quiet.
- For the cycle to go round again, a sensor must have been off (step a) and then report `on`. The number of passes is
  bounded by the number of real motion events.
- The hold loop makes at most `max_hold` / 30 s passes, each taking 30 s unless motion ends it.
- `for_each` over the lights is bounded by the list.
- Nothing compares light values in a loop, fires events at itself, or restarts itself.

## 5. Blueprint interface

| Input | Selector | Default | Notes |
|---|---|---|---|
| `trigger_sensors` | entity, `binary_sensor`, multiple | required | unchanged |
| `synced_lights` | entity, `light`, **multiple** | required | F3; a string is normalised to a one-element list |
| `illuminance_sensors` | entity, `sensor`, device_class illuminance, **multiple** | [] | F3; normalised like `synced_lights` |
| `illuminance_threshold` | number −1–100 | −1 | unchanged; −1 = lux off |
| `dim_percentage` | number 0–1, step 0.01 | 0.3 | unchanged; 0 or 1 = no dim (now implemented) |
| `delay` | number 0–300 min | 3 | unchanged; ⅔ before the dim, ⅓ dimmed |
| `hold_conditions` *(new)* | condition | [] | hold while **any** is true |
| `hold_before_dim` *(replaces `wait_actions_before_dim`)* | boolean | true | true: hold at full brightness; false: hold dimmed |
| `max_hold` *(new)* | number 1–720 min | 60 | a hold always ends by then |
| removed | | | `after_wait_actions`, `wait_actions_before_dim` |

Memory scene: `scene.motion_lights_<automation object_id>` (e.g. `scene.motion_lights_kitchen_motion_active_lights`).

## 6. Implementation notes

- Current syntax: `triggers:`/`trigger:`, `conditions:`, `actions:`/`action:` (F12). No `system_log.write`; the trace
  shows every step and variable.
- Everything the run needs is in `variables:` (not `trigger_variables`), including `this.entity_id` for the memory id.
  Inputs are normalised: `[x] if x is string else x | list`.
- "On" means state `on`; `unavailable`/`unknown` lights count as not on. Sensors in `unavailable`/`unknown` count as
  not `on`, so a dead sensor never holds a room lit.
- The cycle is a `repeat` … `until` on an `outcome` variable (`motion`, `end`). Nested steps set it with `variables:`,
  which assigns to the enclosing definition (§2).
- Motion waits are `wait_for_trigger` on `trigger_sensors` `to: 'on'` with the phase timeout, followed by a state
  check (D23). A phase whose duration is 0 times out at once (§2).
- The hold's "any" is `condition: or` over `!input hold_conditions`. With no conditions the `or` is false (V2).
- Memory exists when `state_attr(memory, 'entity_id')` is a non-empty list (V1).
- Light calls use `continue_on_error: true` (D17).
- A failing `condition:` step ends only the sequence it is in: inside a `repeat` it ends the pass (the cycle
  relies on this), inside an `if` branch it ends the branch and the run carries on
  (`helpers/script.py:511`). The entry gates (bright enough, no light on) therefore end the run with `stop:`.
- The dim selects lights with `selectattr('attributes.brightness', 'defined')` before `'is_number'`: an
  on/off-only light has no `brightness` attribute, and `is_number` on an undefined value raises
  `UndefinedError`, which aborts the run and leaves the lights on (found by the planning spike, 2026-09-25).
- An empty `scene.create` snapshot only logs "Empty scenes are not allowed" and keeps the old scene
  (`components/homeassistant/scene.py:257`).
- The migration script (`scripts/migrate_motion_rooms.py`) parses the source file as well as its result and requires
  the result's inputs to equal the source's minus the removed ones plus the room's values, otherwise it refuses the
  room; it writes nothing unless every room succeeds (final review I5/M3). A comment at the inputs' own indent
  inside a removed block would otherwise have glued the rest of that block to the previous input.
- The pre-dim brightness is kept in one run variable, a dict `{entity_id: brightness}` built in a single template
  pass (`dict(ns.levels, **{...})` in a `namespace` loop). Two parallel lists were tried first and failed: `expand()`
  does not return entities in a stable order across calls, so an index lookup paired the wrong light with the wrong
  level (found during Task 3's fix round, 2026-09-26).
- The blueprint contains no entity ids or room names.

## 7. Repository and tests

- The blueprint stays at `automation/motion_detected_lights.yaml`; the README gets a short section (import button,
  behaviour summary, inputs).
- `tests/motion_lights/` with its own `conftest.py` that overrides `hass_config_dir` to install this blueprint; the
  root cabin fixtures are not touched. `FakeLights` mirrors `light.turn_on`/`turn_off` into states for three kinds
  (dimmable, colour, on/off only) and records calls. The real `scene` component handles `scene.create` and
  `scene.turn_on`, so a restore goes through reproduce-state into the fake. A frozen-clock `clock` fixture as in the
  cabin suite.
- Test cases: T1 motion into a dark room without memory → all on. T2 countdown: dim at ⅔·delay, off at delay after
  the sensors clear. T3 the dim touches only on-lights with a brightness, each to its own fraction; 0 and 1 skip it.
  T4 memory: adjust during the stay, leave, return → restored, including a partial set. T5 motion during the dim →
  restore; motion before the dim → no light call. T6 a hand-off during the stay → no turn-on while in use, the run ends,
  the next motion turns on. T7 a light switched on by hand before motion is left alone. T8 lux: bright → stays off;
  unavailable/non-numeric readings ignored; lit room ignores lux. T9 hold before the dim: held at full brightness,
  released by the conditions (within 30 s), by `max_hold`, and by motion. T10 hold dimmed, and motion during it →
  restore. T11 two rooms holding each other both release when both are quiet. T12 `start` with lights on → countdown
  → off; with lights off → nothing. T13 `reloaded` receives the event (V3), else the trigger is removed. T14 a string
  `synced_lights` works. T15 loop bound: a sensor flapping N times gives at most N passes, the run ends, `current`
  returns to 0, and `scene.create` is called once per dim. T16 `delay: 0` runs to the end without waiting. T17 the
  seven migrated room configs (§8) load and run the housekeeping hold. T18 an unavailable light does not abort the run.
- Mutation script `scripts/mutation_check_motion.py` (a separate file next to the cabin one). Each mutation must turn
  the suite red: drop the on-light filter in the dim (that filter is the numeric-brightness filter: HA lights
  report `brightness: None` while off, `components/light/__init__.py:1066`); undo the dim on a light switched off by hand (drop the on-filter in the undo, D26); drop the
  `max_hold` bound; drop the numeric lux filter; drop the string normalisation; swap the two hold positions; restore
  on motion before the dim; turn on at entry when a light is already on; drop the post-dim state check (D23/D27 —
  the state halves of the pre-dim and dimmed-wait checks are kept as belt and braces but are not mutated: nothing is
  awaited between the previous check and those waits, so no test can reach them); turn
  off all synced lights at the end instead of the on-lights (visible through the call list).
- The suite runs on the shared pin (2026.8.3). Before deploy, one extra run against **2026.9.3** in a throwaway
  environment, since that is the home instance's version.

## 8. Deployment and acceptance

Deploy after the branch is merged, over `home-assistant.kgv14.dev`, in `/var/snap/home-assistant-snap/current`.

1. Done 2026-09-26: the full `setup/public/Master bathroom/master_bathroom_lights.yaml` was read; it has no
   `delay` (default 3) and its speaker wait maps to the `playing` hold (V4 still to confirm on the device).
2. Ask before the first `sudo`. Back up, with a timestamp, the blueprint and the seven room files.
3. Write the new blueprint and the migrated room files:

   | Automation | `hold_conditions` | `hold_before_dim` | other inputs |
   |---|---|---|---|
   | Hallway, Laundry room | housekeeping `on` | true | unchanged |
   | Kitchen | housekeeping `on` | false | lights renamed to `…_counter_lights`, `…_stairway_lights` |
   | Dining room (was Inner living room, D25) | housekeeping `on`; `binary_sensor.living_room_motion_sensor_motion_detection` `on` | false | id `dining_room_motion_active_lights`, the dining-room chandelier and motion sensor |
   | Entrance - Hall | housekeeping `on` | false | unchanged |
   | Living room | housekeeping `on`; `binary_sensor.dining_room_motion_sensor_motion_detection` `on` | true | the piano light (gone) dropped |
   | Master bathroom | housekeeping `on`; `sensor.master_bathroom_motion_sensor_humidity` > 60 (V6); `media_player.master_bathroom_speaker` `playing` | true | light renamed to `…_ceiling_lights`; no `delay` in the live file (default 3), unchanged |

   `after_wait_actions` and `wait_actions_before_dim` are removed from every file; every other line, comments
   included, stays. The automations stay `off`. The source of truth is `tests/motion_lights/rooms.yaml`, applied by
   `scripts/migrate_motion_rooms.py`, which was dry-run on the live files (fetched read-only) during planning.
4. Check the config (the snap's `check_config` or the REST API; settled at deploy) before reloading. On any failure:
   restore the backups, reload, stop and report.
5. Reload automations. The renamed Dining room automation is a new entity with no saved state, so HA starts it
   **enabled**: switch it off at once, remove the orphaned registry entry for
   `automation.inner_living_room_motion_active_lights`, and check the config for references to the old id
   (final review I3). The apply script keeps each file's owner and mode and prints the backup path before it
   extracts; the migration writes nothing unless every room succeeds, and the live files are compared byte for
   byte with `tests/motion_lights/rooms_live/<key>.yaml` before anything is written (I3, M3, M4).
6. Acceptance on a room Joachim picks (Hallway suggested), with `delay` 1 min and `max_hold` 2 min temporarily,
   timestamps from the logbook and traces: A1 motion into a dark room → on: latency. A2 dim ≈ 40 s and off ≈ 60 s
   after the sensors clear. A3 adjust, leave, return → restored. A4 motion during the dim → restored. A5 hand-off while
   moving → stays off; on again after the room was empty. A6 housekeeping on → held; off → countdown; left on →
   released at `max_hold`. A7 HA restart with the lights on → off after the delay (the restart is asked for first).
   A8 both living rooms in use, then quiet → both off, no run left active. A9 restore the real `delay`/`max_hold`;
   Joachim chooses which rooms to switch on.
7. Report the measured numbers; anything not measured is reported as not verified.

## 9. Decisions record

| # | Decision | Reason |
|---|---|---|
| D1 | The baseline is the live copy (`ac099e5`); the older repo copy is superseded | It is what runs, and it descends from the repo's last commit; every fix is diffed against reality |
| D2 | Rewrite as a single event-driven run (approach A), not a patch (B) or HA's stock `motion_light` (C) | B keeps the unbounded listener loop that failed twice (F1); C drops the memory and the holds the user wants |
| D3 | One run per cycle: `mode: single`, `max_exceeded: silent`; motion during a run is observed by waits inside the run | The step the run is at is the state, so nothing has to infer "did I dim this?" from light states, and a retrigger cannot undo a manual change (F6) |
| D4 | No light-change listener; the memory is a snapshot of the on-lights at the moment the dim begins | The state is needed only to undo the dim and at the next entry; this removes F1 and F2 at the root |
| D5 | Entry: restore the memory, else all synced lights on; lights already on at entry are left alone | User choice "as last left"; a light switched on by hand must not be overridden |
| D6 | A manual off stays off until the room is empty: within a run the only turn-on is undoing the own dim, and only while some light is on; step d ends the run and keeps the memory | User choice; the previous memory is a better next state than "all off" |
| D7 | Holds are conditions, held while **any** is true, re-checked every 30 s, capped by `max_hold` (default 60, 1–720 min); free-form wait actions are removed | User choice. HA cannot time out an arbitrary action sequence; free-form waits caused the bathroom stall and the living-room deadlock (F10). Every live room's holds are alternatives, so "any" fits |
| D8 | `hold_before_dim` replaces `wait_actions_before_dim` with the same meaning | Kitchen, Inner living room and Entrance hold dimmed today; the input keeps each room's behaviour and gets a name that matches holds |
| D9 | Every loop pass needs a real event or a timer; the only untimed wait is "the room falls quiet" | User requirement: no stalls, no loops without end. It also makes the bound testable (T15) |
| D10 | Recovery triggers `start` and `reloaded`: lights on → run the cycle; lights off → stop | A cancelled run left lights on forever (F8). `reloaded` stays only if the test proves the event arrives (V3) |
| D11 | The delay keeps its split: ⅔ before the dim, ⅓ dimmed | Compatible with the seven configs; zero-length phases are safe (§2) |
| D12 | The dim touches only on-lights with a numeric brightness, each to max(1, round(b × pct)); 0 or 1 skips it | F4, F9; per light keeps the room's relative levels; brightness 0 would switch off early |
| D13 | Lux uses numeric readings only; none numeric → ignored; checked only at entry into a dark room | F5; a dead sensor must never keep a room dark; a lit room must still be able to turn off |
| D14 | `multiple: true` on lights and lux sensors, with string normalisation | F3, and a UI-created automation from the old blueprint keeps working |
| D15 | The memory is a `scene.create` scene named after the automation; lost at an HA restart, fallback all on | No helper for the user to create; losing the memory costs one "all on" |
| D16 | No `system_log.write` | Traces record every step; the baseline logged a warning per step (F12) |
| D17 | Light calls use `continue_on_error: true` | One failing light must not abort the run and leave the others on, which is the stall class again |
| D18 | The seven configs are migrated at deploy, in the same reload as the blueprint; input names stay where the meaning is unchanged | All seven are the owner's YAML packages; one atomic swap; they are all off, so nothing changes in the house until a room is switched on |
| D19 | Inner living room and Entrance hold dimmed; the living rooms hold on each other's motion; the bathroom holds while housekeeping is on, the speaker plays, or (amended by D25) the raw humidity is above 60 % | User choices 2026-09-25. The original "humidity_change > 0" (rising = the shower is running) cannot be used: that sensor no longer exists (§2) |
| D26 | The undo of the dim is per light: the brightness of every light the dim changes is remembered in a run variable; on motion each of those lights that is still on gets it back; the memory scene is not used for the undo | Task 3 review, 2026-09-26: restoring the whole memory scene turned a light switched off by hand during the dim back on whenever another light was still on, against D6. Per-light undo also frees the undo from the memory scene, so a failed `scene.create` or a stale scene can no longer mis-restore. Cost: two more steps in the cycle |
| D27 | Right after the dim, a trigger sensor that is already `on` counts as motion and the undo runs at once (step "Dim: motion?") | Final review I1: the dimmed wait only reacts to a change to `on`, so motion that started while the dim commands were being sent was noticed only when that wait timed out — up to ⅓ of the delay (5 min in the Kitchen) dimmed with people in the room. Cost: one more step in the cycle |
| D28 | The no-memory fallback turns the synced lights on with `brightness_pct: 100` (HA drops it for on/off-only lights) | Final review I2: Z-Wave and Zigbee dimmers resume their last level on a plain turn-on, and the last level is the dimmed one, so every memory loss made the room darker (255 → 76 → 23); "all on" in D5 means full brightness. Cost if wrong: after a memory loss the lights come on at full rather than at the last level |
| D29 | The memory is restored only if at least one of its lights has a value (`has_value`); otherwise all on | Final review M2: with every memory light `unavailable` the restore turned nothing on and the run ended at step d, leaving the occupant in the dark |
| D25 | At deploy the room files get today's entity ids: the Inner living room automation becomes "Dining room: Motion active lights" (id `dining_room_motion_active_lights`, the dining-room chandelier and motion sensor; its file keeps its path), the living room loses the piano light, the kitchen and bathroom lights get their `…_lights` names, and the bathroom holds on `sensor.master_bathroom_motion_sensor_humidity` > 60 % | Six of the 2024 entity ids no longer exist (§2), so the migrated automations would never work as written. Joachim chose the rename (2026-09-26) and a raw-humidity threshold ("nobody has been showering there for months"). 60 % sits above every reading of the last ten days (max 54); it is a guess until a shower is measured (V6) |
| D20 | Tests in `tests/motion_lights/` with their own conftest and a separate mutation script; shared HA pin, plus one run on 2026.9.3 before deploy | Stays out of the cabin's files; the home instance runs a newer HA than the pin |
| D21 | Deploy needs `sudo`, asked before first use; backups, config check, restore and stop on failure | Root-owned config; user rule: never half-complete a deploy |
| D22 | Current HA syntax throughout | F12; supported by the test HA and the instance |
| D23 | After every motion wait, a sensor already `on` counts as motion | A sensor that turned on between two waits would otherwise be missed, and an occupied room would dim |
| D24 | The memory is restored only if every light in it is still in `synced_lights`; otherwise all synced lights go on | Added while planning (Review Focus): the memory survives an automation reload, so after a light is removed from a room its old snapshot would switch that light on from the wrong room, the F7 failure again |

## 10. To verify (tests or device)

V1–V3 were answered by a throwaway spike against HA 2026.8.3 on 2026-09-25 (all yes); the suite pins them.

| # | Question | Where | If "no" |
|---|---|---|---|
| V1 | Does a `scene.create` scene expose `entity_id` listing its lights? **Yes** (`['light.room_a']`) | test | detect the memory by the scene state existing instead |
| V2 | Does `condition: or` accept an empty `conditions` list and evaluate false? **Yes** | test | guard the hold with `hold_conditions \| count > 0` |
| V3 | Does a reloaded automation receive `automation_reloaded`? **Yes**, changed and unchanged configs alike | test | drop the `reloaded` trigger; document that a reload mid-run leaves lights on until the next motion |
| V4 | Does the bathroom speaker report `playing` while playing? | device, acceptance | map the hold to the states it reports |
| V5 | Do all synced lights report `brightness` when on? **Yes**: every existing synced light has `supported_color_modes: ['brightness']` (registry, 2026-09-26) | done | — |
| V6 | Does a shower push `sensor.master_bathroom_motion_sensor_humidity` above 60 %, and does it fall back below within a reasonable time? | device, first shower after deploy | adjust the threshold in the bathroom's `hold_conditions`; `max_hold` caps a threshold that is too low |

## 11. Limitations (not in this design)

- A sensor stuck `on` keeps the lights on: it looks like a room in use.
- Lights switched on by hand in an empty room stay on until motion, an HA start or a reload starts a run.
- The memory is lost at an HA restart and at every scene reload — the UI scene editor reloads on each save
  (`components/homeassistant/scene.py:202`, `platform.async_reset()`). The next entry then turns every synced
  light on at full brightness (D28) and the next dim rebuilds the memory.
- A hold releases up to 30 s after its conditions turn false; a hold longer than `max_hold` (a long clean) dims and
  switches the room off, and motion brings the lights back.
- Lux is checked only when entering a dark room, not while the room is in use.
