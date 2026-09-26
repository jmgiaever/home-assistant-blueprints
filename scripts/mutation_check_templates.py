#!/usr/bin/env python3
"""Mutation check for the template blueprints template/*.yaml (daylight-level spec §7, D17).

Each mutation is (file, name, anchor, replacement). The anchor must occur at least once in the file; every
occurrence is replaced. The mutated file is written to a temp copy of the repo and the template tests must go RED.
Only the template tests run (the cabin suite has its own scripts/mutation_check.py).
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TESTS = ["tests/test_20_daylight_level.py", "tests/test_21_period_of_day.py",
         "tests/test_22_daylight_level_lifecycle.py", "tests/test_23_daylight_level_edges.py"]
LEVEL = "template/daylight_level.yaml"
PERIOD = "template/period_of_day.yaml"

MUTATIONS: list[tuple[str, str, str, str]] = [
    (LEVEL, "drop the refraction term",
     "[(h + r) | round(2)]",
     "[h | round(2)]"),
    (LEVEL, "depth band: > -6 instead of >= -6",
     "{{ 'civil' if e >= -6 else",
     "{{ 'civil' if e > -6 else"),
    (LEVEL, "drop the rounding",
     "[(h + r) | round(2)]",
     "[(h + r)]"),
    (LEVEL, "low from tonight's midnight only",
     "'low': [out.elevations[1], out.elevations[2]] | min",
     "'low': out.elevations[2]"),
    (LEVEL, "lat - dec instead of lat + dec for the midnights",
     "(lat + s.dec) | abs - 90",
     "(lat - s.dec) | abs - 90"),
    (LEVEL, "drop polar precedence",
     "{%- if not solar.rises | default(true) -%}",
     "{%- if false -%}"),
    (LEVEL, "UTC date instead of local",
     "{%- set day = now().strftime('%Y-%m-%d') -%}",
     "{%- set day = utcnow().strftime('%Y-%m-%d') -%}"),
    (LEVEL, "drop the date-line shift",
     "{%- set noon0 = noon0 + 86400 if (noon0 | timestamp_custom('%Y-%m-%d')) < day else noon0 - 86400 if "
     "(noon0 | timestamp_custom('%Y-%m-%d')) > day else noon0 -%}",
     ""),
    (LEVEL, "drop the hourly trigger",
     "  - trigger: time_pattern\n    minutes: 0\n",
     ""),
    (LEVEL, "a daily 00:00 trigger instead of the hourly one",
     "  - trigger: time_pattern\n    minutes: 0\n",
     "  - trigger: time\n    at: \"00:00:00\"\n"),
    (LEVEL, "drop the start trigger",
     "  - trigger: homeassistant\n    event: start\n",
     ""),
    (LEVEL, "drop the reload trigger",
     "  - trigger: event\n    event_type: event_template_reloaded\n",
     ""),
    (LEVEL, "drop the zone.home triggers",
     "  - trigger: state\n    entity_id: zone.home\n    attribute: latitude\n"
     "  - trigger: state\n    entity_id: zone.home\n    attribute: longitude\n",
     ""),
    (LEVEL, "sunrise at the centre (0) instead of the almanac horizon",
     "'rises': out.geometric[0] > -0.833",
     "'rises': out.geometric[0] > 0"),
    (LEVEL, "sunset at the centre (0) instead of the almanac horizon",
     "| min <= -0.833}",
     "| min <= 0}"),
    (PERIOD, "swap sunrise and sunset",
     "{{ 'sunrise' if up else 'sunset' }}",
     "{{ 'sunset' if up else 'sunrise' }}"),
    (PERIOD, "drop the availability guard",
     "  availability: >-\n"
     "    {{ state_attr('sun.sun', 'elevation') is number and state_attr('sun.sun', 'rising') is boolean }}\n",
     ""),
    (PERIOD, "day above 0 instead of the almanac -0.44",
     "'day' if e > -0.44 else",
     "'day' if e > 0 else"),
]


def run_tests(repo_copy: pathlib.Path) -> int | None:
    """Exit code of the template tests on the mutated copy, or None when they did not finish within 10 minutes."""
    try:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600,
        ).returncode
    except subprocess.TimeoutExpired:
        return None


def main() -> int:
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        for file, name, anchor, replacement in MUTATIONS:
            original = (REPO / file).read_text()
            if anchor not in original:
                problems.append(f"ANCHOR   {name}: not found in {file} (list drifted)")
                continue
            target = copy / file
            target.write_text(original.replace(anchor, replacement))
            rc = run_tests(copy)
            target.write_text(original)
            status = "TIMEOUT" if rc is None else ("killed" if rc != 0 else "SURVIVED")
            print(f"{status:9s} {file}: {name}")
            if rc is None or rc == 0:
                problems.append(f"{'TIMEOUT  ' if rc is None else 'SURVIVED '}{file}: {name}")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(MUTATIONS)} template mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
