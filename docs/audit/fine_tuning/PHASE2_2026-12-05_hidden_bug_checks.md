# Fine-tune Phase 2, 2026-12-05: hidden-bug checks on the 72 h run (seed 1)

**Plan:** [`../PLAN_FINETUNE_2026-12-05.md`](../PLAN_FINETUNE_2026-12-05.md) §2 Phase 2 (D230, proposed).
**Model:** `full_3366240` (PPO best, chosen on val-v2). **Set:** val-v2, 60 fires. **Code:** sim-v3 worktree at
`2e1cadb` (`config_hash ed3679a7f49d`), the code the model was trained on.
**Machine:** i7-13650HX, 16 GB, RTX 4050 (Charbel's laptop). No PPO training was run; check 4 rebuilt the BC clone
(1 min of supervised fitting on the GPU) and fitted 3 diagnostic variants of it.
**Order:** check 4 first, as asked; then 3, 1 and 2.

## 0. Verdict

| # | check | result | bug? |
|---|---|---|---|
| 4 | BC-only score | **−1.437**, nearest −1.085: paired **−0.35 (95 % CI −0.55 … −0.15)**, worse on 45 of 60 fires | no bug: a weak clone (§1) |
| 3 | training vs evaluation observation | **identical bit for bit** (grid, vec, mask, minute, model action and value; reward = scale × env reward) | no |
| 1 | action masks at `predict()` | passed on every path; **0 masked picks** in 210,483 choice dimensions; the unmasked arg-max is **never** a forbidden order | no |
| 2 | deterministic vs stochastic | stochastic **−0.11 (CI −0.31 … +0.09)** vs deterministic; no stochastic advantage | no |

**No bug in evaluation or training code. Nothing was fixed, so best and final were not re-scored** (the deterministic
play of `full_3366240` reproduces the validation report's per-fire returns exactly, max difference 0.0).

**Where the gap to nearest comes from:** the behaviour-cloned start. The clone is already 0.35 below nearest. PPO
recovered about half of that (+0.16 over the clone, CI −0.18 … +0.50) and stayed below nearest. The clone is weak
because the network does not learn nearest's choice of sector for each unit: without the "keep the current sector"
bonus it gets the sector right only 55 % of the time; with the bonus (the run) it gets 88 %, almost entirely by
leaving units where they are. **This changes the Phase 3 design** (§5).

## 1. Check 4: the BC-only model (done first)

### 1.1 Rebuilding the clone exactly
π_BC was never saved: `_BCAnchoredPPO` keeps it in memory only (`_excluded_save_params`). It was rebuilt with the
run's own pieces: the training section of the run's `config.yaml`, seed 1, the first stage (calm), **10 workers**
(the training PC had 12 CPUs, reserve 2), then the same `collect_demonstrations` → measured scale → `_split_holdout` →
`_fit` (8 epochs, early stopping on the held-out loss).

| | the run (2026-11-25) | rebuilt (2026-12-05) |
|---|---|---|
| samples / episodes / teacher refused | 12,000 / 238 / 0 | 12,000 / 238 / 0 (same count at every 10 % mark) |
| reward scale | 0.4575 (std 2.186) | 0.4575 (std 2.186) |
| epoch 1 actor / held-out loss | 9.777 / 7.651 | 9.776 / 7.660 |
| epoch 8 actor / held-out loss | 6.062 / 6.656 | 6.062 / 6.714 |
| per-dimension agreement | 0.943 | 0.943 |

The demonstrations are reproduced exactly; the fit differs only by GPU float noise (another GPU). The rebuilt clone is
the run's clone for every purpose below.
Folder: `experiments/20261205-1600_phase2_bc_only/` (`bc_only.zip`, `bc.json`, `agreement.json`, `slots.csv`,
the script).

### 1.2 Score on val-v2 (60 fires, `validate_training.py`, same settings as the validation report)

| policy | mean return | burned ha | order changes | dist. order → fire | drops (on fire) | crews caught | first work (min) |
|---|---|---|---|---|---|---|---|
| nearest | **−1.085** | 28.5 | 21.6 % | 393 m | 14.8 (3.9) | 0.03 | 22.8 |
| PPO best `full_3366240` | −1.276 | 30.7 | 9.9 % | 431 m | 19.2 (3.9) | 0.02 | 26.7 |
| **BC-only clone** | **−1.437** | 33.0 | 12.5 % | 405 m | 21.5 (5.2) | 0.08 | 21.9 |
| do-nothing | −2.645 | | | | | | |

Paired, 95 % CI (t over fires):

| comparison | all 60 | calm (22) | windy (19) | full (19) | better / worse fires |
|---|---|---|---|---|---|
| BC-only − nearest | **−0.352 (−0.551 … −0.152)** | −0.06 (−0.20 … +0.07) | −0.59 (−1.15 … −0.02) | −0.45 (−0.72 … −0.19) | 8 / 45 |
| PPO best − BC-only | +0.160 (−0.178 … +0.498) | −0.07 (−0.27 … +0.12) | +0.39 (−0.68 … +1.45) | +0.21 (−0.10 … +0.51) | 24 / 31 |
| BC-only − do-nothing | +1.209 (+0.757 … +1.661) | +0.90 | +1.60 | +1.18 | 54 / 4 |

This answers the plan's open question (D-1): the earliest checkpoints scored about −1.45 because **the clone itself
scores −1.44**. Training and evaluation do not differ (check 3). The 72 h run started 0.35 below nearest, not at
nearest.

### 1.3 Why the clone is far below nearest
`bc.json`'s **0.943 "per-order agreement" counts all 26 action dimensions**, including absent slots (masked to one
no-op, always agreeing) and the mode dimensions. Whole-action agreement in the same file is 0.465. On the held-out
episodes (1,200 decisions, never trained on), counting only slots with a real choice:

| unit type | slot-decisions | mode agrees | sector agrees | wrong sector is adjacent | teacher keeps current sector | clone keeps | clone keeps when the teacher **moves** |
|---|---|---|---|---|---|---|---|
| helicopter | 3,600 | 100 % | 83.1 % | 97 % | 82.5 % | 97.8 % | 87.6 % |
| engine | 4,800 | 100 % | 87.6 % | 92 % | 87.6 % | 96.8 % | 81.7 % |
| hand crew | 3,600 | 100 % | 94.3 % | 97 % | 93.4 % | 97.6 % | 66.2 % |
| drone | 3,600 | 100 % | 87.8 % | 84 % | 87.4 % | 97.2 % | 82.8 % |
| **all** | 15,600 | **100 %** | **88.2 %** | 92 % | 87.7 % | **97.3 %** | **82.0 %** |

Whole action (all 26 dims) on held-out: **42.2 %**.

- **Modes are never the problem:** nearest always picks the work mode of each type (DROP, ATTACK, LINE, SCAN) or the
  stand-down mode where the mask forces it. The clone copies that perfectly.
- **All the error is the sector, and it is one pattern.** Of the 1,914 slot-decisions where nearest **moves** a unit
  to a new sector, the clone follows in **145 (7.6 %)**, keeps the old sector in 1,569 (82 %) and picks a third sector
  in 200. Where nearest keeps the unit, the clone keeps it too (99.4 %). The 88 % sector agreement is almost
  entirely "don't move". On val-v2 it changes 12.5 % of orders per decision, against nearest's 21.6 %. It stays on a
  sector the fire has left.
- **Order and observation mapping are right:** the vec decoding of the current sector (`sector / 63`, the same
  `_current_orders` the policy uses) matches the env, modes are 100 %, and 92 % of the wrong sectors are adjacent to
  the right one. A mapping bug would scatter errors, not put them next door.

### 1.4 Cause: the keep bonus hides a network that does not learn the targeting (diagnostic refit)
The policy adds a learned "keep the current sector" bonus per slot to the sector logits (D209, start value **+4.0**).
Its weights barely moved: 3.9 after BC, 3.8 at `full_3366240`, 3.8 in the final model. Two candidate causes: the
bonus is too strong, or BC stopped too early (the held-out loss was still falling at epoch 8, the last one). Tested
on the **same** demonstrations, same initial weights, four fits (`experiments/20261205-1700_phase2_bc_refit/`):

| variant | best epoch (early stop) | held-out loss | sector agree (present) | follows a teacher move | moves when the teacher stays | whole action | val-v2 return | vs the run's clone (paired) |
|---|---|---|---|---|---|---|---|---|
| A keep 4.0, ≤ 8 epochs (= the run) | 8 | 6.71 | 0.882 | 0.076 | 0.006 | 0.422 | (−1.437) | — |
| B keep 4.0, ≤ 40 epochs | 18 | 6.58 | 0.886 | 0.298 | 0.032 | 0.410 | −1.444 | −0.01 (−0.28 … +0.27) |
| C keep 0.0, ≤ 8 epochs | 8 | 16.82 | 0.554 | 0.296 | 0.410 | 0.073 | not scored | |
| D keep 0.0, ≤ 40 epochs | 9 | 16.61 | 0.561 | 0.292 | 0.401 | 0.067 | −1.649 | −0.21 (−0.54 … +0.11) |

- **More epochs:** B overfits after epoch ~18 (training loss 6 → 2.8, held-out loss back up to 10.6 by epoch 37).
  238 episodes are too few for the network to learn nearest's targeting. B follows moves four times more often, and
  plays the same (−1.444).
- **No bonus:** the network alone gets the sector right only 55 % of the time and moves units 40 % of the time when
  nearest keeps them. It plays worse (−1.649).
- So the bonus is not the cause; it hides the cause. **SectorCNN + MLP, fitted on 12,000 samples, does not learn
  "the sector of the burning cell nearest to this unit"**, a per-unit spatial arg-min. The bonus turns that
  uncertainty into "stay where you are", which is right 88 % of the time and wrong exactly when the fire moves.
- What would likely help (proposals, not done; each is training work for the team to choose):
  1. **DAgger:** nearest can label *any* state for free, so collect states the clone itself visits, label them with
     nearest, refit, repeat. This attacks compounding errors directly, needs no new code outside COMMANDER's private
     BC path, and the data grows without new teacher episodes.
  2. **Many more demonstrations** (e.g. 100 k instead of 12 k: ~45 min of collection with 10 workers, ~13 GB as
     uint8, so in chunks).
  3. A **per-slot sector head** (each slot's sector logits computed from per-sector features and the unit's
     position) would make the targeting easy to learn, but it changes the network: an architecture decision
     (`/architecture-change`), not for this plan.

## 2. Check 3: training vs evaluation observation, same fire and same minute
Script `obs_parity.py` (`experiments/20261205-1600_phase2_obs_parity/`). Three val-v2 fires on **train** tiles (the
training env can only open those): `val_chouf_01_00_v2` (72 decisions), `val_akkar_01_00_v2` (2),
`val_akkar_01_09_v2` (9). For each:
- the **training stack** `_make_venv(stage overrides, 2 workers)` = SubprocVecEnv → VecMonitor → reward scale (the
  72 h run's wrappers), worker 0 reset onto the fire;
- the **evaluation env** `WildfireEnv(split="train", map_source="tiles")` + `reset(seed=sim_seed, options={"spec"})`,
  as `validate_training.py` and `run_set` do.

Both play nearest's orders in lockstep. Stages: calm (BC + first PPO stage) and full.

| compared at every decision | calm | full |
|---|---|---|
| fleet | same | same |
| reset observation | identical | identical |
| grid `float32[14,96,96]` | identical (max diff 0.0) | identical |
| vec `float32[208]` (time, night, wind + forecast, moisture, unit blocks) | identical | identical |
| action mask | identical (83/83) | identical (83/83) |
| sim minute (decision interval) | identical | identical |
| reward | training = 0.4575 × eval (relative error ≤ 2e-16) | same |
| `full_3366240` action / value on each observation | identical / diff 0.0 | identical / diff 0.0 |
| episode end | same decision | same decision |

There is no observation normalisation (no VecNormalize), and no dtype change through the vector env (float32 both
ways). The stage only changes how scenarios are **drawn**; a frozen spec replays the same fire in both. The reward
scale is the only training-side difference, and it is a constant.
**Limit:** 3 fires × 2 stages, 83 decisions per stage; two of the three fires go out early. Val tiles cannot be
opened by a training env, so their parity is by construction (same class, same code path), not measured.

## 3. Check 1: action masks
- **Code:** every evaluation path calls the policy with `env.action_masks()` of the current decision:
  `src/eval/run_set.py:63`, `scripts/validate_training.py:145`, `scripts/record_validation_replays.py:46`,
  `src/server/live.py:93`, the in-training eval `src/agents/train.py:322/374`. The loader passes it on:
  `model.predict(obs, action_masks=mask, deterministic=True)` (`src/agents/loader.py:68`). In training the masks
  come from the same `env.action_masks()` through `get_action_masks(venv)`; the bit-for-bit mask parity in §2
  confirms it.
- **Counted at evaluation** (`play_modes.py`, 60 fires × 4 plays = 240 episodes):
  - masked picks taken: **0** of 210,483 choice dimensions (dims where the mask allows more than one option);
  - dims where the **unmasked** arg-max would have been a forbidden order: **0** (deterministic play, 52,630 choice
    dims). The policy has learned the masks; the mask is a safety net here, not a crutch.
- Training: 0 masked actions of 6.22 M (`training_check.json`, already in the validation report).

## 4. Check 2: deterministic vs stochastic play
`play_modes.py` (`experiments/20261205-1640_phase2_det_vs_stochastic/`). Each fire played deterministically (the
loader's call) and 3 times with sampled actions, torch seeded per (fire, sample) so every episode is reproducible.

| | mean return (60 fires) |
|---|---|
| deterministic | −1.276 (= the validation report, every fire to the last digit) |
| sample 1 / 2 / 3 | −1.367 / −1.399 / −1.389 |
| mean of the 3 samples | −1.385 |

| paired, 95 % CI | all | calm | windy | full | better / worse |
|---|---|---|---|---|---|
| mean of samples − deterministic | **−0.109 (−0.306 … +0.089)** | −0.001 | −0.32 (−0.97 … +0.33) | −0.02 (−0.09 … +0.04) | 6 / 8 |
| each sample − deterministic | −0.09, −0.12, −0.11 (all CIs include 0) | | | | |

- **No stochastic advantage**, so the arg-max policy is not badly calibrated. The point estimate favours
  deterministic play, and the windy band carries the noise.
- On **46 of 60 fires** the deterministic play and all 3 samples give exactly the same return; the per-fire spread
  across samples averages 0.025. Sampling rarely changes an order that matters, which fits the strong keep bonus
  (§1.4).
- Evaluation stays deterministic, as it was.

## 5. What this means for Phase 3 (recommendation; the team decides)
1. **The BC-KL anchor in V1–V3 anchors to a policy that is worse than the start.** The clone scores −1.44; the start
   model `full_3366240` scores −1.28. A KL penalty towards the clone (β 0.1 or 0.3) pulls the fine-tune back towards
   the weaker policy. Options:
   - (a) **Anchor to the start model instead:** the same KL code with π_ref = `full_3366240`. It keeps the fine-tune
     from forgetting what it has, without pulling it towards the clone. **Recommended.**
   - (b) Keep the clone anchor as specified and report it, knowing it may cost return.
   - (c) Rebuild a better clone first (DAgger, §1.4); that is more than the ~4 h Phase 3 budget.
2. **The keep bonus (~3.8) is part of every model.** A fine-tune at lr 1e-4 will not move it much either. Whether to
   touch it is a network decision, not a fine-tune setting; it is left as is.
3. **The size of the effect we can hope for:** PPO's whole 72 h gain over the clone was +0.16 (CI crossing 0). A
   75-min variant (~2 % of that run) is unlikely to show a detectable change on 60 fires (plan §2, "Size"). The
   decision rule in the plan stands: if no variant's paired CI lower bound beats −0.05, the night goes elsewhere. With
   this result, **"elsewhere" should include a better clone (DAgger) as a candidate**, next to seed 0 / a second
   seed.

## 6. Phase 4 note (planned, not built)
As asked: the overnight run must checkpoint about every 30 min and restart itself from the last checkpoint after a
crash (the intermittent `FireGrid._spotting` access violation). Written into the plan as
[`PLAN_FINETUNE §Update 2026-12-05`](../PLAN_FINETUNE_2026-12-05.md#update-2026-12-05-phase-4-must-survive-a-crash-planned-not-built).
In short:
- a checkpoint every ~45,000 decisions (🔴, from the measured 25 decisions/s), written to a temporary name and then
  renamed;
- π_BC (or the anchor model) saved once, next to the checkpoints;
- an outer supervisor relaunches on a non-zero exit (0xC0000005), at most 5 times, and gives up on two crashes within
  10 min;
- the restarts are logged in `restarts.json`;
- tested by killing a 10-min smoke run by hand;
- SENTRY does not restart today, so where the supervisor lives is decided with `/architecture-guard` first.

## 7. Files (local, `experiments/` is never pushed)
| folder | what |
|---|---|
| `experiments/20261205-1600_phase2_bc_only/` | rebuilt clone `bc_only.zip` + `model_meta.json`, `bc.json`, held-out `agreement.json`, `slots.csv`, `rebuild_bc.py`, config/seed/commit/sim |
| `experiments/20261205-1630_phase2_val_v2_bc_only/` | BC-only on val-v2 (`episodes.csv`, `summary.json`, `caught.csv`) |
| `experiments/20261205-1600_phase2_obs_parity/` | `obs_parity.json`, `obs_parity.py` |
| `experiments/20261205-1640_phase2_det_vs_stochastic/` | `plays.csv` (240 episodes), `analysis.json`, `play_modes.py`, `analyze.py` |
| `experiments/20261205-1700_phase2_bc_refit/` | variants A–D (`bc.zip`, `bc_history.json`), `refit.json`, `refit_bc.py` |
| `experiments/20261205-1715_phase2_val_v2_bc_refit_{B,D}/` | B and D on val-v2 (light mode) |

The diagnostic scripts use COMMANDER's private training helpers (`_make_venv`, `_build_model`, `_fit`, ...). That is
why they live in `experiments/` next to their results and not in `scripts/`. No code in `src/`, `scripts/` or
`configs/` changed in this phase.

**Timing:** about 50 min of machine time. Rebuilding the clone: 6.5 min. Each val-v2 scoring: 1 min. The 240
deterministic and stochastic plays: 4.5 min. The four refits: 15 min. The observation parity: 3 min.

## 8. Next (Phase 3, waits for the team's OK)
Decide the anchor (§5.1: (a) start model, recommended; (b) the clone as specified; (c) a better clone first). Then the
three ~75-min variants and the `ppo_lookahead` commander as planned.
