"""scripts/migrate_motion_rooms.py on the live room files (copied read-only from the home instance, 2026-09-26).

The live files end without a newline after their last line; the fixtures keep that.
"""

import importlib.util
import pathlib

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("migrate_motion_rooms", REPO / "scripts" / "migrate_motion_rooms.py")
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

ROOMS: dict[str, dict] = yaml.safe_load((pathlib.Path(__file__).parent / "rooms.yaml").read_text())
REQUIRE = "# Require: https://github.com/jmgiaever/home-assistant-blueprints/blob/master/automation/motion_detected_lights.yaml\n"

HALLWAY = REQUIRE + """\
automation:
  - id: 'hallway_motion_active_lights'
    alias: "Hallway: Motion active lights"
    description: ''
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.hallway_motion_sensor_motion_detection
          - binary_sensor.hallway_stairway_motion_sensor_motion_detection
        synced_lights:
          - light.hallway_ceiling_light
        #illuminance_sensors:
        #  - sensor.hallway_motion_sensor_illuminance
        #  - sensor.hallway_stairway_motion_sensor_illuminance
        #illuminance_threshold: 9
        after_wait_actions:
          wait_template: "{{ is_state('input_boolean.housekeeping_mode', 'off') }}"
        delay: 3"""

HALLWAY_MIGRATED = REQUIRE + """\
automation:
  - id: 'hallway_motion_active_lights'
    alias: "Hallway: Motion active lights"
    description: ''
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.hallway_motion_sensor_motion_detection
          - binary_sensor.hallway_stairway_motion_sensor_motion_detection
        synced_lights:
          - light.hallway_ceiling_light
        #illuminance_sensors:
        #  - sensor.hallway_motion_sensor_illuminance
        #  - sensor.hallway_stairway_motion_sensor_illuminance
        #illuminance_threshold: 9
        delay: 3
        hold_before_dim: true
        hold_conditions:
          - condition: state
            entity_id: input_boolean.housekeeping_mode
            state: 'on'
"""

INNER_LIVING_ROOM = REQUIRE + """\
automation:
  - id: 'inner_living_room_motion_active_lights'
    alias: 'Inner living room: Motion active lights'
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.inner_living_room_motion_sensor_motion_detection
          #- binary_sensor.test_on_off_bool
        synced_lights:
          - light.inner_living_room_chandelier_light
        #illuminance_sensors:
        #  - sensor.inner_living_room_motion_sensor_illuminance
        #illuminance_threshold: 10
        after_wait_actions:
          - wait_template: "{{ is_state('input_boolean.housekeeping_mode', 'off') }}"
          # Our living rooms are «open» between. Wait until motion in both are off to turn off the lights
          # - wait_template: "{{ is_state_attr('automation.living_room_motion_active_lights', 'current', 0) }}"
        wait_actions_before_dim: []
        delay: 1"""

DINING_ROOM_MIGRATED = REQUIRE + """\
automation:
  - id: dining_room_motion_active_lights
    alias: 'Dining room: Motion active lights'
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.dining_room_motion_sensor_motion_detection
        synced_lights:
          - light.dining_room_chandelier_light
        #illuminance_sensors:
        #  - sensor.inner_living_room_motion_sensor_illuminance
        #illuminance_threshold: 10
        delay: 1
        hold_before_dim: false
        hold_conditions:
          - condition: state
            entity_id: input_boolean.housekeeping_mode
            state: 'on'
          - condition: state
            entity_id: binary_sensor.living_room_motion_sensor_motion_detection
            state: 'on'
"""

LIVING_ROOM = REQUIRE + """\
automation:
  - id: 'living_room_motion_active_lights'
    alias: 'Living room: Motion active lights'
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.living_room_motion_sensor_motion_detection
        synced_lights:
          - light.living_room_chandelier_light
          - light.living_room_piano_light
        #illuminance_sensors:
        #  - sensor.living_room_motion_sensor_illuminance
        #illuminance_threshold: 10
        after_wait_actions:
          - wait_template: "{{ is_state('input_boolean.housekeeping_mode', 'off') }}"
        wait_actions_before_dim:
          # Our living rooms are «open» between. Wait until motion in both are off to turn off the lights
          - wait_template: "{{ is_state_attr('automation.inner_living_room_motion_active_lights', 'current', 0) }}"
        delay: 15"""

LIVING_ROOM_MIGRATED = REQUIRE + """\
automation:
  - id: 'living_room_motion_active_lights'
    alias: 'Living room: Motion active lights'
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.living_room_motion_sensor_motion_detection
        synced_lights:
          - light.living_room_chandelier_light
        #illuminance_sensors:
        #  - sensor.living_room_motion_sensor_illuminance
        #illuminance_threshold: 10
        delay: 15
        hold_before_dim: true
        hold_conditions:
          - condition: state
            entity_id: input_boolean.housekeeping_mode
            state: 'on'
          - condition: state
            entity_id: binary_sensor.dining_room_motion_sensor_motion_detection
            state: 'on'
"""

BATHROOM_SWITCH = """\
switch:
  - platform: template
    switches:
      master_bathroom_light_automation:
        friendly_name: "Master bathroom: Light automation"
        value_template: "{{ is_state('automation.master_bathroom_motion_active_lights', 'on') }}"
        turn_on:
          service: automation.turn_on
          target:
            entity_id: automation.master_bathroom_motion_active_lights
        turn_off:
          service: automation.turn_off
          target:
            entity_id: automation.master_bathroom_motion_active_lights
        icon_template: >-
          {% if is_state('automation.master_bathroom_motion_active_lights', 'on') %}
            mdi:motion-sensor
          {% else %}
            mdi:motion-sensor-off
          {% endif %}

"""

BATHROOM = BATHROOM_SWITCH + REQUIRE + """\
automation:
  - id: 'master_bathroom_motion_active_lights'
    alias: "Master bathroom: Motion active lights"
    use_blueprint:
      path: motion_detected_lights.yaml
      input:
        trigger_sensors:
          - binary_sensor.master_bathroom_motion_sensor_motion_detection
        synced_lights:
          - light.master_bathroom_ceiling_light
        after_wait_actions:
          - wait_template: "{{ is_state('input_boolean.housekeeping_mode', 'off') }}"
          - if: "{{ not states('sensor.master_bathroom_humidity_change') in ['unavailable', 'unknown'] }}"
            then:
              wait_template: "{{ states('sensor.master_bathroom_humidity_change')|int < 0 }}"
          - choose:
            - conditions: >
                {{ states('media_player.master_bathroom_speaker') in ['playing', 'paused', 'idle'] }}
              sequence:
                # Wait for media_player to stop before cutting lights
                - wait_template: >-
                    {{ is_state('media_player.master_bathroom_speaker', 'playing') }}
                  timeout: 30
                - choose:
                  - conditions: >-
                      {{ wait.completed }}
                    sequence:
                      - wait_for_trigger:
                        - platform: state
                          entity_id: media_player.master_bathroom_speaker
                          to: "off"
                          for: 30
                        - platform: state
                          entity_id: media_player.master_bathroom_speaker
                          to: "unavailable"
                          for: 30
                        - platform: state
                          entity_id: media_player.master_bathroom_speaker
                          to: "paused"
                          for: 60
                        - platform: state
                          entity_id: media_player.master_bathroom_speaker
                          to: "idle"
                          for: 60"""


def test_the_waits_are_replaced_and_comments_stay() -> None:
    assert migration.migrate(HALLWAY, ROOMS["hallway"]) == HALLWAY_MIGRATED


def test_the_inner_living_room_becomes_the_dining_room() -> None:
    assert migration.migrate(INNER_LIVING_ROOM, ROOMS["dining_room"]) == DINING_ROOM_MIGRATED


def test_lights_that_no_longer_exist_are_dropped_and_both_waits_go() -> None:
    assert migration.migrate(LIVING_ROOM, ROOMS["living_room"]) == LIVING_ROOM_MIGRATED


def test_the_bathroom_keeps_its_switch_and_gets_todays_light_and_holds() -> None:
    result = migration.migrate(BATHROOM, ROOMS["master_bathroom"])
    assert result.startswith(BATHROOM_SWITCH + REQUIRE)
    assert "after_wait_actions" not in result and "humidity_change" not in result
    assert "          - light.master_bathroom_ceiling_lights\n" in result
    assert result.endswith("".join(migration.render_holds(ROOMS["master_bathroom"], 8)))
    automation = migration._find_automations(yaml.load(result, Loader=migration._AnyTagLoader))[0]
    assert automation["use_blueprint"]["input"]["hold_conditions"][1]["value_template"] == (
        "{{ states('sensor.master_bathroom_motion_sensor_humidity') | float(0) > 60 }}"
    )


def test_a_file_without_the_blueprint_is_refused() -> None:
    with pytest.raises(ValueError, match="expected one automation"):
        migration.migrate("automation: []\n", ROOMS["hallway"])


def test_an_already_migrated_file_is_refused() -> None:
    with pytest.raises(ValueError, match="already migrated"):
        migration.migrate(HALLWAY_MIGRATED, ROOMS["hallway"])


def test_the_command_writes_the_new_file_and_prints_the_diff(tmp_path: pathlib.Path, capsys) -> None:
    source = tmp_path / "src" / ROOMS["hallway"]["file"]
    source.parent.mkdir(parents=True)
    source.write_text(HALLWAY)
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "hallway"]) == 0
    assert (tmp_path / "dst" / ROOMS["hallway"]["file"]).read_text() == HALLWAY_MIGRATED
    assert source.read_text() == HALLWAY
    assert "+        hold_before_dim: true" in capsys.readouterr().out


def test_the_command_reports_a_missing_file(tmp_path: pathlib.Path, capsys) -> None:
    assert migration.main([str(tmp_path / "src"), str(tmp_path / "dst"), "--only", "kitchen"]) == 1
    assert "FAILED kitchen" in capsys.readouterr().err
