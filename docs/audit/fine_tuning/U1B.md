# U1b: unit-centric actor, imitation with moves up-weighted (2026-12-06)

Rule (PLAN_LONGRUN §A2, committed 3209a46 before training): moves and stays of each present unit's sector carry
equal total weight (training rows: 577,557 stays, 175,676 moves → w_stay 0.6521, w_move 2.1438);
epoch = highest pooled held-out move recall. Same network, start (R1 + a fresh head, seed 1), data and held-out rows as U1.
Model: `experiments/20261206-2145_unitnet_U1b_imitation/model.zip` (read-only). GPU (cuda), ~1.3 min per epoch.

## 1. Held-out imitation metrics

| policy | labels | sector acc. | move recall | whole action | CE |
|---|---|---|---|---|---|
| R1 | nearest | 0.902 | 0.322 | 0.483 | 5.06 |
| R1 | lookahead | 0.795 | 0.292 | 0.302 | 20.55 |
| U1 (epoch 2, by held CE) | nearest | 0.925 | 0.317 | 0.580 | 2.99 |
| U1 (epoch 2, by held CE) | lookahead | 0.760 | 0.257 | 0.154 | 16.97 |
| **U1b (epoch 9, by move recall)** | nearest | 0.925 | 0.821 | 0.560 | 2.56 |
| **U1b (epoch 9, by move recall)** | lookahead | 0.658 | 0.488 | 0.102 | 29.99 |

| epoch | pooled move recall | nearest: move recall / whole | lookahead: move recall / whole | held CE |
|---|---|---|---|---|
| 0 | 0.000 | 0.000 / 0.000 | 0.000 / 0.004 | 64.38 |
| 1 | 0.384 | 0.456 / 0.322 | 0.320 / 0.047 | 17.45 |
| 2 | 0.485 | 0.579 / 0.546 | 0.401 / 0.090 | 11.66 |
| 3 | 0.527 | 0.635 / 0.498 | 0.431 / 0.094 | 11.45 |
| 4 | 0.577 | 0.716 / 0.561 | 0.454 / 0.102 | 15.04 |
| 5 | 0.500 | 0.630 / 0.306 | 0.386 / 0.059 | 12.69 |
| 6 | 0.618 | 0.780 / 0.555 | 0.474 / 0.103 | 16.36 |
| 7 | 0.630 | 0.799 / 0.501 | 0.479 / 0.089 | 11.66 |
| 8 | 0.637 | 0.810 / 0.511 | 0.483 / 0.092 | 10.84 |
| 9 (kept) | 0.645 | 0.821 / 0.560 | 0.488 / 0.102 | 13.91 |
| 10 | 0.642 | 0.820 / 0.559 | 0.483 / 0.089 | 16.85 |
| 11 | 0.591 | 0.740 / 0.631 | 0.457 / 0.124 | 8.76 |
| 12 | 0.635 | 0.807 / 0.617 | 0.481 / 0.109 | 16.46 |

## 2. Val-v2, 60 fires

| policy | mean return |
|---|---|
| U1b | -1.1116 |
| U1 | -1.1630 |
| R1 | -1.2018 |
| nearest | -1.0850 |
| L1 = LA(R1) | -0.9293 |
| LA(U1) | -0.9457 |
| LA(U1b) | -0.9514 |

Paired differences (mean, 95 % CI, fires better / worse):

| pair | all fires |
|---|---|
| U1b − U1 | +0.051 (-0.049 … +0.152), better on 13, worse on 20 |
| U1b − R1 | +0.090 (+0.008 … +0.172), better on 18, worse on 14 |
| U1b − nearest | -0.027 (-0.081 … +0.028), better on 10, worse on 15 |
| U1 − nearest | -0.078 (-0.178 … +0.022), better on 17, worse on 16 |
| LA(U1) − L1 = LA(R1) | -0.016 (-0.077 … +0.044), better on 15, worse on 15 |
| LA(U1b) − L1 = LA(R1) | -0.022 (-0.061 … +0.017), better on 12, worse on 19 |
| LA(U1b) − LA(U1) | -0.006 (-0.059 … +0.047), better on 16, worse on 12 |

**Higher val-v2 of U1 / U1b: U1b** (-1.1116 vs -1.1630); B starts from it after the human "go".
