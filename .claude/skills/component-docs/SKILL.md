---
name: component-docs
description: Write or refresh the two documents of one named system component (ATLAS, EMBER, VANGUARD, WAYFINDER, ARENA, RELAY, COMMANDER, ...) in docs/system/components/<id>/ — README.md in plain language for non-engineers and TECHNICAL.md for engineers, each with diagrams. Use after any change to a component's code, when a new component is added to docs/system/components.yaml, when scripts/check_component_docs.py fails, or when the user asks to "document a component", "explain ARENA", "write the technical/non-technical docs".
---

# Component docs: one component, two audiences, real diagrams

Every component of the system has a codename and an entry in `docs/system/components.yaml` (id, codename, tagline,
`responsibility` (its ONE job, owned by no other component, D162), tier, owner, code paths, `talks_to`). The
TECHNICAL.md §Responsibilities must say what it does NOT do and which component does it instead. Each one has exactly two documents:

| File | Reader | Goal |
|---|---|---|
| `docs/system/components/<id>/README.md` | the instructor, a jury, a new teammate, a family member | understand what it is and why it exists, with no code |
| `docs/system/components/<id>/TECHNICAL.md` | an engineer changing the code | change it safely: interfaces, data, numbers, tests, recipes |

The system-wide view lives in `docs/system/SYSTEM_DESIGN.md` (skill `/system-design`). The deep "how the maths works"
notes stay in `docs/how-*-works.md`; link to them, don't copy them.

## 1. Gather facts (never write from memory)
1. Read the component's entry in `components.yaml` and **every file under its `paths`** (docstrings first, then the
   public functions). For big modules read the docstring, the signatures and the hot functions.
2. Read its `docs/how-*-works.md` and nested `CLAUDE.md` if they exist, and its rows in `PROJECT.md` §16.
3. Find who calls it and whom it calls: `rg -n "from src.<pkg>" src scripts`. This is the truth for `talks_to`;
   if it disagrees with the registry, fix the registry.
4. Numbers (speeds, sizes, timings) come from configs or from a measurement **with date + machine**. Never invent one.

## 2. README.md template (plain language, ~60–120 lines)
Required headings (the checker looks for the `##` ones marked *):
```
# <CODENAME> — <three-word role>
> One-line analogy (e.g. "the satnav of the fire crews").
## In one sentence *
## What it does *           3–6 bullets, everyday words, no file names
## Who it talks to *        mermaid flowchart: this component in the middle, neighbours by codename,
                            arrows labelled with WHAT flows in plain words ("orders", "the map", "a recording")
## Why it matters *         what would go wrong without it; link to the project goal
## A day in its life        one concrete story with real numbers
## Words you may hear       glossary table, 4–8 terms
## Limits                   honest: what it does not do, or does only approximately
```
Rules: no code; no file paths except one link to TECHNICAL.md; short sentences; explain every acronym once; numbers
rounded and with units.

## 3. TECHNICAL.md template (engineers, ~120–250 lines)
Required headings (all checked):
```
# <CODENAME> — technical reference
Status line: code paths · owner (A/B) · decisions (D-numbers) · checked against <branch> on <date>
## Responsibilities         does / does NOT do (the boundary matters most)
## Code map                 table: file → role
## Interfaces               inputs and outputs: signatures, shapes + dtypes, file formats, env vars, config keys;
                            who calls each one
## Diagrams                 at least 2 mermaid diagrams from the checklist below
## Data and state           what it keeps between calls; lifetime (per process / episode / minute)
## Performance              measured numbers with date + machine + how to re-measure; hotspots
## Configuration            configs/*.yaml keys it reads; 🔴/🟡 flags → docs/knowledge/assumptions.md
## Tests                    which tests guard it, how to run them
## Change recipe            "if you change X, also do Y" (contract → /contract-change)
## Known limits and next steps
```

## 4. Diagram checklist (mermaid only, so GitHub renders it)
| Diagram | Use it for | Mermaid |
|---|---|---|
| Context / neighbours | who it talks to and what flows | `flowchart LR` |
| Component internals | its modules and their calls | `flowchart TB` with `subgraph` |
| Sequence | one call or one decision end to end | `sequenceDiagram` |
| State machine | unit phases, episode life, session life | `stateDiagram-v2` |
| Class / data model | main classes, fields, ownership | `classDiagram` |
| Entity-relationship | file formats, registries (episode file, run folder) | `erDiagram` |
| Pipeline / data flow | raster → tile, obs → network | `flowchart LR` |
| Deployment | processes, machines, containers | `flowchart` with one `subgraph` per machine/process |
| Timeline | episode clock, training schedule | `gantt` or `timeline` |

Every diagram gets one sentence under it saying what to look at. Quote labels that contain parentheses, slashes or
colons (`A["obs (14×96×96)"]`). Validate tricky diagrams with the Mermaid validator tool when it is available.

## 5. Check
```
uv run python scripts/check_component_docs.py   # paths exist, both docs, sections, diagrams, no orphan module
uv run pytest tests/test_component_docs.py -q
```
Then `/docs-sync` for anything else the change touched (README repository layout, `docs/README.md` doc map).
