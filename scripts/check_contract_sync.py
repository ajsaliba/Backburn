"""Check that web/src/contract.ts mirrors src/contract.py.

Run: uv run python scripts/check_contract_sync.py   (exit code 1 on mismatch)
Also used by the PostToolUse hook and tests/test_contract.py.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import contract as C  # noqa: E402


def ts_number(text: str, name: str) -> float | None:
    """Value of `export const NAME = <number>;` in the TS file."""
    match = re.search(rf"export const {name}\s*=\s*([0-9.]+)\s*;", text)
    return float(match.group(1)) if match else None


def ts_list(text: str, name: str) -> list[str] | None:
    """Items of `export const NAME = [ ... ]` (strings or numbers) in the TS file."""
    match = re.search(rf"export const {name}\s*=\s*\[(.*?)\]", text, re.S)
    if not match:
        return None
    return [item.strip().strip('"') for item in match.group(1).split(",") if item.strip()]


def compare() -> list[str]:
    """Return a list of human-readable mismatches (empty = in sync)."""
    text = (ROOT / "web" / "src" / "contract.ts").read_text(encoding="utf-8")
    problems: list[str] = []
    numbers = {
        "CONTRACT_VERSION": C.CONTRACT_VERSION, "CELL_SIZE_M": C.CELL_SIZE_M, "MAP_CELLS": C.MAP_CELLS,
        "SECTOR_CELLS": C.SECTOR_CELLS, "SECTORS_PER_SIDE": C.SECTORS_PER_SIDE, "N_SECTORS": C.N_SECTORS,
        "PHYSICS_STEP_MIN": C.PHYSICS_STEP_MIN, "DECISION_EVERY_MIN": C.DECISION_EVERY_MIN,
        "EPISODE_MAX_DECISIONS": C.EPISODE_MAX_DECISIONS,
    }  # fmt: skip
    for name, py_value in numbers.items():
        ts_value = ts_number(text, name)
        if ts_value is None or ts_value != float(py_value):
            problems.append(f"{name}: python={py_value} ts={ts_value}")
    lists = {
        "CELL_STATES": C.CELL_STATE_NAMES,
        "CHANNELS": [c.name for c in C.Channel],
        "MOISTURE_SCENARIOS": C.MOISTURE_SCENARIOS,
        "UNIT_TYPES": C.UNIT_TYPE_NAMES,
        "HELI_MODES": [m.name for m in C.HeliMode],
        "CREW_MODES": [m.name for m in C.CrewMode],
        "DRONE_MODES": [m.name for m in C.DroneMode],
        "UNIT_STATUSES": C.UNIT_STATUS_NAMES,
        "ACTION_NVEC_V1": [str(n) for n in C.ACTION_NVEC_V1],
        "EVENT_TYPES": C.EVENT_TYPES,
    }
    for name, py_list in lists.items():
        ts_items = ts_list(text, name)
        if ts_items != list(py_list):
            problems.append(f"{name}: python={py_list} ts={ts_items}")
    return problems


def main() -> None:
    problems = compare()
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    print(f"contract.py and contract.ts are in sync (v{C.CONTRACT_VERSION})")


if __name__ == "__main__":
    main()
