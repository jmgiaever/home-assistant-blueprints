"""scripts/cabin_field/: the B10 field-week metrics on a synthetic day, and passcode redaction (amendment 2, D48)."""

import json
import importlib.util
import io
import pathlib
import urllib.parse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("field_week", REPO / "scripts" / "cabin_field" / "field_week.py")
field_week = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(field_week)

_fetch_spec = importlib.util.spec_from_file_location("fetch", REPO / "scripts" / "cabin_field" / "fetch.py")
fetch = importlib.util.module_from_spec(_fetch_spec)
_fetch_spec.loader.exec_module(fetch)

OSLO = ZoneInfo("Europe/Oslo")


def utc(day: int, hh: int, mm: int, ss: float = 0) -> str:
    """A recorder timestamp (UTC ISO) for an Oslo wall time on 2026-10-<day>."""
    whole = int(ss)
    local = datetime(2026, 10, day, hh, mm, whole, int((ss - whole) * 1_000_000), tzinfo=OSLO)
    return local.astimezone(timezone.utc).isoformat()


def lock_clock(day: int, hh: int, mm: int, ss: int = 0) -> str:
    """A record's lock_date as the integration returns it (Oslo wall time with offset)."""
    return datetime(2026, 10, day, hh, mm, ss, tzinfo=OSLO).isoformat()


def history(passage: list, w: list) -> list:
    return [[{"entity_id": field_week.PASSAGE, "state": s, "last_changed": t} for t, s in passage],
            [{"entity_id": field_week.W, "state": s, "last_changed": t} for t, s in w]]


PASSAGE = [(utc(17, 0, 0), "off"), (utc(17, 8, 0, 2), "on"), (utc(17, 9, 0, 1), "off"),
           (utc(17, 10, 0, 2), "on"), (utc(17, 15, 59, 59), "unavailable"), (utc(17, 16, 1), "on"),
           (utc(17, 23, 59, 8), "off"), (utc(18, 0, 0, 2), "on"), (utc(18, 1, 0, 1), "off")]
W = [(utc(17, 0, 0), "2000-01-01 00:00:00"),           # the state at the start of the period
     (utc(17, 8, 0, 1), "2026-10-17 23:59:00"),       # stay 1: arrival (sensor off)
     (utc(17, 8, 30), "2026-10-17 22:00:00"),         # a write onto the live window: what amendment 2 forbids
     (utc(17, 9, 0, 0.5), "2000-01-01 00:00:00"),     # settle
     (utc(17, 10, 0, 1), "2026-10-17 23:59:00"),      # stay 2: arrival
     (utc(18, 0, 0, 0.5), "2026-10-18 23:59:00"),     # midnight renewal (sensor off since the 23:59 relock)
     (utc(18, 1, 0, 0.5), "2000-01-01 00:00:00")]     # settle
RECORDS = [
    {"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 8, 0, 0)},
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 8, 0, 30)},   # countdown
    {"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 10, 0, 0)},
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 10, 0, 30)},  # countdown
    {"record_type": "GATEWAY_UNLOCK", "success": True, "lock_date": lock_clock(17, 10, 0, 40)},          # R5
    {"record_type": "PASSWORD_UNLOCK", "success": False, "lock_date": lock_clock(17, 9, 30, 0)},         # wrong code, no window
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 9, 30, 20)},  # not its countdown
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 14, 0, 12)},  # the complaint
    {"record_type": "FINGERPRINT_UNLOCK", "success": True, "lock_date": lock_clock(17, 16, 0, 5)},       # sensor unavailable
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 16, 0, 35)},  # its countdown
    {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 23, 59, 0)},  # window end
]


def test_field_week_metrics_on_a_synthetic_day() -> None:
    result = field_week.analyse(history(PASSAGE, W), RECORDS)
    assert result["unexplained_relocks"] == [lock_clock(17, 9, 30, 20), lock_clock(17, 14, 0, 12)]   # a wrong code explains nothing
    assert result["w_changes_while_on"] == [datetime(2026, 10, 17, 8, 30, tzinfo=OSLO).isoformat()]
    assert result["w_changes_per_stay"] == [2, 2]
    assert result["renewals"] == [datetime(2026, 10, 18, 0, 0, 0, 500000, tzinfo=OSLO).isoformat()]


def test_field_week_the_night_time_is_a_window_end() -> None:
    records = RECORDS + [{"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 22, 0, 0)}]
    assert lock_clock(17, 22, 0, 0) in field_week.analyse(history(PASSAGE, W), records)["unexplained_relocks"]
    assert lock_clock(17, 22, 0, 0) not in field_week.analyse(history(PASSAGE, W), records, night="22:00")["unexplained_relocks"]


def test_field_week_the_first_w_value_is_the_state_at_the_start_not_a_write() -> None:
    w = [(utc(17, 10, 30), "2026-10-17 23:59:00"),    # the period starts in the middle of a stay, sensor on
         (utc(17, 12, 0), "2000-01-01 00:00:00")]
    result = field_week.analyse(history(PASSAGE, w), [])
    assert result["w_changes_while_on"] == []
    assert result["w_changes_per_stay"] == [0]


def test_fetch_redacts_every_passcode() -> None:
    recs = [{"record_type": "PASSWORD_UNLOCK", "keyboard_pwd": "112233"},
            {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "keyboard_pwd": ""},
            {"record_type": "FINGERPRINT_UNLOCK"}]
    assert [r.get("keyboard_pwd") for r in fetch.redact(recs)] == ["<redacted>", "", None]


def test_field_week_a_relock_after_an_unlock_made_while_the_window_was_live_is_unexplained() -> None:
    """The gateway unlock at 10:00:40 came while the sensor read on: it starts no countdown, so it explains nothing."""
    records = RECORDS + [{"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 10, 1, 10)}]
    assert lock_clock(17, 10, 1, 10) in field_week.analyse(history(PASSAGE, W), records)["unexplained_relocks"]


def test_field_week_refuses_a_history_without_the_passage_sensor_or_w(monkeypatch, tmp_path, capsys) -> None:
    records = tmp_path / "records.json"
    records.write_text(json.dumps(RECORDS))
    for name, hist in (("no_passage", history([], W)), ("no_w", history(PASSAGE, []))):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(hist))
        monkeypatch.setattr("sys.argv", ["field_week.py", str(path), str(records)])
        assert field_week.main() == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err.count("ERROR:") == 2


def test_fetch_refuses_an_unknown_kind_before_any_call(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(fetch, "history", lambda *a: pytest.fail("history() was called"))
    monkeypatch.setattr(fetch, "records", lambda *a: pytest.fail("records() was called"))
    out = tmp_path / "out.json"
    monkeypatch.setattr("sys.argv", ["fetch.py", "histroy", str(out), "2026-10-17T00:00:00+02:00", "2026-10-18T00:00:00+02:00"])
    assert fetch.main() == 2
    assert not out.exists()


def test_field_week_the_countdown_explains_a_relock_up_to_40_s_after_the_unlock() -> None:
    records = [{"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 9, 40, 0)},   # sensor off
               {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 9, 40, 40)},
               {"record_type": "AUTOMATIC_LOCK_TIMEOUT", "success": True, "lock_date": lock_clock(17, 9, 40, 41)}]
    assert field_week.analyse(history(PASSAGE, W), records)["unexplained_relocks"] == [lock_clock(17, 9, 40, 41)]


def test_fetch_history_asks_for_states_only(monkeypatch) -> None:
    urls = []

    def urlopen(req, timeout):
        urls.append(req.full_url)
        return io.BytesIO(b"[]")

    monkeypatch.setattr(fetch, "_token", lambda: "token")
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    assert fetch.history("2026-10-17T00:00:00+02:00", "2026-10-18T00:00:00+02:00") == []
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(urls[0]).query)
    assert query["no_attributes"] == ["1"]
    assert query["significant_changes_only"] == ["0"]


def test_fetch_records_keeps_only_what_the_analysis_reads(monkeypatch) -> None:
    rec = {"id": 1, "lock_id": 2, "username": "someone", "keyboard_pwd": "112233", "record_type": "PASSWORD_UNLOCK",
           "success": True, "lock_date": lock_clock(17, 8, 0, 0), "server_date": lock_clock(17, 8, 0, 3)}
    body = json.dumps({"changed_states": [], "service_response": {"records": {fetch.LOCK: [rec]}}}).encode()
    monkeypatch.setattr(fetch, "_token", lambda: "token")
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout: io.BytesIO(body))
    assert fetch.records("2026-10-17T00:00:00+02:00", "2026-10-18T00:00:00+02:00") == [
        {"record_type": "PASSWORD_UNLOCK", "success": True, "lock_date": lock_clock(17, 8, 0, 0),
         "server_date": lock_clock(17, 8, 0, 3)}]
