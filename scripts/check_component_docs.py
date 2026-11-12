"""Check the component registry and its docs (system design pass, D160).

docs/system/components.yaml names every component of the system. This check fails when:
  - a listed code path does not exist (code moved, registry not updated);
  - a component has no docs/system/components/<id>/README.md (plain language) or TECHNICAL.md (engineers);
  - a doc misses a required section or has no diagram (```mermaid block) where one is required;
  - `talks_to` names an unknown component;
  - a Python module under src/ belongs to no component (new code nobody documented);
  - docs/system/END_TO_END.md (the start-to-finish view) is missing or does not name every component;
  - two components claim the same path, or one claims a folder that holds a path of another (D162: one owner each);
  - a component has no `responsibility`, or two components state the same one;
  - a living doc (README, CLAUDE.md files, START_HERE, how-to guides, docs/system, skills) names a repo file in
    backticks that does not exist (D167). History (decision logs, audits, journals, release notes) is not checked: it
    describes the past on purpose.
Run: uv run python scripts/check_component_docs.py        (also run by tests/test_component_docs.py)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs" / "system" / "components.yaml"
DOCS = ROOT / "docs" / "system" / "components"

# Headings each doc must contain (the /component-docs skill's templates).
README_SECTIONS = ["## In one sentence", "## What it does", "## Who it talks to", "## Why it matters"]
TECH_SECTIONS = [
    "## Responsibilities",
    "## Code map",
    "## Interfaces",
    "## Diagrams",
    "## Performance",
    "## Change recipe",
]


# Docs that describe the CURRENT system: every path they name must exist. Paths are tried from the repo root and from
# the doc's own folder (web/CLAUDE.md says `src/lib/...` for web/src/lib/...).
LIVING_DOCS = [
    "README.md", "CLAUDE.md", "START_HERE.md", "CONTRIBUTING.md", "SECURITY.md", "docs/*.md",
    "docs/knowledge/README.md", "docs/knowledge/assumptions.md", "docs/system/**/*.md", "src/**/CLAUDE.md",
    "web/CLAUDE.md", "site/CLAUDE.md", "site/README.md", ".claude/skills/*/SKILL.md", ".claude/agents/*.md",
]  # fmt: skip
# Third-party skills copied unchanged (D134, .claude/skills/VENDORED.md): their paths refer to their own repositories.
VENDORED_SKILLS = {
    "emil-design-eng", "animation-performance", "review-animations", "improve-animations", "choreograph",
    "animation-vocabulary", "find-animation-opportunities", "break-ui", "pick-ui-library", "impeccable", "taste-skill",
    "webapp-testing", "frontend-design",
}  # fmt: skip
HISTORY_DOCS = {
    "docs/JOURNAL.md",
    "docs/REPORT_NOTES.md",
}  # plus docs/audit, docs/log, docs/releases (not listed above)
PATH_TOKEN = re.compile(
    r"^(src|scripts|configs|tests|docs|web|site|docker|deploy|data|\.github|\.claude)/[\w./{},*<>\-]+$"
)


def load() -> list[dict]:
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))["components"]


def problems() -> list[str]:
    """Every problem found (empty list = all good)."""
    comps = load()
    ids = {c["id"] for c in comps}
    out: list[str] = []
    owned: list[Path] = []
    for c in comps:
        cid = c["id"]
        for p in c["paths"]:
            path = ROOT / p
            if not path.exists():
                out.append(f"{cid}: path {p} does not exist")
            owned.append(path)
        for other in c.get("talks_to", []):
            if other not in ids:
                out.append(f"{cid}: talks_to unknown component {other!r}")
        for name, sections, diagrams in (
            ("README.md", README_SECTIONS, 1),
            ("TECHNICAL.md", TECH_SECTIONS, 2),
        ):
            doc = DOCS / cid / name
            if not doc.exists():
                out.append(f"{cid}: missing {doc.relative_to(ROOT).as_posix()}")
                continue
            text = doc.read_text(encoding="utf-8")
            out += [f"{cid}/{name}: missing section {s!r}" for s in sections if s not in text]
            if text.count("```mermaid") < diagrams:
                out.append(f"{cid}/{name}: needs at least {diagrams} mermaid diagram(s)")
    e2e = ROOT / "docs" / "system" / "END_TO_END.md"
    if not e2e.exists():
        out.append("docs/system/END_TO_END.md is missing")
    else:
        e2e_text = e2e.read_text(encoding="utf-8")
        out += [f"END_TO_END.md does not mention {c['name']}" for c in comps if c["name"] not in e2e_text]
    out += overlaps(comps)
    out += stale_doc_paths()
    responsibilities = [str(c.get("responsibility", "")).strip() for c in comps]
    out += [f"{c['id']}: no responsibility" for c, r in zip(comps, responsibilities, strict=True) if not r]
    out += [
        f"responsibility stated twice: {r!r}"
        for r in sorted(set(responsibilities))
        if r and responsibilities.count(r) > 1
    ]
    for module in sorted((ROOT / "src").rglob("*.py")):
        if module.name == "__init__.py" or "__pycache__" in module.parts:
            continue
        if not any(module == p or p in module.parents for p in owned):
            out.append(
                f"{module.relative_to(ROOT).as_posix()} belongs to no component (add it to components.yaml)"
            )
    return out


def _expand(path: str) -> list[str]:
    """`src/units/{a,b}.py` → [`src/units/a.py`, `src/units/b.py`]."""
    m = re.search(r"\{([^}]*)\}", path)
    if not m:
        return [path]
    return [x for part in m.group(1).split(",") for x in _expand(path[: m.start()] + part + path[m.end() :])]


def _ignored(path: str) -> bool:
    """True for paths git ignores on purpose (raw rasters, caches): they exist only on a working machine.

    Also asked as a folder (`path/`): a folder rule such as `__pycache__/` matches a path git cannot see as a folder,
    and a fresh checkout (CI) has no `src/__pycache__` yet, so without the second form the result depended on whether
    Python had already run on the machine."""
    for candidate in (path, path.rstrip("/") + "/"):
        done = subprocess.run(["git", "check-ignore", "-q", candidate], cwd=ROOT, capture_output=True)
        if done.returncode == 0:
            return True
    return False


def _exists(path: str, doc_dir: Path) -> bool:
    path = path.rstrip(".,;:)").split("#")[0].split(":")[0]
    if "vN" in path or "<" in path or "*" in path:  # a placeholder or pattern: its fixed folder must exist
        path = re.split(r"vN|[<*]", path)[0].rsplit("/", 1)[0]
    return any((base / path).exists() for base in (ROOT, doc_dir)) or _ignored(path)


def stale_doc_paths() -> list[str]:
    """Repo paths named in backticks in a living doc that exist neither from the root nor from the doc's folder."""
    out = []
    for doc in sorted({f for pattern in LIVING_DOCS for f in ROOT.glob(pattern)}):
        rel = doc.relative_to(ROOT).as_posix()
        vendored = rel.startswith(".claude/skills/") and doc.parent.name in VENDORED_SKILLS
        if rel in HISTORY_DOCS or vendored:
            continue
        for n, line in enumerate(doc.read_text(encoding="utf-8").split("\n"), 1):
            for token in re.findall(r"`([^`\s]+)`", line):
                if PATH_TOKEN.match(token):
                    out += [
                        f"{rel}:{n} names {p}, which does not exist"
                        for p in _expand(token)
                        if not _exists(p, doc.parent)
                    ]
    return out


def overlaps(comps: list[dict]) -> list[str]:
    """Paths owned twice: the same path under two components, or a folder of one that contains a path of another."""
    owned = [(c["id"], (ROOT / p).resolve()) for c in comps for p in c["paths"]]
    out = []
    for i, (a, pa) in enumerate(owned):
        for b, pb in owned[i + 1 :]:
            if a != b and (pa == pb or pa in pb.parents or pb in pa.parents):
                out.append(
                    f"{a} and {b} both own {pb.relative_to(ROOT).as_posix() if pa in pb.parents or pa == pb else pa.relative_to(ROOT).as_posix()}"
                )
    return out


def main() -> int:
    found = problems()
    for p in found:
        print(f"✗ {p}")
    print("component docs OK" if not found else f"{len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
