#!/usr/bin/env python3
"""Rewrite the motion-lights automations in the home instance's room files (spec §8 step 3).

For every room in tests/motion_lights/rooms.yaml, in the automation whose `use_blueprint.path` is
motion_detected_lights.yaml:
- `id` and `alias` are set to the room's values when they differ (a rename, D25);
- `trigger_sensors` and `synced_lights` are replaced in place by the room's values (today's entity ids);
- `after_wait_actions` and `wait_actions_before_dim` are removed with everything nested under them;
- `hold_before_dim` and `hold_conditions` are appended.
Every other line, comments included, is kept. The result is read back and must equal the source's inputs
minus the removed ones plus the room's values, or the room is refused.

    uv run python scripts/migrate_motion_rooms.py SRC DST [--rooms FILE] [--only KEY [--only KEY ...]]

reads SRC/<file> for every room, and only when every room succeeds writes DST/<file> and prints a unified
diff per room. It never writes to SRC.
"""

from __future__ import annotations

import argparse
import difflib
import pathlib
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parent.parent
ROOMS = REPO / "tests" / "motion_lights" / "rooms.yaml"
BLUEPRINT_FILE = "motion_detected_lights.yaml"
REMOVED = ("after_wait_actions", "wait_actions_before_dim")
REPLACED = ("trigger_sensors", "synced_lights")
ADDED = ("hold_before_dim", "hold_conditions")
RENAMED = ("id", "alias")


class _IndentedDumper(yaml.SafeDumper):
    """Indent list items under their key, as the room files do."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        return super().increase_indent(flow, False)


class _AnyTagLoader(yaml.SafeLoader):
    """Load HA YAML (with !include, !secret, …) far enough to check the result.

    Still a SafeLoader: only local `!tags` become None; `!!python/…` tags (tag:yaml.org,2002:…) still raise.
    """


_AnyTagLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_content(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _key(line: str) -> str:
    return line.strip().removeprefix("- ").split(":", 1)[0]


def _render(data: dict, indent: int) -> list[str]:
    text = yaml.dump(data, Dumper=_IndentedDumper, sort_keys=False, default_flow_style=False, width=1000)
    return [" " * indent + line + "\n" for line in text.splitlines()]


def render_holds(room: dict, indent: int) -> list[str]:
    return _render({key: room[key] for key in ADDED}, indent)


def _find_automations(node: object) -> list[dict]:
    found: list[dict] = []
    if isinstance(node, dict):
        blueprint = node.get("use_blueprint")
        if isinstance(blueprint, dict) and blueprint.get("path") == BLUEPRINT_FILE:
            found.append(node)
        for value in node.values():
            found += _find_automations(value)
    elif isinstance(node, list):
        for value in node:
            found += _find_automations(value)
    return found


def _rename(lines: list[str], path_index: int, room: dict) -> None:
    """Set `id`/`alias` of the list item that holds the blueprint path, where they differ."""
    item = max((i for i in range(path_index) if lines[i].lstrip().startswith("- ")), default=None)
    if item is None:
        raise ValueError("the automation is not a list item")
    for i in range(item, path_index):
        key = _key(lines[i])
        if key not in RENAMED or key not in room:
            continue
        current = yaml.safe_load(lines[i].strip().removeprefix("- "))[key]
        if current != room[key]:
            prefix = lines[i][: lines[i].index(key)]
            lines[i] = prefix + _render({key: room[key]}, 0)[0]


def _load(text: str) -> object:
    try:
        return yaml.load(text, Loader=_AnyTagLoader)
    except yaml.YAMLError as err:
        raise ValueError(f"not valid YAML: {err}") from err


def migrate(text: str, room: dict) -> str:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"  # the room files may end without a newline
    paths = [i for i, line in enumerate(lines) if line.strip() == f"path: {BLUEPRINT_FILE}"]
    if len(paths) != 1:
        raise ValueError(f"expected one automation using {BLUEPRINT_FILE}, found {len(paths)}")
    sources = _find_automations(_load(text))
    if len(sources) != 1:
        raise ValueError(f"expected one automation using {BLUEPRINT_FILE}, found {len(sources)} when parsed")
    before = sources[0]["use_blueprint"].get("input") or {}
    expected = {k: v for k, v in before.items() if k not in REMOVED} | {k: room[k] for k in REPLACED + ADDED}
    start = next((i for i in range(paths[0] + 1, len(lines)) if lines[i].strip() == "input:"), None)
    if start is None:
        raise ValueError("no `input:` after the blueprint path")
    base = _indent(lines[start])
    end = start + 1
    while end < len(lines) and not (_is_content(lines[end]) and _indent(lines[end]) <= base):
        end += 1
    block = lines[start + 1:end]
    key_indent = min(_indent(line) for line in block if _is_content(line))
    keys = [_key(line) for line in block if _is_content(line) and _indent(line) == key_indent]
    if any(key in ADDED for key in keys):
        raise ValueError("already migrated: hold inputs present")

    kept: list[str] = []
    skipping = False
    for line in block:
        if _is_content(line) and _indent(line) == key_indent:
            key = _key(line)
            skipping = key in REMOVED or key in REPLACED
            if key in REPLACED:
                kept += _render({key: room[key]}, key_indent)
        elif line.strip().startswith("#") and _indent(line) <= key_indent:
            skipping = False  # a comment at the keys' own indent belongs to the next input, not the skipped one
        if not skipping:
            kept.append(line)
    tail: list[str] = []
    while kept and not (_is_content(kept[-1]) or (kept[-1].strip() and _indent(kept[-1]) > base)):
        tail.insert(0, kept.pop())
    head = lines[:start + 1]
    _rename(head, paths[0], room)
    result = "".join(head + kept + render_holds(room, key_indent) + tail + lines[end:])

    try:
        automations = _find_automations(_load(result))
    except ValueError as err:
        raise ValueError(f"the migrated file is {err}") from err
    inputs = (automations[0]["use_blueprint"].get("input") or {}) if len(automations) == 1 else None
    if (
        inputs != expected
        or any(automations[0].get(key) != room[key] for key in RENAMED if key in room)
    ):
        raise ValueError("the migrated file does not read back as intended")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("src", type=pathlib.Path)
    parser.add_argument("dst", type=pathlib.Path)
    parser.add_argument("--rooms", type=pathlib.Path, default=ROOMS)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args(argv)
    rooms: dict[str, dict] = yaml.safe_load(args.rooms.read_text())
    results: list[tuple[dict, str, str]] = []
    failed = False
    for key, room in rooms.items():
        if args.only and key not in args.only:
            continue
        try:
            before = (args.src / room["file"]).read_text()
            results.append((room, before, migrate(before, room)))
        except (OSError, ValueError) as err:
            print(f"FAILED {key}: {err}", file=sys.stderr)
            failed = True
    if failed:
        return 1  # nothing is written unless every room succeeds
    for room, before, after in results:
        target = args.dst / room["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(after)
        shown = before if before.endswith("\n") else before + "\n"  # keep the diff readable
        sys.stdout.writelines(difflib.unified_diff(
            shown.splitlines(keepends=True), after.splitlines(keepends=True), f"a/{room['file']}", f"b/{room['file']}"
        ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
