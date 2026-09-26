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
