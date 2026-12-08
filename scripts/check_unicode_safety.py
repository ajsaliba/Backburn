"""Refuse invisible or direction-changing Unicode characters in tracked text files (D250).

Why: a bidirectional control character (the "Trojan Source" attack, CVE-2021-42574) makes code display in a
different order than the interpreter reads it, and a zero-width character makes two names that look identical
differ. Neither is ever needed in this repository's code or docs. Ported from World Monitor's
`check-unicode-safety.mjs` (pre-commit hook + CI).

What it flags (one line per hit, `file:line:col U+XXXX NAME`):
  - bidirectional controls U+202A-U+202E, U+2066-U+2069, U+200E, U+200F, U+061C;
  - zero-width characters U+200B, U+200C, U+2060, and U+200D (zero-width joiner) unless it joins two
    non-ASCII symbols, as it does inside emoji sequences;
  - a byte-order mark U+FEFF anywhere except the very start of a file.

Emoji such as the 🔴/🟡 assumption flags and typographic characters (—, ×, ≥) are allowed.

Run:  uv run python scripts/check_unicode_safety.py            every tracked text file
      uv run python scripts/check_unicode_safety.py --staged   files staged for commit (the pre-commit hook)
      uv run python scripts/check_unicode_safety.py a.py b.md  the files named
Exit code 1 when anything is found, 0 otherwise.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BIDI = {0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0x200E, 0x200F, 0x061C}
ZERO_WIDTH = {0x200B, 0x200C, 0x2060}
ZWJ = 0x200D
BOM = 0xFEFF

# Folders whose files are data or third-party copies, not text we write (the guard hook also keeps them out).
SKIP_PREFIXES = ("data/", "experiments/", "web/public/", "site/public/", ".claude/skills/")
MAX_BYTES = 2_000_000  # bigger files are data, not hand-written text


def _tracked_files(staged: bool) -> list[str]:
    """Paths git knows about: all tracked files, or only those added/changed in the index."""
    if staged:
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"]
    else:
        cmd = ["git", "ls-files", "-z"]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def _read_text(path: Path) -> str | None:
    """File content as text, or None for binaries, huge files and files that are not UTF-8."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\0" in raw[:8192]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _is_symbol(ch: str) -> bool:
    """True for a non-ASCII character that can sit next to a joiner inside an emoji sequence."""
    return bool(ch) and ord(ch) > 0x7F and ord(ch) not in BIDI | ZERO_WIDTH


def find_hits(text: str) -> list[tuple[int, int, int]]:
    """(line, column, code point) of every forbidden character in `text` (1-based line and column)."""
    hits = []
    for line_no, line in enumerate(text.split("\n"), start=1):
        for col, ch in enumerate(line, start=1):
            cp = ord(ch)
            if cp in BIDI or cp in ZERO_WIDTH:
                hits.append((line_no, col, cp))
            elif cp == ZWJ:
                before = line[col - 2] if col >= 2 else ""
                after = line[col] if col < len(line) else ""
                if not (_is_symbol(before) and _is_symbol(after)):
                    hits.append((line_no, col, cp))
            elif cp == BOM and not (line_no == 1 and col == 1):
                hits.append((line_no, col, cp))
    return hits


def main(argv: list[str] | None = None) -> int:
    """Check the chosen files and print one line per forbidden character."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="*", help="files to check (default: every tracked file)")
    parser.add_argument("--staged", action="store_true", help="check the files staged for commit")
    args = parser.parse_args(argv)

    paths = args.paths or _tracked_files(args.staged)
    found = 0
    for rel in paths:
        rel = rel.replace("\\", "/")
        if rel.startswith(SKIP_PREFIXES):
            continue
        text = _read_text(ROOT / rel)
        if text is None:
            continue
        for line, col, cp in find_hits(text):
            name = unicodedata.name(chr(cp), "UNKNOWN")
            print(f"{rel}:{line}:{col} U+{cp:04X} {name}")
            found += 1
    if found:
        print(f"\n{found} invisible or direction-changing character(s). Delete them (an editor with "
              "'render control characters' shows them), then commit again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
