"""Pull-request checks for the team rules in CLAUDE.md / PROJECT.md §11 (run by .github/workflows/pr-checks.yml).

    uv run python scripts/ci_pr_checks.py --base origin/main                 # check this branch locally
    uv run python scripts/ci_pr_checks.py --base origin/main --branch feat/x  # pretend the branch is called feat/x
    ... --labels "architecture-change,area: env"                               # the PR's labels (CI passes them)

ERRORS (exit code 1, the PR check turns red) — rules we never want broken by accident:
- the frozen test/val sets differ from their tag (`test-set-v1`, `test-set-v2`; hard rule 2)
- the contract files changed but PROJECT.md did not (hard rule 1: log it in §16)
- a new experiments/<run_id>/ folder misses config.yaml, seed.txt or commit.txt (hard rule 3)
- the architecture (docs/system/components.yaml or docs/system/architecture.lock.json) changed without a PROJECT.md
  row naming the lock's newest decision, or without the PR label `architecture-change` that a human applies (D169).
  The code itself is compared with the lock by .github/workflows/architecture.yml (scripts/check_architecture.py).

WARNINGS (shown on the PR, never blocking) — reminders a human may have a good reason to ignore:
- branch name does not start with feat/ fix/ chore/ contract/ exp/ (feature-branch skill)
- PR bigger than ~400 changed lines, lockfiles / experiments / data / figures not counted
- a configs/*.yaml number changed but PROJECT.md did not (hard rule 7: no silent decisions)
- a module changed but its docs/how-<module>-works.md did not (feature-branch skill, step 7)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each frozen set and the tag it must stay byte-identical to (v2 = the "average day" sets, D218, tag test-set-v2).
FROZEN_SETS = {
    "test-set-v1": ["configs/test_set.yaml", "configs/val_set.yaml"],
    "test-set-v2": ["configs/test_v2_set.yaml", "configs/val_v2_set.yaml"],
}
FROZEN_FILES = [f for files in FROZEN_SETS.values() for f in files]
CONTRACT_FILES = ["src/contract.py", "web/src/contract.ts"]
EXPERIMENT_FILES = ["config.yaml", "seed.txt", "commit.txt"]
ARCHITECTURE_FILES = ["docs/system/components.yaml", "docs/system/architecture.lock.json"]
ARCHITECTURE_LABEL = "architecture-change"
BRANCH_TYPES = ("feat/", "fix/", "chore/", "contract/", "exp/", "dependabot/")
MAX_PR_LINES = 400
# Not counted in the PR size: generated, recorded or copied files nobody reviews line by line.
SIZE_IGNORED = (
    "uv.lock",
    "web/package-lock.json",
    "site/package-lock.json",
    "experiments/",
    "data/",
    "docs/figures/",
)
# Code folder → the doc that explains it (docs/knowledge/README.md has the same map).
MODULE_DOCS = {
    "src/fire/": "docs/how-fire-works.md",
    "src/units/": "docs/how-units-work.md",
    "src/env/": "docs/how-env-works.md",
    "src/mapprep/": "docs/how-maps-work.md",
    "src/baselines/": "docs/how-eval-works.md",
    "src/eval/": "docs/how-eval-works.md",
    "web/src/": "docs/how-viewer-works.md",
    "site/": "docs/how-site-works.md",
}


def git(*args: str) -> str:
    """Run git in the repo root and return its stdout (raises if git fails)."""
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def changed_files(base: str) -> list[str]:
    """Files changed on this branch since it left `base` (three dots = ignore what base did meanwhile)."""
    return [line for line in git("diff", "--name-only", f"{base}...HEAD").splitlines() if line]


def changed_lines(base: str) -> int:
    """Added + deleted lines on this branch, without the SIZE_IGNORED paths and binary files."""
    total = 0
    for line in git("diff", "--numstat", f"{base}...HEAD").splitlines():
        added, deleted, path = line.split("\t", 2)
        if added == "-" or path.startswith(SIZE_IGNORED) or path in SIZE_IGNORED:
            continue  # "-" = binary file
        total += int(added) + int(deleted)
    return total


def check_frozen_sets() -> list[str]:
    """Hard rule 2: every frozen set must stay byte-identical to the version its tag points at."""
    errors: list[str] = []
    for tag, files in FROZEN_SETS.items():
        try:
            git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}")
        except subprocess.CalledProcessError:
            errors.append(f"tag {tag} not found (fetch tags: git fetch --tags) — cannot verify {', '.join(files)}")
            continue
        diff = git("diff", "--name-only", tag, "HEAD", "--", *files).split()
        errors += [f"{path} differs from tag {tag}: the frozen sets must never change (rule 2)" for path in diff]
    return errors


def check_contract(files: list[str]) -> list[str]:
    """Hard rule 1: a contract edit must be logged in PROJECT.md §16 in the same PR."""
    touched = [f for f in CONTRACT_FILES if f in files]
    if touched and "PROJECT.md" not in files:
        return [
            f"{', '.join(touched)} changed but PROJECT.md did not: log the change in §16 (/contract-change)"
        ]
    return []


def check_experiments(files: list[str]) -> list[str]:
    """Hard rule 3: every experiment folder carries its config, seed and commit."""
    run_dirs = {
        Path(*Path(f).parts[:2]) for f in files if f.startswith("experiments/") and len(Path(f).parts) > 2
    }
    errors = []
    for run_dir in sorted(run_dirs):
        if not (ROOT / run_dir).is_dir():
            continue  # the folder was deleted on this branch
        missing = [name for name in EXPERIMENT_FILES if not (ROOT / run_dir / name).exists()]
        if missing:
            errors.append(f"{run_dir.as_posix()} is missing {', '.join(missing)} (rule 3)")
    return errors


def check_architecture_change(files: list[str], labels: list[str] | None) -> list[str]:
    """D169: the architecture changes only on purpose: a logged decision and a label a human applied to the PR.

    `labels` None = not known (a local run): the label rule is then skipped and reported as a warning by main()."""
    touched = [f for f in ARCHITECTURE_FILES if f in files]
    if not touched:
        return []
    errors = []
    lock_path = ROOT / ARCHITECTURE_FILES[1]
    decisions = (
        json.loads(lock_path.read_text(encoding="utf-8")).get("decisions", []) if lock_path.exists() else []
    )
    newest = decisions[-1] if decisions else None
    project = (ROOT / "PROJECT.md").read_text(encoding="utf-8") if (ROOT / "PROJECT.md").exists() else ""
    if "PROJECT.md" not in files:
        errors.append(
            f"{', '.join(touched)} changed but PROJECT.md did not: log the architecture decision in §16"
        )
    elif newest is None or not re.search(rf"\b{newest}\b", project):
        errors.append(f"the architecture lock's newest decision ({newest}) is not in PROJECT.md §16")
    if ARCHITECTURE_FILES[0] in files and ARCHITECTURE_FILES[1] not in files:
        errors.append(
            "components.yaml changed but the lock did not: regenerate it (check_architecture.py --write-lock)"
        )
    if labels is not None and ARCHITECTURE_LABEL not in labels:
        errors.append(
            f"{', '.join(touched)} changed: a human must add the PR label '{ARCHITECTURE_LABEL}' after the team agreed "
            "(/architecture-change)"
        )
    return errors


def warnings_for(files: list[str], branch: str, n_lines: int) -> list[str]:
    """The non-blocking reminders listed in the module docstring."""
    warnings = []
    if branch and not branch.startswith(BRANCH_TYPES):
        warnings.append(f"branch '{branch}' should start with one of {', '.join(BRANCH_TYPES[:5])}")
    if n_lines > MAX_PR_LINES:
        warnings.append(f"{n_lines} changed lines (> ~{MAX_PR_LINES}): consider splitting this PR")
    if any(f in CONTRACT_FILES for f in files) and branch and not branch.startswith("contract/"):
        warnings.append("contract files changed on a branch that is not contract/vN-<topic>")
    configs = [f for f in files if f.startswith("configs/") and f.endswith(".yaml") and f not in FROZEN_FILES]
    if configs and "PROJECT.md" not in files:
        warnings.append(
            f"{', '.join(configs)} changed without a PROJECT.md §16 row (rule 7: no silent decisions)"
        )
    for folder, doc in MODULE_DOCS.items():
        if any(f.startswith(folder) for f in files) and doc not in files:
            warnings.append(f"{folder} changed but {doc} did not — update it if the behaviour changed")
    return warnings


def report(errors: list[str], warnings: list[str]) -> None:
    """Print the results; on GitHub also as annotations and as a table in the job summary."""
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for kind, items in (("error", errors), ("warning", warnings)):
        for text in items:
            print(f"::{kind}::{text}" if on_github else f"{kind.upper()}: {text}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        lines = ["## Team-rule checks", ""]
        lines += [f"- ❌ {t}" for t in errors] + [f"- ⚠️ {t}" for t in warnings]
        if not errors and not warnings:
            lines.append("- ✅ all team rules respected")
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    if not errors and not warnings:
        print("All team-rule checks passed.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base", default="origin/main", help="branch the PR goes into")
    parser.add_argument("--branch", default=None, help="PR branch name (default: the current branch)")
    parser.add_argument(
        "--labels", default=None, help="comma-separated PR labels (CI passes them; unknown locally)"
    )
    args = parser.parse_args()
    labels = None if args.labels is None else [x.strip() for x in args.labels.split(",") if x.strip()]

    branch = args.branch or git("rev-parse", "--abbrev-ref", "HEAD").strip()
    files = changed_files(args.base)
    errors = check_frozen_sets() + check_contract(files) + check_experiments(files)
    errors += check_architecture_change(files, labels)
    warnings = warnings_for(files, branch, changed_lines(args.base))
    if labels is None and any(f in ARCHITECTURE_FILES for f in files):
        warnings.append(
            f"architecture files changed: the '{ARCHITECTURE_LABEL}' PR label is checked on GitHub only"
        )
    report(errors, warnings)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
