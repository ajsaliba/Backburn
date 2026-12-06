# PPO-LEI round 1 (2026-12-06) (SMOKE: tiny sizes, numbers mean nothing)

**Plan:** `PLAN_FINAL_PUSH_2026-12-06.md` §1 (D239). **Start model** M0 = `experiments/20261205-1818_finetune_R1/model.zip`. Settings fixed: β 0.1 · lr 1e-4 · ent 0.002; reward, env, spaces frozen (contract v3). Val-v2 only, never a test set. Driver: `experiments/20261206-1330_lei_smoke/lei.py`, state `state.json`, log `lei.log`.

## Verdict (gate)

| | val-v2 mean (4 fires) |
|---|---|
| LA(M1) | -0.177 |
| LA(R1) | -0.227 |
| nearest | -0.400 |
| line_ahead | -0.262 |
| R1 | -0.352 |
| M1 | -0.403 |
| D1 | -0.404 |
| do_nothing | -1.811 |

- M1 − R1 = **-0.051** (gate ≥ +0.05)
- LA(M1) − LA(R1) = **+0.050** (gate ≥ +0.03)
- **PASSED** → continue: round 2 may start (after the human 'go')
- R1 re-scored in the same run: max |difference| to its earlier val-v2 returns 0 (0 = same code and simulator)

## Paired differences (95 % t-intervals over the fires; positive = the first is better)

| pair | all | calm | windy | full | better / worse |
|---|---|---|---|---|---|
| M1 − nearest | -0.004 (-0.015 … +0.008) | -0.007 |  | +0.000 | 1 / 2 |
| M1 − line_ahead | -0.142 (-0.592 … +0.309) | -0.283 |  | +0.000 | 0 / 2 |
| M1 − R1 | -0.051 (-0.214 … +0.112) | -0.102 |  | +0.000 | 0 / 2 |
| M1 − LA(R1) | -0.177 (-0.740 … +0.386) | -0.354 |  | +0.000 | 0 / 2 |
| M1 − do_nothing | +1.407 (-0.734 … +3.548) | +0.946 |  | +1.869 | 3 / 1 |
| D1 − nearest | -0.004 (-0.015 … +0.008) | -0.007 |  | +0.000 | 1 / 2 |
| D1 − line_ahead | -0.142 (-0.593 … +0.309) | -0.283 |  | +0.000 | 0 / 2 |
| D1 − R1 | -0.051 (-0.214 … +0.112) | -0.102 |  | +0.000 | 0 / 2 |
| D1 − LA(R1) | -0.177 (-0.740 … +0.386) | -0.354 |  | +0.000 | 0 / 2 |
| D1 − do_nothing | +1.407 (-0.734 … +3.548) | +0.945 |  | +1.869 | 3 / 1 |
| LA(M1) − nearest | +0.223 (-0.487 … +0.933) | +0.446 |  | +0.000 | 1 / 0 |
| LA(M1) − line_ahead | +0.085 (-0.185 … +0.356) | +0.170 |  | -0.000 | 2 / 1 |
| LA(M1) − R1 | +0.176 (-0.383 … +0.734) | +0.351 |  | -0.000 | 2 / 1 |
| LA(M1) − LA(R1) | +0.050 (-0.109 … +0.208) | +0.100 |  | -0.000 | 1 / 1 |
| LA(M1) − do_nothing | +1.634 (-0.057 … +3.325) | +1.399 |  | +1.869 | 4 / 0 |

## a) Play: the lookahead on training fires

8 fires (calm + windy, train tiles, seeds new for this round), 444 decisions, 3.0 min on 8 CPU workers. Mean return calm -3.099, windy -4.465; fire out 25%, escaped 0%. Chosen: ppo_det 32.9%, ppo_sample 14.6%, nearest 13.1%, line_ahead 39.4%; the chosen order equals M0's deterministic order in 36.5% of decisions (what the distillation can change). Lowest RAM available while playing: 0.24 GB.

## b) Distill

372 training + 72 held-out decisions (every 10th episode held out), device cuda, ≤ 2 epochs, lr 0.0001, batch 256, KL weight 0.1, value weight 0.5.

| held-out | M0 (epoch 0) | D1 (best epoch 2) |
|---|---|---|
| −log π(lookahead's order) | 34.355 | 27.241 |
| per-order agreement | 0.845 | 0.841 |
| whole-order agreement | 0.125 | 0.083 |
| KL to M0 | 0.0000 | 0.8840 |
| critic MSE vs return-to-go | 136.1364 | 34.8330 |

Model `experiments/20261206-1330_lei_smoke/checkpoints/r1_distilled.zip` (gitignored), sha256 `6bf518cb3a95aeab…`.

## c) PPO

`experiments/20261206-1348_lei_smoke_r1_ppo`: 8,610 decisions, 0.081 active h, stopped by time limit, learner cuda, masked actions taken 0. Attempts: 1 cuda finished. Model sha256 `a57a7a8a161aaf6e…`.

## d) Files

- val-v2 policies: `experiments/20261206-1356_lei_smoke_r1_val_v2` · lookahead: `experiments/20261206-1356_lei_smoke_r1_lookahead_val_v2`
- round folder: `experiments/20261206-1330_lei_smoke/r1` (play_summary.json, play_episodes.jsonl, distill_history.json, analysis.json, logs)

## Checks before each step

| step | RAM GB | disk GB | test files | architecture | contract |
|---|---|---|---|---|---|
| a) play | 5.62 | 90.0 | unchanged | ok | ok |
| b) distill | 8.39 | 90.0 | unchanged | ok | ok |
| c) PPO | 8.25 | 89.9 | unchanged | ok | ok |
| c) PPO | 7.4 | 89.9 | unchanged | ok | ok |
| c) PPO | 7.24 | 89.9 | unchanged | ok | ok |
| d) score | 9.26 | 89.6 | unchanged | ok | ok |
| d) score | 8.37 | 89.6 | unchanged | ok | ok |
