# Extending the system without breaking it

> **Audience:** both teammates and every Claude session, before adding or changing anything structural.
> **Why this page exists:** the architecture must survive code changes. Each kind of change below has **one place** to
> edit, and an automatic check that fails when the structure is broken. Decisions D163–D166 (2026-11-12).
> Big picture: [END_TO_END.md](END_TO_END.md) · components and measured costs: [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md).

## 1. The four rules that keep the design stable

| Rule | In one sentence | Checked by |
|---|---|---|
| **One owner** (D162) | Every file belongs to exactly one component, and every component has one job. | `scripts/check_component_docs.py` |
| **Dependency rule** (D165) | A component imports only the components listed in its `depends_on`, and these lists contain no cycle. | `scripts/check_architecture.py` |
| **Ask, don't test the type** (D163, D164) | Code that uses a unit or a policy calls its interface; it never names a concrete class or function. | `tests/test_architecture.py` |
| **Docs follow the code** (D167) | A living doc names only files that exist; history docs describe the past and are exempt. | `scripts/check_component_docs.py` |

All four run inside `uv run pytest`, so CI rejects a pull request that breaks them. None of them holds a list of
files: a new module is checked the moment it exists, through the folder its component owns.

These are standard ideas, applied in the smallest form that fits a course project:

- **Dependency rule / layers.** Code depends in one direction only, from the outside (scripts, training, evaluation,
  server) towards the inside (environment → units → fire → contract). This is the layers contract of
  [import-linter](https://import-linter.readthedocs.io/en/stable/contract_types/layers/); we check it with 150 lines of
  our own (`ast` from the standard library) so there is no new dependency and both of us can read the checker.
- **Fitness functions.** An architecture rule that is not tested decays. A fitness function is an automated test of a
  structural property (Ford, Parsons, Kua, *Building Evolutionary Architectures*); ours are the four checks above.
- **Registry + interface.** Swappable parts (unit types, policies) register under a name and are used through one
  interface, so the code that runs them has no branch per concrete part. RL codebases that stay maintainable use the
  same pattern for environments, agents and networks.

## 2. Who may import whom

```mermaid
flowchart TB
  subgraph ENTRY["entry points (may import anything below)"]
    SCRIPTS["scripts/ · tests/"]
  end
  subgraph USERS["users of the simulator"]
    COMMANDER --> RELAY
    VERDICT
    DOCTRINE
    BEACON
  end
  subgraph SIM["simulator"]
    ARENA --> CHRONICLE
    ARENA --> VANGUARD
    VANGUARD --> WAYFINDER
    VANGUARD --> EMBER
    ARENA --> EMBER
    ARENA --> WAYFINDER
  end
  subgraph BASE["foundation (imports nothing above it)"]
    ATLAS
    LOGBOOK
    AFTERBURNER
    ALMANAC
    PACT
  end
  SCRIPTS --> USERS
  RELAY --> ARENA
  VERDICT --> ARENA
  DOCTRINE --> ARENA
  BEACON --> ARENA
  USERS --> BASE
  SIM --> BASE
```
Arrows mean "imports". They only point downwards, so a change in a box can only affect the boxes above it. The exact
lists are the `depends_on` fields of [`components.yaml`](components.yaml); print the real graph with
`uv run python scripts/check_architecture.py --graph`.

Two cycles existed before this pass and are gone:

| Cycle | Cause | Fix |
|---|---|---|
| ARENA ⇄ DOCTRINE | the env's debug tool imported the baselines; a baseline imports the env's threat horizon | the debug tool asks the policy registry (`src/policies.py`) |
| VANGUARD ⇄ WAYFINDER | `roaddrive.py` (moves a unit along a road route) was filed under route planning but needs `Unit` | `roaddrive.py` is unit movement: it now belongs to VANGUARD |

**The one sanctioned inversion.** `src/policies.py` (foundation) must find the baselines and trained models, which
live above it. It names their modules as text (`PROVIDERS`, `LOADERS`) and imports them on first use. The foundation
therefore never depends on them at import time, and the import checker sees no upward import.

## 3. Change recipes: one place per kind of change

| You want to… | Edit | Nothing else changes because… | Check |
|---|---|---|---|
| add or change a **unit type** | its script in `src/units/` (a `Unit` subclass) + one line in `UNIT_CLASSES` (`src/units/registry.py`) + its section in `configs/units.yaml`; the type, modes and slots in the contract (`/contract-change`) | the env builds units with `build_unit` and asks each unit for its masks, catch, sight, flight minutes and fuel | `check_registry()` |
| change **when a mode is allowed** | `stand_down_only` / `allowed_modes` of that unit class | the env's mask is the units' answers put side by side | `test_stand_down_masks_come_from_the_unit` |
| add a **rule baseline** | a module in `src/baselines/` with `@register("name")` + one import line in `src/baselines/__init__.py` | evaluation, live server, recording and diagnostics look policies up by name | `test_baselines_are_registered_in_order_and_found_by_name` |
| evaluate, record or compare a **trained model** | nothing: pass `ppo:<path>` where a policy name is expected | `get_policy` wraps the model in the policy signature | `test_a_trained_model_plays_through_the_policy_interface` |
| add a **learning algorithm** | a loader in `src/agents/policy.py` + one line in `LOADERS` (`src/policies.py`) | everything that plays episodes only knows the policy signature | same test, with a fake model |
| change **where bases, water or roads are placed** | `src/env/logistics.py` | the env copies the `Logistics` fields and never computes them | episode fingerprints |
| add a **number** | `configs/*.yaml` (ALMANAC) + `docs/knowledge/assumptions.md` | no number is written in logic (rule 4) | review |
| change a **shape, channel, mode or file key** | `src/contract.py` through `/contract-change` | every component reads shapes from PACT | `scripts/check_contract_sync.py` |
| add a **module** | put it in the folder of the component that owns the job, or add its path to `components.yaml` | ownership follows folders | both check scripts |
| add a **component** | an entry in `components.yaml` (`responsibility`, `paths`, `depends_on`) + its two docs (`/component-docs`) | the checks read the registry | both check scripts |

What a unit answers (`Unit` in `src/units/base.py`), so that no caller needs its class:

| Question | Asked by | Default | Overridden by |
|---|---|---|---|
| `allowed_modes(night)` | ARENA masks | every mode | helicopter (night → HOLD), crews (caught → RETREAT), drone (disabled → RETURN) |
| `check_caught(ctx)` | ARENA minute loop | `False` | crews (people on the ground) |
| `revealed` | ARENA partial observability | `None` | drone (cells under the camera) |
| `airborne_min` | reward term, `info["flight_min"]` | `0` | helicopter |
| `fuel_left_min()` | CHRONICLE `fuel` | `None` | helicopter, drone |
| `disabled` | observation (not drawn), masks | `False` | drone (`enabled: false`) |
| `ground_crew`, `fights_fire` | crew minutes, sight around crews · "first work" metric | `False`, `True` | crews · drone |
| `config_key`, `home`, `create(...)` | the registry | — | every type |

## 4. The training part (designed here, built after the freeze)

Training is not implemented yet. The seams it plugs into exist and are tested, so the training script will be small
and nothing upstream has to change for it.

```mermaid
flowchart LR
  CFG["configs/*.yaml + overrides<br/>(ALMANAC)"] --> RUN["experiments/&lt;run&gt;/<br/>config, seed, commit (LOGBOOK)"]
  CFG --> VENV["make_training_venv(n_workers, overrides, envs_per_worker)<br/>(RELAY → ARENA workers)"]
  VENV --> ALG["learning algorithm<br/>MaskablePPO + GridVecExtractor (COMMANDER)"]
  ALG -->|"checkpoint"| RUN
  RUN -->|"ppo:experiments/&lt;run&gt;/model"| POL["get_policy(spec)<br/>(PACT policy interface)"]
  BASE["rule baselines<br/>(DOCTRINE)"] --> POL
  POL --> EVAL["run_set --set val<br/>(VERDICT: same scenarios, CIs)"]
  POL --> SHOW["record · live stream<br/>(CHRONICLE · BEACON)"]
```
A trained model leaves training as a file and re-enters the system as a policy spec. Evaluation, recording and the
live view treat it exactly like a rule baseline.

| Piece | State | Where |
|---|---|---|
| Environment workers, masks, compact observations, batching | ✅ built (D159) | `src/agents/relay.py`, `relay_batch.py`, `compact_obs.py` |
| Network | ✅ smoke-test default | `src/agents/features.py` |
| Trained model → policy | ✅ built, tested with a fake model (D164) | `src/agents/policy.py`, `src/policies.py` |
| Evaluation of any policy spec next to the baselines | ✅ built | `src/eval/run_set.py --policies nearest ppo:<path>` |
| Run folder with config, seed, commit | ✅ built | `src/experiments.py` |
| The training script itself + its hyper-parameters in a config file | ⬜ after the freeze | `scripts/` + `configs/` (decide with the learning brief) |

Rules the training script must follow when it is written (they keep it replaceable):

1. Build workers only through `make_training_venv` (RELAY). Never hand-build a `SubprocVecEnv`.
2. Read every hyper-parameter from a config file through ALMANAC and save it with `new_run_dir` (hard rule 3).
3. Save the model inside the run folder, and evaluate it with `run_set` on the **validation** set, baselines next to it
   (hard rule 2). The test set stays behind `--final`.
4. Import nothing from `src/units`, `src/fire` or `src/mapprep`: the algorithm sees observations, masks and rewards
   only. `check_architecture.py` enforces this (`commander` depends on `relay` and `pact`).

**Not verified on this machine:** loading a real MaskablePPO checkpoint (`load_maskable_ppo`) needs PyTorch, which is
not installed here. The wrapper is tested with a stand-in model; run one real `ppo:<path>` evaluation on the RTX
laptop when the first checkpoint exists.

## 5. What was removed, and what was deliberately left alone

**Removed (D167), because nothing used it and it still had to be kept in step:** the mock env (its job, letting Person
B start before the real env existed, ended in October), a one-off measurement script cited nowhere, a config key no
code read (`scenario.tiles_split`), a never-called recorder helper, and the second way of getting a policy
(`simple.POLICIES`, `run_set.all_policies`). Rule for the future: delete code when its last user goes, in the same PR.

**Left alone:**

| Candidate | Why not now |
|---|---|
| Rename the package `src` → `wildfire` | touches every import, the three Dockerfiles, CI and all docs for no behaviour gain, one week before the freeze |
| Split `engine.py` (1,300 lines) | it is the unit doctrine under active review (Batch 1 gate); a split now would collide with that work |
| Move `THREAT_HORIZON_MIN` into the contract | it is how the threat channel is decoded, so it belongs to PACT, but that is a contract change (`/contract-change`, team) |
| Position channel per unit type (`POS_CHANNEL` in `observation.py`) | a table keyed by type, not a branch; an unknown type fails loudly with a `KeyError` |
| Type-specific probes in `src/eval/realism.py` and `scripts/` | audits that are about one type on purpose (helicopter drops, crew work) |

## 6. Keeping this page true
`/system-design` after a structural change; `uv run python scripts/check_architecture.py` and
`scripts/check_component_docs.py` (both also run as tests).
