# home-assistant-blueprints

Blueprints for my Home Assistant installations. Each blueprint is importable straight from this repository.

## Cabin auto-lock policy (`automation/cabin_auto_lock.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fcabin_auto_lock.yaml)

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
4. If you update the blueprint file on an installation whose instance predates the two helpers, the automation shows
   as `unavailable` (no error is logged) until the instance is edited to fill the new required inputs.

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

## Motion detected lights (`automation/motion_detected_lights.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fmotion_detected_lights.yaml)

Switches a room's lights on with motion and off once the room has been quiet for the delay. Home Assistant 2025.4
or newer.

- **As last left.** When the dim starts, the lights that are on are saved; the next entry into a dark room restores
  them. Without a saved state (first use, after an HA restart or a scene reload) every light goes on at full
  brightness.
- **Dim, then off.** Two thirds of the delay at full brightness, the last third dimmed. Motion during the dim brings
  the lights back.
- **A light switched off by hand stays off** until the room has been empty; motion never switches it back on while
  the room is in use.
- **Holds.** The countdown waits while any hold condition is true (housekeeping, a shower, music), re-checked every
  30 s, never longer than the maximum hold. Coupling open rooms is a condition on the other room's motion sensor.
- **Never stuck.** One run per room; every loop waits for a real sensor event or a timer. Lights that are on when
  HA starts or the automations reload are switched off after the delay.

| Input | Default | Notes |
|---|---|---|
| Trigger sensors | required | motion, door; the room is in use while any is on |
| Lights | required | |
| Lux sensors / threshold | none / -1 | checked only when motion starts in a dark room; -1 = off |
| Dim to | 0.3 | fraction of each light's own brightness; 0 or 1 = no dim |
| Delay | 3 min | from quiet (and the end of any hold) to off |
| Hold while | none | conditions; any true = hold |
| Hold at full brightness | on | off = dim first, then hold dimmed |
| Maximum hold | 60 min | |

Upgrading from the 2023 version: `after_wait_actions` and `wait_actions_before_dim` are gone. Express each wait as a
hold condition (for example `input_boolean.housekeeping_mode` is `on`) and set *Hold at full brightness* to what
`wait_actions_before_dim` was.

Design and decisions: `docs/superpowers/specs/2026-09-25-motion-detected-lights-design.md`.

## Development

```
uv sync --group dev
uv run pytest -q
uv run python scripts/mutation_check.py
```

Tests run a real Home Assistant core pinned to the version on the target installation (see `pyproject.toml`).

## Other blueprints

`automation/lights_turned_on_by.yaml`, `automation/cast_lovelace_on_motion.yaml`,
`script/notify_user.yaml`, `script/create_device_class_groups.yaml` — older, undocumented.
