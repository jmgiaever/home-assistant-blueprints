#!/usr/bin/env python3
"""Field-week metrics for the cabin auto-lock (amendment 2, acceptance B10), from saved read-only data.

    uv run python scripts/cabin_field/field_week.py HISTORY.json RECORDS.json [--night HH:MM]

HISTORY.json is the recorder history written by `fetch.py history`, RECORDS.json the lock's own records written by
`fetch.py records`. Prints:
(a) firmware relocks (AUTOMATIC_LOCK_TIMEOUT) the rules do not explain: not at a window's end (23:59:00, or the night
    time given with --night) and not within 40 s after a successful unlock made while the passage sensor did not read
    on (no window was live, so the countdown is allowed). Target 0. This is the measure of the complaint. It can
    count high: after a window that ended on a locked door (no relock record, so the sensor reads on until the
    next poll), an unlock's allowed countdown counts here; inspect each hit. It can also count low: an unlock
    while the sensor read a stale off, or unavailable, explains any relock within 40 s;
(b) changes of the passage helper W made while the passage sensor read on. A PROXY only: W is written before every
    enabling call, but a rewrite with the value W already holds (every write within a day under amendment 2) leaves
    no state change in the recorder, so a rewrite of a live window can be invisible here;
(c) W changes per stay (W none → times → none), with the same blind spot;
(e) the midnight renewals (W moved from yesterday's 23:59 to a time on the new day).
"""

from __future__ import annotations

import argparse
import json
import sys
from bisect import bisect_right
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

PASSAGE = "binary_sensor.joachim_cabin_passage_mode"
W = "input_datetime.hytta_passage_until"
COUNTDOWN = timedelta(seconds=40)       # the lock's auto-lock countdown (30 s) plus upload and clock slack
OSLO = ZoneInfo("Europe/Oslo")


def _series(history: list, entity_id: str) -> list[tuple[datetime, str]]:
    for series in history:
        if series and series[0]["entity_id"] == entity_id:
            return [(datetime.fromisoformat(x["last_changed"]), x["state"]) for x in series]
    return []


def _state_at(series: list[tuple[datetime, str]], t: datetime) -> str | None:
    i = bisect_right([ts for ts, _ in series], t) - 1
    return series[i][1] if i >= 0 else None


def _is_none(w: str) -> bool:
    return w.startswith("2000-")         # the sentinel 2000-01-01 and the boot mark 2000-07-01 (D29, D36)


def analyse(history: list, records: list, night: str | None = None, tz: tzinfo = OSLO) -> dict[str, list]:
    passage = _series(history, PASSAGE)
    window_ends = {"23:59:00"} | ({f"{night}:00"} if night else set())
    recs = sorted(records, key=lambda r: r["lock_date"])
    unlocks_without_window = [datetime.fromisoformat(r["lock_date"]) for r in recs
                              if r["record_type"].endswith("_UNLOCK") and r.get("success", True)
                              and _state_at(passage, datetime.fromisoformat(r["lock_date"])) != "on"]
    unexplained = []
    for r in recs:
        if r["record_type"] != "AUTOMATIC_LOCK_TIMEOUT":
            continue
        t = datetime.fromisoformat(r["lock_date"])
        if t.astimezone(tz).strftime("%H:%M:%S") in window_ends:
            continue
        if any(timedelta(0) <= t - u <= COUNTDOWN for u in unlocks_without_window):
            continue
        unexplained.append(r["lock_date"])

    w_changes_while_on: list[str] = []
    per_stay: list[int] = []
    renewals: list[str] = []
    stay: int | None = None
    prev: str | None = None
    for i, (t, v) in enumerate(_series(history, W)):
        if i == 0:                       # the state at the start of the period, not a write
            prev = v
            stay = None if _is_none(v) else 0
            continue
        if v in ("unavailable", "unknown") or v == prev:
            continue
        if _is_none(v):
            if stay is not None:
                per_stay.append(stay)
            stay = None
        else:
            stay = (stay or 0) + 1
            if _state_at(passage, t - timedelta(milliseconds=500)) == "on":
                w_changes_while_on.append(t.astimezone(tz).isoformat())
            yesterday_end = f"{(t.astimezone(tz).date() - timedelta(days=1)).isoformat()} 23:59:00"
            if prev == yesterday_end:
                renewals.append(t.astimezone(tz).isoformat())
        prev = v
    if stay is not None:
        per_stay.append(stay)
    return {"unexplained_relocks": unexplained, "w_changes_while_on": w_changes_while_on,
            "w_changes_per_stay": per_stay, "renewals": renewals}


def main() -> int:
    ap = argparse.ArgumentParser(description="Field-week metrics for the cabin auto-lock (B10).")
    ap.add_argument("history")
    ap.add_argument("records")
    ap.add_argument("--night", help="the night time HH:MM, when night was enabled during the week")
    args = ap.parse_args()
    history = json.load(open(args.history))
    missing = [entity for entity in (PASSAGE, W) if not _series(history, entity)]
    if missing:
        print(f"ERROR: {args.history} holds no states of {', '.join(missing)}; the metrics would read falsely low",
              file=sys.stderr)
        return 2
    result = analyse(history, json.load(open(args.records)), args.night)
    print(f"(a) unexplained firmware relocks: {len(result['unexplained_relocks'])}  {result['unexplained_relocks']}")
    print(f"(b) W changes while the sensor read on (proxy; same-value rewrites are invisible): "
          f"{len(result['w_changes_while_on'])}  {result['w_changes_while_on']}")
    print(f"(c) W changes per stay (same blind spot): {result['w_changes_per_stay']}")
    print(f"(e) midnight renewals: {result['renewals']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
