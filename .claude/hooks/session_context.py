"""SessionStart hook: print a compact project status for Claude's context.

Keeps the session cheap: instead of Claude reading PROJECT.md to figure out
"where are we", this prints ~8 lines (branch, contract version, roadmap week,
uncommitted files). Stdlib only, so it runs even before `uv sync`.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Roadmap from PROJECT.md §13 (week number, first day, last day, Person A goal, Person B goal).
ROADMAP = [
    (0, "2026-10-12", "2026-10-13", "freeze spec, repo setup", "mock env + sample episode"),
    (1, "2026-10-14", "2026-10-18", "map pipeline, fire engine v0, debug view", "viewer terrain+trees, baselines 1-3"),
    (2, "2026-10-19", "2026-10-25", "Rothermel+moisture, heli/crew scripts, env API, FREEZE sim + test set", "abstract MDP + value iteration, baselines 4-5"),
    (3, "2026-10-26", "2026-11-01", "PPO heli-only, threat map, night, heli fuel", "Q-learning vs DP, eval harness, FastAPI"),
    (4, "2026-11-02", "2026-11-08", "PPO + crews, 2 fires, BC warm start, spotting+wind shift", "live mode, side-by-side, baseline 6"),
    (5, "2026-11-09", "2026-11-15", "drones + POMDP, variable fleet, 3 fires", "ablations, fleet picker"),
    (6, "2026-11-16", "2026-11-22", "final training runs", "final eval + demo build"),
    (7, "2026-11-23", "2026-11-29", "debug / report / rehearse", "same"),
]


def git(*args: str) -> str:
    """Run a git command in the repo and return stdout ('' on failure)."""
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except Exception:
        return ""


def contract_version() -> str:
    """Read CONTRACT_VERSION from src/contract.py without importing it."""
    path = ROOT / "src" / "contract.py"
    if not path.exists():
        return "?"
    match = re.search(r"^CONTRACT_VERSION\s*=\s*(\d+)", path.read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else "?"


def roadmap_line(today: dt.date) -> str:
    """Return the roadmap week that contains today."""
    for week, start, end, a, b in ROADMAP:
        if dt.date.fromisoformat(start) <= today <= dt.date.fromisoformat(end):
            return f"W{week} ({start}..{end}) A: {a} | B: {b}"
    return "outside the roadmap window"


def main() -> None:
    today = dt.date.today()
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "?"
    dirty = [line for line in git("status", "--porcelain").splitlines() if line]
    frozen = (ROOT / "configs" / "test_set.yaml").exists()
    print("[wildfire-rl session context]")
    print(f"date {today} · branch {branch} · uncommitted files {len(dirty)}")
    print(f"contract v{contract_version()} (FROZEN; change only via the contract-change skill)")
    print(f"roadmap {roadmap_line(today)}")
    print(f"test/val sets frozen: {'yes (configs/test_set.yaml, val_set.yaml, tag test-set-v1) - never edit' if frozen else 'NOT YET'}")
    print("skills: /session-ritual /env-dev /fire-physics /map-tiles /viewer-dev /experiment-run /contract-change /feature-branch /sanity-check /realism-audit")
    status = ROOT / "docs" / "log" / "STATUS.md"
    if status.exists():
        # The first "**Brief:**" mention in STATUS.md says which brief is open, so a new session starts from it.
        match = re.search(r"\*\*Brief:\*\*\s*([^·\n]+)", status.read_text(encoding="utf-8"))
        if match:
            print(f"open brief: {match.group(1).strip()} (details: docs/log/STATUS.md)")


if __name__ == "__main__":
    main()
