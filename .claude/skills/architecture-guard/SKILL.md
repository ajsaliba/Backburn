---
name: architecture-guard
description: How to make any code change fit the locked system architecture (D169) instead of bending the architecture to fit the change. Use BEFORE writing or changing code in src/ or scripts/, when planning a feature or a fix, when a solution seems to need a new import from another component, a new public function or attribute, a special case, a flag for one caller or a new module; and whenever scripts/check_architecture.py, the "Architecture / <component>" CI checks, the edit hook or the stop hook report a problem.
---

# Fit the change into the architecture

The architecture is **locked** (D169). `docs/system/components.yaml` names the components, their one job and who may
import whom; `docs/system/architecture.lock.json` records each component's **public interface** (public names,
parameters, class members) and its **communication** (every name it imports from another component). The code must
match both. Checked everywhere, so a shortcut never lands:

| Where | What runs |
|---|---|
| after every Python edit (hook `post_edit.py`) | the component that owns the file (`check_architecture.py --file`) |
| before you finish a turn (hook `architecture_gate.py`) | the whole system; your stop is blocked while it fails |
| editing the registry or the lock, `--write-lock`, the PR label (hook `guard.py`) | asks the human |
| every PR (`architecture.yml`) | one check per component + one for the whole system |
| every PR (`pr-checks.yml`) | registry/lock changed → §16 decision + human label `architecture-change` required |

**The free zone:** anything private inside the component that owns the job: `_functions`, `_methods`, `_attributes`,
private modules, the body of existing functions, numbers in `configs/*.yaml` (with their §16 row). That is where almost
every change belongs.

## Procedure (do it before writing code)
1. **Name the job and its owner.** Which component's one `responsibility` (in `components.yaml`) covers it? Read that
   component's `docs/system/components/<id>/TECHNICAL.md` (§Interfaces, §Change recipe).
2. **Find the one place.** `docs/system/EXTENDING.md` §3 lists the single place for each kind of change (unit type,
   when a mode is allowed, baseline, trained model, logistics, a number, a shape, a module, a component).
3. **Use only what other components already offer.** Their public names are in the lock under `interface`; what the
   owning component already imports from them is under `uses`. If what you need is there, use it.
4. **Write it privately inside the owner.** New helpers get a leading underscore; new state goes in `_attributes`.
5. **Check:** `uv run python scripts/check_architecture.py --component <id>` (and the tests via `test-runner`).
6. **If it does not fit, STOP.** Do not work around it. Tell the human in a few lines: what you need, which component
   would have to change (interface, communication or registry), and the options. Only they can decide to change the
   architecture (`/architecture-change`).

## Custom shortcuts that are NOT allowed, and what to do instead
| Shortcut (it would break the lock or the rules) | Do this instead |
|---|---|
| import a function or class from another component's module that the lock doesn't list for you | use the interface it already offers (lock `interface`); if none fits, stop (step 6) |
| import another component's `_private` name (also from `scripts/`) | ask its public interface for it; never reach inside |
| add a public function / method / attribute so your caller can reach it | keep it `_private` inside the owner and expose nothing new; a new public name is an interface change |
| add a parameter or flag to a public function for one caller or one scenario | solve it inside the owner (config number, private helper) or stop |
| `isinstance` / `if type ==` / name checks on a concrete unit or policy | ask the interface (`Unit` capabilities, `get_policy`), EXTENDING §3 |
| put the logic where it is convenient (env doing unit work, a script holding sim logic, eval reading internals) | put it in the component whose responsibility it is |
| a new module outside every component's folder, or a new top-level package | a private module inside the owner's folder |
| copy another component's code so you need not import it | use its interface; duplicated logic drifts |
| a hard-coded number | `configs/*.yaml` through ALMANAC + `docs/knowledge/assumptions.md` (rule 4) |
| edit `components.yaml` or regenerate the lock to make a check pass | never: that is changing the architecture, the humans' decision |
| change a test or skip a check so the change passes | never; report the failure honestly |

## Reading a failure
`✗ <component>: <what>`. "adds public X" → make it `_X`. "changes def(a) → def(a, b=)" → keep the old signature,
handle the case privately. "starts using src.m:N (a new communication path)" → use what you already use, or stop.
"imports a private name of another component" → use its public interface. "registry field ... changed" → you edited
the registry: undo it unless the humans decided (`/architecture-change`).
