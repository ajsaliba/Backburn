# PPO-LEI gate decisions (D239)

Every continue / stop decision of the chain, with the numbers that decided it (rules: `PLAN_FINAL_PUSH_2026-12-06.md` §3).

## 2026-12-06 18:47:37: round 1 FAILED

- rule: pass if M1 − R1 ≥ +0.05 OR LA(M1) − LA(R1) ≥ +0.03 (means)
- M1 -1.275 vs R1 -1.202: **-0.073**
- LA(M1) -0.981 vs LA(R1) -0.929: **-0.052**
- STOP-rule floors: M1 ≥ R1 − 0.15 and LA(M1) ≥ LA(R1) − 0.15: held
- decision: stop: round 1 failed the gate; round 2 is skipped (plan §3)
- report: `LEI_ROUND_1.md`
