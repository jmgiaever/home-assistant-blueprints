# W-10: daylight level d6 on HA 2026.11.1 — harness artefact; no live fault found

**Item:** W-10 (spike, read-only). **Branch:** `audit/w10-daylight` from master `e4bd94d`. **Date:** 2026-12-03.
**Question:** `tests/test_22_daylight_level_lifecycle.py::test_d6_start_replaces_a_stale_restored_state` fails on
HA 2026.11.1 with `assert 'unknown' == 'midnight_sun'` and passes on the pinned 2026.10.4. Shimmed-plugin artefact (a),
or a real 2026.11 change that makes `template/daylight_level.yaml` misbehave live (b)? Is any live instance affected?

## Verdict: (a) — a test-harness artefact; no live fault found

What was checked: HA 2026.11.1's own restore load restores the state and the start replaces it, **in the test
harness**. Hytta, the only instance checked, has no daylight-level instance. No other instance was checked, and no
real 2026.11.1 restart was run.

1. **The failing line is the restore check, not the replacement check.** d6 fails at `:193`
   (`assert ... == "midnight_sun"  # restored from June`), *before* the start event fires. The sensor reads `unknown`
   because nothing was restored, not because a stale restored state survived the start. The card's wording
   ("a restored stale state is not replaced") does not match what the test shows.
2. **Root cause: HA 2026.11 re-indexed `RestoreStateData`, and plugin 0.13.375's mock still writes the 2026.10 shape.**
   - HA 2026.10.4 `helpers/restore_state.py:126` keeps one dict, `self.last_states` (by entity_id), and
     `RestoreEntity._async_get_restored_data` reads it at `:328`: `async_get(self.hass).last_states.get(self.entity_id)`.
   - HA 2026.11.1 replaced it with `last_states_by_entity_id` and `last_states_by_entity_registry_id`
     (`:136`–`:141`). Restore now reads `async_get_stored_state` (`:227`, called at `:478`): an entity **with a
     registry entry** (the daylight sensor has `unique_id: daylight_level`) is looked up only by its registry id.
     A state stored by entity_id is moved to the registry index by a listener on entity-registry `create` events
     (`:159`–`:180`), which `async_setup` registers.
   - pytest-homeassistant-custom-component 0.13.375 (`Requires-Dist: homeassistant==2026.10.4`),
     `common.py:1371` `mock_restore_cache_with_extra_data`: builds a **fresh** `rs.RestoreStateData(hass)` (`:1376`),
     assigns `data.last_states = last_states` (`:1391`), clears the singleton (`:1395`) and puts the fresh object in
     `hass.data`. On 2026.11.1 that sets an attribute nothing reads, on an object that never ran `async_setup`, so
     it has no registry listener either. The restore lookup finds nothing; the trigger-based sensor starts `unknown`.
   - This is not caused by the two scratch shims (the `httpx2` alias and the optional `_clear_logger_overwrites`
     import): the only difference between the shimmed and the stock `common.py` is that import (diff below).
3. **HA's own restore path works for this blueprint on 2026.11.1** (probe P2): `core.restore_state` in storage, loaded
   by HA's `RestoreStateData.async_load`, with the registry entry already present (as a live registry is), restores
   `midnight_sun` and the start replaces it with `astronomical_dusk` — for a file written by 2026.10 (the first start
   after the upgrade, no `entity_registry_id` key) and for one written by 2026.11.
4. **Upstream's 2026.11 test helper fixes it** (probe P3): HA core moved its test helpers into an official
   `pytest-homeassistant` package (`packages/pytest-homeassistant/pytest_homeassistant/common.py` at tag 2026.11.1,
   `_mock_restore_cache` `:1342`). It fills the fixture's own `RestoreStateData` through `_async_load_stored_states`
   instead of replacing it. d6, verbatim except for that helper, passes on 2026.11.1.
5. **Live:** Hytta (the only instance I have documented read access to) runs 2026.11.1 and has **no** daylight-level
   or period-of-day entity (checked 4 ways below). I have no documented access to any other instance (home HA), so
   I did not check one and did not look for credentials. Nor did I run a real 2026.11.1 restart with the blueprint
   loaded. From 3 and 4 I *infer*, without having checked it on any instance, that an instance running the blueprint
   on 2026.11.1 restores and replaces the state as on 2026.10.4.

The 2026.11 change to `components/template/trigger_entity.py` (trigger variables merged into
`_render_script_variables`; a validator error now logged and the value set to `None` instead of raising) does not
change this blueprint's results: the other 76 template tests (`test_20`–`test_23`) pass on 2026.11.1. The 80 passes
in the run below include the 4 probe tests; the suite alone is in the Fix section.

## Evidence

Scratch venvs in my scratchpad (never the repo `.venv` or `uv.lock`):
`venv1010` = `uv sync --frozen --offline` of the repo lock (HA 2026.10.4, plugin 0.13.375);
`venv1111` = the same, then `uv pip install --offline homeassistant==2026.11.1`, plus the m9 shims: the plugin's
`_clear_logger_overwrites` import made optional, and a runner `runany.py` that calls `httpx2.alias_httpx()` (when
installed) before `pytest.main`. The probes are in `2026-12-03-daylight-level-ha-2026-11-probe.py` next to this file;
they ran as `tests/test_w10_probe.py` (relative imports) and are not part of the suite.

### Reproduction

```
$ venv1010/bin/python -m pytest -q -p no:cacheprovider tests/test_22_daylight_level_lifecycle.py
9 passed in 1.93s
$ venv1111/bin/python runpytest.py -q -p no:cacheprovider tests/test_22_daylight_level_lifecycle.py
FAILED tests/test_22_daylight_level_lifecycle.py::test_d6_start_replaces_a_stale_restored_state
1 failed, 8 passed, 1 warning in 2.02s
>       assert hass.states.get(LEVEL).state == "midnight_sun"          # restored from June
E       AssertionError: assert 'unknown' == 'midnight_sun'
tests/test_22_daylight_level_lifecycle.py:193: AssertionError
```

### The shims touch only the import

```
$ diff venv1010/.../pytest_homeassistant_custom_component/common.py venv1111/.../common.py
57d56
<     _clear_logger_overwrites,
58a58,61
> try:  # W-10 scratch shim: removed in HA 2026.11
>     from homeassistant.components.logger import _clear_logger_overwrites
> except ImportError:
>     def _clear_logger_overwrites(hass): pass
```

### Probes (`pytest -q -s tests/test_w10_probe.py`)

```
== venv1010
P1 HA 2026.10.4: attrs with last_states = ['last_states']
P1   last_states = ['sensor.daylight_level']
P1   async_get_stored_state(LEVEL) = (no such method: 2026.10 reads data.last_states)
P2 HA 2026.10.4 file 2026.10 (no entity_registry_id): after set-up midnight_sun
P2 HA 2026.10.4 file 2026.10 (no entity_registry_id): after start astronomical_dusk
P2 HA 2026.10.4 file 2026.11 (entity_registry_id): after set-up midnight_sun
P2 HA 2026.10.4 file 2026.11 (entity_registry_id): after start astronomical_dusk
3 passed in 0.41s            (P3 added later; it fails on 2026.10.4, which has no _async_load_stored_states)
== venv1111
P1 HA 2026.11.1: attrs with last_states = ['last_states', 'last_states_by_entity_id', 'last_states_by_entity_registry_id']
P1   last_states = ['sensor.daylight_level']
P1   last_states_by_entity_id = []
P1   last_states_by_entity_registry_id = []
P1   async_get_stored_state(LEVEL) = None
P2 HA 2026.11.1 file 2026.10 (no entity_registry_id): after set-up midnight_sun
P2 HA 2026.11.1 file 2026.10 (no entity_registry_id): after start astronomical_dusk
P2 HA 2026.11.1 file 2026.11 (entity_registry_id): after set-up midnight_sun
P2 HA 2026.11.1 file 2026.11 (entity_registry_id): after start astronomical_dusk
P3 HA 2026.11.1: after set-up midnight_sun
P3 HA 2026.11.1: after start astronomical_dusk
4 passed, 1 warning in 0.53s
```

P1 is the mechanism: on 2026.11.1 the mocked state sits in `last_states`, which nothing reads, and the lookup HA
uses returns `None`. P2 is the live model. P3 is d6 with upstream's 2026.11 helper.

### Mutation tests (all on 2026.11.1, each reverted after; `git status` clean apart from the probe)

| Mutant | Probe | Result | Right reason? |
|---|---|---|---|
| M1: blueprint without the `homeassistant` `start` trigger | P2 (both formats) | `2 failed`: `after start midnight_sun`, `assert 'midnight_sun' == 'astronomical_dusk'` at `:100` | yes: the start no longer replaces the restored state |
| M1 | P3 | `1 failed`: `assert 'midnight_sun' == 'astronomical_dusk'` at `:135` | yes |
| M2: `core.restore_state` seeded with no states | P2 (both formats) | `2 failed`: `after set-up unknown`, `assert 'unknown' == 'midnight_sun'` at `:94` | yes: `midnight_sun` after set-up comes from storage, not from the first life |
| M3: HA 2026.11.1 `async_get_stored_state` ignores the registry index (`if True: return self.last_states_by_entity_id.get(entity_id)`, in the scratch venv) | P2 (both formats) | `2 failed`: `after set-up unknown` at `:94` | yes: P2 exercises 2026.11's registry-id path, including the 2026.10-file migration |

After reverting M3 (and clearing its `__pycache__`): `4 passed, 1 warning in 0.45s` (venv1111).

### The daylight suite on both versions

```
$ flock -w 3600 /tmp/claude-1000/chim-suites.lock venvNNNN/bin/python runany.py -q -p no:cacheprovider \
    tests/test_20_daylight_level.py tests/test_21_period_of_day.py \
    tests/test_22_daylight_level_lifecycle.py tests/test_23_daylight_level_edges.py tests/test_w10_probe.py
== venv1010
FAILED tests/test_w10_probe.py::test_p3_d6_verbatim_with_the_upstream_2026_11_mock     (expected: 2026.11-only API)
1 failed, 80 passed in 17.44s
== venv1111
FAILED tests/test_22_daylight_level_lifecycle.py::test_d6_start_replaces_a_stale_restored_state
1 failed, 80 passed, 1 warning in 17.92s
```

### Upstream and PyPI (read-only)

- `pytest-homeassistant-custom-component`: newest on PyPI is still `0.13.375` (pinned to `homeassistant==2026.10.4`).
- HA core at tag 2026.11.1 has no `tests/common.py`; GitHub code search for `def mock_restore_cache_with_extra_data`
  in `home-assistant/core` finds only `packages/pytest-homeassistant/pytest_homeassistant/common.py`, whose
  `_mock_restore_cache` (`:1342`–`:1369`) calls `data._async_load_stored_states(stored_states)` on `rs.async_get(hass)`.
- `pytest-homeassistant` on PyPI has releases `2026.11.0` … `2026.11.3` and `2026.12.0`. I did not install one or
  check which `homeassistant` each pins.

### Live check, Hytta (REST GET only; token read from `~/.config/hass-lav918-token`, never printed)

```
GET /api/config  -> version 2026.11.1 state RUNNING
GET /api/states  -> entities 316
  daylight/period entity ids: []
  sensors with a dusk_dawn attribute: []
  sensors with polar_night/peak_elevation attribute: []
  entities whose state is a daylight-level value: []
  entities with a level attribute: []
```

No other instance: none is documented in the project memory or `~/.config` (only `hass-lav918-token`). Not checked.

## Fix options (proposals only; nothing changed)

1. **Recommended: drive d6 through HA's real restore path** (the P2 shape): seed `core.restore_state` in
   `hass_storage`, load it with `rs.async_get(hass).async_load()`, with the registry entry from a first set-up, then
   re-create the entity by a template reload while `not_running`. Passes on 2026.10.4 and 2026.11.1 (shown), kills
   M1/M2/M3, and is closer to a live restart than the mock. **Cost:** one test rewritten (~30 lines in test_22,
   probably a small `template_helpers` helper), a full-suite run on the pinned harness; no blueprint change, no
   dependency change. It also removes the one false failure from any future 2026.11 pre-deploy run (m9's idea).
2. **Move the harness to HA 2026.11 with the official `pytest-homeassistant`** (2026.11.x on PyPI) in place of
   `pytest-homeassistant-custom-component`, keeping d6 as it is. **Cost:** larger: a dependency swap and re-lock, import
   paths `pytest_homeassistant_custom_component.common` → `pytest_homeassistant.common` across the tests, the
   version-pin test in `test_00_harness.py`, and a full-suite run of every blueprint (cabin auto-lock included) on the
   new HA. Benefit beyond d6: the suite would test the version Hytta runs. Unverified here which HA each
   `pytest-homeassistant` release pins. Better as its own wish than as a d6 fix.
3. **Do nothing now:** the pinned suite passes; record d6 as a known false failure of the scratch 2026.11 pairing.
   **Cost:** none now; anyone running the m9 pairing must remember to ignore d6, and the failure returns at the
   next plugin/HA bump if the test still uses the old mock (it disappears if that bump is option 2).

## What I did not check

- Any instance other than Hytta (no documented access).
- A real HA 2026.11.1 process restart with the blueprint loaded: P2 is HA's own load code in the test harness, not
  a live restart.
- `pytest-homeassistant` 2026.11.x itself (not installed).

## Fix (option 1, his pick Q1.a1) — `fix/w10-d6-restore` @ 4c4833b

d6 now restores through HA's own load, not the plugin's mock. A first set-up in June creates the sensor and its
registry entry, and `unload_templates` removes it again. Then `load_restore_state` (new, `tests/template_helpers.py`)
writes `core.restore_state` to `hass_storage` and calls `rs.async_get(hass).async_load()`. The stored entry has no
`entity_registry_id`, as HA up to 2026.10 wrote it, so 2026.11 maps it to the registry entry. Next, `hass` is set
`not_running`, and `reload_templates` (new) re-creates the entity from `configuration.yaml`. The checks are those
of the old d6: `midnight_sun` restored after the set-up, `astronomical_dusk` after the start. It uses only APIs that
exist on both versions (`_async_load_stored_states` is not used). The blueprint, the dependencies and HA are unchanged.

| Check | 2026.10.4 (`venv1010`, the lock) | 2026.11.1 (`venv1111` + m9 shims) |
|---|---|---|
| Red, before the fix (`test_22`) | 9 passed | `1 failed, 8 passed`: `:193 assert 'unknown' == 'midnight_sun'` |
| Green, after (`test_22`) | `9 passed in 1.77s` | `9 passed, 1 warning in 1.93s` |
| M1: no `homeassistant` `start` trigger → d6 | `1 failed`: `:212 assert 'midnight_sun' == 'astronomical_dusk'` | the same, `:212` |
| M2: `load_restore_state` with no states → d6 | `1 failed`: `:204 assert 'unknown' == 'midnight_sun'` | the same, `:204` |
| `scripts/mutation_check_templates.py` (copies the working tree; it has "drop the start trigger") | `all 18 template mutations killed` | not run |
| Template suite alone (`runany.py -q -p no:cacheprovider tests/test_20_daylight_level.py tests/test_21_period_of_day.py tests/test_22_daylight_level_lifecycle.py tests/test_23_daylight_level_edges.py`), at the fix wave | not run | `77 passed, 1 warning in 18.04s` (d6 and 76 others) |
| Full suite | `uv run pytest`: `524 passed in 180.11s` | `1 failed, 523 passed, 1 warning in 168.60s`. The one failure is `test_harness_runs_ha_2026_10_4` (the version pin, expected) |

M1 and M2 were each reverted after their run (`git diff --stat` back to the two test files). The heavy runs went
under `flock -w 3600 /tmp/claude-1000/chim-suites.lock`.

**The probe file stays** (`2026-12-03-daylight-level-ha-2026-11-probe.py`). The new d6 covers P2 for the 2026.10
file format only. The file is also the source of three pieces of evidence this doc quotes and d6 does not cover: P1
(where the plugin's mock lands on 2026.11), P2 for the 2026.11 file format (`entity_registry_id` present), and P3
(d6 with upstream's 2026.11 helper). It is not in `tests/`, so the suite never runs it.
