# Batch 1 report (simulator fixes), progress 2026-11-08

**Plan:** `docs/audit/simv3/BATCH1_SIM_FIX.md`. **Base:** `main` `92bf81f`. **Machine:** i7-13650HX laptop, AC.
This file sits in `docs/audit/simv3/` (the batch file says `docs/audit/`); the phase folder keeps the plan and its report
together.
**Status: stopped after Step 1 + a work-in-progress Step 2, for a team decision.** Nothing is pushed: Step 0's push was
refused by the permission system.

## 1. Steps

| Step | State | Branch · commit | Tests |
|---|---|---|---|
| 0 Push docs branch, D134 ✅ | **partly**: D134 set ✅ team, Batch 1/2 plans committed (Batch 2 + IR layer + `extinguish` note); **push blocked** by the permission system | `docs/realism-plan-2026-11-08` · `0e9b3a4`, `5215a66` (local) | – |
| 1 Water control | **done** | `fix/water-control` · `189c2fd`, `45070ee` | `test_water_on_burning_cell_puts_it_out_for_good`, `test_embers_do_not_light_burned_or_wet_cells`, `test_wet_cells_do_not_ignite_while_fully_wet_then_can`, `test_wet_ring_delays…[0.0, 1/3]`, `test_source_next_to_long_wet_strip_burns_out_d1_revised`, `test_accel` (Numba = NumPy) |
| 2 Hose reach + crew realism | **partly, NOT READY**: built and measured; it lowers effectiveness (§4) | `fix/hose-reach` · `44775ff` (WIP, do not merge) | `test_hose_attack_sprays_only_next_to_the_crew_on_foot` passes; 2 older tests fail on that branch |
| 3 `line_ahead` baseline | not started | – | – |
| 4 Control tests | not started (Step 1 covers 4.1 put-out holds and 4.2 no reignition on 4 fires × 2 policies, not yet as acceptance rows) | – | – |
| 5 Station-in-fire + scenario sanity | not started | – | – |
| 6 Episode checker / live = replay | not started. Finding: the header already has tile id, `k_rot90`/`flip`, window, `cell_m` and `frame_min` (= sim-minutes per frame), so no format change is needed for those | – | – |
| 7 PPO smoke (30 min OK'd), determinism, speed | not started (speed of Step 1 measured, §6) | – | – |

## 2. Step 1: water now controls the fire (D135, ✅ accepted in Charbel's review 2026-11-08)
- **Put out = final:** a BURNING cell that gets its `extinguish_L` of effective water becomes BURNED for good. It's
  marked in `FireGrid.extinguished`, and the env writes an `extinguish` event `{x, y, cell, unit}` (contract v2
  amendment, `EVENT_TYPES` + `extinguish`, format version stays 2, Charbel's choice). The old put-out → WET → fuel-again
  path is gone.
  - **Viewer implication:** the frozen viewer ignores the new event, so it still draws put-out cells like burned-out
    ones. This is logged in `BATCH2_VIEWER.md`.
- **Pre-wetting:** `fire.wet.duration_min` 30 → **90** 🔴 (sensitivity 45 / 135), and `fire.wet.fade_fraction` **1/3** 🔴.
  No spread enters a fully wet cell; over the last third of the wet time the spread rate into it fades in from 0. The
  same maths runs in NumPy and the Numba kernel (parity tests pass).
- **Embers** never light BURNED or WET cells (already true; now tested).
- **D1 revised** (Charbel 2026-11-08, your question: "wouldn't the burning cell burn out?"): a burning cell next to a WET
  cell smoulders only while it could still reach that cell (wet time left + d/ROS) within flaming + `max_front_wait_min`
  (120 min). That's the existing target-fuel smoulder rule, so no new number. Before, it smouldered up to 360 min and
  always re-lit the cell.

**Water numbers** (the 4 demo fires, `nearest` baseline; do-nothing is identical before and after, which is the sanity
check):

| Fire | Burned before → Step 1 + D1 | Pre-wetted cells that burned later | Put-out cells that reignited | Escaped |
|---|---|---|---|---|
| chouf_01 | 310 → **167 ha** | 111 / 133 (83 %) → 49 / 247 (**20 %**) | 65 / 70 (93 %) → **0 / 76** | no / no |
| akkar_01 (10.7 m/s) | 417 → **186 ha** | 52 / 83 (63 %) → 11 / 131 (8 %) | 2 / 2 → **0 / 6** | yes at 142 → yes at 198 min |
| bank_28 | 721 → 639 ha | 61 / 65 (94 %) → 90 / 112 (80 %) | 17 / 17 → **0 / 53** | yes at 331 → yes at 331 min |
| bentael_01 | 34 → **22 ha** | 78 / 125 (62 %) → 56 / 155 (36 %) | 31 / 35 (89 %) → **0 / 44** | no / no |

No crew is caught in any of these runs.

## 3. Physics acceptance, before / after (`test_rothermel`, `test_spread_physics`, `test_fire_sanity`, `test_realism`)

| | Before (`main`) | After (`fix/water-control`) |
|---|---|---|
| Result | 80 passed · 3 xfailed | **83 passed · 3 xfailed** (3 new tests) |
| Changed on purpose | – | Put-out test: BURNED + `extinguished` (was WET). Wet-cell test: no ignition while fully wet (was: none for k min). Wet-ring timing: k + d/ROS − F/2 with the fade (formula in the test), wet time pinned to 30 min. Smoulder-cap test runs with the smoulder rule off. New: embers, D1 revised |
| Unchanged | spread speeds, shape, directions, crown, caps, firebreak, NONFUEL, determinism | same |

The 3 xfails are the known L/B > 4 limit of the 16-direction grid.

## 4. Step 2: why it isn't ready (honest)
The batch rule ("hose reach 1 cell from the crew's own cell; the crew stands on a passable, non-burning cell next to the
target") was built as a hose attack on foot:
- the truck parks within `hose_lay_m` (150 m 🔴); the crew walks the hose out and sprays from a nozzle cell next to the
  target (`nozzle_reach_cells` 1 🔴);
- with roadside work only at ≥ 6 m/s wind (`foot_attack_max_wind_mps` 🔴).

**Measured, the effectiveness is lost:**

| | Step 1 + D1 (truck-side hose, 90 m) | Step 2 WIP (crew on foot, 30 m) |
|---|---|---|
| Chouf engine sprays / cells put out by engines | 493 / 76 | 104 / 22 |
| Burned area, nearest (chouf / akkar / bentael) | 167 / 186 / 22 ha | 338 / 546–688 / 41 ha |
| Crews caught | 0 | 0–2 per fire, depending on the version |

**What was found and fixed along the way:** these are real bugs and gaps. They're on the WIP branch and also matter for
LINE crews:
1. **Crew "jump":** a crew boarded, the truck drove 274 m and the crew got off in the same minute. The record showed a
   274 m walk. Now a crew gets off the next minute at the earliest.
2. **The 60 m arrival map is too coarse for people on foot:** crews were caught 1–3 cells from the front while the map
   said "> 10 min". A **local arrival estimate from the fire physics** replaces it for crews: the directional ROS from the
   nearest burning cell, plus the accumulated front progress.
3. **Walking along the flames:** routes passed through unburned cells next to the fire, and "walk as close as you can"
   led crews to the edge. Now hose crews walk only through the black or away from the fire.
4. **Trucks stuck on a road cut by fire:** the escape point ignored whether the road there was still open. It's now
   chosen by drive time with burning cells closed; if no road is open, the crew shelters in the black.
5. **While the crew is on the hose, nobody watched the truck.** It now regroups early, by a safe route.

**Why it still loses:** walking time, safety exits and target hopping eat the spraying time (4–10× fewer sprays). A
truck-side hose of 90 m (Step 1) is the abstraction of a short hose lay with no walking time, and it's what the numbers
favour. **Decision needed** (§7).

## 5. New 🔴 numbers (config paths)
- `fire.wet.duration_min` 90 (was 30) · `fire.wet.fade_fraction` 0.333: Step 1, on `fix/water-control`.
- On the WIP branch only: `units.crew.nozzle_reach_cells` 1, `units.crew.hose_lay_m` 150,
  `units.crew.foot_attack_max_wind_mps` 6.0, `units.crew.direct_attack_candidates` 12, and `LOCAL_ARRIVAL_MARGIN` 40
  cells in `src/units/base.py`. That last one is a cost bound, not physics, and should move to a config if kept.

## 6. Tests, speed
- Full suite on `fix/water-control` (`45070ee`): **321 passed · 13 skipped · 3 xfailed · 0 failed** (was 318 on `main`).
- Speed (`benchmark.py --workers 1 --window 192`, back to back, same laptop, 2026-11-08):

  | | `main` | `fix/water-control` | Change |
  |---|---|---|---|
  | Fire only | 1,630 steps/s | 1,413 steps/s | −13 % (the per-step wet fade) |
  | Full env | 22.8 dec/s | 22.1 dec/s | −3 % |

  Both are within the −20 % rule.
- ⚠️ **`main` itself is at 22.8 dec/s, against 38.8 on 2026-11-03, so it's below the ≥ 30 budget.** That isn't Batch 1.
  It's either PR #46 (episode format v2 recorder, fire tracker) or the laptop's power state; I haven't checked which. It
  needs a look before training.

## 7. Still unrealistic / open (honest)
- **Step 2 decision** (pick one):
  - (a) keep the truck-side hose (Step 1, reach 3 cells) and make it honest in the record: the crew's position at the
    nozzle and a hose line, so the viewer stops drawing a 90–127 m jet from the truck;
  - (b) continue the on-foot model (more tuning of walking/safety, ~1 more day, risk);
  - (c) on-foot model for pre-wetting only, truck-side hose for direct attack.

  My recommendation is (a) now, and (b) after the freeze if time allows.
- Pre-wetting still only delays on fast fires (bank_28: 80 % of pre-wetted cells burn later), because the fire arrives
  after the cells have dried. **Lines (Step 3, `line_ahead`) are the containment tactic**; they're not built yet.
- bank_28 and akkar_01 still escape with the nearest baseline, which never cuts line.
- The `extinguish` event isn't drawn by the viewer yet (Batch 2).
- Steps 3–7 are not started.
