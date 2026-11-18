#!/usr/bin/env python3
"""Read-only data pulls from the cabin's Home Assistant for the field week (amendment 2, acceptance B10).

    uv run python scripts/cabin_field/fetch.py history OUT.json START END
    uv run python scripts/cabin_field/fetch.py records OUT.json START END
    uv run python scripts/cabin_field/fetch.py presence OUT.json START END

START and END are ISO times with an offset (2026-10-17T00:00:00+02:00).
history: the recorder (REST /api/history/period, every state change) for the entities below, states only
(no_attributes): the analysis reads none, and the person entities' attributes hold locations.
records: the lock's own records (ttlock.list_records, page size 200). This is one cloud call: never run it more
often than every 190 s. Only record_type, success, lock_date and server_date are kept (the analysis reads the first
three, and server_date checks the lock's clock), so no passcode or user name is written or printed.
presence: the history of the person entities WITH attributes (HA keeps the in_zones list there), reduced at once to
{entity_id, state, last_changed, on_site}; on_site = state is home or zone.home is in in_zones. No coordinate,
accuracy or other attribute is kept, written or printed.
The HA token is read from ~/.config/hass-lav918-token and never printed.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

HA = "https://lav918-1.kgv14.dev"      # :8123 times out from the laptop
PERSONS = ["person.lav918", "person.lukas_alexander"]
LOCK = "lock.joachim_cabin"
KEEP = ("record_type", "success", "lock_date", "server_date")
ENTITIES = [
    "sensor.joachim_cabin_last_trigger",
    "sensor.joachim_cabin_last_operator",
    LOCK,
    "binary_sensor.joachim_cabin_passage_mode",
    "switch.joachim_cabin_auto_lock",
    "input_datetime.hytta_vacancy_not_before",
    "input_datetime.hytta_passage_until",
    "input_select.hytta_state",
    "binary_sensor.kitchen_motion_detection_location_provided",
    "binary_sensor.living_room_motion_detection_location_provided",
    "binary_sensor.bedroom_motion_sensor_motion_detection",
    "binary_sensor.hytta_status",
    "person.lav918",
    "person.lukas_alexander",
    "automation.hytta_auto_lock_policy",
]


def _token() -> str:
    return open(os.path.expanduser("~/.config/hass-lav918-token")).read().strip()


def history(start: str, end: str) -> list:
    query = urllib.parse.urlencode({"filter_entity_id": ",".join(ENTITIES), "end_time": end,
                                    "significant_changes_only": "0", "no_attributes": "1"})
    req = urllib.request.Request(f"{HA}/api/history/period/{urllib.parse.quote(start)}?{query}",
                                 headers={"Authorization": f"Bearer {_token()}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def presence(start: str, end: str) -> list[list[dict]]:
    query = urllib.parse.urlencode({"filter_entity_id": ",".join(PERSONS), "end_time": end,
                                    "significant_changes_only": "0"})
    req = urllib.request.Request(f"{HA}/api/history/period/{urllib.parse.quote(start)}?{query}",
                                 headers={"Authorization": f"Bearer {_token()}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = json.load(r)
    return [[{"entity_id": x["entity_id"], "state": x["state"], "last_changed": x["last_changed"],
              "on_site": x["state"] == "home" or "zone.home" in ((x.get("attributes") or {}).get("in_zones") or [])}
             for x in series] for series in raw]


def redact(recs: list) -> list:
    """Replace every passcode by "<redacted>": the lock's records carry them in clear text."""
    for rec in recs:
        if rec.get("keyboard_pwd"):
            rec["keyboard_pwd"] = "<redacted>"
    return recs


def records(start: str, end: str) -> list:
    body = json.dumps({"entity_id": LOCK, "start_date": start, "end_date": end, "page_size": 200, "page_no": 1}).encode()
    req = urllib.request.Request(f"{HA}/api/services/ttlock/list_records?return_response", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        recs = redact(json.load(r)["service_response"]["records"][LOCK])
    recs = [{k: rec[k] for k in KEEP if k in rec} for rec in recs]
    if len(recs) >= 200:
        print("WARNING: 200 records, the page is full; split the period", file=sys.stderr)
    return recs


def main() -> int:
    kind, out, start, end = sys.argv[1:5]
    if kind not in ("history", "records", "presence"):
        print(__doc__, file=sys.stderr)
        return 2
    data = {"history": history, "records": records, "presence": presence}[kind](start, end)
    json.dump(data, open(out, "w"), indent=1)
    print(f"{kind}: {len(data)} {'records' if kind == 'records' else 'series'} → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
