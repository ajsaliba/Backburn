"""Pull-request FORMAT check: title and description (run by .github/workflows/pr-format.yml).

    uv run python scripts/ci_pr_format.py --title "feat(fire): 16 spread directions" --body-file body.md

The PR title becomes the commit message on main when a PR is squash-merged, so it follows the same style as our
commits (Conventional Commits, see the feature-branch skill). GitHub's default title is the branch name
("Feat/simv2 phase1"), which says nothing in `git log`.

ERRORS (exit code 1, the check turns red; edit the PR title or description and it re-runs by itself):
- title is not `<type>(<scope>): <summary>`, with <type> one of TYPES and the scope optional
- title longer than MAX_TITLE characters, or the summary ends with a period
- description misses one of the template sections (.github/pull_request_template.md), or a section is empty

Dependabot PRs only need a valid `type(scope): summary` title: their description is generated, and so is their title,
which often runs past MAX_TITLE ("chore(deps): Bump certifi from 2026.7.22 to 2026.10.19 in the uv group across 1
directory" = 89) and cannot be shortened by the bot, so the length limit is not applied to bots.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

# Commit types used in this repo (git log) + the usual Conventional Commits ones.
TYPES = ("feat", "fix", "perf", "refactor", "test", "docs", "build", "ci", "chore", "results", "revert")
MAX_TITLE = 72
TITLE_RE = re.compile(
    rf"^(?P<type>{'|'.join(TYPES)})(\((?P<scope>[a-z0-9][a-z0-9/_.-]*)\))?!?: (?P<summary>\S.*)$"
)
# The headings of .github/pull_request_template.md that must have text under them.
SECTIONS = ("## What", "## Why", "## How it was tested")
BOTS = ("dependabot[bot]", "github-actions[bot]")


def check_title(title: str, is_bot: bool = False) -> list[str]:
    """Problems with the PR title (empty list = fine). Bot titles are generated: no length limit for them."""
    title = title.strip()
    match = TITLE_RE.match(title)
    if not match:
        return [
            f"title {title!r} is not '<type>(<scope>): <summary>' with type one of {', '.join(TYPES)} "
            "(example: 'feat(fire): 16 spread directions')"
        ]
    errors = []
    if len(title) > MAX_TITLE and not is_bot:
        errors.append(f"title is {len(title)} characters (max {MAX_TITLE}): move details to the description")
    if match["summary"].endswith("."):
        errors.append("title summary ends with a period")
    return errors


def section_text(body: str, heading: str) -> str:
    """Text under a '## heading' up to the next '## ', without HTML comments (the template's hints)."""
    lines = body.replace("\r\n", "\n").split("\n")
    starts = [i for i, line in enumerate(lines) if line.strip().lower() == heading.lower()]
    if not starts:
        return ""
    text = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        text.append(line)
    return re.sub(r"<!--.*?-->", "", "\n".join(text), flags=re.S).strip()


def check_body(body: str) -> list[str]:
    """Problems with the PR description: every template section present and filled in."""
    errors = []
    for heading in SECTIONS:
        if heading.lower() not in body.lower():
            errors.append(f"description has no '{heading}' section (use .github/pull_request_template.md)")
        elif not section_text(body, heading):
            errors.append(f"section '{heading}' is empty")
    return errors


def report(errors: list[str]) -> None:
    """Print the results; on GitHub also as annotations and in the job summary."""
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for text in errors:
        print(f"::error::{text}" if on_github else f"ERROR: {text}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        lines = ["## PR format", ""] + (
            [f"- ❌ {t}" for t in errors] or ["- ✅ title and description follow the format"]
        )
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    if not errors:
        print("PR title and description follow the format.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--title", default=os.environ.get("PR_TITLE", ""))
    parser.add_argument("--body-file", type=Path, help="file with the description (default: env PR_BODY)")
    parser.add_argument("--author", default=os.environ.get("PR_AUTHOR", ""))
    args = parser.parse_args()

    body = args.body_file.read_text(encoding="utf-8") if args.body_file else os.environ.get("PR_BODY", "")
    is_bot = args.author in BOTS
    errors = check_title(args.title, is_bot)
    if not is_bot:
        errors += check_body(body)
    report(errors)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
