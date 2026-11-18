"""Shared fixtures: a real HA core, the blueprint installed in a temp config dir, a fake lock, two helpers."""

from __future__ import annotations

import asyncio
import pathlib
import shutil
from datetime import datetime, timedelta

import pytest
import yaml
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .fakes import LOCK, OPERATOR, PASSAGE, SWITCH, TRIGGER, FakeTTLock

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "cabin_auto_lock.yaml"
BLUEPRINT_PATH = "jmgiaever/cabin_auto_lock.yaml"

HELPER = "input_datetime.hytta_vacancy"
PASSAGE_HELPER = "input_datetime.hytta_passage_until"
STATE = "input_select.hytta_state"
KITCHEN = "binary_sensor.kitchen_motion"
LIVING = "binary_sensor.living_motion"
BEDROOM = "binary_sensor.bedroom_motion"
JOACHIM = "person.joachim"
LUKAS = "person.lukas"
AUTOMATION = "automation.hytta_auto_lock_policy"

BEDROOM2 = "binary_sensor.bedroom2_motion"

# The Hytta site's settings (spec §7): the tests of W-5 run with these and Joachim home.
HYTTA: dict = {"motion_delay": 120, "vacancy_delay": 45, "unlock_delay": 45, "resting_delay": 15,
               "departure_lock": True, "departure_delay": 5}

W_NONE_BEFORE = 978307200.0        # 2001-01-01T00:00:00Z: any W before this means "no window" (D29)

# ---- expected service calls ----
LOCK_CALL = ("lock.lock", {"entity_id": [LOCK]})
CLEAR = ("ttlock.configure_passage_mode", {"entity_id": [LOCK], "enabled": False})
VACATE = [LOCK_CALL, CLEAR]        # a settle from an unlocked door with a live window and auto-lock still armed


def arm(seconds: int = 30) -> tuple[str, dict]:
    return ("ttlock.configure_autolock", {"entity_id": [LOCK], "enabled": True, "seconds": seconds})


def open_data(start: str, end: str, day: str) -> dict:
    """The data of one opening passage write (what calls_of() returns)."""
    return {"entity_id": [LOCK], "enabled": True, "auto_unlock": False, "all_day": False,
            "start_time": start, "end_time": end, "days": [day]}


def open_call(start: str, end: str, day: str) -> tuple[str, dict]:
    return ("ttlock.configure_passage_mode", open_data(start, end, day))


def local_ts(*args: int) -> float:
    """datetime(*args) in the harness time zone as a UTC timestamp."""
    return datetime(*args, tzinfo=dt_util.DEFAULT_TIME_ZONE).timestamp()


def at(hour: int, minute: int, second: int = 30, microsecond: int = 123456, day: int = 23) -> datetime:
    """A fixed wall clock on Wednesday 2026-09-23 (local); policy() keeps it when the minute is a multiple of 5."""
    return datetime(2026, 9, day, hour, minute, second, microsecond, tzinfo=dt_util.DEFAULT_TIME_ZONE)


def hm(hour: int, minute: int, second: int = 0, day: int = 23) -> float:
    """A local wall-clock time on 2026-09-<day> as a UTC timestamp."""
    return local_ts(2026, 9, day, hour, minute, second)


def ticks(h0: int, m0: int, h1: int, m1: int) -> list[tuple[int, int]]:
    """Every 5-minute mark from h0:m0 to h1:m1 inclusive (m0 and m1 are multiples of 5)."""
    start, end = h0 * 60 + m0, h1 * 60 + m1
    return [(m // 60, m % 60) for m in range(start, end + 1, 5)]


DEFAULT_INPUTS: dict = {
    "lock_entity": LOCK,
    "last_trigger_sensor": TRIGGER,
    "auto_lock_switch": SWITCH,
    "last_operator_sensor": OPERATOR,
    "passage_mode_sensor": PASSAGE,
    "vacancy_helper": HELPER,
    "passage_helper": PASSAGE_HELPER,
    "motion_delay": 45,
    "vacancy_delay": 45,
    "unlock_delay": 45,
    "resting_delay": 15,
    "departure_lock": False,
    "departure_delay": 5,
    "presence_delay": 20,
    "armed_seconds": 30,
    "resting_lock_bolt": True,
    "motion_sensors": [KITCHEN, LIVING],
    "resting_sensors": [BEDROOM],
    "presence_entities": [JOACHIM, LUKAS],
    "trusted_operators": [],
    "night_enabled": False,
    "night_time": "23:00:00",
    "stale_countdown_unlock": True,
    "stale_countdown_window": 90,
    "notify_actions": [{"action": "test.notify"}],
    "state_select": STATE,
    "on_occupied": [{"action": "test.on_occupied"}],
    "on_resting": [{"action": "test.on_resting"}],
    "on_vacant": [{"action": "test.on_vacant"}],
}


@pytest.fixture(autouse=True)
def fixed_wall_clock(freezer):
    """Every test starts on Wednesday 2026-09-23 at 14:00 in the time zone in force when this fixture runs, which is
    before the harness sets US/Pacific: a test that does not move the clock again runs at 07:00 local. The suite must
    never depend on the real clock: the window end (23:59 or the night time) and the midnight renewal depend on
    the time of day, and so do the call sequences the tests assert (amendment 1 found this at 23:2x harness time
    on 2026-09-23)."""
    freezer.move_to(datetime(2026, 9, 23, 14, 0, 0, tzinfo=dt_util.DEFAULT_TIME_ZONE))


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Temp HA config dir with the blueprint installed where HA looks for it."""
    dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "automation" / "jmgiaever"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, dest / "cabin_auto_lock.yaml")
    # The template blueprints (tests/test_2x_*), where HA looks for domain: template blueprints.
    template_dest = pathlib.Path(hass_tmp_config_dir) / "blueprints" / "template" / "jmgiaever"
    template_dest.mkdir(parents=True, exist_ok=True)
    for source in (REPO / "template").glob("*.yaml"):
        shutil.copy(source, template_dest / source.name)
    return hass_tmp_config_dir


@pytest.fixture
def fake(hass: HomeAssistant) -> FakeTTLock:
    return FakeTTLock(hass)


@pytest.fixture
def hooks(hass: HomeAssistant) -> dict[str, list]:
    return {name: async_mock_service(hass, "test", name) for name in ("notify", "on_occupied", "on_resting", "on_vacant")}


@pytest.fixture
def notifications(hass: HomeAssistant) -> dict[str, list]:
    return {
        "create": async_mock_service(hass, "persistent_notification", "create"),
        "dismiss": async_mock_service(hass, "persistent_notification", "dismiss"),
    }


@pytest.fixture
def clock(hass: HomeAssistant, freezer):
    """Advance fake time in steps, firing HA timers (time triggers, delays, wait timeouts) on the way."""

    async def advance(seconds: float, step: float = 60) -> None:
        # Never call hass.async_block_till_done() here: a run parked in a delay/wait_template
        # waits on a timer that only the next tick fires, and block_till_done would hang on it
        # (time.monotonic is frozen too). Yielding a few loop iterations per tick is enough
        # for due runs to progress to their next timer or to completion.
        remaining = float(seconds)
        while remaining > 0:
            d = min(step, remaining)
            freezer.tick(timedelta(seconds=d))
            async_fire_time_changed(hass, dt_util.utcnow())
            for _ in range(20):
                await asyncio.sleep(0)
            remaining -= d

    return advance


def helper_ts(hass: HomeAssistant) -> float:
    return float(hass.states.get(HELPER).attributes["timestamp"])


def w_ts(hass: HomeAssistant) -> float:
    return float(hass.states.get(PASSAGE_HELPER).attributes["timestamp"])


def w_is_none(hass: HomeAssistant) -> bool:
    return w_ts(hass) < W_NONE_BEFORE


async def set_helper(hass: HomeAssistant, ts: float) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": HELPER, "timestamp": ts}, blocking=True)


async def set_w_none(hass: HomeAssistant) -> None:
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": PASSAGE_HELPER, "datetime": "2000-01-01 00:00:00"}, blocking=True)


@pytest.fixture
def until(hass: HomeAssistant, freezer):
    """Step the frozen clock to exactly a local wall-clock time, firing timers on the way (in steps of at most 60 s)."""

    async def _until(hour: int, minute: int, second: int = 0, day: int = 23) -> None:
        target = hm(hour, minute, second, day)
        assert target > dt_util.utcnow().timestamp(), "until() needs a target in the future"
        # Like clock(): never hass.async_block_till_done() here (a run parked in a wait would hang on it).
        while (now := dt_util.utcnow().timestamp()) < target:
            nxt = dt_util.utc_from_timestamp(min(now + 60, target))
            freezer.move_to(nxt)
            async_fire_time_changed(hass, nxt)
            for _ in range(20):
                await asyncio.sleep(0)

    return _until


async def put(hass: HomeAssistant, entity: str, state: str, attributes: dict | None = None) -> None:
    hass.states.async_set(entity, state, attributes)
    await hass.async_block_till_done()


async def report(hass: HomeAssistant, entity: str) -> None:
    """A same-state write: moves last_reported only, fires no state trigger."""
    current = hass.states.get(entity)
    hass.states.async_set(entity, current.state, current.attributes)
    await hass.async_block_till_done()


async def arrive(hass: HomeAssistant, fake: FakeTTLock) -> None:
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()


def restore_fresh(hass: HomeAssistant, entity: str, state: str, attributes: dict | None = None) -> None:
    """A state as after a restart: last_reported == last_changed (P2)."""
    hass.states.async_remove(entity)
    hass.states.async_set(entity, state, attributes)


async def reload_automation(hass: HomeAssistant) -> None:
    """Reload the automation from a configuration.yaml with a changed description (HA re-creates only changed ones)."""
    config = {**hass.data["test_policy_config"], "description": f"reload {dt_util.utcnow().isoformat()}"}
    (pathlib.Path(hass.config.config_dir) / "configuration.yaml").write_text(
        yaml.safe_dump({"automation": [config]}))
    await hass.services.async_call("automation", "reload", blocking=True)
    await hass.async_block_till_done()


@pytest.fixture
async def policy(hass: HomeAssistant, fake: FakeTTLock, hooks, notifications, clock, freezer):
    """Set up helpers + the blueprint automation. Scene after setup: VACANT, no window, grace passed, calls cleared."""

    async def _setup(grace: bool = True, present: tuple = (), initial: dict | None = None, **overrides) -> None:
        # Deterministic position in the 5-minute safety-net cycle: start at M0:30.123456 of the current
        # 5-minute block (the frozen clock moves back by at most five minutes). The grace then ends at
        # +3:00, the first safety-net tick lands at +4:30, and the non-zero microsecond keeps an explicit
        # lock's H := now in the past for HA's whole-second time trigger.
        now = dt_util.now()
        freezer.move_to(now.replace(minute=(now.minute // 5) * 5, second=30, microsecond=123456))
        inputs = {**DEFAULT_INPUTS, **overrides}
        for entity, state in {KITCHEN: "off", LIVING: "off", BEDROOM: "off", **(initial or {})}.items():
            hass.states.async_set(entity, state)
        for person in (JOACHIM, LUKAS):
            hass.states.async_set(person, "home" if person in present else "not_home")
        assert await async_setup_component(
            hass, "input_datetime",
            {"input_datetime": {
                "hytta_vacancy": {"name": "Hytta vacancy", "has_date": True, "has_time": True},
                "hytta_passage_until": {"name": "Hytta passage until", "has_date": True, "has_time": True},
            }},
        )
        assert await async_setup_component(
            hass, "input_select",
            {"input_select": {"hytta_state": {"options": ["occupied", "resting", "vacant"], "initial": "vacant"}}},
        )
        await set_helper(hass, dt_util.utcnow().timestamp())
        await set_w_none(hass)
        fake.passage_helper_entity = PASSAGE_HELPER
        config = {"id": "hytta", "alias": "Hytta auto-lock policy",
                  "use_blueprint": {"path": BLUEPRINT_PATH, "input": inputs}}
        hass.data["test_policy_config"] = config
        assert await async_setup_component(hass, "automation", {"automation": [config]})
        await hass.async_block_till_done()
        assert hass.states.get(AUTOMATION).state == "on"
        # Re-register the notification mocks now: if HA loaded the real persistent_notification
        # component while setting up automation, it replaced the handlers registered earlier.
        notifications["create"] = async_mock_service(hass, "persistent_notification", "create")
        notifications["dismiss"] = async_mock_service(hass, "persistent_notification", "dismiss")
        if grace:
            await clock(180)
        # A safety-net tick during the grace may have relabelled the cabin; the documented
        # scene after setup is 'vacant' (the door rules never read this helper).
        await hass.services.async_call("input_select", "select_option", {"entity_id": STATE, "option": "vacant"}, blocking=True)
        await hass.async_block_till_done()
        fake.reset_calls()
        fake.helper_at_call.clear()
        for calls in hooks.values():
            calls.clear()
        notifications["create"].clear()
        notifications["dismiss"].clear()

    yield _setup

    if hass.states.get(AUTOMATION) is not None:
        await hass.services.async_call("automation", "turn_off", {"entity_id": AUTOMATION}, blocking=True)
        await hass.async_block_till_done()
    assert fake.disarms == 0, "the automation disabled auto-lock (D32 forbids it)"
    assert fake.live_writes == 0, "the automation wrote onto a live window (D43/D46 forbid it)"
