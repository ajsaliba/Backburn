# PPO-LEI round 1 (2026-12-06)

**Plan:** `PLAN_FINAL_PUSH_2026-12-06.md` §1 (D239). **Start model** M0 = `experiments/20261205-1818_finetune_R1/model.zip`. Settings fixed: β 0.1 · lr 1e-4 · ent 0.002; reward, env, spaces frozen (contract v3). Val-v2 only, never a test set. Driver: `experiments/20261206-1310_lei/lei.py`, state `state.json`, log `lei.log`.

## Verdict (gate)

| | val-v2 mean (60 fires) |
|---|---|
| LA(M1) | -0.981 |
| LA(R1) | -0.929 |
| nearest | -1.085 |
| line_ahead | -1.177 |
| R1 | -1.202 |
| M1 | -1.275 |
| D1 | -1.274 |
| do_nothing | -2.645 |

- M1 − R1 = **-0.073** (gate ≥ +0.05)
- LA(M1) − LA(R1) = **-0.052** (gate ≥ +0.03)
- **FAILED** → stop: round 1 failed the gate; round 2 is skipped (plan §3)
- R1 re-scored in the same run: max |difference| to its earlier val-v2 returns 0 (0 = same code and simulator)

## Paired differences (95 % t-intervals over the fires; positive = the first is better)

| pair | all | calm | windy | full | better / worse |
|---|---|---|---|---|---|
| M1 − nearest | -0.190 (-0.315 … -0.065) | -0.014 | -0.284 | -0.299 | 14 / 19 |
| M1 − line_ahead | -0.098 (-0.191 … -0.005) | -0.022 | -0.161 | -0.123 | 15 / 15 |
| M1 − R1 | -0.073 (-0.150 … +0.004) | -0.012 | -0.102 | -0.114 | 8 / 19 |
| M1 − LA(R1) | -0.345 (-0.655 … -0.036) | -0.051 | -0.751 | -0.281 | 10 / 23 |
| M1 − do_nothing | +1.371 (+0.898 … +1.843) | +0.949 | +1.899 | +1.330 | 56 / 3 |
| D1 − nearest | -0.189 (-0.315 … -0.063) | -0.018 | -0.287 | -0.289 | 12 / 20 |
| D1 − line_ahead | -0.098 (-0.193 … -0.002) | -0.026 | -0.165 | -0.113 | 14 / 17 |
| D1 − R1 | -0.072 (-0.154 … +0.010) | -0.016 | -0.105 | -0.105 | 8 / 19 |
| D1 − LA(R1) | -0.345 (-0.651 … -0.038) | -0.054 | -0.754 | -0.272 | 10 / 24 |
| D1 − do_nothing | +1.371 (+0.898 … +1.844) | +0.946 | +1.895 | +1.340 | 55 / 4 |
| LA(M1) − nearest | +0.104 (-0.136 … +0.344) | +0.023 | +0.381 | -0.079 | 22 / 12 |
| LA(M1) − line_ahead | +0.195 (-0.086 … +0.477) | +0.015 | +0.503 | +0.097 | 22 / 10 |
| LA(M1) − R1 | +0.221 (-0.060 … +0.501) | +0.025 | +0.563 | +0.105 | 23 / 10 |
| LA(M1) − LA(R1) | -0.052 (-0.098 … -0.006) | -0.014 | -0.086 | -0.062 | 11 / 19 |
| LA(M1) − do_nothing | +1.664 (+1.087 … +2.241) | +0.986 | +2.564 | +1.550 | 56 / 3 |

## a) Play: the lookahead on training fires

300 fires (calm + windy, train tiles, seeds new for this round), 15,302 decisions, 59.3 min on 7 CPU workers. Mean return calm -3.131, windy -3.375; fire out 36%, escaped 1%, cut off at 6 h 63% (return-to-go bootstrapped with M0's critic there). Chosen: ppo_det 28.9%, ppo_sample 15.2%, nearest 15.1%, line_ahead 40.9%; the chosen order equals M0's deterministic order in 32.6% of decisions (what the distillation can change). Lowest RAM available while playing: 0.34 GB.

## b) Distill

13,598 training + 1,704 held-out decisions (every 10th episode held out), device cuda, ≤ 8 epochs, lr 0.0001, batch 256, KL weight 0.1, value weight 0.5.

| held-out | M0 (epoch 0) | D1 (best epoch 7) |
|---|---|---|
| −log π(lookahead's order) | 20.550 | 9.556 |
| per-order agreement | 0.890 | 0.915 |
| whole-order agreement | 0.302 | 0.342 |
| KL to M0 | 0.0000 | 6.4763 |
| critic MSE vs return-to-go | 1.6639 | 3.1806 |

Model `experiments/20261206-1310_lei/checkpoints/r1_distilled.zip` (gitignored), sha256 `4c65649836fe963c…`.

## c) PPO

`experiments/20261206-1531_lei_r1_ppo`: 239,240 decisions, 2.502 active h, stopped by time limit, learner cpu, masked actions taken 0. Attempts: 1 cuda interrupted (no end recorded: machine stopped, rebooted or the supervisor was killed); 2 cpu finished. Model sha256 `a0a597504c788d29…`.

## d) Files

- val-v2 policies: `experiments/20261206-1835_lei_r1_val_v2` · lookahead: `experiments/20261206-1839_lei_r1_lookahead_val_v2`
- round folder: `experiments/20261206-1310_lei/r1` (play_summary.json, play_episodes.jsonl, distill_history.json, analysis.json, logs)

## Checks before each step

| step | RAM GB | disk GB | test files | architecture | contract |
|---|---|---|---|---|---|
| a) play | 8.34 | 89.7 | unchanged | ok | ok |
| b) distill | 7.64 | 87.2 | unchanged | ok | ok |
| c) PPO | 8.46 | 87.1 | unchanged | ok | ok |
| c) PPO | 6.02 | 79.5 | unchanged | ok | ok |
| d) score | 9.19 | 79.4 | unchanged | ok | ok |
