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
