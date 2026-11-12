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
| **Architecture lock** (D169) | A component's public interface and its communication with other components (the names it imports from them) match `architecture.lock.json`; private `_names` are free; nobody imports another component's private names. | `scripts/check_architecture.py` (`--component <id>`) |

All five run inside `uv run pytest`, so CI rejects a pull request that breaks them; `architecture.yml` also runs one
GitHub check per component and one for the whole system, and Claude's hooks run them after every Python edit and
before Claude may end a turn. The lock changes only on purpose (§7). None of them holds a list of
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
    COMMANDER["COMMANDER (planned)"]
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
  COMMANDER -.-> ARENA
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
| evaluate, record or compare a **trained model** | once its loader exists: pass `<prefix>:<path>` where a policy name is expected | `get_policy` loads the model through `LOADERS` and returns a policy | `test_a_trained_model_plugs_in_with_one_loader_line` |
| add the **training component** or a learning algorithm | code in `src/agents/` + one line in `LOADERS` (`src/policies.py`); checklist in §4 | everything that plays episodes only knows the policy signature | same test, with a fake model; `check_architecture.py` |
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

## 4. The training part: an empty slot, ready to fill (D168)

There is **no training code** in the repository. The earlier code (RELAY's worker transport, compact observations,
the smoke-test network, the PPO loader and scripts) was removed on 2026-11-12 so the training component can be designed
from scratch. What it plugs into exists and is tested, so writing it changes nothing upstream.

```mermaid
flowchart LR
  CFG["configs/*.yaml + overrides<br/>(ALMANAC, exists)"] --> RUN["experiments/&lt;run&gt;/<br/>config, seed, commit (LOGBOOK, exists)"]
  CFG --> ENVS["N × WildfireEnv(split='train')<br/>(ARENA, exists)"]
  PAR["single_threaded_workers()<br/>(AFTERBURNER, exists)"] --> ENVS
  ENVS <-->|"obs, action_masks(), reward,<br/>terminated / truncated · actions"| ALG["training loop + network<br/>(COMMANDER, TO WRITE in src/agents/)"]
  ALG -->|"checkpoint"| RUN
  RUN -->|"&lt;prefix&gt;:experiments/&lt;run&gt;/model"| POL["get_policy(spec)<br/>(PACT, exists; one LOADERS line to add)"]
  BASE["rule baselines<br/>(DOCTRINE, exists)"] --> POL
  POL --> EVAL["run_set --set val<br/>(VERDICT, exists)"]
  POL --> SHOW["record · live stream<br/>(CHRONICLE · BEACON, exist)"]
```
A trained model leaves training as a file and re-enters the system as a policy spec. Evaluation, recording and the
live view treat it exactly like a rule baseline.

| Seam | State | Where | Checked by |
|---|---|---|---|
| The slot: component COMMANDER, `planned: true`, allowed imports declared | ✅ ready | `components.yaml`, `src/agents/__init__.py` (docstring only) | `test_the_training_slot_is_prepared_but_empty` |
| Environment: obs, masks, reward, 6 h limit = truncation | ✅ built | `src/env/wildfire_env.py` | `tests/test_env.py` (`check_env`, masks, truncation) |
| Settings and overrides | ✅ built | `src/config.py`, `configs/*.yaml` | `tests/test_contract.py` and others |
| Run folder with config, seed, commit | ✅ built | `src/experiments.py` | CI rule 3 (`scripts/ci_pr_checks.py`) |
| One BLAS thread per worker process | ✅ built | `src/parallel.py` | `tests/test_parallel.py` |
| Trained model → policy (one loader line) | ✅ built, no loader yet | `LOADERS` in `src/policies.py` | `test_a_trained_model_plugs_in_with_one_loader_line` (fake model) |
| Evaluation of any policy spec next to the baselines | ✅ built | `src/eval/run_set.py --policies nearest line_ahead <prefix>:<path>` | `tests/test_eval.py` |
| Acceptance rows for training (speed incl. learning, masked actions, checkpoint reload) | ⬜ NOT RUN | `training_rows` in `scripts/acceptance.py` | filled by the training component |
| The training loop, network, worker setup, loader, entry script, hyper-parameter config | ⬜ to write | `src/agents/`, `scripts/`, `configs/` | — |

**Arrival checklist** (in this order; the checks fail until each step is done):
1. Code in `src/agents/`, entry script in `scripts/`; add the script's path to COMMANDER in `components.yaml`.
2. Remove `planned: true` from COMMANDER (`check_architecture.py` fails while the folder holds code and the flag is
   set) and trim its `depends_on` to the components the code really imports.
3. Hyper-parameters in a new config file loaded through ALMANAC (`load_config` / `read_config_file`); add the file to
   ALMANAC's paths and the numbers to `docs/knowledge/assumptions.md`.
4. One `LOADERS` line, e.g. `"ppo": "src.agents.<module>:<function>"`; the function returns
   `policy(obs, mask, fleet, rng) -> int64[26]`.
5. Fill `training_rows` in `scripts/acceptance.py` with a short training run.
6. COMMANDER's two docs, this section, `END_TO_END.md`, `SYSTEM_DESIGN.md` (`/component-docs`, `/docs-sync`); a §16
   decision row.
7. It is an architecture change (§7): rewrite the lock with that decision id
   (`check_architecture.py --write-lock --decision Dnnn`) and add the PR label `architecture-change`.

Rules the training code must follow (they keep it replaceable):

1. Create worker processes only after `single_threaded_workers()`, and under `if __name__ == "__main__":` on Windows.
2. Read every hyper-parameter from a config file through ALMANAC and save it with `new_run_dir` (hard rule 3).
3. Train on `split="train"` only. Save the model inside the run folder, and evaluate it with `run_set` on the
   **validation** set, baselines next to it (hard rule 2). The test set stays behind `--final`.
4. Import nothing from `src/units`, `src/fire` or `src/mapprep`: the learner sees observations, masks and rewards
   only. `check_architecture.py` enforces this (`commander.depends_on` = afterburner, almanac, arena, logbook, pact).
5. Do not change observation, action or reward shapes for the learner's convenience: wrap them inside COMMANDER, or
   go through `/contract-change`.

The stack declared for it is the `rl` extra in `pyproject.toml` (PyTorch with CUDA, Stable-Baselines3, sb3-contrib,
TensorBoard). It is not installed by default (`uv sync --extra rl`) and nothing in the repository imports it today.
Measured lessons from the removed code: [COMMANDER technical page](components/commander/TECHNICAL.md) §Performance.

## 5. What was removed, and what was deliberately left alone

**Removed (D168), on the team's request:** all training code, so the training component starts from a clean slot
(§4): RELAY (`relay.py`, `relay_batch.py`, `compact_obs.py`), the smoke-test network and PPO loader (`features.py`,
`policy.py`), `ppo_smoke.py`, `ppo_throughput_check.py`, `relay_barrier.py` and their tests; the code stays in commit
`ef67fee`. Also unused code found on the way: two fire-engine methods nothing called (`effective_wind_ft_min`,
`burning_mask`), per-unit direct / indirect water minutes that were counted but never read, and an unused env attribute
and script argument.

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

## 7. Changing the architecture on purpose (D169)

Code fits the architecture, not the other way round (`/architecture-guard`). When the team decides that the
architecture itself must change (a new public name, a new path between components, a registry edit), follow
`/architecture-change`: tell the team first, log a §16 decision, change code and registry, rewrite the lock with
`uv run python scripts/check_architecture.py --write-lock --decision Dnnn` (refused without that §16 id), update the
docs, and open the PR with the human-applied label `architecture-change` ("PR checks / Team rules" requires both).
COMMANDER's arrival (§4) is such a change: it holds code, drops `planned: true` and gains a public interface.

## 6. Keeping this page true
`/system-design` after a structural change; `uv run python scripts/check_architecture.py` and
`scripts/check_component_docs.py` (both also run as tests).
