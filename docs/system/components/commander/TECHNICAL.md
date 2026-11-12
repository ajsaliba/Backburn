# COMMANDER — technical reference

`src/agents/features.py` · `scripts/ppo_smoke.py` · `scripts/ppo_throughput_check.py` · owner **A** · decisions D71
(smoke-test network), D77 (speed defaults) · `--extra rl` (PyTorch + CUDA, SB3, sb3-contrib) · checked against
`perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** the policy network (`GridVecExtractor` + MaskablePPO actor/critic heads), training loop (today: the smoke
test), checkpoints, evaluation hook (a `policy(obs, masks, fleet, rng)` function for VERDICT).
**Does not:** step environments or move data between processes (RELAY); define observation shapes (PACT).

## Code map
| File | Role |
|---|---|
| `src/agents/features.py` | `GridVecExtractor`: CNN over `14×n×n` (n = 96 at W 192) → 64×8×8 (one cell per sector) → 256; vec → 64; output 320 |
| `scripts/ppo_smoke.py` | MaskablePPO smoke test: masks respected, TensorBoard, checkpoint reload, val-set eval next to baselines, decisions/s incl. learning |
| `scripts/ppo_throughput_check.py` | short throughput probe |
| `src/agents/compact_obs.py` | (owned by RELAY) compact transport; `GridVecExtractor.grid()` rebuilds float32 on the GPU |

## Interfaces
| Interface | Contract |
|---|---|
| Input | `{"grid": f32[14,n,n], "vec": f32[208]}` or compact `{"grid_bin": u8[4,n,n], "grid_frac": f16[10,n,n], "vec"}` |
| Output | `MultiDiscrete(ACTION_NVEC)` logits (875) masked by `action_masks()` |
| Evaluation policy | `ppo_policy(obs, masks, fleet, rng) -> int[26]` passed to `run_set.evaluate(extra_policies=...)` |
| Hyper-parameters (smoke) | n_steps 256–512, batch 512, 4 epochs, lr 3e-4, γ 0.99, λ 0.95, ent 0.01, clip 0.2, `net_arch pi/vf [256]` |

## Diagrams
```mermaid
flowchart LR
  subgraph IN["observation"]
    GB["grid_bin u8[4,96,96]"]
    GF["grid_frac f16[10,96,96]"]
    V["vec f32[208]"]
  end
  GB --> RB["rebuild f32[14,96,96]<br/>(contract channel order, on GPU)"]
  GF --> RB
  RB --> C1["conv 5×5 s2 → 32×48×48"] --> C2["conv 3×3 s2 → 64×24×24"] --> C3["conv 3×3 s3 → 64×8×8<br/>(one cell per sector)"] --> C4["conv 3×3 s1 → 64×8×8"] --> FL["flatten 4,096 → 256"]
  V --> VL["linear → 64"]
  FL --> CAT["320 features"]
  VL --> CAT
  CAT --> PI["policy head 256 → 875 logits (masked)"]
  CAT --> VF["value head 256 → 1"]
```
The third convolution's stride equals the sector size in pixels, so each output cell reads exactly one sector.

```mermaid
sequenceDiagram
  participant L as MaskablePPO (learner, GPU)
  participant V as RELAY VecEnv (14 workers)
  participant B as rollout buffer (CPU RAM)
  loop n_steps per worker
    L->>V: get action masks (env_method)
    L->>L: forward pass, sample masked actions
    L->>V: step_async(actions) / step_wait()
    V-->>L: obs, rewards, dones, infos
    L->>B: store obs (compact dtypes), actions, log-probs, values
  end
  L->>L: GAE (γ 0.99, λ 0.95), 4 epochs of minibatch updates
```
One PPO iteration. Collection is bounded by the slowest worker; learning by the GPU.

## Data and state
Network weights (≈ 1–2 M parameters), optimizer state, rollout buffer (`n_steps × n_workers` observations in the
space's dtypes: ~1.5 GB compact vs ~3.5 GB float32 at 14 × 512 at W 192), TensorBoard logs and checkpoints in
`experiments/<run>/` (gitignored).

## Performance
Last end-to-end measurements (i7-13650HX + RTX 4050, compact obs, 4 torch threads, 14 workers, n_steps 512): 74.9
decisions/s incl. learning at W 192 (2026-10-22), **93.3 after Numba + pooled threat map (2026-10-24,
`docs/how-env-works.md` §Speed)**, when one env ran at 53–60 decisions/s and the learner set the pace. Since Batch 1 one
env runs at 13.5–18.4 decisions/s (2026-11-11), so the **env is the bottleneck again**; re-measure with
`uv run python scripts/ppo_smoke.py --window 192 --compact-obs --torch-threads 4 --workers 14 --n-steps 512`.
Not re-measured in this pass (PyTorch not installed on this laptop).

## Configuration
CLI flags of the smoke test; hyper-parameters written to `experiments/<run>/ppo_hyperparams.json`.

## Tests
`tests/test_agents.py` (skips without PyTorch); the smoke test's own checks (masked actions = 0, checkpoint same
weights + same actions).

## Change recipe
A trained model re-enters the system as a policy: `src/agents/policy.py` `model_policy(model)` (D164), reached with
`get_policy("ppo:<path>")`; a new algorithm = its loader there + one line in `LOADERS` (`src/policies.py`). Training
design and the rules for the training script: [`EXTENDING.md`](../../EXTENDING.md) §4.
New network → keep the sector-aligned stride; record hyper-parameters in the run folder; never report a result
without baselines next to it (rule 2); evaluation on the validation set only until the final report.

## Known limits and next steps
The real training script (curriculum, longer runs, behaviour-cloning warm start from `line_ahead`) is still to be
written; it should build its workers with RELAY (`make_training_venv`).
