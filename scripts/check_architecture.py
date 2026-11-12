"""Check the dependency rule between components (D165): the architecture test that runs on every change.

docs/system/components.yaml says, per component, which other components its code may import (`depends_on`).
This check reads every `import` in src/ (also the ones inside functions) and fails when:
  - a module imports a component its own component does not list in `depends_on`;
  - `depends_on` names an unknown component, or lists one that no import uses (a stale entry);
  - the declared dependencies form a cycle (A needs B needs A: neither can change or be tested alone);
  - code under src/ imports from scripts/ (scripts are entry points: they use src, never the other way).
It needs no list of files: a new module is checked as soon as it exists, through the folder its component owns.

Run: uv run python scripts/check_architecture.py            (also run by tests/test_architecture.py)
     uv run python scripts/check_architecture.py --graph    (print the real component → component imports)
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs" / "system" / "components.yaml"


def load() -> list[dict]:
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))["components"]


def owner_of(path: Path, comps: list[dict]) -> str | None:
    """Id of the component that owns a file: the one listing the file, or the nearest folder above it."""
    best, best_depth = None, -1
    for c in comps:
        for p in c["paths"]:
            owned = ROOT / p
            if (owned == path or owned in path.parents) and len(owned.parts) > best_depth:
                best, best_depth = c["id"], len(owned.parts)
    return best


def module_file(name: str) -> Path | None:
    """File of a dotted module name inside the repo (`src.env.fleet` → src/env/fleet.py), or None."""
    base = ROOT.joinpath(*name.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.exists():
            return candidate
    return None


def imported_modules(file: Path) -> set[str]:
    """Dotted names of every repo module a file imports, anywhere in it (top of file or inside a function)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            # `from src.units import route_memo` imports the module src.units.route_memo
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return {n for n in names if n.split(".")[0] in ("src", "scripts") and module_file(n)}


def real_edges(comps: list[dict]) -> dict[tuple[str, str], list[str]]:
    """(importing component, imported component) → the import lines that create the edge."""
    edges: dict[tuple[str, str], list[str]] = {}
    for file in sorted((ROOT / "src").rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        source = owner_of(file, comps)
        for name in sorted(imported_modules(file)):
            target_file = module_file(name)
            target = "scripts" if name.startswith("scripts") else owner_of(target_file, comps)
            if source and target and source != target:
                where = f"{file.relative_to(ROOT).as_posix()} imports {name}"
                edges.setdefault((source, target), []).append(where)
    return edges


def cycle(depends: dict[str, list[str]]) -> list[str] | None:
    """One cycle in the declared dependencies as a list of ids (first = last), or None."""
    done: set[str] = set()

    def visit(node: str, trail: list[str]) -> list[str] | None:
        if node in trail:
            return trail[trail.index(node) :] + [node]
        if node in done:
            return None
        for nxt in depends.get(node, []):
            found = visit(nxt, trail + [node])
            if found:
                return found
        done.add(node)
        return None

    for start in depends:
        found = visit(start, [])
        if found:
            return found
    return None


def problems() -> list[str]:
    """Every problem found (empty list = the code follows the declared architecture)."""
    comps = load()
    ids = {c["id"] for c in comps}
    depends = {c["id"]: list(c.get("depends_on", [])) for c in comps}
    out = [
        f"{cid}: depends_on unknown component {d!r}"
        for cid, deps in depends.items()
        for d in deps
        if d not in ids
    ]
    edges = real_edges(comps)
    for (source, target), lines in sorted(edges.items()):
        if target == "scripts":
            out += [f"{source}: {line} (src must not import scripts)" for line in lines]
        elif target not in depends[source]:
            out += [f"{source} → {target} is not declared in depends_on: {line}" for line in lines]
    for cid, deps in depends.items():
        out += [
            f"{cid}: depends_on lists {d!r} but no import uses it"
            for d in deps
            if d in ids and (cid, d) not in edges
        ]
    loop = cycle(depends)
    if loop:
        out.append("dependency cycle: " + " → ".join(loop))
    return out


def main() -> int:
    if "--graph" in sys.argv:
        for (source, target), lines in sorted(real_edges(load()).items()):
            print(f"{source} → {target}")
            for line in lines:
                print(f"    {line}")
        return 0
    found = problems()
    for p in found:
        print(f"✗ {p}")
    print("architecture OK" if not found else f"{len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
