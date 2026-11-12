# RELAY — technical reference

`src/agents/relay.py` · `src/agents/relay_batch.py` · `src/agents/compact_obs.py` · `src/parallel.py` ·
`scripts/relay_barrier.py` · owner **A** · decisions D77 (speed defaults), **D159 (this pass)** · checked against
`perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** build worker envs (`worker_factory`: ARENA → `CompactObs` → `MaskCheck`, seeded `1000 + rank`); build the
vectorised training env (`make_training_venv`: SB3 `SubprocVecEnv`, or batched workers with k envs per process);
one BLAS thread per worker; compact observation transport; masked-action counting; lockstep-cost measurement.
**Does not:** learn (COMMANDER); change env semantics (obs content, rewards, auto-reset rules are SB3's).

## Code map
| File | Role |
|---|---|
| `relay.py` | `MaskCheck`, `worker_factory(rank, overrides, compact=True, split="train")`, `make_training_venv(n_workers, overrides, compact, monitor, envs_per_worker=1)` |
| `relay_batch.py` | `batch_worker` (SB3-free worker loop for k envs), `split_evenly`, `make_batched_vec_env` (SB3 `VecEnv` adapter) |
| `compact_obs.py` | `CompactObs` wrapper: `grid` f32 → `grid_bin` u8[4] + `grid_frac` f16[10]; `compact()` for evaluation |
| `src/parallel.py` | `single_threaded_workers()` (OPENBLAS/OMP/MKL = 1 before workers start) |
| `scripts/relay_barrier.py` | measures step times, models lockstep efficiency for N workers / k envs per worker |
| `src/mapprep/catalog.py` `load_tiles` (ATLAS, used here) | per-process tile cache that makes k envs per process cheap (D159) |

## Interfaces
| Message (per worker step) | Size / cost (2026-11-11, W 192) |
|---|---|
| learner → worker: actions | `int64[26]` per env |
| worker → learner: obs | 505 KiB float32 / **217 KiB compact** per env |
| worker → learner: info | ~3 KiB (units list 1.6 KiB, decision log 0.9 KiB); ~1.1 ms to build |
| worker → learner: masks (`env_method("action_masks")`, a separate round trip) | 1 KiB, 0.1 ms + ~23 µs pipe round trip |
| pickling of a whole step payload | ~0.1 ms |
| batch protocol | `step`, `reset`, `env_method`, `get_attr`, `set_attr`, `is_wrapped`, `spaces`, `close`; replies are lists, one entry per env of the worker; addressed by global index in the adapter |

## Diagrams
```mermaid
flowchart LR
  subgraph L["learner process (GPU)"]
    PPO["MaskablePPO"] --> VM["VecMonitor"] --> VE["SubprocVecEnv (k = 1)<br/>or BatchedSubprocVecEnv (k > 1)"]
  end
  subgraph W1["worker process 1 (1 BLAS thread)"]
    E11["MaskCheck → CompactObs → ARENA"]
    E12["MaskCheck → CompactObs → ARENA"]
    TC1[("tile cache<br/>(shared)")]
    E11 -.-> TC1
    E12 -.-> TC1
  end
  subgraph WN["worker process N"]
    EN1["… k envs …"]
  end
  VE <-->|"pipe: k actions / k results per message"| W1
  VE <-->|pipe| WN
```
Deployment of one training run: one learner process, N worker processes, k envs each, tiles loaded once per process.

```mermaid
sequenceDiagram
  participant P as PPO (learner)
  participant V as BatchedSubprocVecEnv
  participant W as batch_worker (k envs)
  P->>V: env_method("action_masks")
  V->>W: ("env_method", local ids, "action_masks")
  W-->>V: [mask × k]
  P->>V: step_async(actions[N·k])
  V->>W: ("step", [action × k])
  loop each of the k envs, in turn
    W->>W: env.step → if done: terminal_observation, reset()
  end
  W-->>V: [(obs, reward, done, info, reset_info) × k]
  V-->>P: step_wait(): stacked obs, rewards, dones, infos
```
One vector step. The learner still waits for the slowest worker, but a worker's time is now a sum of k step times.

```mermaid
gantt
  title Lockstep barrier, 3 workers, one vector step (illustration of measured spread: p50 59 ms, p90 139 ms, reset ≈ 0.8 s)
  dateFormat X
  axisFormat %L ms
  section k = 1
  worker 1 busy :0, 60
  worker 1 idle :crit, 60, 800
  worker 2 busy :0, 140
  worker 2 idle :crit, 140, 800
  worker 3 (episode ended → reset) :0, 800
  section k = 4
  worker 1 (4 envs) :0, 900
  worker 2 (4 envs) :0, 1000
  worker 3 (4 envs, one reset) :0, 1150
```
With k = 1 most of the step is red idle time; with k = 4 every worker is busy most of the step.

## Data and state
Per worker process: k envs, the tile cache (one config), Numba code cache. Learner: rollout buffer in the
observation space's dtypes (compact halves it).

## Performance
**Measured 2026-11-11, i7-13650HX, W 192, nearest-flames, training tiles:**
- Payloads are not the bottleneck: a step's whole payload pickles in ~0.1 ms against a 60–150 ms env step; the extra
  mask round trip is ~23 µs. The info dict and the mask round trip were therefore left unchanged.
- Step-time spread (500 decisions, auto-reset folded in, 14 resets): mean 83 ms, p50 59 ms, p90 139 ms, max 843 ms.
- Memory per process: runtime 24 MB; first env 658 MB private; each extra env **~98 MB** with the tile cache (was
  ~312 MB without it: 4 envs 950 MB instead of 1,596 MB).
- Lockstep model (`scripts/relay_barrier.py --decisions 500 --cores 14`):

| Layout (workers × envs) | Efficiency | Decisions/s (model, env only) | RAM ≈ |
|---|---|---|---|
| 14 × 1 (before) | 0.30 | 49.9 | 9.2 GB |
| 21 × 1 (oversubscribed) | 0.38 | 63.5 | 13.8 GB |
| 14 × 2 | 0.37 | 63.0 (+26 %) | 10.6 GB |
| 10 × 4 | 0.51 | 61.1 (+22 %) | 9.5 GB |
| 14 × 4 | 0.47 | 79.4 (+59 %) | 13.3 GB |
The model ignores learning time, pipes and memory bandwidth; a noisier earlier run gave the same ranking
(14 × 4: 0.23 → 0.38). **Confirm on the training laptop** (needs `--extra rl`):
`uv run python scripts/ppo_smoke.py --window 192 --compact-obs --torch-threads 4 --workers 10 --envs-per-worker 4 --n-steps 128`
(n_steps divided by k keeps the rollout at 512 decisions per worker process, the D77 setting).

**Profiling loop** (used for every number in this pass): reset a `WildfireEnv(split="train")`, play 200 decisions with
`get_policy("nearest")` from seed 11 (reset with random seeds at episode ends) under `cProfile`, sort by `cumtime`.

## Configuration
CLI of `ppo_smoke.py`: `--workers`, `--envs-per-worker`, `--compact-obs`, `--n-steps`, `--torch-threads`. Environment:
BLAS thread variables (set by `single_threaded_workers`), `WILDFIRE_NUMBA`, `WILDFIRE_ROUTE_CACHE` (inherited).

## Tests
`tests/test_relay_batch.py` (worker protocol, auto-reset, index addressing, batched = direct stepping of real envs,
SB3 adapter = `SubprocVecEnv` when SB3 is installed), `tests/test_route_memo.py::test_relay_worker_sends_compact_observations`,
`tests/test_parallel.py`, `tests/test_agents.py`.

## Change recipe
Keep SB3's auto-reset semantics (`terminal_observation`, `TimeLimit.truncated`, `reset_infos`); a new command needs
both `batch_worker` and the adapter; re-run `relay_barrier.py` and the smoke test and record both here.

## Known limits and next steps
- Still synchronous: a fully asynchronous collector (workers never wait) would reach the "ideal async" column
  (~169 decisions/s in the model) but needs a different algorithm setup than SB3's PPO.
- A reset (~0.4–0.8 s) still lands inside one worker's step; preparing the next episode while waiting would hide it.
- The SB3 adapter was not run on this laptop (no PyTorch); its test runs where `--extra rl` is installed.
