"""Turn the training-run documents (docs/training-run/*.md) into PDFs next to them (D212).

    uv run --no-project --with markdown==3.7 python deploy/training/build_docs.py

Markdown → HTML (python-markdown: tables, fenced code) with a print stylesheet → PDF through the headless print of
Microsoft Edge or Google Chrome, which every Windows PC already has. Links to other .md documents become links to their
.pdf, and "- [ ]" check items become boxes, so the PDF reads on paper. Re-run it after editing the Markdown; the
Markdown stays the source and both are committed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "training-run"
_BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
]
_CSS = """
@page { size: A4; margin: 16mm 15mm 18mm 15mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1d2421; }
h1 { font-size: 19pt; color: #1f4d3a; border-bottom: 2px solid #1f4d3a; padding-bottom: 4px; margin-top: 0; }
h2 { font-size: 14pt; color: #1f4d3a; margin-top: 20px; break-after: avoid; }
h3 { font-size: 11.5pt; margin-top: 14px; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9.5pt; break-inside: avoid; }
th, td { border: 1px solid #b9c4be; padding: 4px 7px; vertical-align: top; text-align: left; }
th { background: #e8efe9; }
code { font-family: Consolas, "Courier New", monospace; font-size: 9.2pt; background: #f1f4f2; padding: 0 3px;
       border-radius: 3px; }
pre { background: #f1f4f2; border: 1px solid #d5ddd8; padding: 7px 9px; border-radius: 4px; white-space: pre-wrap;
      break-inside: avoid; }
pre code { background: none; padding: 0; }
a { color: #1f5f8b; text-decoration: none; }
hr { border: none; border-top: 1px solid #c9d2cd; margin: 16px 0; }
li { margin: 2px 0; }
.box { font-family: "Segoe UI Symbol", "Segoe UI", sans-serif; }
.footer { margin-top: 24px; font-size: 8.5pt; color: #6b7570; border-top: 1px solid #d5ddd8; padding-top: 4px; }
"""


def _browser() -> str:
    """Path of a Chromium browser that can print to PDF headlessly."""
    for candidate in _BROWSERS:
        found = candidate if os.path.isfile(candidate) else shutil.which(candidate)
        if found:
            return found
    sys.exit("no Edge or Chrome found: install one, or print the HTML yourself")


def _github_lists(text: str) -> str:
    """Read lists the way GitHub does: python-markdown needs a blank line before a list and 4-space nesting."""
    out: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        is_item = re.match(r"^\s*([-*]|\d+\.) ", line) is not None
        if not in_code and is_item:
            line = re.sub(r"^( +)", lambda m: " " * (2 * len(m.group(1))), line)  # 2-space nesting -> 4
            if out and out[-1].strip() and re.match(r"^\s*([-*]|\d+\.) |^\s+\S", out[-1]) is None:
                out.append("")  # a list right after a paragraph line
        out.append(line)
    return "\n".join(out)


def _html(md_text: str, title: str, source: str) -> str:
    """One self-contained HTML page for printing."""
    md_text = _github_lists(md_text)
    text = re.sub(r"\]\(([^)\s]+)\.md\)", r"](\1.pdf)", md_text)  # links to the PDF siblings
    text = re.sub(r"^(\s*)- \[ \] ", r'\1- <span class="box">&#9744;</span> ', text, flags=re.M)
    text = re.sub(r"^(\s*)- \[x\] ", r'\1- <span class="box">&#9745;</span> ', text, flags=re.M)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    return (
        f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title><style>{_CSS}</style></head>'
        f'<body>{body}<div class="footer">Source: {source} (Markdown in the repository). '
        f"Backburn, open source (GNU AGPL-3.0).</div></body></html>"
    )


def build(md_path: Path, browser: str) -> Path:
    """Write <name>.pdf next to <name>.md and return its path."""
    title = md_path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
    page = _html(md_path.read_text(encoding="utf-8"), title, md_path.relative_to(ROOT).as_posix())
    pdf = md_path.with_suffix(".pdf")
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / f"{md_path.stem}.html"
        html.write_text(page, encoding="utf-8")
        subprocess.run(
            [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}/profile",
             f"--print-to-pdf={pdf}", html.as_uri()],
            check=True, capture_output=True, timeout=120,
        )  # fmt: skip
    if not pdf.exists() or pdf.stat().st_size < 1000:
        sys.exit(f"{pdf}: the browser wrote no PDF")
    return pdf


def main() -> None:
    browser = _browser()
    for md_path in sorted(DOCS.glob("*.md")):
        pdf = build(md_path, browser)
        print(f"{pdf.relative_to(ROOT).as_posix()}  ({pdf.stat().st_size // 1024} kB)")


if __name__ == "__main__":
    main()
