#!/usr/bin/env python3
"""Mutation check for automation/motion_detected_lights.yaml (spec §7).

Each mutation is (name, anchor, replacement); anchor and replacement may also be tuples of the same length,
applied simultaneously (so two anchors can swap). Every anchor must occur exactly once in the blueprint. The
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

Anchor = str | tuple[str, ...]

MUTATIONS: list[tuple[str, Anchor, Anchor]] = [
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
    ("swap the two hold positions",
     ("if: \"{{ hold_before_dim | bool(true) }}\"", "if: \"{{ not (hold_before_dim | bool(true)) }}\""),
     ("if: \"{{ not (hold_before_dim | bool(true)) }}\"", "if: \"{{ hold_before_dim | bool(true) }}\"")),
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
     "                  entity_id: \"{{ lights }}\"\n                data:\n                  brightness_pct: 100\n"
     "                continue_on_error: true\n",
     "                  entity_id: \"{{ lights }}\"\n                data:\n                  brightness_pct: 100\n"),
    ("never restore the memory",
     "{{ saved | count > 0 and saved | reject('in', lights) | list | count == 0\n"
     "                 and saved | select('has_value') | list | count > 0 }}",
     "{{ false }}"),
    ("restore a memory holding lights outside the room (drop D24)",
     " and saved | reject('in', lights) | list | count == 0\n",
     "\n"),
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
    ("miss motion that starts while the dim is being sent (drop the dim motion check)",
     "        - alias: \"Dim: motion?\"\n          if: \"{{ sensors | select('is_state', 'on') | list | count > 0 }}\"",
     "        - alias: \"Dim: motion?\"\n          if: \"{{ false }}\""),
    ("take trigger_sensors as given (drop the string normalisation)",
     "sensors: \"{{ [sensors_input] if sensors_input is string else sensors_input | list }}\"",
     "sensors: \"{{ sensors_input }}\""),
    ("restore a memory whose lights are all unavailable (drop the has_value guard)",
     "\n                 and saved | select('has_value') | list | count > 0 }}",
     " }}"),
    ("turn the fallback on without a brightness (a dimmer resumes its dimmed level)",
     "                data:\n                  brightness_pct: 100\n                continue_on_error: true\n    else:",
     "                continue_on_error: true\n    else:"),
]


def pairs_of(anchor: Anchor, replacement: Anchor) -> tuple[tuple[str, str], ...]:
    if isinstance(anchor, tuple) and isinstance(replacement, tuple):
        return tuple(zip(anchor, replacement, strict=True))
    assert isinstance(anchor, str) and isinstance(replacement, str)
    return ((anchor, replacement),)


def mutate(text: str, pairs: tuple[tuple[str, str], ...]) -> str:
    """Replace every anchor at once (through placeholders), so two anchors can trade places."""
    for i, (anchor, _) in enumerate(pairs):
        text = text.replace(anchor, f"\0{i}\0")
    for i, (_, replacement) in enumerate(pairs):
        text = text.replace(f"\0{i}\0", replacement)
    return text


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
            pairs = pairs_of(anchor, replacement)
            counts = [original.count(a) for a, _ in pairs]
            if any(count != 1 for count in counts):
                problems.append(f"ANCHOR   {name}: found {counts} times, expected once each (list drifted)")
                continue
            target.write_text(mutate(original, pairs))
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
