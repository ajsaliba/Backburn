"""SessionStart hook: print a compact project status for Claude's context.

Keeps the session cheap: instead of Claude reading PROJECT.md to figure out
"where are we", this prints ~7 lines (branch, contract version, frozen sets,
uncommitted files). Stdlib only, so it runs even before `uv sync`.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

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


def main() -> None:
    today = dt.date.today()
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "?"
    dirty = [line for line in git("status", "--porcelain").splitlines() if line]
    frozen = (ROOT / "configs" / "test_set.yaml").exists()
    print("[backburn session context]")
    print(f"date {today} · branch {branch} · uncommitted files {len(dirty)}")
    print(f"contract v{contract_version()} (FROZEN; change only via the contract-change skill)")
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
