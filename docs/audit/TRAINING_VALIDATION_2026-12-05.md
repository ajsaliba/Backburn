# Training validation, 2026-12-05: the 72 h sim-v3 run (seed 1)

**Branch** `work/2026-12-05` (main `aab49e1` + `phase5/rules`), local. **Machine for the evaluation:** i7-13650HX,
16 GB (this PC). **Run:** `experiments/20261125-1532_commander` (Antonios' PC ELRC5203-02, RTX A1000, 12 CPUs).
Tables in full: [`training_validation_2026-12-05/`](training_validation_2026-12-05/) (`val_v2_tables.md`,
`val_tables.md`, `test_*_tables.md`). Scripts: `scripts/training_curves.py`, `scripts/validate_training.py`,
`scripts/validation_report.py`, `scripts/record_validation_replays.py`.

## 0. Verdict first

- **PPO beats do-nothing, clearly**: on val-v2 the final model is +1.32 per fire (95 % CI +0.91 … +1.77, 55 wins / 4
  losses), and the chosen checkpoint +1.37 (+0.93 … +1.85).
- **PPO does NOT match nearest.** Final −0.24 vs nearest (CI −0.50 … −0.06, 13 wins / 46 losses: worse beyond the
  noise); best checkpoint −0.19 (CI −0.47 … +0.05: not separable from nearest by the CI, but it loses 46 of 60 fires).
  It also stays below line_ahead and beats the abstract-MDP value-iteration policy (+0.58 / +0.63, clear) and ties
  Q-learning (CI includes 0).
- **The run learned in its first ~2 M decisions and then stopped improving**: the val-v2 curve over 9 checkpoints is
  −1.45 (0.5 M) → −1.28 (2.4 M) → −1.28 (3.4 M) → −1.33 (5.9 M, final). The last 2.5 M decisions (≈ 28 h) bought
  nothing; the deterministic policy hardly changes after ~3 M decisions (eval flat at −0.62 on its 12 fires).
- **Only one seed exists** (seed 1). Seed 0 (PC 1) is not among the delivered files. No claim about seeds can be
  made; PROJECT.md §7 asks for ≥ 5 for a success claim.
- **Final test (run once, §5):** test-v2 PPO best −3.909 vs nearest −3.587 (paired −0.32, CI −0.79 … −0.04), line_ahead −3.573, do-nothing −4.409 (paired +0.50 ✔). Hard test: escape decides the mean (PPO best −56.4, final −52.5, nearest −53.2); on its 22 fires < 6 m/s PPO best − nearest −0.66 ✔.
- **Fine-tuning advice:** not worth more of the same. See §6 for what would be worth a run.

## 1. What was imported (step 3)

| item | value |
|---|---|
| run folder | `experiments/20261125-1532_commander` (from `Training/20261125-1532_commander.zip`; the zip's paths carried a stray `der/` prefix, dropped) |
| seed | 1 |
| code | **sim-v3 = `2e1cadb`** (`python-sim-v3.0.0`); `commit.txt` says `unknown` (a package has no `.git`) but `sim.txt` `config_hash ed3679a7f49d` + `sim_version 3` match, and `2e1cadb` = the merged `09f0298` in `src/ configs/ scripts/ deploy/` |
| "+dirty" | effectively yes: `budget.decisions_per_s` = **24**, written by its own `install.cmd` calibration (25.1 measured incl. learning × 0.95), not a committed value. The planned `sim-v3.1` tag (slower PC × 0.95, committed) was never made |
| decisions | 6,220,800 of 6,220,800 planned (calm 622,080 · windy 1,244,160 · full 4,354,560), all three stages complete, `stopped_at_budget_hours` false |
| wall time | 68.95 h, 25.1 decisions/s incl. learning, 10 envs on CUDA |
| checks | 0 masked actions of 6.22 M; reload → same weights, same actions |
| health flags | one: `flat_eval_return` at 151,040 decisions ("no evaluation better than −0.616 + 0.02 in the last 3") |
| BC | nearest teacher, 12,000 samples, per-order agreement 0.943; reward scale 0.458 (std of return-to-go 2.19) |
| checkpoints | 11 delivered + `model.zip`; **`full_4366240` and `full_4866240` are corrupt in `Training/` itself** (right size, no zip directory → damaged in transfer): ask Antonios to send them again. Copies in `experiments/<run>/checkpoints/` (gitignored); `Training/` untouched and now in `.gitignore` |

**Evaluation code = the training code.** `main` differs from `2e1cadb` in `src/agents/` (`_clock.py`, `_runlog.py`,
`train.py`: D229 budget clock and logs) and `configs/training.yaml`, so every evaluation ran in a git worktree at
`2e1cadb` (detached, in the session scratchpad) with this repo's `.venv` (same `uv.lock`); `validate_training.py`
asserts `src` is imported from the worktree and writes the commit into each folder. Sanity check: the six baselines
reproduce the frozen Phase 5 val-v2 numbers to the third decimal (nearest −1.085, do-nothing −2.645, …).

## 2. Curves (step 4a)

![training curves](training_validation_2026-12-05/20261125-1532_commander_curves.png)

| curve | calm (0–0.62 M) | windy (0.62–1.87 M) | full (1.87–6.22 M) | reading |
|---|---|---|---|---|
| explained variance | 0.83 → 0.97 | 0.95 → 0.97 | 0.96 → 0.97 | the critic learns at once and stays good; no collapse |
| entropy (sum of 26 dims) | 4.39 → 4.35 | 4.31 → 5.16 (dip to 2.4 at ~1.3 M) | 5.68 → 2.21 (peak 11.0 at ~4 M) | flat while the BC-KL holds it; jumps when β reaches 0, then falls with the entropy bonus |
| approx KL | 0.018 → 0.015 | 0.011 → 0.020 | 0.016 → 0.0035 | always ≪ target_kl 0.15: updates never too large; at the end the policy barely moves |
| clip fraction | 0.12 → 0.08 | 0.06 → 0.10 | 0.08 → 0.02 | same story |
| BC-KL β | 0.49 → 0.26 | 0.22 → 0 at 1.24 M | 0 | as designed (D226) |
| BC-KL term | 0.03 → 0.06 | rises to 0.47 just before β = 0 | 0 | the policy pulls away from the clone as β shrinks |
| order changes | 6.5 % | 6.3 → 8.6 % | 9.2 → 5.7 % | few re-orders (nearest re-orders 22 % of unit-decisions) |
| rollout return (env units) | −3.40 → −3.29 | −3.61 → −3.68 | −5.66 → −5.65 | flat inside each stage; the steps are the harder stages, not learning |
| val-v2 eval (12 fires) | −0.69 mean | −0.60 | −0.59 | always > do-nothing (−1.63), never > nearest (−0.45); best −0.473 at 1.10 M; flat at −0.62 from ~3 M on |

No collapse, no NaN, no update blow-up. **Flat stretches:** the rollout return within every stage, and the eval
from ~3 M decisions to the end (deterministic policy frozen in practice). The single health flag (flat eval at
151 k) was correct and stayed true for most of the run.

**Checkpoint choice on the full val-v2 (60 fires)** (the 12-fire in-training eval was too noisy to choose by: its
best, 1.10 M, scores −1.452 on 60 fires):

![checkpoints](training_validation_2026-12-05/val_v2_checkpoints.png)

| checkpoint (decisions) | 0.50 M | 1.12 M | 1.62 M | 2.37 M | 2.87 M | **3.37 M** | 3.87 M | 5.37 M | 5.87 M | final 6.22 M |
|---|---|---|---|---|---|---|---|---|---|---|
| val-v2 mean return | −1.452 | −1.452 | −1.317 | −1.278 | −1.307 | **−1.276** | −1.331 | −1.337 | −1.332 | −1.326 |

"Best" = `full_3366240` (chosen on val-v2 only; 2.37 M is the same within 0.002). Its val-v2 number is therefore
slightly optimistic (chosen on that set); the hard v1 val set and the test sets are independent of the choice.

## 3. Evaluation on validation (step 4b), deterministic policy

### 3.1 val-v2 (60 fires, all winds < 6 m/s), mean per fire

| policy | return (95 % CI) | burned ha | value lost | contained | fires out | crews caught / ep | flight min | water kL |
|---|---|---|---|---|---|---|---|---|
| nearest | **−1.085** (−1.690 … −0.590) | 28.5 | 601 | 75 % | 68 % | 0.03 | 125 | 21.1 |
| line_ahead | −1.177 (−1.848 … −0.626) | 30.2 | 633 | 75 % | 70 % | 0.03 | 123 | 17.8 |
| **PPO best (3.37 M)** | −1.276 (−1.915 … −0.737) | 30.7 | 644 | 63 % | 52 % | 0.02 | 151 | 24.4 |
| PPO final | −1.326 (−1.972 … −0.778) | 32.3 | 679 | 63 % | 52 % | 0.02 | 144 | 23.7 |
| MDP Q-learning | −1.549 (−2.281 … −0.941) | 34.5 | 804 | 63 % | 48 % | 0.02 | 119 | 11.9 |
| MDP value iteration | −1.906 (−2.653 … −1.251) | 40.9 | 953 | 53 % | 42 % | 0.00 | 181 | 18.4 |
| do-nothing | −2.645 (−3.395 … −1.929) | 49.3 | 1264 | 25 % | 3 % | 0 | 0 | 0 |
| random | −2.742 (−3.503 … −2.019) | 49.2 | 1259 | 25 % | 3 % | 0 | 211 | 1.4 |

Escaped 0 % for every policy (val-v2 winds ≤ 20 km/h). Return breakdown (value lost, exposure, burning cells,
flight, crews, fire-out bonus, escape) per policy: `val_v2_tables.md`. PPO loses to nearest mostly on **village
exposure** (−0.30 vs −0.20) and **value lost** (−0.66 vs −0.62), and gets fewer fire-out bonuses (52 % vs 68 % out).

**Paired, same fires (PPO − baseline, mean, 95 % bootstrap CI, wins/losses; ✔ = CI excludes 0):**

| | do-nothing | random | nearest | line_ahead | MDP Q | MDP VI |
|---|---|---|---|---|---|---|
| final | +1.32 ✔ 55/4 | +1.42 ✔ 58/1 | **−0.24 ✔ 13/46** | −0.15 20/39 | +0.22 29/30 | +0.58 ✔ 44/15 |
| best | +1.37 ✔ 55/4 | +1.47 ✔ 58/1 | −0.19 (−0.47 … +0.05) 13/46 | −0.10 20/39 | +0.27 29/30 | +0.63 ✔ 44/15 |

Splits (best − nearest): stage-wind band calm (22 fires) −0.14 ✔, windy (19) −0.20, full (19) −0.25 ✔; tiles akkar
+0.27 (10), bentael −0.13 (40), chouf −0.91 ✔ (10). Wind ≥ 6 m/s: none in val-v2 (see 3.2).

### 3.2 hard v1 val (60 fires, two ignitions on some, 42 fires ≥ 6 m/s, 38–40 % escape for every policy)

| policy | return (95 % CI) | burned ha | value lost | contained | escaped | fires out | crews caught / ep | flight min |
|---|---|---|---|---|---|---|---|---|
| nearest | **−75.2** (−107.6 … −46.8) | 131.5 | 4760 | 35 % | 38 % | 27 % | 0.07 | 148 |
| PPO final | −80.0 (−114.1 … −49.7) | 135.4 | 4756 | 22 % | 40 % | 13 % | 0.10 | 93 |
| mdp_q / mdp_vi | −80.4 / −80.6 | 138.7 / 143.2 | | 28 / 23 % | 38 / 40 % | 22 / 20 % | | |
| line_ahead | −81.0 | 133.6 | 4945 | 35 % | 40 % | 27 % | 0.07 | 136 |
| PPO best | −81.3 (−116.1 … −50.5) | 138.1 | 5040 | 22 % | 38 % | 13 % | 0.08 | 100 |
| random / do-nothing | −81.4 / −83.0 | 143.4 / 148.5 | | 10 / 8 % | 38 % | 0 % | | |

The return here is ~90 % escape penalty, so the means and CIs are dominated by the 23 fires that escape whatever
anyone does: no policy is separable from another on "all". **Split by wind:** < 6 m/s (18 fires) PPO is clearly
better than do-nothing (+1.36 ✔, 17/0) and clearly worse than nearest (−0.58 ✔, 0/17) and line_ahead (−0.66 ✔);
≥ 6 m/s (42 fires) every difference is inside the noise (best vs do-nothing +1.90 ✔ is the only clear one).
PPO puts out half as many fires as nearest (13 % vs 27 %).

## 4. Behaviour sanity (step 4c): what a firefighter would see

| | nearest | line_ahead | PPO best (val-v2) | PPO best (hard val) |
|---|---|---|---|---|
| order changes (share of unit-decisions) | 21.6 % | 20.1 % | 9.9 % | 7.3 % |
| units at work per decision | 5.47 | 5.13 | 5.83 | 5.24 |
| available units idle | 4 % | 9 % | 5 % | 15 % |
| fighting orders on the head (downwind) side | 46 % | 52 % | 44 % | **32 %** |
| order sector → nearest flame | 393 m | 549 m | 431 m | 633 m |
| helicopter drops / episode | 14.8 | 14.3 | 19.2 | 12.7 |
| … on the flames / ahead (≤150 m) / on ash / **far (>150 m from any flame)** | 26 / 70 / 0 / 3 % | 35 / 62 / 1 / 2 % | 20 / 66 / 1 / **12 %** | 25 / 60 / 1 / **15 %** |
| … onto already-wet cells | 11 % | 9 % | 13 % | 14 % |
| engine / crew sprays per episode | 53.9 | 39.0 | 54.7 | 39.2 |
| first unit at work (min) | 23 | 22 | 27 | 24 |
| crews caught (total, 60 fires) | 2 | 2 | 1 | 5 |

Drop classes are measured at the minute of each drop from the recorded cell changes (`validate_training.py`
docstring; "ahead" = fuel with flames within 5 cells 🔴, a choice of the script).

**It does not idle** (5 % idle on val-v2, as nearest) and **it uses its units** (5.8 at work per decision). What a
firefighter would call wrong:
1. **Wasted water.** 12–15 % of PPO's helicopter drops land more than 150 m from any flame (nearest 3–5 %), and it flies
   more on val-v2 (151 vs 125 min) for the same or a worse result.
2. **Not attacking the head in strong wind.** On the hard set only 32 % of its fighting orders go to the downwind
   side (rules 47–56 %), and its orders sit farther from the fire (633 vs 287 m for nearest).
3. **Misses easy first-attack kills.** Example `val_bentael_01_00_v2` (4.3 m/s): nearest's engine sprays the
   ignition and the fire is out at minute 10 (0.09 ha); PPO sends helicopters, never gets the engine on it, and the
   fire burns 6 h (17–26 ha, 159 drops, 750 flight-min). Fires out: 52 % vs 68 % (val-v2), 13 % vs 27 % (hard).
4. **Very few re-orders** (7–10 % vs 20 %): once a unit has an order it keeps it, even when the fire has moved.
5. **Crews caught:** 1 (val-v2) / 5 (hard) vs nearest 2 / 4; the minute before, the crews were retreating (4) or on a
   refill trip (2): the doctrine's retreat came late rather than PPO sending crews into flames.

## 5. Final test (step 4d)

*Rule written before the test was run:* the model reported is **PPO best = `full_3366240`**, chosen on val-v2 only;
the final model is shown next to it, not used to choose. The test sets are run once, with `--final`.

Run once on 2026-12-05 (14.5 min, this PC), worktree at `2e1cadb`, folders `experiments/20261205-1420_validation_test*`.
Full tables: `training_validation_2026-12-05/test_v2_tables.md`, `test_tables.md`.

### 5.1 test-v2 (60 fires, all winds < 6 m/s): **the number for the report**

| policy | return (95 % CI) | burned ha | value lost | contained | escaped | fires out | crews caught / ep | flight min |
|---|---|---|---|---|---|---|---|---|
| line_ahead | **−3.573** (−5.440 … −2.179) | 99.2 | 1865 | 30 % | 2 % | 25 % | 0.07 | 260 |
| nearest | −3.587 (−5.614 … −2.118) | 99.1 | 1881 | 30 % | 2 % | 27 % | 0.12 | 261 |
| PPO final | −3.878 (−6.320 … −2.195) | 99.6 | 1879 | 28 % | 2 % | 18 % | 0.03 | 178 |
| **PPO best (reported)** | **−3.909** (−6.350 … −2.207) | 100.0 | 1891 | 28 % | 2 % | 18 % | 0.03 | 201 |
| MDP Q-learning | −4.006 (−6.428 … −2.310) | 103.6 | 1951 | 25 % | 2 % | 20 % | 0.08 | 165 |
| MDP value iteration | −4.166 (−6.569 … −2.496) | 106.4 | 2049 | 25 % | 2 % | 18 % | 0.07 | 193 |
| do-nothing | −4.409 (−6.807 … −2.751) | 113.6 | 2224 | 13 % | 2 % | 5 % | 0 | 0 |
| random | −4.491 (−6.895 … −2.822) | 113.2 | 2213 | 13 % | 2 % | 5 % | 0 | 203 |

Paired, PPO best − baseline (same fires): do-nothing **+0.50 ✔** (+0.30 … +0.76, 45/11) · random +0.58 ✔ ·
**nearest −0.32 ✔** (−0.79 … −0.04, 13/42) · line_ahead −0.34 (−0.97 … +0.03, 23/32) · MDP Q +0.10 ✔ (+0.00 … +0.20)
· MDP VI +0.26 ✔. By training-stage wind band, best − nearest: calm (28 fires) −0.08, windy (18) −0.81, full (14)
−0.19 (each CI includes 0 on its own). The final model gives the same picture (nearest −0.29 ✔, do-nothing +0.53 ✔).
Behaviour on test-v2 repeats validation: 7.7 % order changes (nearest ~20 %), 7 % of drops > 150 m from flames,
fewer fires out (18 % vs 27 %), fewer crews caught (2 vs 7 in 60 fires), less flying (201 vs 261 min).

### 5.2 hard v1 test (60 fires, 38 ≥ 6 m/s, 42–45 % escape for every policy)

| policy | return (95 % CI) | burned ha | value lost | contained | escaped | fires out | crews caught / ep | flight min |
|---|---|---|---|---|---|---|---|---|
| PPO final | −52.5 (−72.3 … −34.3) | 231.1 | 6627 | 13 % | 42 % | 8 % | 0.07 | 106 |
| MDP Q-learning | −53.0 (−73.0 … −34.7) | 231.1 | 6447 | 12 % | 43 % | 8 % | 0 | 190 |
| nearest | −53.2 (−73.8 … −34.3) | 223.3 | 6174 | 13 % | 43 % | 8 % | 0.17 | 232 |
| line_ahead | −53.9 (−74.5 … −35.4) | 226.7 | 6326 | 13 % | 45 % | 8 % | 0.22 | 231 |
| do-nothing | −54.0 (−73.8 … −35.6) | 237.5 | 6530 | 8 % | 43 % | 5 % | 0 | 0 |
| random | −54.5 | 235.8 | 6458 | 8 % | 43 % | 5 % | 0.03 | 156 |
| MDP value iteration | −55.4 | 231.3 | 6401 | 12 % | 43 % | 8 % | 0.05 | 151 |
| **PPO best (reported)** | **−56.4** (−77.8 … −37.1) | 228.8 | 6337 | 12 % | 45 % | 8 % | 0.07 | 133 |

As on the hard val set, the escape penalty decides the mean, so the ordering on "all" is mostly which fires happen to
escape (best: 45 % escaped, final 42 %). Paired, PPO best − nearest: all −3.19 ✔ (14/40); **< 6 m/s (22 fires) −0.66 ✔
(3/17)**; ≥ 6 m/s (38) −4.66 ✔. PPO final − nearest: all +0.64 (−0.75 … +2.14, 24/30, inside the noise); < 6 m/s
−0.54 ✔; ≥ 6 m/s +1.33 (inside the noise). Both PPO models beat do-nothing on the < 6 m/s fires (+0.63 ✔ / +0.74 ✔).
In strong wind only 26–30 % of PPO's fighting orders are on the head side (rules 37–52 %).

### 5.3 What the test says

The test confirms validation and does not change the verdict: **PPO is clearly better than doing nothing and
than random, slightly better than the abstract-MDP policies, and clearly worse than nearest on the fires where the
commander's choices matter (winds < 6 m/s: −0.32 on test-v2, −0.66 on the hard set's 22 calmer fires).** On strong-
wind fires nobody is separable from anybody (escape dominates). The two PPO models are within each other's noise;
the final model's better hard-test mean (−52.5) is a matter of which fires escaped, not a basis for choosing it.

## 6. Is more fine-tuning worth it?

Not with the same settings: the last ~2.5 M decisions (28 h) did not move the val-v2 return, the policy stopped
changing (approx KL 0.0035, clip fraction 0.02, entropy falling), and the gap to nearest is in decisions the reward
already pays for (fires out, village exposure). If one PC gets more time, these changes, in this order of value:
1. **Start from `full_3366240`, not from scratch, with a fresh entropy bonus (0.002 → 0.001) and the learning rate
   back to 1e-4 for 1–1.5 M decisions on the full stage only** (≈ 12–17 h at 25/s): the end of this run had decayed
   both to where the policy no longer moves.
2. **Keep the BC-KL anchor longer, weaker** (β 0.1 for the whole fine-tune instead of 0.5 → 0 over 20 %): the policy
   got worse than its teacher right after β reached 0 (BC-KL term 0.47 at the end of the anneal) and never came back.
3. **Pick checkpoints on the full 60-fire val-v2,** not the 12-fire in-training eval (its best was the 60-fire worst).
4. Train seed 0 (or a second seed of the fine-tune) before any claim: one seed is an anecdote.
These are proposals (🔴), nothing was changed.

## 7. Demo material (step 5)

Recorded with `record_validation_replays.py` in the sim-v3 worktree, true north, start 09:00 (spec start hour
replaced; other spec fields frozen), PPO best (`ppo_seed1`) next to `nearest`:

| fire | wind | nearest | PPO best |
|---|---|---|---|
| `val_akkar_01_07_v2` (calm) | 0.9 m/s | out at 96 min, 0.09 ha | out at 95 min, 0.09 ha |
| `val_chouf_01_09_v2` (calm) | 1.1 m/s | 91.6 ha, 834 flight-min | 95.0 ha, 784 flight-min |
| `val_bentael_01_00_v2` (windy) | 4.3 m/s | out at 10 min, 0.09 ha | 26.4 ha at 6 h, 787 flight-min |
| `val_bentael_01_22_v2` (windy) | 4.0 m/s | out at 15 min, 0.18 ha | out at 145 min, 2.43 ha |

Checks on the 8 new files: episode checker `--all --true-north` 18/18 PASS; **spread check PASS** (0 console
errors); **truth check: 3D and 2D views 100 % of cells and units equal to a fresh replay for all 8 runs; the
"truth view" overlay differs on 3 bentael runs (96.2 %, 90.3 %, 99.5 % of cells)**, repeatable, not investigated
further (a drawing question of the truth overlay; the episode data is right). Draw check not run (it needs
reference data the new runs do not have in its default set). Preview server stopped, port 4173 free.

**Live mode:** the trained model is **not** in the live commander list. `src/server/live.py` accepts only
registered names (a request must never make the server load a path), and every way to register a model name
(BEACON reading a config through `read_config_file`, COMMANDER registering through `src.policies:register` /
`PROVIDERS`, or a simulator config section, which would change the config hash) is a new communication path or a
sim-identity change: an architecture decision (`/architecture-change`) for the team. **Replay.bat** shows the new
replays (they are in `web/public/data/runs/index.json`); Live.bat unchanged.

**CI note:** the viewer-truth CI job replays every run of `index.json` by its registered policy name; `ppo_seed1`
is not one and the model is not in git, so committing these 8 runs into the index makes that job fail. They are in
a separate commit so the team can decide (keep them local, or teach the truth reference about spec + model runs).

## 8. Open items

- Seed 0 (PC 1) result missing; corrupt checkpoints `full_4366240`, `full_4866240` to be re-sent.
- `sim-v3.1` / `python-sim-v3.1.0` (committed speed) never made: the run is sim-v3 + `decisions_per_s 24`.
- Truth-view overlay mismatch on 3 bentael replays; draw check not run on them.
- Trained model in live mode: team decision (architecture).
- Left in place, untracked, not deleted (no deletions this session): `experiments/_smoke_validation*` (4 smoke
  folders), two empty/partial folders `experiments/20261205-1200_validation_val_v2` and `…-1215_…` / `…-1225_…`
  (failed starts: unquoted path, out of memory), `web/scripts/_tmp_truth_debug.mjs`.
