# Final push plan (2026-12-06 → Monday 2026-12-07 08:00)

**For:** Charbel and Antonios. **Replaces** the order of work in [`NEXT_STEPS.md`](NEXT_STEPS.md) (that file stays as
written; its fallback, lookahead(R1), and its test rule carry over here). **Fixed:** reward, env, observation and action
spaces (contract v3); the R1 settings β 0.1 · lr 1e-4 · ent 0.002 for every PPO stage; the frozen val/test sets.
**Fallback rule:** nothing existing is overwritten or deleted; every output goes to a new folder; if anything fails we
report the existing results as they are. Local only; docs + code (no `experiments/`, checkpoints, zips, replays) are
backed up to `results/2026-12-05`. Decisions: D238 (Monday test plan + fallback), D239 (PPO-LEI + gates), D240
(learner device), all proposed.

## 0. What R1 and R2 showed (val-v2, 60 fires, paired 95 % t-intervals)

| commander | val-v2 | vs nearest (−1.085) |
|---|---|---|
| lookahead(R1): R1's actor + critic, 4 candidates, 2 intervals | **−0.929** | +0.156 (−0.080 … +0.392) tie |
| lookahead(R2) | −1.031 | +0.054 tie |
| R1 alone (from the DAgger clone −1.236) | −1.202 | −0.117 ✔ worse |
| R2 alone (from PPO best −1.276) | −1.273 | −0.188 tie |

1. **The policy barely moves in 5 h.** R1 − its start +0.034 (tie); R2 − its start +0.003, 8 of 60 fires differ. PPO
   with a constant β-anchor moves the action probabilities (entropy −5.1 → −6.4) but almost never the arg-max.
2. **The critic improves.** The lookahead with R1's critic beats the one with the 72 h critic by +0.095
   (+0.019 … +0.172) and the one with R2's by +0.10 (+0.03 … +0.17). R1's critic overrides its own actor: line_ahead
   chosen 45 %, PPO deterministic 28.5 % (R2: PPO 80 %).
3. **lookahead(R1) ≈ nearest**, and most of its lead comes from **one fire**, `val_akkar_01_06_v2` (+7.0 there);
   without it +0.040 (−0.002 … +0.081).

So the useful signal is in the lookahead's choices, not in more PPO. **PPO-LEI** feeds those choices back into the policy.

## 1. Method: PPO + lookahead expert iteration (PPO-LEI, D239)

Expert iteration (Anthony et al. 2017, "Thinking fast and slow"; AlphaZero's policy improvement): a search (here the
critic-guided lookahead) is a better policy than the network; train the network to imitate the search; a better
network makes a better search. One **round k** (k = 1, 2), from model M_{k−1} (M_0 = R1, actor + critic):

| step | what | settings (🔴 = assumption) |
|---|---|---|
| a) play | the lookahead with M_{k−1} (candidates PPO det., PPO sampled, nearest, line_ahead; each played 2 decision intervals on an env copy, score r₁ + γr₂ + γ²·V(s₂); the SAME code as the R1 val lookahead) plays **300 fires of the training mix: 150 calm + 150 windy** (the 72 h run's stage settings, train tiles only, new seeds per round). Records every decision: observation, mask, chosen order, reward → discounted return-to-go G (γ 0.99, × reward scale 0.4575 = critic units) | 8 worker processes, CPU 🔴 |
| b) distill | a copy of M_{k−1} fitted to the lookahead: loss = −log π(a_lookahead \| s) + 0.1 · KL(π_θ ‖ π_{k−1}) + 0.5 · (V(s) − G)²; held-out = every 10th episode; keep the epoch with the lowest held-out −log π (early stopping, D208) → D_k | Adam lr 1e-4, batch 256, ≤ 8 epochs, KL weight 0.1 = R1's β 🔴 |
| c) PPO | fine-tune from D_k, anchored to D_k (constant β), the existing crash-safe fine-tune (supervisor, checkpoints every 30 min, resume) → M_k | β 0.1 · lr 1e-4 · ent 0.002 · stage `full` · **2.5 active h** · n_envs + learner device from §2 |
| d) score | all 60 val-v2 fires: D_k alone, M_k alone (`validate_training.py`) and the lookahead with M_k (R1's `lookahead.py`, unchanged, `--model`); paired vs nearest, R1, lookahead(R1), 95 % CIs, by band | ~20 min |

A tiny smoke round (a few fires, a few minutes of PPO) runs first, before the pre-flight check.

## 2. Speed (STEP 1, measured 2026-12-06 on this laptop)

`experiments/20261206-1215_speed_profile/` (`speed_profile.py`, `results.jsonl`): R1's model loaded exactly as the
fine-tune loads it (β 0.1, lr 1e-4, ent 0.002, n_steps 256, batch 512, 4 epochs), stage `full`, 4 rollouts, the first
one a warm-up; seconds per rollout (n_envs × 256 decisions), mean of rollouts 2–3. Laptop i7-13650HX (14 cores / 20
threads), 16 GB, RTX 4050 Laptop.

| learner | n_envs | playing: sim workers | playing: network + overhead | PPO update | **decisions/s (all in)** | sim only | RAM free while running |
|---|---|---|---|---|---|---|---|
| CPU | 8 | 67.5 s | 7.8 s | 67.4 s | **14.4** | 30.4 | — |
| CPU | 10 | 84.1 s | 11.2 s | 83.0 s | **14.4** | 30.5 | ~1.0 GB (8.6 GB in Python) |
| CPU | 12 | 81.6 s | 12.2 s | 93.3 s | **16.4** | 37.7 | **~0.6 GB** (11.6 GB in Python) |
| **CUDA** | 10 | 60.3 s | 15.8 s | **8.5 s** | **30.2** | 42.4 | — |

- **On the CPU, half the time is the PPO update** (83 of 178 s at 10 envs). More workers barely help: 8 and 10 play at
  the same 30 decisions/s (the CPU is full), 12 adds 14 % but leaves ~0.6 GB of RAM: not safe for hours.
- **A CUDA learner is 2.1× faster** (30.2 vs 14.4 decisions/s): the update falls from 83 s to 8.5 s. The 6-minute test
  ran without a fault. The laptop GPU bluescreened once under PPO (2026-12-05), so it is *not proven stable over
  hours*. With D240 a CUDA crash restarts on the CPU by itself; a bluescreen stops the machine until someone runs the
  resume command.
- **Choice:** n_envs **10** (as R1; 12 is too close to the RAM limit). Learner: **CUDA with the CPU fallback** for the
  daytime stages (someone is around to resume after a bluescreen); for the overnight stages the team chooses at the
  pre-flight check (CUDA = ~2× more PPO, risk of a lost night; CPU = the proven setting). In 2.5 h: ~270 k decisions
  on CUDA vs ~130 k on the CPU.

## 3. Gates (written before any round runs; every decision goes to `LEI_GATES.md` with its numbers)

- **Round 1 passes** if, on all 60 val-v2 fires, M₁ alone − R1 alone ≥ **+0.05** OR lookahead(M₁) − lookahead(R1) ≥
  **+0.03** (means; the CIs are reported but do not decide). Then round 2 starts from M₁. If round 1 fails, round 2 is
  skipped.
- **Round 2**: the same rule, against the same R1 numbers.
- **Best round** = the passed round with the higher lookahead(M_k) mean; none passed → R1.
- **Extension** from the best round (or R1): PPO with the same settings, anchored to its start, run in ~3 h chunks
  (each chunk a fine-tune run starting from the previous chunk's model, Adam state included). After each chunk a quick
  check: the policy alone on 20 val-v2 fires (every 3rd of the 60); check 0 = the start model. The extension stops
  itself when **two checks in a row are each worse than the one before**, or at the deadline. The best check's model is
  then scored on all 60 fires (policy alone + lookahead).
- **Deadline:** the chain starts nothing new after **Monday 06:30** and ends by ~07:15; at 08:00 everything is stopped
  for the final pick + test run (separate prompt). So the extension gets what is left (~5–6 h, not 10 h).

**STOP rules** (the chain stops itself, writes `STOPPED_<time>.md` with the reason, and waits; no improvised fixes, no
new settings, no skipped gate): a crash the supervisor cannot fix (it gave up) or a lookahead worker crash twice; a
NaN/inf or exploding loss (> 100 × its first-updates median); any health flag; a score more than **0.15** below the start
(policy alone < R1 −0.15 = −1.352, lookahead < lookahead(R1) −0.15 = −1.079, quick check < check 0 −0.15); RAM
available < 2 GB or disk free < 20 GB before a stage; a change to any test-set file (sha256 checked at every stage);
`check_architecture.py` or `check_contract_sync.py` failing.

**Pauses for a human "go":** after STEP 0 + 1; after STEP 2 (pre-flight check); after round 1 (`LEI_ROUND_1.md` + gate
numbers). After that, round 2 and the extension run through their gates on their own.

## 4. Monday 08:00: final pick + the single labelled test run (D238)

- **Final pick, on val-v2 only:** the candidate with the highest val-v2 mean among lookahead(R1), lookahead(M_k) and
  lookahead(extension), and the policies alone. It replaces **lookahead(R1)** only if its paired 95 % CI against
  lookahead(R1) is above zero; otherwise the final is lookahead(R1) (the fallback, D238).
- **One labelled test-v2 run** (second test use, D232), as in NEXT_STEPS §2: the final, lookahead(R1) if it is not the
  final, R1, PPO best (must reproduce −3.909), nearest / line_ahead / do-nothing (must reproduce −3.587 / −3.573 /
  −4.409). Report titled "Second test use (after fine-tuning, chosen on val)", shown next to the first, never instead.
- **Reading rules:** "beats nearest on test" only with a paired CI above zero; a tie is a tie; a loss is the result.
  The 72 h PPO result stays the first and main RL result.

## 5. Where things go

| what | where |
|---|---|
| this plan, gates log, round reports, stops | `docs/audit/fine_tuning/` `PLAN_FINAL_PUSH_2026-12-06.md`, `LEI_GATES.md`, `LEI_ROUND_<k>.md`, `LEI_EXTENSION.md`, `STOPPED_<time>.md` |
| speed profile | `experiments/20261206-1215_speed_profile/` |
| the chain (driver, state, log, data) | `experiments/<stamp>_lei/` (data + models gitignored) |
| fine-tune stages | `experiments/<stamp>_lei_r<k>_ppo/`, `experiments/<stamp>_lei_ext<c>/` |

## Update 2026-12-06 (afternoon): the team's "go" for STEP 2, and what the smoke rounds changed
**Team decisions (go message):** CUDA learner for every learning stage for now (distill + PPO; the D240 fallback restarts
a crashed CUDA stage on the CPU); the lookahead's own workers (training fires and val-v2) stay on the CPU, as in R1's
val run. **Human stops:** after STEP 2 (pre-flight), after round 1 AND after round 2 (no automatic round 2). The
extension starts only after the "go" at the round 2 stop, device chosen then. Nothing new after Monday 06:30. At every
stop a local tag marks a clean revert point: `lei-step2`, `lei-round1`, `lei-round2` (never pushed, never moved).

**Driver:** `experiments/20261206-1310_lei/lei.py` (one call = one round; README there). Smoke rounds:
`experiments/20261206-1330_lei_smoke/` (first version; found the problems below), `..._lei_smoke2/` (stopped by hand to
apply fix 4), `..._lei_smoke3/` (final code, end to end).

What the smoke rounds found and changed (code of the driver only; settings unchanged):
1. **Return-to-go at the 6 h cut-off.** Training fires often reach the 6 h limit still burning (truncated, never
   terminated, contract §5). Without a tail the recorded return says "the loss stops at 6 h", while the critic was
   trained by PPO, which bootstraps a truncation. R1's critic vs the un-bootstrapped returns: MSE 64-136 on cut-off
   fires, ~1 on finished ones. Fitting the critic to those targets would have damaged the critic that makes
   lookahead(R1) good. Now G at a cut-off = Σ γ^i r + γ^n·V_{k-1}(last state), exactly SB3's truncation bootstrap.
2. **RAM while playing**: each worker held a calm AND a windy env → 0.24 GB available at the low point (8 workers).
   Now one env per worker at a time (fires come calm first, then windy).
3. **The loader's contract check** (D223) needs `model_meta.json` next to a model: the distilled models get the source
   run's (same network, spaces, contract), as every fine-tune run copies it.
4. Windows file lock on `state.json` (retry), resume after a crash between preparing and recording the PPO folder
   (the folder made for the same start model is adopted, sha256 checked); `--after-stop-ok` gives the stopped step its
   two tries again (recorded in state.json).
5. **Play workers 8 → 6.** Measured with the final code (one training env per worker, R1 loaded): each worker holds
   ~1.05 GB; RAM available at the low point 0.25 GB with 8 workers, 1.3 GB with 7, **3.2 GB with 6**. With 6, playing
   300 fires takes ~2 h instead of ~1.5 h (smoke speed: ~3.1 decisions/s with 8 workers; 75 % of training fires run
   the full 6 h = 72 decisions).
6. **Play workers 6 → 7 (team, with the round-1 go).** Commit room measured during play: 8 workers leave 1.8 GB (risk of
   a worker MemoryError), 6 leave 8.2 GB; the team chose 7 (~1.3 GB RAM left at the low point) as the middle ground,
   ~15 min faster play than 6. A worker crash is retried once with finished fires kept; a second one is a STOP.
