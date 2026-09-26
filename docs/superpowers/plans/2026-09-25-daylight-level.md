# Daylight level and period of day — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two Home Assistant template blueprints: `daylight_level` (one value per day from midnight sun to astronomical polar night, calculated from date and location) and `period_of_day` (the user's legacy sensor, fixed), with tests against a real HA core, a mutation check, README sections, and a deploy to Hytta.

**Architecture:** `template/daylight_level.yaml` is a trigger-based template sensor whose `variables:` port astral's NOAA solar arithmetic to Jinja once per trigger (hourly, start, reload, location change); `template/period_of_day.yaml` is a state-based template sensor reading `sun.sun`. Tests drive the real entities in HA 2026.8.3 and compare with astral itself (`tests/solar_oracle.py`), never with a copy of the Jinja.

**Tech Stack:** Home Assistant 2026.8.3 template blueprints (Jinja), Python 3.14, uv, pytest with `pytest-homeassistant-custom-component==0.13.357`, freezegun (`freezer`), astral 2.2 (bundled with HA), ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-09-25-daylight-level-design.md` (decisions D1–D25). Read it before starting; the plan argues from it.

**Provenance:** every code block below was run green against HA 2026.8.3 in a scratch copy of this repository while the plan was written (whole suite 263 passed, all 17 template mutations killed, ruff clean). The "expected" outputs are the ones observed there.

## Global Constraints

- Home Assistant core **2026.8.3** via `pytest-homeassistant-custom-component==0.13.357` (already pinned); run everything with `uv run` from the worktree root.
- Blueprints: `domain: template`, exactly **one entity** each, **no inputs**, `homeassistant: min_version: 2026.8.0`, `author: jmgiaever`, `source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/template/<file>`.
- `daylight_level` states, exactly: `midnight_sun` (−4), `no_dusk` (−3), `civil_dusk` (−2), `nautical_dusk` (−1), `astronomical_dusk` (0), `polar_night` (1), `civil_polar_night` (2), `nautical_polar_night` (3), `astronomical_polar_night` (4); attributes `level`, `peak_elevation`, `low_elevation`, `polar_night`, `dusk_dawn`.
- `period_of_day` states, exactly: `day`, `sunrise`, `sunset`, `dawn`, `dusk`, `night`; attributes `twilight`, `dusk_dawn`.
- Sun up/down = the almanac (D7): geometric centre > −0.833° in `daylight_level`; refracted `e > -0.44` in `period_of_day`. Depth bands on refracted values rounded to 2 decimals: civil ≥ −6 > nautical ≥ −12 > astronomical ≥ −18 > night (D4). `dusk_dawn` values: `astronomical`, `nautical`, `civil`, `none` (the string, never `false`).
- `daylight_level` triggers, exactly: `time_pattern` `minutes: 0` (D25), `homeassistant` `start`, `event` `event_template_reloaded`, `state` `zone.home` `attribute: latitude`, `state` `zone.home` `attribute: longitude`.
- Tests compare with **astral** (`tests/solar_oracle.py`), never with a Python copy of the Jinja (D16).
- Do **not** modify `scripts/mutation_check.py`, the cabin blueprint or cabin tests (D17, D18). The only change to `tests/conftest.py` is the additive copy step in Task 1.
- The repository is public: never write Hytta's exact coordinates into any committed file (D20); latitude rounded to whole degrees only.
- Commit message prefixes as in the repo: `feat(daylight-level): …`, `test(daylight-level): …`, `docs(daylight-level): …`, `ci(daylight-level): …`.
- Tests that depend on the clock crossing midnight freeze the clock at their own date **before** setting up the templates (spec §7).

## Review Focus

Inputs the spec implies but its D-tests do not exercise, most likely to bite first. Each has a test in the task that owns the code:

1. **A DST change that skips local midnight** (America/Santiago, 2026-09-06 00:00 → 01:00): the level must still move to the new date that day — a daily `00:00` trigger never fires there (D25). Test: `test_dst_change_that_skips_local_midnight`, Task 4.
2. **An installation in its own far-east time zone** (McMurdo in Pacific/Auckland): at 00:00:30 local it is still the previous day in UTC; the level must follow the local date. Test: `test_local_date_in_a_far_east_time_zone`, Task 4.
3. **A place west of Greenwich** (Utqiaġvik, Alaska, America/Anchorage): all nine probe places are at or east of 0°; the longitude sign in the transit times must hold for negative longitudes. Test: `test_west_of_greenwich_every_day_of_2026`, Task 3.
4. **Other years, including the leap year 2028**: the D1 sweep covers 2026 only. Test: `test_other_years_at_the_probe_places`, Task 3.
5. **Integer coordinates in `zone.home`** (a YAML `latitude: 70`): `is number` and the arithmetic must accept ints. Test: `test_integer_coordinates`, Task 3.

---

## File map

| File | Task | Responsibility |
|---|---|---|
| `tests/conftest.py` (modify, additive) | 1 | also copy `template/*.yaml` into the temp config dir |
| `tests/template_helpers.py` (create) | 1 | entity ids, instance config, `set_location`, `setup_templates`, `recalc`, `unload_templates` |
| `tests/solar_oracle.py` (create) | 1 | expected values from astral |
| `tests/test_20_daylight_level.py` (create, then extend) | 1, 3 | oracle check; D1, D2, D4 (first half) |
| `template/period_of_day.yaml` (create) | 2 | the fixed period-of-day sensor |
| `tests/test_21_period_of_day.py` (create) | 2 | P1, P2 |
| `template/daylight_level.yaml` (create, then modify) | 3, 4 | the level sensor |
| `tests/test_23_daylight_level_edges.py` (create, then extend) | 3, 4 | Review Focus 1–5 |
| `tests/test_22_daylight_level_lifecycle.py` (create) | 4 | D3, D4, D5, D6 |
| `scripts/mutation_check_templates.py` (create) | 5 | 17 template mutations |
| `.github/workflows/test.yml` (modify) | 5 | run the template mutation check |
| `README.md` (modify) | 6 | two blueprint sections, development command |
| `docs/superpowers/acceptance/<date>-daylight-level-hytta.md` (create) | 8 | deploy and acceptance record |

---

### Task 1: Test harness for template blueprints and the astral oracle

**Files:**
- Modify: `tests/conftest.py:101-107` (the `hass_config_dir` fixture)
- Create: `tests/template_helpers.py`
- Create: `tests/solar_oracle.py`
- Create: `tests/test_20_daylight_level.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces (used by Tasks 2–5):
  - `tests/template_helpers.py`: `TZ = "Europe/Oslo"`, `LEVEL = "sensor.daylight_level"`, `PERIOD = "sensor.period_of_day"`, `template_config(*names: str) -> dict`, `async set_location(hass, lat: float, lon: float, tz: str = TZ) -> None`, `async setup_templates(hass, *names: str, zone: bool = True) -> None`, `async recalc(hass) -> None`, `async unload_templates(hass) -> None`. Names are `"daylight_level"` and `"period_of_day"`.
  - `tests/solar_oracle.py`: `PLACES: list[tuple[str, float, float]]`, `TROMSO: tuple[float, float]`, `HORIZON = -0.833`, `@dataclass Day(peak: float, low: float, state: str, level: int, polar_night: str, dusk_dawn: str)`, `day(lat, lon, date) -> Day`, `geometric_peak(lat, lon, date) -> float`, `geometric_low(lat, lon, date) -> float`, `first_day(lat, lon, state: str, start: date, days: int = 400) -> date`.

- [ ] **Step 1: Set up the worktree's environment and record the baseline**

Run:
```bash
uv sync --group dev
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2
uv run ruff check .
```
Expected: the cabin suite passes (`… passed`), `All checks passed!`. Write the passed count down; later tasks add to it.

- [ ] **Step 2: Add the template copy step to `hass_config_dir`**

In `tests/conftest.py`, replace:
```python
    shutil.copy(BLUEPRINT, dest / "cabin_auto_lock.yaml")
    return hass_tmp_config_dir
```
with:
```python
    shutil.copy(BLUEPRINT, dest / "cabin_auto_lock.yaml")
    # The template blueprints (tests/test_2x_*), where HA looks for domain: template blueprints.
    template_dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "template" / "jmgiaever"
    template_dest.mkdir(parents=True, exist_ok=True)
    for source in (REPO / "template").glob("*.yaml"):
        shutil.copy(source, template_dest / source.name)
    return hass_tmp_config_dir
```
(`template/` does not exist yet; the glob is empty until Task 2.)

- [ ] **Step 3: Create `tests/template_helpers.py`**

```python
"""Helpers for the template blueprint tests (template/*.yaml): location, set-up, recalculation."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

TZ = "Europe/Oslo"
LEVEL = "sensor.daylight_level"
PERIOD = "sensor.period_of_day"

INSTANCES = {
    "daylight_level": {"use_blueprint": {"path": "jmgiaever/daylight_level.yaml"},
                       "name": "Daylight level", "unique_id": "daylight_level"},
    "period_of_day": {"use_blueprint": {"path": "jmgiaever/period_of_day.yaml"},
                      "name": "Period of day", "unique_id": "period_of_day"},
}


def template_config(*names: str) -> dict:
    return {"template": [INSTANCES[n] for n in names]}


async def set_location(hass: HomeAssistant, lat: float, lon: float, tz: str = TZ) -> None:
    """Move HA (and so zone.home and sun.sun) to lat/lon, in Europe/Oslo unless another time zone is given."""
    await hass.config.async_update(latitude=lat, longitude=lon, time_zone=tz)
    await hass.async_block_till_done()


async def setup_templates(hass: HomeAssistant, *names: str, zone: bool = True) -> None:
    if zone:
        assert await async_setup_component(hass, "zone", {})
    assert await async_setup_component(hass, "template", template_config(*names))
    await hass.async_block_till_done()


async def recalc(hass: HomeAssistant) -> None:
    """Fire the event a template.reload ends with; daylight_level recalculates on it."""
    hass.bus.async_fire("event_template_reloaded")
    await hass.async_block_till_done()


async def unload_templates(hass: HomeAssistant) -> None:
    """Remove the template entities and their triggers, so daylight_level's hourly time trigger does not outlive
    the test (the harness fails on lingering timers). A reload with an empty section shuts the coordinators down."""
    if "template" in hass.config.components:
        with open(hass.config.path("configuration.yaml"), "w") as f:
            f.write("template: []\n")
        await hass.services.async_call("template", "reload", blocking=True)
        await hass.async_block_till_done()
```

- [ ] **Step 4: Write the failing oracle test — create `tests/test_20_daylight_level.py`**

```python
"""template/daylight_level.yaml (spec §4.1, §4.2, §6; tests D1, D2, D4 first half)."""

from __future__ import annotations

import datetime as dt

import pytest
from homeassistant.core import HomeAssistant

from . import solar_oracle as oracle
from .template_helpers import unload_templates


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


# ---- the oracle itself (spec §4.5 worked examples, astral 2.2) ----


@pytest.mark.parametrize(("lat", "lon", "date", "peak", "low", "state", "level", "dusk_dawn"), [
    (59.91, 10.75, dt.date(2026, 6, 21), 53.54, -6.60, "civil_dusk", -2, "civil"),
    (59.91, 10.75, dt.date(2026, 12, 21), 6.78, -53.52, "astronomical_dusk", 0, "astronomical"),
    (63.43, 10.39, dt.date(2026, 6, 21), 50.02, -3.03, "no_dusk", -3, "none"),
    (69.65, 18.96, dt.date(2026, 6, 21), 43.80, 3.31, "midnight_sun", -4, "none"),
    (69.65, 18.96, dt.date(2026, 9, 25), 19.45, -21.48, "astronomical_dusk", 0, "astronomical"),
    (69.65, 18.96, dt.date(2026, 12, 21), -2.98, -43.78, "polar_night", 1, "astronomical"),
    (78.22, 15.65, dt.date(2026, 3, 20), 11.80, -12.01, "nautical_dusk", -1, "nautical"),
    (78.22, 15.65, dt.date(2026, 12, 21), -11.63, -35.21, "civil_polar_night", 2, "astronomical"),
])
async def test_oracle_matches_spec_examples(lat, lon, date, peak, low, state, level, dusk_dawn) -> None:
    got = oracle.day(lat, lon, date)
    assert (got.peak, got.low, got.state, got.level, got.dusk_dawn) == (peak, low, state, level, dusk_dawn)
```
(Task 3 extends the imports when it adds the blueprint tests; importing them now would trip ruff's F401.)

- [ ] **Step 5: Run it to see it fail**

Run: `uv run pytest -q -p no:cacheprovider tests/test_20_daylight_level.py`
Expected: collection error, `ImportError: cannot import name 'solar_oracle'` (the module does not exist).

- [ ] **Step 6: Create `tests/solar_oracle.py`**

```python
"""Expected values for template/daylight_level.yaml, from astral itself (spec §4, D16).

Independent of the blueprint's Jinja port on purpose: astral is the library behind sun.sun, so agreeing with astral
is agreeing with Home Assistant.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from astral import Observer
from astral.sun import elevation, midnight, noon

# (name, latitude, longitude): the nine places of the spec's accuracy probe (§2.4)
PLACES = [
    ("Oslo", 59.91, 10.75), ("Bodø", 67.28, 14.40), ("Tromsø", 69.65, 18.96), ("Nordkapp", 71.17, 25.78),
    ("Longyearbyen", 78.22, 15.65), ("Ny-Ålesund", 78.92, 11.93), ("84.6N", 84.6, 0.0), ("88N", 88.0, 0.0),
    ("McMurdo", -77.85, 166.67),
]
TROMSO = (69.65, 18.96)

HORIZON = -0.833   # almanac: the sun's top edge at the horizon, as a geometric centre elevation (D7)

POLAR = {"civil": "polar_night", "nautical": "civil_polar_night", "astronomical": "nautical_polar_night",
         "night": "astronomical_polar_night"}
LIGHT = {"civil": "no_dusk", "nautical": "civil_dusk", "astronomical": "nautical_dusk", "night": "astronomical_dusk"}
LEVEL = {"midnight_sun": -4, "no_dusk": -3, "civil_dusk": -2, "nautical_dusk": -1, "astronomical_dusk": 0,
         "polar_night": 1, "civil_polar_night": 2, "nautical_polar_night": 3, "astronomical_polar_night": 4}
DEEPEST_DUSK = {"civil": "none", "nautical": "civil", "astronomical": "nautical", "night": "astronomical"}


def depth(e: float) -> str:
    """Spec §4.1 depth bands on a refracted value already rounded to 2 decimals."""
    if e >= -6:
        return "civil"
    if e >= -12:
        return "nautical"
    if e >= -18:
        return "astronomical"
    return "night"


@dataclass(frozen=True)
class Day:
    peak: float
    low: float
    state: str
    level: int
    polar_night: str
    dusk_dawn: str


def classify(peak: float, low: float, rises: bool, sets: bool) -> Day:
    if not rises:
        state = POLAR[depth(peak)]
    elif not sets:
        state = "midnight_sun"
    else:
        state = LIGHT[depth(low)]
    return Day(peak, low, state, LEVEL[state], "none" if rises else state, DEEPEST_DUSK[depth(low)])


def transits(o: Observer, date: dt.date) -> tuple[dt.datetime, list[dt.datetime]]:
    """The date's solar noon and the two solar midnights around it (spec §4.2)."""
    return noon(o, date), [midnight(o, date), midnight(o, date + dt.timedelta(days=1))]


def geometric_peak(lat: float, lon: float, date: dt.date) -> float:
    o = Observer(lat, lon)
    return elevation(o, transits(o, date)[0], with_refraction=False)


def geometric_low(lat: float, lon: float, date: dt.date) -> float:
    o = Observer(lat, lon)
    return min(elevation(o, t, with_refraction=False) for t in transits(o, date)[1])


def day(lat: float, lon: float, date: dt.date) -> Day:
    """Spec §4.2: refracted peak/low rounded like sun.sun; rise/set by the almanac horizon on geometric values."""
    o = Observer(lat, lon)
    t_noon, t_midnights = transits(o, date)
    peak = round(elevation(o, t_noon), 2)
    low = round(min(elevation(o, t) for t in t_midnights), 2)
    return classify(peak, low, geometric_peak(lat, lon, date) > HORIZON, geometric_low(lat, lon, date) <= HORIZON)


def first_day(lat: float, lon: float, state: str, start: dt.date, days: int = 400) -> dt.date:
    """The first date on or after start whose class is `state`."""
    for n in range(days):
        d = start + dt.timedelta(days=n)
        if day(lat, lon, d).state == state:
            return d
    raise AssertionError(f"no {state} within {days} days of {start}")
```

- [ ] **Step 7: Run it to see it pass**

Run: `uv run pytest -q -p no:cacheprovider tests/test_20_daylight_level.py`
Expected: `8 passed`.

- [ ] **Step 8: Run the whole suite (cabin tests must be unchanged) and ruff**

Run:
```bash
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2
uv run ruff check .
```
Expected: the Step 1 count **+ 8**, no failures; `All checks passed!`.

- [ ] **Step 9: Commit**

```bash
git add tests/conftest.py tests/template_helpers.py tests/solar_oracle.py tests/test_20_daylight_level.py
git commit -m "test(daylight-level): template blueprint harness and the astral oracle"
```

---

### Task 2: `period_of_day` blueprint

**Files:**
- Create: `tests/test_21_period_of_day.py`
- Create: `template/period_of_day.yaml`

**Interfaces:**
- Consumes: `tests/template_helpers.py` (`PERIOD`, `setup_templates`), the conftest copy step (Task 1).
- Produces: `sensor.period_of_day` (instance name "Period of day") with the states and attributes of the Global Constraints; the band expression line `'day' if e > -0.44 else 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night'` appears three times (Task 5's mutation 17 anchors on `'day' if e > -0.44 else`), and the lines `{{ 'sunrise' if up else 'sunset' }}` and the two-line `availability` block that Task 5 anchors on.

- [ ] **Step 1: Write the failing tests — create `tests/test_21_period_of_day.py`**

```python
"""template/period_of_day.yaml (spec §4.1, §4.3; tests P1, P2)."""

from __future__ import annotations

import logging

import pytest
from homeassistant.core import HomeAssistant

from .template_helpers import PERIOD, setup_templates

# elevation -> band, from the spec's §4.1 table (edges on both sides of -0.44, -6, -12, -18)
BANDS = [
    (5, "day"), (0, "day"), (-0.43, "day"),
    (-0.44, "civil"), (-5.99, "civil"), (-6, "civil"),
    (-6.01, "nautical"), (-11.99, "nautical"), (-12, "nautical"),
    (-12.01, "astronomical"), (-17.99, "astronomical"), (-18, "astronomical"),
    (-18.01, "night"), (-30, "night"),
]
STATE = {  # (band, rising) -> state
    ("day", True): "day", ("day", False): "day",
    ("civil", True): "sunrise", ("civil", False): "sunset",
    ("nautical", True): "dawn", ("nautical", False): "dusk",
    ("astronomical", True): "dawn", ("astronomical", False): "dusk",
    ("night", True): "night", ("night", False): "night",
}
DUSK_DAWN = {"day": "none", "civil": "none", "nautical": "civil", "astronomical": "nautical", "night": "astronomical"}


def icon(band: str, rising: bool) -> str:
    if band == "day":
        return "mdi:weather-sunny"
    if band == "night":
        return "mdi:weather-night"
    return "mdi:weather-sunset-up" if rising else "mdi:weather-sunset-down"


async def sun(hass: HomeAssistant, **attributes) -> None:
    hass.states.async_set("sun.sun", "below_horizon", attributes)
    await hass.async_block_till_done()


@pytest.mark.parametrize("rising", [True, False])
@pytest.mark.parametrize(("elevation", "band"), BANDS)
async def test_p1_band_table(hass: HomeAssistant, elevation: float, band: str, rising: bool) -> None:
    await sun(hass, elevation=elevation, rising=rising)
    await setup_templates(hass, "period_of_day", zone=False)
    s = hass.states.get(PERIOD)
    assert s.state == STATE[(band, rising)]
    assert s.attributes["twilight"] == band
    assert s.attributes["dusk_dawn"] == DUSK_DAWN[band]
    assert s.attributes["icon"] == icon(band, rising)


async def test_p1_follows_sun_changes(hass: HomeAssistant) -> None:
    await sun(hass, elevation=0.5, rising=False)
    await setup_templates(hass, "period_of_day", zone=False)
    assert hass.states.get(PERIOD).state == "day"
    await sun(hass, elevation=-6.5, rising=False)
    assert hass.states.get(PERIOD).state == "dusk"
    await sun(hass, elevation=-19, rising=True)
    assert hass.states.get(PERIOD).state == "night"


@pytest.mark.parametrize("attributes", [
    {},                                   # sun.sun exists without attributes
    {"rising": True},                     # no elevation (the original sensor's startup error)
    {"elevation": -3.0},                  # no rising
    {"elevation": "unknown", "rising": True},
    None,                                 # no sun.sun at all
])
async def test_p2_unavailable_without_sun_data(hass: HomeAssistant, caplog: pytest.LogCaptureFixture,
                                               attributes: dict | None) -> None:
    caplog.set_level(logging.WARNING)
    if attributes is not None:
        await sun(hass, **attributes)
    await setup_templates(hass, "period_of_day", zone=False)
    assert hass.states.get(PERIOD).state == "unavailable"
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q -p no:cacheprovider tests/test_21_period_of_day.py 2>&1 | tail -3`
Expected: all 34 fail (the blueprint file is missing, so setup fails or `hass.states.get(PERIOD)` is `None`).

- [ ] **Step 3: Create `template/period_of_day.yaml`**

```yaml
blueprint:
  name: Period of day
  description: >-
    The sun's current part of the day, from `sun.sun`'s elevation and `rising`.

    State: `day` (the sun's top edge above the horizon: `sun.sun` elevation above −0.44°, the almanac sunrise rule),
    `sunrise`/`sunset` (down to −6°, civil twilight), `dawn`/`dusk` (−6° … −18°, nautical and astronomical
    twilight), `night` (below −18°). Rising or setting follows `sun.sun`'s `rising`, which flips at solar noon and
    midnight.

    Attributes: `twilight` (`day`, `civil`, `nautical`, `astronomical`, `night`) and `dusk_dawn`, the deepest
    dusk/dawn the sun is below right now (`astronomical`, `nautical`, `civil`, `none`).

    Bands: day > −0.44 ≥ civil ≥ −6 > nautical ≥ −12 > astronomical ≥ −18 > night, on `sun.sun`'s elevation
    (refracted, 2 decimals). Unavailable until `sun.sun` has an elevation and a `rising` flag.
  domain: template
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/template/period_of_day.yaml
  author: jmgiaever
  homeassistant:
    min_version: 2026.8.0
sensor:
  availability: >-
    {{ state_attr('sun.sun', 'elevation') is number and state_attr('sun.sun', 'rising') is boolean }}
  state: >-
    {%- set e = state_attr('sun.sun', 'elevation') | round(2) -%}
    {%- set b = 'day' if e > -0.44 else 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night' -%}
    {%- set up = state_attr('sun.sun', 'rising') -%}
    {%- if b in ('day', 'night') -%}{{ b }}
    {%- elif b == 'civil' -%}{{ 'sunrise' if up else 'sunset' }}
    {%- else -%}{{ 'dawn' if up else 'dusk' }}
    {%- endif -%}
  icon: >-
    {%- set e = state_attr('sun.sun', 'elevation') | round(2) -%}
    {%- set b = 'day' if e > -0.44 else 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night' -%}
    {%- if b == 'day' -%}mdi:weather-sunny
    {%- elif b == 'night' -%}mdi:weather-night
    {%- else -%}mdi:weather-sunset-{{ 'up' if state_attr('sun.sun', 'rising') else 'down' }}
    {%- endif -%}
  attributes:
    twilight: >-
      {%- set e = state_attr('sun.sun', 'elevation') | round(2) -%}
      {{ 'day' if e > -0.44 else 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night' }}
    dusk_dawn: >-
      {%- set e = state_attr('sun.sun', 'elevation') | round(2) -%}
      {{ 'none' if e >= -6 else 'civil' if e >= -12 else 'nautical' if e >= -18 else 'astronomical' }}
```
Why `availability` guards everything: a state-based template entity renders its `availability` first as a "super template" and skips the others while it is false, so a missing `sun.sun` elevation gives `unavailable` without a template error (the original sensor's startup error).

- [ ] **Step 4: Run them to see them pass**

Run: `uv run pytest -q -p no:cacheprovider tests/test_21_period_of_day.py 2>&1 | tail -2`
Expected: `34 passed`.

- [ ] **Step 5: Commit**

```bash
git add template/period_of_day.yaml tests/test_21_period_of_day.py
git commit -m "feat(daylight-level): period_of_day template blueprint (almanac day edge, availability guard)"
```

---

### Task 3: `daylight_level` — the calculation and the classes

**Files:**
- Modify: `tests/test_20_daylight_level.py` (append D1, D2, D4 first half)
- Create: `tests/test_23_daylight_level_edges.py` (Review Focus 3–5)
- Create: `template/daylight_level.yaml` (trigger: reload event only; Task 4 adds the others)

**Interfaces:**
- Consumes: `tests/template_helpers.py`, `tests/solar_oracle.py` (Task 1).
- Produces: `sensor.daylight_level` (instance name "Daylight level"); in `template/daylight_level.yaml` the exact lines Task 5 anchors on: `[(h + r) | round(2)]`, `{{ 'civil' if e >= -6 else` (twice), `'low': [out.elevations[1], out.elevations[2]] | min`, `(lat + s.dec) | abs - 90`, `{%- if not solar.rises | default(true) -%}`, `{%- set day = now().strftime('%Y-%m-%d') -%}`, `'rises': out.geometric[0] > -0.833`, `| min <= -0.833}`, and the trigger block `  - trigger: event\n    event_type: event_template_reloaded\n`.

- [ ] **Step 1: Append the failing D-tests to `tests/test_20_daylight_level.py`**

First extend its imports — replace:
```python
from homeassistant.core import HomeAssistant

from . import solar_oracle as oracle
from .template_helpers import unload_templates
```
with:
```python
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import solar_oracle as oracle
from .template_helpers import LEVEL, recalc, set_location, setup_templates, unload_templates
```
Then append after the oracle test:
```python


# ---- the blueprint ----


async def level_on(hass: HomeAssistant, freezer, date: dt.date) -> dict:
    """Recalculate at 12:00 local on `date` and return state + attributes."""
    freezer.move_to(dt.datetime(date.year, date.month, date.day, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return {"state": s.state, **s.attributes}


def as_expected(e: oracle.Day) -> dict:
    return {"state": e.state, "level": e.level, "peak_elevation": e.peak, "low_elevation": e.low,
            "polar_night": e.polar_night, "dusk_dawn": e.dusk_dawn}


@pytest.mark.parametrize(("name", "lat", "lon"), oracle.PLACES, ids=[p[0] for p in oracle.PLACES])
async def test_d1_sweep_2026(hass: HomeAssistant, freezer, name: str, lat: float, lon: float) -> None:
    """Every day of 2026: elevations within 0.01° of astral, class and attributes exactly astral's."""
    await set_location(hass, lat, lon)
    await setup_templates(hass, "daylight_level")
    wrong = []
    date = dt.date(2026, 1, 1)
    while date.year == 2026:
        got = await level_on(hass, freezer, date)
        want = oracle.day(lat, lon, date)
        if (abs(got["peak_elevation"] - want.peak) > 0.0101 or abs(got["low_elevation"] - want.low) > 0.0101
                or got["state"] != want.state or got["level"] != want.level
                or got["polar_night"] != want.polar_night or got["dusk_dawn"] != want.dusk_dawn):
            wrong.append((date.isoformat(), got, as_expected(want)))
        date += dt.timedelta(days=1)
    assert wrong == [], f"{name}: {len(wrong)} days differ, first: {wrong[:2]}"


async def test_d1_icon_and_types(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    for date, icon in [(dt.date(2026, 6, 21), "mdi:weather-sunny"), (dt.date(2026, 5, 1), "mdi:weather-sunset"),
                       (dt.date(2026, 9, 25), "mdi:theme-light-dark"), (dt.date(2026, 12, 21), "mdi:weather-night")]:
        got = await level_on(hass, freezer, date)
        assert got["icon"] == icon, date
        assert isinstance(got["level"], int)
        assert isinstance(got["peak_elevation"], float) and isinstance(got["low_elevation"], float)


# ---- D2: exact boundaries (spec §4.1: "≥ lower bound" depth bands, the almanac horizon) ----


async def value_at(hass: HomeAssistant, lon: float, lat: float, attribute: str) -> tuple[float, str]:
    await set_location(hass, lat, lon)
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return s.attributes[attribute], s.state


async def edge(hass: HomeAssistant, lon: float, attribute: str, target: float, lo: float, hi: float) -> tuple[float, str]:
    """Bisect the latitude in [lo, hi] (the attribute increasing with latitude when lo < hi and decreasing when
    lo > hi) to the last latitude where the sensor still shows `target`, next to `target - 0.01`. There the raw
    value lies just below `target`, so both "classify unrounded" and "> instead of >=" change the class."""
    ok, bad = lo, hi   # value(ok) >= target, value(bad) < target
    assert (await value_at(hass, lon, ok, attribute))[0] >= target
    assert (await value_at(hass, lon, bad, attribute))[0] < target
    for _ in range(40):
        mid = (ok + bad) / 2
        if (await value_at(hass, lon, mid, attribute))[0] >= target:
            ok = mid
        else:
            bad = mid
    value, state = await value_at(hass, lon, ok, attribute)
    assert value == target, (attribute, target, value)
    return value, state


WINTER = dt.date(2026, 12, 21)   # peaks: decreasing with latitude above the tropic
SUMMER = dt.date(2026, 6, 21)    # lows: increasing with latitude


@pytest.mark.parametrize(("target", "state"), [
    (-6.0, "polar_night"),          # -6.00 is civil (>= -6), not nautical
    (-12.0, "civil_polar_night"),   # -12.00 is nautical
    (-18.0, "nautical_polar_night"),  # -18.00 is astronomical
])
async def test_d2_peak_edges(hass: HomeAssistant, freezer, target: float, state: str) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    _, got = await edge(hass, 0.0, "peak_elevation", target, lo=60.0, hi=89.0)
    assert got == state


@pytest.mark.parametrize(("target", "state"), [
    (-6.0, "no_dusk"),        # low -6.00 is still civil: no civil dusk
    (-12.0, "civil_dusk"),
    (-18.0, "nautical_dusk"),
])
async def test_d2_low_edges(hass: HomeAssistant, freezer, target: float, state: str) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 6, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    _, got = await edge(hass, 0.0, "low_elevation", target, lo=89.0, hi=40.0)
    assert got == state


async def flip_latitude(hass: HomeAssistant, lon: float, inside: float, outside: float, state: str) -> float:
    """Bisect the latitude between `inside` (the sensor shows `state`) and `outside` (it does not) down to the
    edge, and return the latitude on the `state` side."""
    assert (await value_at(hass, lon, inside, "level"))[1] == state
    assert (await value_at(hass, lon, outside, "level"))[1] != state
    for _ in range(40):
        mid = (inside + outside) / 2
        if (await value_at(hass, lon, mid, "level"))[1] == state:
            inside = mid
        else:
            outside = mid
    return inside


async def test_d2_polar_night_starts_at_the_almanac_horizon(hass: HomeAssistant, freezer) -> None:
    """D7: no sunrise exactly when astral's geometric peak is at or below -0.833° (top edge at the horizon)."""
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    edge_lat = await flip_latitude(hass, 0.0, inside=70.0, outside=60.0, state="polar_night")
    assert abs(oracle.geometric_peak(edge_lat, 0.0, WINTER) - oracle.HORIZON) < 0.01


async def test_d2_midnight_sun_starts_at_the_almanac_horizon(hass: HomeAssistant, freezer) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 6, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    edge_lat = await flip_latitude(hass, 0.0, inside=75.0, outside=60.0, state="midnight_sun")
    assert abs(oracle.geometric_low(edge_lat, 0.0, SUMMER) - oracle.HORIZON) < 0.01


# ---- D4 (first half): no location ----


async def test_d4_unavailable_without_zone_home(hass: HomeAssistant) -> None:
    await setup_templates(hass, "daylight_level", zone=False)
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "unavailable"
```

- [ ] **Step 2: Create `tests/test_23_daylight_level_edges.py` with Review Focus 3–5**

```python
"""template/daylight_level.yaml on inputs the spec implies but the D-tests do not cover (plan: Review Focus)."""

from __future__ import annotations

import datetime as dt

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import solar_oracle as oracle
from .template_helpers import LEVEL, recalc, set_location, setup_templates, unload_templates

UTQIAGVIK = (71.29, -156.79)   # Alaska: west of Greenwich, polar night mid-November to late January


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


async def at_noon(hass: HomeAssistant, freezer, date: dt.date) -> dict:
    freezer.move_to(dt.datetime(date.year, date.month, date.day, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return {"state": s.state, **s.attributes}


def differs(got: dict, want: oracle.Day) -> bool:
    return (abs(got["peak_elevation"] - want.peak) > 0.0101 or abs(got["low_elevation"] - want.low) > 0.0101
            or got["state"] != want.state or got["dusk_dawn"] != want.dusk_dawn)


async def test_west_of_greenwich_every_day_of_2026(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *UTQIAGVIK, tz="America/Anchorage")
    await setup_templates(hass, "daylight_level")
    wrong = []
    date = dt.date(2026, 1, 1)
    while date.year == 2026:
        got = await at_noon(hass, freezer, date)
        if differs(got, oracle.day(*UTQIAGVIK, date)):
            wrong.append((date.isoformat(), got))
        date += dt.timedelta(days=1)
    assert wrong == [], wrong[:2]


@pytest.mark.parametrize("year", [2027, 2028])   # 2028 is a leap year
async def test_other_years_at_the_probe_places(hass: HomeAssistant, freezer, year: int) -> None:
    await setup_templates(hass, "daylight_level")
    wrong = []
    for name, lat, lon in oracle.PLACES:
        await set_location(hass, lat, lon)
        date = dt.date(year, 1, 1)
        while date.year == year:
            got = await at_noon(hass, freezer, date)
            if differs(got, oracle.day(lat, lon, date)):
                wrong.append((name, date.isoformat(), got))
            date += dt.timedelta(days=1)
    assert wrong == [], wrong[:2]


async def test_integer_coordinates(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, 70, 20)
    await setup_templates(hass, "daylight_level")
    got = await at_noon(hass, freezer, dt.date(2026, 12, 21))
    assert not differs(got, oracle.day(70, 20, dt.date(2026, 12, 21)))
    assert got["state"] == "polar_night"
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest -q -p no:cacheprovider tests/test_20_daylight_level.py tests/test_23_daylight_level_edges.py 2>&1 | tail -3`
Expected: the 8 oracle tests pass; every new test fails (no blueprint: `hass.states.get(LEVEL)` is `None` → `AttributeError`, or setup fails).

- [ ] **Step 4: Create `template/daylight_level.yaml`**

```yaml
blueprint:
  name: Daylight level
  description: >-
    How light or dark today is at Home Assistant's location, one value per local calendar day, calculated from the
    date and `zone.home` (the location `sun.sun` uses). Works everywhere: polar night and midnight sun in the Arctic,
    and how dark the night gets further south.

    State (numeric `level` in brackets): `midnight_sun` (−4, the sun never sets), `no_dusk` (−3, twilight all
    night), `civil_dusk` (−2), `nautical_dusk` (−1), `astronomical_dusk` (0, full night), `polar_night` (1, the sun
    never rises), `civil_polar_night` (2), `nautical_polar_night` (3), `astronomical_polar_night` (4).

    Attributes: `level`, `peak_elevation` and `low_elevation` (today's highest and lowest sun elevation, rounded to
    2 decimals like `sun.sun`), `polar_night` (the polar class alone, `none` when the sun rises) and `dusk_dawn` (the
    deepest dusk of the day: `astronomical`, `nautical`, `civil` or `none`).

    The sun rises or sets by the almanac rule: its top edge at the horizon, a geometric centre elevation of −0.833°
    (published polar-night and midnight-sun dates). Recalculated after a template reload.
  domain: template
  source_url: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/template/daylight_level.yaml
  author: jmgiaever
  homeassistant:
    min_version: 2026.8.0
triggers:
  - trigger: event
    event_type: event_template_reloaded
variables:
  lat: "{{ state_attr('zone.home', 'latitude') }}"
  lon: "{{ state_attr('zone.home', 'longitude') }}"
  location_ok: "{{ lat is number and lon is number }}"
  # Apparent (refracted) sun elevation at today's solar noon and at the solar midnights that start and end today's
  # solar day, rounded to 2 decimals like sun.sun. NOAA arithmetic as in astral/sun.py (spec §6.1).
  solar: >-
    {%- if not location_ok -%}{{ {} }}{%- else -%}
    {%- set day = now().strftime('%Y-%m-%d') -%}
    {%- set noon0 = as_timestamp(day ~ 'T12:00:00+00:00') - 240 * lon -%}
    {%- set midnight0 = as_timestamp(day ~ 'T00:00:00+00:00') - 240 * lon -%}
    {%- set out = namespace(elevations=[], geometric=[]) -%}
    {%- for t0 in [noon0, midnight0, midnight0 + 86400] -%}
    {%- set s = namespace(t=t0, dec=0.0) -%}
    {%- for step in ['eot', 'dec'] -%}
    {%- set jc = (s.t / 86400 + 2440587.5 - 2451545.0) / 36525.0 -%}
    {%- set l0 = (280.46646 + jc * (36000.76983 + 0.0003032 * jc)) % 360 -%}
    {%- set m = 357.52911 + jc * (35999.05029 - 0.0001537 * jc) -%}
    {%- set ecc = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc) -%}
    {%- set mr = m * pi / 180 -%}
    {%- set ceq = sin(mr) * (1.914602 - jc * (0.004817 + 0.000014 * jc)) + sin(2 * mr) * (0.019993 - 0.000101 * jc) + sin(3 * mr) * 0.000289 -%}
    {%- set omega = (125.04 - 1934.136 * jc) * pi / 180 -%}
    {%- set lam = (l0 + ceq - 0.00569 - 0.00478 * sin(omega)) * pi / 180 -%}
    {%- set obl = (23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60 + 0.00256 * cos(omega)) * pi / 180 -%}
    {%- if step == 'eot' -%}
    {%- set y = tan(obl / 2) ** 2 -%}
    {%- set l0r = l0 * pi / 180 -%}
    {%- set eot = 4 * (y * sin(2 * l0r) - 2 * ecc * sin(mr) + 4 * ecc * y * sin(mr) * cos(2 * l0r) - 0.5 * y * y * sin(4 * l0r) - 1.25 * ecc * ecc * sin(2 * mr)) * 180 / pi -%}
    {%- set s.t = t0 - 60 * eot -%}
    {%- else -%}
    {%- set s.dec = asin(sin(obl) * sin(lam)) * 180 / pi -%}
    {%- endif -%}
    {%- endfor -%}
    {%- set h = 90 - (lat - s.dec) | abs if t0 == noon0 else (lat + s.dec) | abs - 90 -%}
    {%- set hr = h * pi / 180 -%}
    {%- if h >= 85 -%}{%- set r = 0 -%}
    {%- elif h > 5 -%}{%- set r = (58.1 / tan(hr) - 0.07 / tan(hr) ** 3 + 0.000086 / tan(hr) ** 5) / 3600 -%}
    {%- elif h > -0.575 -%}{%- set r = (1735 + h * (-518.2 + h * (103.4 + h * (-12.79 + h * 0.711)))) / 3600 -%}
    {%- else -%}{%- set r = -20.774 / tan(hr) / 3600 -%}
    {%- endif -%}
    {%- set out.geometric = out.geometric + [h] -%}
    {%- set out.elevations = out.elevations + [(h + r) | round(2)] -%}
    {%- endfor -%}
    {{ {'peak': out.elevations[0], 'low': [out.elevations[1], out.elevations[2]] | min,
        'rises': out.geometric[0] > -0.833, 'sets': [out.geometric[1], out.geometric[2]] | min <= -0.833} }}
    {%- endif -%}
  # Depth bands on the refracted values (spec §4.1): civil >= -6 > nautical >= -12 > astronomical >= -18 > night
  peak_band: >-
    {%- set e = solar.peak | default(0) -%}
    {{ 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night' }}
  low_band: >-
    {%- set e = solar.low | default(0) -%}
    {{ 'civil' if e >= -6 else 'nautical' if e >= -12 else 'astronomical' if e >= -18 else 'night' }}
  state_name: >-
    {%- if not solar.rises | default(true) -%}
    {{ {'civil': 'polar_night', 'nautical': 'civil_polar_night', 'astronomical': 'nautical_polar_night', 'night': 'astronomical_polar_night'}[peak_band] }}
    {%- elif not solar.sets | default(true) -%}midnight_sun
    {%- else -%}
    {{ {'civil': 'no_dusk', 'nautical': 'civil_dusk', 'astronomical': 'nautical_dusk', 'night': 'astronomical_dusk'}[low_band] }}
    {%- endif -%}
  level: >-
    {{ {'midnight_sun': -4, 'no_dusk': -3, 'civil_dusk': -2, 'nautical_dusk': -1, 'astronomical_dusk': 0,
        'polar_night': 1, 'civil_polar_night': 2, 'nautical_polar_night': 3, 'astronomical_polar_night': 4}[state_name] }}
sensor:
  availability: "{{ location_ok }}"
  state: "{{ state_name }}"
  icon: >-
    {%- if level == -4 -%}mdi:weather-sunny
    {%- elif level < 0 -%}mdi:weather-sunset
    {%- elif level == 0 -%}mdi:theme-light-dark
    {%- else -%}mdi:weather-night
    {%- endif -%}
  attributes:
    level: "{{ level }}"
    peak_elevation: "{{ solar.peak }}"
    low_elevation: "{{ solar.low }}"
    polar_night: "{{ 'none' if solar.rises else state_name }}"
    dusk_dawn: "{{ {'night': 'astronomical', 'astronomical': 'nautical', 'nautical': 'civil'}.get(low_band, 'none') }}"
```
Notes for the implementer:
- It must be **trigger-based**: a state-based template entity renders `variables:` only once at startup (spec §2.1, D11), so the date would freeze.
- Variables render in order and each may use the ones above; the rendered `solar` dict (with Python booleans) is parsed back into a dict by HA.
- Jinja filters bind tighter than arithmetic: `90 - (lat - s.dec) | abs` is `90 - abs(lat - dec)`; `not solar.rises | default(true)` is `not (solar.rises | default(true))`.
- The transit instants are built from the local date's ISO string at 12:00/00:00 **UTC** minus 4 min × longitude, then corrected once by the equation of time — the same order as the spec's probe (§2.4).

- [ ] **Step 5: Run them to see them pass**

Run: `uv run pytest -q -p no:cacheprovider tests/test_20_daylight_level.py tests/test_23_daylight_level_edges.py --durations=4 2>&1 | tail -8`
Expected: `31 passed` (test_20: 8 oracle + 9 sweep + 1 icon + 3 peak edges + 3 low edges + 2 almanac edges + 1 D4 = 27; test_23: 1 west + 2 years + 1 integer = 4). The sweeps take about 0.5–0.7 s per place and 6–7 s per year of the nine places (well inside D21's 60 s and pytest-timeout's 120 s).

- [ ] **Step 6: Whole suite and ruff**

Run:
```bash
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2
uv run ruff check .
```
Expected: no failures; `All checks passed!`.

- [ ] **Step 7: Commit**

```bash
git add template/daylight_level.yaml tests/test_20_daylight_level.py tests/test_23_daylight_level_edges.py
git commit -m "feat(daylight-level): daylight_level template blueprint (NOAA arithmetic in Jinja, almanac horizon)"
```

---

### Task 4: `daylight_level` — recalculation over time (hourly, start, reload, location)

**Files:**
- Create: `tests/test_22_daylight_level_lifecycle.py`
- Modify: `tests/test_23_daylight_level_edges.py` (append Review Focus 1–2)
- Modify: `template/daylight_level.yaml` (the `triggers:` block and the description's last sentence)

**Interfaces:**
- Consumes: Task 1 helpers and oracle; Task 2's `sensor.period_of_day` (D5); Task 3's blueprint.
- Produces: the final trigger block Task 5 anchors on: `  - trigger: time_pattern\n    minutes: 0\n`, `  - trigger: homeassistant\n    event: start\n`, the reload trigger, and the two `zone.home` state triggers written exactly as below.

- [ ] **Step 1: Write the failing lifecycle tests — create `tests/test_22_daylight_level_lifecycle.py`**

```python
"""template/daylight_level.yaml over time: local midnight, location, reload, restart, and the almanac rule against
the real sun integration (spec §4.4, D7, D9, D11, D23; tests D3–D6)."""

from __future__ import annotations

import datetime as dt

import pytest
import yaml
from homeassistant.const import EVENT_HOMEASSISTANT_START, EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, State
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from . import solar_oracle as oracle
from .template_helpers import LEVEL, PERIOD, recalc, set_location, setup_templates, template_config, unload_templates

OSLO = (59.91, 10.75)


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


def local(date: dt.date, hour: int = 12, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(date.year, date.month, date.day, hour, minute, second, tzinfo=dt_util.get_default_time_zone())


async def tick_to(hass: HomeAssistant, freezer, when: dt.datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


# ---- D3: the day is the local calendar day, and it turns at 00:00 local ----


async def test_d3_polar_night_starts_at_local_midnight(hass: HomeAssistant, freezer) -> None:
    lat, lon = oracle.TROMSO
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    eve = first - dt.timedelta(days=1)
    await set_location(hass, lat, lon)
    freezer.move_to(local(eve, 23, 59, 0))    # before set-up, so the hourly trigger schedules from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    assert hass.states.get(LEVEL).state == oracle.day(lat, lon, eve).state == "astronomical_dusk"
    # 00:00:01 local is 23:00:01 UTC on the eve in November: the UTC date has not turned yet
    await tick_to(hass, freezer, local(first, 0, 0, 1))
    assert hass.states.get(LEVEL).state == "polar_night"


async def test_d3_midnight_across_the_dst_change(hass: HomeAssistant, freezer) -> None:
    """2026-10-25 03:00 CEST -> 02:00 CET: both midnights around it use the local date."""
    await set_location(hass, *OSLO)
    freezer.move_to(local(dt.date(2026, 10, 24), 23, 59, 30))
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    for date in (dt.date(2026, 10, 25), dt.date(2026, 10, 26)):
        await tick_to(hass, freezer, local(date, 0, 0, 1))
        assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(*OSLO, date).peak, date


# ---- D4: location and reload ----


async def test_d4_zone_home_appearing_makes_it_available(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level", zone=False)
    freezer.move_to(local(dt.date(2026, 9, 25)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "unavailable"
    assert await async_setup_component(hass, "zone", {})
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "astronomical_dusk"


async def test_d4_location_change_recalculates(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    freezer.move_to(local(dt.date(2026, 12, 21)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "polar_night"
    await set_location(hass, *OSLO)   # core config update -> zone.home latitude/longitude change
    s = hass.states.get(LEVEL)
    want = oracle.day(*OSLO, dt.date(2026, 12, 21))
    assert (s.state, s.attributes["peak_elevation"]) == ("astronomical_dusk", want.peak)


async def test_d4_template_reload_recalculates_at_once(hass: HomeAssistant, freezer) -> None:
    config_file = hass.config.path("configuration.yaml")
    with open(config_file, "w") as f:
        yaml.safe_dump(template_config("daylight_level"), f)
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    freezer.move_to(local(dt.date(2026, 6, 21)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "midnight_sun"
    freezer.move_to(local(dt.date(2026, 12, 21)))   # no midnight trigger fired in between
    await hass.services.async_call("template", "reload", blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "polar_night"


# ---- D5: the almanac rule end to end with the real sun integration (D7) ----


async def observe_day(hass: HomeAssistant, freezer, date: dt.date) -> tuple[set[str], str]:
    """Step 10 minutes at a time through `date`; return the period_of_day states seen and the level."""
    freezer.move_to(local(date, 0, 0, 30))
    await recalc(hass)
    level = hass.states.get(LEVEL).state
    seen = set()
    for _ in range(143):   # 00:10:30 … 23:50:30, all on `date`
        await tick_to(hass, freezer, dt_util.now() + dt.timedelta(minutes=10))
        seen.add(hass.states.get(PERIOD).state)
    return seen, level


# sun.sun is a polling Entity added through an EntityComponent (components/sun/__init__.py:59-61); in 2026.8.3 that
# platform's poll timer outlives the test whatever we unload, so the harness may only warn about it here.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_d5_polar_night_agrees_with_period_of_day(hass: HomeAssistant, freezer) -> None:
    """On the first almanac polar-night day period_of_day (fed by the real sun.sun) never shows `day`; on a lit day
    before it, it does."""
    lat, lon = oracle.TROMSO
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    lit = first - dt.timedelta(days=1)
    while oracle.day(lat, lon, lit).peak < -0.3:   # a margin the 10-minute sampling cannot miss (day is > -0.44)
        lit -= dt.timedelta(days=1)
    await set_location(hass, lat, lon)
    freezer.move_to(local(lit, 0, 0, 30))
    assert await async_setup_component(hass, "sun", {"sun": {}})
    await setup_templates(hass, "daylight_level", "period_of_day")

    seen, level = await observe_day(hass, freezer, lit)
    assert level == "astronomical_dusk"
    assert "day" in seen

    seen, level = await observe_day(hass, freezer, first)
    assert level == "polar_night"
    assert "day" not in seen
    assert {"sunrise", "sunset"} <= seen   # rising still flips at solar noon


async def test_d5_ha_reports_no_sunrise_on_almanac_lit_days(hass: HomeAssistant) -> None:
    """Characterises HA 2026.8.3 / astral 2.2 (spec §2.1): its sunrise check reports no sunrise for about five days
    more at each end of the polar night than the almanac. If this fails, HA's sunrise changed: revisit spec §2.1,
    D7 and the README note."""
    from homeassistant.helpers.sun import get_astral_event_date

    lat, lon = oracle.TROMSO
    await set_location(hass, lat, lon)
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    eve = first - dt.timedelta(days=1)
    assert oracle.day(lat, lon, eve).state != "polar_night"            # the almanac: the sun rises on the eve
    assert get_astral_event_date(hass, "sunrise", eve) is None          # HA: no sunrise
    assert get_astral_event_date(hass, "sunrise", first - dt.timedelta(days=10)) is not None


# ---- D6: restart ----


async def test_d6_start_replaces_a_stale_restored_state(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    freezer.move_to(local(dt.date(2026, 9, 25)))
    hass.set_state(CoreState.not_running)
    mock_restore_cache_with_extra_data(hass, ((
        State(LEVEL, "midnight_sun", {"level": -4}),
        {"native_value": "midnight_sun", "native_unit_of_measurement": None},
    ),))
    await setup_templates(hass, "daylight_level")
    assert hass.states.get(LEVEL).state == "midnight_sun"          # restored from June
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "astronomical_dusk"
```

- [ ] **Step 2: Append Review Focus 1–2 to `tests/test_23_daylight_level_edges.py`**

Add these imports to the file's import block (keep it sorted as ruff's defaults leave it):
```python
import zoneinfo
```
(after `import datetime as dt`) and
```python
from pytest_homeassistant_custom_component.common import async_fire_time_changed
```
(after `from homeassistant.util import dt as dt_util`). Add below `UTQIAGVIK = …`:
```python
SANTIAGO = (-33.45, -70.67)    # America/Santiago: DST starts 2026-09-06 at 00:00, the clock jumps to 01:00
MCMURDO = (-77.85, 166.67)     # Pacific/Auckland time: the local date runs ahead of UTC
```
Append at the end of the file:
```python


async def test_dst_change_that_skips_local_midnight(hass: HomeAssistant, freezer) -> None:
    """America/Santiago 2026-09-06: 00:00 does not exist. The level must still move to the new date that day."""
    await set_location(hass, *SANTIAGO, tz="America/Santiago")
    tz = zoneinfo.ZoneInfo("America/Santiago")
    freezer.move_to(dt.datetime(2026, 9, 5, 23, 59, 30, tzinfo=tz))   # before set-up: triggers schedule from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(*SANTIAGO, dt.date(2026, 9, 5)).peak
    first_minute = dt.datetime(2026, 9, 6, 1, 0, 30, tzinfo=tz)   # 04:00:30 UTC: the first local minute of the day
    assert first_minute.utcoffset() == dt.timedelta(hours=-3)
    freezer.move_to(first_minute)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(*SANTIAGO, dt.date(2026, 9, 6)).peak


async def test_local_date_in_a_far_east_time_zone(hass: HomeAssistant, freezer) -> None:
    """Pacific/Auckland at 00:00:30 local is still the previous day in UTC; the level follows the local date."""
    await set_location(hass, *MCMURDO, tz="Pacific/Auckland")
    tz = zoneinfo.ZoneInfo("Pacific/Auckland")
    freezer.move_to(dt.datetime(2026, 3, 10, 23, 59, 30, tzinfo=tz))   # before set-up: triggers schedule from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    freezer.move_to(dt.datetime(2026, 3, 11, 0, 0, 30, tzinfo=tz))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(*MCMURDO, dt.date(2026, 3, 11)).peak
```

- [ ] **Step 3: Run them to see which fail**

Run: `uv run pytest -q -p no:cacheprovider -rf tests/test_22_daylight_level_lifecycle.py tests/test_23_daylight_level_edges.py 2>&1 | grep -E '^FAILED|passed|failed'`
Expected (the five lifecycle failures were observed with Task 3's reload-only blueprint; the two edge tests cannot pass without a time trigger): **7 failed, 7 passed** — failing: `test_d3_polar_night_starts_at_local_midnight`, `test_d3_midnight_across_the_dst_change`, `test_d4_zone_home_appearing_makes_it_available`, `test_d4_location_change_recalculates`, `test_d6_start_replaces_a_stale_restored_state`, `test_dst_change_that_skips_local_midnight`, `test_local_date_in_a_far_east_time_zone`. Three lifecycle tests pass already and must: `test_d4_template_reload_recalculates_at_once` (the reload trigger exists), both D5 tests (they recalculate by reload event; the characterisation test does not use the blueprint). Task 5's mutations prove they bite.

- [ ] **Step 4: Add the triggers**

In `template/daylight_level.yaml`, replace:
```yaml
triggers:
  - trigger: event
    event_type: event_template_reloaded
```
with:
```yaml
triggers:
  # Every hour on the hour, so the new date lands at 00:00 local, or at 01:00 where a DST change skips midnight
  - trigger: time_pattern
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
```
and in the description replace:
```
    (published polar-night and midnight-sun dates). Recalculated after a template reload.
```
with:
```
    (published polar-night and midnight-sun dates). Recalculated every hour on the hour (so the new day starts at
    00:00 local), at start-up, after a template reload and when the home location changes.
```
Why hourly and not `time` at `00:00:00` (D25): where a DST change skips local midnight a 00:00 trigger never fires, and the level would keep yesterday's value all day; `test_dst_change_that_skips_local_midnight` fails with a daily trigger and passes with this one (checked while writing the plan).

- [ ] **Step 5: Run them to see them pass**

Run: `uv run pytest -q -p no:cacheprovider tests/test_22_daylight_level_lifecycle.py tests/test_23_daylight_level_edges.py 2>&1 | tail -2`
Expected: all pass (`test_d5_polar_night_agrees_with_period_of_day[True]` may log a "Lingering timer" warning; that is the `sun.sun` poll timer, D24).

- [ ] **Step 6: Whole suite and ruff**

Run:
```bash
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2
uv run ruff check .
```
Expected: no failures (the scratch copy had 263 passed: cabin + template); `All checks passed!`.

- [ ] **Step 7: Commit**

```bash
git add template/daylight_level.yaml tests/test_22_daylight_level_lifecycle.py tests/test_23_daylight_level_edges.py
git commit -m "feat(daylight-level): recalculate hourly, at start, on reload and on location change (D11, D25)"
```

---

### Task 5: Template mutation check and CI

**Files:**
- Create: `scripts/mutation_check_templates.py`
- Modify: `.github/workflows/test.yml` (append one step)

**Interfaces:**
- Consumes: the exact anchor lines of Tasks 2–4 (listed in their Interfaces).
- Produces: `uv run python scripts/mutation_check_templates.py` → exit 0 and `all 17 template mutations killed`.

- [ ] **Step 1: Create `scripts/mutation_check_templates.py`**

```python
#!/usr/bin/env python3
"""Mutation check for the template blueprints template/*.yaml (daylight-level spec §7, D17).

Each mutation is (file, name, anchor, replacement). The anchor must occur at least once in the file; every
occurrence is replaced. The mutated file is written to a temp copy of the repo and the template tests must go RED.
Only the template tests run (the cabin suite has its own scripts/mutation_check.py).
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TESTS = ["tests/test_20_daylight_level.py", "tests/test_21_period_of_day.py",
         "tests/test_22_daylight_level_lifecycle.py", "tests/test_23_daylight_level_edges.py"]
LEVEL = "template/daylight_level.yaml"
PERIOD = "template/period_of_day.yaml"

MUTATIONS: list[tuple[str, str, str, str]] = [
    (LEVEL, "drop the refraction term",
     "[(h + r) | round(2)]",
     "[h | round(2)]"),
    (LEVEL, "depth band: > -6 instead of >= -6",
     "{{ 'civil' if e >= -6 else",
     "{{ 'civil' if e > -6 else"),
    (LEVEL, "drop the rounding",
     "[(h + r) | round(2)]",
     "[(h + r)]"),
    (LEVEL, "low from tonight's midnight only",
     "'low': [out.elevations[1], out.elevations[2]] | min",
     "'low': out.elevations[2]"),
    (LEVEL, "lat - dec instead of lat + dec for the midnights",
     "(lat + s.dec) | abs - 90",
     "(lat - s.dec) | abs - 90"),
    (LEVEL, "drop polar precedence",
     "{%- if not solar.rises | default(true) -%}",
     "{%- if false -%}"),
    (LEVEL, "UTC date instead of local",
     "{%- set day = now().strftime('%Y-%m-%d') -%}",
     "{%- set day = utcnow().strftime('%Y-%m-%d') -%}"),
    (LEVEL, "drop the hourly trigger",
     "  - trigger: time_pattern\n    minutes: 0\n",
     ""),
    (LEVEL, "a daily 00:00 trigger instead of the hourly one",
     "  - trigger: time_pattern\n    minutes: 0\n",
     "  - trigger: time\n    at: \"00:00:00\"\n"),
    (LEVEL, "drop the start trigger",
     "  - trigger: homeassistant\n    event: start\n",
     ""),
    (LEVEL, "drop the reload trigger",
     "  - trigger: event\n    event_type: event_template_reloaded\n",
     ""),
    (LEVEL, "drop the zone.home triggers",
     "  - trigger: state\n    entity_id: zone.home\n    attribute: latitude\n"
     "  - trigger: state\n    entity_id: zone.home\n    attribute: longitude\n",
     ""),
    (LEVEL, "sunrise at the centre (0) instead of the almanac horizon",
     "'rises': out.geometric[0] > -0.833",
     "'rises': out.geometric[0] > 0"),
    (LEVEL, "sunset at the centre (0) instead of the almanac horizon",
     "| min <= -0.833}",
     "| min <= 0}"),
    (PERIOD, "swap sunrise and sunset",
     "{{ 'sunrise' if up else 'sunset' }}",
     "{{ 'sunset' if up else 'sunrise' }}"),
    (PERIOD, "drop the availability guard",
     "  availability: >-\n"
     "    {{ state_attr('sun.sun', 'elevation') is number and state_attr('sun.sun', 'rising') is boolean }}\n",
     ""),
    (PERIOD, "day above 0 instead of the almanac -0.44",
     "'day' if e > -0.44 else",
     "'day' if e > 0 else"),
]


def run_tests(repo_copy: pathlib.Path) -> int | None:
    """Exit code of the template tests on the mutated copy, or None when they did not finish within 10 minutes."""
    try:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600,
        ).returncode
    except subprocess.TimeoutExpired:
        return None


def main() -> int:
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        for file, name, anchor, replacement in MUTATIONS:
            original = (REPO / file).read_text()
            if anchor not in original:
                problems.append(f"ANCHOR   {name}: not found in {file} (list drifted)")
                continue
            target = copy / file
            target.write_text(original.replace(anchor, replacement))
            rc = run_tests(copy)
            target.write_text(original)
            status = "TIMEOUT" if rc is None else ("killed" if rc != 0 else "SURVIVED")
            print(f"{status:9s} {file}: {name}")
            if rc == 0:
                problems.append(f"SURVIVED {file}: {name}")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(MUTATIONS)} template mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Prove the script can fail (negative control)**

Run a no-op mutation (anchor replaced by itself) through the script's own `main()`, without editing the file:
```bash
uv run python - <<'EOF'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("mc", "scripts/mutation_check_templates.py")
mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)
f, name, anchor, _ = mc.MUTATIONS[0]
mc.MUTATIONS[:] = [(f, name + " (no-op control)", anchor, anchor)]
sys.exit(mc.main())
EOF
echo "exit=$?"
```
Expected (observed): `SURVIVED  template/daylight_level.yaml: drop the refraction term (no-op control)`, then the same line in the summary, `exit=1`.

- [ ] **Step 3: Run the real check**

Run: `uv run python scripts/mutation_check_templates.py`
Expected: 17 lines starting with `killed`, then `all 17 template mutations killed`, exit 0 (about 5 minutes).

- [ ] **Step 4: Add the CI step**

In `.github/workflows/test.yml`, after:
```yaml
      - run: uv run python scripts/mutation_check.py
        if: hashFiles('scripts/mutation_check.py') != ''
```
append:
```yaml
      - run: uv run python scripts/mutation_check_templates.py
        if: hashFiles('scripts/mutation_check_templates.py') != ''
```

- [ ] **Step 5: ruff and commit**

```bash
uv run ruff check .
git add scripts/mutation_check_templates.py .github/workflows/test.yml
git commit -m "ci(daylight-level): mutation check for the template blueprints (17 mutations)"
```

---

### Task 6: README

**Files:**
- Modify: `README.md` (two sections before `## Development`; one command in `## Development`)

**Interfaces:**
- Consumes: the final blueprints (Tasks 2–4).
- Produces: documentation only.

- [ ] **Step 1: Insert the two sections**

In `README.md`, insert before the line `## Development`:
````markdown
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
rises.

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

## Period of day (`template/period_of_day.yaml`)

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjmgiaever%2Fhome-assistant-blueprints%2Fblob%2Fmaster%2Ftemplate%2Fperiod_of_day.yaml)

The sun's current part of the day from `sun.sun`: `day`, `sunrise`/`sunset` (civil twilight), `dawn`/`dusk`
(nautical and astronomical twilight) and `night`, with the attributes `twilight` (`day`, `civil`, `nautical`,
`astronomical`, `night`) and `dusk_dawn` (the deepest dusk the sun is below right now). `day` uses the same almanac
edge as the daylight level, so on a polar-night day it never shows `day`.

```yaml
template:
  - use_blueprint:
      path: jmgiaever/period_of_day.yaml
    name: Period of day
    unique_id: period_of_day
```

For the sun's elevation itself as a sensor, enable the sun integration's `sensor.sun_solar_elevation` (disabled by
default).

Design and decisions: `docs/superpowers/specs/2026-09-25-daylight-level-design.md`.

````

- [ ] **Step 2: Add the development command**

In the `## Development` code block, replace:
```
uv run python scripts/mutation_check.py
```
with:
```
uv run python scripts/mutation_check.py
uv run python scripts/mutation_check_templates.py
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs(daylight-level): README sections for daylight_level and period_of_day"
```

---

### Task 7: Branch verification

**Files:** none changed.

**Interfaces:** consumes everything above; produces the evidence for the whole-branch review.

- [ ] **Step 1: Whole suite, ruff, template mutations**

Run:
```bash
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2
uv run ruff check .
uv run python scripts/mutation_check_templates.py | tail -1
```
Expected: no failures; `All checks passed!`; `all 17 template mutations killed`.

- [ ] **Step 2: The cabin mutation check still passes with the conftest change**

Run: `uv run python scripts/mutation_check.py | tail -1`
Expected: `all 34 mutations killed` (34 on `master` at `d0fda62`; the script is untouched, so this proves the additive conftest change did not weaken the cabin tests). It runs the whole suite per mutation (-x) and takes a while; run it in the background if needed.

- [ ] **Step 3: Nothing uncommitted**

Run: `git status --short`
Expected: empty. The only coordinates committed are the public places of the spec's probe (Oslo … McMurdo, Utqiaġvik, Santiago); Hytta's are never read into the repo (Task 8 prints dates only).

---

### Task 8: Deploy to Hytta and acceptance (controller task, after the user merges; the user must be present)

Not for a subagent: it needs the user's YubiKey touch and an explicit go-ahead for the restart. Follow spec §8 and §10; stop **before** any step that fails and hand the user the rest with the exact commands.

**Files:**
- Create: `docs/superpowers/acceptance/<YYYY-MM-DD>-daylight-level-hytta.md`

**Interfaces:** consumes the merged `template/*.yaml`.

- [ ] **Step 1: Open the SSH master (user touches the YubiKey)**

```bash
ssh -O check -S ~/.ssh/cm/lav918 giaever-online@192.168.254.254 2>&1 || \
  ssh -M -S ~/.ssh/cm/lav918 -o ControlPersist=12h -fN giaever-online@192.168.254.254
CAB='ssh -S ~/.ssh/cm/lav918 giaever-online@192.168.254.254'
C=/var/snap/docker/common/var-lib-docker/volumes/homeassistant-config/_data
```
Expected: `Master running`. Never run a new login in the background: without the touch it fails authentication (seen 2026-09-25).

- [ ] **Step 2: Pre-deploy checks (read-only)**

```bash
$CAB "sudo cat $C/.HA_VERSION"
$CAB "sudo docker exec -i homeassistant python3 -" <<'EOF'
import json
ents = json.load(open("/config/.storage/core.entity_registry"))["data"]["entities"]
print([e["entity_id"] for e in ents if e["entity_id"].startswith(("sensor.daylight_level", "sensor.period_of_day"))])
print([(e["entity_id"], e["disabled_by"]) for e in ents if e["entity_id"] == "sensor.sun_solar_elevation"])
print(open("/config/configuration.yaml").read().count("template:"))
EOF
```
Expected: `2026.8.3`; `[]`; `[('sensor.sun_solar_elevation', 'integration')]`; `0`. Anything else: stop and tell the user.

Recompute Hytta's polar-night dates under the almanac rule (dates only, never coordinates) — save as `hytta_dates.py` in the session's scratchpad directory (`$SCRATCH`) and run:
```python
import datetime as dt, json, zoneinfo
from astral import Observer
from astral.sun import elevation, midnight, noon
c = json.load(open("/config/.storage/core.config"))["data"]
o = Observer(c["latitude"], c["longitude"])
today = dt.datetime.now(zoneinfo.ZoneInfo(c["time_zone"])).date()
def up(d): return elevation(o, noon(o, d), with_refraction=False) > -0.833
days = [today + dt.timedelta(k) for k in range(200)]
dark = [d for d in days if not up(d)]
print("polar night (almanac):", dark[0] if dark else None, "..", dark[-1] if dark else None, len(dark), "days")
```
```bash
$CAB "sudo docker exec -i homeassistant python3 -" < "$SCRATCH/hytta_dates.py"
```
Record the first date: it is B5's follow-up date.

- [ ] **Step 3: Back up and copy the blueprints**

```bash
$CAB "sudo cp $C/configuration.yaml $C/configuration.yaml.bak-$(date +%Y%m%d-%H%M)"
$CAB "sudo mkdir -p $C/blueprints/template/jmgiaever"
for f in daylight_level period_of_day; do
  $CAB "sudo tee $C/blueprints/template/jmgiaever/$f.yaml >/dev/null" < template/$f.yaml
  $CAB "sudo sha256sum $C/blueprints/template/jmgiaever/$f.yaml"; sha256sum template/$f.yaml
done
```
Expected: matching hashes, pairwise.

- [ ] **Step 4: `templates.yaml` and the include line (D22)**

```bash
$CAB "sudo tee $C/templates.yaml >/dev/null" <<'EOF'
- use_blueprint:
    path: jmgiaever/daylight_level.yaml
  name: Daylight level
  unique_id: daylight_level
- use_blueprint:
    path: jmgiaever/period_of_day.yaml
  name: Period of day
  unique_id: period_of_day
EOF
$CAB "echo 'template: !include templates.yaml' | sudo tee -a $C/configuration.yaml >/dev/null"
$CAB "sudo tail -3 $C/configuration.yaml"
$CAB "sudo docker exec homeassistant python3 -m homeassistant --script check_config -c /config" 2>&1 | tail -5
```
Expected: the last line of `configuration.yaml` is `template: !include templates.yaml`; `check_config` ends with `Successful config (partial)` and names no template or blueprint error. On an error: restore the backup (`sudo cp configuration.yaml.bak-… configuration.yaml`), delete `templates.yaml`, and stop.

- [ ] **Step 5: Enable the elevation sensor (user's confirmation) — before the restart**

Reviewer finding (F1, whole-branch review 2026-09-27): `sun.sun` never records its `elevation`, `rising` or
`next_noon` attributes (`_unrecorded_attributes`, `homeassistant/components/sun/entity.py:93-105`), so a recorder
query against them for B2/B3 raises `KeyError` and they cannot be measured that way at all. B2/B3 must instead read
`sensor.sun_solar_elevation`'s **state** (a plain, recorded `SensorEntity`, not one of `sun.sun`'s attributes). That
sensor is part of the already-loaded `sun` integration (§2.3) and enabling it does not depend on the template
deploy, so do it **now**, before the restart below: the one restart then brings both the new template entities and
the newly-enabled sensor online together, and its first full recorded day is D+1 (tomorrow) rather than the day
after that.

Ask the user to enable it in the UI (Settings → Devices & services → Entities → `sensor.sun_solar_elevation` →
Enable), then re-run the registry line of Step 2. Expected: `disabled_by` is `None`.

- [ ] **Step 6: Restart — only after the user says go**

Ask: "Ready to restart Home Assistant at Hytta (docker restart -t 60, about a minute; the cabin lock automation has restarted like this before)?" On yes:
```bash
$CAB "date -Is; sudo docker restart -t 60 homeassistant; date -Is"
```
(Always `-t 60`: the default 10 s stop timeout kills HA before its final restore-state dump — cabin acceptance A5/A5b.)

- [ ] **Step 7: Acceptance B1, B4 (about two minutes after the restart)**

```bash
$CAB "sudo docker exec -i homeassistant python3 -" <<'EOF'
import json, sqlite3
db = sqlite3.connect("file:/config/home-assistant_v2.db?mode=ro", uri=True)
q = """select m.entity_id, s.state, a.shared_attrs, s.last_updated_ts from states s
       join states_meta m on s.metadata_id = m.metadata_id
       left join state_attributes a on s.attributes_id = a.attributes_id
       where m.entity_id = ? order by s.last_updated_ts desc limit 3"""
for e in ("sensor.daylight_level", "sensor.period_of_day", "automation.hytta_auto_lock_policy", "lock.joachim_cabin"):
    for row in db.execute(q, (e,)):
        print(row[0], row[1], row[3], (json.loads(row[2]) if row[2] else {}) if e.startswith("sensor.") else "")
EOF
$CAB "sudo grep -iE 'template|daylight|period_of_day|blueprint' $C/home-assistant.log | grep -iE 'error|warn' | tail -5"
```
Pass B1: `sensor.daylight_level` = `astronomical_dusk` with `level` 0 and both elevations; `sensor.period_of_day` in its allowed set; no template/blueprint error or warning lines. Pass B4: `automation.hytta_auto_lock_policy` `on`; no `lock.joachim_cabin` state change at the restart that the user did not cause.

**If B1 fails after the restart, back out at once** (this also covers F5, "no back-out after the restart"):
```bash
$CAB "sudo cp $C/configuration.yaml.bak-<stamp> $C/configuration.yaml"
$CAB "sudo rm $C/templates.yaml"
$CAB "sudo docker restart -t 60 homeassistant"
```
(`<stamp>` is the timestamp Step 3's backup was written with.) Then tell the user and stop; do not proceed to Step 8.

- [ ] **Step 8: B2 and B3 (after 03:00 local on D+2, measuring D+1 — the first full recorded day)**

D+1 is the day after the deploy day D (Step 6's restart); it is the first day for which `sensor.sun_solar_elevation`
has a full day of recorded states (enabled in Step 5, before the restart). The query below computes D+1's solar noon
and the two solar midnights around it with astral (already available in the HA container, as in Step 2's
`hytta_dates.py`), then reads `sensor.sun_solar_elevation`'s recorded **states** (not `sun.sun`'s unrecorded
attributes, F1) around those instants. Read-only (`mode=ro`).

```bash
$CAB "sudo docker exec -i homeassistant python3 - D=YYYY-MM-DD" <<'EOF'
import datetime as dt, json, sqlite3, sys, zoneinfo
from astral import Observer
from astral.sun import midnight, noon

deploy_day = dt.date.fromisoformat(sys.argv[1].split("=")[1])
D = deploy_day + dt.timedelta(days=1)   # the first full day after enabling sensor.sun_solar_elevation (spec §8)
cfg = json.load(open("/config/.storage/core.config"))["data"]
tz = zoneinfo.ZoneInfo(cfg["time_zone"])
o = Observer(cfg["latitude"], cfg["longitude"])
day0 = dt.datetime(D.year, D.month, D.day, tzinfo=tz)

db = sqlite3.connect("file:/config/home-assistant_v2.db?mode=ro", uri=True)
q_state = """select s.state, s.last_updated_ts from states s join states_meta m on s.metadata_id = m.metadata_id
             where m.entity_id = ? and s.last_updated_ts between ? and ? order by s.last_updated_ts"""

def elevations(t0, t1):
    rows = db.execute(q_state, ("sensor.sun_solar_elevation", t0.timestamp(), t1.timestamp())).fetchall()
    return [(t, float(v)) for v, t in rows if v not in ("unknown", "unavailable")]

solar_noon = noon(o, D)
solar_midnights = [midnight(o, D), midnight(o, D + dt.timedelta(days=1))]
near_noon = elevations(solar_noon - dt.timedelta(minutes=10), solar_noon + dt.timedelta(minutes=10))
near_midnight = [e for m in solar_midnights for e in elevations(m - dt.timedelta(minutes=10), m + dt.timedelta(minutes=10))]

lvl_rows = db.execute(
    """select a.shared_attrs from states s join states_meta m on s.metadata_id = m.metadata_id
       left join state_attributes a on s.attributes_id = a.attributes_id
       where m.entity_id = 'sensor.daylight_level' and s.last_updated_ts between ? and ? order by s.last_updated_ts""",
    (day0.timestamp(), (day0 + dt.timedelta(days=1)).timestamp()),
).fetchall()
lvl = json.loads(lvl_rows[-1][0])
peak_max = max(v for _, v in near_noon)
low_min = min(v for _, v in near_midnight)
print("B2 peak", lvl["peak_elevation"], "recorded max (+-10min of solar noon)", peak_max,
      "diff", round(abs(lvl["peak_elevation"] - peak_max), 3))
print("B2 low ", lvl["low_elevation"], "recorded min (+-10min of solar midnight)", low_min,
      "diff", round(abs(lvl["low_elevation"] - low_min), 3))

def band(e):
    e = round(e, 2)
    return "day" if e > -0.44 else "civil" if e >= -6 else "nautical" if e >= -12 else "astronomical" if e >= -18 else "night"

whole_day = elevations(day0, day0 + dt.timedelta(days=1))
per = db.execute(q_state, ("sensor.period_of_day", day0.timestamp(), (day0 + dt.timedelta(days=1)).timestamp())).fetchall()
for (s0, t0), (s1, t1) in zip(per, per[1:]):
    before = [v for t, v in whole_day if t <= t1][-2:]   # the elevation states straddling the change
    print("B3", dt.datetime.fromtimestamp(t1, tz).strftime("%H:%M:%S"), s0, "->", s1,
          [(v, band(v)) for v in before])
EOF
```
(`D=YYYY-MM-DD` is the **deploy day** D; the script itself adds one day to measure D+1.)

Pass B2: both diffs ≤ 0.05. Pass B3: at every `period_of_day` change the last two `sensor.sun_solar_elevation` states straddle that band's edge (−0.44, −6, −18). These recorder queries were written against HA 2026.8's schema (`states`, `states_meta`, `state_attributes`) but not yet run on the device; if one fails, fix the query, and say so in the report.

- [ ] **Step 9: Write the acceptance report and commit**

Create `docs/superpowers/acceptance/<YYYY-MM-DD>-daylight-level-hytta.md` in the style of `docs/superpowers/acceptance/2026-09-17-cabin-auto-lock-hytta.md`: HA version, what was deployed (hashes), a table B1–B6 with the measured numbers and PASS/FAIL/NOT VERIFIED, the recomputed polar-night date for B5 (follow-up at 00:00 Europe/Oslo that day) and B6 (import button after the merge). Latitude rounded to whole degrees only.

```bash
git add docs/superpowers/acceptance/
git commit -m "docs(daylight-level): Hytta deploy and acceptance record"
```
