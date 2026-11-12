"""Stop / SubagentStop hook: Claude may not finish its turn while the working tree breaks the architecture (D169).

When Claude (or a subagent) is about to stop and Python code, the component registry or the architecture lock has
uncommitted changes, this runs `scripts/check_architecture.py` (dependency rule + lock: interfaces, communication
between components, private imports, registry). If it fails, the stop is blocked once with the problems as the reason,
so Claude goes back and makes the change fit the architecture. It never edits anything itself.

Loop guard: when the stop was already blocked once (`stop_hook_active`), the second stop goes through, so Claude can
tell the human what it could not fit (it must say so: the human then decides, possibly with /architecture-change).
Nothing changed → no check (costs nothing). `uv` missing → a warning, never a silent pass.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WATCHED = ("docs/system/components.yaml", "docs/system/architecture.lock.json")


def changed_files() -> list[str]:
    """Uncommitted paths (staged, unstaged or untracked) as git reports them."""
    out = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, capture_output=True, text=True
    ).stdout
    return [line[3:].split(" -> ")[-1].strip('"') for line in out.splitlines() if len(line) > 3]


def relevant(paths: list[str]) -> bool:
    """True if a change can affect the architecture: Python under src/ or scripts/, the registry or the lock."""
    return any((p.endswith(".py") and p.startswith(("src/", "scripts/"))) or p in WATCHED for p in paths)


def verdict(problems_text: str | None, already_blocked: bool) -> dict | None:
    """The hook's answer: block with the problems, or None to let Claude stop."""
    if not problems_text or already_blocked:
        return None
    return {
        "decision": "block",
        "reason": (
            "The working tree breaks the system architecture (D169), so you cannot finish yet:\n"
            + problems_text[:3000]
            + "\nMake the change fit the existing components, interfaces and communication (/architecture-guard): "
            "keep new helpers private (_name) inside the owning component and use only the interfaces other "
            "components already offer. Do NOT edit docs/system/components.yaml or the lock to make the check pass. "
            "If it truly cannot fit, stop and tell the human why; changing the architecture is their decision "
            "(/architecture-change)."
        ),
    }


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        data = {}
    if data.get("stop_hook_active") or not relevant(changed_files()):
        sys.exit(0)
    if shutil.which("uv") is None:
        print("architecture_gate: `uv` not on PATH - the architecture check was NOT run.", file=sys.stderr)
        sys.exit(0)
    done = subprocess.run(
        ["uv", "run", "--quiet", "python", "scripts/check_architecture.py"],
        cwd=ROOT, capture_output=True, text=True, timeout=110,
    )  # fmt: skip
    answer = verdict(done.stdout.strip() if done.returncode != 0 else None, already_blocked=False)
    if answer:
        print(json.dumps(answer))
    sys.exit(0)


if __name__ == "__main__":
    main()
