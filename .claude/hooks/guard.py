"""PreToolUse hook: protect tokens, the frozen test set and the contract.

Reads the hook JSON from stdin and answers with a JSON decision on stdout.
1. Deny reading big/binary/generated files (rasters, .npz, episode .json.gz,
   checkpoints, node_modules) - they waste context. Suggest the inspect script.
2. Deny any edit of the frozen evaluation sets configs/test_set.yaml and configs/val_set.yaml
   (frozen 2026-10-14, git tag test-set-v1; PROJECT.md §7).
3. Ask the human before editing the contract files (src/contract.py,
   web/src/contract.ts) - contract v2 is frozen (PROJECT.md §5, §10, §16).
4. Ask the human before changing the architecture (D169): editing docs/system/components.yaml or
   docs/system/architecture.lock.json, rewriting the lock (`check_architecture.py --write-lock`), or applying the
   PR label `architecture-change` that approves such a change. Code must fit the architecture (/architecture-guard);
   the architecture changes only by a team decision (/architecture-change).
Stdlib only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

HEAVY_PATTERNS = [
    r"(^|/)data/raw/",
    r"\.npz$",
    r"\.npy$",
    r"\.tif{1,2}$",
    r"\.json\.gz$",
    r"(^|/)node_modules/",
    r"(^|/)web/dist/",
    r"(^|/)experiments/.+/(checkpoints|tb)/",
    r"events\.out\.tfevents",
    r"\.zip$",
    r"\.pt$",
    r"(^|/)web/public/data/.+\.json$",
]
CONTRACT_FILES = ("src/contract.py", "web/src/contract.ts")
ARCHITECTURE_FILES = ("docs/system/components.yaml", "docs/system/architecture.lock.json")
ARCHITECTURE_MSG = (
    "The system architecture is LOCKED (D169: docs/system/components.yaml + architecture.lock.json). If you are about "
    "to change it to make a check pass or to fit a solution, STOP: fit the change into the existing components and "
    "interfaces instead (/architecture-guard). A real architecture change is a team decision: /architecture-change "
    "(PROJECT.md §16 row, `check_architecture.py --write-lock --decision Dnnn`, PR label architecture-change "
    "applied by a human). Approve only if the team agreed."
)
FROZEN_SETS = (
    "configs/test_set.yaml",
    "configs/val_set.yaml",
    "configs/test_v2_set.yaml",  # D218 (Phase 5 average-days sets)
    "configs/val_v2_set.yaml",
)
FROZEN_MSG = (
    "The test and validation sets are FROZEN (configs/test_set.yaml, configs/val_set.yaml, tag test-set-v1; "
    "configs/test_v2_set.yaml, configs/val_v2_set.yaml, D218; "
    "PROJECT.md §7, CLAUDE.md rule 2). Never edit them; make a new versioned set if the team decides so."
)
INSPECT_HINT = (
    "This file is large/binary and would waste context. Summarize it instead: "
    "`uv run python scripts/inspect_artifact.py <path>` prints shapes, keys and stats."
)


def rel(path_str: str) -> str:
    """Return a forward-slash path relative to the repo root when possible."""
    path = Path(path_str)
    try:
        path = path.resolve().relative_to(ROOT)
    except (ValueError, OSError):
        pass
    return str(path).replace("\\", "/")


def decide(decision: str, reason: str) -> None:
    """Print a PreToolUse decision and exit."""
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input", {}) or {}
    path = rel(tool_input.get("file_path", "") or tool_input.get("notebook_path", ""))

    if tool == "Read" and path and any(re.search(p, path) for p in HEAVY_PATTERNS):
        decide("deny", INSPECT_HINT)

    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit") and path:
        if path in FROZEN_SETS and (ROOT / path).exists():
            decide("deny", FROZEN_MSG)
        if path in CONTRACT_FILES and (ROOT / path).exists():  # first creation is not a change
            decide(
                "ask",
                "Contract v2 is FROZEN (web contract.ts stays at v1). Editing it needs: contract.py, "
                "CONTRACT_VERSION + 1, and a PROJECT.md §16 decision-log row. See /contract-change.",
            )
        if path in ARCHITECTURE_FILES and (ROOT / path).exists():
            decide("ask", ARCHITECTURE_MSG)

    if tool == "Bash":
        cmd = tool_input.get("command", "")
        if re.search(r"\b(cat|type|head|tail|less|more)\b[^|;&]*\.(npz|npy|tif|tiff|json\.gz|zip|pt)\b", cmd):
            decide("deny", INSPECT_HINT)
        # Writes aimed at a frozen set on ONE command line: redirect, rm/mv/cp/truncate, or sed -i.
        # (git add / commit / show only read them, so they stay allowed. A regex can't parse shell quoting,
        #  so a quoted message that mentions a write command next to a frozen path is also denied: rephrase it.)
        writes = r"(>>?\s*|\b(rm|mv|cp|truncate)\b[^|;&\n]*\s|\bsed\s+-i\b[^|;&\n]*\s)"
        if re.search(writes + r"\S*configs/(test|val)_set\.yaml", cmd):
            decide("deny", FROZEN_MSG)
        # Architecture (D169): rewriting the lock, writing the registry or lock from the shell, approving with the label.
        rewrites_lock = re.search(r"check_architecture\.py\b[^|;&\n]*--write-lock", cmd)
        writes_arch = re.search(writes + r"\S*docs/system/(components\.yaml|architecture\.lock\.json)", cmd)
        approves = re.search(r"\bgh\b[^|;&\n]*\barchitecture-change\b", cmd)
        if rewrites_lock or writes_arch or approves:
            decide("ask", ARCHITECTURE_MSG)
    sys.exit(0)


if __name__ == "__main__":
    main()
