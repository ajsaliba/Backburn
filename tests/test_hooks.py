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
     f"git show HEAD:{TEST_SET}", "python -m src.eval.run_set --set val", "rm -f /tmp/x.txt"],
)  # fmt: skip
def test_reading_and_committing_frozen_sets_is_allowed(command):
    assert decision("Bash", {"command": command}) == "allow"


def test_edit_tools_cannot_touch_frozen_sets():
    assert decision("Edit", {"file_path": str(ROOT / TEST_SET)}) == "deny"
    assert decision("Write", {"file_path": str(ROOT / VAL_SET)}) == "deny"
    assert decision("Edit", {"file_path": str(ROOT / "configs" / "units.yaml")}) == "allow"


# ------------------------------------------------------------------ architecture guards (D169)
@pytest.mark.parametrize("name", ["docs/system/components.yaml", "docs/system/architecture.lock.json"])
def test_editing_the_architecture_asks_the_human(name):
    assert decision("Edit", {"file_path": str(ROOT / name)}) == "ask"
    assert decision("Write", {"file_path": str(ROOT / name)}) == "ask"


@pytest.mark.parametrize(
    "command, expected",
    [("uv run python scripts/check_architecture.py --write-lock --decision D170", "ask"),
     ("gh pr edit 12 --add-label architecture-change", "ask"),
     ("echo x >> docs/system/components.yaml", "ask"),
     ("sed -i s/a/b/ docs/system/architecture.lock.json", "ask"),
     ("uv run python scripts/check_architecture.py --component arena", "allow"),
     ("git diff docs/system/architecture.lock.json", "allow")],
)  # fmt: skip
def test_architecture_commands(command, expected):
    assert decision("Bash", {"command": command}) == expected


def _gate(name: str = "architecture_gate"):
    """A Stop hook as a module (it lives outside the packages)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / f".claude/hooks/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stop_is_blocked_once_while_the_architecture_is_broken():
    gate = _gate()
    blocked = gate.verdict("✗ arena: starts using src.units.engine:Engine", already_blocked=False)
    assert blocked["decision"] == "block" and "src.units.engine:Engine" in blocked["reason"]
    assert (
        gate.verdict("✗ something", already_blocked=True) is None
    )  # no endless loop: Claude may then explain
    assert gate.verdict(None, already_blocked=False) is None
    assert gate.relevant(["src/env/reward.py"]) and gate.relevant(["docs/system/components.yaml"])
    assert not gate.relevant(["web/src/App.tsx", "docs/how-env-works.md"])


def test_stop_is_blocked_once_while_the_search_tags_are_unreviewed():
    gate = _gate("seo_gate")
    blocked = gate.verdict("SEO: the page text changed", already_blocked=False)
    assert blocked["decision"] == "block" and "/site-seo" in blocked["reason"]
    assert gate.verdict("SEO: the page text changed", already_blocked=True) is None
    assert gate.verdict(None, already_blocked=False) is None


@pytest.mark.parametrize("hook", ["architecture_gate", "seo_gate"])
def test_stop_hook_lets_a_second_stop_through(hook):
    out = subprocess.run(
        [sys.executable, str(ROOT / f".claude/hooks/{hook}.py")],
        input=json.dumps({"stop_hook_active": True}), capture_output=True, text=True, timeout=30,
    )  # fmt: skip
    assert out.returncode == 0 and out.stdout.strip() == ""
