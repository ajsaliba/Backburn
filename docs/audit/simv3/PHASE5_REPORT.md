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
- PPO or learnability run: not started, as the brief says (follow-up: see §2 below).
- The escape-loophole test needs a set with escaping fires (done on the v1 val set: §2.1 below).
- Spread-check failure on the new Akkar do-nothing demo (120 m at T+4 h): a tie, explained and fixed in §2.2 below.
- Single-env speed 11.9 decisions/s, below the W 192 budget (30); this was already failing before Phase 5.
- The observation's value channel still divides by log(1 + 100); with the new values its range is 0–0.83 (no shape change).
- The contract version bump and the CI frozen-file tag are for the team (done in §2.3 below, tag local only).


---

# §2. Follow-up brief (2026-11-24 afternoon)

Same branch `phase5/rules`, local only (no push, merge, rebase or reset). The ranking order of §4 is accepted as a
finding (nearest > line_ahead; random ≈ do-nothing on average days). Decisions D221–D224 are 🟡 proposed in
`PROJECT.md` §16 and in `docs/knowledge/implementation-decisions.md`; new numbers are 🔴 with an Origin in
`docs/knowledge/assumptions.md`.

**The 30-minute learnability run (item 5) was SKIPPED because we are short on time** (Charbel, 2026-11-24). Everything
it needs is built and smoke-tested: `uv run python scripts/train_commander.py --learnability --seed 0` (BC from nearest,
then PPO on stage 1 only for 30 min, a val-v2 evaluation against nearest / do-nothing every 20k decisions, health flags).
No PPO result exists yet, so this report makes no claim about whether PPO learns.

## 2.1 Escape loophole on the hard v1 val set (item 1)

`scripts/reward_ranking.py --set val`, 60 fires, 23 escape under do-nothing
(`experiments/20261124-1152_reward_ranking_val/RANKING.md`):

| policy | n | return (95 % CI) | escape | burned ha |
|---|---|---|---|---|
| nearest | 60 | −28.44 (−39.38 … −18.68) | 38 % | 131.5 |
| line_ahead | 60 | −29.39 (−39.56 … −19.77) | 40 % | 133.6 |
| random | 60 | −29.48 (−39.40 … −20.40) | 38 % | 143.4 |
| do_nothing | 60 | −30.12 (−40.25 … −20.65) | 38 % | 148.5 |
| spam_heli | 60 | −30.44 (−40.65 … −20.92) | 38 % | 147.3 |
| **escape_early** (do-nothing, escaped fires) | 23 | **−67.77** (−81.81 … −53.76) | 100 % | 291.0 |
| escape_free (same 23 fires, escape off, 6 h) | 23 | −87.45 (−113.08 … −63.22) | 0 % | 904.3 |

- **Your criterion holds: "escape early" scores below nearest (−67.8 vs −28.4, also on the same 23 fires) and below
  do-nothing (−30.1).** So I did not stop.
- On this hard set the other orders hold too: nearest > random > do-nothing, spam_heli < nearest. line_ahead < nearest
  again (−29.39 vs −28.44, the CIs overlap almost entirely).
- **One finding to know about (my extra check, it FAILS):** on 16 of the 23 escaped fires, the escape ends the episode
  with a smaller loss than letting the same fire burn on for the rest of the 6 h with escape switched off (−67.8 vs
  −87.5 on average; escape term −54.2 vs a value lost + exposure of −82.5 when it burns on). The escape penalty is
  `max(value in the fire's projected path, 2 × value lost so far)`, where the path is the unburned value weighted by the
  threat map (arrival within its 360-min horizon). On these lost fires that is less than what the fire actually burns,
  plus village exposure, over the rest of the episode. In words: for a fire that is already lost, reaching the border
  early is cheaper than burning on. A learner cannot easily steer a fire to the border (units only slow fires), but it
  weakens the pressure to slow a lost fire. **No weight changed.** Options if you want it closed: a larger `escape_burned_factor` (not measured
  which value is enough), or count the remaining episode time in the projection.
- The bug that first crashed this run was mine (the `escape_early` rows took do-nothing's policy name); fixed in
  0dfb696 before the run above.

## 2.2 Small fixes (item 2)

| Fix | Result |
|---|---|
| Phase 0 lean row with the wind drift off (`scripts/acceptance.py`, like the direction test) | **PASS**: expected 13.1°, measured 25.8°, error 12.7° ≤ 15° (was FAIL 34.6° with the drift on) |
| Akkar do-nothing spread check (120 m at T+4 h) | **Explained, not a viewer bug:** at T+4 h two cells are EXACTLY as far from the ignition (134.16 m: (2775, 2835) and its mirror (2775, 2955), 120 m apart). The reference keeps the lowest index, the viewer the other. `web/scripts/spread-check.mjs` now accepts a head at the same distance (± 1 m) and lists it as a tie. Re-run: **PASS**, 10/10 runs, 0 console errors, "tie: T+4 h (120 m apart, both 134 m out)" |
| Full test suite, once | **PASS**: 475 tests, 473 passed, 2 expected failures (xfail), 3 min 39 s (2026-11-24, i7-13650HX) |

## 2.3 Contract v3, demos, frozen-set tag (item 3)

- `CONTRACT_VERSION` 2 → 3 in `src/contract.py`, `web/src/contract.ts` (the TS mirror now follows the version number;
  its v1 window values stay) and the episode header (`contract_version: 3`). `REWARD_TERMS` = the seven Phase 5 terms;
  the v2 list stays (private) for `scheme: contract_v2`. A test checks that the env's `info["reward_terms"]` keys are
  exactly the contract's list. The viewer reads v1, v2 and v3 episodes. `check_contract_sync.py`: PASS (D221).
- Demo episodes re-recorded (10 runs, true north, 09:00): episode checker `--all --true-north` 10/10 PASS, all contract
  v3. Viewer checks on the new demos: **truth PASS** (100 % of cells, 0 console errors), **draw PASS** (0 cells wrong,
  drops and sprays on their recorded cells), **spread PASS** (see 2.2). Preview server stopped, port 4173 free.
- Tag **`test-set-v2`** created **locally** (annotated, on 98ac588, the commit that froze the v2 sets; not pushed).
  `scripts/ci_pr_checks.py` now checks each frozen set against its own tag (`FROZEN_SETS`: v1 files → `test-set-v1`,
  v2 files → `test-set-v2`): `check_frozen_sets()` returns no error. **When you push, push the tag too**
  (`git push origin test-set-v2`), or CI's frozen-set check fails with "tag test-set-v2 not found".

## 2.4 Training code (`src/agents/`, item 4)

| Item | What was done | Decision |
|---|---|---|
| a. reward scale | `ppo.reward_scale: auto`: at the start of each run the teacher's discounted return-to-go on stage 1 (the BC demonstrations; a 2,000-decision probe if BC is off) gives the std, scale = 1 / std, so the critic's targets are ≈ ±1. D208's fixed 0.05 is gone (it was measured on the old reward, std 19.3; the Phase 5 reward's spread is ~7 × smaller, so 0.05 would have left targets of ±0.15). Saved in `reward_scale.json` and `training_check.json`. Smoke run: std 0.626 → scale 1.60. I chose a measured fixed scale over running normalisation (VecNormalize) because the BC critic targets need the scale before PPO starts and the saved model then needs no statistics file. | D223 |
| b. curriculum | Already the Phase 5 stages from D217 (`configs/training.yaml`): calm ≤ 10 km/h + grass/shrub starts ×4, windy ≤ 15 km/h, full ≤ 20 km/h; smooth drift, map mix 50/30/20, seasons, bank_38 out come from `configs/scenario.yaml`. Checked, unchanged. | D217 |
| c. eval during training + flags | `_ValEval`: every 25k decisions the model plays 12 fixed val-v2 entries next to nearest / do-nothing on the same entries (`eval.jsonl`, TensorBoard `eval/*`, `train.log`). `_Health`: critic not learning (explained variance < 0), entropy collapse (< 25 % of its start), policy not moving (KL < 1e-4), updates too large (KL > 3 × target), flat eval return, eval collapse; each after 5 updates in a row, written as `HEALTH FLAG` in `train.log` and to `health.json`. In the smoke run the "flat" flag fired as it should (a 384-decision run cannot improve). | D223 |
| d. BC / KL / entropy / observations | BC from nearest kept. `target_kl` 0.15 kept (≈ 0.006 per action dimension; D211's reason still holds). Entropy bonus now 0.005 → 0.001 linear over the whole run. Observations checked on 117 nearest decisions: every grid channel in [0, 1], every vector entry in [−2, 3], most in [0, 1]: no normaliser added. Weak input to know about: the wind speed now spans only 0.08–0.30 of its range (≤ 20 km/h days ÷ 15 m/s). | D223 |
| e. loader on v3 | Each run writes `model_meta.json` (contract version, reward scheme, spaces, sim version). `load_policy` refuses a model without it (trained before v3) or with another version, with a message that says to retrain; checkpoints find it one folder up. | D223 |
| f. abstract MDP | See 2.5. | D224 |

Architecture: COMMANDER now also uses `src.contract:CONTRACT_VERSION` and `src.contract:Channel` (you approved;
lock rewritten with `--decision D222`, the lock diff is exactly those two lines plus the decision id). Everything else
is private inside its owner: the two new strategies are private registered rules in `src/baselines/_strategies.py`
(after baselines 1–4, so their numbering stays). `check_architecture.py`: OK.

Smoke run of the whole pipeline (`--smoke`): BC → scale measured → two stages → four evaluations → model saved,
reload same weights and same actions, 0 masked actions taken.

## 2.5 Abstract MDP: value iteration and Q-learning (item 4f)

`uv run python scripts/train_commander.py --mdp --seed 0` → `experiments/20261124-1310_abstract_mdp/` (RESULTS.md,
results.json, the two tables). 405 states (5 bands read from the observation), 5 strategies (nearest, line_ahead,
nearest_air, nearest_ground, do_nothing). Model: 480 random-strategy episodes on train tiles, 25,037 counted
transitions, 398 / 405 states and 1,849 / 2,025 (state, strategy) pairs seen; value iteration converged in 1,526
sweeps. Q-learning: 10 rounds × 48 episodes, ε 1.0 → 0.05. Evaluation: val-v2, all 60 fires, same seeds for everyone
(the baselines reproduce the reward-ranking numbers exactly).

| policy | return (95 % CI) | burned ha | escape | fire out |
|---|---|---|---|---|
| nearest | −1.085 (−1.690 … −0.590) | 28.5 | 0 % | 68 % |
| line_ahead | −1.177 (−1.848 … −0.626) | 30.2 | 0 % | 70 % |
| **mdp_q** (Q-learning) | −1.549 (−2.281 … −0.941) | 34.5 | 0 % | 48 % |
| **mdp_vi** (value iteration) | −1.906 (−2.653 … −1.251) | 40.9 | 0 % | 42 % |
| do_nothing | −2.645 (−3.395 … −1.929) | 49.3 | 0 % | 3 % |

Reading it honestly:
- **Both tables score above do-nothing on the mean, but both lose to the plain rules** nearest and line_ahead. The
  95 % intervals (unpaired) of both tables still overlap do-nothing's (VI −2.65 … −1.25, Q −2.28 … −0.94 vs
  −3.40 … −1.93), so "better than do-nothing" is likely but not proven on 60 fires. Q-learning (−1.55) is better than value iteration (−1.91).
- **Why the tables lose:** the five bands do not say where the fire is or where the units are, and the strategy is
  re-chosen every 5 minutes, so the table switches between rules that send units to different places; nearest, which
  keeps the same logic all the time, wastes no travel. The tables use every strategy (VI: nearest 82 states,
  line_ahead 71, nearest_air 80, nearest_ground 73, do_nothing 99), including do-nothing in many states, a sign that
  the counted model is noisy: 25k transitions over 2,025 pairs is ~12 per pair, and the reward of one decision varies
  a lot from fire to fire.
- **VI vs Q:** they pick the same strategy in only 24 % of the states, again a sign of a noisy model and of many
  near-ties between strategies. Q-learning learns on-policy from where its own greedy policy goes, so it is less hurt
  by rare, badly-estimated pairs.
- What would help (not done): hold a strategy for several decisions (a macro step of 15–30 min), more rollouts per
  pair, or bands for fire position relative to the units. The point for the report stands: a tabular method on an
  abstraction is clearly better than doing nothing but not better than a good hand rule; the 405-state abstraction
  throws away exactly the information that makes dispatch work.
- Memory note: the first run with 12 workers ran out of memory (each worker holds every tile of its split); the
  standard library's worker recycling then hung on Windows. Now 10 workers and a fresh pool every ~40 episodes per
  worker: about 15 min for the whole run (13:10–13:25).

## 2.6 Not done / open

- **30-min learnability run: skipped, short on time** (see top). Ready to run with `--learnability`.
- Escape loophole on hard fires (2.1): escaping beats burning on for 16 of 23 lost fires; your call on the weight.
- line_ahead < nearest on both sets (−1.18 vs −1.09 on val-v2, −29.4 vs −28.4 on v1 val): accepted as a finding.
- `.claude/hooks/guard.py` / `session_context.py` texts still name only tag `test-set-v1` (the v2 files ARE protected
  by the guard since D218); left as is, hook files ask before edits.
- Single-env speed 11.9 decisions/s vs the W 192 budget of 30 (Part 1, section 2 "Checks"): unchanged.
- Push: nothing pushed. To publish later: the branch and the tag `test-set-v2`.

---

# §3. Escape weight, learnability, training settings, freeze sim-v3 (2026-11-24 evening)

Decisions D221–D225 accepted by Charbel (✅ in `PROJECT.md` §16). Local only, nothing pushed.

## 3.1 Escape weight (D225)

Raising `escape_burned_factor` alone could not close the loophole: the fires that escape early have lost little, so
the factor each fire needs runs up to 61× (computed per fire from the 2.1 results). Instead the escape penalty is
now `max(projected path value, 2 × value lost so far, 3 × burn-on estimate)`, burn-on = Σ value of the unburned window
cells the fire reaches before the 6 h limit (arrival from the last threat map ≤ minutes left), unweighted
(`configs/reward.yaml phase5.escape_burn_on_factor: 3.0` 🔴).

| Hard v1 val set (60 fires, 23 escape under do-nothing) | before | burn-on × 1.5 | **burn-on × 3** |
|---|---|---|---|
| fires where escaping is cheaper than burning on | 16 / 23 | 4 / 23 | **0 / 23** |
| escape_early (same 23 fires) | −67.8 | | −205.7 |
| escape_free (same 23 fires, 6 h, escape off) | −87.5 | −87.5 | −87.5 |

- 1.5 × left 4 fires cheaper, mostly village exposure that the burn-on estimate does not count; 3 × closes all 23.
- escape_early stays below nearest (−205.7 vs −75.2) and do-nothing (−83.0). v1 val order unchanged: nearest −75.2 >
  line_ahead −81.0 > random −81.4 > do_nothing −83.0 > spam_heli −83.6 (`experiments/20261124-1609_reward_ranking_val`).
- val-v2 identical to 2.x (no fire escapes there): nearest −1.085, line_ahead −1.177, do_nothing −2.645, random −2.742,
  spam_heli −2.657 (`experiments/20261124-1614_reward_ranking_val_v2`).
- The factor was chosen on the v1 val set (Charbel's brief); now an escape costs more than burning on (−205.7 vs
  −87.5 on average), as intended: "never a cheap exit".

## 3.2 Learnability run, 30 min (D223): the critic learns, the policy does not beat its teacher

`train_commander.py --learnability --seed 0` (`experiments/20261124-1620_commander_learnability/`, commit 1435e75):
BC from nearest (12,000 samples, 94.4 % per-order agreement), measured reward scale 0.467 (teacher return-to-go std
2.14), then PPO on stage 1 (calm) for 30 min: 49,164 decisions at 33.1 decisions/s (12 envs, RTX 4050), 0 masked
actions, reload same weights / actions, no health flag.

| decisions | 6k | 12k | 25k | 37k | 49k |
|---|---|---|---|---|---|
| training return (episode mean) | −3.34 (3k) | −3.47 | −3.09 | −3.78 | −3.46 |
| explained variance | 0.65 | 0.81 | 0.89 | 0.89 | 0.93 |
| entropy | 4.62 | 4.50 | 5.05 | 5.30 | 5.19 |
| approx KL (target 0.15) | 0.027 | 0.031 | 0.028 | 0.024 | 0.018 |
| clip fraction | 0.21 | 0.18 | 0.16 | 0.15 | 0.13 |

| 12 val-v2 eval fires | at 21.5k | at 43k |
|---|---|---|
| PPO | −0.573 | −0.513 |
| nearest | −0.451 | −0.451 |
| do_nothing | −1.631 | −1.631 |

Verdict: **not shown to learn in 30 min.** The critic learns (explained variance 0.65 → 0.93) and the updates are
healthy, but the training return is flat, the eval gain (+0.06 on 12 fires, 2 points) is within noise and PPO stays
below its own teacher. Entropy (4.6 → 5.2) and the order-change rate (6 → 9 %) rise: the policy spreads away from the
clone. The "flat eval" flag needs 5 evaluations, so it could not fire in 30 min.

## 3.3 Training settings after the run (D226, Charbel's brief)

- KL penalty towards the BC policy: PPO loss + β · KL(π_θ ‖ π_BC), π_BC = frozen copy after BC, β 0.5 → 0 linearly
  over the first 20 % of the planned decisions (`src/agents/_bc_kl.py`; model.zip stays a plain MaskablePPO).
- Entropy bonus 0.002 → 0.0005 (was 0.005 → 0.001).
- Smoke run (`--smoke`, 2 min 19 s): `KL penalty towards the BC policy: β 0.5 → 0 over the first 77 decisions (20 % of
  384 planned)`; TensorBoard `train/bc_kl_coef` 0.084 at the first update then 0, `train/bc_kl` 0.0024; `train/ent_coef`
  0.00175 → 0.0005; 0 masked actions, reload same weights and actions. New test: KL = 0 at the clone, β linear to 0, the
  reference is not saved.

## 3.4 Freeze

`configs/sim.yaml sim_version: 3` (was still 1: the version was never bumped after sim-v1), git tag **`sim-v3`**
(local). Nothing else changed.

To know before the 72 h runs: `budget.decisions_per_s` is still the plan value 75, but this PC measured 33.1 with
learning. The stages and the β / learning-rate schedules are fixed in decisions from that plan (19.44 M), so at 33 / s
a 72 h run reaches ≈ 8.6 M: calm ends ≈ 16 h, windy ≈ 49 h, `full` gets ≈ 23 h instead of 50 h; β reaches 0 at
3.9 M ≈ 33 h. Not changed (brief: no other changes).
