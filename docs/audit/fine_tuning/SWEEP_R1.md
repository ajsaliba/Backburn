# Fine-tune sweep, run R1 (2026-12-05 → 06): from the DAgger clone, anchored to it

**Brief:** sweep after Phase 3 was accepted (D233–D236): one run at a time, on the GPU, crash safety on; each run
~260 k decisions or ~5 h; after each run score it on all 60 val-v2 fires, paired vs its start, nearest and PPO best,
plus the lookahead with that run's critic; then STOP. **Settings (D237):** start + anchor = DAgger clone `fit3_keep4`
(−1.236, D236), β 0.1 (constant), lr 1e-4, ent 0.002, stage `full`, 10 envs, seed 1. Code `2686b71`, sim-v3
(`config_hash ed3679a7f49d`). Laptop i7-13650HX / RTX 4050. Never a test set.
All differences: paired over the 60 val-v2 fires, mean and 95 % t-interval; positive = the first policy is better.

## 0. Verdict

| | val-v2 mean | vs nearest | vs PPO best | vs its start (clone) |
|---|---|---|---|---|
| **R1** (fine-tuned policy alone) | −1.202 | −0.117 (−0.195 … −0.038) ✔ worse | +0.074 (−0.216 … +0.364) tie | +0.034 (−0.018 … +0.085) tie |
| **lookahead with R1** (R1's actor + critic) | **−0.929** | **+0.156 (−0.080 … +0.392)** tie | **+0.347 (+0.108 … +0.585)** ✔ better | |

- **R1 alone did not learn much:** +0.03 over the clone it started from (not significant), still **worse than
  nearest** (CI below zero). It crosses the −1.2 bar of the Phase 3 brief by 0.002, which is noise.
- **The lookahead built on R1 is the best commander so far: −0.929.** It is better than the Phase 3.1 lookahead
  (built on `full_3366240`) by **+0.095 (+0.019 … +0.172)**, and better than PPO best by +0.35. Against nearest it is
  +0.16 but the interval still crosses zero: **a tie, not a win** (better on 23 fires, worse on 11).
- Training was healthy enough to finish (no masked action, critic explained variance 0.8–0.95), but the updates were
  large for most of the run (see §2).

## 1. All numbers (`experiments/20261206-0016_sweep_R1_val_v2/analysis_R1.json`)

| policy | mean return | contained | fire out |
|---|---|---|---|
| lookahead(R1) | **−0.929** | 75 % | 72 % |
| lookahead(full_3366240), Phase 3.1 | −1.025 | 70 % | |
| nearest | −1.085 | 75 % | 68 % |
| line_ahead | −1.177 | | |
| **R1** | −1.202 | 70 % | 65 % |
| DAgger clone (R1's start) | −1.236 | 68 % | 65 % |
| PPO best `full_3366240` | −1.276 | 63 % | |
| do-nothing | −2.645 | | |

| pair | all 60 | calm (22) | windy (19) | full (19) | better / worse |
|---|---|---|---|---|---|
| R1 − clone | +0.034 (−0.018 … +0.085) | −0.004 | +0.014 | +0.098 | 16 / 12 |
| R1 − nearest | **−0.117 (−0.195 … −0.038)** | −0.002 | −0.182 | −0.184 (−0.342 … −0.027) | 13 / 19 |
| R1 − PPO best | +0.074 (−0.216 … +0.364) | +0.135 | +0.017 | +0.062 | 40 / 19 |
| R1 − line_ahead | −0.025 (−0.083 … +0.033) | | | | 18 / 12 |
| R1 − do-nothing | +1.443 (+0.952 … +1.935) | | | | 56 / 3 |
| lookahead(R1) − nearest | +0.156 (−0.080 … +0.392) | +0.036 | +0.467 (−0.30 … +1.24) | −0.018 (−0.078 … +0.043) | 23 / 11 |
| lookahead(R1) − PPO best | **+0.347 (+0.108 … +0.585)** | +0.174 | +0.666 | +0.229 (+0.039 … +0.419) | 48 / 11 |
| lookahead(R1) − line_ahead | +0.247 (−0.036 … +0.531) | | | +0.159 | 24 / 9 |
| lookahead(R1) − lookahead(full_3366240) | **+0.095 (+0.019 … +0.172)** | +0.027 | +0.106 | +0.165 (+0.002 … +0.328) | 31 / 13 |
| lookahead(R1) − R1 | +0.273 (−0.010 … +0.555) | | | +0.167 (+0.013 … +0.321) | 25 / 8 |

**Lookahead with R1** (`experiments/20261206-0016_sweep_R1_lookahead_val_v2/`, same method as Phase 3.1: four
candidates played 2 decision intervals on an env copy, scored r₁ + γr₂ + γ²V(s₂), here with R1's actor and critic).
Chosen candidate: line_ahead **45.1 %**, PPO deterministic 28.5 %, PPO sampled 14.6 %, nearest 11.8 % (Phase 3.1 with
`full_3366240`: PPO deterministic 87 %). R1's critic overrides its own actor most of the time and prefers the rules'
orders, mostly line_ahead. 2.7 s per decision, 12.4 min for the 60 fires with 8 workers (CPU).

**Reading.** Most of the gain comes from the windy band (+0.47 vs nearest, wide interval: a few fires decide it); on
the full band the lookahead only ties nearest. The useful product of this fine-tune is its **critic**, not its actor.
Caveat: val-v2 has now been used to compare many variants (Phase 2, 3 and this run), so a small gain can partly be
selection; only a confirmation on fires not used for choices (or the test set, D232) settles it.

## 2. The run (`experiments/20261205-1818_finetune_R1/`)

| | value |
|---|---|
| decisions | **261,120** (stopped by `decisions`, 4.77 active h of the 5 h limit) |
| masked actions taken | 0 of 138,240 checked (last attempt) |
| checkpoints | 43,520 · 84,480 · 122,880 (GPU) · 151,040 · 176,640 · 197,120 · 217,600 · 240,640 (CPU) |
| speed incl. updates | GPU 21–27 decisions/s, CPU 11–14 decisions/s |
| in-run eval (12 val-v2 fires, nearest −0.451) | 51 k −0.557 · 102 k −0.541 · 151 k −0.566 / −0.590 · 202 k −0.501 · 251 k −0.566: flat |
| updates | approx_kl 0.02–0.09, clip fraction 0.10–0.28 (large: often 2–4 × the early values), entropy −3.1 … −3.5, explained variance 0.4 at first, then 0.8–0.95 |

**Attempts (`restarts.json`).**

| # | device | what happened |
|---|---|---|
| 1 | GPU | 18:18 start from the clone; at 18:21, after the first update, one env worker died (no Python error) → trainer exit 1; Windows logged BlueScreen reports at that second |
| 2 | GPU | 18:22 restart; ~18:25 the **PC crashed and rebooted** (WHEA corrected PCIe errors from the GPU, as on 2026-12-05 morning) |
| 3 | CPU | 18:32 resumed (no checkpoint yet → fresh from the clone); stopped by hand at 18:46 to try the GPU once more (Charbel) |
| 4 | GPU | 18:46 fresh; ran 1.5 h, checkpoints 43,520 and 84,480, 122,880; stopped by hand at 20:19 right after the checkpoint (PC switched off) |
| 5 | GPU | 20:38 resumed from 122,880; at 21:00 (151,040) one env worker died again → exit 1 |
| 6 | CPU | 21:00 resumed from 122,880 on CPU only (rule: one more GPU crash → CPU); finished 00:14, exit 0 |

So the GPU path crashed 3 times in 4 GPU attempts (twice a dying env worker right after an update, once the whole
machine); the CPU path never crashed. The crash safety worked as built: no work older than one checkpoint was lost,
and `--finetune-resume` continued the same run after the shutdown and after the crashes. **Recommendation:** R2 and R3
on CPU (~5 h each for ~230–260 k decisions), or on the training PC.

## 3. Files

| what | where |
|---|---|
| run (config, seed, commit, logs, restarts/resume/done, eval.jsonl; zips gitignored) | `experiments/20261205-1818_finetune_R1/` |
| val-v2 scoring + pairs | `experiments/20261206-0016_sweep_R1_val_v2/` (`episodes.csv`, `analyze_R1.py`, `analysis_R1.json`) |
| lookahead with R1 | `experiments/20261206-0016_sweep_R1_lookahead_val_v2/` (`lookahead.py` = Phase 3.1 script + `--model`, `episodes.csv`, `choices.csv`, `summary.json`) |

## 4. Next (waiting for your OK; nothing started)
- R2: start `full_3366240`, anchored to it, β 0.05 · lr 1e-4 · ent 0.005 (CPU recommended).
- Worth considering after the sweep: the lookahead's gain comes from the fine-tuned critic; a lookahead with R2's / R3's
  critic is part of each run's scoring anyway.
