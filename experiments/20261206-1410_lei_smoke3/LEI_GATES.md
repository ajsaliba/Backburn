# PPO-LEI gate decisions (D239)

Every continue / stop decision of the chain, with the numbers that decided it (rules: `PLAN_FINAL_PUSH_2026-12-06.md` §3).

## 2026-12-06 14:09:47: round 1 FAILED (smoke)

- rule: pass if M1 − R1 ≥ +0.05 OR LA(M1) − LA(R1) ≥ +0.03 (means)
- M1 -0.670 vs R1 -0.352: **-0.318**
- LA(M1) -0.236 vs LA(R1) -0.227: **-0.009**
- STOP-rule floors: M1 ≥ R1 − 0.15 and LA(M1) ≥ LA(R1) − 0.15: BROKEN: M1 -0.670 < R1 − 0.15 (-0.502)
- decision: stop: round 1 failed the gate; round 2 is skipped (plan §3)
- report: `LEI_ROUND_1.md`
