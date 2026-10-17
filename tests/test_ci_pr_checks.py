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
    clean = checks.warnings_for(["src/fire/grid.py", "docs/how-fire-works.md"], "feat/spread", 120)
    assert clean == []
    noisy = checks.warnings_for(["src/fire/grid.py", "configs/fire.yaml"], "my-branch", 900)
    text = " ".join(noisy)
    for expected in ("my-branch", "900 changed lines", "configs/fire.yaml", "how-fire-works.md"):
        assert expected in text
