"""LOGBOOK (src/experiments.py): the commit a run records, in the repository and in a training package (D211)."""

from __future__ import annotations

import json

from src import experiments


def test_a_package_without_git_records_the_packaged_commit_and_files_hash(tmp_path, monkeypatch):
    info = {"commit": "abc123", "dirty": True, "files_sha256": "f" * 64}
    (tmp_path / "BUILD_INFO.json").write_text(json.dumps(info), encoding="utf-8")
    monkeypatch.setattr(experiments, "ROOT", tmp_path)  # not a git repository
    monkeypatch.setattr(experiments, "_BUILD_INFO", tmp_path / "BUILD_INFO.json")
    assert experiments.git_commit() == "abc123+dirty+pkgffffffffffff"


def test_no_git_and_no_build_info_gives_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(experiments, "ROOT", tmp_path)
    monkeypatch.setattr(experiments, "_BUILD_INFO", tmp_path / "BUILD_INFO.json")
    assert experiments.git_commit() == "unknown"


def test_inside_the_repository_the_git_commit_is_used():
    commit = experiments.git_commit()
    assert len(commit.split("+")[0]) == 40 and "pkg" not in commit
