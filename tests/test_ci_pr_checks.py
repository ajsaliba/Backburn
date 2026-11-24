"""The PR team-rule checks (scripts/ci_pr_checks.py) flag what they should and nothing else."""

from scripts import ci_pr_checks as checks


def test_frozen_sets_match_their_tag():
    assert checks.check_frozen_sets() == []


def test_contract_change_needs_a_project_md_row():
    assert checks.check_contract(["src/contract.py"]) != []
    assert checks.check_contract(["src/contract.py", "PROJECT.md"]) == []
    assert checks.check_contract(["src/fire/grid.py"]) == []


def test_experiment_folder_needs_config_seed_and_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(checks, "ROOT", tmp_path)
    run = tmp_path / "experiments" / "run1"
    run.mkdir(parents=True)
    (run / "config.yaml").write_text("a: 1")
    errors = checks.check_experiments(["experiments/run1/config.yaml"])
    assert len(errors) == 1 and "seed.txt" in errors[0] and "commit.txt" in errors[0]
    (run / "seed.txt").write_text("0")
    (run / "commit.txt").write_text("abc")
    assert checks.check_experiments(["experiments/run1/config.yaml"]) == []


def test_reminders_are_warnings_only_when_relevant():
    clean = checks.warnings_for(
        ["src/fire/grid.py", "docs/how-fire-works.md", "docs/releases/UNRELEASED.md"], "feat/spread", 120
    )
    assert clean == []
    noisy = checks.warnings_for(["src/fire/grid.py", "configs/fire.yaml"], "my-branch", 900)
    text = " ".join(noisy)
    for expected in ("my-branch", "900 changed lines", "configs/fire.yaml", "how-fire-works.md"):
        assert expected in text


def test_architecture_change_needs_a_decision_and_the_human_label():
    """D169: components.yaml / the lock change only with a §16 row and the PR label architecture-change."""
    lock, registry, label = (
        "docs/system/architecture.lock.json",
        "docs/system/components.yaml",
        ["architecture-change"],
    )
    assert checks.check_architecture_change(["src/env/reward.py"], []) == []
    assert any("PROJECT.md" in e for e in checks.check_architecture_change([lock], label))
    assert any("label" in e for e in checks.check_architecture_change([lock, "PROJECT.md"], []))
    assert checks.check_architecture_change([lock, "PROJECT.md"], label) == []  # D169 is in PROJECT.md
    assert any("regenerate" in e for e in checks.check_architecture_change([registry, "PROJECT.md"], label))
    assert checks.check_architecture_change([lock, "PROJECT.md"], None) == []  # labels unknown locally


def test_history_is_append_only():
    """D227: deleting history or removing lines from released notes / the logs fails; adding lines never does."""
    tags = {"python-sim-v1.0.0", "project-v3.0.1"}
    released = "docs/releases/python-sim-v1.0.0.md"
    added_only = [(12, 0, released), (3, 0, "docs/log/WORKLOG.md"), (40, 0, "docs/releases/UNRELEASED.md")]
    assert checks.check_history(added_only, [], tags, []) == ([], [])
    errors, _ = checks.check_history([(1, 2, released)], [], tags, [])
    assert errors and "append-only" in errors[0]
    errors, _ = checks.check_history([(0, 1, "docs/JOURNAL.md")], [], tags, [])
    assert errors
    errors, _ = checks.check_history([], ["docs/audit/simv3/PHASE5_REPORT.md"], tags, [])
    assert errors and "deleted" in errors[0]
    errors, _ = checks.check_history([], ["docs/releases/retired/unreal-wildfire-v1.0.0.md"], tags, [])
    assert errors


def test_living_files_and_unreleased_notes_are_free():
    """Indexes, notes of a version not tagged yet, and ordinary docs may be edited freely."""
    tags = {"python-sim-v1.0.0"}
    rows = [
        (5, 9, "docs/releases/README.md"),
        (2, 4, "docs/releases/UNRELEASED.md"),
        (1, 1, "docs/releases/python-sim-v9.0.0.md"),  # not tagged yet: still a draft
        (3, 3, "docs/how-fire-works.md"),
    ]
    assert checks.check_history(rows, [], tags, []) == ([], [])


def test_records_warn_and_the_label_approves_a_correction():
    tags = {"python-sim-v1.0.0"}
    errors, warnings = checks.check_history([(1, 3, "docs/audit/simv3/PHASE5_REPORT.md")], [], tags, [])
    assert errors == [] and any("record" in w for w in warnings)
    rows = [(1, 1, "docs/releases/python-sim-v1.0.0.md")]
    errors, warnings = checks.check_history(rows, [], tags, ["history-correction"])
    assert errors == [] and any("approved" in w for w in warnings)


def test_code_change_reminds_to_list_it_for_the_next_release():
    text = " ".join(checks.warnings_for(["src/fire/grid.py", "docs/how-fire-works.md"], "feat/x", 10))
    assert "UNRELEASED.md" in text
    ok = checks.warnings_for(
        ["src/fire/grid.py", "docs/how-fire-works.md", "docs/releases/UNRELEASED.md"], "feat/x", 10
    )
    assert ok == []
