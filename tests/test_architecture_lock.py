"""The architecture lock (D169): the code matches the agreed architecture, and every kind of drift is caught."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_architecture as arch  # noqa: E402


# ------------------------------------------------------------------ the real repository
def test_code_matches_the_architecture_lock():
    assert arch.all_problems() == []


def test_the_lock_is_exactly_what_the_code_generates():
    """Nobody hand-edited the lock: it equals a fresh snapshot of the code (and names its decisions)."""
    lock = arch.read_lock()
    assert lock is not None and "D169" in lock["decisions"]
    fresh = arch.snapshot(arch.load())
    assert lock["components"] == fresh["components"]
    assert set(fresh["private_imports"]) <= set(
        lock["private_imports"]
    )  # old private imports may only go away


@pytest.mark.parametrize("cid", [c["id"] for c in arch.load()])
def test_every_component_passes_its_own_check(cid):
    """What each "Architecture / <component>" CI job runs (docs are covered by test_component_docs)."""
    assert arch.component_problems(cid, with_docs=False) == []


def test_write_lock_refuses_a_decision_that_is_not_logged():
    before = arch.LOCK.read_bytes()
    assert "PROJECT.md" in arch.write_lock("D99999")[0]
    assert "D170" in arch.write_lock("not-a-decision")[0]
    assert arch.LOCK.read_bytes() == before  # nothing written


# ------------------------------------------------------------------ what the snapshot sees
def test_the_interface_is_every_public_name_with_its_parameters(tmp_path):
    module = tmp_path / "m.py"
    module.write_text(
        "import os\n"
        "LIMIT = 3\n"
        "_SECRET = 1\n"
        "def run(a, b=2, *, c, d=4, **kw): pass\n"
        "def _helper(x): pass\n"
        "class Unit(Base):\n"
        "    kind = 'x'\n"
        "    def __init__(self, cfg, home=None):\n"
        "        self.cfg = cfg\n"
        "        self._cache = {}\n"
        "        self.a, self.b = 1, 2\n"
        "    @property\n"
        "    def ready(self): return True\n"
        "    def tick(self, ctx): self.minutes += 1\n"
        "    def _inner(self): pass\n"
        "class _Private: pass\n"
        "if __name__ == '__main__':\n"
        "    args = 1\n",
        encoding="utf-8",
    )
    found = arch.module_interface(module)
    assert set(found) == {"LIMIT", "run", "Unit"}
    assert found["run"] == "def(a, b=, *, c, d=, **kw)"
    assert found["Unit"]["bases"] == ["Base"]
    assert found["Unit"]["members"] == {
        "__init__": "def(self, cfg, home=)", "a": "attribute", "b": "attribute", "cfg": "attribute",
        "kind": "attribute", "minutes": "attribute", "ready": "property", "tick": "def(self, ctx)",
    }  # fmt: skip


def _tiny_repo(tmp_path, monkeypatch) -> list[dict]:
    """Two components a, b and one script; b and the script reach into a's private names."""
    for folder in ("src/a", "src/b", "scripts"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "src/__init__.py").write_text("")
    (tmp_path / "src/a/__init__.py").write_text("")
    (tmp_path / "src/b/__init__.py").write_text("")
    (tmp_path / "src/a/x.py").write_text("def public(): pass\ndef _p(): pass\ndef _q(): pass\n")
    (tmp_path / "src/b/y.py").write_text("from src.a.x import _p, public\n")
    (tmp_path / "scripts/s.py").write_text("def f():\n    from src.a.x import _q\n")
    monkeypatch.setattr(arch, "ROOT", tmp_path)
    return [{"id": "a", "paths": ["src/a"]}, {"id": "b", "paths": ["src/b"]}]


def test_communication_and_private_imports_are_found(tmp_path, monkeypatch):
    comps = _tiny_repo(tmp_path, monkeypatch)
    assert arch.cross_uses(comps) == {"a": [], "b": ["src.a.x:_p", "src.a.x:public"]}
    assert arch.private_imports(comps) == ["scripts/s.py -> src.a.x:_q", "src/b/y.py -> src.a.x:_p"]


# ------------------------------------------------------------------ every kind of drift is reported
def _component(interface: dict, uses: list[str], tagline: str = "t") -> dict:
    return {"registry": {"id": "c", "tagline": tagline}, "interface": interface, "uses": uses}


def test_drift_in_interface_communication_and_registry_is_reported():
    old = _component(
        {
            "src/c/m.py": {
                "run": "def(a)",
                "gone": "def()",
                "Unit": {"bases": ["Base"], "members": {"tick": "def(self)"}},
            }
        },
        ["src.x.y:load"],
    )
    new = _component(
        {
            "src/c/m.py": {
                "run": "def(a, b=)",
                "extra": "def()",
                "Unit": {"bases": ["Other"], "members": {}},
            },
            "src/c/new.py": {"helper": "def(x)"},
        },
        ["src.x.y:load", "src.z.w:_inside"],
        tagline="changed",
    )
    text = "\n".join(arch._diff_component("c", old, new))
    for expected in (
        "registry field 'tagline'",
        "adds public extra",
        "removes public gone",
        "run changes def(a) → def(a, b=)",
        "class Unit changes its bases",
        "class Unit removes public tick",
        "new public names in src/c/new.py: helper",
        "starts using src.z.w:_inside",
    ):
        assert expected in text, expected
    assert arch._diff_component("c", old, old) == []


def test_private_changes_are_free():
    """Renaming or adding _private names, or changing a private function's parameters, is not an architecture change."""
    old = _component({"src/c/m.py": {"run": "def(a)"}}, [])
    assert arch._diff_component("c", old, json.loads(json.dumps(old))) == []
