"""scripts/cabin_field/occupancy.py: the B26 metrics (a)-(e) on synthetic days, and the presence pull (W-5 D89)."""

import importlib.util
import io
import json
import pathlib
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

REPO = pathlib.Path(__file__).resolve().parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / "cabin_field" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


occupancy = _load("occupancy")
fetch = _load("fetch")

OSLO = ZoneInfo("Europe/Oslo")
KITCHEN, LIVING_ROOM = fetch.ENTITIES[8], fetch.ENTITIES[9]
BEDROOM = fetch.ENTITIES[10]
JOACHIM, LUKAS = fetch.PERSONS


def utc(day: int, hh: int, mm: int, ss: float = 0) -> str:
    whole = int(ss)
    local = datetime(2026, 10, day, hh, mm, whole, int((ss - whole) * 1_000_000), tzinfo=OSLO)
    return local.astimezone(timezone.utc).isoformat()


def t(hh: int, mm: int, ss: float = 0, day: int = 17) -> datetime:
    return datetime.fromisoformat(utc(day, hh, mm, ss))


def series(eid: str, rows: list) -> list:
    return [{"entity_id": eid, "state": s, "last_changed": ts} for ts, s in rows]


def person(eid: str, rows: list) -> list:
    return [{"entity_id": eid, "state": "home" if on else "not_home", "last_changed": ts, "on_site": on}
            for ts, on in rows]


def base(label: list, lock: list | None = None, kitchen: list | None = None, living: list | None = None,
         bedroom: list | None = None, passage: list | None = None, h: list | None = None) -> list:
    z = utc(17, 0, 0)
    return [series(occupancy.LABEL, [(z, "occupied")] + label),
            series(occupancy.LOCK, [(z, "unlocked")] + (lock or [])),
            series(occupancy.PASSAGE, [(z, "off")] + (passage or [])),
            series(KITCHEN, [(z, "off")] + (kitchen or [])),
            series(LIVING_ROOM, [(z, "off")] + (living or [])),
            series(BEDROOM, [(z, "off")] + (bedroom or [])),
            series(occupancy.H, [(z, "2026-10-17 23:59:00")] + (h or []))]


def pres(joachim: list) -> list:
    return [person(JOACHIM, [(utc(17, 0, 0), True)] + joachim), person(LUKAS, [(utc(17, 0, 0), False)])]


def times(result: list) -> list:
    return [datetime.fromisoformat(x) for x in result]


def test_a_counts_a_settle_less_than_m_after_living_motion_while_present() -> None:
    label = [(utc(17, 11, 0), "resting")]
    kitchen = [(utc(17, 10, 0), "on"), (utc(17, 10, 0, 40), "off")]
    r = occupancy.analyse(base(label, kitchen=kitchen), pres([]))
    assert times(r["a_settles_while_awake"]) == [t(11, 0)]
    r = occupancy.analyse(base(label, kitchen=kitchen, bedroom=[(utc(17, 10, 30), "on")]), pres([]))
    assert r["a_settles_while_awake"] == []


def test_a_ignores_a_settle_when_nobody_is_on_site() -> None:
    label = [(utc(17, 11, 0), "vacant")]
    kitchen = [(utc(17, 10, 0), "on"), (utc(17, 10, 0, 40), "off")]
    r = occupancy.analyse(base(label, kitchen=kitchen), pres([(utc(17, 10, 30), False)]))
    assert r["a_settles_while_awake"] == []


def test_b_classifies_locked_cancelled_and_returned_departures() -> None:
    p = pres([(utc(17, 14, 1), False), (utc(17, 15, 0), True),
              (utc(17, 16, 0), False), (utc(17, 17, 0), True),
              (utc(17, 18, 0), False), (utc(17, 18, 2), True),
              (utc(17, 20, 0), False), (utc(17, 20, 30), True),
              (utc(17, 21, 0), False), (utc(17, 22, 0), True)])
    lock = [(utc(17, 14, 6, 1), "locked"), (utc(17, 21, 2), "unlocked")]
    kitchen = [(utc(17, 16, 3), "on"), (utc(17, 16, 30), "off"),
               (utc(17, 19, 0), "unavailable"), (utc(17, 20, 4), "off")]
    r = occupancy.analyse(base([], lock=lock, kitchen=kitchen), p)
    by = {datetime.fromisoformat(d["t_d"]): d for d in r["b_departures"]}
    assert sorted(by) == [t(14, 1), t(16, 0), t(18, 0), t(20, 0), t(21, 0)]
    d = by[t(14, 1)]
    assert d["outcome"] == "locked" and datetime.fromisoformat(d["at"]) == t(14, 6, 1) and d["cause"] is None
    assert (by[t(16, 0)]["outcome"], by[t(16, 0)]["cause"]) == ("cancelled", "motion")
    assert (by[t(18, 0)]["outcome"], by[t(18, 0)]["cause"]) == ("returned", None)
    assert (by[t(20, 0)]["outcome"], by[t(20, 0)]["cause"]) == ("cancelled", "round_trip")
    assert (by[t(21, 0)]["outcome"], by[t(21, 0)]["cause"]) == ("cancelled", "unlock")
    assert not any(d["false_lock_candidate"] for d in r["b_departures"])


def test_b_unavailable_to_on_within_120_s_is_neither_motion_nor_round_trip() -> None:
    p = pres([(utc(17, 16, 0), False), (utc(17, 17, 0), True)])
    kitchen = [(utc(17, 15, 0), "unavailable"), (utc(17, 16, 1), "on")]
    r = occupancy.analyse(base([], kitchen=kitchen), p)
    assert r["b_departures"][0]["outcome"] == "cancelled" and r["b_departures"][0]["cause"] is None


def test_b_flags_motion_after_an_r6_lock_without_an_unlock() -> None:
    p = pres([(utc(17, 14, 1), False), (utc(17, 20, 0), True)])
    r = occupancy.analyse(base([], lock=[(utc(17, 14, 6, 1), "locked")], kitchen=[(utc(17, 14, 30), "on")]), p)
    assert r["b_departures"][0]["outcome"] == "locked"
    assert r["b_departures"][0]["false_lock_candidate"] is True


def test_b_passage_sensor_off_counts_as_the_lock() -> None:
    p = pres([(utc(17, 14, 1), False), (utc(17, 20, 0), True)])
    r = occupancy.analyse(base([], passage=[(utc(17, 14, 3), "on"), (utc(17, 14, 8), "off")]), p)
    assert r["b_departures"][0]["outcome"] == "locked"
    assert datetime.fromisoformat(r["b_departures"][0]["at"]) == t(14, 8)


def test_c_measures_the_door_free_while_nobody_is_on_site() -> None:
    lock = [(utc(17, 23, 59), "locked")]
    p = pres([(utc(17, 10, 48, 54), False), (utc(17, 22, 21, 53), True)])
    r = occupancy.analyse(base([], lock=lock), p)
    assert [x["seconds"] for x in r["c_free_while_away_s"]] == [41579]
    assert datetime.fromisoformat(r["c_free_while_away_s"][0]["t_d"]) == t(10, 48, 54)


def test_d_names_a_stale_living_sensor_at_a_settle() -> None:
    r = occupancy.analyse(base([(utc(17, 12, 0), "resting")], living=[(utc(17, 9, 0), "on")]), pres([]))
    assert len(r["d_stale_settles"]) == 1
    d = r["d_stale_settles"][0]
    assert d["sensor"] == LIVING_ROOM and datetime.fromisoformat(d["on_since"]) == t(9, 0)
    assert datetime.fromisoformat(d["at"]) == t(12, 0)


def test_e_marks_a_spill_candidate() -> None:
    h_all = [(utc(17, 0, 0, 1), "2026-10-18 00:00:00"), (utc(17, 22, 0, 1), "2026-10-17 22:15:00")]
    r = occupancy.analyse(base([], bedroom=[(utc(17, 22, 0), "on")], living=[(utc(17, 22, 5), "on")], h=h_all), pres([]))
    assert len(r["e_shortenings"]) == 1 and r["e_shortenings"][0]["spill_candidate"] is True
    assert r["e_spill_candidates_per_week"] == {"2026-W42": 1}
    bedroom = [(utc(17, 22, 0), "on"), (utc(17, 22, 1), "off"), (utc(17, 22, 3), "on")]
    r = occupancy.analyse(base([], bedroom=bedroom, living=[(utc(17, 22, 5), "on")], h=h_all), pres([]))
    assert len(r["e_shortenings"]) == 1 and r["e_shortenings"][0]["spill_candidate"] is False
    assert r["e_spill_candidates_per_week"].get("2026-W42", 0) == 0


def test_fetch_presence_keeps_only_the_on_site_flag(monkeypatch) -> None:
    attrs = {"latitude": 59.9, "longitude": 10.7, "gps_accuracy": 12}
    body = json.dumps([[
        {"entity_id": JOACHIM, "state": "not_home", "last_changed": "2026-10-17T08:00:00+00:00",
         "attributes": {**attrs, "in_zones": ["zone.home"]}},
        {"entity_id": JOACHIM, "state": "not_home", "last_changed": "2026-10-17T09:00:00+00:00",
         "attributes": {**attrs, "in_zones": []}}]]).encode()
    seen = []

    def urlopen(req, timeout):
        seen.append(req.full_url)
        return io.BytesIO(body)

    monkeypatch.setattr(fetch, "_token", lambda: "token")
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    out = fetch.presence("2026-10-17T00:00:00+02:00", "2026-10-18T00:00:00+02:00")
    assert [set(row) for row in out[0]] == [{"entity_id", "state", "last_changed", "on_site"}] * 2
    assert [row["on_site"] for row in out[0]] == [True, False]
    assert seen[0].startswith("https://lav918-1.kgv14.dev/")
    assert "no_attributes" not in seen[0]


def test_occupancy_refuses_a_history_without_the_label(monkeypatch, tmp_path, capsys) -> None:
    hist = [h for h in base([]) if h[0]["entity_id"] != occupancy.LABEL]
    hp, pp = tmp_path / "h.json", tmp_path / "p.json"
    hp.write_text(json.dumps(hist))
    pp.write_text(json.dumps(pres([])))
    monkeypatch.setattr("sys.argv", ["occupancy.py", str(hp), str(pp)])
    assert occupancy.main() == 2
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("ERROR:")


def test_occupancy_main_prints_a_report(monkeypatch, tmp_path, capsys) -> None:
    hp, pp = tmp_path / "h.json", tmp_path / "p.json"
    hp.write_text(json.dumps(base([(utc(17, 11, 0), "resting")])))
    pp.write_text(json.dumps(pres([])))
    monkeypatch.setattr("sys.argv", ["occupancy.py", str(hp), str(pp), "--m", "90"])
    assert occupancy.main() == 0
    assert "a_settles_while_awake" in json.loads(capsys.readouterr().out)


def test_a_ignores_living_motion_within_v_seconds_after_a_bedroom_on_edge() -> None:
    label = [(utc(17, 11, 0), "resting")]
    kitchen = [(utc(17, 10, 0, 40), "on")]
    r = occupancy.analyse(base(label, kitchen=kitchen, bedroom=[(utc(17, 10, 0), "on")]), pres([]))
    assert r["a_settles_while_awake"] == []
    r = occupancy.analyse(base(label, kitchen=kitchen, bedroom=[(utc(17, 10, 0), "on")]), pres([]), v=30)
    assert len(r["a_settles_while_awake"]) == 1


def test_e_a_later_h_is_not_a_shortening() -> None:
    h = [(utc(17, 0, 0, 1), "2026-10-17 22:00:00"), (utc(17, 22, 0, 1), "2026-10-18 00:00:00")]
    r = occupancy.analyse(base([], bedroom=[(utc(17, 22, 0), "on")], h=h), pres([]))
    assert r["e_shortenings"] == []


def test_c_open_departure_runs_to_end_and_is_flagged() -> None:
    p = pres([(utc(17, 12, 0), False)])
    r = occupancy.analyse(base([]), p, end=t(18, 0))
    assert r["c_free_while_away_s"][0]["seconds"] == 6 * 3600 and r["c_free_while_away_s"][0]["open"] is True
    assert r["b_departures"][0]["open"] is True


def test_c_open_departure_without_end_is_a_lower_bound() -> None:
    r = occupancy.analyse(base([]), pres([(utc(17, 12, 0), False)]))
    assert r["c_free_while_away_s"][0]["seconds"] == 0 and r["c_free_while_away_s"][0]["open"] is True


def test_c_a_departure_with_a_return_is_not_open() -> None:
    r = occupancy.analyse(base([]), pres([(utc(17, 12, 0), False), (utc(17, 13, 0), True)]), end=t(18, 0))
    assert r["c_free_while_away_s"][0]["open"] is False and r["b_departures"][0]["open"] is False


def test_b_evidence_exactly_at_the_bound_counts_without_a_return() -> None:
    p = pres([(utc(17, 12, 0), False)])
    r = occupancy.analyse(base([], lock=[(utc(17, 11, 0), "locked"), (utc(17, 15, 0), "unlocked")]), p, end=t(15, 0))
    assert r["b_departures"][0]["cause"] == "unlock"
    p = pres([(utc(17, 12, 0), False), (utc(17, 15, 0), True)])
    r = occupancy.analyse(base([], lock=[(utc(17, 11, 0), "locked"), (utc(17, 15, 0), "unlocked")]), p)
    assert r["b_departures"][0]["cause"] is None


def test_c_end_before_the_departure_gives_zero_not_a_reversed_interval() -> None:
    r = occupancy.analyse(base([]), pres([(utc(17, 12, 0), False)]), end=t(8, 0))
    assert r["c_free_while_away_s"][0]["seconds"] == 0 and r["c_free_while_away_s"][0]["open"] is True


def test_occupancy_refuses_an_end_without_an_offset(monkeypatch, tmp_path, capsys) -> None:
    hp, pp = tmp_path / "h.json", tmp_path / "p.json"
    hp.write_text(json.dumps(base([])))
    pp.write_text(json.dumps(pres([])))
    monkeypatch.setattr("sys.argv", ["occupancy.py", str(hp), str(pp), "--end", "2026-10-18T00:00:00"])
    assert occupancy.main() == 2
    assert capsys.readouterr().err.startswith("ERROR:")
