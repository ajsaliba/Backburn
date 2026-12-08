"""Weekly CI health scan: failing main, flaky workflows and slowdowns become one rolling issue each (D250).

Ported from World Monitor's `ci-health-scan.yml` + `check-ci-health.mjs`. A red check that nobody looks at slowly
becomes "normal"; this scan turns three kinds of rot into a GitHub issue a human sees:

  failing-main  the newest finished run of a workflow on `main` failed, timed out or could not start;
  flaky         a run only passed after a re-run (run_attempt > 1) in the last 7 days;
  slowdown      the median run time on `main` this week is > 1.5x last week's (and > 2 minutes).

Each finding is ONE issue titled "CI health (<kind>): <workflow>", labelled `ci-health`. A later scan edits that
issue instead of opening another, and closes it with a comment once the finding is gone. Nothing else is touched.

Run (needs `gh` signed in, or GH_TOKEN in CI):
    python .github/scripts/check_ci_health.py            scan and sync issues
    python .github/scripts/check_ci_health.py --dry-run  print the findings only
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from datetime import UTC, datetime, timedelta

REPO = os.environ.get("GITHUB_REPOSITORY", "ajsaliba/Wildfire-Multi-Agent")
LABEL = "ci-health"
TITLE_PREFIX = "CI health ("
# The workflows whose checks gate a merge or protect main (docs/how-ci-works.md). Others are informational.
WATCHED = {"CI", "Architecture", "Integration", "PR checks", "PR format", "Site", "Containers", "Fleet",
           "Workflow lint", "Lint", "Security audit"}
# "startup_failure" (the workflow never started: invalid file, refused by billing or policy) counts as failing too.
FAILED = {"failure", "startup_failure", "timed_out"}
SLOWDOWN_RATIO = 1.5
SLOWDOWN_FLOOR_S = 120


def gh_json(*args: str) -> object:
    """Run `gh api ...` and parse its JSON (paginated results are slurped into one list)."""
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out) if out.strip() else None


def _ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def recent_runs(days: int) -> list[dict]:
    """Every workflow run created in the last `days` days (newest first)."""
    since = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d")
    pages = gh_json(f"repos/{REPO}/actions/runs?created=>={since}&per_page=100", "--paginate", "--slurp")
    return [run for page in pages or [] for run in page.get("workflow_runs", [])]


def _durations(runs: list[dict], start: datetime, end: datetime) -> list[float]:
    """Wall-clock seconds of the successful runs created in [start, end)."""
    return [(_ts(r["updated_at"]) - _ts(r["run_started_at"])).total_seconds() for r in runs
            if r["conclusion"] == "success" and start <= _ts(r["created_at"]) < end]


def find_problems(runs: list[dict], now: datetime) -> dict[str, str]:
    """Map 'kind: workflow' → a short Markdown body describing the evidence."""
    problems: dict[str, str] = {}
    week_ago = now - timedelta(days=7)
    by_wf: dict[str, list[dict]] = {}
    for run in runs:
        if run.get("name") in WATCHED and run.get("status") == "completed":
            by_wf.setdefault(run["name"], []).append(run)

    for wf, wf_runs in by_wf.items():
        main_runs = sorted((r for r in wf_runs if r.get("head_branch") == "main" and r["event"] == "push"),
                           key=lambda r: r["created_at"], reverse=True)
        if main_runs and main_runs[0]["conclusion"] in FAILED:
            r = main_runs[0]
            problems[f"failing-main: {wf}"] = (f"The newest run of **{wf}** on `main` ended `{r['conclusion']}`: [{r['display_title']}]"
                                               f"({r['html_url']}) at {r['created_at']} (commit `{r['head_sha'][:7]}`).")

        flaky = [r for r in wf_runs if r.get("run_attempt", 1) > 1 and r["conclusion"] == "success"
                 and _ts(r["created_at"]) >= week_ago]
        if flaky:
            links = "\n".join(f"- [{r['display_title']}]({r['html_url']}) passed on attempt {r['run_attempt']}"
                              for r in flaky[:10])
            problems[f"flaky: {wf}"] = f"**{wf}** needed a re-run to pass {len(flaky)} time(s) this week:\n{links}"

        this_week = _durations(main_runs, week_ago, now)
        last_week = _durations(main_runs, week_ago - timedelta(days=7), week_ago)
        if len(this_week) >= 2 and len(last_week) >= 2:
            new, old = statistics.median(this_week), statistics.median(last_week)
            if new > SLOWDOWN_FLOOR_S and new > SLOWDOWN_RATIO * old:
                problems[f"slowdown: {wf}"] = (f"Median successful run of **{wf}** on `main`: {old / 60:.1f} min "
                                               f"last week → {new / 60:.1f} min this week ({new / old:.1f}x).")
    return problems


def sync_issues(problems: dict[str, str]) -> None:
    """Open, refresh or close one issue per finding, so the issue list always mirrors the latest scan."""
    subprocess.run(["gh", "label", "create", LABEL, "--repo", REPO, "--color", "B60205", "--force",
                    "--description", "Found by the weekly CI health scan"], capture_output=True)
    pages = gh_json(f"repos/{REPO}/issues?state=open&labels={LABEL}&per_page=100", "--paginate", "--slurp")
    open_issues = {i["title"]: i for page in pages or [] for i in page if i["title"].startswith(TITLE_PREFIX)}
    footer = "\n\n_Updated by the weekly CI health scan (`.github/workflows/ci-health.yml`)._"
    wanted = {f"{TITLE_PREFIX}{key.split(': ', 1)[0]}): {key.split(': ', 1)[1]}": body for key, body in problems.items()}

    for title, body in wanted.items():
        if title in open_issues:
            gh_json(f"repos/{REPO}/issues/{open_issues[title]['number']}", "-X", "PATCH", "-f", f"body={body}{footer}")
            print(f"updated #{open_issues[title]['number']} {title}")
        else:
            issue = gh_json(f"repos/{REPO}/issues", "-X", "POST", "-f", f"title={title}", "-f", f"body={body}{footer}",
                            "-f", f"labels[]={LABEL}")
            print(f"opened #{issue['number']} {title}")
    for title, issue in open_issues.items():
        if title not in wanted:
            gh_json(f"repos/{REPO}/issues/{issue['number']}/comments", "-X", "POST",
                    "-f", "body=The latest CI health scan no longer finds this. Closing.")
            gh_json(f"repos/{REPO}/issues/{issue['number']}", "-X", "PATCH", "-f", "state=closed")
            print(f"closed #{issue['number']} {title}")


def main(argv: list[str] | None = None) -> int:
    """Scan the last two weeks of runs and sync the findings to issues (or just print them)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="print findings, change no issue")
    args = parser.parse_args(argv)

    problems = find_problems(recent_runs(days=14), datetime.now(UTC))
    for key, body in problems.items():
        print(f"## {key}\n{body}\n")
    if not problems:
        print("CI is healthy: no failing main, flaky workflow or slowdown found.")
    if not args.dry_run:
        sync_issues(problems)
    return 0


if __name__ == "__main__":
    sys.exit(main())
