"""Check that the code follows the system architecture (D165, D169): the architecture test that runs on every change.

Two layers, both read from the code with `ast` (nothing is imported or executed):

1. **Dependency rule** (D165). docs/system/components.yaml says, per component, which other components its code may
   import (`depends_on`). It fails when:
   - a module imports a component its own component does not list in `depends_on`;
   - `depends_on` names an unknown component, or lists one that no import uses (a stale entry);
   - the declared dependencies form a cycle (A needs B needs A: neither can change or be tested alone);
   - code under src/ imports from scripts/ (scripts are entry points: they use src, never the other way);
   - a component marked `planned: true` (slot prepared, code not written yet, D168) already holds code: drop the flag.
     While planned, its depends_on is the list it WILL be allowed to import, so unused entries are not reported.

2. **Architecture lock** (D169). docs/system/architecture.lock.json is a snapshot of the architecture as agreed:
   per component its registry entry, its **interface** (every public name of its src/ modules: functions with their
   parameters, classes with their bases and public methods / attributes, constants) and its **uses** (every name it
   imports from another component = how components communicate). Plus the few private imports across a component
   boundary that already existed (`private_imports`, allowed but never more). It fails when the code differs:
   - a public name is added, removed or changes its parameters; a class changes its bases or public members;
   - a component starts (or stops) using a name of another component;
   - code outside a component imports one of its private names (`_name`), in src/ or scripts/;
   - a component is added, removed, or its registry entry (responsibility, paths, depends_on, talks_to...) changes.
   Private names (leading underscore) are the component's own business and may change freely: that is where a
   change normally goes. The lock is rewritten only on purpose, with a logged decision (/architecture-change):
       uv run python scripts/check_architecture.py --write-lock --decision D170
   which refuses a decision id that is not in PROJECT.md, and refuses to lock a broken dependency rule.

It needs no list of files: a new module is checked as soon as it exists, through the folder its component owns.

Run: uv run python scripts/check_architecture.py                    whole system (also run by tests/test_architecture.py)
     uv run python scripts/check_architecture.py --component arena   one component (+ its docs); one CI job each
     uv run python scripts/check_architecture.py --file src/env/x.py the component owning a file (Claude's edit hook)
     uv run python scripts/check_architecture.py --list-json         component ids for the CI matrix
     uv run python scripts/check_architecture.py --graph             the real component → component imports
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs" / "system" / "components.yaml"
LOCK = ROOT / "docs" / "system" / "architecture.lock.json"
PROJECT_MD = ROOT / "PROJECT.md"
LOCK_VERSION = 1
KEPT_DUNDERS = {"__init__", "__call__"}  # dunder methods that are part of a class's interface
HINT = (
    "These are architecture changes. Fit the change inside the component that owns the job, behind its existing "
    "interface: private names (_name) are free, public names and cross-component imports are locked "
    "(/architecture-guard, docs/system/EXTENDING.md). Only if the architecture itself must change: /architecture-change "
    "(team decision, PROJECT.md §16 row, --write-lock --decision Dnnn, PR label architecture-change)."
)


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


def module_path(name: str) -> Path:
    """Like module_file, but also for a module that no longer exists (to find who owned it)."""
    return module_file(name) or ROOT.joinpath(*name.split(".")).with_suffix(".py")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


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


def src_files() -> list[Path]:
    return [f for f in sorted((ROOT / "src").rglob("*.py")) if "__pycache__" not in f.parts]


def real_edges(comps: list[dict]) -> dict[tuple[str, str], list[str]]:
    """(importing component, imported component) → the import lines that create the edge."""
    edges: dict[tuple[str, str], list[str]] = {}
    for file in src_files():
        source = owner_of(file, comps)
        for name in sorted(imported_modules(file)):
            target_file = module_file(name)
            target = "scripts" if name.startswith("scripts") else owner_of(target_file, comps)
            if source and target and source != target:
                where = f"{rel(file)} imports {name}"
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


def has_code(component: dict) -> bool:
    """True if a path the component owns holds a Python module other than an `__init__.py` (a docstring-only slot)."""
    for p in component["paths"]:
        path = ROOT / p
        files = [path] if path.is_file() else path.rglob("*.py")
        if any(f.suffix == ".py" and f.name != "__init__.py" and "__pycache__" not in f.parts for f in files):
            return True
    return False


def problems() -> list[str]:
    """Every dependency-rule problem (empty list = the imports follow the declared architecture)."""
    comps = load()
    ids = {c["id"] for c in comps}
    planned = {c["id"] for c in comps if c.get("planned")}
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
        if cid in planned:  # the slot declares what it WILL import; nothing imports yet
            continue
        out += [
            f"{cid}: depends_on lists {d!r} but no import uses it"
            for d in deps
            if d in ids and (cid, d) not in edges
        ]
    out += [
        f"{c['id']}: marked planned but its paths hold code now: remove `planned: true` from components.yaml"
        for c in comps
        if c["id"] in planned and has_code(c)
    ]
    loop = cycle(depends)
    if loop:
        out.append("dependency cycle: " + " → ".join(loop))
    return out


# ------------------------------------------------------------------ interface of a module (D169)
def signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Parameter list without annotations or default values: `(a, b=, *, c=, **kw)`. A trailing `=` marks a default."""
    a = fn.args
    positional = a.posonlyargs + a.args
    first_default = len(positional) - len(a.defaults)
    parts = []
    for i, arg in enumerate(positional):
        parts.append(arg.arg + ("=" if i >= first_default else ""))
        if a.posonlyargs and i == len(a.posonlyargs) - 1:
            parts.append("/")
    if a.vararg:
        parts.append("*" + a.vararg.arg)
    elif a.kwonlyargs:
        parts.append("*")
    parts += [
        arg.arg + ("=" if d is not None else "") for arg, d in zip(a.kwonlyargs, a.kw_defaults, strict=True)
    ]
    if a.kwarg:
        parts.append("**" + a.kwarg.arg)
    return "(" + ", ".join(parts) + ")"


def _decorators(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Last part of each decorator's name: @property → property, @x.setter → setter, @functools.cache → cache."""
    return {ast.unparse(d.func if isinstance(d, ast.Call) else d).split(".")[-1] for d in fn.decorator_list}


def _assigned_names(node: ast.AST) -> list[str]:
    """Plain names assigned by `a = …`, `a, b = …` or `a: T = …`."""
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    names = []
    for t in targets:
        for sub in [t] if isinstance(t, ast.Name) else (t.elts if isinstance(t, ast.Tuple) else []):
            if isinstance(sub, ast.Name):
                names.append(sub.id)
    return names


def _self_attributes(fn: ast.AST) -> set[str]:
    """Public attributes a method sets on `self` (`self.x = …`, `self.x += …`, `self.a, self.b = …`)."""
    found = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                for sub in t.elts if isinstance(t, ast.Tuple) else [t]:
                    is_self = isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name)
                    if is_self and sub.value.id == "self" and not sub.attr.startswith("_"):
                        found.add(sub.attr)
    return found


def class_interface(cls: ast.ClassDef) -> dict:
    """Bases + public members of a class: methods (with parameters), properties, class and instance attributes."""
    members: dict[str, str] = {}
    attributes: set[str] = set()
    for node in cls.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            attributes |= _self_attributes(node)
            if node.name.startswith("_") and node.name not in KEPT_DUNDERS:
                continue
            decorators = _decorators(node)
            if decorators & {"property", "setter", "getter", "deleter", "cached_property"}:
                members[node.name] = "property"
            else:
                kind = "staticmethod " if "staticmethod" in decorators else ""
                kind = "classmethod " if "classmethod" in decorators else kind
                members[node.name] = f"{kind}def{signature(node)}"
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            attributes |= {n for n in _assigned_names(node) if not n.startswith("_")}
    for name in attributes:
        members.setdefault(name, "attribute")
    return {"bases": [ast.unparse(b) for b in cls.bases], "members": dict(sorted(members.items()))}


def module_interface(file: Path) -> dict:
    """Public names defined in a module (top level, inside module-level if/try too, not the __main__ block)."""
    out: dict = {}

    def visit(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and not node.name.startswith("_"):
                out[node.name] = "def" + signature(node)
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                out[node.name] = class_interface(node)
            elif isinstance(node, ast.Assign | ast.AnnAssign):
                for name in _assigned_names(node):
                    if not name.startswith("_"):
                        out.setdefault(name, "constant")
            elif isinstance(node, ast.If) and "__main__" not in ast.unparse(node.test):
                visit(node.body)
                visit(node.orelse)
            elif isinstance(node, ast.Try):
                visit(node.body)
                for handler in node.handlers:
                    visit(handler.body)
                visit(node.orelse)
                visit(node.finalbody)

    visit(ast.parse(file.read_text(encoding="utf-8")).body)
    return dict(sorted(out.items()))


# ------------------------------------------------------------------ communication between components (D169)
def import_names(file: Path) -> list[tuple[str, str]]:
    """(module, name) for every src/ import in a file, anywhere in it; name "*" = the whole module."""
    pairs: set[tuple[str, str]] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            pairs |= {
                (a.name, "*") for a in node.names if a.name.split(".")[0] == "src" and module_file(a.name)
            }
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module.split(".")[0] != "src":
                continue
            for a in node.names:
                sub = f"{node.module}.{a.name}"
                if module_file(sub):
                    pairs.add((sub, "*"))
                elif module_file(node.module):
                    pairs.add((node.module, a.name))
    return sorted(pairs)


def cross_uses(comps: list[dict]) -> dict[str, list[str]]:
    """Component id → every "module:name" it imports from another component (its communication with the others)."""
    uses: dict[str, set[str]] = {c["id"]: set() for c in comps}
    for file in src_files():
        source = owner_of(file, comps)
        for module, name in import_names(file):
            target = owner_of(module_path(module), comps)
            if source and target and target != source:
                uses[source].add(f"{module}:{name}")
    return {cid: sorted(found) for cid, found in uses.items()}


def private_imports(comps: list[dict]) -> list[str]:
    """ "file -> module:_name" for every private name imported across a component boundary (src/ and scripts/)."""
    found = []
    for file in src_files() + sorted((ROOT / "scripts").glob("*.py")):
        source = owner_of(file, comps)
        for module, name in import_names(file):
            if name.startswith("_") and owner_of(module_path(module), comps) != source:
                found.append(f"{rel(file)} -> {module}:{name}")
    return sorted(found)


def owned_src_modules(component: dict) -> list[Path]:
    """The component's Python modules under src/ (scripts are entry points: their functions are not locked)."""
    files: set[Path] = set()
    for p in component["paths"]:
        if not p.startswith("src"):
            continue
        path = ROOT / p
        candidates = [path] if path.is_file() else path.rglob("*.py")
        files |= {f for f in candidates if f.suffix == ".py" and "__pycache__" not in f.parts}
    return sorted(files)


def snapshot(comps: list[dict]) -> dict:
    """The architecture as the code has it now, in the lock's format."""
    uses = cross_uses(comps)
    components = {}
    for c in comps:
        interfaces = {rel(f): module_interface(f) for f in owned_src_modules(c)}
        components[c["id"]] = {
            "registry": {k: c[k] for k in sorted(c)},
            "interface": {path: names for path, names in interfaces.items() if names},
            "uses": uses[c["id"]],
        }
    return {"lock_version": LOCK_VERSION, "components": components, "private_imports": private_imports(comps)}


# ------------------------------------------------------------------ comparing with the lock (D169)
def _diff_names(where: str, old: dict, new: dict) -> list[str]:
    """Differences between two {name: description} maps (a module's names or a class's members)."""
    out = [f"{where} adds public {n} {_short(new[n])}" for n in sorted(set(new) - set(old))]
    out += [f"{where} removes public {n} (other code may rely on it)" for n in sorted(set(old) - set(new))]
    for n in sorted(set(old) & set(new)):
        a, b = old[n], new[n]
        if isinstance(a, dict) and isinstance(b, dict):
            if a["bases"] != b["bases"]:
                out.append(f"{where} class {n} changes its bases {a['bases']} → {b['bases']}")
            out += _diff_names(f"{where} class {n}", a["members"], b["members"])
        elif a != b:
            out.append(f"{where} {n} changes {_short(a)} → {_short(b)}")
    return out


def _short(value) -> str:
    return "(class)" if isinstance(value, dict) else str(value)


def _diff_component(cid: str, old: dict, new: dict) -> list[str]:
    out = []
    for key in sorted(set(old["registry"]) | set(new["registry"])):
        if old["registry"].get(key) != new["registry"].get(key):
            out.append(
                f"{cid}: registry field {key!r} changed {old['registry'].get(key)!r} → {new['registry'].get(key)!r}"
            )
    for path in sorted(set(new["interface"]) - set(old["interface"])):
        names = ", ".join(new["interface"][path])
        out.append(f"{cid}: new public names in {path}: {names} (make them _private if only {cid} uses them)")
    for path in sorted(set(old["interface"]) - set(new["interface"])):
        out.append(f"{cid}: {path} no longer offers its public names {', '.join(old['interface'][path])}")
    for path in sorted(set(old["interface"]) & set(new["interface"])):
        out += [f"{cid}: {d}" for d in _diff_names(path, old["interface"][path], new["interface"][path])]
    out += [
        f"{cid}: starts using {u} (a new communication path)"
        for u in sorted(set(new["uses"]) - set(old["uses"]))
    ]
    out += [f"{cid}: stops using {u}" for u in sorted(set(old["uses"]) - set(new["uses"]))]
    return out


def read_lock() -> dict | None:
    return json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else None


def lock_problems(only: str | None = None) -> list[str]:
    """Differences between the code and the architecture lock, for every component or only `only`."""
    lock = read_lock()
    if lock is None:
        return [f"{rel(LOCK)} is missing (create it with --write-lock --decision Dnnn)"]
    if lock.get("lock_version") != LOCK_VERSION:
        return [f"{rel(LOCK)} has lock_version {lock.get('lock_version')}, this checker reads {LOCK_VERSION}"]
    comps = load()
    now = snapshot(comps)
    old_c, new_c = lock["components"], now["components"]
    out = []
    for cid in sorted(set(old_c) | set(new_c)) if only is None else [only]:
        if cid not in old_c:
            out.append(f"{cid}: new component, not in the architecture lock")
        elif cid not in new_c:
            out.append(f"{cid}: component removed, but it is in the architecture lock")
        else:
            out += _diff_component(cid, old_c[cid], new_c[cid])
        if only is not None and cid in new_c:  # others starting / stopping to use this component
            for other in sorted(set(old_c) & set(new_c) - {cid}):
                for u in sorted(set(new_c[other]["uses"]) ^ set(old_c[other]["uses"])):
                    if owner_of(module_path(u.split(":")[0]), comps) == cid:
                        verb = "starts" if u in new_c[other]["uses"] else "stops"
                        out.append(f"{cid}: {other} {verb} using {u}")
    allowed = set(lock.get("private_imports", []))
    for item in now["private_imports"]:
        if item in allowed:
            continue
        file, _, target = item.partition(" -> ")
        involved = {owner_of(ROOT / file, comps), owner_of(module_path(target.split(":")[0]), comps)}
        if only is None or only in involved:
            out.append(f"{item}: imports a private name of another component (use its public interface)")
    return out


def component_problems(cid: str, with_docs: bool = True) -> list[str]:
    """Everything wrong with one component: its imports, its lock entry and (optionally) its docs."""
    comps = load()
    if cid not in {c["id"] for c in comps} and cid not in (read_lock() or {}).get("components", {}):
        return [f"unknown component {cid!r}"]
    out = [p for p in problems() if re.split(r"[ :→]", p, maxsplit=1)[0] == cid or f" {cid} " in f" {p} "]
    out += lock_problems(only=cid)
    if with_docs:
        import check_component_docs  # scripts/ is on sys.path when this file runs

        mine = (f"{cid}:", f"{cid}/", f"docs/system/components/{cid}/")
        out += [p for p in check_component_docs.problems() if p.startswith(mine)]
    return out


def file_problems(path: str) -> list[str]:
    """Problems for the component owning `path` (Claude's edit hook), or the private imports of a script."""
    comps = load()
    file = (ROOT / path).resolve()
    cid = owner_of(file, comps)
    if cid is not None:
        return component_problems(cid, with_docs=False)
    allowed = set((read_lock() or {}).get("private_imports", []))
    if file.suffix == ".py" and file.exists() and ROOT / "scripts" in file.parents:
        out = []
        for module, name in import_names(file):
            item = f"{rel(file)} -> {module}:{name}"
            if name.startswith("_") and item not in allowed:
                out.append(f"{item}: imports a private name of a component (use its public interface)")
        return out
    return []


def all_problems() -> list[str]:
    """The whole architecture: dependency rule + lock (interfaces, communication, registry, private imports)."""
    return problems() + lock_problems()


def write_lock(decision: str) -> list[str]:
    """Rewrite the lock from the code, on purpose: needs a decision id logged in PROJECT.md and a valid dependency rule."""
    if not re.fullmatch(r"D\d+", decision):
        return [f"--decision must look like D170, not {decision!r}"]
    if not re.search(rf"\b{decision}\b", PROJECT_MD.read_text(encoding="utf-8")):
        return [
            f"{decision} is not in PROJECT.md: log the architecture decision in §16 first (/architecture-change)"
        ]
    broken = problems()
    if broken:
        return ["the dependency rule fails, and a broken architecture cannot be locked:"] + broken
    old = read_lock() or {}
    decisions = list(old.get("decisions", []))
    if decision not in decisions:
        decisions.append(decision)
    lock = snapshot(load())
    lock["decisions"] = decisions
    lock["note"] = (
        "Generated by scripts/check_architecture.py --write-lock. Do not edit by hand: change the architecture "
        "through /architecture-change (decision in PROJECT.md §16), then regenerate."
    )
    LOCK.write_text(
        json.dumps(lock, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return []


def report(found: list[str], ok_text: str) -> int:
    for p in found:
        print(f"✗ {p}")
    if found:
        print(f"{len(found)} problem(s)\n{HINT}")
    else:
        print(ok_text)
    return 1 if found else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--component", help="check one component (dependency rule, lock, docs)")
    group.add_argument(
        "--file", help="check the component that owns this file (or a script's private imports)"
    )
    group.add_argument("--list-json", action="store_true", help="print the component ids as JSON (CI matrix)")
    group.add_argument("--graph", action="store_true", help="print the real component → component imports")
    group.add_argument(
        "--write-lock", action="store_true", help="rewrite the lock from the code (needs --decision)"
    )
    parser.add_argument("--decision", help="the PROJECT.md §16 decision id that changes the architecture")
    args = parser.parse_args()
    if args.list_json:
        print(json.dumps([c["id"] for c in load()]))
        return 0
    if args.graph:
        for (source, target), lines in sorted(real_edges(load()).items()):
            print(f"{source} → {target}")
            for line in lines:
                print(f"    {line}")
        return 0
    if args.write_lock:
        errors = write_lock(args.decision or "")
        for e in errors:
            print(f"✗ {e}")
        if not errors:
            print(f"wrote {rel(LOCK)} ({args.decision})")
        return 1 if errors else 0
    if args.component:
        return report(component_problems(args.component), f"component {args.component}: architecture OK")
    if args.file:
        return report(file_problems(args.file), f"{args.file}: architecture OK")
    return report(all_problems(), "architecture OK (dependency rule + lock)")


if __name__ == "__main__":
    sys.exit(main())
