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
5. The project history is append-only (D227, /project-history):
   - Released notes (docs/releases/<tag>.md whose tag exists, docs/releases/retired/), docs/JOURNAL.md and
     docs/log/WORKLOG.md accept edits that only ADD text. An Edit must keep its old_string inside its new_string, and
     a Write must start with the file's current content. Anything else is denied.
   - Audit reports and experiment files are records. Rewriting them asks first.
   - Shell commands are denied when they delete or move a tag, force-push `main` or tags, delete a GitHub Release,
     rewrite history (filter-branch / filter-repo), or remove or move a history file. Any other force push asks first.
Stdlib only.
"""

from __future__ import annotations

import json
import re
import subprocess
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
HISTORY_LOGS = ("docs/JOURNAL.md", "docs/log/WORKLOG.md")
HISTORY_RECORDS = ("docs/audit/", "experiments/")
RELEASE_INDEX_FILES = ("README.md", "UNRELEASED.md", "LATEST")
HISTORY_MSG = (
    "The project history is APPEND-ONLY (D227, /project-history). Released notes, docs/JOURNAL.md, docs/log/WORKLOG.md, "
    "tags and main's commits are never deleted, moved or rewritten. Add on top instead: an 'Update <date>' section at "
    "the end of a notes file, a new log line, a new tag, a new §16 row that supersedes an old one. A real correction "
    "of a released file needs the team and the PR label history-correction applied by a human."
)
RECORD_MSG = (
    "This is a record (docs/audit/ or experiments/, D227). Prefer appending a dated update over rewriting it. "
    "Approve only if the report is still being written (its batch is open) or the team agreed."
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


def tags() -> set[str]:
    """Local tag names (empty if git is unavailable): a notes file is history once its tag exists."""
    try:
        out = subprocess.run(["git", "tag", "--list"], cwd=ROOT, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(out.split())


def is_history_file(path: str) -> bool:
    """Released notes and the two logs: only additions allowed (D227)."""
    if path in HISTORY_LOGS or path.startswith("docs/releases/retired/"):
        return True
    if path.startswith("docs/releases/") and path.count("/") == 2 and path.endswith(".md"):
        name = path.rsplit("/", 1)[1]
        return name not in RELEASE_INDEX_FILES and name[:-3] in tags()
    return False


def only_adds(tool: str, tool_input: dict, path: str) -> bool:
    """True when an edit keeps every existing character: Edit keeps old_string, Write keeps the old content as prefix."""
    if tool == "Edit":
        old, new = tool_input.get("old_string", ""), tool_input.get("new_string", "")
        return bool(old) and old in new and not tool_input.get("replace_all", False)
    if tool == "MultiEdit":
        return all(only_adds("Edit", e, path) for e in tool_input.get("edits", []))
    if tool == "Write":
        try:
            current = (ROOT / path).read_text(encoding="utf-8")
        except OSError:
            return True
        return tool_input.get("content", "").replace("\r\n", "\n").startswith(current.replace("\r\n", "\n").rstrip("\n"))
    return False


def history_shell_decision(cmd: str) -> tuple[str, str] | None:
    """('deny' | 'ask', reason) for shell commands that would rewrite history, else None."""
    deny_patterns = [
        r"\bgit\s+tag\b[^|;&\n]*\s(-d|--delete)\b",  # delete a tag
        r"\bgit\s+tag\b[^|;&\n]*\s(-f|--force)\b",  # move a tag
        r"\bgit\s+push\b[^|;&\n]*\s(-d|--delete)\b",  # delete a remote ref
        r"\bgit\s+push\b[^|;&\n]*\s:refs/tags/",
        r"\bgit\s+push\b[^|;&\n]*(\s|\+)(refs/heads/)?main\b[^|;&\n]*\s(-f|--force|--force-with-lease)\b",
        r"\bgit\s+push\b[^|;&\n]*\s(-f|--force|--force-with-lease)\b[^|;&\n]*(\s|\+)(refs/heads/)?main\b",
        r"\bgit\s+push\b[^|;&\n]*\s\+(refs/heads/)?main\b",
        r"\bgit\s+push\b[^|;&\n]*\s(--mirror|--tags\s+(-f|--force))\b",
        r"\bgit\s+update-ref\s+-d\s+refs/tags/",
        r"\bgit\s+(filter-branch|filter-repo)\b",
        r"\bgh\s+release\s+delete\b",
        r"\bgh\s+api\b[^|;&\n]*-X\s*DELETE[^|;&\n]*/git/refs/tags/",
    ]
    if any(re.search(p, cmd) for p in deny_patterns):
        return "deny", HISTORY_MSG
    history_paths = r"(docs/JOURNAL\.md|docs/log/WORKLOG\.md|docs/releases/[^\s'\"]+\.md|docs/audit/|experiments/)"
    removes = r"(\b(rm|mv|git\s+rm|git\s+mv|truncate)\b[^|;&\n]*\s|\bsed\s+-i\b[^|;&\n]*\s|(^|[^>])>(?!>)\s*)"  # `>>` (append) stays allowed
    if re.search(removes + r"\S*" + history_paths, cmd):
        return "deny", HISTORY_MSG
    if re.search(r"\bgit\s+push\b[^|;&\n]*\s(-f|--force|--force-with-lease)\b", cmd):
        return "ask", "Force push: never on main or tags (D227). On your own feature branch only, after a rebase."
    return None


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
        if (ROOT / path).exists() and is_history_file(path) and not only_adds(tool, tool_input, path):
            decide("deny", HISTORY_MSG)
        if (ROOT / path).exists() and path.startswith(HISTORY_RECORDS) and not only_adds(tool, tool_input, path):
            decide("ask", RECORD_MSG)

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
        history = history_shell_decision(cmd)
        if history:
            decide(*history)
    sys.exit(0)


if __name__ == "__main__":
    main()
