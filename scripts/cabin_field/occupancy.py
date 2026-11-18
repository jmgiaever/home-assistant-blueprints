#!/usr/bin/env python3
"""B26 occupancy metrics for the cabin auto-lock (W-5, D89), from saved read-only recorder data.

    uv run python scripts/cabin_field/occupancy.py HISTORY.json PRESENCE.json [--m 120 --r 15 --d 5 --v 45] [--end ISO]

HISTORY.json is written by `fetch.py history`, PRESENCE.json by `fetch.py presence`. Both are read-only pulls; this
script only reads the two files. The presence file holds one on_site flag per person and change, never a coordinate,
an accuracy or any other attribute. Prints one JSON report:

(a) a_settles_while_awake: a settle (the label input_select.hytta_state changes from occupied to resting or vacant)
    while someone is on site, where the last living-area on/off transition is less than m min before it and later
    than the last bedroom on-edge before it plus 45 s. The 45 s is the bedroom-to-living walking margin and is fixed.
(b) b_departures: per departure t_d (the change after which nobody is on site), lasting at least d min (shorter:
    outcome "returned"): "locked" (the lock changes to locked, or the passage sensor to off, in
    [t_d + d, t_d + d + 6 min] while nobody is on site; at = that time) or "cancelled" with the cause the earliest
    evidence after t_d and before someone is on site again:
      unlock      the lock changes to unlocked;
      round_trip  a motion sensor changes from unavailable/unknown to on/off after t_d + 120 s;
      motion      an on-edge (off -> on) after t_d, or an on<->off change after t_d + 120 s.
    A change whose FROM state is unavailable/unknown is never motion: it is round_trip if it comes after
    t_d + 120 s, and is otherwise ignored. An on-edge means off -> on. false_lock_candidate: after "locked", a motion
    on-edge before the next unlocked and before someone is on site again.
(c) c_free_while_away_s: per departure, until someone is on site again, the seconds during which
    the lock read unlocked or the passage sensor read on. A departure with no return in the data is "open" (also
    flagged in (b)) and runs to --end (the END of the fetch window); without --end it runs to the last timestamp in
    the data, which the recorder sets at the last change, so an open (c) is then a LOWER BOUND (possibly 0).
(d) d_stale_settles: per settle, every living sensor reading on with last_changed more than m min before it.
(e) e_shortenings, e_spill_candidates_per_week: a bedroom on-edge at t where the helper H
    (input_datetime.hytta_vacancy_not_before, a local-time string) changes within [t, t + 5 s] to an earlier time than
    before. A spill candidate: a living on/off transition follows within r min with no other bedroom on-edge between.
    Counted per ISO week of t.

Blind spots. A person reading unavailable/unknown counts as not on site and can create a phantom departure. The
presence state can be a zone name (not only home/not_home); only the on_site flag is read.
The recorder has no last_reported, so a sensor that re-reports the same state leaves no trace: reports
are invisible here. A settle is read from the label, not from what the rules saw. Living and bedroom "transitions"
in (a) and (e) are on<->off changes only. Times in the report are local (tz) ISO strings.
"""

from __future__ import annotations

import argparse
import json
import sys
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

LABEL = "input_select.hytta_state"
LOCK = "lock.joachim_cabin"
PASSAGE = "binary_sensor.joachim_cabin_passage_mode"
H = "input_datetime.hytta_vacancy_not_before"
KITCHEN = "binary_sensor.kitchen_motion_detection_location_provided"
LIVING_ROOM = "binary_sensor.living_room_motion_detection_location_provided"
LIVING = [KITCHEN, LIVING_ROOM]
BEDROOM = ["binary_sensor.bedroom_motion_sensor_motion_detection"]
OSLO = ZoneInfo("Europe/Oslo")
UNKNOWN = ("unavailable", "unknown")
Series = list[tuple[datetime, str]]


def _series(history: list, entity_id: str) -> Series:
    out: Series = []
    for s in history:
        if s and s[0]["entity_id"] == entity_id:
            out += [(datetime.fromisoformat(x["last_changed"]), x["state"]) for x in s]
    return sorted(out, key=lambda x: x[0])


def _state_at(series: Series, t: datetime) -> str | None:
    i = bisect_right([ts for ts, _ in series], t) - 1
    return series[i][1] if i >= 0 else None


def _changes(series: Series) -> list[tuple[datetime, str, str]]:
    """(time, from, to) for every change after the first row (the first row is the state at period start)."""
    return [(series[i][0], series[i - 1][1], series[i][1]) for i in range(1, len(series))
            if series[i][1] != series[i - 1][1]]


def _on_off(series: Series) -> list[datetime]:
    return [ts for ts, a, b in _changes(series) if a in ("on", "off") and b in ("on", "off")]


def _on_edges(series: Series) -> list[datetime]:
    return [ts for ts, a, b in _changes(series) if a == "off" and b == "on"]


def _on_site(presence: list) -> Series:
    """Merge the persons into one flag series: "on" while anyone is on site."""
    rows = sorted(((datetime.fromisoformat(x["last_changed"]), x["entity_id"], bool(x["on_site"]))
                   for s in presence for x in s), key=lambda r: r[0])
    now: dict[str, bool] = {}
    out: Series = []
    for ts, who, on in rows:
        now[who] = on
        state = "on" if any(now.values()) else "off"
        if not out or out[-1][1] != state:
            out.append((ts, state))
    return out


def _iso(t: datetime, tz: tzinfo) -> str:
    return t.astimezone(tz).isoformat()


def _first_after(times: list[datetime], t: datetime, upto: datetime | None = None) -> datetime | None:
    return next((x for x in times if x > t and (upto is None or x < upto)), None)


def analyse(history: list, presence: list, m: float = 120, r: float = 15, d: float = 5, v: float = 45,
            tz: tzinfo = OSLO, end: datetime | None = None) -> dict:
    label, lock, passage, h = (_series(history, e) for e in (LABEL, LOCK, PASSAGE, H))
    living = {e: _series(history, e) for e in LIVING}
    bed = _series(history, BEDROOM[0])
    site = _on_site(presence)
    data_end = max((ts for s in [label, lock, passage, bed, site, *living.values()] for ts, _ in s), default=None)
    living_moves = sorted(x for s in living.values() for x in _on_off(s))
    bed_edges = _on_edges(bed)
    motion = {e: s for e, s in [*living.items(), (BEDROOM[0], bed)]}
    all_edges = sorted(x for s in motion.values() for x in _on_edges(s))
    m_s, d_s = timedelta(minutes=m), timedelta(minutes=d)

    settles = [ts for ts, a, b in _changes(label) if a == "occupied" and b in ("resting", "vacant")]

    a_hits = []
    for t in settles:
        if _state_at(site, t) != "on":
            continue
        lm = max((x for x in living_moves if x < t), default=None)
        be = max((x for x in bed_edges if x < t), default=None)
        if lm and t - lm < m_s and (be is None or lm > be + timedelta(seconds=v)):
            a_hits.append(_iso(t, tz))

    unlocks = [ts for ts, _, b in _changes(lock) if b == "unlocked"]
    locked_at = sorted([ts for ts, _, b in _changes(lock) if b == "locked"]
                       + [ts for ts, _, b in _changes(passage) if b == "off"])
    departures = [ts for ts, a, b in _changes(site) if a == "on" and b == "off"]
    b_out, c_out = [], []
    for t_d in departures:
        back = _first_after([ts for ts, a, b in _changes(site) if b == "on"], t_d)
        stop = max(back or end or data_end or t_d, t_d)
        bound = 0 if back else 1        # without a return the bound itself is evidence
        entry = {"t_d": _iso(t_d, tz), "outcome": "returned", "at": None, "cause": None,
                 "false_lock_candidate": False, "open": back is None}
        if back is None or back - t_d >= d_s:
            lo, hi = t_d + d_s, t_d + d_s + timedelta(minutes=6)
            at = next((x for x in locked_at if lo <= x <= hi and _state_at(site, x) == "off"), None)
            if at:
                entry.update(outcome="locked", at=_iso(at, tz))
                nxt_unlock = _first_after(unlocks, at) or datetime.max.replace(tzinfo=at.tzinfo)
                first_unlock = min(nxt_unlock, back or nxt_unlock)
                entry["false_lock_candidate"] = _first_after(all_edges, at, first_unlock) is not None
            else:
                ev: list[tuple[datetime, str]] = [(x, "unlock") for x in unlocks if t_d < x < stop + timedelta(microseconds=bound)]
                for s in motion.values():
                    for ts, a, b in _changes(s):
                        if not t_d < ts < stop + timedelta(microseconds=bound):
                            continue
                        late = ts > t_d + timedelta(seconds=120)
                        if a in UNKNOWN:
                            if b in ("on", "off") and late:
                                ev.append((ts, "round_trip"))
                        elif a == "off" and b == "on" or a in ("on", "off") and b in ("on", "off") and late:
                            ev.append((ts, "motion"))
                entry["outcome"] = "cancelled"
                entry["cause"] = min(ev, key=lambda e: e[0])[1] if ev else None
        b_out.append(entry)
        c_out.append({"t_d": entry["t_d"], "seconds": _free_seconds(lock, passage, t_d, stop), "open": back is None})

    d_out = []
    for t in settles:
        for e, s in living.items():
            i = bisect_right([ts for ts, _ in s], t) - 1
            if i >= 0 and s[i][1] == "on" and t - s[i][0] > m_s:
                d_out.append({"at": _iso(t, tz), "sensor": e, "on_since": _iso(s[i][0], tz)})

    shortenings = []
    for t in bed_edges:
        for ts, a, b in _changes(h):
            if t <= ts <= t + timedelta(seconds=5):
                before, after = _local(a, tz), _local(b, tz)
                if before and after and after < before:
                    nxt = _first_after(bed_edges, t)
                    spill = any(t < x <= t + timedelta(minutes=r) and (nxt is None or x < nxt)
                                for x in living_moves)
                    shortenings.append({"at": _iso(t, tz), "spill_candidate": spill})
    weeks: Counter = Counter()
    for s in shortenings:
        iso = datetime.fromisoformat(s["at"]).isocalendar()
        weeks[f"{iso[0]}-W{iso[1]:02d}"] += 1 if s["spill_candidate"] else 0

    return {"a_settles_while_awake": a_hits, "b_departures": b_out, "c_free_while_away_s": c_out,
            "d_stale_settles": d_out, "e_shortenings": shortenings, "e_spill_candidates_per_week": dict(weeks)}


def _local(s: str, tz: tzinfo) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz)
    except ValueError:
        return None


def _free_seconds(lock: Series, passage: Series, a: datetime, b: datetime) -> int:
    if b <= a:
        return 0
    cuts = sorted({a, b} | {ts for ts, _ in lock + passage if a < ts < b})
    total = 0.0
    for lo, hi in zip(cuts, cuts[1:]):
        if _state_at(lock, lo) == "unlocked" or _state_at(passage, lo) == "on":
            total += (hi - lo).total_seconds()
    return round(total)


def _load(path: str):
    with open(path) as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("history")
    ap.add_argument("presence")
    ap.add_argument("--m", type=float, default=120)
    ap.add_argument("--r", type=float, default=15)
    ap.add_argument("--d", type=float, default=5)
    ap.add_argument("--v", type=float, default=45)
    ap.add_argument("--end", help="END of the fetch window (ISO with offset): where a departure with no return stops")
    args = ap.parse_args()
    end = datetime.fromisoformat(args.end) if args.end else None
    if end is not None and end.tzinfo is None:
        print("ERROR: --end needs an offset, e.g. 2026-10-18T00:00:00+02:00", file=sys.stderr)
        return 2
    history, presence = _load(args.history), _load(args.presence)
    have = {s[0]["entity_id"] for s in history if s}
    missing = [e for e in [LABEL, LOCK, *LIVING, *BEDROOM] if e not in have]
    if missing or not any(presence):
        print("ERROR: missing in the data: " + ", ".join(missing or ["presence series"]), file=sys.stderr)
        return 2
    print(json.dumps(analyse(history, presence, args.m, args.r, args.d, args.v,
                                     end=end), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
