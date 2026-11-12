# COMMANDER — technical reference (planned)

`src/agents/` (docstring-only `__init__.py`) · owner **A** · `planned: true` in `components.yaml` · decision D168
(training code removed, slot prepared, 2026-11-12) · stack declared but not installed by default: `--extra rl`
(PyTorch + CUDA, SB3, sb3-contrib, TensorBoard; `pyproject.toml`).

## Responsibilities
**Will do:** the training loop, its worker processes, the policy network, checkpoints, and one loader that turns a
checkpoint into a `Policy` (`src/policies.py`).
**Does not:** simulate (ARENA and below), define observation or action shapes (PACT), judge results (VERDICT), record
episodes (CHRONICLE).

## Code map
| Path | Role |
|---|---|
| `src/agents/__init__.py` | the slot: a docstring listing the seams below; no code |
| `scripts/` | the training entry script goes here when written (add its path to `components.yaml`) |
| `configs/` | its hyper-parameters go in a new config file loaded through ALMANAC (add it to ALMANAC's paths) |

## Interfaces
The seams it plugs into. All exist and are tested today.

| Seam | Where | Contract |
|---|---|---|
| Environment | `WildfireEnv(map_source="auto", split="train", config_overrides=...)` (`src/env/wildfire_env.py`) | Gymnasium; `obs = {"grid": f32[14,n,n], "vec": f32[208]}` (n = W/2); `action_space = MultiDiscrete(ACTION_NVEC)` (26 dims); `action_masks()` → flat bool[875]; 6 h limit → `truncated=True`, never `terminated` (`test_six_hour_limit_is_a_truncation_not_a_termination`) |
| Settings | `load_config(overrides)` (`src/config.py`) | every number from `configs/*.yaml`; overrides per run |
| Run folder | `new_run_dir(name, cfg, seed)` (`src/experiments.py`) | `experiments/<stamp>_<name>/` with config, seed, commit, sim version (hard rule 3); checkpoints inside it (gitignored) |
| Worker processes | `single_threaded_workers()` (`src/parallel.py`) | call before starting workers: one BLAS thread each, or ~10 workers exhaust the Windows commit limit |
| Model → policy | one line in `LOADERS` (`src/policies.py`): `"<prefix>": "src.agents.<module>:<function>"` | the function takes the checkpoint path and returns `policy(obs, mask, fleet, rng) -> int64[26]`; then `get_policy("<prefix>:<path>")` works in `run_set`, the live server and the recorder scripts (`test_a_trained_model_plugs_in_with_one_loader_line`) |
| Discount | `GAMMA = 0.99` (`src/contract.py`) | the contract's γ |

## Diagrams
```mermaid
flowchart LR
  CFG["configs/*.yaml + overrides<br/>(ALMANAC)"] --> RUN["new_run_dir<br/>(LOGBOOK)"]
  CFG --> ENVS["N × WildfireEnv(split='train')<br/>(ARENA, in worker processes)"]
  PAR["single_threaded_workers()<br/>(AFTERBURNER)"] --> ENVS
  ENVS -->|"obs, action_masks(), reward,<br/>terminated / truncated"| LEARN["training loop + network<br/>(COMMANDER, to write)"]
  LEARN -->|"MultiDiscrete actions"| ENVS
  LEARN -->|"checkpoint"| RUN
```
Training: everything left of the learner exists; the learner and its worker setup are the part to write.

```mermaid
flowchart LR
  CKPT["experiments/&lt;run&gt;/model"] --> LOADER["loader in src/agents/<br/>(to write)"]
  LOADER -->|"one LOADERS line"| GET["get_policy('&lt;prefix&gt;:&lt;path&gt;')<br/>(PACT)"]
  GET --> EVAL["run_set --set val<br/>(VERDICT, baselines next to it)"]
  GET --> REC["recording · live stream<br/>(CHRONICLE · BEACON)"]
```
After training: the model re-enters the system as a policy and is treated exactly like a rule baseline.

## Data and state
None today. When built: network weights, optimizer state, rollout buffer, logs and checkpoints in `experiments/<run>/`.

## Performance
Nothing to measure yet. Budget to meet (PROJECT.md §15, D89): **training ≥ 75 decisions/s incl. learning at W 192**,
reported with date and machine; the acceptance gate's training rows stay NOT RUN until then. One env runs at
13.5–18.4 decisions/s since Batch 1 (2026-11-11), so the env, not the learner, is likely to set the pace.

Lessons measured with the removed code (code in commit `ef67fee` if useful): one BLAS thread per worker is required on
16 GB Windows laptops; storing the 4 binary channels as uint8 and the other 10 as float16 cut the rollout buffer from
~3.5 GB to ~1.5 GB at 14 workers × 512 steps; several envs per worker process left fewer cores idle at the lockstep
barrier; a convolution whose stride equals the sector size lets each output cell read exactly one of the 64 sectors.

## Configuration
None yet. Hyper-parameters go in a config file loaded through ALMANAC and are saved in the run folder.

## Tests
`tests/test_architecture.py`: the slot is prepared and empty (`test_the_training_slot_is_prepared_but_empty`), a
planned component must drop the flag once it holds code, and a trained model plugs in with one loader line (fake model).
`tests/test_env.py`: masks, truncation, `check_env`.

## Change recipe
1. Write the training code in `src/agents/` and its entry script in `scripts/`; add the script's path to this
   component in `components.yaml`, remove `planned: true` (the architecture check fails until you do), and trim
   `depends_on` to what the code really imports.
2. Hyper-parameters in a config file through ALMANAC; every run through `new_run_dir`.
3. Add its loader to `LOADERS`; evaluate with `uv run python -m src.eval.run_set --set val --policies nearest line_ahead <prefix>:<path>`.
4. Fill the three training rows of `scripts/acceptance.py` (`training_rows`).
5. Update this page, `README.md` here, `EXTENDING.md` §4 and `END_TO_END.md` (`/component-docs`, `/docs-sync`).

## Known limits and next steps
Everything: the learning brief decides the algorithm, the network and the curriculum after the simulator freeze.
Loading a real checkpoint through `get_policy` has only been tested with a fake model.
