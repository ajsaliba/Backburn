"""Every named component has its plain-language and technical docs, every src/ module has a component (D160), and the
living docs name only files that exist (D167)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_component_docs  # noqa: E402


def test_component_registry_and_docs_are_complete():
    assert check_component_docs.problems() == []


def test_doc_paths_resolve_from_the_root_or_the_docs_folder(tmp_path):
    web = check_component_docs.ROOT / "web"
    assert check_component_docs._exists("src/contract.py", tmp_path)  # from the repo root
    assert check_component_docs._exists("src/lib/replay.ts", web)  # from web/ (web/CLAUDE.md style)
    assert check_component_docs._exists(
        "docs/releases/python-sim-vN.0.0.md", tmp_path
    )  # placeholder: folder exists
    assert check_component_docs._exists("data/raw/", tmp_path)  # gitignored on purpose
    assert not check_component_docs._exists("src/fire/fuel_models.py", tmp_path)  # removed long ago


def test_an_ignored_cache_folder_counts_even_before_it_exists():
    """A fresh CI checkout has no src/__pycache__; the folder rule `__pycache__/` must still match (D169 CI fix)."""
    assert check_component_docs._ignored("src/no_such_package/__pycache__")
    assert not check_component_docs._ignored("src/no_such_package/module.py")


def test_brace_lists_expand_to_every_file():
    assert check_component_docs._expand("src/units/{base,engine}.py") == [
        "src/units/base.py",
        "src/units/engine.py",
    ]
