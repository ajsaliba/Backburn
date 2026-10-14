"""The guard hook protects the frozen evaluation sets without blocking normal git use (FIX_BRIEF Phase 5)."""

import json
import subprocess
import sys

import pytest

from src.config import ROOT

GUARD = ROOT / ".claude" / "hooks" / "guard.py"
TEST_SET, VAL_SET = "configs/test_set.yaml", "configs/val_set.yaml"


def decision(tool: str, tool_input: dict) -> str:
    """Run the hook like Claude Code does; return "deny", "ask" or "allow"."""
    out = subprocess.run(
        [sys.executable, str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
        capture_output=True, text=True, timeout=30,
    ).stdout  # fmt: skip
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"


@pytest.mark.parametrize(
    "command",
    [f"sed -i s/a/b/ {VAL_SET}", f"echo x > {TEST_SET}", f"echo x >> {VAL_SET}", f"rm -f {TEST_SET}",
     f"cp other.yaml {VAL_SET}", f"mv {TEST_SET} old.yaml", f"truncate -s 0 {TEST_SET}"],
)  # fmt: skip
def test_writes_to_frozen_sets_are_denied(command):
    assert decision("Bash", {"command": command}) == "deny"


@pytest.mark.parametrize(
    "command",
    [f"git add {TEST_SET} {VAL_SET}", 'git commit -m "freeze the evaluation sets"',
     f"git show HEAD:{TEST_SET}", f"python -m src.eval.run_set --set val", "rm -f /tmp/x.txt"],
)  # fmt: skip
def test_reading_and_committing_frozen_sets_is_allowed(command):
    assert decision("Bash", {"command": command}) == "allow"


def test_edit_tools_cannot_touch_frozen_sets():
    assert decision("Edit", {"file_path": str(ROOT / TEST_SET)}) == "deny"
    assert decision("Write", {"file_path": str(ROOT / VAL_SET)}) == "deny"
    assert decision("Edit", {"file_path": str(ROOT / "configs" / "units.yaml")}) == "allow"
