"""Check that a recorded episode file matches the contract's episode format v2 (phase4_design.md §4, PROJECT.md §10.2).

Used by .github/workflows/integration.yml right after `scripts/make_sample_episode.py`: since contract v2 the web
viewer is frozen at v1 (SIMV2_BRIEF S14), so a fresh episode can no longer be checked by playing it in the browser.
This script checks the file itself, against the key lists in `src/contract.py`:

- format_version is EPISODE_FORMAT_VERSION and contract_version the simulator's CONTRACT_VERSION; top-level, header
  and frame keys are the contract's lists (`decision` only on decision minutes, with one entry per unit)
- frames: at least one, `t` strictly increasing
- units (format v2): every key of EPISODE_UNIT_KEYS; status from the header's `statuses`; `path` = the [x, y] points
  moved along this minute, ending at the unit's x / y; an engine's `crew` is null or {x, y, on_foot, path} ending at x / y
- ending: reason is one of EPISODE_ENDING_REASONS, at the last frame's minute
- fire diffs: cell index inside the map (rows × cols of its map file), state is a contract cell state
- units: id / type / status present, x / y finite numbers in meters (a parked helicopter may be outside the
  window: the helibase is often kilometres away)
- events: type is one of the contract's EVENT_TYPES
- the map file the episode points to exists and every layer has rows × cols values

Usage:
    uv run python scripts/check_episode.py                  # the last run in web/public/data/runs/index.json
    uv run python scripts/check_episode.py --run-id <id>
Exit code 1 and one line per problem when the file is wrong.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.contract import (  # noqa: E402
    CELL_STATE_NAMES,
    CONTRACT_VERSION,
    EPISODE_ENDING_REASONS,
    EPISODE_FORMAT_VERSION,
    EPISODE_FRAME_KEYS,
    EPISODE_FRAME_OPTIONAL_KEYS,
    EPISODE_HEADER_KEYS,
    EPISODE_TOP_KEYS,
    EPISODE_UNIT_KEYS,
    EVENT_TYPES,
)

DATA = ROOT / "web" / "public" / "data"
MAX_PROBLEMS = 20  # stop listing after this many: one broken field usually repeats in every frame


def check_map(map_file: dict) -> list[str]:
    """Problems in the map file: every layer must have rows × cols values; optional roads (D93) well formed."""
    rows, cols = map_file["size"]
    problems = [
        f"map layer {name!r} has {len(values)} values, expected {rows * cols}"
        for name, values in map_file["layers"].items()
        if len(values) != rows * cols
    ]
    for k, road in enumerate(map_file.get("roads", [])):
        if road.get("c") not in (1, 2, 3, 4) or len(road.get("p", [])) < 4 or len(road["p"]) % 2:
            problems.append(f"road {k}: class {road.get('c')!r} with {len(road.get('p', []))} coordinates")
    return problems


def check_episode(episode: dict, rows: int, cols: int) -> list[str]:
    """Problems in the episode file, given the size of its map."""
    problems = []
    if sorted(episode) != sorted(EPISODE_TOP_KEYS):
        problems.append(f"top-level keys {sorted(episode)}, expected {sorted(EPISODE_TOP_KEYS)}")
    if episode.get("contract_version") != CONTRACT_VERSION:
        problems.append(
            f"contract_version {episode.get('contract_version')}, simulator is v{CONTRACT_VERSION}"
        )
    if episode.get("format_version") != EPISODE_FORMAT_VERSION:
        problems.append(f"format_version {episode.get('format_version')}, expected {EPISODE_FORMAT_VERSION}")
    header = episode.get("header", {})
    missing = [k for k in EPISODE_HEADER_KEYS if k not in header]
    if missing:
        problems.append(f"header misses {missing}")
    statuses = set(header.get("statuses") or [])
    every = int(header.get("decision_every_min") or 5)

    frames = episode.get("frames", [])
    if not frames:
        problems.append("no frames")
    last_t = None
    for frame in frames:
        t = frame.get("t")
        where = f"frame t={t}"
        extra = sorted(set(frame) - set(EPISODE_FRAME_KEYS) - set(EPISODE_FRAME_OPTIONAL_KEYS))
        if extra or any(k not in frame for k in EPISODE_FRAME_KEYS):
            problems.append(
                f"{where}: keys {sorted(frame)}, expected {sorted(EPISODE_FRAME_KEYS)} (+ decision)"
            )
            continue
        if "decision" in frame:
            if t % every:
                problems.append(
                    f"{where}: decision on a minute that is not a decision minute (every {every})"
                )
            if len(frame["decision"].get("units", [])) != len(frame["units"]):
                problems.append(
                    f"{where}: decision lists {len(frame['decision'].get('units', []))} units, frame has {len(frame['units'])}"
                )
        if last_t is not None and t <= last_t:
            problems.append(f"{where}: t does not increase (previous {last_t})")
        last_t = t
        for cell, state in frame["fire"]:
            if not 0 <= cell < rows * cols:
                problems.append(f"{where}: fire cell {cell} outside the {rows}x{cols} map")
            if state not in CELL_STATE_NAMES:
                problems.append(f"{where}: unknown cell state {state!r}")
        for unit in frame["units"]:
            missing = [k for k in EPISODE_UNIT_KEYS if k not in unit]
            if missing:
                problems.append(f"{where}: unit {unit.get('id')} misses {missing}")
            elif not all(isinstance(unit[k], (int, float)) and math.isfinite(unit[k]) for k in ("x", "y")):
                problems.append(
                    f"{where}: {unit['id']} position ({unit['x']}, {unit['y']}) is not a finite number"
                )
            else:
                problems += _check_unit(unit, where, statuses)
        for event in frame["events"]:
            if event.get("type") not in EVENT_TYPES:
                problems.append(f"{where}: unknown event type {event.get('type')!r}")
    ending = episode.get("ending")
    if not isinstance(ending, dict) or ending.get("reason") not in EPISODE_ENDING_REASONS:
        problems.append(f"ending {ending!r}: reason must be one of {EPISODE_ENDING_REASONS}")
    elif frames and ending.get("t") != frames[-1].get("t"):
        problems.append(f"ending at t={ending.get('t')}, last frame is t={frames[-1].get('t')}")
    return problems


def _ends_at(path: object, x: float, y: float) -> bool:
    """A recorded path: a non-empty list of [x, y] points whose last point is (x, y)."""
    ok = isinstance(path, list) and path and all(isinstance(q, list) and len(q) >= 2 for q in path)
    return bool(ok) and abs(path[-1][0] - x) < 0.051 and abs(path[-1][1] - y) < 0.051


def _check_unit(unit: dict, where: str, statuses: set[str]) -> list[str]:
    """Format v2 unit checks: known status, path ending at the unit, the engine crew's own path."""
    problems = []
    if statuses and unit["status"] not in statuses:
        problems.append(f"{where}: {unit['id']} status {unit['status']!r} is not in the header's statuses")
    if not _ends_at(unit["path"], unit["x"], unit["y"]):
        problems.append(f"{where}: {unit['id']} path does not end at its position ({unit['x']}, {unit['y']})")
    crew = unit.get("crew")
    if crew is not None and not (
        isinstance(crew, dict)
        and "on_foot" in crew
        and _ends_at(crew.get("path"), crew.get("x", 0), crew.get("y", 0))
    ):
        problems.append(f"{where}: {unit['id']} crew must be null or {{x, y, on_foot, path}} ending at x, y")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--run-id", help="episode id in web/public/data/runs/index.json (default: the last one)"
    )
    args = parser.parse_args()

    index = json.loads((DATA / "runs" / "index.json").read_text(encoding="utf-8"))
    entry = next(e for e in index if e["id"] == args.run_id) if args.run_id else index[-1]
    with gzip.open(DATA / "runs" / f"{entry['id']}.json.gz", "rt", encoding="utf-8") as fh:
        episode = json.load(fh)
    map_file = json.loads((DATA / "maps" / f"{entry['map']}.json").read_text(encoding="utf-8"))

    rows, cols = map_file["size"]
    problems = check_map(map_file) + check_episode(episode, rows, cols)
    for line in problems[:MAX_PROBLEMS]:
        print(f"::error::{entry['id']}: {line}")
    if len(problems) > MAX_PROBLEMS:
        print(f"... and {len(problems) - MAX_PROBLEMS} more")
    if problems:
        sys.exit(1)
    print(
        f"{entry['id']}: contract v{episode['contract_version']}, {len(episode['frames'])} frames, "
        f"map {rows}x{cols} cells: matches the episode format (PROJECT.md §10.2)"
    )


if __name__ == "__main__":
    main()
