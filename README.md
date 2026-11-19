# home-assistant-blueprints

Blueprints for my Home Assistant installations. Each blueprint is importable straight from this repository.

## Cabin auto-lock policy (`automation/cabin_auto_lock.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Fautomation%2Fcabin_auto_lock.yaml)

Keeps a TTLock door free while a cabin is in use and secures it when the cabin settles, so nobody types the code
more than once per visit. Requires the [hass-ttlock](https://github.com/jbergler/hass-ttlock) integration (v0.15
or newer) and Home Assistant 2025.4 or newer.

| State | On the lock | When |
|---|---|---|
| **Occupied** | a passage window from the arrival until 23:59 (or the night time); auto-lock stays armed | any successful unlock (fingerprint, code, app). The first unlock of a stay still auto-locks once and is undone; every later unlock that day stays unlocked |
| **Resting** | window ended; bolt locked if "lock the bolt when resting" (default on) | R minutes after the first bedroom motion, or M minutes after the last living-area motion, while someone is home or the bedroom was active |
| **Vacant** | window ended, bolt locked | D minutes after the last tracked phone left with nothing moving or unlocking inside; V minutes after the last motion with nobody home; at once on an explicit lock (keypad lock key, app, dashboard, voice); or at the night time |

**Rooms and departures.** Kitchen or living-room motion means someone is up: the door stays free for the awake
delay M after the last such motion. The first bedroom motion after that brings the settle forward to R minutes
later; later bedroom motion never postpones it, and the next kitchen or living-room motion makes the cabin awake
again. A motion sensor that lost its idle and stays `on` keeps the door free only while it keeps reporting
motion, for at most M (V once everyone tracked has left) after its last report. When no tracked person has been on the site for the departure
delay D, and nothing moved and nobody unlocked inside since, the door locks and the window ends at once (with Departure lock on). If
something did move or unlock, someone untracked is probably inside: then nothing keeps the door free longer
than the vacancy delay V after the last motion. Only arrivals postpone the settle by P; departures, moves
between zones on the site and GPS jumps shorter than D do not. Every delay can be changed in the automation's
settings. Values of M below about 75 min risk locking the door on someone who sits still: a motion sensor can
stay silent for up to an hour while a person lies still a few metres away. The default 45 keeps the earlier behaviour.
Occupancy sensors that report only changes keep the door free for at most M (V once everyone tracked has left) after they turn on.

Why a passage window: the lock's own firmware ends it, so if Home Assistant, the gateway or the network fails during
a stay the door still locks when the window ends, at 23:59 (or at the night time). Home Assistant ends it earlier,
at the settle, once the cabin goes quiet. If Home Assistant cannot end it (it is down, or the gateway is unplugged),
an unlocked door stays unlocked until 23:59 or the night time. The window is written once per arrival and never
rewritten while it is live: in the field, rewrites of a live window coincided with the lock relocking an open door.
A failed write leaves the normal auto-lock in force. The blueprint never disables auto-lock and never unlocks the
door except to undo the lock's own countdown within 90 s of an arrival.

**Enabling this blueprint takes over the lock's passage-mode schedule.** Guest hours set in the TTLock app are
overwritten; the lock holds one schedule.

### Before you create the automation

1. **Create two `input_datetime` helpers** with *date and time* (Settings → Devices & services → Helpers → Create
   helper → Date and/or time), one pair per lock: "vacancy not before" and "passage window until". They make the
   timers restart-proof. The second one reads `2000-01-01 00:00` while no window is written, and `2000-07-01 00:00`
   after a Home Assistant start until the next settle or arrival replaces it; leave it alone.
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
| Timers | Awake delay (M) / Vacancy delay (V) / Unlock delay (U) | 45 / 45 / 45 min | M while someone tracked is present; V once nobody has been present for D; U after an unlock (at most V once everyone tracked has left) |
| Timers | Resting delay (R) / presence delay P | 15 / 20 min | R after the first bedroom motion; P after an arrival |
| Timers | armed seconds S | 30 s | re-armed only when a settle finds auto-lock disabled |
| Departure | lock when everyone has left / Departure delay (D) | on / 5 min | 0 = at once |
| Resting policy | lock the bolt | on | off leaves an unlocked door unlocked while the household is here but quiet |
| Occupancy | activity motion sensors | none | living areas: keep the door free; a sensor that stays `on` keeps it free only while it keeps reporting; occupancy sensors that report only changes keep it free for at most M (V once everyone tracked has left) after they turn on |
| Occupancy | resting motion sensors | none | bedrooms: the first motion after living-area motion brings the settle forward to R minutes later; never keep the door free; recent bedroom motion marks the cabin as resting rather than vacant |
| Occupancy | presence | none | persons or trackers; present = home or any zone inside the home zone; an arrival after an absence of at least D postpones settling by P; when nobody has been present for D, the departure lock applies; presence marks resting |
| Occupancy | trusted operators | none | names as shown by the last-operator sensor; empty = anyone |
| Night | lock at night / night time | off / 23:00 | also ends a window written before it (rounded down to the minute); a window written after it runs to 23:59 |
| Safety | undo stale countdown / window | on / 90 s | |
| Safety | on failure | none | actions after a failed settle; every 5 minutes while an arrival window cannot be written during a stay; once, 5–10 minutes after the settle time, when a settle cannot end the window, but not while the lock or its auto-lock switch is unavailable, nor when Home Assistant restarted or the automation was reloaded later than 7 minutes before that time (a persistent notification is always created) |
| State output | state helper, on occupied / resting / vacant | none | the `input_select` from step 2 and hooks |

Design and decisions: `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md`,
`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1),
`docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (amendment 2) and
`docs/superpowers/specs/2026-11-17-cabin-auto-lock-room-occupancy-design.md` (rooms and departures).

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

## Daylight level (`template/daylight_level.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Ftemplate%2Fdaylight_level.yaml)

One value per day saying how light or dark it gets at Home Assistant's location: midnight sun and polar night in
the Arctic, and how dark the night gets further south. It is calculated from the date and the home location, so it
needs no sensors, and is recalculated every hour on the hour, at start-up and when the location changes. Requires
Home Assistant 2026.8 or newer.

| State | `level` | The day |
|---|---|---|
| `midnight_sun` | −4 | the sun never sets |
| `no_dusk` | −3 | the sun sets, but it stays twilight all night |
| `civil_dusk` | −2 | the night gets no darker than civil dusk (−6° … −12°) |
| `nautical_dusk` | −1 | no darker than nautical dusk (−12° … −18°) |
| `astronomical_dusk` | 0 | a full night |
| `polar_night` | 1 | the sun never rises; civil twilight at noon |
| `civil_polar_night` | 2 | nautical twilight at best |
| `nautical_polar_night` | 3 | astronomical twilight at best |
| `astronomical_polar_night` | 4 | dark all day |

Attributes: `level`, `peak_elevation` and `low_elevation` (the day's highest and lowest sun elevation, rounded like
`sun.sun`), `polar_night` (the polar class alone, `none` when the sun rises) and `dusk_dawn` (the deepest dusk of the
day: `astronomical`, `nautical`, `civil` or `none`).

The sun counts as risen by the almanac rule, its top edge above the horizon, which gives the published dates (Tromsø:
polar night 28 Nov – 14 Jan). Home Assistant's own sunrise calculation reports no sunrise on about five more days at
each end of the polar night, so on those days a `sun` sunrise trigger does not fire although this sensor says the sun
rises. Just south of the Arctic Circle (about 66.3°–67.4° N) the level never reaches `polar_night`, yet Home
Assistant reports no sunrise for weeks: at Bodø from 7 Dec to 6 Jan.

Template blueprints are used from YAML:

```yaml
template:
  - use_blueprint:
      path: jmgiaever/daylight_level.yaml
    name: Daylight level
    unique_id: daylight_level
```

If `template:` is new in your configuration, restart Home Assistant once; later changes need only Developer tools →
YAML → Template entities.

If the import button does not offer template blueprints in your version, copy the file into
`config/blueprints/template/jmgiaever/` by hand.

## Period of day (`template/period_of_day.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Ftemplate%2Fperiod_of_day.yaml)

The sun's current part of the day from `sun.sun`: `day`, `sunrise`/`sunset` (civil twilight), `dawn`/`dusk`
(nautical and astronomical twilight) and `night`, with the attributes `twilight` (`day`, `civil`, `nautical`,
`astronomical`, `night`) and `dusk_dawn` (the deepest dusk the sun is below right now). `day` uses the same almanac
edge as the daylight level, so on a polar-night day it never shows `day`.

| State | `sun.sun` elevation |
|---|---|
| `day` | above −0.44° (the sun's top edge above the horizon) |
| `sunrise` / `sunset` | −0.44° … −6° (civil twilight), rising / setting |
| `dawn` / `dusk` | −6° … −18° (nautical and astronomical twilight), rising / setting |
| `night` | below −18° |

`twilight` names the band (`day`, `civil`, `nautical`, `astronomical`, `night`); `dusk_dawn` names the deepest dusk
the sun is below right now (`astronomical`, `nautical`, `civil`, `none`).

```yaml
template:
  - use_blueprint:
      path: jmgiaever/period_of_day.yaml
    name: Period of day
    unique_id: period_of_day
```

For the sun's elevation itself as a sensor (the old `elevation_on_earth` template sensor), enable the sun integration's
`sensor.sun_solar_elevation`, which is disabled by default.

Design and decisions: `docs/superpowers/specs/2026-09-25-daylight-level-design.md`.


## Development

```
uv sync --group dev
uv run pytest -q
uv run python scripts/mutation_check.py
uv run python scripts/mutation_check_templates.py
```

Tests run a real Home Assistant core pinned to the version on the target installation (see `pyproject.toml`).

## Other blueprints

`automation/lights_turned_on_by.yaml`, `automation/cast_lovelace_on_motion.yaml`,
`script/notify_user.yaml`, `script/create_device_class_groups.yaml` — older, undocumented.
