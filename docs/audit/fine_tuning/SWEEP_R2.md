# Fine-tune sweep, run R2 (2026-12-06): from PPO best `full_3366240`, anchored to it

**Brief:** R1 accepted (D237); run R2 on the CPU (`CUDA_VISIBLE_DEVICES=-1`), ~260 k decisions or 5 h, crash safety
on; then score it on all 60 val-v2 fires (R2 alone + the lookahead with R2's critic), paired vs nearest, PPO best and
R1's lookahead, 95 % CIs; skip R3. **Settings:** start + anchor = `full_3366240` (the 72 h run's best checkpoint on
val-v2, D230), β 0.05 (constant), lr 1e-4, ent 0.005, stage `full`, 10 envs, seed 1. Code `450c088` (+ the D237
status cell in PROJECT.md, not code), sim-v3 (`config_hash ed3679a7f49d`). Laptop i7-13650HX, CPU only. Never a test
set. All differences: paired over the 60 val-v2 fires, mean and 95 % t-interval; positive = the first policy is better.

## 0. Verdict

| | val-v2 mean | vs nearest | vs PPO best (its start) | vs lookahead(R1) |
|---|---|---|---|---|
| **R2** (fine-tuned policy alone) | −1.273 | −0.188 (−0.453 … +0.076) tie, 13 better / 46 worse | **+0.003 (−0.010 … +0.015)**: the same policy | |
| **lookahead with R2** (R2's actor + critic) | −1.031 | +0.054 (−0.195 … +0.302) tie | +0.245 (+0.012 … +0.478) ✔ better | **−0.102 (−0.171 … −0.033) ✔ worse** |

- **R2 did not change the policy that is played.** Deterministic R2 differs from its start on 8 of the 60 fires
  (4 better, 4 worse); every outcome rate is identical (contained 63 %, fire out 52 %, 30.6 vs 30.7 ha). Training
  moved the action probabilities (entropy −5.1 at the start, −6.4 at the end, between −10.3 and −4.2; approx_kl
  0.01–0.06) but almost never the arg-max.
- **The lookahead with R2 = the Phase 3.1 lookahead** (−1.031 vs −1.025, paired −0.006, CI −0.049 … +0.036): R2's
  critic still backs its own actor (PPO deterministic chosen 80 %, Phase 3.1: 87 %).
- **The lookahead with R1 stays the best commander, −0.929**, and is better than the one with R2 by +0.10
  (CI +0.03 … +0.17; 30 fires better, 14 worse). The difference is the critic: R1's (trained from the DAgger clone)
  overrides its actor and picks line_ahead 45 % of the time; R2's does not.
- So the final lookahead is **lookahead(R1)** (chosen on val only, see `NEXT_STEPS.md`).

## 1. All numbers (`experiments/20261206-1121_sweep_R2_val_v2/analysis_R2.json`)

| policy | mean return | contained | fire out | burned ha | crews caught / ep |
|---|---|---|---|---|---|
| lookahead(R1) | **−0.929** | 75 % | 72 % | 24.9 | 0.00 |
| lookahead(full_3366240), Phase 3.1 | −1.025 | 70 % | | | |
| **lookahead(R2)** | −1.031 | 73 % | 68 % | 26.5 | 0.07 |
| nearest | −1.085 | 75 % | 68 % | | |
| line_ahead | −1.177 | | | | |
| R1 | −1.202 | 70 % | 65 % | | |
| **R2** | −1.273 | 63 % | 52 % | 30.6 | 0.02 |
| PPO best `full_3366240` (R2's start) | −1.276 | 63 % | 52 % | 30.7 | 0.02 |
| do-nothing | −2.645 | | | | |

| pair | all 60 | calm (22) | windy (19) | full (19) | better / worse |
|---|---|---|---|---|---|
| R2 − PPO best (its start) | +0.003 (−0.010 … +0.015) | −0.001 | −0.002 | +0.012 | 4 / 4 |
| R2 − nearest | −0.188 (−0.453 … +0.076) | −0.138 | −0.201 | **−0.234 (−0.435 … −0.033)** | 13 / 46 |
| R2 − R1 | −0.071 (−0.359 … +0.216) | −0.135 | −0.019 | −0.050 | 20 / 39 |
| R2 − line_ahead | −0.097 (−0.378 … +0.184) | | | | 20 / 39 |
| R2 − do-nothing | +1.372 (+0.894 … +1.850) | | | | 55 / 4 |
| lookahead(R2) − nearest | +0.054 (−0.195 … +0.302) | +0.011 | +0.396 | **−0.239 (−0.421 … −0.058)** | 20 / 24 |
| lookahead(R2) − PPO best | **+0.245 (+0.012 … +0.478)** | +0.148 | +0.595 | +0.007 | 42 / 10 |
| lookahead(R2) − lookahead(R1) | **−0.102 (−0.171 … −0.033)** | −0.025 | −0.071 | **−0.222 (−0.391 … −0.052)** | 14 / 30 |
| lookahead(R2) − line_ahead | +0.145 (−0.135 … +0.425) | | | | 23 / 21 |
| lookahead(R2) − lookahead(full_3366240) | −0.006 (−0.049 … +0.036) | | | | 14 / 14 |
| lookahead(R2) − R2 | +0.242 (+0.008 … +0.476) | | | | 41 / 11 |

**Lookahead with R2** (`experiments/20261206-1121_sweep_R2_lookahead_val_v2/`, the R1 copy of the Phase 3.1 script;
the only change is `mkdir(exist_ok=True)`, because the folder was made first to hold the copy). Chosen candidate: PPO
deterministic **80.1 %**, sampled 8.5 %, nearest 6.0 %, line_ahead 5.5 % (R1's: line_ahead 45 %, PPO det. 28.5 %).
1.87 s per decision, 8.5 min for 60 fires with 8 workers (CPU).

**Reading.** Starting from the 72 h model and anchoring to it keeps it where it is: with β 0.05 and lr 1e-4 the late
model (whose updates had already frozen, D230) shifts its probabilities but keeps its choices. R1 moved further
because it started from a different place (the DAgger clone, whose critic had to be learned during the fine-tune) and
that new critic is what helps the lookahead. Caveat as in R1: val-v2 has been reused for many comparisons; only fires
not used for choices settle a small gain (D232: one labelled test-v2 run, see `NEXT_STEPS.md`).

## 2. The run (`experiments/20261206-0108_finetune_R2/`)

| | value |
|---|---|
| decisions | **258,570** (stopped by the 5 h `max_hours` limit, 5.02 active h) |
| masked actions taken | 0 of 15,370 checked (last attempt) |
| checkpoints | 28,160 · 56,320 · 84,480 · 112,640 · 138,240 · 161,280 · 186,880 · 212,480 · 243,200 (all CPU) |
| speed incl. updates | 13–16 decisions/s (CPU, 10 workers) |
| in-run eval (12 val-v2 fires, nearest −0.451) | 51 k −0.606 · 102 k −0.608 · 151 k −0.611 · 202 k −0.617 · 251 k −0.616: flat |
| updates | approx_kl 0.010–0.060, clip fraction 0.05–0.21, entropy −5.1 → −6.4 (range −10.3 … −4.2), explained variance 0.84–0.99 |

**Attempts (`restarts.json`).**

| # | what happened |
|---|---|
| 1 | 01:08 start from `full_3366240`; checkpoints to 112,640 (03:15); at 03:39 **Windows Update restarted the PC** (event 1074, `MoUsoCoreWorker.exe`, "Service pack (Planned)", after installing a Dell firmware driver update). Not a crash. Work after 03:15 (~20 min) lost; the PC stayed off the run until 07:44 |
| 2 | 07:44 `--finetune-resume` from 112,640; checkpoints to 243,200; paused by hand at 10:19 right after that checkpoint (Charbel switched the PC off) |
| 3 | 11:00 resumed from 243,200; stopped by the time limit at 11:21 (258,570), exit 0, `done.json` |

The crash safety did its job again (one reboot, one pause; no work older than one checkpoint lost). Advice: pause
Windows Update during long runs (Settings → Windows Update → Pause updates).

## 3. Files

| what | where |
|---|---|
| run (config, seed, commit, logs, restarts/resume/done, eval.jsonl; zips gitignored) | `experiments/20261206-0108_finetune_R2/` |
| val-v2 scoring + pairs | `experiments/20261206-1121_sweep_R2_val_v2/` (`episodes.csv`, `analyze_R2.py`, `analysis_R2.json`) |
| lookahead with R2 | `experiments/20261206-1121_sweep_R2_lookahead_val_v2/` (`lookahead.py`, `episodes.csv`, `choices.csv`, `summary.json`; run at code `450c088`) |

## 4. Next
R3 skipped (brief). Final choices, the single labelled test-v2 run, the demo replays and the report content:
[`NEXT_STEPS.md`](NEXT_STEPS.md).
