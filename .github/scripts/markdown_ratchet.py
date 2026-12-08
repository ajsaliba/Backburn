"""Markdown lint as a ratchet: a change may not add blank-line violations to a Markdown file it touches (D250).

World Monitor enforces three markdownlint rules (MD012 no double blank lines, MD022 blank lines around headings,
MD032 blank lines around lists; `.markdownlint-cli2.jsonc`). This repository had ~1,860 such violations when the
rules arrived, many in append-only history files (`docs/JOURNAL.md`, `docs/audit/`) that may not be rewritten
(rule 11). So instead of failing on every old violation, this script lints each changed Markdown file twice, as it
is on the base commit and as it is now, and fails only when the count went UP. Touching a file never forces you to
fix its old violations; you can (`npx markdownlint-cli2 --fix <file>`), and the count then goes down for good.

Run:  python .github/scripts/markdown_ratchet.py --base origin/main     (CI passes the PR's base commit)
Needs Node (npx) for markdownlint-cli2; the version is pinned below so CI and laptops agree.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / ".markdownlint-cli2.jsonc"
MARKDOWNLINT = "markdownlint-cli2@0.18.1"
# Same folders the config ignores; history-only files are listed so a log append never trips the check.
IGNORED = ("data/", "experiments/", ".claude/skills/", "node_modules/", "dist/")
LINE = re.compile(r"^(?P<file>.+?\.md):\d+(?::\d+)? (?P<rule>MD\d{3})")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def changed_markdown(base: str) -> list[str]:
    """Markdown files added or modified between the merge base with `base` and the working tree's HEAD."""
    names = _git("diff", "--name-only", "--diff-filter=AM", f"{base}...HEAD").splitlines()
    return [n for n in names if n.endswith(".md") and not n.startswith(IGNORED)]


def _materialise(files: list[str], rev: str | None, into: Path) -> list[str]:
    """Write each file as it is at `rev` (None = working tree) under `into`; returns the files that exist there."""
    present = []
    for name in files:
        if rev is None:
            src = ROOT / name
            if not src.exists():
                continue
            text = src.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                text = _git("show", f"{rev}:{name}")
            except subprocess.CalledProcessError:
                continue  # new file: nothing on the base side
        dest = into / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        present.append(name)
    shutil.copy(CONFIG, into / CONFIG.name)
    return present


def count_violations(files: list[str], workdir: Path) -> Counter:
    """Number of markdownlint violations per file, linting copies inside `workdir`."""
    if not files:
        return Counter()
    npx = shutil.which("npx") or "npx"
    proc = subprocess.run([npx, "--yes", MARKDOWNLINT, *files], cwd=workdir, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    counts: Counter = Counter()
    for line in (proc.stdout + proc.stderr).splitlines():
        m = LINE.match(line.strip())
        if m:
            counts[m["file"]] += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    """Compare violation counts before and after the change; exit 1 if any file got worse."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default="origin/main", help="base commit or ref (default origin/main)")
    args = parser.parse_args(argv)

    files = changed_markdown(args.base)
    if not files:
        print("No Markdown file changed.")
        return 0
    merge_base = _git("merge-base", args.base, "HEAD").strip()
    with tempfile.TemporaryDirectory() as tmp:
        before_dir, after_dir = Path(tmp, "before"), Path(tmp, "after")
        before = count_violations(_materialise(files, merge_base, before_dir), before_dir)
        after = count_violations(_materialise(files, None, after_dir), after_dir)

    worse = []
    for name in files:
        b, a = before.get(name, 0), after.get(name, 0)
        mark = "✗" if a > b else ("✓" if a < b else "·")
        print(f"{mark} {name}: {b} → {a}")
        if a > b:
            worse.append(name)
    if worse:
        print(f"\n{len(worse)} file(s) gained blank-line violations (MD012/MD022/MD032). See them with "
              f"`npx {MARKDOWNLINT} <file>`, or fix them all with `npx {MARKDOWNLINT} --fix <file>`.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
