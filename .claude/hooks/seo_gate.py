"""Stop / SubagentStop hook: Claude may not finish while the website's text and its search tags disagree (D267).

When the website's text (`site/shared/content.ts`) was changed on this branch, committed or not, this runs the site's SEO
check (`site/scripts/seo.ts`, the same check as `npm test` in CI). If it fails, the stop is blocked once with the problems
as the reason, so Claude reviews the title, description and headline (/site-seo). It never edits anything itself.

Same rules as architecture_gate.py: blocked once only (`stop_hook_active`), nothing changed -> no check, and a check that
cannot run prints a warning, never a silent pass.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WATCHED = ("site/shared/content.ts", "site/shared/seo-review.json")


def git(*args: str) -> str:
    """Output of a git command in the repository; empty when it fails (no origin/main, for example)."""
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def text_changed() -> bool:
    """True if a watched file differs from the point where this branch left `main`, or is not committed yet."""
    base = git("merge-base", "HEAD", "origin/main") or "HEAD"
    return bool(
        git("diff", "--name-only", base, "--", *WATCHED) or git("status", "--porcelain", "--", *WATCHED)
    )


def verdict(problems_text: str | None, already_blocked: bool) -> dict | None:
    """The hook's answer: block with the problems, or None to let Claude stop."""
    if not problems_text or already_blocked:
        return None
    return {
        "decision": "block",
        "reason": (
            "The website's text changed and its search tags do not match it yet (D267):\n"
            + problems_text[:2000]
            + "\nLoad /site-seo: read the page as it is now, change `seo` in site/shared/content.ts if it no longer "
            "describes it, then run `npm --prefix site run seo:accept`. Do not accept without looking."
        ),
    }


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        data = {}
    if data.get("stop_hook_active") or not text_changed():
        sys.exit(0)
    tsx = ROOT / "site/node_modules/tsx/dist/cli.mjs"
    if shutil.which("node") is None or not tsx.exists():
        print("seo_gate: run `npm --prefix site ci` first - the SEO check was NOT run.", file=sys.stderr)
        sys.exit(0)
    done = subprocess.run(
        ["node", str(tsx), "site/scripts/seo.ts", "check"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=50,
    )  # fmt: skip
    problems = (
        (done.stderr.strip() or "the SEO check failed without a message") if done.returncode != 0 else None
    )
    answer = verdict(problems, already_blocked=False)
    if answer:
        print(json.dumps(answer))
    sys.exit(0)


if __name__ == "__main__":
    main()
