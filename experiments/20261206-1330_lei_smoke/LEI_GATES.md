# PPO-LEI gate decisions (D239)

Every continue / stop decision of the chain, with the numbers that decided it (rules: `PLAN_FINAL_PUSH_2026-12-06.md` §3).

## 2026-12-06 13:57:59: round 1 PASSED (smoke)

- rule: pass if M1 − R1 ≥ +0.05 OR LA(M1) − LA(R1) ≥ +0.03 (means)
- M1 -0.403 vs R1 -0.352: **-0.051**
- LA(M1) -0.177 vs LA(R1) -0.227: **+0.050**
- STOP-rule floors: M1 ≥ R1 − 0.15 and LA(M1) ≥ LA(R1) − 0.15: held
- decision: continue: round 2 may start (after the human 'go')
- report: `LEI_ROUND_1.md`
