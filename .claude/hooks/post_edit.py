"""PostToolUse hook: lint edited Python files and check the contract stays in sync.

- *.py under src/ or tests/: `ruff check --fix` + `ruff format`. Only problems
  are reported back to Claude (exit code 2 => stderr goes to Claude), so a
  clean edit costs zero tokens.
- contract.py / contract.ts: run scripts/check_contract_sync.py and report
  any mismatch between the Python and TypeScript mirrors.
- *.py under src/ or scripts/: check the component that owns the file against the architecture (D169:
  dependency rule, public interface, communication with other components, private imports), so a change that
  drifts from the architecture is reported the moment it is written. components.yaml / the lock: the whole system.
If uv is not on PATH it prints a one-line warning (non-blocking) instead of skipping silently,
so nobody believes lint/contract checks ran when they did not.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a command in the repo root, capturing output."""
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    file_path = (data.get("tool_input") or {}).get("file_path", "")
    if not file_path:
        sys.exit(0)
    if shutil.which("uv") is None:
        warning = "post_edit hook: `uv` not on PATH - ruff and the contract-sync check were NOT run."
        print(
            json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": warning}})
        )
        sys.exit(0)
    path = Path(file_path)
    try:
        rel = path.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        sys.exit(0)

    problems: list[str] = []
    if rel.endswith(".py") and rel.startswith(("src/", "tests/", "scripts/")):
        run(["uv", "run", "--quiet", "ruff", "format", rel])
        check = run(["uv", "run", "--quiet", "ruff", "check", "--fix", "--quiet", rel])
        if check.returncode != 0:
            problems.append(f"ruff found issues in {rel}:\n{check.stdout.strip()[:1500]}")

    if rel in ("src/contract.py", "web/src/contract.ts"):
        sync = run(["uv", "run", "--quiet", "python", "scripts/check_contract_sync.py"])
        if sync.returncode != 0:
            problems.append("contract.py and contract.ts are out of sync:\n" + sync.stdout.strip()[:1500])

    if rel.endswith(".py") and rel.startswith(("src/", "scripts/")) and (ROOT / rel).exists():
        arch = run(["uv", "run", "--quiet", "python", "scripts/check_architecture.py", "--file", rel])
        if arch.returncode != 0:
            problems.append(
                "This edit does not fit the system architecture (D169):\n"
                + arch.stdout.strip()[:2500]
                + "\nRework the change to fit (/architecture-guard). Do NOT edit components.yaml or the lock to make "
                "this pass; ask the human if the architecture itself seems wrong (/architecture-change)."
            )
    if rel in ("docs/system/components.yaml", "docs/system/architecture.lock.json"):
        arch = run(["uv", "run", "--quiet", "python", "scripts/check_architecture.py"])
        if arch.returncode != 0:
            problems.append("The architecture check fails (D169):\n" + arch.stdout.strip()[:2500])

    if problems:
        print("\n\n".join(problems), file=sys.stderr)
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
