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

Step 6 (D173) adds the checks that need the whole episode, not one frame:
- header: `map` has k_rot90 0–3 and a boolean flip, `window_cells` = the map's rows; start_hour in [0, 24);
  `--true-north` also requires k_rot90 0 and no flip (the demo episodes, D171)
- every frame's `metrics` has exactly EPISODE_METRIC_KEYS (incl. flame_length_max_m, D172)
- unit paths are continuous: a unit's `path` starts where the unit was in the previous frame
- fire diffs: a cell at most once per frame, never NONFUEL, and only the state changes the simulator can make
  (UNBURNED → BURNING / WET / FIREBREAK, WET → BURNING / UNBURNED / FIREBREAK, BURNING → BURNED; BURNED and
  FIREBREAK are final), replayed from the static map
- water and tools ↔ cell changes: every cell that turns WET has a `drop` or `spray` event that minute on it or a
  neighbour (a bucket covers up to 5 cells around its landing point); FIREBREAK cells and `firebreak` events match one
  for one; an `extinguish` event's cell turns BURNED that minute. (A drop need not change a cell: water on a burning
  cell adds up until it puts the cell out.)
- ending matches the replayed state: fire_out = nothing burning; escaped = a burning border cell and an `escape`
  event in the last frame; time_limit = the last frame is at the header's max_min

Usage:
    uv run python scripts/check_episode.py                  # the last run in web/public/data/runs/index.json
    uv run python scripts/check_episode.py --run-id <id>
    uv run python scripts/check_episode.py --all --true-north   # every committed demo episode (CI)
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

# Every frame's `metrics` (format v2; + flame_length_max_m: v2 amendment 2026-11-11, D172, no version bump).
EPISODE_METRIC_KEYS = ["burned_ha", "value_lost", "water_used_L", "flight_min", "hour", "flame_length_max_m"]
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


# State changes the simulator can make between two frames (src/fire/spread.py: spread, burn-out, apply_water drying,
# make_firebreak). BURNED, FIREBREAK and NONFUEL never change again; nothing becomes NONFUEL.
ALLOWED_CHANGES = {
    "UNBURNED": {"BURNING", "WET", "FIREBREAK"},
    "WET": {"BURNING", "UNBURNED", "FIREBREAK"},
    "BURNING": {"BURNED"},
}


def check_episode(episode: dict, rows: int, cols: int, true_north: bool = False) -> list[str]:
    """Problems in the episode file, given the size of its map (true_north: also require no rotation / mirror)."""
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
    problems += _check_header(header, rows, true_north)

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
    if problems:  # the replay checks below assume well-formed frames
        return problems
    state: dict[int, str] = {}
    problems += _check_replay(frames, rows, cols, state)
    problems += _check_ending(ending, frames, header, state, rows, cols)
    return problems


def _check_header(header: dict, rows: int, true_north: bool) -> list[str]:
    """The header's map orientation and window size, and the start hour."""
    problems = []
    m = header.get("map")
    if not isinstance(m, dict) or m.get("k_rot90") not in (0, 1, 2, 3) or not isinstance(m.get("flip"), bool):
        return [f"header map {m!r}: needs k_rot90 in 0–3 and a boolean flip"]
    if m.get("window_cells") not in (None, rows):
        problems.append(f"header window_cells {m['window_cells']}, map file has {rows} rows")
    if true_north and (m["k_rot90"] or m["flip"]):
        problems.append(f"not true north: k_rot90 {m['k_rot90']}, flip {m['flip']} (demo episodes: D171)")
    hour = header.get("start_hour")
    if hour is not None and not (isinstance(hour, (int, float)) and 0 <= hour < 24):
        problems.append(f"start_hour {hour!r} is not in [0, 24)")
    return problems


def _cell_of(x: float, y: float, rows: int, cols: int) -> tuple[int, int]:
    """(row, col) of a point in metres, clamped to the map (cell 30 m)."""
    return int(min(max(y // 30.0, 0), rows - 1)), int(min(max(x // 30.0, 0), cols - 1))


def _check_replay(frames: list[dict], rows: int, cols: int, state: dict) -> list[str]:
    """Replay the fire diffs from the static map (`state`: cell → state, filled in place) and check metrics, path
    continuity, the allowed state changes and the water / firebreak / extinguish events against the cells."""
    problems, last_xy = [], {}
    for frame in frames:
        where = f"frame t={frame['t']}"
        if sorted(frame["metrics"]) != sorted(EPISODE_METRIC_KEYS):
            problems.append(f"{where}: metrics {sorted(frame['metrics'])}, expected {sorted(EPISODE_METRIC_KEYS)}")
        for unit in frame["units"]:
            before = last_xy.get(unit["id"])
            start = unit["path"][0]
            if before and (abs(start[0] - before[0]) > 0.051 or abs(start[1] - before[1]) > 0.051):
                problems.append(f"{where}: {unit['id']} path starts at {start[:2]}, it was at {list(before)}")
            last_xy[unit["id"]] = (unit["x"], unit["y"])
        problems += _check_cells(frame, where, rows, cols, state)
    return problems


def _check_cells(frame: dict, where: str, rows: int, cols: int, state: dict) -> list[str]:
    """One frame's fire diffs: allowed changes, and every WET / FIREBREAK / extinguished cell explained by an event."""
    problems, seen = [], set()
    wet_new, breaks, burned = set(), set(), set()
    for cell, new in frame["fire"]:
        old = state.get(cell, "UNBURNED")  # cells never listed are as in the static map (UNBURNED or NONFUEL)
        if cell in seen:
            problems.append(f"{where}: cell {cell} listed twice")
        seen.add(cell)
        if new not in ALLOWED_CHANGES.get(old, set()):
            problems.append(f"{where}: cell {cell} {old} → {new} is not a change the simulator makes")
        state[cell] = new
        rc = divmod(cell, cols)
        if new == "WET":
            wet_new.add(rc)
        elif new == "FIREBREAK":
            breaks.add(rc)
        elif new == "BURNED":
            burned.add(cell)
    water, tools = set(), set()
    for event in frame["events"]:
        if event["type"] in ("drop", "spray", "firebreak"):
            r, c = _cell_of(event["x"], event["y"], rows, cols)
            if event["type"] == "firebreak":
                tools.add((r, c))
            else:
                water |= {(r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
        elif event["type"] == "extinguish" and event.get("cell") not in burned:
            problems.append(f"{where}: extinguish event on cell {event.get('cell')}, which does not turn BURNED")
    for r, c in sorted(wet_new - water):
        problems.append(f"{where}: cell {r * cols + c} turned WET with no drop or spray on it")
    if breaks != tools:
        problems.append(
            f"{where}: FIREBREAK cells {sorted(breaks)} and firebreak events {sorted(tools)} differ (row, col)"
        )
    return problems


def _check_ending(ending: dict, frames: list[dict], header: dict, state: dict, rows: int, cols: int) -> list[str]:
    """The ending reason agrees with the replayed fire and the last frame."""
    burning = [cell for cell, s in state.items() if s == "BURNING"]
    reason, t = ending["reason"], frames[-1]["t"]
    if reason == "fire_out" and burning:
        return [f"ending fire_out, but {len(burning)} cells still burn"]
    if reason == "escaped":
        border = [cell for cell in burning if cell // cols in (0, rows - 1) or cell % cols in (0, cols - 1)]
        if not border or not any(e["type"] == "escape" for e in frames[-1]["events"]):
            return [f"ending escaped, but {len(border)} burning border cells and no escape event in the last frame"]
    if reason == "time_limit" and header.get("max_min") is not None and t != header["max_min"]:
        return [f"ending time_limit at t={t}, the limit is {header['max_min']} min"]
    return []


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
    parser.add_argument("--all", action="store_true", help="check every episode in the index (CI)")
    parser.add_argument(
        "--true-north", action="store_true", help="also require no map rotation / mirror (the demo episodes, D171)"
    )
    args = parser.parse_args()

    index = json.loads((DATA / "runs" / "index.json").read_text(encoding="utf-8"))
    if args.all:
        entries = index
    else:
        entries = [next(e for e in index if e["id"] == args.run_id) if args.run_id else index[-1]]
    failed = sum(not check_one(entry, args.true_north) for entry in entries)
    if failed:
        print(f"{failed} of {len(entries)} episode files are wrong")
        sys.exit(1)


def check_one(entry: dict, true_north: bool) -> bool:
    """Check one index entry (episode + its map file); print the problems or one summary line."""
    with gzip.open(DATA / "runs" / f"{entry['id']}.json.gz", "rt", encoding="utf-8") as fh:
        episode = json.load(fh)
    map_file = json.loads((DATA / "maps" / f"{entry['map']}.json").read_text(encoding="utf-8"))
    rows, cols = map_file["size"]
    problems = check_map(map_file) + check_episode(episode, rows, cols, true_north)
    for line in problems[:MAX_PROBLEMS]:
        print(f"::error::{entry['id']}: {line}")
    if len(problems) > MAX_PROBLEMS:
        print(f"... and {len(problems) - MAX_PROBLEMS} more")
    if not problems:
        print(
            f"{entry['id']}: contract v{episode['contract_version']}, {len(episode['frames'])} frames, "
            f"map {rows}x{cols} cells, ending {episode['ending']['reason']}: matches the episode format (§10.2)"
        )
    return not problems


if __name__ == "__main__":
    main()
