# Fine-tuning plan, 2026-12-05: from the 72 h sim-v3 run (seed 1) to a better commander

**Status:** plan, proposed (D230–D232, 🟡). Nothing in this file has been run yet. Written after the validation
report [`TRAINING_VALIDATION_2026-12-05.md`](TRAINING_VALIDATION_2026-12-05.md) and before any further training.
Per-phase results go to [`fine_tuning/`](fine_tuning/) (one detailed report per phase, checked by the team before the
next phase starts).

**Starting point (numbers from the validation report):**

| | val-v2 (60 fires) | test-v2 (60 fires, run once) |
|---|---|---|
| PPO best = `full_3366240` (3.37 M decisions, chosen on val-v2) | −1.276 | **−3.909** |
| PPO final (6.22 M) | −1.326 | −3.878 |
| nearest | −1.085 | −3.587 |
| line_ahead | −1.177 | −3.573 |
| do-nothing | −2.645 | −4.409 |
| paired best − nearest (95 % CI) | −0.19 (−0.47 … +0.05) | −0.32 (−0.79 … −0.04) |

PPO clearly beats doing nothing, random and the abstract-MDP policies, and is clearly below nearest where decisions
matter (winds < 6 m/s). The goal of this plan is to close that gap **if it can be closed**, and to report honestly
either way.

## 1. Diagnosis: three things that went wrong, and one thing to rule out first

### D-1 The policy drifted after the BC anchor ended
- The KL anchor towards the nearest clone (D226) fell from β 0.5 to 0 over the first 20 % of the run and reached 0 at
  1.24 M decisions.
- Right before it ended, the BC-KL term peaked at **0.47**: the policy was already pulling away from the clone.
- The 12-fire in-training eval had its best (−0.473) at 1.10 M, while the anchor still held. After that it stayed at
  −0.59 to −0.62 and never came back to nearest's −0.45.
- Entropy jumped when β reached 0 (5.7 → a peak of 11.0 around 4 M), then fell to 2.2 under the entropy bonus.
- **Caveat, stated honestly:** on the full 60-fire val-v2 the picture is mixed. The policy *improved* after the anchor
  ended (1.12 M −1.452 → 2.37 M −1.278), then stayed flat or got slightly worse (final −1.326). So the anchor's end
  cost little on 60 fires. What it did not do is keep the policy close to the teacher it never matched.
- **Open question:** the earliest checkpoints, still strongly anchored to the nearest clone, score −1.45 against
  nearest's −1.09. Either the clone itself is weak (94.3 % per-order agreement, with the 6 % disagreements compounding
  over 72 decisions × 13 slots), or something differs between training and evaluation. **Phase 2 answers this before
  any training is spent.**

### D-2 The updates froze late in the run
- The learning rate decays linearly to 0.1 × its start over the whole run (1e-4 → 1e-5). The entropy bonus decays from
  0.002 to 0.0005.
- By the end: approx KL **0.0035** (target 0.15), clip fraction **0.02**, eval flat at −0.62 from ~3 M decisions.
- The last ~2.5 M decisions (≈ 28 h) did not move the val-v2 return. The policy had stopped changing, not converged on
  something better.

### D-3 The checkpoint was chosen on too few fires
- The in-training eval uses 12 fires. Its best checkpoint (1.10 M) is the **worst** of the ten on the 60-fire val-v2
  (−1.452).
- The 60-fire sweep picked `full_3366240` instead. 2.37 M is the same within 0.002, so the choice itself is uncertain.
- From now on, every checkpoint choice is made on the 60 val-v2 fires with paired 95 % CIs. The 12-fire curve is only
  a health signal.

### Not the cause
- No collapse, no NaN, no update blow-up.
- No masked action was taken (0 of 6.22 M).
- Reloading the model gives the same weights and the same actions.
- The six baselines reproduce the frozen Phase 5 numbers to the third decimal, so the evaluation harness matches the
  sim.

## 2. Plan

The team checks every phase's report in [`fine_tuning/`](fine_tuning/) before the next phase starts. All evaluation
runs in the sim-v3 worktree (`2e1cadb`, the code the model was trained on). Code changes go on `work/2026-12-05`
(local); experiments go to `experiments/` and are never pushed.

### Phase 2: hidden-bug checks (~45 min, no training)
Model: `full_3366240`. Set: val-v2, 60 fires.

1. **Action masks.** Check that `predict()` gets the mask everywhere: `src/eval/run_set.py`,
   `scripts/validate_training.py`, `scripts/record_validation_replays.py` and `src/agents/loader.py`. Count the
   invalid picks the masked policy would have made at eval.
2. **Deterministic vs stochastic.**
   - Play each fire deterministically, and 3 times stochastically with seeded samples.
   - Report the paired difference with a 95 % CI.
   - A large stochastic advantage would mean the argmax policy is poorly calibrated, a known PPO effect with many
     action dimensions.
3. **Training vs evaluation observation.**
   - Same fire, same minute: compare the observation the training env built (train wrapper stack) with the one the
     evaluation env built.
   - Check normalisation, the stage and wind features, the fleet, the decision interval, the reward scale (train only)
     and the frame or rotation handling.
   - They must be identical, bit for bit or with the cause named.
4. **BC-only model.** Score the behaviour-cloned policy (before any PPO) on val-v2. This answers the D-1 open question.

Output: a table and a verdict. **A bug fix may only touch evaluation code.** After a fix, best and final are scored
again, and the report says what changed. A bug on the training side is reported and stops the plan; the team decides.

### Phase 3: mini-sweep + lookahead (~4 h)

**Sweep.**
- Run sequentially on this PC, about 75 min each.
- Each run resumes from `full_3366240` on the calm + windy stages, with constant settings (no decay).
- Each run keeps a BC-KL anchor to the nearest clone.

| variant | β (BC-KL) | learning rate | entropy coef |
|---|---|---|---|
| V1 | 0.1 | 1e-4 | 0.002 |
| V2 | 0.3 | 1e-4 | 0.002 |
| V3 | 0.1 | 3e-5 | 0.002 |

- After each run: the 60 val-v2 fires, paired against `full_3366240` and against nearest, with 95 % CIs.
- One §16 row for the sweep (numbers 🔴).
- **Size, stated honestly:** 75 min on this laptop is ~0.1 M decisions, about 2 % of the original run. The sweep can
  only show large effects. With paired CIs of roughly ±0.2 on 60 fires, a variant that moves the return by less than
  that is "no change detected", not "no change".
- **Code needed (checked against the architecture before writing):**
  - `scripts/train_commander.py` has no "start from a checkpoint" option. It is added the way `--learnability` was:
    a private `_apply_finetune` / `_finetune` path inside COMMANDER (`src/agents/train.py`), the settings in a
    `finetune:` section of `configs/training.yaml`, and no public name changed.
  - The BC anchor needs the nearest clone. It is rebuilt with the same BC code, seed 1 and the same 12,000 samples
    (deterministic), and checked against the run's per-order agreement of 0.943.
  - If any of this does not fit the locked architecture, stop and ask.

**Lookahead, "ppo_lookahead", coded in parallel on light CPU.**
- At each decision there are four candidates: PPO deterministic, PPO sampled, nearest and line_ahead.
- For each candidate:
  - copy the env;
  - play 2 decision intervals: the candidate's action first, then the same policy;
  - score = sum of rewards + γ² · V(final state), with V the PPO critic.
- The best-scoring candidate's action is executed.

How it is built:
- The policy interface is `(obs, mask, fleet, rng) → action`. A policy never sees the env, so the lookahead **cannot
  be a registered policy** without an architecture change.
- It is therefore an evaluation commander in a script. The script plays its own episodes with `WildfireEnv`, gets the
  baselines through `get_policy`, and loads the critic from the model zip with SB3. It uses public names only.
- Smoke test on 5 val-v2 fires: speed (it is roughly 8 to 10 × slower per decision, measured) and sanity (it never
  picks a masked action, and it is never worse than its own candidates on the rewards it saw).

Report: the sweep table, the recommended overnight setting, the lookahead status.

**Decision rule for the overnight setting:**
- The variant with the best paired val-v2 mean against `full_3366240`, if its CI lower bound is above −0.05 (it does
  not get worse).
- If no variant improves on the start, the report recommends spending the night elsewhere (seed 0, or a second seed),
  not a longer run of a setting that showed nothing. The team decides.

### Phase 4 (only after the team's OK): overnight run + choice on val
- About 12 h with the chosen setting, starting from `full_3366240`.
- The 60-fire val-v2 eval runs every 250 k decisions (the in-training 12-fire eval stays as a health signal).
- In the morning, score the overnight checkpoints and `ppo_lookahead` on val-v2. **Pick on val only.**
- Stop before any test run.

## 3. Honest-reporting rule for the test sets (D232)

The test sets were used **once** on 2026-12-05 for `full_3366240` and the final model (validation report §5). That
result stays the reported first result. If a fine-tuned model or `ppo_lookahead` is ever run on test-v2 or the hard
test:
- it is labelled **"second test use (after fine-tuning chosen on val)"** everywhere it appears;
- it is always shown **next to** the first result, never instead of it;
- the model is chosen on val before the test is run, with the choice rule committed first, as was done for the
  first use;
- the test is run once per chosen model, never to pick between models;
- the report text says how many times the test set has now been used.

A second use is a weaker result than the first. The report says so in a sentence, not in a footnote.

## 4. What this plan does not do
- No change to the contract, the reward, the sim (sim-v3, `config_hash ed3679a7f49d`) or the frozen sets.
- No training on test tiles. No tuning on test numbers.
- No claim about seeds. One seed is an anecdote, and PROJECT.md §7 asks for ≥ 5 for a success claim.
- Nothing pushed from `experiments/`, no checkpoints, no zips, and not the replay commit `90f3a74`.

## 5. Risks
| risk | what we do |
|---|---|
| 75-min runs too short to show anything | reported as "no change detected"; the overnight run is then not justified by the sweep |
| fine-tuning on calm + windy only hurts the full stage | val-v2 has all three bands; the split by stage band is in every table |
| the lookahead is too slow to evaluate 60 fires overnight | smoke speed first; if > 3 h for 60 fires, evaluate it on a fixed 20-fire subset and say so |
| resuming changes the reward scale or the observation | Phase 2 check 3 + the fine-tune writes `model_meta.json` and asserts the same scale as the start model |
| a bug is found in training-side code | stop; the 72 h result stands as reported, the team decides |

## Update 2026-12-05: Phase 4 must survive a crash (planned, not built)

Asked by the team before Phase 2. The intermittent native crash (`Windows fatal exception: access violation` in
`FireGrid._spotting`, seen once in the test suite, Phase 1 report §3.1) could end a 12 h run after a few hours. Today
a checkpoint is written every `checkpoint_every` 500,000 decisions (≈ 5.5 h at 25 decisions/s), and nothing restarts
a crashed run: SENTRY (D228) reports the exit code but does not relaunch.

**Requirements for the overnight run:**
1. **Checkpoint about every 30 min:** 25 decisions/s × 1,800 s ≈ 45,000 decisions (🔴, set from the measured speed,
   in the `finetune:` section of `configs/training.yaml`, not hard-coded). Keep the last 3 plus every 250 k one (the
   250 k ones are the val-v2 eval points); the zip holds the weights, the optimizer state and `num_timesteps`.
2. **Everything else a resume needs is saved next to it:** the frozen BC reference π_BC (today excluded from the zip,
   `_excluded_save_params`) as its own file, written once at the start; the reward scale (`reward_scale.json`, the
   start model's, asserted unchanged); the β, learning rate and entropy settings (constant in the fine-tune, so no
   schedule state to restore); `eval.jsonl` is appended to, never rewritten.
3. **A supervisor restarts it:** a small outer loop (`scripts/train_commander.py --finetune --resume-latest` started
   by a launcher, or a SENTRY option, to be decided against the architecture first) relaunches the training process
   when it exits with an error (an access violation exits with code 3221225477 = 0xC0000005 on Windows) and resumes
   from the newest complete checkpoint.
   - It waits 30 s, retries at most 5 times, and gives up if two crashes come within 10 min (then it is not the rare
     crash).
   - Every restart is logged in `train.log` and in a `restarts.json` (time, exit code, checkpoint resumed from,
     decisions lost).
   - A checkpoint is written to a temporary name and renamed when complete, so a crash during the save cannot leave a
     broken newest file (two of the 72 h run's zips arrived corrupt).
4. **What a restart costs, stated honestly:** at most ~30 min of decisions and the rollout in progress; the run is no
   longer bit-for-bit reproducible from its seed after a restart (the env and torch random states restart from the
   checkpoint's seed + restart count). The report lists the restarts.
5. **Test before the night:** kill the process by hand during a 10-min smoke fine-tune and check that it resumes from
   the last checkpoint with the same `num_timesteps`, weights and optimizer state, and that the val-v2 eval schedule
   continues.

Architecture: the resume path is private inside COMMANDER (`_finetune`, `_resume`), like `--learnability`; the
supervisor is either a launcher script or a SENTRY feature. Which one is decided with `/architecture-guard` before
any code; if it needs a new public name, stop and ask.

## Update 2026-12-06: sweep results (R1, R2; R3 skipped)

The overnight Phase 4 was replaced by a sweep, one run at a time on the laptop CPU, each ~260 k decisions or 5 active
hours, with the crash safety above built and used (D235, D237). All scores on the 60 val-v2 fires, paired 95 % CIs.

| run | start → anchor | β · lr · ent | alone | lookahead with its critic | report |
|---|---|---|---|---|---|
| R1 | DAgger clone (−1.236) | 0.1 · 1e-4 · 0.002 | −1.202 (vs nearest −0.12 ✔ worse) | **−0.929** (vs nearest +0.16, CI −0.08 … +0.39) | `fine_tuning/SWEEP_R1.md` |
| R2 | `full_3366240` (−1.276) | 0.05 · 1e-4 · 0.005 | −1.273 (= its start, +0.003) | −1.031 (= Phase 3.1 lookahead) | `fine_tuning/SWEEP_R2.md` |
| R3 | `full_3366240` | 0.2 · 5e-5 · 0.001 | skipped (brief 2026-12-06) | | |

**Outcome against the plan's goal:** no fine-tuned policy beats nearest on its own; more PPO from the 72 h model does
not move it. The gain came from planning with a fine-tuned critic: lookahead(R1) is the best commander on val-v2,
+0.35 over PPO best, a tie with nearest (+0.04 without one fire). Final choice, the single labelled test-v2 run (D232),
the demo replays and the report content: `docs/audit/fine_tuning/NEXT_STEPS.md` (waiting for the team's OK).
