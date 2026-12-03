# Daylight level and period of day — template blueprints — design

**Status:** draft for review, 2026-09-25. Branch `worktree-feat+polarnight-lvl`, based on `master` at `d0fda62`.
**Evidence:** Home Assistant core 2026.8.3 and astral 2.2 as installed in the repo's venv (file:line references in
§2), and throwaway probes run during the design conversation 2026-09-24/25 (Python, not committed; their results are
recorded in §2.4 and the durable version of the accuracy probe is test D1).
**Target:** two new blueprints in this repository, deployed to Hytta.

## 1. Goal

The user's `period_of_day` sensor is written in the legacy `sensor: - platform: template` format. HA 2026.8.3 no
longer loads that format: it raises a repair issue and creates no entity. The sensor also classifies inconsistently
at its band edges (an elevation of exactly 0.00 falls through to `night`; −6 and −18 are classified differently by the
state, the `twilight` attribute and the icon) and errors at startup while `sun.sun` has no elevation yet.

This design turns it into template blueprints and adds what the branch is named for, a **daily polar-night level**,
extended at the user's request ("I want the dusk dawn ones too, so it will work outside of the arctic region") to a
single scale of how light or dark a day is: from midnight sun, through nights that never reach full darkness, to the
four depths of polar night. The level is for **new automations**; nothing reads `sensor.period_of_day` today.

## 2. Verified context

### 2.1 Home Assistant core 2026.8.3 (read in `.venv/lib/python3.14/site-packages/homeassistant/`)

| Item | Fact |
|---|---|
| Legacy template platform | `components/template/helpers.py:193-197`: with no discovery info (legacy YAML) it creates the "platform template not supported" repair issue and returns without entities |
| Template blueprints | `domain: template`; an instance is `template: - use_blueprint: {path, input}`. Core ships `components/template/blueprints/inverted_binary_sensor.yaml`. Files live in `/config/blueprints/template/<author>/` |
| One entity per blueprint | `components/template/config.py:293-307`: "more than one platform defined per blueprint", "more than one {platform} entity defined in blueprint"; `name` and `unique_id` beside `use_blueprint` are moved onto that entity |
| Inputs optional | `components/blueprint/schemas.py:95,116`: `input` defaults to `{}` in the blueprint and in the instance |
| Import | `components/template/helpers.py:85-96` registers a `DomainBlueprints` for `template`; `components/blueprint/websocket_api.py:123-130` imports any registered domain. The frontend's import dialog and the My-HA button are **not** verified for `template` |
| State-based variables | `components/template/template_entity.py:287-294,488-495`: rendered **once** in `_async_template_startup` and passed to `TrackTemplate` as fixed values |
| Trigger-based variables | `components/template/coordinator.py:134-136,153-154`: rendered after **every** trigger |
| Trigger entity restore | `components/template/trigger_entity.py:55-62`: restores the last state when no trigger has produced data yet; `components/template/sensor.py:184-185` |
| Trigger entity availability | `helpers/trigger_template_entity.py:201,273`: `availability` is rendered with the trigger's variables |
| Reload event | `components/template/__init__.py:84` fires `event_template_reloaded` after `template.reload`. Before that, `_process_config` (`:190-204`) awaits each new coordinator's `async_setup`, which attaches its triggers at once while HA is running (`components/template/coordinator.py:77-80`), so the new entity's reload trigger receives the event; if it fires before the entity is added, the entity renders that trigger's data instead of restoring (`trigger_entity.py:55-60`) |
| Start trigger | Trigger coordinators attach on `EVENT_HOMEASSISTANT_START` (`components/template/coordinator.py:81-84`); `homeassistant: start` fires on the later `EVENT_HOMEASSISTANT_STARTED` when armed before it (`components/homeassistant/triggers/homeassistant.py:66-69`) |
| No enum for template sensors | `components/template/sensor.py:67`: `device_class` is accepted, there is no `options` |
| `sun.sun` elevation | `components/sun/entity.py:290-292`: `round(astral.sun.elevation(observer, now), 2)`; astral applies refraction by default (`astral/sun.py:676-680`) |
| `sun.sun` state | `components/sun/entity.py:165` with `components/sun/const.py:13`: `above_horizon` iff the **refracted** elevation > `ELEVATION_HORIZON` = **−0.833°** (the sunrise depression applied to an already refracted value). *Corrected 2026-09-25: an earlier draft said > 0°* |
| `sun.sun` `rising` | `components/sun/entity.py:266`: `next_noon < next_midnight`, so it flips at solar noon and solar midnight whether or not the sun crosses the horizon |
| `sun.sun` events and sun triggers | `next_rising`/`next_setting`, the `sun` trigger and `condition: sun` use astral 2.2's `sunrise`/`sunset` (`time_of_transit`, `astral/sun.py:307-360`). It tests twice: first with declination at 00:00 UTC and zenith `90.267 − refraction` = 89.744° (raises "no sunrise" unless the geometric peak is above **+0.256°**), then at the refined time with `+ refraction` (90.789°, where the returned times lie: geometric ≈ −0.79°). So HA's **polar night is about 5 days longer at each end** than the almanac (§2.4); its midnight-sun days equal the almanac's. Characterised by a test (§7) |
| Configured height | `helpers/sun.py:44` passes `hass.config.elevation` to astral, but it is an `int` (`core_config.py:547`) and astral only lowers the horizon for a `float` (`astral/sun.py:332`), so HA's sun events ignore it (Hytta: 12 m) |
| `sun.sun` polls | `Sun` is an `Entity` without `_attr_should_poll = False`, added through an `EntityComponent` (`components/sun/__init__.py:59-61`); its poll timer outlives an entry unload, which matters only to the test harness (§7) |
| Phase bounds | `components/sun/entity.py:252-264`: HA's own phase code uses `>=` on each lower bound (civil −6, nautical −12) |
| Location | `helpers/sun.py:32-33`: `sun.sun` uses `hass.config.latitude/longitude`; `components/zone/__init__.py:393-402` builds `zone.home` from the same values and `:381-385` updates it on a core-config change |
| Built-in elevation sensor | `components/sun/sensor.py:80-84`: `solar_elevation` sensor exists, disabled by default |
| `sun.sun` does not record `elevation`, `rising`, `next_noon` | `components/sun/entity.py:93-105`: `_unrecorded_attributes` lists `azimuth`, `elevation`, `rising`, `next_dawn`, `next_dusk`, `next_midnight`, `next_noon`, `next_rising`, `next_setting`. Found by the whole-branch review 2026-09-27: a recorder query against `sun.sun`'s attributes for B2/B3 raises `KeyError`; `sensor.sun_solar_elevation`'s **state** (not an attribute) is recorded normally — it is a plain `SensorEntity` with no such override (`components/sun/sensor.py:80-90`), `entity_registry_enabled_default=False`, 2-decimal degrees from the same `round(...)` as `sun.sun`'s elevation (`components/sun/entity.py:290-297`) |
| Template maths | `helpers/template/extensions/math.py:32-50`: `pi`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan2`, `log` |
| `time_date` YAML | `components/time_date/sensor.py:43`: `async_setup_platform` still loads the YAML platform |

### 2.2 This repository at `d0fda62`

- Tests run a real HA 2026.8.3 through `pytest-homeassistant-custom-component==0.13.357`; `pytest-timeout` fails a
  test after 120 s (`pyproject.toml`).
- `tests/conftest.py:93-98`: an autouse `fixed_wall_clock` starts every test at 2026-09-23 14:00 local.
  `tests/conftest.py:101-107`: `hass_config_dir` copies only the cabin blueprint.
- Cabin test files are `test_00` … `test_13`.
- `scripts/mutation_check.py:205-213`: every mutation runs the whole suite with `-x` under a 30-minute cap; the list is
  specific to `automation/cabin_auto_lock.yaml`. CI (`.github/workflows/test.yml`) runs ruff, pytest and that script.

### 2.3 Hytta (read-only over the SSH master, 2026-09-25 18:4x)

| Item | Fact |
|---|---|
| Version | `/config/.HA_VERSION` = 2026.8.3 |
| `configuration.yaml` | `default_config:`, `automation:`/`script:`/`scene:` each `!include` a file; **no `template:` key, no packages**. `default_config` does not depend on `template` (`components/default_config/manifest.json`) |
| Template integration | **Not loaded** (indirect: no `template:` key, no template config entries, and `/config/blueprints/template/` is absent although the integration's setup populates it, `components/template/__init__.py:46-51`). So `template.reload` does not exist there yet |
| Pasted configuration | Not on Hytta: no YAML mentions `period_of_day`, `elevation_on_earth` or `platform: template`; no template repair issue (9 issues, none from `template`). It comes from another installation |
| Entity ids | `sensor.period_of_day` and `sensor.daylight_level` are free |
| Sun | `sun` config entry loaded; `sensor.sun_solar_elevation` exists with `disabled_by: integration` |
| Location | latitude ≈ 70°N (rounded, D20), time zone Europe/Oslo |
| Level at Hytta | 2026-09-25 `astronomical_dusk`. Next changes computed under the **first draft's centre rule**: 2026-11-26 → `polar_night`, 2027-01-17 back. Under the almanac rule (D7) polar night starts a day or two later and ends a day or two earlier (Tromsø: 28 Nov – 14 Jan); the exact dates are recomputed on the device before deploying (§10) |

### 2.4 Probe results (throwaway, 2026-09-24/25)

- **Latitude thresholds.** The winter-solstice peak is ≈ 90° − lat − 23.44°, so a level whose threshold is *t* begins
  at lat ≈ 66.56° − *t*: sun below the horizon all day from 66.6°, civil polar night from 72.6°, nautical from 78.6°,
  astronomical from 84.6°. Mainland Norway (Nordkapp peaks at −4.54°) only reaches `polar_night`.
- **Spencer declination series:** max error 0.44–0.65° against astral, 3–11 days a year in the wrong class
  (e.g. Tromsø 2026-01-16: astral +0.03°, Spencer −0.31°). Rejected.
- **NOAA arithmetic ported from astral** (§6.1), evaluated at the computed solar noon and midnight, rounded to 2
  decimals: max difference 0.01° and **0 class mismatches** on every day of 2026, 2027 and 2028 at Oslo, Bodø,
  Tromsø, Nordkapp, Longyearbyen, Ny-Ålesund, 84.6°N, 88°N and McMurdo (77.85°S). This probe was Python; the Jinja
  port is proven by test D1.
- **Horizon rules** (polar night 2026/27, midnight sun 2026; astral runs, corrected 2026-09-25):

  | | Tromsø 69.65° polar night | Bodø 67.28° polar night | Nordkapp 71.17° polar night | Tromsø midnight sun |
  |---|---|---|---|---|
  | **Almanac** (geometric peak > −0.833°, the spec's rule, D7) | 28 Nov – 14 Jan (48 d) | none | 20 Nov – 22 Jan (64 d) | 18 May – 24 Jul |
  | HA 2026.8.3 as implemented (astral 2.2 raises "no sunrise") | 23 Nov – 20 Jan (59 d) | 7 Dec – 6 Jan (31 d) | 16 Nov – 26 Jan (72 d) | 18 May – 24 Jul |
  | `sun.sun` state (refracted > −0.833°) | 29 Nov – 12 Jan (45 d) | none | 22 Nov – 20 Jan (60 d) | 16 May – 26 Jul |
  | Refracted centre > 0° (the first draft's rule) | 26 Nov – 16 Jan (52 d) | 16–27 Dec (12 d) | — | 20 May – 23 Jul |

  Published: Tromsø 27/28 Nov – 14/15 Jan; Bodø has no polar night. Geometric −0.833° is refracted −0.436° by
  astral's refraction formula.

- **Night-side classes south of the Arctic Circle** (2026, single midnight per date, illustrative; exact dates come
  from the D1 oracle): Oslo has no astronomical night 22 Apr – 21 Aug and no nautical dusk 12 May – 31 Jul; Trondheim
  has no civil dusk 23 May – 20 Jul.

## 3. Scope and non-goals

In scope: `template/daylight_level.yaml`, `template/period_of_day.yaml`, their tests and mutations, README sections,
deployment to Hytta and the acceptance run.

Not in scope:
- `time_date`: not a template; its YAML still loads, so it stays in the user's configuration.
- `elevation_on_earth`: replaced by enabling the sun integration's `solar_elevation` sensor (§8, D15).
- Blueprint inputs (location override, custom thresholds), terrain horizons, reproducing HA's own sunrise check
  (D23), and migrating existing automations (there are none).

## 4. Behaviour

### 4.1 Shared bands

**Whether the sun is up** follows the almanac (D7): its top edge above the horizon, i.e. a **geometric** centre
elevation above −0.833°. `daylight_level` decides sunrise and sunset on its geometric values. `period_of_day` only
has `sun.sun`'s refracted elevation, so it uses the refracted equivalent, −0.436°, as `e > −0.44` on the 2-decimal
value.

**The depth bands** are on the refracted elevation *e* **rounded to 2 decimals** (like `sun.sun`):

| Band | Refracted elevation *e* |
|---|---|
| `day` (period_of_day only) | *e* > −0.44 |
| `civil` | −6 ≤ *e* (and not `day`) |
| `nautical` | −12 ≤ *e* < −6 |
| `astronomical` | −18 ≤ *e* < −12 |
| `night` | *e* < −18 |

**Deepest dusk** of a band (used by both `dusk_dawn` attributes): `night` → `astronomical`, `astronomical` →
`nautical`, `nautical` → `civil`, `civil` and `day` → `none`. It names the deepest dusk (or dawn) boundary the sun is
below.

### 4.2 `daylight_level`

For the local calendar date *D* (HA's time zone):
- **peak** = elevation at the solar noon of *D*.
- **low** = the lower of the elevations at the two solar midnights around that noon (the one that starts *D*'s solar
  day and the one that ends it).
- **rises** = geometric peak > −0.833°; **sets** = geometric low ≤ −0.833° (almanac, D7).

The solar noon used is the one that falls on the local date *D*; where the time zone is far from the longitude's
mean solar time — Chukotka east of 180°, Tonga, the Line Islands — that is a day away from the UTC-date convention
astral uses, D26.

The reported `peak_elevation`/`low_elevation` are refracted and rounded to 2 decimals like `sun.sun`; the depth bands
use those rounded values. The state is decided by the peak when the sun does not rise, otherwise by the low:

| `level` | State | Rule |
|---|---|---|
| −4 | `midnight_sun` | rises and does not set |
| −3 | `no_dusk` | rises, sets, band(low) = `civil` |
| −2 | `civil_dusk` | rises, sets, band(low) = `nautical` |
| −1 | `nautical_dusk` | rises, sets, band(low) = `astronomical` |
| 0 | `astronomical_dusk` | rises, sets, band(low) = `night` |
| 1 | `polar_night` | does not rise, band(peak) = `civil` |
| 2 | `civil_polar_night` | does not rise, band(peak) = `nautical` |
| 3 | `nautical_polar_night` | does not rise, band(peak) = `astronomical` |
| 4 | `astronomical_polar_night` | does not rise, band(peak) = `night` |

Attributes: `level` (integer above), `peak_elevation`, `low_elevation` (the rounded refracted values), `polar_night`
(`none` when the sun rises, otherwise the state name of levels 1–4), `dusk_dawn` (deepest dusk of band(low); filled
in on polar-night days as well).

Icon: `midnight_sun` → `mdi:weather-sunny`; `no_dusk`, `civil_dusk`, `nautical_dusk` → `mdi:weather-sunset`;
`astronomical_dusk` → `mdi:theme-light-dark`; levels 1–4 → `mdi:weather-night`.

Unavailable when `zone.home` has no numeric `latitude` and `longitude`.

### 4.3 `period_of_day`

Reads only `sun.sun` (`elevation`, `rising`).

| band(elevation) | State | `twilight` | Icon |
|---|---|---|---|
| `day` | `day` | `day` | `mdi:weather-sunny` |
| `civil` | `sunrise` if rising else `sunset` | `civil` | `mdi:weather-sunset-up` / `-down` |
| `nautical` | `dawn` if rising else `dusk` | `nautical` | same |
| `astronomical` | `dawn` if rising else `dusk` | `astronomical` | same |
| `night` | `night` | `night` | `mdi:weather-night` |

Attribute `dusk_dawn` = deepest dusk of band(elevation), instantaneous. Unavailable unless `sun.sun`'s `elevation` is a
number and `rising` is a boolean.

On a polar-night day `rising` still flips at solar noon, so the period goes `dawn` → `sunrise` → `sunset` → `dusk`
without `day`: that is the sky's real sequence. With both blueprints on the almanac horizon (D7) this happens on the
days the level is ≥ 1; the only disagreement is a peak within about 0.001° of the edge, where the refracted −0.44 on
2 decimals and the geometric −0.833 can fall on different sides.

### 4.4 Updates and restarts

`daylight_level` is recalculated every hour on the hour (so the new day lands at 00:00 local, or at 01:00 where a DST
change skips midnight, D25), at HA start, after `template.reload`, and when `zone.home`'s latitude or longitude
changes. After a restart it shows the restored value until the `start` trigger recalculates it
(normally seconds; at most an hour, §11). `period_of_day` re-renders on every `sun.sun` change.

### 4.5 Worked examples (astral 2.2, final rules)

| Place, date | peak | low | State | `level` | `dusk_dawn` |
|---|---|---|---|---|---|
| Oslo 59.91°, 2026-06-21 | 53.54 | −6.60 | `civil_dusk` | −2 | `civil` |
| Oslo, 2026-12-21 | 6.78 | −53.52 | `astronomical_dusk` | 0 | `astronomical` |
| Trondheim 63.43°, 2026-06-21 | 50.02 | −3.03 | `no_dusk` | −3 | `none` |
| Tromsø 69.65°, 2026-06-21 | 43.80 | 3.31 | `midnight_sun` | −4 | `none` |
| Tromsø, 2026-09-25 | 19.45 | −21.48 | `astronomical_dusk` | 0 | `astronomical` |
| Tromsø, 2026-12-21 | −2.98 | −43.78 | `polar_night` | 1 | `astronomical` |
| Longyearbyen 78.22°, 2026-03-20 | 11.80 | −12.01 | `nautical_dusk` | −1 | `nautical` |
| Longyearbyen, 2026-12-21 | −11.63 | −35.21 | `civil_polar_night` | 2 | `astronomical` |

## 5. Blueprint interface

Files: `template/daylight_level.yaml` and `template/period_of_day.yaml` (the repo's flat `<domain>/<name>.yaml`
layout). No inputs. Metadata: `name`, a `description` listing every state and attribute, `domain: template`,
`source_url`, `author`, `homeassistant: min_version: 2026.8.0`.

Instance configuration:

```yaml
template:
  - use_blueprint:
      path: jmgiaever/daylight_level.yaml
    name: Daylight level          # → sensor.daylight_level
    unique_id: daylight_level
  - use_blueprint:
      path: jmgiaever/period_of_day.yaml
    name: Period of day           # → sensor.period_of_day
    unique_id: period_of_day
```

README: one section per blueprint with the import button, the instance snippet and the state table; a note that
`elevation_on_earth` is the sun integration's `solar_elevation` sensor; a note that the level follows the almanac, so
HA's own sunrise trigger does not fire on about five days at each end of the polar night that the level calls lit
(D23).

## 6. Implementation notes

### 6.1 Solar arithmetic (ported from `astral/sun.py`, all angles in degrees, trig on radians)

For a UTC instant with Unix timestamp *ts*: *jc* = (*ts*/86400 + 2440587.5 − 2451545) / 36525, then

- *L0* = (280.46646 + *jc*(36000.76983 + 0.0003032 *jc*)) mod 360
- *M* = 357.52911 + *jc*(35999.05029 − 0.0001537 *jc*)
- *e* = 0.016708634 − *jc*(0.000042037 + 0.0000001267 *jc*)
- *C* = sin *M*·(1.914602 − *jc*(0.004817 + 0.000014 *jc*)) + sin 2*M*·(0.019993 − 0.000101 *jc*) + sin 3*M*·0.000289
- *Ω* = 125.04 − 1934.136 *jc*; *λ* = *L0* + *C* − 0.00569 − 0.00478 sin *Ω*
- *ε* = 23 + (26 + (21.448 − *jc*(46.815 + *jc*(0.00059 − 0.001813 *jc*)))/60)/60 + 0.00256 cos *Ω*
- declination *δ* = asin(sin *ε* · sin *λ*)
- *y* = tan²(*ε*/2); equation of time *EoT* (minutes) = 4 · deg(*y* sin 2*L0* − 2*e* sin *M* + 4*ey* sin *M* cos 2*L0* −
  0.5*y*² sin 4*L0* − 1.25*e*² sin 2*M*)

Transits for date *D* and longitude *lon* (east positive): *t0* = *D* at 12:00 UTC (noon), minus 4·*lon* minutes;
where that instant's local calendar date (HA's configured time zone) is not *D*, shift *t0* by a whole day (±86400 s)
until it is (D26); the two midnights are then *t0* − 12 h and *t0* + 12 h. Then *t* = *t0* − *EoT*(*t0*) minutes.

Geometric elevations: peak = 90 − |lat − *δ*(noon)|; each midnight = |lat + *δ*(midnight)| − 90. **rises** = geometric
peak > −0.833; **sets** = the lower geometric midnight ≤ −0.833 (unrounded, D7).

Refraction (astral `refraction_at_zenith`, geometric elevation *h*, result in degrees): 0 if *h* ≥ 85; for *h* > 5:
(58.1/tan *h* − 0.07/tan³ *h* + 0.000086/tan⁵ *h*)/3600; for *h* > −0.575:
(1735 + *h*(−518.2 + *h*(103.4 + *h*(−12.79 + 0.711 *h*))))/3600; otherwise (−20.774/tan *h*)/3600. Apparent =
*h* + refraction, then round to 2 decimals.

### 6.2 `daylight_level` structure

A trigger-based template blueprint. The shape below fixes the triggers and where the arithmetic lives; the Jinja
itself is in the plan (prototyped against HA 2026.8.3 while the plan was written):

```yaml
triggers:
  - trigger: time_pattern     # every hour on the hour (D25)
    minutes: 0
  - trigger: homeassistant
    event: start
  - trigger: event
    event_type: event_template_reloaded
  - trigger: state
    entity_id: zone.home
    attribute: latitude
  - trigger: state
    entity_id: zone.home
    attribute: longitude
variables:
  # lat, lon, D from now(), the transits, peak, low, bands, state, level — one copy of §6.1
sensor:
  - state: "{{ state_name }}"
    availability: "{{ location_ok }}"
    icon: "{{ icon_name }}"
    attributes: {level: ..., peak_elevation: ..., low_elevation: ..., polar_night: ..., dusk_dawn: ...}
```

*D* is `now()`'s local date; the 12:00/00:00 UTC instants are built from its ISO date string, not from local
midnight, so DST does not move them.

### 6.3 `period_of_day` structure

State-based. The band rule (≈5 lines) appears in the state, `twilight`, `dusk_dawn` and icon templates; `availability`
guards all of them.

## 7. Repository, tests, CI

- Blueprints in `template/`; README sections as in §5.
- `tests/conftest.py`: `hass_config_dir` additionally copies `template/*.yaml` to `blueprints/template/jmgiaever/`.
  Nothing else in the cabin fixtures changes.
- `tests/template_helpers.py`: location, set-up, `recalc` (fires `event_template_reloaded`) and `unload_templates`
  (a `template.reload` with `template: []`, so the midnight trigger's timer does not outlive a test; the harness fails
  on lingering timers).
- `tests/solar_oracle.py`: expected peak, low and class from **astral itself** (`noon(o, D)`; the lower of
  `midnight(o, D)` and `midnight(o, D+1)`; rise/set on astral's geometric elevation against −0.833; §4.1 depth bands
  on refracted values rounded to 2 decimals), independent of the Jinja port.
- `tests/test_20_daylight_level.py`, through the real entity:
  - The oracle reproduces §4.5.
  - **D1 sweep:** every day of 2026 at the nine probe places: `peak_elevation`/`low_elevation` within 0.01° of the
    oracle, state, `level`, `polar_night` and `dusk_dawn` equal to the oracle's. Prototype: 0.5–0.7 s per place.
  - **D2 exact boundaries:** latitude bisected until the sensor's own `peak_elevation`/`low_elevation` is exactly
    −6.00, −12.00 or −18.00 with the raw value just below it (peak −6.00 → `polar_night`, low −6.00 → `no_dusk`, …),
    and bisected to where `polar_night` and `midnight_sun` begin, where astral's geometric peak/low must be −0.833°
    within 0.01°.
  - **D4 (first half):** no `zone.home` → `unavailable`.
- `tests/test_22_daylight_level_lifecycle.py`:
  - **D3 local midnight:** at Tromsø the state changes at 00:00 Europe/Oslo on the first polar-night day, not at
    00:00 UTC; the peak follows the local date across the 2026-10-25 DST change.
  - **D4 recalculation:** `zone.home` appearing, a core-config location change and a real `template.reload` each
    recalculate at once.
  - **D5 almanac end to end:** with the real `sun` integration at Tromsø, 10-minute steps: on the first polar-night
    day `period_of_day` never shows `day` (but does show `sunrise` and `sunset`); on a lit day before it with a peak
    above −0.3° it does. Marked `expected_lingering_timers` because of `sun.sun`'s poll timer (§2.1). A
    **characterisation test** pins HA's longer no-sunrise window (§2.1): on the eve of the almanac polar night HA
    reports no sunrise; if HA changes this, the test fails and §2.1, D23 and the README note are revisited.
  - **D6 restart:** with a stale restored state (`mock_restore_cache_with_extra_data`) and HA not yet running, the
    `start` trigger replaces it with today's value.
    *Note 2026-12-03 (W-10):* d6 now restores the stale state through HA's own `RestoreStateData` load of
    `core.restore_state` instead of the plugin's `mock_restore_cache_with_extra_data`. On HA 2026.11 that mock fills
    a lookup HA no longer reads, so d6 failed there without any fault in the blueprint
    (`docs/superpowers/investigations/2026-12-03-daylight-level-ha-2026-11.md`).
  - Tests that depend on the midnight turn freeze the clock at their own date **before** setting up the templates;
    otherwise the time trigger schedules from the harness's fixed 2026-09-23 and a later jump fires it late by luck.
- `tests/test_23_daylight_level_edges.py` (the plan's Review Focus): a place west of Greenwich (Utqiaġvik, every day of
  2026), every day of 2027 and the leap year 2028 at the nine places, a DST change that skips local midnight
  (America/Santiago, 2026-09-06), the local date in a far-east time zone (McMurdo in Pacific/Auckland), integer
  coordinates, and a place east of the date line whose zone is far from the longitude's mean solar time (Egvekinot,
  Asia/Anadyr, every day of 2026, D26).
- `tests/test_21_period_of_day.py`, with a fake `sun.sun`:
  - **P1 table:** elevations {5, 0, −0.43, −0.44, −5.99, −6, −6.01, −11.99, −12, −12.01, −17.99, −18, −18.01, −30} ×
    `rising` {true, false} → exact state, `twilight`, `dusk_dawn`, icon; and a state change follows `sun.sun`.
  - **P2:** no `sun.sun`, no attributes, no `elevation`, no `rising` or a non-numeric elevation → `unavailable`, and no
    warning in the log.
- **Mutations:** a separate `scripts/mutation_check_templates.py` with (file, name, anchor, replacement) entries that
  runs only the four template test files; CI gets one more step. `scripts/mutation_check.py` is not touched (D17).
  Each must turn at least one test red (all 18 killed after the whole-branch review's D26 fix, 17 in the original
  prototype):
  `daylight_level`: 1. drop the refraction term; 2. depth band `> -6` instead of `>= -6`; 3. drop the rounding;
  4. low from tonight's midnight only; 5. `lat - δ` instead of `lat + δ` for the midnights; 6. drop polar precedence;
  7. UTC date instead of local; 8. drop the date-line shift (D26); 9. drop the hourly trigger; 10. a daily 00:00
  trigger instead of the hourly one; 11. drop the start trigger; 12. drop the reload trigger; 13. drop the
  `zone.home` triggers; 14. sunrise at 0 instead of −0.833; 15. sunset at 0 instead of −0.833.
  `period_of_day`: 16. swap `sunrise`/`sunset`; 17. drop the availability guard; 18. `day` above 0 instead of −0.44.
  Deliberately absent: dropping the equation-of-time correction (≤ 16 min shift of noon, ≈ 0.005°, below the
  rounding; it would only report a false survivor).

## 8. Deployment to Hytta and acceptance

Over the SSH master `~/.ssh/cm/lav918` (one YubiKey touch to open). Config in the docker volume
`/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data`.

**Pre-deploy checks (read-only):** done 2026-09-25 (§2.3); repeat the version and entity-id checks on the deploy day.

**Deploy** — stop before the next step if one fails:
1. Back up `configuration.yaml` (`.bak-<timestamp>`).
2. Copy both blueprints to `/config/blueprints/template/jmgiaever/`.
3. Create `/config/templates.yaml` with the two `use_blueprint` entries (§5) and add `template: !include
   templates.yaml` to `configuration.yaml`, the same pattern as `automation:`/`script:`/`scene:` (D22).
4. `check_config`.
5. With the user's confirmation, enable `sensor.sun_solar_elevation` in the UI (Settings → Devices & services →
   Entities → `sensor.sun_solar_elevation` → Enable). It is part of the already-loaded `sun` integration (§2.3), so
   this does not depend on the template deploy; doing it **before** the restart means the one restart below brings
   both the new template entities and the newly-enabled sensor online together, and B2/B3 (below) can use the first
   full day of its recorded states (found by the whole-branch review 2026-09-27: `sun.sun`'s `elevation` attribute is
   never recorded, §2.1, so B2/B3 must read this sensor's states instead, and enabling it only after the restart, as
   the original plan had it, would have left the deploy day's noon and the midnight before it unrecorded).
6. With the user's go-ahead, **restart** (`docker restart -t 60 homeassistant`, as in the cabin deploys): the
   template integration is not loaded yet, so there is no `template.reload` (§2.3, D19). On first load HA also
   populates `blueprints/template/` with core's example blueprint; that is expected.

Later updates of the blueprints use `template.reload`.

**Acceptance** (report measured numbers; anything not measured is reported as not verified):

| # | Check | Pass when |
|---|---|---|
| B1 | Both entities after the restart | present, states in the allowed sets, `daylight_level` = `astronomical_dusk` with a value rendered by the `start` trigger (not restored: there is nothing to restore on first load), no template errors in the log since boot |
| B2 | `peak_elevation`/`low_elevation` vs `sensor.sun_solar_elevation` | measured on **D+1**, the first full day after enabling the sensor (§8 step 5): `peak_elevation` within 0.05° of the highest `sensor.sun_solar_elevation` state within ±10 min of D+1's solar noon; `low_elevation` within 0.05° of the lowest state in the window spanning the midnight before that noon and the midnight after (`sun.sun`'s `elevation`, `rising` and `next_noon` attributes are never recorded, `components/sun/entity.py:93-105`, §2.1 — B2/B3 must read `sensor.sun_solar_elevation`'s **states**, recorded on every update as 2-decimal numbers, not `sun.sun`'s attributes) |
| B3 | `period_of_day` over D+1 | every `period_of_day` state change coincides with the last two `sensor.sun_solar_elevation` states straddling that band's edge (−0.44° day/civil, −6° civil/nautical, −18° nautical/astronomical), read from the recorder |
| B4 | No side effects | no `lock`/`ttlock` service calls at boot and no automation errors since boot; the cabin automation back `on` (as in cabin acceptance A9b) |
| B5 | Level changes at local midnight | not observable on the deploy day; covered by D3. **Follow-up live check at 00:00 Europe/Oslo on Hytta's first polar-night date** (recomputed on the device before deploying, §10; late November): `astronomical_dusk` → `polar_night`, and back in mid-January; timestamps from the recorder |
| B6 | Import via the My-HA button for `domain: template` | after the merge (needs the GitHub raw URL) |

At Hytta (≈ 70°N) the expected level on the deploy day (late September to mid-November) is `astronomical_dusk`.

B2/B3's recorder queries (`states` joined to `states_meta`, filtering `sensor.sun_solar_elevation`'s `state` column as
a float and skipping `unknown`/`unavailable`) were written against HA 2026.8's recorder schema and have not yet been
run on the device; they are to be verified there, and if a query needs fixing that is said in the acceptance report
(plan Task 8).

## 9. Decisions record

| # | Decision | Reason |
|---|---|---|
| D1 | **Two blueprints, one entity each**: `daylight_level` and `period_of_day` | HA allows one entity per template blueprint (`template/config.py:293-307`); the period changes many times a day from `sun.sun`, the level at most once a day from date and place, so each is tested and kept or dropped on its own. User approved (section 1) |
| D2 | `daylight_level`'s **state is one nine-value scale** from `midnight_sun` to `astronomical_polar_night`, with a numeric `level` −4…4 | New automations use plain state triggers; the state means something south of the Arctic Circle ("so it will work outside of the arctic region"); the sign reads lighter/darker than an ordinary day, so `level > 0` is polar night of any depth |
| D3 | States are plain strings, no `enum` device class | Template sensors have no `options` (`template/sensor.py:67`); the description lists the values |
| D4 | **Shared bands**: up/down by the almanac horizon (D7); depth bands `civil` ≥ −6 > `nautical` ≥ −12 > `astronomical` ≥ −18 > `night` on refracted values rounded to 2 decimals; `period_of_day`'s `day` is refracted > −0.44 | HA's phase code uses ≥ on lower bounds (`sun/entity.py:252-264`); rounding like `sun.sun` makes an exact −6.00 classify the same in both blueprints; fixes the original's 0.00 → `night` and its −6/−18 disagreements. Revised 2026-09-25 with D7 (the first draft had `day` > 0 on the false premise that `sun.sun`'s state uses 0) |
| D5 | `period_of_day` keeps the six state names, `twilight`, the icon logic and the **instantaneous `dusk_dawn`** | The user's vocabulary; the user chose "Both" for `dusk_dawn` |
| D6 | Both `dusk_dawn`s name the deepest dusk below the band; `false` becomes the string `none`; exact −6/−12/−18 move one band against the original | One attribute type for automations to compare; kept in step with `twilight` by D4. User approved |
| D7 | **Horizon = the true almanac**: the sun is up when its top edge is above the horizon, a geometric centre elevation above −0.833°; `daylight_level` decides rise/set on geometric values, `period_of_day` on the refracted equivalent (> −0.44) | User's choice (asked twice, 2026-09-25). The first choice, "centre like `sun.sun`'s state", rested on my false claim that `sun.sun`'s state uses 0° (it uses refracted > −0.833°, §2.1); the second question wrongly said the almanac also matches HA's sunrise triggers. With the corrected facts: the almanac matches published dates and yr.no (Tromsø 28 Nov – 14 Jan, Bodø none), HA's sunset side exactly, and does not change if HA fixes astral. Cost: HA's own sunrise check reports ~5 more no-sunrise days at each end (D23) and `sun.sun`'s state can say `above_horizon` about 0.4° longer |
| D8 | Peak and low are **calculated** from date and location with astral's NOAA arithmetic plus astral's refraction | Known from 00:00, no gaps after restarts or a fresh install; probe: 0.01° and 0 class mismatches 2026–2028. Rejected: sampling `sun.sun` at noon (level late until noon, gaps), the Spencer series (0.44–0.65°, 3–11 mismatches a year), `sun.sun` event times (only civil dawn/dusk exposed, cannot separate nautical from astronomical) |
| D9 | Day = **local calendar date**; peak at its solar noon; low = the **lower of the two solar midnights** around that noon | `midnight_sun` then means the sun stays up for the whole solar day around today's noon, and the dusk class is the darker of last night and tonight; independent of time-zone quirks |
| D10 | Location from `zone.home`'s `latitude`/`longitude` | Same `hass.config` source as `sun.sun`, follows core-config updates (`zone/__init__.py:381-402`, `helpers/sun.py:32-33`) |
| D11 | `daylight_level` is **trigger-based** (hourly on the hour per D25, HA start, `event_template_reloaded`, `zone.home` latitude/longitude) with the formula once in `variables:`. Replaces "state-based, re-rendered each minute" from the design conversation | State-based variables render once at startup (`template_entity.py:488-495`), so a date-dependent value there would freeze; the alternative copies ≈15 lines into 7 templates. Cost: after a restart the restored value shows until `start` fires. User approved |
| D12 | `period_of_day` stays **state-based**, reading only `sun.sun`, with an `availability` guard | No time dependency of its own; the guard removes the startup error |
| D13 | **No blueprint inputs** | The location is HA's own and the classes are fixed; an input can come when a need appears |
| D14 | `homeassistant: min_version: 2026.8.0` | 2026.8.3 is the only version tested; lower it after testing an older core |
| D15 | `elevation_on_earth` is dropped in favour of the sun integration's `solar_elevation` sensor; `time_date` stays in the user's configuration | The sensor exists, disabled by default (`sun/sensor.py:80-84`); `time_date` is not a template and still loads (`time_date/sensor.py:43`) |
| D16 | Tests use **astral as the oracle**, not a second copy of the port | A copy would pass whatever the port got wrong; astral is what `sun.sun` uses, so agreement with astral is agreement with HA |
| D17 | Template mutations live in a **separate** `scripts/mutation_check_templates.py` running only the template tests, plus one CI step; the cabin script is untouched | Running the whole cabin suite per template mutation is slow; the cabin script belongs to another feature and is not restructured for this one |
| D18 | Template tests are `test_20_*` … `test_23_*` with helpers in `tests/template_helpers.py` and `tests/solar_oracle.py`; `hass_config_dir` gains one additive copy step | Master uses `test_00`–`test_13`; the fixture change cannot alter what the cabin tests see (the whole suite, cabin tests included, passed with it in the prototype: 257 tests) |
| D19 | The **first** deploy restarts HA; later blueprint updates use `template.reload`. B5 is a follow-up on Hytta's first polar-night date, B6 after the merge | The template integration is not loaded on Hytta (§2.3), and a new top-level integration only loads at startup; the cabin automation has been through restarts before (cabin acceptance A9/A9b). The design conversation had assumed a reload, before the device was checked |
| D20 | Hytta's latitude is recorded rounded to whole degrees only | The repository is public |
| D21 | Sweep runtime budget 60 s per place, fallback to transition days ±3 plus weekly samples; measured 0.5–0.7 s per place in the prototype, so no fallback | `pytest-timeout` fails a test at 120 s; freezegun freezes `time.monotonic`, so the budget is enforced by pytest-timeout, not inside the test |
| D22 | On Hytta the entries go in a new `/config/templates.yaml` behind `template: !include templates.yaml` | Matches how `configuration.yaml` already includes `automations.yaml`, `scripts.yaml` and `scenes.yaml`; keeps the one-line change to `configuration.yaml` easy to back out |
| D23 | HA's own sunrise check (astral 2.2's first pass, §2.1) is **not** reproduced; a characterisation test pins the difference and the README tells users that HA's sunrise trigger does not fire on a few days the level calls lit | Reproducing it would copy a bug into the blueprint (Bodø would get 31 polar-night days that do not exist) and would drift the day HA fixes it; the test tells us when that happens |
| D24 | Test hygiene: `unload_templates` after each `daylight_level` test (a `template.reload` with `template: []`), and `expected_lingering_timers` only on the one test that loads the real `sun` integration | The harness fails on lingering timers; the hourly trigger's timer is ours to remove, `sun.sun`'s poll timer is core's (§2.1) and cannot be removed by unloading |
| D25 | The day turns on an **hourly** `time_pattern` trigger (`minutes: 0`), not a daily `time` trigger at 00:00. Amends D11 (2026-09-25, found while writing the plan) | Where a DST change skips local midnight (e.g. America/Santiago 2026-09-06, 00:00 → 01:00) a 00:00 trigger never fires, and the level would keep yesterday's value all day; the prototype showed exactly that (the daily variant fails only that test). Hourly costs 24 idempotent renders a day; an unchanged state writes nothing to the recorder |
| D26 | The solar noon is shifted by ±1 day until it falls on the local date | Found by the whole-branch review 2026-09-27: anchoring to the UTC date puts the day one ahead in zones like Asia/Anadyr west of 180° (8–10 wrong days a year at Egvekinot/Uelen/Wrangel); the oracle mirrors it and takes the zone, so it stays astral-based |

## 10. To verify on the device

Checked 2026-09-25, results in §2.3: version, how `template:` would be held (it is absent), free entity ids, template
repair issues, latitude (rounded), configured height (12 m, no effect: §2.1), the `sun` entry and `solar_elevation`'s
registry state.

On the deploy day: the version is still 2026.8.3, both entity ids are still free, and Hytta's polar-night dates are
recomputed under the almanac rule (dates only; the first-draft dates in §2.3 used the centre rule).

## 11. Limitations and future work

- Terrain is ignored: a mountain can hide a sun that is "up" by the almanac.
- HA's sunrise trigger and `next_rising` disagree with the level on about five days at each end of the polar night
  (D23); `sun.sun`'s `above_horizon` state uses yet another edge (§2.1).
- Just south of the Arctic Circle (about 66.3°–67.4° N) the level never reaches `polar_night`, yet Home Assistant
  reports no sunrise for weeks: at Bodø from 7 Dec to 6 Jan (§2.4).
- If the template integration finishes its setup after `EVENT_HOMEASSISTANT_STARTED`, the `start` trigger never
  fires (`homeassistant/components/homeassistant/triggers/homeassistant.py:66-68`); the hourly trigger then
  recalculates within the hour.
- The level describes the solar day around local noon; darkness at a given moment is `period_of_day`'s job.
- The NOAA series is the one astral uses and is accurate for roughly 1800–2100.
- Possible later inputs: a zone other than `zone.home`; lowering `min_version` after testing older cores.
