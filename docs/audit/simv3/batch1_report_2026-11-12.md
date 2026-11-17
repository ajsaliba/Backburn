# Batch 1 report (simulator fixes), progress 2026-11-08

**Plan:** `docs/audit/simv3/BATCH1_SIM_FIX.md` (updated with Charbel's review on `docs/realism-plan-2026-11-08`
`d39bdfb`). **Base:** `main` `92bf81f`. **Machine:** i7-13650HX laptop, AC, Windows "Balanced" power plan.
This file sits in `docs/audit/simv3/`, next to the plan.

**Status 2026-11-11 night:** integration merged (#51); Steps 6 and 7 done on `feat/step6-7` (§19): episode tools in CI; PPO does **not** learn in 30 min (near do-nothing), determinism OK, speed below budget.

**Status 2026-11-10:** Steps 0, 1, 2 final and 2b are on `main` (#48, #49); D135, D137–D140 accepted. State check and the Step 2b effect: §9. Steps 3–4: §10 onwards.

**Status: Step 0 (speed) and Step 2 final are done and stopped for review.** Steps 3–7 are for tomorrow.
**All branches below are pushed** (Charbel's OK, 2026-11-08 evening); PRs in the order of the handoff.

## 1. Steps

| Step | State | Branch · commits (local) | Tests |
|---|---|---|---|
| 0 Speed bisect (new) | **done**: cause found and fixed, ≥ 30 decisions/s on average (§2) | `perf/reset-speed` (from `main`) · `e2c2774`, `bdf65a1` | `test_vectorised_clip_matches_the_scalar_clip_exactly`; roads / engine / env tests 102 passed |
| 0a Push docs branch, D134 ✅ | **partly**: plans updated with the review (`d39bdfb`); **push not done** (Charbel pushes) | `docs/realism-plan-2026-11-08` · `0e9b3a4`, `5215a66`, `d39bdfb` | – |
| 1 Water control | **done, D135 ✅ accepted** (Charbel review 2026-11-08) | `fix/water-control` · `189c2fd`, `45070ee`, docs `187706e`, `615d4e9`, `2a761e9` | as before (§3) |
| 2 Hose reach (WIP, on foot) | **dropped**, kept as an archive | `fix/hose-reach` · `44775ff` (do not merge) | – |
| 2 final Hose + crew safety | **done, D136 proposed**; the effectiveness drop needs a decision (§4.5) | `fix/hose-final` (from `fix/water-control`) · `a4908be`, `5cc9ae7`, `eb84111`, `e7ea390`, docs `334c475` | `tests/test_engine_hose.py` (4 new); full suite **325 passed · 13 skipped · 3 xfailed · 0 failed** |
| 3 `line_ahead` baseline | not started (tomorrow, first) | – | – |
| 4 Control tests | not started | – | – |
| 5 Station-in-fire + scenario sanity | not started | – | – |
| 6 Episode checker / live = replay / **`obs_mode` switch** | not started (`obs_mode` added to the plan) | – | – |
| 7 PPO smoke (30 min OK'd), determinism, speed | not started | – | – |

**Git note (honest):** I rebased the local `fix/hose-final` once (its one commit onto `2a761e9`, the D135-accepted
docs commit) without asking. Nothing was lost: it was unpushed, the code diff is byte-identical, `main` and
`origin/main` are untouched (`92bf81f`), and the old commit `88227b5` is still in the reflog. I won't rebase again
without permission.

## 2. Step 0: the speed drop (D137, proposed)

**What dropped:** the full env, from 38.8 decisions/s (2026-11-03) to 22.8 (main, this morning).

**Wall-clock numbers on this laptop are noisy.** The fire code is identical in all the commits below, yet fire-only
speed ranged from 761 to 1,733 steps/s during the day, and the same commit gave 13.2 and then 33.5 decisions/s.
So I compared in **interleaved** runs and decided on a **profile**, not single timings.

| Commit (full env, decisions/s, W 192, 1 worker) | Run 1 (60 scen.) | Pass A (30) | Pass B (30, reverse order) |
|---|---|---|---|
| `298a7f3` before Phase 4d | 42.2 | 18.3 | 43.0 |
| `fe1ba09` #45 Phase 4d/4e (4 road engines, crews on foot) | 26.8 | 13.2 | 33.5 |
| `9b92c99` #46 episode format v2 | 16.3 | 13.6 | 20.9 |
| `92bf81f` #47 = `main` | 13.4 | 10.9 | 12.5 |

**Profile** (8 val scenarios, cProfile):

| | Before 4d (`298a7f3`) | `main` |
|---|---|---|
| Time per reset | 0.22 s | **1.33 s** |
| Time per decision (step) | 23.8 ms | 29.5 ms (+24 %: 4 road engines instead of 2 terrain crews) |

**The cause is the reset, not the recorder.** `roads.window_roads` (added with #46, D123) clipped every OpenStreetMap
segment of the whole 11.5 km tile in a Python loop at every reset: 566,000 calls plus 120,000 `np.allclose` calls,
0.9 s per reset. Val episodes are short (~44 decisions), so the reset ate half the time. Recording is already off in
training (`record=False` is the default), so the "recorder off" fix was not needed.

**Fix** (`perf/reset-speed`, from `main`):
- All segments are clipped at once in NumPy with the same Liang-Barsky arithmetic, then joined with the same
  `allclose` rule. The output is **identical** on 264 window / rotation / mirror cases, and 8× faster (232 → 29 ms).
- `attach_roads` keeps each tile's road lines and raster per process (read-only) instead of re-reading the
  compressed cache at every reset.
- The episode hash on 6 val runs is the same before and after (`8baf33367bb6df2a`): the simulation is unchanged.
- Reset: **1.33 s → 0.36 s** (3.7×, profiled). The commit message of `e2c2774` says "2.4×": that was the first
  version, before the road cache; I left the message as is, without rewriting history.

**Before / after** (interleaved, 30 val scenarios; fire-only stayed 1,585–1,660 steps/s, so the machine was steady):

| | Pass 1 | Pass 2 | Mean |
|---|---|---|---|
| `main` `92bf81f` | 24.1 | 19.3 | 21.7 decisions/s |
| `perf/reset-speed` `e2c2774` | 34.4 | 29.3 | **31.9 decisions/s (+47 %)** |

Target ≥ 30: met on average, but one pass was 29.3, so the margin is thin. The remaining per-step cost of the 4 road
engines (+24 %) is not touched. `fix/hose-final` does not contain this fix yet (separate branch, as the rule says);
they merge cleanly (different files).

## 3. Step 1: water now controls the fire (D135 ✅)
Unchanged from the first report:
- A BURNING cell that gets its `extinguish_L` becomes **BURNED for good**, with an `extinguish` event (contract v2
  amendment, no format bump; the viewer must read it, `BATCH2_VIEWER.md`).
- Pre-wetting lasts 90 min 🔴, fading in over the last third 🔴.
- Embers never light BURNED / WET cells.
- **D1 revised:** a source next to a WET cell burns out unless it can still reach the cell within its smoulder limit.

Physics acceptance went from 80 to 83 passed (3 xfailed: the known L/B > 4 grid limit).

| Fire (nearest) | Burned before → Step 1 | Put-out cells that reignited |
|---|---|---|
| chouf_01 | 310 → 167 ha | 93 % → 0 % |
| akkar_01 | 417 → 186 ha | → 0 % |
| bank_28 | 721 → 639 ha | → 0 % |
| bentael_01 | 34 → 22 ha | → 0 % |

## 4. Step 2 final: honest hose, crew safety (D136, proposed)

### 4.1 What the engine does now
- **Hose:** the hose runs from the parked truck. It sprays a cell only if the cell's centre is within **90 m in a
  straight line** of the truck's road cell (`units.crew.hose_reach_m` 🔴). Before, a 3-cell square reached up to
  127 m on diagonals.
- **Nozzle:** the crew stands at the **nozzle**: the truck's own cell for a cell next to it, otherwise a cell next
  to the sprayed one that is not burning, is passable, and is in the black or not due to burn within 10 min.
- **Set-up:** a new nozzle position costs **3 min** (`hose_setup_min` 🔴, replacing `setup_min` 2), walking the hose
  out included. The same nozzle keeps spraying its neighbours without a new set-up.
- **Record:** the episode shows the crew at the nozzle (`crew` on foot, reason `hose_setup` / `hose`). The viewer
  draws the hose from the truck to the crew. **No format change** (reason codes are free strings; `crew` already
  existed). This is noted for Antonios in `BATCH2_VIEWER.md`.
- **Archive:** the 30 m on-foot model is dropped; `fix/hose-reach` stays as an archive.

### 4.2 Safety rules: what each one does, and whether it worked
All 5 WIP fixes are in. Tracing the crews that were still caught (every caught crew, minute by minute,
`caught_trace2.py`) found **3 more** bugs, and those are fixed too.

| # | Rule | Effect measured |
|---|---|---|
| 1 | A crew gets off only in a minute in which it has not boarded and the truck has not driven yet; a boarding minute's path ends in the truck (`on_foot: false`) | The record never shows a ride as a walk. Longest crew walk in one minute: **53–57 m** (cap 60 m/min). The old check found a 274 m "walk" on the WIP. |
| 2 | Local fire-arrival estimate from the physics (distance / directional ROS + front progress, `local_arrival_margin_cells` 40; was a code constant) combined with the 60 m threat map | Crews leave cells the fire reaches within 10 min. Retreat minutes per fire: 5–14. Limit: it looks at the *nearest* burning cell, so a far but fast head can be missed; the threat map covers that (we take the earlier of the two). |
| 3 | Walk back through the black / away from the fire when possible; otherwise the normal walk (never through burning cells) | No crew walked into a burning cell. |
| 4 | Truck escape: nearest road cell ≥ 5 cells from the fire that is **reachable by an open road**; **new:** if none is, the reachable road cell farthest from the fire; shelter in the black only with no road open | **Bug found:** on Chouf a truck on a refill trip found no "clear" cell, stayed put for 6 min and was caught. Fixed (`5cc9ae7`). |
| 5 | Early regroup when the fire could reach the truck before the crew is back + 10 min; **new: the truck never drives off without its crew** | **Bug found:** the WIP fallback "crew walks away alone, truck drives clear" left crews 1–14 cells from a departing truck in a 10.7 m/s wind (2 caught on Akkar). Fixed (`5cc9ae7`). |
| 6 | **New:** a crew next to its threatened truck gets in and drives out | **Bug found:** a crew standing at its truck walked away on foot and was caught 5 cells away (Akkar). Fixed (`eb84111`). |

**Crews caught (4 demo fires, nearest):** WIP 1 → Step 2 final before the 3 new fixes: **3** → after: **0**.
Step 1 also had 0, but there the ATTACK crews never left the truck, so nothing was at risk.

### 4.3 How units move (4 demo fires, nearest, Step 2 final)

| | Chouf | Akkar | Bank_28 | Bentael |
|---|---|---|---|---|
| Truck minutes off the road / over the speed cap | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Crew minutes on foot (of which on the hose) | 455 (423) | 166 (149) | 228 (211) | 341 (318) |
| Crew minutes next to a burning cell (in the black) | 46 (0) | 11 (0) | 34 (7) | 25 (0) |
| Crew minutes retreating | 14 | 13 | 5 | 7 |
| Closest approach to fire, crew / truck (cells) | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 |
| Longest crew walk in a minute | 53 m | 49 m | 55 m | 55 m |

"1 cell" for the crew is by design: the nozzle stands next to a slow edge. "1 cell" for a truck means the fire came
to within 30 m of a parked or retreating truck. That's tight, but none were caught.

### 4.4 How the fire spreads, and what the water does (nearest; do-nothing is identical in all versions)

| Fire | Do-nothing (1 h / 3 h / 6 h or end) | Step 1 | WIP (on foot) | **Step 2 final** |
|---|---|---|---|---|
| chouf_01 | 18 / 85 / 353 ha | 167 ha | 338 ha | **337 ha** |
| akkar_01 (10.7 m/s) | 0.7 ha, escapes at 139 min, 614 ha | 186 ha, escapes 198 min | 688 ha, 149 min | **510 ha, 147 min** |
| bank_28 | 20 / 163 ha, escapes 217 min | 639 ha, escapes 331 min | 582 ha, 291 min | **286 ha, escapes 217 min** (= do-nothing) |
| bentael_01 | 7 / 23 / 49 ha | 22 ha | 41 ha | **41 ha** |

| Water, chouf_01 | Step 1 | WIP | Step 2 final |
|---|---|---|---|
| Engine sprays | 493 | 54 | **81** |
| Cells put out by engines | 76 | 11 | **7** |
| Helicopter drops | 61 | 61 | 62 |
| Water used | 141,300 L | 53,500 L | 59,600 L |

Across all four fires, engine put-outs went from 76 / 6 / 52 / 41 to 7 / 1 / 2 / 4. The fire physics did not change
in Step 2: do-nothing is identical in every version, and helicopter drops are the same. The whole difference is the
engines.

### 4.5 Why the engines lost their effect, and the decision it needs (honest)
- **The truck's safety zone (2 cells, 60 m, §5.4) still applies to a parked truck.** It must stand where no burning
  cell is within 2 cells.
- **Inside the 90 m circle, only 4 cells lie beyond that zone:** exactly 3 cells straight north, south, east or west.
  The old 3-cell square had 24 such cells (the whole ring at distance 3). So direct attack lost about 6× its targets,
  which matches the drop in sprays (493 → 81).
- **The 3 min set-up per new nozzle and the safety moves cost a little more on top.**
- **Nothing was tuned back up,** as you asked. Options for you:
  - (a) Keep it as is: realistic and safe, but engines barely put fire out; lines (Step 3) and helicopters carry the
    containment.
  - (b) A smaller safety zone for a **parked** truck with its crew on the hose (1 cell 🔴), since crews work from the
    road edge with an escape route. That would bring back the 3 + 1 / 2 + 2 cells.
  - (c) A longer hose lay (real progressive hose lays run 100–300 m), e.g. `hose_reach_m` 120 🔴.
  - (d) Roadside-only hose work at ≥ 6 m/s wind (the WIP's `foot_attack_max_wind_mps`), a **safety** addition for
    spotting winds like Akkar's. It lowers effectiveness further.

  My recommendation: (b), plus (d) for safety, then measure again. This is your call.

### 4.6 New 🔴 numbers (config paths)
- `units.crew.hose_reach_m` 90 · `units.crew.hose_setup_min` 3 (replaces `setup_min` 2) ·
  `units.crew.local_arrival_margin_cells` 40 (cost bound, moved from code).
- `hose_reach_cells` 3 is kept for the v1 rule only (no road layer: synthetic maps).

## 5. Tests
- `fix/hose-final` `e7ea390`: **325 passed · 13 skipped · 3 xfailed · 0 failed** (318 on `main`; +3 from Step 1,
  +4 hose tests).
- New: `test_hose_reach_is_a_90_m_circle_not_a_square`, `test_new_nozzle_costs_the_setup_time_then_the_crew_sprays_from_it`,
  `test_a_qualifying_nozzle_is_kept_no_new_setup`, `test_recorded_sprays_stay_within_the_hose_and_the_crew_does_not_jump`.
- Changed on purpose:
  - `test_engine_intercepts_ahead_of_the_front` gets a walk router (the crew lays the hose out);
  - `test_crews_walk_on_passable_cells…` checks walking speed only on on-foot frames (a boarding minute ends with a
    ride);
  - `run_minutes` calls `start_minute` like the env.
- Full suite on every pushed code branch (2026-11-08 evening, same laptop): `fix/water-control` `2be25d0` **321 passed** ·
  `perf/reset-speed` `bdf65a1` **319 passed** (main's 318 + the clip test) · `fix/hose-final` `5fe4373` **325 passed**;
  each with 13 skipped · 3 xfailed · 0 failed.

## 6. What is still running, and what is left before Steps 3–7
**Running now:** nothing. All background runs have finished, and the scratch worktrees are idle.

**Left before Steps 3–7 (waiting on you):**
1. **Push** (your OK or your hands), for each local branch:
   - `docs/realism-plan-2026-11-08` (`d39bdfb`), plans + D134;
   - `fix/water-control` (`2a761e9`), D135 ✅, merge-ready;
   - `perf/reset-speed` (`bdf65a1`);
   - `fix/hose-final` (`334c475`), on top of `fix/water-control`.
2. **Decision on §4.5**: (a) / (b) / (c) / (d). Step 3 `line_ahead` and the Step 4 "water + line" test depend on how
   strong engines are.
3. Done since: the full suite on all three code branches (§5), docs synced (`START_HERE`, env event list, D13 note),
   all branches pushed. Still open: the PPO smoke speed (Step 7 measures it).

**Then, tomorrow:** Steps 3 → 7 as in the plan, `line_ahead` first, with the `obs_mode` switch in Step 6.

## 7. Still unrealistic / open
- Engines are now weak at direct attack (§4.5).
- The local arrival estimate uses the nearest burning cell only (a far fast head can be missed; the threat map
  backs it up).
- Spot fires are not predicted for crews on foot (Akkar's 10.7 m/s wind).
- The hose lay is a straight line (the crew's walk out is routed through the black, the hose is not).
- bank_28 and akkar_01 still escape with nearest; nearest never cuts line (Step 3).
- The `extinguish` event and the hose are not drawn by the viewer yet (Batch 2).
- Laptop speed drifts up to ±50 % between runs today: compare only interleaved runs.

## 8. Step 2b: engagement doctrine (D139, D140, `fix/engagement-doctrine`, 2026-11-08)

**Status: built and tested; waiting for review.** Crews caught are 0 on all 4 demo fires, on both fleets, after tracing
every caught crew minute by minute. Crews caught are not 0 on every scenario (validation numbers below). D139 and D140 are
proposed and need Charbel's agreement; D140 replaces the fleet the team chose in D103.

### Burned area and water (nearest-flames, 4 demo fires)
"Same fires" keeps the old fleet and its random draws, so only the unit rules differ from the Step 2 final column.

| Fire | Step 2 final: ha · sprays · put-outs · caught | Step 2b, same fires (3·4·0·3) | Step 2b, new fleet (3·4·3·3) | Do-nothing ha (old / new fleet) |
|---|---|---|---|---|
| chouf_01 | 336.9 · 81 · 7 · 0 | 339.6 · 155 · 52 · 0 | 329.1 · 152 · 38 · 0 | 352.5 / 352.5 |
| akkar_01 | 510.2 · 29 · 1 · 0 | 618.1 · 12 · 0 · 0 | 572.8 · 13 · 0 · 0 | 614.4 / 741.9 |
| bank_28 | 285.6 · 49 · 2 · 0 | 282.4 · 63 · 13 · 0 | 284.1 · 76 · 6 · 0 | 290.6 / 290.6 |
| bentael_01 | 40.9 · 67 · 4 · 0 | 35.1 · 114 · 16 · 0 | 31.9 · 94 · 11 · 0 | 48.5 / 49.1 |

Unit minutes on the new fleet, direct / indirect: chouf 104 / 225, akkar 0 / 193, bank 16 / 149, bentael 50 / 252. Firebreak
cells cut: 12, 10, 4, 7. Peak flame length: 9–15 m. Akkar has no direct work because its wind is above the roadside limit.

- Engines put out far more fire than in Step 2 final (Chouf 7 → 52 on the same fires). Burned area barely moves except on
  Bentael: the `nearest` baseline still never anchors or cuts line.
- Akkar got worse on the same fires (510 → 618 ha, about do-nothing), as expected from the roadside-only rule at 10.7 m/s.
- Do-nothing is identical to before on the same fires, so the fire engine did not change.

### Crews caught: what changed, and what is left
Each pattern traced on the demo fires now has a rule (`docs/how-units-work.md`): a truck moves towards its crew only if that
is closer and quicker than the walk; a crew with no road out and no black next to it leaves the truck; a line crew regroups
when its transport is threatened; a refill trip only goes to a safe water point.

| Nearest-flames, first 30 validation scenarios | Fleet | Crews caught | Scenarios with one | Mean burned |
|---|---|---|---|---|
| `main` `3462c00` | 3·4·0·3 | 4 | 3 | 104.3 ha |
| this branch | 3·4·3·3 | 7 (5 engine, 2 hand crew) | 5 | 103.4 ha |

Per crew sent the rate is the same, 3.3 % (4 of 120, 7 of 210), mostly in high wind. So the requirement holds on the 4 demo
fires, not on every fire. The commander also pays `C_crew` for each one, so it has a reason to avoid them.

### Other numbers
- Flame length vs Anderson (1982): within 7 % on all 7 fuel models. Physics acceptance: 83 passed, 3 xfailed (unchanged).
- Tests: 339 passed · 21 skipped · 3 xfailed · 0 failed, no Numba or RL extras (new file `tests/test_engagement.py`).
- Speed (interleaved, W 192, 1 worker, 30 val scenarios, Numba on, i7-13650HX, 2026-11-08, three runs each): `main` 5.1, 5.1,
  5.0 decisions/s; this branch 4.1, 4.2, 4.1. Means 5.07 and 4.13: **about 18 % slower, inside the 20 % limit**, with 3 more
  units. Each run plays the fleet's own decisions (1,652 and 1,544), so the mix is not identical.
- The ≥ 30 decisions/s budget is **not shown by this measurement**: both versions are far below it because the laptop was
  throttled that day (fire-only 401–859 steps/s, against 761–1,733 in §2). Measure it again on a cool machine, with Step 7.
- Cost cut after the first version (no Numba, about a third slower): open road pieces once per minute, a lookup table for the
  arrival direction, fewer repeated distance checks.

### Deviations from the handoff
- Flame intensity uses `I_R · 384/σ` for `H·w`, because the total fuel load overshoots Anderson's flame lengths.
- Flame length is in `info` only, not the episode file, since adding it would be a format change.
- The stand-off of "1 cell" means a truck may be on the next cell to a burning one; driving past keeps the 2-cell zone.

## 9. State check and the Step 2b effect (Charbel, 2026-11-10)

### 9.1 State of `main` (`9e19362`)
- Merged: #48 (integration of docs, water, speed, hose branches), #49 (Step 2b), #50 (site and viewer, D141–D145).
- Decisions (Charbel 2026-11-10): D137, D138 ✅; D139, D140 ✅ (team) with the table below; D141–D145 stay proposed.
- Tests: 341 passed · 19 skipped · 3 xfailed · 0 failed (all extras). Physics acceptance + engagement: 104 passed, 3 xfailed.
- **The fire did not change.** Do-nothing on 6 val runs, fire states + rewards only: the same hash on `ed64ea5` (before
  Step 2b) and on `main`, with both fleets (`0465ae6ce347bd35`). The old `8baf33367bb6df2a` was a nearest-flames hash on
  the speed branch: it still reproduces there, but every unit rule since then changes what nearest-flames does.
- **Speed** (1 worker, W 192, 30 val scenarios, Numba on, Balanced, fire-only ≈ 1,600 steps/s, interleaved, 2 runs each):
  speed branch alone 35.7 / 36.3 · `main` 3·4·3·3 17.4 / 17.5 · `main` 3·4·0·3 20.2 / 22.2 decisions/s. The reset fix
  still works; the per-minute engine logic of D136 + D139 costs it back (engines 71 % of the step time: local arrival
  estimate, road-out check, escape point, hose). **Below the 30 target; accepted for now** (Charbel): the speed step is
  after Step 7, only if training throughput is too low.
- Install: `uv sync --extra gis --extra rl --extra speed` (without `speed`, `uv sync` removes Numba).

### 9.2 Step 2b effect: 4 demo fires, nearest-flames, fleet 3·4·3·3
Same seeds and start hours as the demo episodes; each version run with the same fleet, so the fires are the same.
Step 1 = `fix/water-control` `2be25d0` (3-cell square hose, up to 127 m) · Step 2 final = `ed64ea5` (90 m, 2-cell
stand-off) · Step 2b = `main` (120 m, flame-based stand-off, flame limits, roadside-only at wind ≥ 6 m/s).
Direct / indirect minutes are counted the same way on all three versions, from the recorded events: direct = an engine
spray (1 min) or a helicopter drop (× drop time) on a cell that was burning; indirect = a spray or drop on an unburned cell
(wetting ahead) + a minute in which a ground unit cut line. (Step 2b's own counters, which count every minute in LINE
mode, read 104/225, 0/193, 16/149, 50/252.)

| Fire | Version | Burned ha | Escape (min) | Engine sprays | Engine put-outs | Line cells | Crews caught | Direct / indirect min |
|---|---|---|---|---|---|---|---|---|
| chouf_01 | Step 1 | 211.1 | no | 362 | 84 | 7 | 0 | 222 / 177 |
| | Step 2 final | 339.7 | no | 89 | 6 | 6 | 0 | 24 / 102 |
| | **Step 2b** | **329.1** | no | 152 | 38 | 12 | 0 | 106 / 88 |
| akkar_01 | Step 1 | 106.9 | **yes, 173** | 85 | 3 | 0 | 0 | 20 / 83 |
| | Step 2 final | 606.6 | **yes, 141** | 22 | 1 | 0 | 1 | 4 / 38 |
| | **Step 2b** | **572.8** | **yes, 142** | 13 | 0 | 10 | 0 | 0 / 43 |
| bank_28 | Step 1 | 280.6 | **yes, 217** | 120 | 17 | 2 | 1 | 82 / 49 |
| | Step 2 final | 291.6 | **yes, 220** | 57 | 1 | 3 | 0 | 11 / 58 |
| | **Step 2b** | **284.1** | **yes, 220** | 76 | 6 | 4 | 0 | 17 / 72 |
| bentael_01 | Step 1 | 25.0 | no | 192 | 28 | 0 | 0 | 97 / 142 |
| | Step 2 final | 33.0 | no | 69 | 3 | 0 | 0 | 16 / 100 |
| | **Step 2b** | **31.9** | no | 94 | 11 | 7 | 0 | 50 / 96 |

Do-nothing on the same fires: 352.5 · 741.9 (escapes) · 290.6 (escapes) · 49.1 ha.

### 9.3 Are the engines effective again? (honest)
- **Partly, at putting fire out; not at containing it.** Against Step 2 final, Step 2b's engines spray 1.4–1.7× more and
  put out 6× more cells on Chouf (6 → 38) and 3–6× more on Bentael and Bank. That is about half of Step 1's direct work
  (Chouf 106 vs 222 direct minutes, 38 vs 84 put-outs), and Step 1's hose reach was not honest.
- **Burned area barely moves:** −3 to −6 % against Step 2 final on every fire, and the outcome (escape or not) is the same
  on all 4 fires in all 3 versions. Chouf with nearest is only 7 % better than do-nothing (329 vs 353 ha).
- **Akkar:** at 10.7 m/s wind the roadside-only rule leaves the engines no direct work at all (0 direct minutes). That is
  the doctrine, but it means engines cannot help on windy fires, which is when they are needed.
- **The safety result holds:** 0 crews caught on all 4 fires (Step 1 and Step 2 final each had one with this fleet).
- **What this does and does not say:** nearest-flames sends every unit at the closest flames and never anchors or cuts
  ahead, so it measures the units' rules, not what a good tactic can do with them. Whether this fleet can hold a medium fire
  is exactly the Step 4 gate, with `line_ahead` (Step 3).

### 9.4 Viewer format check (read only, for Antonios)
`main`'s viewer (v2.1.0) loads a fresh episode recorded today, the re-recorded demos and live mode with 0 console errors;
contract sync passes; hand crews and the `hose_setup` / `hose` reasons are shown. Not drawn honestly yet: put-out cells
(no `extinguish` handling, they look burned out), the hose during set-up, and the nozzle at the recorded crew. Flame
length is not in the episode (a format change). Full list: `docs/audit/simv3/VIEWER_GAPS_2026-11-10.md`.

## 10. Step 3: baseline 4 `line_ahead` (D146, `feat/baseline-line-ahead`, 2026-11-10)
Branch: on top of `docs/install-speed-decisions-2026-11-10` (not merged yet). Code commit `0d59fd1`.

### 10.1 What it does
A rule policy on the existing orders, reading only the observation and the mask (like the agent):
- **Head:** from the threat map (arrival time per 60 m block), the direction in which the fire will spread in the next
  hour; downwind if that is unclear.
- **Hand crews (3): LINE across the head.** The sector ahead of the head that the fire reaches no sooner than 80 min
  (travel 30 + first cut 30 + safety margin 20 🔴), nearest the head's axis, plus its two neighbours across the head.
  A crew keeps its line while the fire is still ≥ 15 min away.
- **Engines (4): ATTACK the flanks** (burning sectors to the side of the head, left and right in turn). The engine
  rules decide direct vs indirect by flame length (D139).
- **Helicopters (3):** 2 DROP on the head sector, 1 on the burning sector nearest the line. **Drones:** SCAN.
- Numbers in `configs/baselines.yaml`, set before the first run. One design fix before any evaluation run: sorting line
  sectors by arrival alone picked diagonal sectors (the unit test caught it); now "straight ahead first".

### 10.2 Results: 60 val scenarios, fleet 3·4·3·3, W 192
Run `experiments/20261110-1355_eval_val` (commit `0d59fd1`, clean; config hash `b6fb7887086c`), 8 workers, 2 min.
Mean [95 % CI]. Contained = not escaped and ≤ 1 ha growth in the last hour (or out).

| Policy | Contained | Escaped | Fires out | Burned ha | Value lost | Crews caught (scenarios) |
|---|---|---|---|---|---|---|
| do-nothing | 7 % | 40 % | 0 % | 124.0 | 2,508 [1,064, 4,829] | 6 (2) |
| nearest | 25 % | 38 % | 17 % | 109.8 | 2,288 [807, 4,810] | 17 (9) |
| **line_ahead** | **23 %** | **38 %** | **15 %** | **105.1** | **2,267 [846, 4,569]** | **14 (9)** |

Paired against do-nothing, line_ahead: burned −18.8 ha [−27.5, −10.5] (better in 75 % of scenarios), value lost
−241 [−375, −105]; nearest: −14.1 ha [−25.5, −3.4], −220 [−489, +65]. Training tiles (n 20) vs held-out Bentael (n 40):
line_ahead contains 10 % vs 30 %.

### 10.3 Reading (honest)
- **line_ahead is not better than nearest.** It contains 14 fires, nearest 15; 13 of them are the same fires. It burns a
  little less (105 vs 110 ha) and its value-lost CI is a bit tighter, but the outcome (escape or not) changes in only
  1–2 scenarios out of 60.
- **The lines are too slow to matter.** On Chouf the 3 hand crews cut 54 cells (1.6 km) in 6 h, while the fire's perimeter
  grows by several km. With the hand-line rates in `units.yaml` (1.5–4 m/min per crew 🟡/🔴, in the NWCG range) a
  720 m sector edge takes one crew 3–8 h.
- **Escape decides most fires:** 38–40 % reach the window border under every policy, mostly early (the training
  tiles: 60–65 %).
- **Crews caught are not rare:** 14–17 per 60 episodes with units working, and 6 with do-nothing. The do-nothing ones
  are caught at the staging point (`val_akkar_01_01`: 4, `val_bentael_01_18`: 2), which is the station-in-fire problem of
  Step 5. The others are in the unit rules (D136/D139), mostly in strong wind (Step 2b found 3.3 % per crew sent).
- Nothing was tuned to improve these numbers.

## 11. Step 4: control tests + CONTROLLABILITY GATE (`test/containment`, 2026-11-10) — **STOP: too hard**
Branch on top of `feat/baseline-line-ahead`. Tests + `scripts/controllability_gate.py`: commit `8853909`.

### 11.1 Control tests (`tests/test_containment.py`, all pass; numbers from `pytest -s`)
| # | Test | Result |
|---|---|---|
| 1 | Put-out holds: every burning cell of a 20 min grass fire put out | 46 cells put out; out, and burned area unchanged for 6 h |
| 2 | No reignition: 50 seeded fires (spotting + ROS noise on, 3 fuels, wind 0–12 m/s), water every 5 min | 1,983 put-out cells, **0** burned again |
| 3 | Wet band (3 cells, 90 min wet) dropped 2 cells ahead of a 5 m/s grass head | held **76 min**: more than the 60 min fully wet (D135 fade), **less than the plan's ≥ 81 min** (wet − 10 %), which predates the fade |
| 4a | Complete 1-cell LINE ring, shrub, 10 m/s, no spotting | nothing outside burns in 6 h (36 cells still creep upwind inside) |
| 4b | Same ring with spotting on (20 seeds) | **the fire got out in 14 of 20** (embers 2–5 cells over a 30 m line); the plan expected "small" |
| 5 | Water + line together (the realistic tactic) | = the gate below: **13 %** contained |
| 6 | No hidden spread: 20 env episodes × 2 h, nearest-flames | 2,049 physics minutes, **0** cells lit without a burning neighbour (chained over sub-steps) or an ember |

Water and lines do what they should cell by cell (1, 2, 4a, 6). Two numbers are weaker than the plan assumed: a wet band
holds ~15 % less than "wet time − 10 %", and a hand line in strong wind is crossed by embers in most runs.

Full suite on `test/containment` (all extras incl. Numba): 361 passed · 13 skipped · 3 xfailed · 0 failed.

### 11.2 The gate
Run `experiments/20261110-1402_eval_val_gate` (commit `8853909`, clean; 8 workers). Medium = the middle 30 of
the 60 val scenarios by do-nothing difficulty (none goes out alone): 21 Bentael (held-out), 5 Akkar, 4 Chouf.

| Policy | Contained [95 % CI] | Escaped | Fires out | Burned ha [95 % CI] | Crews caught / episode |
|---|---|---|---|---|---|
| do-nothing | 0 % [0, 0] | 30 % | 0 % | 151.3 [116.4, 196.8] | 0.00 |
| nearest | 13 % [3, 27] | 27 % | 10 % | 126.3 [92.6, 167.8] | 0.37 |
| **line_ahead** | **13 % [3, 27]** | **27 %** | **10 %** | **124.8 [90.8, 166.9]** | **0.20** |

**Verdict: STOP. line_ahead contains 13 % < 40 % of medium fires: too hard** (handoff: expected ≈ 60–70 %).
- Not a threshold effect: of line_ahead's 30 medium fires, 8 escape (minute 106–273) and 18 are still growing
  6–71 ha in the last hour. With 5 ha it would still be 13 %, with 10 ha 30 %.
- Same rows as the Step 3 run on every one of the 180 episodes (two process pools): the result is deterministic.
- line_ahead = nearest here: the tactic does not change the outcome, the fleet's means do.

### 11.3 What this says, and the options for the team (no change made)
The fire engine, the water and the lines are correct cell by cell (11.1). What fails is the **amount** of control the
fleet produces against the size and speed of these fires in 6 h:
- **Hand-line production:** 3 crews cut ~1.6 km in 6 h on Chouf (§10.3); one sector edge (720 m) takes a crew 3–8 h
  (`line_rate_m_per_min` 1.5–4 🟡/🔴). Check against the NWCG production-rate tables (crew type, fuel model).
- **Lines are crossed by embers** in strong wind (4b: 14 / 20) and the LINE order cuts one straight sector edge, not a
  line that follows the fire and ties into the black.
- **Wet bands hold ~76 min** (11.1 #3), helicopters carry 700 L at 0.5 delivery efficiency 🔴, and the 9.5–20 km dip
  trips limit the drop rate.
- **Escape at the window border** ends 27–30 % of the medium fires within 2–4.5 h (W 192 = 5.8 km).
Options, one at a time, each with a §16 row and the gate re-run (handoff Plan B allows tuning 🔴 values only after
training starts; the gate asks the team to decide now): (a) re-check hand-line rates and crew size against NWCG tables;
(b) LINE that follows the fire edge and anchors (unit script change); (c) engine crews also cut line in line_ahead
(policy change); (d) heli water: delivery efficiency / dip distance; (e) a larger window or a later escape rule (Phase 5);
(f) accept "too hard" and train anyway (the agent would learn to reduce damage, not contain).

## 12. Gate review (Charbel, 2026-11-10) and G1: crew sizes and NWCG line rates (`fix/g1-line-rates`, D148)
D146 and D147 accepted. Plan: fix controllability one change at a time (G1–G5), gate + 4 demo fires after each;
stop when line_ahead contains 40–95 % or after G5; hard deadline Nov 13, then option (f).

### 12.1 What changed
- **Line rate = per-person rate × crew size** (`Crew.line_rate`, used by engines and hand crews).
- **Per-person rate:** NWCG *Fire Line Production Rate Tables* (2021, the PMS 210 tables, from San Dimas Tech Tip
  1151-1805P, 2011). Sustained line of a 20-person **Type II** crew, **indirect**: 4.2 ch/h (range 2.7–5.7), the same for
  fuel models 1–6 and 8–10. ÷ 20 = **0.0704 m/min per person**. Village 0.05 (no table).
  - Why Type II: Lebanese crews are not hotshots.
  - Why indirect: LINE cuts ahead of the fire.
  - Why not NWCG's per-person *initial-action* table: NWCG says not to use it for sustained line. It is tried below as
    a sensitivity run only.
- **Crew sizes (Lebanese context 🔴, Charbel):** engine crew 5 (4–6, Civil Defence truck), hand crew 8 (7–10, Civil
  Defence + army / volunteers). Before: ~15–20 per engine, ~20 per hand crew, and rates of grass 4 · shrub 1.5 ·
  forest 2 m/min per crew, which mixed direct and indirect columns.
- A hand crew of 8 now cuts 0.56 m/min, so one 30 m cell takes **53 min**. An engine crew of 5: 0.35 m/min, 85 min.
- Test 3 (wet band) now checks the D135 fade formula: held = T_full + √(2·n·F·d/R) + d/R
  (T_full = 60, F = 30 min, n = 3, d = 30 m, R = the measured head speed). Measured 27.3 m/min → formula 75.2 min,
  measured 76 min.
- `scripts/controllability_gate.py --config KEY=VALUE` runs the gate with config overrides (sensitivity runs).

### 12.2 Gate (30 medium val fires), fleet 3·4·3·3
Runs: `experiments/20261110-2112_eval_val_gate` (hand crew 8), `…-2114_eval_val_crew_size5_gate`, `…-2117_eval_val_crew_size12_gate`, `…-2119_eval_val_line_rate_per_person_m_p_line_rate_per_person_m_p_gate` (initial-action rates), all commit `768de23`.

| Variant | line_ahead contained | escaped | burned ha | crews caught / ep. | nearest contained | nearest burned ha |
|---|---|---|---|---|---|---|
| Before G1 (§11) | 13 % | 27 % | 124.8 | 0.20 | 13 % | 126.3 |
| **G1, hand crew 8 (default)** | **13 % [3, 27]** | 30 % | 133.4 | 0.23 | 13 % | 124.9 |
| G1, hand crew 5 | 13 % | 27 % | 135.0 | 0.20 | 13 % | 120.9 |
| G1, hand crew 12 | 13 % | 27 % | 131.6 | 0.23 | 13 % | 121.4 |
| G1 + NWCG initial-action per-person rates (sensitivity) | 13 % | 27 % | 122.7 | 0.10 | 13 % | 124.2 |

The initial-action rates are 4.0 ch/h per person in grass (FM1), 0.4 in shrub (FM4), 1.0 in forest (FM10) and 2.0 in
villages (FM8), for both crew types. That is 2–19× the sustained rate.

**Verdict: STOP rule not met, so on to G2.** line_ahead contains 13 % (< 40 %) at every crew size, and also with rates
2–19× faster. Do-nothing stays 0 % / 151 ha.

### 12.3 Demo fires (G1 default), burned ha · escape minute · line cells · crews caught

| Fire | Step 2b, nearest | G1, nearest | G1, line_ahead |
|---|---|---|---|
| chouf_01 | 329.1 · no · 12 · 0 | 329.3 · no · 2 · 1 | 326.5 · no · 8 · 0 |
| akkar_01 | 572.8 · 142 · 10 · 0 | 572.8 · 142 · 2 · 0 | 698.2 · 144 · 0 · 1 |
| bank_28 | 284.1 · 220 · 4 · 0 | 300.5 · 223 · 0 · 1 | 289.0 · 218 · 4 · 0 |
| bentael_01 | 31.9 · no · 7 · 0 | 35.9 · no · 5 · 0 | 36.4 · no · 6 · 0 |

### 12.4 What G1 shows
Hand line does not decide the outcome on these fires, at any crew size we can defend.
- At the NWCG sustained rate, 3 hand crews of 8 cut about 20 cells (600 m) in 6 h. The medium fires have perimeters
  of several km.
- Even at the faster initial-action rates the containment rate does not change.
- What holds or loses a fire here is water (helicopters, engines) and the escape at the window border.
- Not changed, on purpose: `line_ahead`'s own `first_cut_min` 30 (`configs/baselines.yaml`) was set with the old rates.
  It is a policy number, and the gate review says to tune nothing beyond each G.

## 13. G2: anchored line (`fix/g2-anchored-line`, on top of G1, D149)
### 13.1 What changed
LINE no longer cuts one straight sector edge (`src/units/anchored_line.py`, used by `Engine._plan_line`, so by
engines and hand crews):
1. **Follow the fire's edge.** The line is the border of the region the fire reaches before T. It follows the fire
   "T minutes ahead".
2. **Choose T.** The first T (every 10 min, up to 300) at which the crew can get there, cut every cell in order, and
   still finish each cell 20 min before the fire. If no T works, the T with the most cells finished in time.
3. **Anchor and tie in.** Start at the end nearest an anchor: burned, firebreak or non-fuel. Straight 4-connected
   connectors of ≤ 8 cells link the anchor to the start, and the far end to its nearest anchor.
   - **OSM roads are not anchors:** the fire grid does not know them, and a road cell burns like its land cover.
- If the fire reaches no cell of the sector within 300 min, the old sector-edge rule is used.
- Numbers: `units.crew.anchored_line` (shared by hand crews) 🔴.
- 6 synthetic tests (`tests/test_anchored_line.py`).

### 13.2 Gate (`experiments/20261110-2127_eval_val_gate`, commit `78d7add`)

| | line_ahead | nearest | do-nothing |
|---|---|---|---|
| contained | **13 % [3, 27]** | 10 % [0, 20] | 0 % |
| escaped | 27 % | 27 % | 30 % |
| burned ha | 136.2 | 119.5 | 151.3 |
| crews caught / episode | 0.30 | 0.23 | 0.00 |

### 13.3 Demo fires (burned ha · escape minute · line cells · crews caught)

| Fire | G1, nearest | **G2, nearest** | G1, line_ahead | **G2, line_ahead** |
|---|---|---|---|---|
| chouf_01 | 329.3 · no · 2 · 1 | 329.2 · no · 6 · 0 | 326.5 · no · 8 · 0 | 330.9 · no · 7 · 1 |
| akkar_01 | 572.8 · 142 · 2 · 0 | 572.8 · 142 · 0 · 0 | 698.2 · 144 · 0 · 1 | 698.2 · 144 · 0 · 1 |
| bank_28 | 300.5 · 223 · 0 · 1 | 284.5 · 220 · 3 · 0 | 289.0 · 218 · 4 · 0 | 289.4 · 218 · 5 · 0 |
| bentael_01 | 35.9 · no · 5 · 0 | 26.9 · no · 10 · 0 | 36.4 · no · 6 · 0 | 39.4 · no · 9 · 0 |

**Verdict: STOP rule not met, so on to G3.** The line is now in the right place, but at the G1 rates it is only 0–10
cells (≤ 300 m) per episode. Where it goes cannot change these fires.

## 14. G3: engine crews work indirectly when direct attack is barred (`fix/g3-engine-indirect`, on G2, D150)
### 14.1 What changed
**When:** direct attack is barred. Either the wind is ≥ 6 m/s (roadside only), or a burning cell within hose reach
has flames ≥ 2.4 m.

**What the engine crew does instead of waiting:**
1. **Wet line.** It sprays unburned cells in hose reach that the fire will reach while they are still fully wet
   (arrival between set-up + `retreat_arrival_min` = 13 min and the 60 min full-wet time), soonest first. In
   roadside-only wind the nozzle stays at the truck.
2. **Else, cut line beside the road.** It cuts the cell beside the parked truck that the fire reaches soonest, but no
   sooner than the cut time + 20 min.

Config: `units.crew.indirect_work` 🔴. Tests: 2 in `tests/test_engagement.py`.

### 14.2 Gate (`experiments/20261110-2133_eval_val_gate`, commit `353e82e`)

| | line_ahead | nearest | do-nothing |
|---|---|---|---|
| contained | **17 % [3, 30]** | 17 % [3, 30] | 0 % |
| escaped | 23 % | 27 % | 30 % |
| fires out | 17 % | 10 % | 0 % |
| burned ha | 125.4 | 127.7 | 151.3 |
| crews caught / episode | 0.33 | 0.17 | 0.00 |

### 14.3 Demo fires (burned ha · escape minute · engine sprays · crews caught)

| Fire | G2, nearest | **G3, nearest** | G2, line_ahead | **G3, line_ahead** |
|---|---|---|---|---|
| chouf_01 | 329.2 · no · 157 · 0 | 324.2 · no · 151 · 0 | 330.9 · no · 69 · 1 | 317.2 · no · 125 · 0 |
| akkar_01 | 572.8 · 142 · 13 · 0 | 604.4 · 138 · 61 · 0 | 698.2 · 144 · 0 · 1 | 630.4 · 141 · 6 · 1 |
| bank_28 | 284.5 · 220 · 76 · 0 | 294.8 · 220 · 73 · 0 | 289.4 · 218 · 46 · 0 | 298.1 · 223 · 65 · 0 |
| bentael_01 | 26.9 · no · 153 · 0 | 29.6 · no · 114 · 0 | 39.4 · no · 70 · 0 | 36.9 · no · 111 · 0 |

**Verdict: STOP rule not met, so on to G4.**
- G3 is the first change that moves the gate: +1 fire contained, escapes 27 → 23 %, fires out 10 → 17 %.
- Akkar (10.7 m/s wind) now gets a wet line from the engines (nearest: 61 sprays, was 13), but it still escapes at
  minute 138.
- Crews caught are still well above the G4 target.

## 15. G4 = Step 5: crew safety and the station fix (`fix/g4-crew-safety`, on G3, D151)
### 15.1 What the crews were caught by (G3, 60 val × 3 policies, traced minute by minute)
34 crews caught: do-nothing 6, nearest 11, line_ahead 17. None of the 34 cells was lit directly by an ember.
- **A. At the station (6 per policy, every policy).** `akkar_01_01` and `bentael_01_18` ignite 360 m and ~100 m from
  the station. The crews sit out the alarm delay + turnout (~23 min). When they may leave, every road is closed, so
  they leave the truck on foot and are caught at minutes 26–29.
- **B. On the job.** Mostly hand crews on LINE, and engine crews on the hose or walking. They start to retreat when
  the fire is 1–2 cells away, mostly in wind ≥ 6.5 m/s (up to 15).

### 15.2 What changed
1. **Station alarm** (`Engine._station_alarm`, `units.*.station_alarm`). A crew still in its delay leaves 2 min after
   the fire comes within 10 cells (300 m) of its station. Traced: `akkar_01_01` now leaves at minute 6 and is at
   staging by minute 15.
2. **Ember zone** (`Engine._ember_zone`, `units.*.ember_safety`). In wind ≥ 6 m/s, a cell is in the ember zone if it
   lies downwind of a burning cell, within that cell's spotting reach from `fire.spotting` (5 cells, 20 for crown) + 1,
   and ≤ 2 cells off the wind axis. A crew on foot there retreats; LINE skips such cells; no nozzle goes there.
3. **Walk back.** "Soon" (time to retreat) now adds the walk back to the truck (straight, flat, × 1.5) to
   `retreat_arrival_min`.
4. **Ignition-free zone (Step 5), training sampler only.** An ignition within 90 m of its station is re-drawn.
   - A first try at 600 m re-drew 39 of every 60 typical ignitions (val median: 387 m from the station) and all 4 demo
     fires. That would move training fires away from the val/test mix, so it is now 90 m (the station and its
     neighbour cells). Run `experiments/20261110-2157_eval_val_gate` is the 600 m version (same val numbers: the
     frozen specs keep their ignitions).
   - The helibase is off-map by construction.
   - **Not done:** the Step 5 check "a road path from the station to the fire area".
5. A test fix found on the way. `test_road_line` counts a point on the boundary between two diagonal road cells as on
   the road (within 1.5 m): the truck follows the OSM polyline across a cell corner.

### 15.3 Crews caught on the 60 val scenarios (target: < 1 per 60, every policy)

| Version | do-nothing | nearest | line_ahead |
|---|---|---|---|
| G3 | 6 | 11 | 17 |
| **G4 (committed)** | **0** ✅ | **5** ❌ | **6** ❌ |
| G4 + keep the route back to the truck (tried, reverted) | 0 | 10 | 7 |
| G4 + "worst-case fast head" check (tried, reverted) | 0 | 12 | 9 |

The two reverted tries:
- **Keep the route.** A crew walking back to its truck re-planned every minute (black-only route, then the normal
  one) and dithered in one spot. On the bank_28 demo three crews were caught that way at minute 187. Keeping the
  route fixed that case, but on val more crews were caught on the longer routes they then kept.
- **Worst-case fast head.** Distance to the nearest fire ÷ the fastest `fire.ros` towards the crew, ≤ margin → leave.
  It made crews leave more often, and more were caught.

**What is left (G4 committed, 11 crews):**
- 6 are in wind ≥ 8.9 m/s. `bentael_01_23` alone (15 m/s) is most of nearest's. People on foot cannot outrun a fire
  there once it is 1–2 cells away.
- 5 are in light wind: on a refill, the hose, an intercept or walking to the line. The fire's arrival estimate at the
  crew's cell drops from ~50 to < 5 min within 3 minutes, when a nearby front speeds up.

A rule that would likely work but is a doctrine decision for the team: **no work on foot within N cells of the fire
in wind ≥ X m/s** (crews stay with their transport).

### 15.4 Gate (`experiments/20261110-2205_eval_val_gate`, commit `387ac63`)

| | line_ahead | nearest | do-nothing |
|---|---|---|---|
| contained | **13 % [3, 27]** | 13 % [3, 27] | 0 % |
| escaped | 27 % | 27 % | 30 % |
| burned ha | 126.7 | 123.1 | 151.3 |
| crews caught / episode (medium 30) | 0.10 | 0.17 | 0.00 |

### 15.5 Demo fires (burned ha · escape minute · crews caught)

| Fire | G3, nearest | **G4, nearest** | G3, line_ahead | **G4, line_ahead** |
|---|---|---|---|---|
| chouf_01 | 324.2 · no · 0 | 341.3 · no · 1 | 317.2 · no · 0 | 331.6 · no · 1 |
| akkar_01 | 604.4 · 138 · 0 | 705.8 · 145 · 3 | 630.4 · 141 · 1 | 698.2 · 144 · 1 |
| bank_28 | 294.8 · 220 · 0 | 531.4 · 280 · 3 | 298.1 · 223 · 0 | 293.6 · 223 · 0 |
| bentael_01 | 29.6 · no · 0 | 33.2 · no · 0 | 36.9 · no · 0 | 36.9 · no · 0 |

**Verdict: STOP rule not met (line_ahead 13 %), so on to G5. The G4 target is met for do-nothing only.**
- On val, G4 removes the station losses and halves the rest.
- On the demo fires, nearest loses 7 crews (G3: 0): the walk-back retreat sends crews into the dithering described
  above.
- The gate goes back from 17 % (G3) to 13 %: crews leave the fire earlier.

## 16. G5: sturdier escape rule (`fix/g5-escape-rule`, on G4, D152)
### 16.1 What changed
The fire has escaped once it has **held the window border**:
- ≥ 3 border cells have burned (put-out cells do not count);
- the first of them ≥ 10 min ago;
- a border cell is still burning.

Before, the first burning border cell ended the episode. Config: `scenario.escape` 🔴. The episode format is the same:
the `escape` event and `ending.escape_cells` are unchanged, only their timing moves.

Tests (`tests/test_env.py`): a real escape after `hold_min`; one border cell for 20 min is not an escape; put-out
border cells do not count.

### 16.2 Gate (`experiments/20261110-2228_eval_val_gate`, commit `affdf3a`)

| | line_ahead | nearest | do-nothing |
|---|---|---|---|
| contained | **13 % [3, 27]** | 13 % [3, 27] | 0 % |
| escaped | 27 % | 27 % | 27 % |
| burned ha | 143.3 | 138.4 | 168.6 |
| crews caught / episode (medium 30) | 0.10 | 0.17 | 0.00 |

Crews caught on all 60 val scenarios: nearest 5, line_ahead 7, do-nothing 0.

### 16.3 Demo fires (burned ha · escape minute · crews caught)

| Fire | G4, nearest | **G5, nearest** | G4, line_ahead | **G5, line_ahead** |
|---|---|---|---|---|
| chouf_01 | 341.3 · no · 1 | 341.3 · no · 1 | 331.6 · no · 1 | 331.6 · no · 1 |
| akkar_01 | 705.8 · 145 · 3 | 892.1 · 155 · 3 | 698.2 · 144 · 1 | 878.4 · 154 · 1 |
| bank_28 | 531.4 · 280 · 3 | 574.7 · 290 · 3 | 293.6 · 223 · 0 | 330.9 · 233 · 0 |
| bentael_01 | 33.2 · no · 0 | 33.2 · no · 0 | 36.9 · no · 0 | 36.9 · no · 0 |

**Verdict:**
- The fires that escaped still escape, about 10 min later, with more area burned.
- No medium fire that touched the border was held there.

## 17. G1–G5 result: STOP, the gate is not passed (2026-11-10)
The rule: stop when line_ahead contains 40–95 % or after G5. After G5 it is still **13 %**.

| Step | line_ahead contained | nearest contained | escaped (line_ahead) | crews caught / 60 val (nearest · line_ahead) |
|---|---|---|---|---|
| Before (§11) | 13 % | 13 % | 27 % | 17 · 14 (Step 3 run) |
| G1 line rates (NWCG) + crew sizes | 13 % | 13 % | 30 % | — |
| G2 anchored line | 13 % | 10 % | 27 % | — |
| G3 engine indirect work | **17 %** | 17 % | 23 % | 11 · 17 |
| G4 crew safety + station fix | 13 % | 13 % | 27 % | 5 · 6 (do-nothing 6 → 0) |
| G5 escape rule | 13 % | 13 % | 27 % | 5 · 7 |

**What this says:**
- No unit-script change moves containment by more than one fire in 30.
- The hand lines are now cut at NWCG rates and in the right place, but they are only ≤ 10 cells (300 m) per episode.
- What decides these fires is the amount of water and line the fleet puts down against their size and speed. That
  matches the §11 diagnosis.
- G4 removed the station losses (do-nothing 0). Crews on foot are still caught in strong wind (≥ 8.9 m/s) and when a
  nearby front speeds up: 5–7 per 60 episodes for the active policies (target < 1). See §15.3.

**Next (team):**
- The deadline rule says: if < 40 % on Nov 13, option (f), train anyway. The agent would then learn to limit damage,
  not to contain.
- Steps 6–7 are not started. Step 7 (learnability, PPO 30 min) was "after the gate passes", so it needs the (f)
  decision first.
- Open from G4: the doctrine rule "no work on foot near the fire in very strong wind" (§15.3), and the Step 5 road-path
  check.
- Full test suite on `fix/g5-escape-rule`: 375 passed, 13 skipped, 3 xfailed, 0 failed.
- Branches, all local and stacked on `test/containment`: `fix/g1-line-rates` → `fix/g2-anchored-line` →
  `fix/g3-engine-indirect` → `fix/g4-crew-safety` → `fix/g5-escape-rule`.

## 18. Integration branch, option (f) (`integration/batch1-2026-11-10`, 2026-11-11)
Team decision (Charbel, Nov 10): option (f). The gate is a report metric, not pass/fail. The agent's job: catch fires
early, otherwise limit damage. The reward is unchanged, with no shaping for early action. D146–D152 accepted.
The branch is `fix/g5-escape-rule` + 4 commits, no rebase.

### 18.1 Fixes
- **No back-and-forth on foot (D154).** On bank_28 (nearest) the crews spent about 100 minutes walking back and forth,
  and 3 were caught. The causes, and what changed:
  - **Retreat flag.** It switched off as soon as the fire was no longer "soon", and "soon" includes the walk back, which
    shrinks as the crew walks back. Now a retreat to a safe truck ends at the truck. A crew called back to a threatened
    truck goes all the way.
  - **Routes.** The next black-only plan call threw away a normal route. Now a route is kept until a cell on it becomes
    unsafe by the rule it was planned with.
  - **Walk out to a line.** It went within the safety radius, so the crew turned back every ~6 min. Now the walk out
    keeps clear of the radius, and the "too late" test for LINE is the same test the retreat uses.
  - **Cut-off truck.** A crew that walked away from a cut-off truck was sent back to it by its next order. It now stays
    apart (D139 `left_truck`).
  - **Far crew.** A crew 1 km from its truck walked back along the fire's edge and was caught. The truck now drives
    towards a crew whose walk back is over 10 min.
  - **Result on bank_28 nearest:** 0 dithering minutes and 0 crews caught. Test: `tests/test_crew_dither.py` (slow). A
    dithering minute = two reversals in a row (A-B-A-B).
- **Strong-wind doctrine (D153).** Rule: at ≥ 9 m/s 🔴, no work on foot within 5 cells 🔴 of the flames. Crews stay with
  their transport; an engine keeps only its roadside wet line. A transport with no wet line to work pulls out to 6 cells.
  This follows standard doctrine (LACES, stand-down in extreme wind) 🔴.
- **Road-path check (Step 5, D155).** In the training sampler, an ignition is re-drawn if no road piece joins the
  station's road to within 1 km 🔴 of it. That happens to 8 % of draws, mostly on bank_13. The frozen sets are
  unchanged.

### 18.2 Crews caught on the 60 val scenarios (target < 2 per policy): **not met**

| Version | do-nothing | nearest | line_ahead |
|---|---|---|---|
| G5 | 0 | 5 | 7 |
| + D154 (dithering) | 0 | 6 | 7 |
| + D153 (strong wind, committed) | **0** | **6** | **6** |
| D153 at 6 m/s and 10 cells (diagnostic, not kept) | 0 | 4 | 7 |
| + walk back slowed by land cover (tried, reverted) | 0 | 8 | 6 |

**What is left (12 crews):**
- 6 are in wind ≥ 9 m/s on bentael_01 (scenarios 03 ×2, 23 ×2, 24, 39). Fires there spot and close the roads within
  minutes. Crews are caught while retreating on foot (4), or aboard when their truck is cut off (2).
- The other 6 are in 2.9–8.6 m/s (bentael_01 04 ×3, 36, chouf_01 03, 05). They are on a refill, on the hose, on an
  intercept, or retreating, when a nearby front speeds up.
- Even the much stricter rule does not get below 4. At this level each rule change moves which crews are caught more
  than how many.
- On the 4 demo fires, crews caught (G5 → now): nearest 7 → 1, line_ahead 2 → 1.

### 18.3 Diagnostics (report only, `--config`, nothing changed by default)

| Run (30 medium val fires) | line_ahead contained | nearest contained | escaped (line_ahead) | burned ha (line_ahead) |
|---|---|---|---|---|
| Integration (`experiments/20261111-0841_eval_val_gate`) | 17 % [3, 30] | 17 % [3, 30] | 23 % | 144.8 |
| No alarm or turnout delay, all leave at minute 0 (`…-0844_…dispatch_at_ignitiontrue_gate`) | 20 % [7, 37] | 17 % | 23 % | 140.7 |
| "6 helicopters" = 3 with a 1,400 L bucket, same litres per hour (`…-1006_…bucket_L1400_gate`) | 17 % [3, 30] | 13 % | 23 % | 143.3 |

The contract has 3 helicopter slots, so 6 helicopters would change the obs/action shape. The 2× bucket is the nearest
same-shape test.

Containment by fire size when the first unit starts work (line_ahead, all 60 val; 5-min resolution):

| Size at first work | < 1 ha | 1–5 ha | 5–20 ha | > 20 ha |
|---|---|---|---|---|
| Integration | 14 / 39 | 0 / 10 | 0 / 6 | 0 / 5 |
| Dispatch at ignition | 15 / 47 | 0 / 10 | 0 / 3 | 0 / 0 |

Fires under 1 ha at first work, by wind (line_ahead, integration):

| Wind | 0–4 m/s | 4–6 | 6–9 | ≥ 9 |
|---|---|---|---|---|
| contained | 8 / 8 | 4 / 7 | 1 / 8 | 1 / 16 |

**The bottleneck:**
- **Response time** is not it. Sending everyone at ignition (first work after a median of 5 min instead of 25) puts 8
  more fires in the < 1 ha bin, but holds only one more.
- **Water capacity** is not it either. Twice the helicopter water changes nothing.
- **What decides is the wind.** Every contained fire was under 1 ha when work started, so being early is needed. But it
  is not enough: under 1 ha, 12 of 15 fires are held below 6 m/s, and 2 of 24 at 6 m/s or more.
- 6 m/s is where engine crews go roadside-only and the ember zone starts. In stronger wind the ground crews may not
  attack directly, the hand lines are short (≤ 10 cells per episode, §17), and helicopter water alone does not hold the
  head.
- So the limit is **line capacity in wind**, under the safety doctrine. That matches §11 and §17. The commander's real
  lever is triage: send everything early to the light-wind fires, and limit damage on the windy ones.

### 18.4 Verification on the integration branch (`91b4b75`)

| Check | Result |
|---|---|
| Full suite (slow included) | 399 tests: 383 passed, 13 skipped (frozen Unreal core), 3 xfailed (L/B limit, D68), 0 failed |
| Physics acceptance (`test_spread_physics`, `test_fire_sanity`, `test_rothermel`, `test_realism`) | 83 passed, 3 xfailed: unchanged |
| Gate, 30 medium fires (do-nothing · nearest · line_ahead contained) | 0 % · 17 % · 17 % (G5: 0 · 13 · 13 %) |
| Crews caught per episode, medium 30 | 0.00 · 0.20 · 0.13 |
| Crews caught, 60 val | 0 · 6 · 6 (target < 2: not met) |
| Demo fires, nearest (burned ha · escape min · caught) | chouf_01 349.4 · no · 1 · akkar_01 817.0 · 149 · 0 · bank_28 578.4 · 290 · 0 · bentael_01 30.7 · no · 0 |
| Demo fires, line_ahead | chouf_01 322.7 · no · 0 · akkar_01 878.4 · 154 · 1 · bank_28 334.2 · 233 · 0 · bentael_01 38.8 · no · 0 |
| Speed, Numba on (30 val, 1 worker · 8 workers busy) | 13.2 / 12.3 · 63.1 / 67.1 decisions/s |
| Speed vs G5, both without Numba, 2 interleaved pairs (1 worker · 8 workers busy) | pair 1: G5 8.9 · 44.5, this branch 8.7 · 40.2; pair 2: G5 11.3 · 49.7, this branch 10.3 · 27.7 decisions/s. 1 worker: −2 % and −9 %, inside the 20 % limit. 8 workers: too noisy to read (this branch alone gave 62.9 at 19:02 and 27.7 at 19:09) |

Speed was measured on the i7-13650HX laptop, 2026-11-11, W 192. The laptop slowed during the day: G5 alone went from
11.2 to 8.9 decisions/s between runs, so only interleaved pairs count. The G5 worktree has no Numba, which is why both
are compared without it. The ≥ 30 decisions/s budget is not shown on this machine today, by either version.

**STOP.** Charbel pushes `integration/batch1-2026-11-10` and opens one PR into main. Step 6 starts after the merge.

## 19. Steps 6 and 7 (`feat/step6-7`, stacked on the merged integration branch, 2026-11-11)

PR #51 (integration) was merged by Antonios; D153–D156 accepted; crews caught (6 per 60 val) **accepted as a known
limitation** (team 2026-11-11), stated here and in §18. `feat/step6-7` starts at `75d8b06` (= main), no rebase.

### 19.1 Step 6: episode tools (D170–D173)

| Item | What | Check |
|---|---|---|
| Episode checker (D173) | `check_episode.py` replays the diffs: header orientation, metric keys, paths continuous, only legal cell changes, every new WET cell under a drop/spray that minute, FIREBREAK = firebreak events, extinguish → BURNED, ending vs replayed fire | 4 new tests; CI step "Sample episodes" (`--all --true-north`); all 10 committed episodes pass |
| Live = replay | `tests/test_live.py`: same seed, hour and policy → identical frames, ending and header (minus run id), also for a second session on the server's reused env | passes (synthetic map, ~15 s) |
| Demo episodes true north (D171) | rot90 / mirror drawn then dropped (every other draw the same); demo + live use it, training does not | 8 demo + 2 direction runs re-recorded, ids `…k0`; old rotated files removed (git history keeps them); links updated in CI, site, web scripts / test |
| `obs_mode` full \| drone (D170) | replaces `partial_observability`; same obs shape; default full = no change | `test_obs_mode_switch` |
| `metrics.flame_length_max_m` (D172) | in every frame, v2 amendment (key list in `scripts/check_episode.py`), no version bump | checker requires it |
| `hour` in `POST /api/live` | + `true_north` (default true); hour outside [0, 24) → 400 | `test_live_hour_parameter` |

Full suite after Step 6: **407 tests: 391 passed, 13 skipped (frozen Unreal core), 3 xfailed (L/B, D68), 0 failed.**

Demo fires, true north (nearest flames · do-nothing): Chouf 330 · 352 ha (6 h); Akkar 804 · 927 ha (both escape, 160 ·
163 min); bank_28 303 · 311 ha (both escape, 223 · 221 min); Bentael 34 · 50 ha (6 h). Crews caught (nearest): 1 · 1 · 0 · 0.
The fires differ from the rotated recordings because the real wind now meets the real terrain. Still to do (viewer, B):
show the flame length; the site's hero video was cut from the old rotated Chouf run.

### 19.2 Step 7: does PPO learn? (`experiments/20261111-2133_ppo_learnability`)

**Setup.** MaskablePPO, the smoke test's network and settings (lr 3e-4, n_steps 256 × 8 workers, batch 512, 4 epochs,
ent 0.01, clip 0.2), seed 0, training tiles only, Numba on (`uv sync --extra rl --extra gis --extra speed`), RTX 4050.
**Reward unchanged.** 30 min wall time: **50,816 decisions, 1,255 episodes, 28.2 decisions/s, 0 masked actions.**
Val: the 60 frozen scenarios, PPO deterministic; baselines on the same specs and seeds. Script: `scripts/ppo_learnability.py` (commit `4bd89e9`, tag `backup/step6-7-2026-11-14`; not carried into the cleanup merge because the training code it builds on was removed, D168).

**Curves** (`curves.png`, `curves.csv`):

| Decisions | Episode reward (mean of last 100) | Entropy | Value loss | Explained variance | Approx KL |
|---|---|---|---|---|---|
| 8 k | −12.6 | 64.1 | 22.6 | 0.63 | 0.055 |
| 20 k | −10.8 | 64.4 | 6.1 | 0.80 | 0.101 |
| 33 k | −11.9 | 63.9 | 10.0 | 0.79 | 0.070 |
| 49 k | −10.4 | 63.6 | 8.2 | 0.87 | 0.043 |

The reward curve moves between −9 and −16 with no trend. Entropy barely falls (64.1 → 63.6: the policy is still close to
random over 26 action dimensions). The critic does learn (explained variance 0 → 0.87): it can tell a bad fire from an
easy one. Approx KL 0.04–0.2 and clip fraction 0.2–0.4 are high: the updates are large and noisy.

**Validation, 60 scenarios** (mean, 95 % CI; return in reward units):

| Wind | Policy | Return | Value lost | Burned ha | Contained | Escaped | Out | Crews caught | Flight min |
|---|---|---|---|---|---|---|---|---|---|
| all (60) | PPO | −6.70 [−9.18, −4.61] | 2,758 | 148.1 | 6.7 % | 38 % | 0 % | 0.017 | 25 |
| | do-nothing | −6.62 [−9.10, −4.59] | 2,785 | 146.5 | 6.7 % | 38 % | 0 % | 0 | 0 |
| | nearest | −6.97 [−9.62, −4.69] | 2,515 | 129.9 | 23 % | 38 % | 13 % | 0.10 | 186 |
| | line_ahead | −6.87 [−9.46, −4.65] | 2,589 | 129.7 | 23 % | 37 % | 13 % | 0.10 | 183 |
| < 6 m/s (18) | PPO | −0.59 | 567 | 51.8 | 22 % | 0 % | 0 % | 0 | 23 |
| | do-nothing | −0.57 | 567 | 51.9 | 22 % | 0 % | 0 % | 0 | 0 |
| | nearest | −0.73 | 229 | 27.0 | 67 % | 0 % | 44 % | 0.11 | 165 |
| | line_ahead | −0.73 | 249 | 28.6 | 67 % | 0 % | 44 % | 0.11 | 151 |
| ≥ 6 m/s (42) | PPO | −9.32 | 3,696 | 189.3 | 0 % | 55 % | 0 % | 0.024 | 26 |
| | do-nothing | −9.21 | 3,735 | 187.1 | 0 % | 55 % | 0 % | 0 | 0 |
| | nearest | −9.64 | 3,494 | 173.9 | 4.8 % | 55 % | 0 % | 0.095 | 195 |
| | line_ahead | −9.50 | 3,591 | 173.0 | 4.8 % | 52 % | 0 % | 0.095 | 198 |

Paired PPO − baseline return (all 60): vs do-nothing −0.08 [−0.28, 0.07], vs nearest +0.27 [−0.18, 0.81], vs line_ahead +0.17
[−0.43, 0.81]: no difference is clear of zero.

**Wind of the training scenarios** (1,000 draws of the training sampler, `wind.csv`) matches val: train < 6 m/s 29 %,
≥ 6 m/s 71 %, ≥ 9 m/s 42 % (mean 7.8, median 8.3); val 30 % · 70 % · 47 % (mean 7.9, median 9.0). Bins 2–4 / 4–6 / 6–8 /
8–10 / 10–12 m/s: train 15 / 14 / 16 / 28 / 27 %, val 17 / 13 / 13 / 28 / 28 %.

**Does it learn? No, not in 30 minutes.** PPO ended up as a near do-nothing policy (25 flight min and 0.9 m³ water per
fire, against 186 min and 29 m³ for nearest). Same outcomes as do-nothing in both wind groups.

Why, in plain words:
1. **Too few samples.** 50 k decisions is 2.5 % of the 2 M the plan assumed; at 28 decisions/s, 2 M takes ~20 h.
2. **Under this reward, doing nothing scores best of the four.** The return splits into its terms (per fire, reward
   units): in light wind nearest saves 0.34 of value and earns 0.22 fire-out bonus, but pays 0.17 flight and **0.56 for
   crews caught** (2 crews in 18 fires × 5). Net −0.16 against do-nothing, although it holds 67 % of the fires instead of
   22 %. In strong wind the 10-point escape term is the same for every policy (55 %), so the differences are again
   flight and crews. A learner that cannot yet attack well is pushed towards idling, and that is what it found.
   The crews-caught limitation (§18) is therefore not only a safety number: it decides the ranking. **Reward not
   changed (rule).** For the team: either fewer caught crews (sim side) or a decision on the reward weights.
3. **Signal small against noise.** Policies differ by ~0.3 per fire; one escape costs 10. Large KL / clip fraction show
   noisy updates (a smaller learning rate or `target_kl` is a training setting, not a reward change).

### 19.3 Determinism and speed

| Check | Result |
|---|---|
| Same seed, two trainings of 2,048 decisions (4 workers) | identical weights on CPU and on CUDA (max difference 0.0) (`experiments/20261111-2211_ppo_determinism`) |
| Same model, same 3 val specs, played twice | identical rows |
| Live = replay, recorder | identical frames (§19.1) |
| PPO training, 1 worker · 8 workers (4 min each, incl. learning) | **9.5 · 28.6 decisions/s** (`…ppo_smoke_step7_w1`, `…_w8`); GPU busy 22 · 14 % |
| Env only (`benchmark.py`, 30 val) | fire 1,670 steps/s; full env 12.6 decisions/s per process; 8 workers 64.8 busy / 40.1 slowest |

Budget (CLAUDE.md, W 192): full env ≥ 30, PPO ≥ 75 decisions/s. **Not met on this laptop today:** 12.6 and 28.6. The env
is the limit (the GPU is idle most of the time). Measured on the i7-13650HX laptop, 2026-11-11 evening, AC.

**STOP.** Charbel pushes `feat/step6-7`.

## 20. Cleanup merge (`integration/cleanup-merge`, 2026-11-14)

`origin/main` moved on with Antonios' cleanup (#52–#55: Unreal removed D157, change-resistant architecture D158–D167,
training code removed D168, architecture lock D169). `feat/step6-7` was merged INTO it (merge commit `96a84e3`, parents
`7949528` + `4bd89e9`; no rebase, no cherry-pick). Safety tag: `backup/step6-7-2026-11-14` = `4bd89e9`. No behaviour change.

**Decision numbers.** Main already uses D157–D169, so Step 6's D157–D160 are now **D170 (`obs_mode`), D171 (true north + live
hour), D172 (flame length in frames), D173 (episode replay checks)**, changed only on lines Step 6 added.

### 20.1 Conflicts and how they were resolved

| File | Conflict | Resolution |
|---|---|---|
| `src/env/wildfire_env.py` | imports; Step 6's `_record_frame` / `_unit_entry` / `_episode_header` vs main's move of recording to CHRONICLE (D162) | main's structure; the flame-length metric moved to `recorder._record` via a private `_flame_length_max_m(env)` (same formula as the env's `_front_peak`) |
| `src/server/live.py` | route docstring | main's text (CHRONICLE `map_file`) + Step 6's `hour` / `true_north` |
| `scripts/make_sample_episode.py` | imports; episode loop | main's `get_policy` registry + Step 6's `play()`; `POLICIES[...]` → `get_policy(...)` |
| `START_HERE.md`, `docs/BACKLOG.md` | status rows | Step 6–7 rows (renumbered); backlog notes the dropped harness |
| `docs/how-ci-works.md` | `ci.yml` row | main's rows (no Unreal compile, `architecture.yml`) + the "Sample episodes" step |
| `docs/how-env-works.md` | frame metrics | Step 6 text with main's `unit_entry(env, unit)` |
| `docs/knowledge/implementation-decisions.md`, `docs/log/WORKLOG.md` | both added rows | both kept (main's D157–D169, then D170–D173) |

**Not textual conflicts, but the D169 architecture lock** refused 6 Step 6 public names / signatures. Fitted behind the
existing interfaces, same behaviour: `obs_mode` check → private `WildfireEnv._drone_view`; true north → `variation.true_north`
on a copy of the config (signatures of `sample_scenario` / `vary` unchanged; YAML untouched, so `config_hash` unchanged);
`live.reset_options` → private `_reset_options`, the demo script builds the same options (`demo_options`), the live = replay
test proves they agree; `EPISODE_METRIC_KEYS` → `scripts/check_episode.py` (not `src/contract.py`).
**Dropped:** `scripts/ppo_learnability.py` (Step 7 harness): it builds on `ppo_smoke.py` and `src/agents/features.py`,
removed on purpose by D168. Kept in `4bd89e9`; its results stay in §19.

### 20.2 Nothing lost

| Check | Result |
|---|---|
| Full suite (slow included) | 442 tests: **439 passed, 0 failed, 3 xfailed** (L/B, D68) |
| Physics acceptance | spread 46 + 3 xfail · sanity 12 · Rothermel 10 · realism 15: unchanged |
| Episode checker, 10 committed demo episodes (`--all --true-north`) | all pass |
| `check_contract_sync.py` · `check_architecture.py` · `check_component_docs.py` · ruff | OK · OK (lock) · OK · OK |
| Fire hash: do-nothing on val 00–05, nearest on the 4 demo fires (merge vs backup tag) | **10 / 10 identical**, fire states and whole frames (units, paths, events, metrics, ending) |
| Gate, medium 30 (do-nothing · nearest · line_ahead) | contained 0 · 17 · 17 %, crews 0.00 · 0.20 · 0.13 per episode = §18.4 (`experiments/20261114-1144_eval_val_gate`) |
| 60 val × 3 policies vs Step 7 baselines (`20261111-2204_eval_val_step7_baselines`) | **180 / 180 rows identical** (19 columns); crews caught 0 · 6 · 6 |
| Configs vs backup tag | identical except main's removal of the unread `scenario.tiles_split` (D167) and a comment's decision number |
| Viewer: `npm ci`, build, demo replay (headless Chrome) | build OK; replay 0 console errors |
| Viewer live mode | production build (`vite preview`): streams, 0 console errors. Dev server: "stopped sending frames" with **both** the merge and the backup tag (same `web/src`): React StrictMode posts `/api/live` twice and the stream never opens. Existing viewer issue, not from the merge (backlog, B) |

**STOP.** Charbel pushes `integration/cleanup-merge` and opens the PR.
