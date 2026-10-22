"""The PR format check (scripts/ci_pr_format.py) accepts our commit style and rejects GitHub's default titles."""

from pathlib import Path

from scripts import ci_pr_format as fmt

TEMPLATE = Path(__file__).resolve().parents[1] / ".github" / "pull_request_template.md"
GOOD_BODY = "## What\nAdds X.\n\n## Why\nBecause Y.\n\n## How it was tested\npytest: 180 passed.\n"


def test_titles_in_our_commit_style_pass():
    for title in [
        "feat(fire): 16 spread directions",
        "fix: crews never retreat into fire",
        "chore(ci): Bump the actions group with 7 updates",  # Dependabot
        "build(deps-dev): Bump vite from 5.4.10 to 8.3.4",  # Dependabot
        "docs(releases): versions and release notes",
        "feat(env)!: contract v2 observation",
    ]:
        assert fmt.check_title(title) == [], title


def test_default_and_sloppy_titles_fail():
    for title in ["Feat/simv2 phase1", "Work", "feat:no space", "Feature(fire): x", "feat(Fire): x", ""]:
        assert fmt.check_title(title) != [], title
    assert fmt.check_title("fix: ends with a period.") != []
    assert fmt.check_title("feat(fire): " + "x" * 80) != []


def test_long_bot_titles_pass_but_still_need_the_format():
    long_title = (
        "chore(deps): Bump certifi from 2026.7.22 to 2026.10.19 in the uv group across 1 directory"  # PR #21
    )
    assert len(long_title) > fmt.MAX_TITLE
    assert fmt.check_title(long_title) != []  # a human must shorten it
    assert fmt.check_title(long_title, is_bot=True) == []  # Dependabot cannot
    assert fmt.check_title("Bump certifi", is_bot=True) != []  # the type(scope): format still applies


def test_body_needs_every_section_filled_in():
    assert fmt.check_body(GOOD_BODY) == []
    assert len(fmt.check_body("")) == len(fmt.SECTIONS)
    errors = fmt.check_body(GOOD_BODY.replace("Because Y.", "<!-- why -->"))
    assert errors == ["section '## Why' is empty"]


def test_the_empty_template_fails_and_has_every_section():
    template = TEMPLATE.read_text(encoding="utf-8")
    assert all(heading in template for heading in fmt.SECTIONS)
    assert fmt.check_body(template) != []  # hints are HTML comments, so an unedited template is "empty"
