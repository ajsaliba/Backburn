# SIM-V2 Phase S: PPO smoke test (2026-10-22)

**Branch:** `fix/simv2-physics-close` · **Machine:** i7-13650HX (14 cores) / RTX 4050 Laptop 6 GB / 16 GB, Windows 11, on AC power
**Code commit of the run:** `7928d3e` (clean tree) · **Config hash:** `9732ab8839b3` · `sim_version` 1
**Run:** `experiments/20261022-0945_ppo_smoke` (config, seed 0, commit, hyperparameters, TensorBoard, `smoke_report.json`;
the checkpoint `.zip` is gitignored) · **Val eval:** `experiments/20261022-1009_eval_val_ppo_smoke`

This is a **pipeline check, not a result**. 100k decisions is ~5 % of one planned training run.

## 1. What was done
1. `scripts/ppo_smoke.py`: MaskablePPO (sb3-contrib) on `WildfireEnv`, 10 `SubprocVecEnv` workers on the **train**
   split (seeds 1000–1009), 100k decisions (102,400 = 40 rollouts × 10 workers × 256 steps), on the GPU.
2. `src/agents/features.py` `GridVecExtractor`: SB3's default would flatten the 14×128×128 float grid into an MLP
   (~15 M parameters, no notion of "nearby"). Instead: 4 stride-2 convolutions down to 8×8 (one value per command
   sector) → 256, plus the status vector → 64. Policy and value heads [256]. 1.43 M parameters. Proposed **D71**.
3. `src/eval/run_set.py` `evaluate(..., extra_policies=, label=)`: a trained model runs on the frozen VALIDATION set
   next to the baselines through the same harness (default behaviour unchanged).
4. A timing breakdown (scratch script, not committed) to find where the training time goes (§2.3).
5. Phase 1b team decisions applied: `benchmark.py` prints both 10-worker numbers; timber-backing side effect stated
   as limitation L5; Phase 1b figures regenerated with the real config hash by the new `scripts/figure_phase1b.py`.

## 2. Numbers (2026-10-22, i7-13650HX + RTX 4050, AC)

### 2.1 The five checks
| Check | Result |
|---|---|
| Masks respected (counted BEFORE the env's own fallback could hide a bad action) | **0 masked actions** in 102,400 decisions ✅ |
| TensorBoard: rewards, episode lengths, our outcome counters | `rollout/ep_rew_mean`, `ep_len_mean`, `episode/{burned_ha, value_lost, flight_min, crews_caught, fire_out}`, `smoke/masked_actions_total` ✅ |
| Checkpoint save → reload | identical weights, identical deterministic actions on 5 fresh steps ✅ |
| Eval on the validation set (never test) next to baselines 1–3 | ran, 60 scenarios each ✅ |
| Experiment folder: config + seed + commit | ✅ (`7928d3e`, not "+dirty") |

### 2.2 Speed and GPU
| | Value | Budget / note |
|---|---|---|
| **Training throughput incl. learning** | **73.5 decisions/s** (1,392 s for 102,400) | ≥ 300 ❌ (4× short) |
| Time for 2 M decisions at that speed | **7.6 h** | budget assumed ≈ 2 h |
| Worker start-up | 14.7 s | |
| GPU memory, torch peak | 1,527 MiB of 6 GB | fits; room for a bigger net or batch |
| GPU utilisation (nvidia-smi every 2 s) | mean 27 %, max 100 % | the GPU waits most of the time |
| `benchmark.py` same day (1 run): fire / env / 10 workers | 1,044 steps/s · 61.6 dec/s · **278.8 slowest-worker / 341.7 busy-worker** | ✅ / ✅ / see below |

### 2.3 Where the time goes (one PPO round = 2,560 decisions, 10 workers)
| Part | Seconds | Measured how |
|---|---|---|
| Env stepping through `SubprocVecEnv` (lock-step) | ~17 | random valid actions, no policy: **153 dec/s** |
| Policy forward pass (`predict`, obs → GPU) | ~11 | with the trained policy: 96.5 dec/s; `predict` = 42 % of rollout time |
| PPO update (4 epochs × 5 batches of 512) | ~9 | 9.6 / 8.0 s between rollouts |
| **Total** | **~37** | 2,560 / 37 ≈ 69 dec/s, matches the 73.5 measured |

**Reading.** The env alone, through `SubprocVecEnv`, is 153 dec/s, not the 279–342 of the process-pool benchmark.
`SubprocVecEnv` steps all 10 workers in lock-step, so every step waits for the slowest worker (a big fire costs more
than a small one), and every step pipes 10 observations of 917 KB plus a second round-trip for the action masks.
On top of that come the policy forward pass and the update, which do not overlap with env stepping in SB3. **So
neither benchmark number predicts training; this one does.** (An older check, `scripts/ppo_throughput_check.py`
with SB3's default flattening MLP on the sim-v1-era env, gave 98 dec/s; the env is slower now and the policy differs.) The 42 % share of `predict` is larger than a 1.4 M
parameter CNN needs on a GPU; a likely cause is the main process competing with 10 workers for CPU threads, but
that is a hypothesis, not measured.

### 2.4 Learning signals (TensorBoard, first → last of 40 rollouts)
| Signal | First → last | What it says |
|---|---|---|
| `train/explained_variance` | 0.01 → **0.86** | the value function learns to predict the losses |
| `train/entropy_loss` | −28.74 → −28.35 | the policy is still almost uniform (random), as expected at 100k |
| `rollout/ep_rew_mean` | −18.7 … −17.4 (noisy, no trend) | no policy improvement yet |
| `train/approx_kl` / `clip_fraction` | 0.023–0.037 / 0.14–0.22 | updates on the large side for lr 3e-4; note for the learning brief |
| `train/value_loss` | 38–64 | returns are not normalised; note for the learning brief |
| Episodes finished | 1,524 (mean 66 decisions) | mean burned 346 ha, 9 % fires out, 0.01 crews caught |

### 2.5 Validation set (60 scenarios, deterministic PPO, paired against do-nothing)
| Policy | Value lost (mean, 95 % CI) | Burned ha | Fires out | Paired value lost vs do-nothing |
|---|---|---|---|---|
| do-nothing | 12,650 [7,008, 18,825] | 228 | 1.7 % | – |
| random | 12,654 [7,034, 18,840] | 229 | 1.7 % | +5 [−207, +204] (no difference) |
| nearest-flames | 11,580 [6,049, 17,741] | 203 | 35 % | **−1,070 [−1,690, −523]**, better in 83 % |
| **ppo_smoke (100k)** | 12,628 [7,006, 18,742] | 228 | 1.7 % | −22 [−96, +37] (no difference) |

As expected after 100k decisions with an almost-uniform policy: **PPO = do-nothing**. This only shows the eval
path works; it says nothing about what PPO can learn.

## 3. Tests
**181 passed · 13 skipped (C++ parity, D59) · 3 xfailed (L/B > 4, accepted D68) · 0 failed.** `ruff check` clean,
contract in sync. No new tests: the smoke script checks itself (masks, checkpoint) and is not part of the suite
(it needs `--extra rl` and a GPU and takes ~25 min).

## 4. Problems found
- **No bugs in the pipeline.** Masks, logging, checkpoints and eval worked on the first full run.
- **Throughput is 4× below the budget** (§2.2–2.3). This is the main finding.
- **`uv sync --extra rl` alone uninstalls the `gis` extras** (rasterio etc.). Use `uv sync --extra rl --extra gis`.
- A single benchmark run gave env 61.6 dec/s vs the 3-run mean 73.6 two days ago: laptop noise (±15 %), one run only.
- The nvidia-smi memory peak (4.7 GB) includes another app that already used ~1 GB before the run; the torch peak
  (1.5 GB) is the real number.

## 5. Decisions for the team
1. **Training throughput 73.5 dec/s (7.6 h per 2 M decisions).** Options:
   - (a) Accept it and plan around it: one 2 M run per laptop per night, two laptops. Five seeds of one configuration
     ≈ 3 nights. Tight but possible before Nov 22 if the number of configurations stays small.
   - (b) PPO-side speed work, no physics change, half a day, each change measured alone: main-process torch threads,
     more workers (the CPU has 14 cores), rollout length / epochs, how masks and observations cross the pipes.
     Ceiling: the env through `SubprocVecEnv` is 153 dec/s, so (b) can give at most ~2×.
   - (c) Speed up the env (Numba for the spread step). Not allowed without your OK (decision 2026-10-22: no Numba);
     only worth asking if (b) ends at the 153 ceiling and 7.6 h/2 M is still too slow.
   **Recommendation: (b), at the start of the learning phase (after the Oct 28 freeze), then (a) with whatever speed
   (b) reaches.** It does not touch the frozen environment and fits in the learning-phase plan. Re-measure after
   Phase 2, because a bigger simulation window makes each env step more expensive.
2. **D71 (smoke-test network + hyperparameters):** keep it `proposed` as a placeholder until the learning brief
   (recommended), or mark it ✅ now as the starting point of the learning phase.
3. **Budget wording in PROJECT.md §15:** the "≥ 300 aggregate (→ 2 M ≈ 2 h)" line was written for the process-pool
   benchmark. Recommend keeping 300 as the target but measuring it with the PPO smoke test from now on (marked ❌
   today), so the number means what training sees.

## 6. Schedule
**On time.** Phase S took one morning (run 25 min training + 2 min eval, then the breakdown). Next: Phase 2 (window),
Oct 22–23, then 4 → 5 → (3, 4b) → 6 freeze Oct 27–28.

## 7. Images
None new for Phase S (results are tables; TensorBoard logs are in the run folder: `uv run tensorboard --logdir
experiments/20261022-0945_ppo_smoke/tb`). The Phase 1b figures `phase1b_final_*.png` were regenerated with the real
config hash `9732ab8839b3`; their numbers did not change (177/5/189, 470/13/365, 1,116/1,196/634).

## 8. Docs
| Doc | Updated? |
|---|---|
| `docs/log/STATUS.md` | ✅ Phase S done, next = Phase 2, open decisions |
| `docs/log/WORKLOG.md` | ✅ one line per commit/result |
| `docs/JOURNAL.md` | ✅ Phase S entry |
| `docs/REPORT_NOTES.md` | ✅ §4.5 speed, §5.3 smoke network, §9 L5 + training speed, §10 lesson, Q&A (why so slow) |
| `PROJECT.md` §16 / §15 / §8.1 | ✅ D71 proposed; D67 side effect + L5 ✅ team; open-question (3) closed with the Phase S number; §15 speeds |
| `docs/knowledge/assumptions.md` | ✅ smoke-test hyperparameters (🔴 placeholders) |
| `docs/knowledge/implementation-decisions.md` | ✅ D71, L5 |
| `docs/how-env-works.md` | ✅ speed paragraph (the old "PPO ~98 dec/s, learning is the bottleneck" was stale and wrong) |
| `docs/how-eval-works.md` | ✅ `evaluate(extra_policies=, label=)`; §8 speed table (benchmark two numbers, smoke test row; the old "2 M ≈ 5.7 h" was stale) |
| `docs/ARCHITECTURE.md` | ✅ §7 measured performance (was stale: 213 dec/s, PPO 98) |
| `docs/USER_GUIDE.md` | ✅ smoke-test and figure commands, `--extra rl --extra gis` |
| `README.md` | ✅ "where the project stands" (was stale: still said Phase 1 / 213 dec/s); test count unchanged (197) |
| `docs/how-fire-works.md` | not needed (no physics change) |
| `docs/how-units-work.md`, `how-maps-work.md`, `how-viewer-works.md`, `how-unreal-works.md`, `how-ci-works.md` | not needed (not touched) |
| `src/env/CLAUDE.md`, `src/fire/CLAUDE.md` | not needed (budget line still correct; no env/fire change) |
| `docs/how-agents-works.md` | does not exist; not written yet on purpose: the real agent comes with the learning brief (the smoke network is documented in its docstring + D71) |

## 9. Git
Branch `fix/simv2-physics-close` on top of `main` @ `5038707`: Phase 1b commits (`479f95f`, `88c7a30`, `5027538`,
`175f835`, `70a6d70`), then `7928d3e` Phase S code, `4f136ad` sync report, and the Phase S docs/decisions commit.
Pushed on the user's OK (2026-10-22); the user opens the PR.
