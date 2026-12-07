# Long run B: PPO fine-tune of U1b, close-out (2026-12-07)

Rules: `PLAN_LONGRUN_2026-12-06.md` §B2 (committed 61fac8a before the start) and §D (the Monday rule, written before any
of the night's numbers). Val-v2 only; the test set was not run.

## 1. What ran
- Start + anchor U1b; β 0.1 · lr 1e-4 · ent 0.002; learner CUDA (one attempt, no crash, no restart, no NaN); 10 workers;
  seed 1. Folder `experiments/20261207-0333_longrun_B_ppo`; driver `experiments/20261207-0333_longrun_B_driver`.
- A first attempt (03:23) logged the anchor KL as inf (torch underflow with U1b's peaked head); stopped after 2
  iterations, ABANDONED.txt; KL computed from log-probabilities instead (D243, identical wherever finite); restarted 03:33.
- **Ended early:** the laptop went into standby at 06:31 (Kernel-Power 566 / 507) and woke at 09:03; training was frozen
  in between and the driver then applied the 08:40 wall-clock stop. Active training ≈ 2.6 h of the planned 4.75 h;
  last checkpoint ft_104960 (06:09). RAM was at 15.4 / 15.7 GB. Check 2 (due ~06:40) never ran.
- Training's own 12-fire val-v2 eval: 51,200: -0.475; 102,400: -0.477 (nearest -0.451 on the same fires).

## 2. 20-fire checks (first 20 val-v2 fires) and B best
Reference: U1b on the same 20 fires -0.5036.

| checkpoint | decisions | how | 20-fire mean | − U1b |
|---|---|---|---|---|
| ft_64000 | 64,000 | rule check 1 (90 active min) | -0.5060 | -0.0024 |
| ft_84480 | 84,480 | added step (team 09:10) | -0.4989 | +0.0047 |
| ft_104960 | 104,960 | added step (team 09:10) | -0.5246 | -0.0210 |

The written rule checked only ft_64000. **Added step (not in the written rule, team 09:10):** ft_84480 and ft_104960
got the same 20-fire check; B best = the best of all checked checkpoints on val = **ft_84480**. The 20 selection fires
are inside the 60, so B best's 60-fire mean is slightly optimistic. A lookahead run with ft_64000 that had started
before the added step was stopped part-way (folder marked ABANDONED.txt); ft_64000's 60-fire policy score is kept
below as "B 64k" for information.

## 3. Val-v2, 60 fires (mean return, higher is better)

| policy | mean |
|---|---|
| L1 = LA(R1) | -0.9293 |
| LA(U1) | -0.9457 |
| LA(U1b) | -0.9514 |
| LA(B) | -1.0477 |
| nearest | -1.0850 |
| B 64k | -1.1043 |
| B best | -1.1071 |
| U1b | -1.1116 |
| U1 | -1.1630 |
| line_ahead | -1.1766 |
| R1 | -1.2018 |
| do_nothing | -2.6452 |

## 4. The Monday rule (§D): candidate − L1, paired 95 % t-interval over the 60 fires

| candidate | mean (95 % CI), fires better / worse | CI entirely above 0? |
|---|---|---|
| LA(B) | -0.118 (-0.381 … +0.144), better on 15, worse on 17 | no |
| LA(U1b) | -0.022 (-0.061 … +0.017), better on 12, worse on 19 | no |
| LA(U1) | -0.016 (-0.077 … +0.044), better on 15, worse on 15 | no |
| B best | -0.178 (-0.398 … +0.043), better on 11, worse on 23 | no |
| U1b | -0.182 (-0.412 … +0.048), better on 8, worse on 26 | no |
| U1 | -0.234 (-0.535 … +0.068), better on 11, worse on 22 | no |
| R1 | -0.273 (-0.555 … +0.010), better on 8, worse on 25 | no |

**Final commander: L1 = LA(R1).** No candidate beats L1 with a CI above zero, so L1 stays.
Best pure policy (no lookahead): **B best** (-1.1071). L2–L4 were not scored on the 60 fires (only
their smokes); they are not candidates in this close-out.

## 5. Other paired differences

| pair | mean (95 % CI), fires better / worse |
|---|---|
| B best − U1b | +0.005 (-0.083 … +0.092), better on 15, worse on 5 |
| B best − U1 | +0.056 (-0.098 … +0.210), better on 16, worse on 17 |
| B best − R1 | +0.095 (-0.028 … +0.217), better on 19, worse on 13 |
| B best − nearest | -0.022 (-0.130 … +0.086), better on 12, worse on 13 |
| LA(B) − LA(U1b) | -0.096 (-0.360 … +0.168), better on 15, worse on 11 |
| L1 = LA(R1) − nearest | +0.156 (-0.080 … +0.392), better on 23, worse on 11 |
| L1 = LA(R1) − line_ahead | +0.247 (-0.036 … +0.531), better on 24, worse on 9 |

## 6. Reading
PPO from U1b did not move the policy in 2.6 active hours: the 20-fire checks stay within ±0.02 of U1b, the 12-fire
training eval was flat, and on 60 fires B best is within noise of U1b (+0.005, CI −0.083 … +0.092). As the
lookahead's actor + critic, B is worse than U1b (LA(B) − LA(U1b) −0.096, wide CI: a few fires, not a steady shift). The
lookahead (L1) remains the best commander; note that even L1 − nearest (+0.156) has a CI that touches zero on 60 fires.
