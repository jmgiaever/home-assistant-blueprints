"""scripts/migrate_motion_rooms.py on the live room files.

rooms_live/<key>.yaml is each room's file as fetched read-only from the home instance on 2026-09-26 (they end
without a final newline; the dining room's file is still the old "Inner living room" one), and
rooms_live/<key>.migrated.yaml is what the deploy must write. The pairs are the exact diffs Task 13 makes.
"""

import importlib.util
import pathlib

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).parent
_spec = importlib.util.spec_from_file_location("migrate_motion_rooms", REPO / "scripts" / "migrate_motion_rooms.py")
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

ROOMS: dict[str, dict] = yaml.safe_load((HERE / "rooms.yaml").read_text())
OLD_INPUTS = {"after_wait_actions", "wait_actions_before_dim"}


def live(key: str) -> str:
    return (HERE / "rooms_live" / f"{key}.yaml").read_text()


def migrated(key: str) -> str:
    return (HERE / "rooms_live" / f"{key}.migrated.yaml").read_text()


def test_every_room_has_a_live_file_and_an_expected_result() -> None:
    names = {path.name for path in (HERE / "rooms_live").glob("*.yaml")}
    assert names == {f"{key}.yaml" for key in ROOMS} | {f"{key}.migrated.yaml" for key in ROOMS}


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_each_live_room_file_migrates_to_the_expected_text(key: str) -> None:
    assert migration.migrate(live(key), ROOMS[key]) == migrated(key)


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_the_expected_result_reads_back_as_the_room(key: str) -> None:
    automations = migration._find_automations(yaml.load(migrated(key), Loader=migration._AnyTagLoader))
    assert len(automations) == 1
    automation = automations[0]
    assert (automation["id"], automation["alias"]) == (ROOMS[key]["id"], ROOMS[key]["alias"])
    inputs = automation["use_blueprint"]["input"]
    for name in ("trigger_sensors", "synced_lights", "hold_before_dim", "hold_conditions"):
        assert inputs[name] == ROOMS[key][name]
    assert not OLD_INPUTS & inputs.keys()


@pytest.mark.parametrize("key", sorted(ROOMS))
def test_only_the_input_block_and_the_automation_name_change(key: str) -> None:
    """Every line outside the blueprint automation's inputs, comments included, survives unchanged."""
    before, after = live(key).splitlines(), migrated(key).splitlines()
    input_lines = {line for line in before if line.startswith(" " * 8) and line.strip()}  # the inputs' indent and deeper
    name_lines = {line for line in before if line.strip().startswith(("- id:", "alias:"))}
    for line in before:
        if line not in input_lines and line not in name_lines:
            assert line in after, line


STRAY_COMMENT = """\
automation:
  - id: 'hallway_motion_active_lights'
    alias: "Hallway: Motion active lights"
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.hallway_motion_sensor_motion_detection
          - binary_sensor.hallway_stairway_motion_sensor_motion_detection
        synced_lights:
          - light.hallway_ceiling_light
        illuminance_sensors:
          - sensor.lux_a
        after_wait_actions:
        # a comment at the keys' own indent, inside the block being removed
          - wait_template: "{{ b }}"
        delay: 3"""


def test_a_comment_inside_a_removed_block_makes_the_script_refuse_rather_than_glue() -> None:
    """R8: the comment ends the removal early and the rest of the block would attach to `illuminance_sensors`."""
    with pytest.raises(ValueError, match="does not read back"):
        migration.migrate(STRAY_COMMENT, ROOMS["hallway"])


def test_an_input_the_migration_does_not_touch_is_kept_verbatim() -> None:
    text = STRAY_COMMENT.replace("        # a comment at the keys' own indent, inside the block being removed\n", "")
    result = migration.migrate(text, ROOMS["hallway"])
    inputs = migration._find_automations(yaml.load(result, Loader=migration._AnyTagLoader))[0]["use_blueprint"]["input"]
    assert inputs["illuminance_sensors"] == ["sensor.lux_a"] and inputs["delay"] == 3


def test_a_file_without_the_blueprint_is_refused() -> None:
    with pytest.raises(ValueError, match="expected one automation"):
        migration.migrate("automation: []\n", ROOMS["hallway"])


def test_an_already_migrated_file_is_refused() -> None:
    with pytest.raises(ValueError, match="already migrated"):
        migration.migrate(migrated("hallway"), ROOMS["hallway"])


def test_the_command_writes_the_new_file_and_prints_the_diff(tmp_path: pathlib.Path, capsys) -> None:
    source = tmp_path / "src" / ROOMS["hallway"]["file"]
    source.parent.mkdir(parents=True)
    source.write_text(live("hallway"))
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "hallway"]) == 0
    assert (tmp_path / "dst" / ROOMS["hallway"]["file"]).read_text() == migrated("hallway")
    assert source.read_text() == live("hallway")
    assert "+        hold_before_dim: true" in capsys.readouterr().out


def test_the_command_reports_a_missing_file(tmp_path: pathlib.Path, capsys) -> None:
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "kitchen"]) == 1
    assert "FAILED kitchen" in capsys.readouterr().err


def test_the_command_writes_nothing_unless_every_room_succeeds(tmp_path: pathlib.Path, capsys) -> None:
    """R8: a half-written DST must never be packaged for the deploy."""
    source = tmp_path / "src" / ROOMS["hallway"]["file"]
    source.parent.mkdir(parents=True)
    source.write_text(live("hallway"))  # the kitchen's file is missing
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "hallway", "--only", "kitchen"]) == 1
    assert not (tmp_path / "dst").exists()
    assert "FAILED kitchen" in capsys.readouterr().err
