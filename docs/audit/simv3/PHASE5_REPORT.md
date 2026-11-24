# Phase 5 rules: report (2026-11-24)

Branch `phase5/rules`, created from `work/2026-11-24` (97df94e). Everything is local: no push, no merge, no rebase. All
new numbers are in configs, flagged 🔴 with an Origin in `docs/knowledge/assumptions.md`. Decisions D214–D220 are in
`PROJECT.md` §16 as 🟡 proposed and in `docs/knowledge/implementation-decisions.md`. The observation and action shapes
are unchanged. No PPO or learnability run was started.

**The work stopped at the reward ranking check: two pairs are in the wrong order (§8).** No weights were changed.

## 1. What was built

| # | Item | Where | Decision |
|---|---|---|---|
| 1 | Interception wait given up after 20 min, or at once if the fire is due > 30 min later → re-target to the flames | `src/units/engine.py` | D214 |
| 1 | Failed route (park / target / water point no road reaches) → next target or water point; 3 in a row or no water left → staging | same | D214 |
| 1 | Stuck rule, engines and hand crews: next to the fire and still 3 min → retreat; still 15 min → re-plan; twice → staging | same, `handcrew.py` | D214 |
| 1 | Hand crew "on foot at truck speed": boarding ends the minute unless escaping, so the crew path is a walk | `_board` | D214 |
| 1 | Truck out-and-back glitch (chouf engine_4 min 125): the drive to fetch the crew and the next trip both used the full minute; now the truck only has its own leftover | `_drive_to_crew`, `_board` | D214 |
| 2 | WAF on the 20-ft wind (10 m / 1.15) | `src/fire/ros_field.py`, `configs/fire.yaml` | D215 |
| 3 | Phase 5 reward + land values (village 45 · cedar 15 · cropland 10 · pine/oak 8 · shrub 2 · grass 1) | `src/env/reward.py`, `wildfire_env.py`, `catalog.py` | D216 |
| 4 | Wind ≤ 10 / 15 / 20 km/h stages, smooth bounded drift (no single shift), stage-1 grass/shrub starts, map groups 50/30/20, seasons 25/50/25, bank_38 out | `src/env/scenario.py`, configs | D217 |
| 5 | Frozen val-v2 / test-v2 (60 + 60), guard hook + deny rules | `configs/*_v2_set.yaml`, `scripts/make_scenario_set_v2.py` | D218 |
| 6 | Helicopter 150 km/h with the bucket slung, 185 km/h back to the helibase | `src/units/helicopter.py` | D219 |
| 7 | Viewer: ¼× and ½× playback; zoomable timeline (wheel zoom, Shift-wheel or right-drag pan, double click resets) with minute ticks | `web/src/components/Hud.tsx` | D220 |
| 9 | Demo episodes re-recorded, true north, 09:00 (8 tile runs + 2 synthetic direction runs) | `web/public/data/` | — |

Commits on `phase5/rules`: cd20448 (units), 326a389 (fire), 780c777 (reward), e08aa8b (scenario), 98ac588 (sets),
28b88d6 (helicopter), 848237b (viewer), a7f7f44 (docs), 4b3c708 (checks + demos), plus this report.

### Decisions you need to make
- **Contract.** The reward *terms* changed, which the contract counts as a contract change. `CONTRACT_VERSION` is still 2. A bump to 3 is a team decision, and the contract hook asks before `src/contract.py` is edited.
- **D208 reward scale.** I measured the returns but did not change the scale (§8, last point).
- **`route_reaches`.** Setting it from `Engine` would add a public attribute there, and the architecture lock refuses that. I did not work around the lock. Nothing in the episode or `info` reports `route_reaches`; my audit only read it from inside the code. The new rules use the trip's own reach.
- **CI.** CI's frozen-file check compares with tag `test-set-v1`, where the v2 files do not exist. When you push, it needs a `test-set-v2` tag and `FROZEN_FILES` entries. I did not change CI for this, because the current check would fail on the new files.
- **Seasons** were cheap, so they are in. The season is not stored in the scenario record: adding a field would be a public change.

## 2. Checks (each run once, at the end)

| Check | Result |
|---|---|
| Full test suite | 2 failed in the one full run, both test setups, not physics. After the fixes below, those two files pass; the suite was not re-run as a whole. |
| ↳ direction test, wind from W | 20.2° off at 60 min (limit 15°): the new wind drift (±30–45°) was on. This check is about direction conventions, so it now runs with the drift off (`scripts/realism_audit.py`). |
| ↳ smoulder test, wait 60 | Its 2 m/s fixture fire no longer spread under the 20-ft conversion. The test now uses 2.0 × 1.15 m/s, the same midflame wind as before. |
| Physics acceptance (`test_spread_physics.py`) + control tests (`test_containment.py`) | PASS (part of the suite). One strict expected-failure now passes and was updated: FM4 at 5 m/s meets Anderson's L/B on the grid. |
| Acceptance table (`scripts/acceptance.py --skip-tests`) | 7 PASS · 1 accepted exception · 4 FAIL · 2 not run (11-23: 6 · 2 · 4 · 2). Below. |
| Episode checker, all 10 committed episodes | PASS |
| Contract sync · architecture lock · component docs | PASS · PASS · PASS |
| Viewer truth check (10 episodes × 20 frames) | PASS: 100 % of cells in all three views, all units in place, 0 console errors |
| Viewer draw check | PASS: 0 cells drawn wrong, 0 drops or jets wrong, 0 console errors |
| Viewer spread check (10 runs) | **1 FAIL**: akkar_01 do-nothing (a 5 ha creeping fire), the T+4 h head is drawn 120 m from the reference. The other 9 runs: worst head 0 m. |
| Single-env speed, run alone (`scripts/benchmark.py --workers 1`) | **11.9 decisions/s** (budget ≥ 30 at W 192); fire alone 1,552 steps/s. 11-23 measured 9.9 under load on the v1 fires, so this run can't tell whether Phase 5 slowed the env. |

Notes on the checks:
- The truth, draw and spread checks ran before the two synthetic direction demos were re-recorded with the drift off. Those two files changed afterwards.
- The old `bank_42` episode file is no longer in the viewer index.
- My preview server was stopped afterwards, and port 4173 is free.

Acceptance table, compared with 2026-11-23:

| Row | 11-23 | Now | Why |
|---|---|---|---|
| L/B vs Anderson (U ≤ 5 m/s) | 1.28 accepted exception | **1.18 PASS** | the WAF change |
| Nearest beats do-nothing, paired | 58 % FAIL | **87 % PASS** | the stuck-unit fixes + the new reward |
| Phase 0 lean at 60 min | 10.9° PASS | **34.6° FAIL** | the wind drift: with the drift off it is 12.7° (PASS). The expected angle is computed from the starting wind. I did not change the row. |
| Nearest escape rate (v1 val) | 38 % FAIL | 38 % FAIL | the v1 val fires are the hard set (winds up to 43 km/h) |
| Train mix ≈ val (do-nothing escape) | 63 % vs 38 % FAIL | **7 % vs 38 %** FAIL | by design: training is now easy → medium; this row compares with the hard v1 val set (val-v2 would be the right comparison) |
| 1-env speed (during the run) | 9.9 | 13.9 FAIL | see the speed line above |

## 3. Audit re-run on the same 24 fires (20 v1 val + 4 demos, `nearest`)

The val fires are replayed from the frozen v1 specs, so their weather is unchanged. The 4 demo fires go through the
scenario sampler, so they now have Phase 5 weather (gentler wind). Their before/after comparison is therefore not like
for like.

**§G stuck units** (same definition: an order, traveling or waiting, no move ≥ 5 min):

| | Before | After |
|---|---|---|
| Runs · unit-minutes · fires | 230 · 8,690 · 21 | 176 · **3,214** · 17 |
| Engine "waiting" (interception) | 127 runs, 5,000 min, longest **302** | 143 runs, 2,630 min, longest **33** |
| Engine traveling to refill | 19 runs, 1,288 min, longest 222 | 10 runs, 254 min, longest 42 |
| Engine traveling to an interception it can't reach | 26 runs, 840 min | gone |
| Hand crew in transport to the line | 11 runs, 448 min | 4 runs, 36 min |
| Crews cut off on foot (retreat) | 44 runs, 912 min | 1 run, 21 min |
| New: waiting at / going to staging (intended) | — | 7 runs, 161 min |

Engines still wait often, but every wait is now short (≤ 33 min = the 20-min limit plus the 5-min threshold and the
minute it takes to notice). A remaining cause: short waits for an interception target when the fire really arrives
within 30 min.

**§B hand-crew speed:**
- Hand-crew walk-minutes above 60 m/min: 36 in 13 fires → **7 in 6 fires**. The fastest went from 642 to 176 m/min.
- The 7 left are escape minutes, where the crew boards and the truck drives on in the same minute (allowed, safety first).
- Engine crews on foot: max 58 m/min, unchanged.
- The Chouf 1,014 m out-and-back truck minute is gone.

**§A head speed (m/min, head of the fire, before → after):**
- **v1 val crown runs:** val_03 66.1 → 62.2 · val_18 70.9 → 51.4 · val_19 54.6 → 47.1 · val_12 32.2 → 35.4 · val_16 19.2 → 32.7.
  - The 20-ft conversion slows surface fronts.
  - These fires are crown runs at 28–48 km/h of wind, driven by crown spotting. Spotting is random, so single fires can go up as well as down.
  - Three v1 fires still have heads above 40 m/min. That set is the "hard" set by design.
- **Demos, now on Phase 5 weather:** chouf 14.1 → 5.8 · akkar 46.8 → 1.4 · bank_28 18.0 → 4.5 · bentael 12.6 → 11.3.

## 4. Reward ranking check (val-v2, 60 fires): ORDER WRONG, stopped here

`experiments/20261124-1032_reward_ranking_val_v2/` (RANKING.md, results.json).

| Policy | Return (95 % CI) | Escaped | Fire out | Burned ha | Flight min |
|---|---|---|---|---|---|
| nearest | **−1.085** (−1.690 … −0.590) | 0 % | 68 % | 28.5 | 125 |
| line_ahead | −1.177 (−1.848 … −0.626) | 0 % | 70 % | 30.2 | 123 |
| do_nothing | −2.645 (−3.395 … −1.929) | 0 % | 3 % | 49.3 | 0 |
| spam_heli | −2.657 (−3.410 … −1.948) | 0 % | 5 % | 48.5 | 131 |
| random | −2.742 (−3.503 … −2.019) | 0 % | 3 % | 49.2 | 211 |

Return breakdown (mean per episode):

| Policy | value lost | village exposure | burning cells | flight | crew | fire out | escape |
|---|---|---|---|---|---|---|---|
| line_ahead | −0.648 | −0.245 | −0.248 | −0.061 | −0.002 | +0.028 | 0 |
| nearest | −0.621 | −0.199 | −0.228 | −0.062 | −0.002 | +0.027 | 0 |
| random | −1.233 | −0.950 | −0.455 | −0.106 | 0 | +0.001 | 0 |
| do_nothing | −1.236 | −0.954 | −0.457 | 0 | 0 | +0.001 | 0 |
| spam_heli | −1.212 | −0.934 | −0.448 | −0.065 | 0 | +0.002 | 0 |

| Check | Result |
|---|---|
| line_ahead ≥ nearest | **FAIL**: −1.177 vs −1.085. Paired: line_ahead worse on 21, better on 13, tied 26. Where it loses it burns more (chouf_04 209 vs 191 ha, akkar_06 211 vs 191, bentael_39 51 vs 37). |
| nearest > random | PASS (nearest better on 56 of 60 against do-nothing too) |
| random > do_nothing | **FAIL**: −2.742 vs −2.645. Paired: random worse on 37, better on 2, tied 21. It burns the same (e.g. 227.6 vs 227.8 ha) and pays for 211 flight minutes. |
| spam_heli < nearest | PASS |
| escape_early < nearest | **NOT TESTABLE on val-v2**: no fire escaped under any policy (Phase 5 weather), so the escape-vs-burn-on pair never formed. The script supports it; it needs a set with escapes (e.g. the v1 val set). |

What the numbers say (no change made):
- **The reward follows outcomes.** In both wrong pairs, the lower-scoring policy did no better on the ground.
  - Random's sector choices do nothing on these fires, so it costs flight time without saving value.
  - line_ahead burns more than nearest on the fires where they differ.
- **So the expected order may be what is wrong on average days, not the weights.** The options are your call:
  1. accept "random ≈ do-nothing, minus flight" and "line_ahead ≈ nearest" on val-v2;
  2. change a weight (e.g. the flight cost);
  3. change line_ahead itself;
  4. run the check on the v1 (hard) set as well, which also tests the escape loophole.
- **Village exposure is about as large as burned value for do-nothing** (−0.95 vs −1.24). It is a big share of the reward.
- **D208 reward scale.** The per-episode return spread is now std 2.84, min −13.1; it was std 19.3 when D208 chose ×0.05. At ×0.05 the critic would see targets around ±0.14, not ±1, so 0.05 is no longer justified; about 0.35 would restore ±1. I did not change it: it is a training number, and the ranking order comes first.

## 5. Not done / open
- PPO or learnability run: not started, as the brief says.
- The escape-loophole test needs a set with escaping fires.
- Spread-check failure on the new Akkar do-nothing demo (120 m at T+4 h): not investigated.
- Single-env speed 11.9 decisions/s, below the W 192 budget (30); this was already failing before Phase 5.
- The observation's value channel still divides by log(1 + 100); with the new values its range is 0–0.83 (no shape change).
- The contract version bump and the CI frozen-file tag are for the team.
