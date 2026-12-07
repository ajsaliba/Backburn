# GATE A: unit-centric actor by imitation (2026-12-06)

**Result: PASSED.** Rule (PLAN_LONGRUN §A): held-out sector accuracy ≥ 70 % AND val-v2 mean ≥
R1's policy (−1.202). Sector accuracy 0.925 (nearest's held-out labels) ≥ 0.70;
val-v2 mean **-1.1630** ≥ −1.202. Next (B, after the human "go"): B: PPO fine-tune of the new network.

Model: `experiments/20261206-2007_unitnet_imitation/model.zip` (`_UnitPolicy`, D241; R1's critic unchanged), imitation only on the GPU
(cuda), 57941 training rows, best held-out epoch 2. Val: `experiments/20261206-2020_unitnet_val_v2`.
R1 re-scored in the same run reproduces its sweep returns (max |diff| 0).

## 1. Held-out imitation metrics
Sector accuracy = argmax sector equals the label, present units; move recall = the same, only where the label moves the
unit to another sector; whole action = all 26 parts equal. Held-out rows: DAgger's own held-out teacher episodes
(re-found from the rows: 488 / 500 calm and 465 / 500
windy episode starts were detected, so 2412 rows are held where the clone's fit held 2,305: a few
rows the old clone trained on, none the new network trained on) and every 10th PPO-LEI round-1 episode.

| policy | set | CE | sector acc. | move recall | whole action |
|---|---|---|---|---|---|
| **U1 (new, best epoch 2)** | nearest labels (2412 rows) | 2.99 | 0.925 | 0.317 | 0.580 |
| **U1 (new, best epoch 2)** | lookahead labels (1704 rows) | 16.97 | 0.760 | 0.257 | 0.154 |
| R1 | nearest labels (2412 rows) | 5.06 | 0.902 | 0.322 | 0.483 |
| R1 | lookahead labels (1704 rows) | 20.55 | 0.795 | 0.292 | 0.302 |
| DAgger clone, keep bonus on | nearest labels (2412 rows) | 4.82 | 0.909 | 0.329 | 0.516 |
| DAgger clone, keep bonus on | lookahead labels (1704 rows) | 22.30 | 0.785 | 0.266 | 0.240 |
| DAgger clone, bonus 0 (old network alone) | nearest labels (2412 rows) | 17.64 | 0.474 | 0.663 | 0.119 |
| DAgger clone, bonus 0 (old network alone) | lookahead labels (1704 rows) | 35.97 | 0.406 | 0.446 | 0.016 |

**Reading:** the teacher keeps a unit's sector ~87 % of the time, so sector accuracy mostly measures "stays put" (the
untrained head already scored 0.87). The "55 %" reference is the old network without its keep bonus (0.47 here).
Move recall is the informative number.

Epochs (Adam 1e-3, batch 256, early stop after 3 epochs without a better held-out CE):

| epoch | train CE | held CE (all) | nearest: sector / move recall / whole | lookahead: sector / move recall / whole |
|---|---|---|---|---|
| 1 | 14.53 | 14.46 | 0.887 / 0.322 / 0.465 | 0.711 / 0.247 / 0.066 |
| 2 (kept) | 8.73 | 8.78 | 0.925 / 0.317 / 0.580 | 0.760 / 0.257 / 0.154 |
| 3 | 7.76 | 10.87 | 0.934 / 0.438 / 0.605 | 0.730 / 0.327 / 0.121 |
| 4 | 7.08 | 12.72 | 0.940 / 0.500 / 0.622 | 0.726 / 0.362 / 0.124 |
| 5 | 6.77 | 11.37 | 0.875 / 0.456 / 0.372 | 0.698 / 0.275 / 0.079 |

The fit was unstable: the lookahead-label CE jumps between epochs (those labels mix four candidates, incl. sampled
PPO orders), and the combined held-out CE chose epoch 2 although later epochs followed nearest's moves better.
The selection rule was fixed before training and was not changed after seeing val.

## 2. Val-v2, 60 fires (policy alone, deterministic)

| policy | mean return |
|---|---|
| U1 | -1.1630 |
| R1 (re-scored) | -1.2018 |
| nearest | -1.0850 |
| line_ahead | -1.1766 |
| do_nothing | -2.6452 |
| L1 = lookahead(R1) | -0.9293 |

Paired differences (mean, 95 % CI, fires better / worse; then calm / windy / full):

| pair | all fires | calm | windy | full |
|---|---|---|---|---|
| U1 − R1 (re-scored) | +0.039 (-0.040 … +0.118), better on 14, worse on 13 | +0.017 (-0.016 … +0.050) | +0.003 (-0.204 … +0.210) | +0.100 (-0.058 … +0.259) |
| U1 − nearest | -0.078 (-0.178 … +0.022), better on 17, worse on 16 | +0.015 (-0.007 … +0.036) | -0.179 (-0.479 … +0.121) | -0.084 (-0.220 … +0.052) |
| U1 − line_ahead | +0.014 (-0.047 … +0.074), better on 17, worse on 10 | +0.007 (-0.050 … +0.063) | -0.057 (-0.215 … +0.101) | +0.092 (-0.005 … +0.189) |
| U1 − L1 = lookahead(R1) | -0.234 (-0.535 … +0.068), better on 11, worse on 22 | -0.022 (-0.076 … +0.032) | -0.646 (-1.623 … +0.331) | -0.067 (-0.203 … +0.069) |

## 3. Notes
- U1 model.zip SHA-256 `1bcd9e58eaed60a5ae629302507b13379ce9b7ab394e9b668c6e07e754bed6b3`, set read-only. The 113 existing models: `protect.py verify` at this STOP → **unchanged**.
- Time: imitation 8 min on the GPU (5 epochs, 1.4 min each); val-v2 scoring 2 min (6 CPU workers).
- U1 ties R1 (+0.039, CI −0.040 … +0.118) and stays below nearest (−0.078, CI −0.178 … +0.022) and far below
  L1 (−0.234). It passes the gate as written; it is not yet a better commander than the rules.
- Lookahead variants (C), smoke on 3 mid-length val-v2 fires (29–37 decisions; L1 mode reproduces L1's returns):
  L1 −0.134 · L2 −0.150 · L3 −0.330 · L4 −0.378 (3 fires: no conclusion; L3 / L4 lost on val_bentael_01_24).
  Seconds per decision: L1 1.4 · L2 1.7 · L3 1.5 · L4 3.5.
