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
| `sun.sun` state | `components/sun/entity.py:165`: `above_horizon` iff elevation > 0 (refracted centre) |
| `sun.sun` `rising` | `components/sun/entity.py:266`: `next_noon < next_midnight`, so it flips at solar noon and solar midnight whether or not the sun crosses the horizon |
| `sun.sun` events | `next_rising`/`next_setting` use astral's sunrise/sunset: top edge at the horizon, geometric −0.833° |
| Phase bounds | `components/sun/entity.py:252-264`: HA's own phase code uses `>=` on each lower bound (civil −6, nautical −12) |
| Location | `helpers/sun.py:32-33`: `sun.sun` uses `hass.config.latitude/longitude`; `components/zone/__init__.py:393-402` builds `zone.home` from the same values and `:381-385` updates it on a core-config change |
| Built-in elevation sensor | `components/sun/sensor.py:80-84`: `solar_elevation` sensor exists, disabled by default |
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
| Level at Hytta (astral oracle, §4 rules) | 2026-09-25 `astronomical_dusk`; next changes **2026-11-26 → `polar_night`**, 2027-01-17 → `astronomical_dusk`, 2027-03-27 → `nautical_dusk`, 2027-04-12 → `civil_dusk` |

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
- **Horizon rule** (polar night 2025/26, midnight sun 2026):

  | | Polar night, centre > 0° | Polar night, top edge | Midnight sun, centre | Midnight sun, top edge |
  |---|---|---|---|---|
  | Bodø 67.28° | 15–27 Dec (13 d) | none | 2 Jun – 10 Jul | 1 Jun – 12 Jul |
  | Tromsø 69.65° | 26 Nov – 15 Jan (51 d) | 27 Nov – 14 Jan (49 d) | 20 May – 24 Jul | 19 May – 25 Jul |
  | Nordkapp 71.17° | 19 Nov – 22 Jan | 20 Nov – 21 Jan | 13 May – 31 Jul | 12 May – 1 Aug |

- **Night-side classes south of the Arctic Circle** (2026, single midnight per date, illustrative; exact dates come
  from the D1 oracle): Oslo has no astronomical night 22 Apr – 21 Aug and no nautical dusk 12 May – 31 Jul; Trondheim
  has no civil dusk 23 May – 20 Jul.

## 3. Scope and non-goals

In scope: `template/daylight_level.yaml`, `template/period_of_day.yaml`, their tests and mutations, README sections,
deployment to Hytta and the acceptance run.

Not in scope:
- `time_date`: not a template; its YAML still loads, so it stays in the user's configuration.
- `elevation_on_earth`: replaced by enabling the sun integration's `solar_elevation` sensor (§8, D15).
- Blueprint inputs (location override, custom thresholds), the almanac top-edge horizon, terrain horizons, and
  migrating existing automations (there are none).

## 4. Behaviour

### 4.1 Shared bands

Every classification in both blueprints uses one band function on an elevation **rounded to 2 decimals**:

| Band | Elevation *e* |
|---|---|
| `day` | *e* > 0 |
| `civil` | −6 ≤ *e* ≤ 0 |
| `nautical` | −12 ≤ *e* < −6 |
| `astronomical` | −18 ≤ *e* < −12 |
| `night` | *e* < −18 |

**Deepest dusk** of a band (used by both `dusk_dawn` attributes): `night` → `astronomical`, `astronomical` →
`nautical`, `nautical` → `civil`, `civil` and `day` → `none`. It names the deepest dusk (or dawn) boundary the sun is
below.

### 4.2 `daylight_level`

For the local calendar date *D* (HA's time zone):
- **peak** = apparent elevation at the solar noon of *D*.
- **low** = the lower of the apparent elevations at the two solar midnights around that noon (the one that starts
  *D*'s solar day and the one that ends it).

Both are rounded to 2 decimals. The state is decided by the peak when the sun does not rise, otherwise by the low:

| `level` | State | Rule |
|---|---|---|
| −4 | `midnight_sun` | band(peak) = `day` and band(low) = `day` |
| −3 | `no_dusk` | band(peak) = `day`, band(low) = `civil` |
| −2 | `civil_dusk` | band(peak) = `day`, band(low) = `nautical` |
| −1 | `nautical_dusk` | band(peak) = `day`, band(low) = `astronomical` |
| 0 | `astronomical_dusk` | band(peak) = `day`, band(low) = `night` |
| 1 | `polar_night` | band(peak) = `civil` |
| 2 | `civil_polar_night` | band(peak) = `nautical` |
| 3 | `nautical_polar_night` | band(peak) = `astronomical` |
| 4 | `astronomical_polar_night` | band(peak) = `night` |

Attributes: `level` (integer above), `peak_elevation`, `low_elevation` (the rounded values), `polar_night` (`none`
when band(peak) = `day`, otherwise the state name of levels 1–4), `dusk_dawn` (deepest dusk of band(low); filled in on
polar-night days as well).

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
without `day`: that is the sky's real sequence, and under the centre rule (D7) it happens exactly on the days the
level is ≥ 1.

### 4.4 Updates and restarts

`daylight_level` is recalculated at 00:00:00 local, at HA start, after `template.reload`, and when `zone.home`'s
latitude or longitude changes. After a restart it shows the restored value until the `start` trigger recalculates it
(seconds). `period_of_day` re-renders on every `sun.sun` change.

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
`elevation_on_earth` is the sun integration's `solar_elevation` sensor.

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

Transits for date *D* and longitude *lon* (east positive): *t0* = *D* at 12:00 UTC (noon) or 00:00 UTC of *D* and of
*D*+1 (the two midnights), minus 4·*lon* minutes; then *t* = *t0* − *EoT*(*t0*) minutes.

Geometric elevations: peak = 90 − |lat − *δ*(noon)|; each midnight = |lat + *δ*(midnight)| − 90.

Refraction (astral `refraction_at_zenith`, geometric elevation *h*, result in degrees): 0 if *h* ≥ 85; for *h* > 5:
(58.1/tan *h* − 0.07/tan³ *h* + 0.000086/tan⁵ *h*)/3600; for *h* > −0.575:
(1735 + *h*(−518.2 + *h*(103.4 + *h*(−12.79 + 0.711 *h*))))/3600; otherwise (−20.774/tan *h*)/3600. Apparent =
*h* + refraction, then round to 2 decimals.

### 6.2 `daylight_level` structure

A trigger-based template blueprint. The shape below fixes the triggers and where the arithmetic lives; the Jinja
itself is written in the plan:

```yaml
triggers:
  - trigger: time
    at: "00:00:00"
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
- `tests/solar_oracle.py`: expected peak, low and class from **astral itself** (`noon(o, D)`; the lower of
  `midnight(o, D)` and `midnight(o, D+1)`; §4.1 bands on values rounded to 2 decimals), independent of the Jinja port.
- `tests/test_20_daylight_level.py`, through the real entity:
  - **D1 sweep:** every day of 2026 at the nine probe places: `peak_elevation`/`low_elevation` within 0.01° of the
    oracle, state equal to the oracle's class, `level`/`polar_night`/`dusk_dawn` consistent with the state. Budget
    60 s; if it is slower, the plan reduces it to every transition day ±3 plus one day a week.
  - **D2 exact boundaries:** latitude tuned until the sensor's own `peak_elevation` or `low_elevation` is exactly
    0.00, −6.00, −12.00 or −18.00, asserting the §4.1 rule (peak 0.00 → `polar_night`; low 0.00 → `no_dusk`;
    low −6.00 → `no_dusk`; peak −6.00 → `polar_night`; …).
  - **D3 local midnight:** at Tromsø the state changes at 00:00 Europe/Oslo on the first polar-night day, not at
    00:00 UTC; the same across the 2026-10-25 DST change.
  - **D4 recalculation:** no `zone.home` → `unavailable`; a core-config location change and a `template.reload` each
    recalculate at once.
  - **D5 centre rule end to end:** with the real `sun` integration at Tromsø on a polar-night day, 10-minute steps
    for 24 h: `sun.sun` never `above_horizon`, `period_of_day` never `day`, level `polar_night`; a level-0 day shortly
    before, with a peak of at least 0.1° (so `sun.sun`'s sampling interval cannot miss it), has at least one
    `above_horizon`.
  - **D6 restart:** with a stale restored state from an earlier date (`mock_restore_cache`), the `start` trigger
    replaces it with today's value.
- `tests/test_21_period_of_day.py`, with a fake `sun.sun`:
  - **P1 table:** elevations {5, 0.01, 0, −0.01, −5.99, −6, −6.01, −11.99, −12, −12.01, −17.99, −18, −18.01, −30} ×
    `rising` {true, false} → exact state, `twilight`, `dusk_dawn`, icon.
  - **P2:** missing `elevation` or `rising` → `unavailable`, no template error in the log.
- **Mutations:** a separate `scripts/mutation_check_templates.py` with (file, name, anchor, replacement) entries that
  runs only `tests/test_20_*.py` and `tests/test_21_*.py`; CI gets one more step. `scripts/mutation_check.py` is not
  touched (D17). Each must turn at least one test red:
  1. drop the refraction term; 2. `>= -6` → `> -6` in the band rule; 3. classify unrounded values; 4. only tonight's
  midnight instead of the lower of the two; 5. `lat + δ` → `lat - δ` for the low; 6. drop polar precedence;
  7. UTC date instead of local; 8. drop the 00:00 trigger; 9. drop the reload trigger; 10. swap `sunrise`/`sunset`
  on `rising`; 11. drop `period_of_day`'s availability.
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
4. `check_config`, then, with the user's go-ahead, **restart** (`docker restart -t 60 homeassistant`, as in the
   cabin deploys): the template integration is not loaded yet, so there is no `template.reload` (§2.3, D19). On
   first load HA also populates `blueprints/template/` with core's example blueprint; that is expected.
5. With the user's confirmation, enable `sensor.sun_solar_elevation`.

Later updates of the blueprints use `template.reload`.

**Acceptance** (report measured numbers; anything not measured is reported as not verified):

| # | Check | Pass when |
|---|---|---|
| B1 | Both entities after the restart | present, states in the allowed sets, `daylight_level` = `astronomical_dusk` with a value rendered by the `start` trigger (not restored: there is nothing to restore on first load), no template errors in the log since boot |
| B2 | `peak_elevation` vs `sun.sun` | within 0.05° of the highest recorded `sun.sun` elevation within ±10 min of that day's `next_noon`; the same for `low_elevation` around solar midnight |
| B3 | `period_of_day` over one evening | every state change coincides with `sun.sun` crossing that band's boundary (times and elevations from the recorder) |
| B4 | No side effects | no `lock`/`ttlock` service calls at boot and no automation errors since boot; the cabin automation back `on` (as in cabin acceptance A9b) |
| B5 | Level changes at local midnight | not observable on the deploy day; covered by D3. **Follow-up live check 2026-11-26 00:00 Europe/Oslo**: `astronomical_dusk` → `polar_night` (and 2027-01-17 back), timestamps from the recorder |
| B6 | Import via the My-HA button for `domain: template` | after the merge (needs the GitHub raw URL) |

At Hytta (≈ 70°N) the expected level until 2026-11-25 is `astronomical_dusk` (§2.3).

## 9. Decisions record

| # | Decision | Reason |
|---|---|---|
| D1 | **Two blueprints, one entity each**: `daylight_level` and `period_of_day` | HA allows one entity per template blueprint (`template/config.py:293-307`); the period changes many times a day from `sun.sun`, the level at most once a day from date and place, so each is tested and kept or dropped on its own. User approved (section 1) |
| D2 | `daylight_level`'s **state is one nine-value scale** from `midnight_sun` to `astronomical_polar_night`, with a numeric `level` −4…4 | New automations use plain state triggers; the state means something south of the Arctic Circle ("so it will work outside of the arctic region"); the sign reads lighter/darker than an ordinary day, so `level > 0` is polar night of any depth |
| D3 | States are plain strings, no `enum` device class | Template sensors have no `options` (`template/sensor.py:67`); the description lists the values |
| D4 | **Shared bands** `day` > 0 ≥ `civil` ≥ −6 > `nautical` ≥ −12 > `astronomical` ≥ −18 > `night`, on values rounded to 2 decimals | `sun.sun`'s state uses > 0 (`sun/entity.py:165`); HA's phase code uses ≥ on lower bounds (`sun/entity.py:252-264`); rounding like `sun.sun` makes an exact −6.00 classify the same in both; fixes the original's 0.00 → `night` and its −6/−18 disagreements |
| D5 | `period_of_day` keeps the six state names, `twilight`, the icon logic and the **instantaneous `dusk_dawn`** | The user's vocabulary; the user chose "Both" for `dusk_dawn` |
| D6 | Both `dusk_dawn`s name the deepest dusk below the band; `false` becomes the string `none`; exact −6/−12/−18 move one band against the original | One attribute type for automations to compare; kept in step with `twilight` by D4. User approved |
| D7 | **Horizon for `polar_night`/`midnight_sun` = refracted centre at 0°** (`sun.sun`'s state), not the almanac top edge (geometric −0.833°) | User's choice. Level ≥ 1 exactly when `sun.sun` never reports `above_horizon` and `period_of_day` never reports `day`. Cost: Bodø gets 13 polar-night days the almanac does not have; Tromsø's period is 26 Nov – 15 Jan against the published 27 Nov – 14 Jan (§2.4) |
| D8 | Peak and low are **calculated** from date and location with astral's NOAA arithmetic plus astral's refraction | Known from 00:00, no gaps after restarts or a fresh install; probe: 0.01° and 0 class mismatches 2026–2028. Rejected: sampling `sun.sun` at noon (level late until noon, gaps), the Spencer series (0.44–0.65°, 3–11 mismatches a year), `sun.sun` event times (only civil dawn/dusk exposed, cannot separate nautical from astronomical) |
| D9 | Day = **local calendar date**; peak at its solar noon; low = the **lower of the two solar midnights** around that noon | `midnight_sun` then means the sun stays up for the whole solar day around today's noon, and the dusk class is the darker of last night and tonight; independent of time-zone quirks |
| D10 | Location from `zone.home`'s `latitude`/`longitude` | Same `hass.config` source as `sun.sun`, follows core-config updates (`zone/__init__.py:381-402`, `helpers/sun.py:32-33`) |
| D11 | `daylight_level` is **trigger-based** (00:00:00 local, HA start, `event_template_reloaded`, `zone.home` latitude/longitude) with the formula once in `variables:`. Replaces "state-based, re-rendered each minute" from the design conversation | State-based variables render once at startup (`template_entity.py:488-495`), so a date-dependent value there would freeze; the alternative copies ≈15 lines into 7 templates. Cost: after a restart the restored value shows until `start` fires. User approved |
| D12 | `period_of_day` stays **state-based**, reading only `sun.sun`, with an `availability` guard | No time dependency of its own; the guard removes the startup error |
| D13 | **No blueprint inputs** | The location is HA's own and the classes are fixed; an input can come when a need appears |
| D14 | `homeassistant: min_version: 2026.8.0` | 2026.8.3 is the only version tested; lower it after testing an older core |
| D15 | `elevation_on_earth` is dropped in favour of the sun integration's `solar_elevation` sensor; `time_date` stays in the user's configuration | The sensor exists, disabled by default (`sun/sensor.py:80-84`); `time_date` is not a template and still loads (`time_date/sensor.py:43`) |
| D16 | Tests use **astral as the oracle**, not a second copy of the port | A copy would pass whatever the port got wrong; astral is what `sun.sun` uses, so agreement with astral is agreement with HA |
| D17 | Template mutations live in a **separate** `scripts/mutation_check_templates.py` running only the template tests, plus one CI step; the cabin script is untouched | Running the whole cabin suite per template mutation is slow; the cabin script belongs to another feature and is not restructured for this one |
| D18 | Template tests are `test_20_*`/`test_21_*`; `hass_config_dir` gains one additive copy step | Master uses `test_00`–`test_13`; the fixture change cannot alter what the cabin tests see |
| D19 | The **first** deploy restarts HA; later blueprint updates use `template.reload`. B5 is a follow-up on 2026-11-26, B6 after the merge | The template integration is not loaded on Hytta (§2.3), and a new top-level integration only loads at startup; the cabin automation has been through restarts before (cabin acceptance A9/A9b). The design conversation had assumed a reload, before the device was checked |
| D20 | Hytta's latitude is recorded rounded to whole degrees only | The repository is public |
| D21 | Sweep runtime budget 60 s, fallback to transition days ±3 plus weekly samples | `pytest-timeout` fails a test at 120 s |
| D22 | On Hytta the entries go in a new `/config/templates.yaml` behind `template: !include templates.yaml` | Matches how `configuration.yaml` already includes `automations.yaml`, `scripts.yaml` and `scenes.yaml`; keeps the one-line change to `configuration.yaml` easy to back out |

## 10. To verify on the device

Checked 2026-09-25, results in §2.3: version, how `template:` would be held (it is absent), free entity ids, template
repair issues, latitude (rounded) and next level change, the `sun` entry and `solar_elevation`'s registry state.

On the deploy day, repeat: the version is still 2026.8.3 and both entity ids are still free.

## 11. Limitations and future work

- Terrain is ignored: a mountain can hide a sun that is "up" by the formula and by `sun.sun`.
- The level describes the solar day around local noon; darkness at a given moment is `period_of_day`'s job.
- The NOAA series is the one astral uses and is accurate for roughly 1800–2100; agreement with astral holds as long
  as HA keeps using astral's algorithm.
- Possible later inputs: an almanac (top-edge) horizon option, a zone other than `zone.home`, lowering
  `min_version` after testing older cores.
