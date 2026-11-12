---
name: architecture-change
description: The only allowed procedure for changing the locked system architecture (D169) — adding, removing, splitting or merging a component, changing a component's responsibility, paths, depends_on or talks_to, adding/removing/changing a public name of a component's interface, or adding/removing a communication path (a name one component imports from another). Use only after the humans agreed that the architecture itself must change; to fit a normal change, use /architecture-guard instead.
---

# Changing the architecture (on purpose)

The architecture is locked: `docs/system/components.yaml` (components, responsibilities, dependencies) and
`docs/system/architecture.lock.json` (interfaces and communication, generated from the code). A PreToolUse hook asks
the human before either is edited, before the lock is rewritten and before the `architecture-change` label is applied.

1. **Is it really an architecture change?** Private code, the body of existing functions and config numbers are not.
   Try `/architecture-guard` first. An architecture change is a new / removed / changed public name, a new or removed
   import between components, or a registry edit.
2. **Tell the humans first**, in one paragraph: what changes (component, interface name, communication path), why it
   cannot fit the current architecture, the alternatives considered, and which components and docs are affected.
   Wait for their decision. Never change the architecture to make a check pass.
3. **Log the decision:** a `PROJECT.md` §16 row `| YYYY-MM-DD | **<title> (Dnnn)** … | <why> | 🟡 proposed |`, plus a
   row in `docs/knowledge/implementation-decisions.md`.
4. **Change the code and, if needed, the registry** (`components.yaml`: `responsibility`, `paths`, `depends_on`,
   `talks_to`; `/system-design` for components). Run `uv run python scripts/check_architecture.py`: it must report only
   the intended differences.
5. **Rewrite the lock** (the human approves the hook's question):
   `uv run python scripts/check_architecture.py --write-lock --decision Dnnn`
   It refuses an id that is not in `PROJECT.md` and refuses to lock a broken dependency rule. Review
   `git diff docs/system/architecture.lock.json`: every changed line must be one the team agreed.
6. **Docs:** the touched components' two docs (`/component-docs`), `docs/system/EXTENDING.md`, `END_TO_END.md`,
   `SYSTEM_DESIGN.md` if communication changed (`/system-design`), then `/docs-sync`.
7. **PR:** one PR for the architecture change; a human adds the label `architecture-change` (the "PR checks / Team
   rules" job fails without it, and without the §16 row naming the lock's newest decision). The other teammate reviews
   the lock diff.

Never hand-edit the lock, never apply the label yourself without the human's go-ahead, and never fold an architecture
change into an unrelated PR.
