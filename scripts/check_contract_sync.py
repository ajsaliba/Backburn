"""Check that web/src/contract.ts mirrors src/contract.py.

Since contract v2 (2026-10-22, SIM-V2 Phase 2) the web viewer is frozen at v1: contract.ts must keep mirroring the
v1 values, so the v1 numbers that v2 changed are compared against their frozen v1 values (V1_FROZEN below) and
everything v2 kept unchanged is still compared against src/contract.py. Since v3 (D221, reward terms only) the
version number itself is mirrored: contract.ts CONTRACT_VERSION = src/contract.py CONTRACT_VERSION.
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

# The frozen web viewer reads contract v1 episodes: these are the v1 values that contract v2 changed.
V1_FROZEN = {
    "MAP_CELLS": C.WINDOW_CELLS_V1,
    "SECTOR_CELLS": C.sector_cells(C.WINDOW_CELLS_V1),
}
V1_EVENT_TYPES = [
    e for e in C.EVENT_TYPES if e not in ("escape", "extinguish")
]  # both new in v2 (D135: extinguish)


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
        **V1_FROZEN, "CONTRACT_VERSION": C.CONTRACT_VERSION, "CELL_SIZE_M": C.CELL_SIZE_M,
        "SECTORS_PER_SIDE": C.SECTORS_PER_SIDE, "N_SECTORS": C.N_SECTORS,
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
        "UNIT_TYPES": C.UNIT_TYPE_NAMES_V1,  # v2 has four types (D100); the viewer stays at v1
        "HELI_MODES": [m.name for m in C.HeliMode],
        "CREW_MODES": [m.name for m in C.CrewMode],
        "DRONE_MODES": [m.name for m in C.DroneMode],
        "UNIT_STATUSES": C.UNIT_STATUS_NAMES_V1,  # v2 appends WAITING, REFUELING, CAUGHT (4e); the viewer stays at v1
        "ACTION_NVEC_V1": [str(n) for n in C.ACTION_NVEC_V1],
        "EVENT_TYPES": V1_EVENT_TYPES,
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
    print(f"contract.py and contract.ts (both v{C.CONTRACT_VERSION}; the viewer keeps the v1 window values) agree on every shared value")


if __name__ == "__main__":
    main()
