# Fine-tune Phase 3, 2026-12-05: lookahead, better clone, crash-safe fine-tune mode

**Plan:** revised Phase 3 brief of 2026-12-05 (3.1 → 3.4), after [Phase 2](PHASE2_2026-12-05_hidden_bug_checks.md).
**Set:** val-v2, 60 fires (calm 22 · windy 19 · full 19), the same fires and seeds as the validation report; never a
test set. **Code:** sim-v3 (`config_hash ed3679a7f49d`, identical to the code the 72 h run trained on).
**Machine:** i7-13650HX, 16 GB, RTX 4050 laptop (Charbel). **Fallback:** local tag `fallback-2026-12-05` (= `0408cfc`);
nothing that existed before was overwritten, every output is in a new folder.
**Decisions:** D233 doctrine, D234 lookahead as built, D235 fine-tune mode, D236 DAgger clone (all 🟡 proposed).
All differences are paired over the 60 fires, mean and 95 % t-interval; positive = the first policy is better.

## 0. Verdict

| step | result | consequence |
|---|---|---|
| 3.1 lookahead | **−1.025**: vs nearest **+0.060 (CI −0.189 … +0.309)**, vs PPO best **+0.251 (+0.022 … +0.481)** | best commander we have, but a **tie** with nearest; slow (1.8 s / decision) |
| 3.2a doctrine | −1.084 = nearest (+0.0008) | its village rule never fires on val-v2; teacher stays nearest |
| 3.2b DAgger clone | best **−1.236**: vs nearest −0.151 (−0.246 … −0.055), vs run clone **+0.201 (+0.044 … +0.358)** | better clone, but below the −1.2 bar → sweep starts from `full_3366240` |
| 3.2c clone the lookahead | **skipped** | the rule: only if 3.1 beats nearest; it does not |
| 3.3 crash safety | built; **crash test passed**: killed at 2,560, resumed, finished 15,360 (§4.2); found + fixed a false restart after a shutdown crash | the 3.4 sweep can survive a crash |
| hardware | **the laptop bluescreened 3 times** under PPO on its GPU (§4.3) | fine-tune runs on CPU here, or on the training PC |
| 3.4 sweep | **not started** (STOP as asked); command and finish time in §5 | waits for your go |

Honest summary: nothing in Phase 3 beats nearest with a confidence interval above zero. The lookahead ties it and
clearly beats PPO; the new clone clearly beats the old clone and still loses to nearest.

## 1. 3.1 Critic-guided lookahead (D231 → D234)

**What it does.** At every decision, four candidate orders: PPO deterministic, PPO sampled, nearest, line_ahead. Each
is played on a copy of the env for 2 decision intervals (10 sim-minutes: the candidate's order first, then the same
policy), scored `r₁ + γ r₂ + γ² V(s₂)` with `V` the critic of `full_3366240`, and the best candidate's order is
executed in the real env. Env copies are `copy.deepcopy` with the tiles, config and Rothermel tables shared
(~130 ms per copy; a copy steps bit-identically to the original, checked).
Folder: `experiments/20261205-1359_phase3_lookahead_val_v2/` (`lookahead.py`, `analyze.py`, `episodes.csv`, `choices.csv`, `analysis.json`).

| policy | mean return | contained |
|---|---|---|
| **lookahead** | **−1.025** | 70 % |
| nearest | −1.085 | 75 % |
| line_ahead | −1.177 | |
| PPO best `full_3366240` | −1.276 | 63 % |
| do-nothing | −2.645 | |

| lookahead vs | mean diff | 95 % CI | better / worse fires |
|---|---|---|---|
| nearest (all 60) | +0.060 | −0.189 … +0.309 | 19 / 26 |
| nearest, full band (19) | −0.182 | −0.352 … −0.012 | |
| PPO best | **+0.251** | **+0.022 … +0.481** | 41 / 10 |
| line_ahead | +0.152 | −0.128 … +0.431 | |
| do-nothing | +1.62 | | |

Chosen candidate (1,937 decisions): PPO deterministic 87.2 %, PPO sampled 6.3 %, nearest 4.5 %, line_ahead 2.0 %
(249 overrides of PPO's own order). Cost: 1.79 s per decision, 58 s per fire with 8 workers.

**Reading.** The critic is good enough to veto PPO's worst orders (the gain over PPO is real), not good enough to
find better plans than the rule: it loses to nearest on the hardest band (full). A tie is reported as a tie.

## 2. 3.2a Doctrine teacher (D233)

`doctrine` = nearest, plus two rules: (1) a **new fire** (any burning footprint other than the largest) gets the
closest engine at once; (2) a **village** (value > 0.75) the fire reaches within **30 min** (threat-map arrival) gets
the closest free engine on ATTACK and helicopter on DROP on the village side. Thresholds in
`configs/baselines.yaml doctrine` (🔴). Folder: `experiments/20261205-1408_phase3_val_v2_doctrine/`.

| | value |
|---|---|
| doctrine val-v2 | −1.084 (nearest −1.085) |
| doctrine − nearest | +0.0008 (CI −0.0008 … +0.0025), different on 5 fires |
| rule 1 (new fire) acted | 134 decisions in 10 fires |
| rule 2 (village ≤ 30 min) acted | **0** (even at 60 min: 0; arrival ≤ 60 min is ≤ 0.4 % of blocks on val-v2) |

The village rule cannot matter on this set: val-v2 fires rarely get near a village inside an hour. Teacher for 3.2b:
**nearest** (the tie goes to the simpler rule).

## 3. 3.2b DAgger-lite clone of nearest (D236)

**Why.** Phase 2 showed the run's clone never learned to *move* units (7.6 % recall of the teacher's sector changes):
it copied "stay where you are". Behaviour cloning only sees the teacher's states; DAgger lets the learner play, asks
the teacher what it would have done in the learner's states, and adds those labels.

**How.** 1,000 nearest episodes on calm + windy (each decision kept with probability 0.5 → 24,338 samples), fit 0;
then 3 rounds of 300 learner episodes labelled by nearest (46.8 k samples in all), refit after each. The "keep the
current sector" bonus was lowered 4 → 2 → 1 over the rounds as asked, and the final data set was also fitted at 4 and 2.
Held-out: the last 10 % of teacher episodes per stage (2,305 samples, 3,179 sector moves). 87 min in all.
Folder: `experiments/20261205-1413_phase3_dagger/` (`dagger.py`, `best_clone.json`, the console log; models and
samples gitignored).

| fit | data | bonus | whole action | sector | move recall | val-v2 |
|---|---|---|---|---|---|---|
| run clone (Phase 2) | teacher, calm | 4 | 42.2 % | 88.2 % | 7.6 % | −1.437 |
| fit0 | teacher | 4 | 54.5 % | 91.3 % | 31.0 % | −1.243 |
| fit1 | + round 1 | 2 | 49.5 % | 89.2 % | 28.4 % | — |
| fit2 | + round 2 | 1 | 33.2 % | 83.3 % | 46.2 % | — |
| fit3 | all | 1 | 35.4 % | 83.9 % | 41.3 % | −1.248 |
| fit3_keep2 | all | 2 | 47.9 % | 88.6 % | 36.7 % | −1.240 |
| **fit3_keep4** | all | 4 | 52.0 % | 90.9 % | 33.2 % | **−1.236** |

(The run clone's agreement was measured on calm only; the others on calm + windy.)
val-v2 folder: `experiments/20261205-1540_phase3_val_v2_dagger_clones/`.

| best clone `fit3_keep4` vs | mean diff | 95 % CI |
|---|---|---|
| nearest | −0.151 | −0.246 … −0.055 |
| run clone | **+0.201** | **+0.044 … +0.358** |
| PPO best | +0.041 | −0.255 … +0.336 |

**Reading.** DAgger closed 0.20 of the 0.35 gap between the old clone and its teacher, and the clone is as good as 72 h
of PPO. A lower bonus makes the clone move units more (recall up) but agree less overall; the score barely changes.
It stays below **−1.2**, the bar in the brief, so the 3.4 sweep starts from `full_3366240`.
3.2c (clone the lookahead's choices) was skipped: its condition, "3.1 beats nearest", is not met.

## 4. 3.3 Crash safety and fine-tune mode (D235)

### 4.1 What was built
`scripts/train_commander.py --finetune R1|R2|R3 [--start zip] [--anchor start|zip] [--supervise] [--finetune-smoke]`
(private `src/agents/_finetune.py`, settings `configs/training.yaml finetune`, how-to in `docs/how-training-works.md`).

- **Start + anchor selectable.** Starts from a checkpoint (default `full_3366240`) with the source run's training
  config and reward scale; refuses if the simulator hash differs. The BC-KL anchor is the start model itself (or any
  zip) with a **constant** β.
- **Checkpoints.** Every 30 min of active time (pauses do not count): written as `ft_<n>.tmp.zip`, then renamed, then
  `resume.json` (atomic write). A crash mid-write leaves the previous checkpoint intact.
- **Supervisor.** Runs the training as a child process; on a crash restarts it from the last checkpoint (new seed per
  attempt, so the same episodes are not replayed), at most 5 restarts, gives up at once on 2 crashes within 10 min (a
  crash loop). Every attempt is in `restarts.json` (exit code, last checkpoint, outcome).
- **Tests.** `tests/test_finetune_doctrine.py` (give-up rule, atomic write, constant β with another anchor, the doctrine
  rules); 31 tests passed with `test_agents` and `test_line_ahead`.

### 4.2 Crash test (kill the child)
Smoke run `--finetune R1 --finetune-smoke --supervise` on **CPU** (`CUDA_VISIBLE_DEVICES=-1`, real sizes: 10 envs,
2,560-decision rollouts, 15,360 decisions, checkpoint every 1.5 min). Folder `experiments/20261205-1608_finetune_R1_smoke/`.

| time | what happened | where it shows |
|---|---|---|
| 16:08:08 | attempt 1 starts (seed 1) | `restarts.json` |
| 16:11:40 | checkpoint `ft_2560.zip` + `resume.json` (160 s active) | `checkpoints/`, `resume.json` |
| 16:12:03 | **training process killed** (`taskkill /F` on the inner python, not the supervisor) | |
| 16:12:04 | supervisor records attempt 1: exit 0xFFFFFFFF, last checkpoint `ft_2560`, `crashed` | `restarts.json` |
| 16:12:14 | attempt 2 starts after the 10 s smoke wait (30 s in real runs) and **resumes**: "2,560 / 15,360 decisions done, seed 1001" | `logs/train.log` |
| 16:27:10 | attempt 2 reaches 15,360 decisions, writes `model.zip` and `done.json` (4 more checkpoints, 0 masked actions in 12,800 checked) | `done.json` |
| 16:27:47 | **found a bug:** the process then died *while shutting down* (exit 0xC0000005, access violation, after the env workers closed); the supervisor counted it as a crash and started attempt 3 from `ft_12800` | `restarts.json` attempt 2 |
| 16:30 | attempt 3 stopped by hand before it could overwrite `model.zip` (`model.zip` and `done.json` kept from 16:27:10) | file times |

**Fix (same commit as this report):** an attempt counts as *finished* when it wrote `done.json` (its last file, after
`model.zip`), whatever its exit code; the outcome then reads `finished (exit 0x… after done.json)` (`_finished_by` in
`src/agents/_finetune.py`, one new test; 32 tests pass). Without the fix, every sweep variant would have redone its last
rollout and still finished, so no result would have been wrong, but the restart is wasted and confusing.
The records of attempts 1–3 stay as they are in `restarts.json` (attempt 3 has no end: it was stopped by hand).

**Speed on CPU, updates included:** rollouts after the first took 168–186 s for 2,560 decisions = **14–15 decisions/s**
(collection alone ~30/s; the PPO update on CPU takes about half of the time). The update statistics look healthy
(approx_kl 0.012–0.027, clip fraction 0.07–0.11, explained variance 0.93–0.98).

### 4.3 Hardware finding: the laptop bluescreens under PPO on the GPU
Three Windows crashes (bugchecks 0x3B and 0x1E) about 1–2 min after each smoke start, each preceded by WHEA-Logger 17
corrected PCIe errors from the NVIDIA GPU (PCI 10DE:28E1, RTX 4050 Laptop). The DAgger fits and all evaluations (also on
that GPU) did not crash. User-mode Python cannot bluescreen Windows, so this is the GPU link / driver under sustained
PPO load, not a bug in the code. Records kept as they are: `experiments/20261205-1545_finetune_R1_smoke/` (a real code
bug, `KeyError: 'pause_recheck_s'` because the source run predates D229: the supervisor restarted 5 times and gave up as
designed; fixed in `56505a6`), `-1556_` and `-1603_finetune_R1_smoke/` (machine crashes, no checkpoint yet).
**Rule from now on:** on this laptop fine-tune with `CUDA_VISIBLE_DEVICES=-1` (CPU); the 72 h run's training PC was fine
on its GPU for 69 h.

## 5. 3.4 Overnight sweep: ready, not started

Start `full_3366240` (the clone scored −1.236 < −1.2), anchor = the start model, stage full, ~350 k decisions each:

| run | β (BC-KL to start) | lr | ent |
|---|---|---|---|
| R1 | 0.1 | 1e-4 | 0.002 |
| R2 | 0.05 | 1e-4 | 0.005 |
| R3 | 0.2 | 5e-5 | 0.001 |

Each ends with the 60-fire val-v2 score, paired vs the start model and vs nearest; results in
`experiments/<stamp>_phase3_sweep/sweep.json`. Driver: `experiments/20261205-1610_phase3_sweep_plan/run_sweep.py`.

**The one command** (repo root, branch `work/2026-12-05` at this commit). On this laptop, in PowerShell, CPU only and
detached so a closed terminal does not stop it (turn off sleep first):

```powershell
$env:CUDA_VISIBLE_DEVICES='-1'; Start-Process -WindowStyle Minimized -FilePath .venv\Scripts\python.exe -ArgumentList 'experiments\20261205-1610_phase3_sweep_plan\run_sweep.py' -RedirectStandardOutput "$env:TEMP\phase3_sweep.log" -RedirectStandardError "$env:TEMP\phase3_sweep.err"
```

On the training PC (its GPU ran the 72 h run for 69 h without trouble): `.venv\Scripts\python experiments\20261205-1610_phase3_sweep_plan\run_sweep.py`.

**Expected finish.**

| machine | speed (updates included) | per variant (350 k) | + val-v2 (60 fires) | all three |
|---|---|---|---|---|
| this laptop, CPU | 14–15 decisions/s, **measured** in §4.2 | ~6.7–7 h | ~10 min | **~21 h** |
| training PC, GPU | ~25 decisions/s, **estimate** from the 72 h run, not measured for fine-tune | ~3.9 h | ~5 min | **~12 h** |

Progress: `experiments/<stamp>_finetune_R<n>/logs/train.log` (one line per rollout with ETA), `restarts.json`,
and `sweep.json` after each variant.

## 6. Files

| what | where |
|---|---|
| lookahead | `experiments/20261205-1359_phase3_lookahead_val_v2/` |
| doctrine | `src/baselines/_doctrine.py`, `configs/baselines.yaml doctrine`, `experiments/20261205-1408_phase3_val_v2_doctrine/` |
| DAgger | `experiments/20261205-1413_phase3_dagger/`, `experiments/20261205-1540_phase3_val_v2_dagger_clones/` |
| fine-tune mode | `src/agents/_finetune.py`, `src/agents/_bc_kl.py`, `scripts/train_commander.py`, `configs/training.yaml finetune` |
| smoke / crash runs | `experiments/20261205-1545_…`, `-1556_…`, `-1603_…`, `experiments/20261205-1608_finetune_R1_smoke/` (the crash test) |
| sweep driver | `experiments/20261205-1610_phase3_sweep_plan/` (`run_sweep.py`, `analyze.py`) |
