#!/usr/bin/env python3
"""Mutation check for automation/motion_detected_lights.yaml (spec §7).

Each mutation is (name, anchor, replacement). The anchor must occur exactly once in the blueprint. The
mutated blueprint is written to a temp copy of the repo and tests/motion_lights must go red. A suite run
that exceeds TIMEOUT counts as red: a mutation that makes the cycle spin may hang it.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "motion_detected_lights.yaml"
TIMEOUT = 300

MUTATIONS: list[tuple[str, str, str]] = [
    ("dim lights without a brightness (drop the numeric-brightness filter)",
     " if s.attributes.brightness is defined and s.attributes.brightness is number %}",
     " if s.attributes.brightness is defined %}"),
    ("undo the dim on a light switched off by hand (drop the on-filter in the undo)",
     "for_each: \"{{ pre_dim_levels | list | select('is_state', 'on') | list }}\"",
     "for_each: \"{{ pre_dim_levels | list }}\""),
    ("hold without a limit (drop max_hold)",
     "{{ outcome == 'none' and now().timestamp() < hold_until }}",
     "{{ outcome == 'none' }}"),
    ("average lux readings that are not numbers",
     "| select('is_number') | map('float') | list }}",
     "| map('float') | list }}"),
    ("take synced_lights as given (drop the string normalisation)",
     "lights: \"{{ [lights_input] if lights_input is string else lights_input | list }}\"",
     "lights: \"{{ lights_input }}\""),
    ("never hold at full brightness",
     "if: \"{{ hold_before_dim | bool(true) }}\"",
     "if: \"{{ false }}\""),
    ("never hold dimmed",
     "if: \"{{ not (hold_before_dim | bool(true)) }}\"",
     "if: \"{{ false }}\""),
    ("restore the memory on motion before the dim",
     "        - alias: \"Pre-dim: motion?\"\n"
     "          if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"\n"
     "          then:\n"
     "            - variables:\n"
     "                outcome: motion\n",
     "        - alias: \"Pre-dim: motion?\"\n"
     "          if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"\n"
     "          then:\n"
     "            - variables:\n"
     "                outcome: motion\n"
     "            - action: scene.turn_on\n"
     "              target:\n"
     "                entity_id: \"{{ memory }}\"\n"),
    ("turn the lights on at entry when one is already on",
     "alias: \"Entry: dark room\"\n        if: \"{{ lights | select('is_state', 'on') | list | count == 0 }}\"",
     "alias: \"Entry: dark room\"\n        if: \"{{ true }}\""),
    ("drop the state check after the dimmed wait (D23)",
     "alias: \"Dimmed: motion?\"\n"
     "              if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "alias: \"Dimmed: motion?\"\n              if: \"{{ wait.trigger is not none }}\""),
    ("turn off every synced light at the end, not only those that are on",
     "          action: light.turn_off\n          target:\n            entity_id: \"{{ lights | select('is_state', 'on') | list }}\"",
     "          action: light.turn_off\n          target:\n            entity_id: \"{{ lights }}\""),
    ("keep going after a hand-off (drop step d)",
     "            - variables:\n                outcome: end\n        - condition: template",
     "            - variables:\n                outcome: none\n        - condition: template"),
    ("do not reset the outcome at the start of a pass (the cycle spins)",
     "        - variables:\n            outcome: none\n        - alias: \"a. wait until quiet\"",
     "        - alias: \"a. wait until quiet\""),
    ("let a failing light abort the run at entry",
     "            else:\n              - action: light.turn_on\n                target:\n"
     "                  entity_id: \"{{ lights }}\"\n                continue_on_error: true\n",
     "            else:\n              - action: light.turn_on\n                target:\n"
     "                  entity_id: \"{{ lights }}\"\n"),
    ("never restore the memory",
     "{{ saved | count > 0 and saved | reject('in', lights) | list | count == 0 }}",
     "{{ false }}"),
    ("restore a memory holding lights outside the room (drop D24)",
     " and saved | reject('in', lights) | list | count == 0 }}",
     " }}"),
    ("no start trigger",
     "  - trigger: homeassistant\n    event: start\n    id: start\n",
     ""),
    ("no reload trigger",
     "  - trigger: event\n    event_type: automation_reloaded\n    id: reloaded\n",
     ""),
    ("a hold ignores motion",
     "alias: \"Hold: motion?\"\n"
     "                    if: \"{{ wait.trigger is not none or sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "alias: \"Hold: motion?\"\n                    if: \"{{ false }}\""),
    ("dim a very dim light to off",
     "{{ [1, (pre_dim_levels[repeat.item]",
     "{{ [0, (pre_dim_levels[repeat.item]"),
    ("stay dark in a darker room (lux comparison reversed)",
     "and (lux_values | sum / lux_values | count) > lux_threshold | float }}",
     "and (lux_values | sum / lux_values | count) < lux_threshold | float }}"),
]


def run_suite(repo_copy: pathlib.Path) -> str:
    try:
        rc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/motion_lights"],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        ).returncode
    except subprocess.TimeoutExpired:
        return "killed (timeout)"
    return "killed" if rc != 0 else "SURVIVED"


def main() -> int:
    original = BLUEPRINT.read_text()
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        target = copy / "automation" / "motion_detected_lights.yaml"
        if run_suite(copy) != "SURVIVED":
            print("the unmutated suite is not green; fix it before checking mutations")
            return 1
        for name, anchor, replacement in MUTATIONS:
            count = original.count(anchor)
            if count != 1:
                problems.append(f"ANCHOR   {name}: found {count} times, expected once (list drifted)")
                continue
            target.write_text(original.replace(anchor, replacement))
            status = run_suite(copy)
            print(f"{status:17s} {name}")
            if status == "SURVIVED":
                problems.append(f"SURVIVED {name}")
        target.write_text(original)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(MUTATIONS)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
