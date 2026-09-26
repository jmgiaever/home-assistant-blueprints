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
