---
name: system-design
description: Run or refresh the whole-system design pass (any change to components or their communication is an architecture change: /architecture-change, D169) — the named components (ATLAS, ALMANAC, PACT, EMBER, AFTERBURNER, VANGUARD, WAYFINDER, ARENA, CHRONICLE, COMMANDER, DOCTRINE, VERDICT, LOGBOOK, BEACON, PANORAMA, SHOWCASE, HANGAR), how they communicate, where the time goes, and docs/system/SYSTEM_DESIGN.md. Use when adding, splitting, merging or renaming a component, when the communication between components changes (new process, protocol, file format, queue), before training-scale performance work, or when the user asks for the architecture, a system design review or "how the components talk".
---

# System design pass

Source of truth: `docs/system/components.yaml` (registry) → `docs/system/END_TO_END.md` (all components from start to
finish: stages, hand-off products, component × stage matrix) → `docs/system/SYSTEM_DESIGN.md` (communication costs) →
`docs/system/components/<id>/{README,TECHNICAL}.md` (per component, skill `/component-docs`).

## Naming rule for components
- One **codename** per component: one English word in capitals that names the role by analogy (ARENA = where the
  agent trains, WAYFINDER = finds routes, CHRONICLE = records). No acronyms that need decoding, no brand names.
- Use the codename in docs, diagrams and logs; PR titles keep the path scope (`perf(units): ... (WAYFINDER)`).
- Code keeps its Python/TS names (`WildfireEnv`, `GroundRouter`); the registry maps codename → paths.
- **One responsibility per component (D162):** each entry states one `responsibility` no other component shares, and
  every path (file or folder) has exactly one owner. Whoever WRITES a file owns it (ALMANAC: hand-written parameter files
  and the only `configs/*.yaml` loader; generated catalogues belong to their generator). When code does another
  component's job, move it there and fingerprint before/after. The checker enforces ownership and unique responsibilities.
- Every module under `src/` belongs to exactly one component (the checker enforces it).
- **Dependency rule (D165):** each entry lists in `depends_on` the components its code may import; the lists must
  match the real imports and hold no cycle. `uv run python scripts/check_architecture.py` (`--graph` prints the real
  edges). A new cross-component import = add it to `depends_on` only if it points downwards (diagram in
  `docs/system/EXTENDING.md` §2); otherwise move the code or go through a registry (`src/policies.py`,
  `src/units/registry.py`). Never add an `isinstance` on a unit class or a concrete policy import to a caller (D163, D164).

## The pass, step by step
1. **Inventory.** List `src/*/`, `scripts/`, `web/src`, `site/`, `docker/`, `deploy/`, `.github/workflows` and compare
   with `components.yaml`. A new module gets a component; a new component only if it has its own interface and lifetime.
2. **Communication map.** For every `talks_to` pair, write the channel and its cost: in-process call · process pipe
   (pickle) · file on disk (format + size) · HTTP / Server-Sent Events · CPU → GPU copy.
   Calls: `rg -n "^from src\." src scripts`. File formats: PACT (`src/contract.py`) and CHRONICLE (`src/env/recorder.py`).
3. **Measure before changing** (never optimise from a guess):
   - one decision by part: cProfile over a short episode loop, or `scripts/profile_env.py`;
   - payload sizes and pickling cost: pickle the (obs, reward, done, info) tuple and the mask;
   - end to end with learning: the training component's own run, once it exists (COMMANDER is `planned`, D168).
   Write every number with date + machine into the component's TECHNICAL.md §Performance.
4. **Optimise only what the numbers point at, and keep results identical.** Fingerprint whole episodes before and
   after on the same seeds (obs, reward, info, masks, recorded frames → sha256; the method is in
   `docs/system/components/wayfinder/TECHNICAL.md`). A speed-up that changes a fingerprint is a behaviour change:
   §16 row, `sim_version` bump, baselines re-run.
5. **Document.** Update `END_TO_END.md` when a stage, a hand-off product or a component's role in a stage changes, then `SYSTEM_DESIGN.md` (context, containers, communication table, one training step, deployment,
   performance budget, decisions), then `/component-docs` for every touched component, then `/docs-sync`.
6. **Log.** Every choice → `PROJECT.md` §16 row (`proposed`) + `docs/knowledge/implementation-decisions.md` (rule 7).

## Checks
```
uv run python scripts/check_component_docs.py
uv run python scripts/check_architecture.py     # dependency rule (D165)
uv run pytest tests/test_component_docs.py tests/test_route_memo.py -q
```
