"""W-5 interface (spec §6): the new inputs, their ranges and defaults, the awake-delay warning (P4)."""

import pytest
import yaml

from .conftest import BLUEPRINT, REPO


def blueprint_inputs() -> dict:
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_constructor("!input", lambda loader, node: loader.construct_scalar(node))
    groups = yaml.load(BLUEPRINT.read_text(), Loader=Loader)["blueprint"]["input"]
    return {name: spec for group in groups.values() for name, spec in group["input"].items()}


@pytest.mark.parametrize("name, default, low, high", [
    ("motion_delay", 45, 1, 720), ("vacancy_delay", 45, 1, 720), ("unlock_delay", 45, 1, 720),
    ("resting_delay", 15, 1, 720), ("departure_delay", 5, 0, 60)])
def test_t117_delays_have_the_spec_ranges_and_defaults(name, default, low, high) -> None:
    spec = blueprint_inputs()[name]
    assert spec["default"] == default
    assert (spec["selector"]["number"]["min"], spec["selector"]["number"]["max"]) == (low, high)


def test_t117_departure_lock_is_a_boolean_on_by_default() -> None:
    spec = blueprint_inputs()["departure_lock"]
    assert spec["default"] is True and "boolean" in spec["selector"]


def test_t117_the_awake_delay_warns_below_75_minutes() -> None:
    """P4 (W-6): the living-room sensor was silent 60 min while Joachim lay still on the couch 2 m away."""
    spec = blueprint_inputs()["motion_delay"]
    assert spec["name"] == "Awake delay (M)"
    assert "75 min" in spec["description"]


def test_t117_resting_lock_bolt_off_names_its_cost() -> None:
    assert "indefinitely" in blueprint_inputs()["resting_lock_bolt"]["description"]      # K23


def test_t118_readme_and_description_explain_rooms_and_departures() -> None:
    readme = (REPO / "README.md").read_text()
    for phrase in ("Awake delay (M)", "Resting delay (R)", "Departure delay (D)", "Vacancy delay (V)",
                   "Unlock delay (U)", "about 75 min", "2026-11-17-cabin-auto-lock-room-occupancy-design.md"):
        assert phrase in readme, phrase
    description = BLUEPRINT.read_text().split("  domain: automation")[0]
    assert "2026-11-17-cabin-auto-lock-room-occupancy-design.md" in description
    assert "departure" in description and "bedroom" in description
