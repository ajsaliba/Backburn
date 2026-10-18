# SIM-V2 progress report: Phase 0, decision D59, Phase 1 (2026-10-18)

**For:** the claude.ai review chat (no repo access) · **From:** Claude Code with Charbel · **Repo:** `ajsaliba/Wildfire-Multi-Agent`
**State:** local branches, **not pushed**. `chore/simv2-phase0` (Phase 0 + D59 docs, off `main` @ `806e4b3`) → `feat/simv2-phase1`
(on top). Machine for every number: i7-13650HX / RTX 4050 laptop. Brief: `docs/audit/SIMV2_BRIEF.md`.

## 1. One-paragraph summary
Phase 0 found no bug: the "wrong-way" fire was the slope beating a light wind (verdict (a)). The team then decided (D59) that
**Python is the only simulator** and the Unreal C++ core is frozen at sim-v1. Phase 1 (Python only) added **16 spread
directions** (S2), a **wind random walk** (S9) and the **per-fuel smoulder-cap mechanism** (S10). Every compass direction now
spreads at ≥ 95 % of its Rothermel rate (was 59 %), and fire shapes match Anderson up to L/B ≈ 3. Very elongated fires
(L/B > 4) are still too narrow, which is a grid limit. **The 10-worker training throughput fell to 213 decisions/s, below the 300
budget.** Fire-only and single-env budgets still pass. Three open questions need the team before Phase 2.

## 2. Phase 0 (recap): "the fire went right of the wind arrow"
chouf_01 · seed 3 · do-nothing:
- **Conditions:** wind 2.94 m/s blowing to 333.5°; ignition on a 23° slope rising to 29°.
- **Rothermel:** at the ignition (7 × 7 cells) φw = 2.5 and φs = 4.8, so the vector sum points to **11°**.
- **Measured lean:** **13–18°** at 30/60/360 min.
- **Same run elsewhere:** the Python re-run and the C++ core gave identical fires (0 cells differ).
- **Viewer:** the arrow and the on-screen direction are correct (browser test 88.8° / 39.0° vs 90° / 45°).
- **"Forward only" look:** a grass strip (10–30 m/min) inside timber (0.2–0.4 m/min sideways).
- **Not checked by a run:** `unreal/Wildfire` (no Unreal Engine on this laptop); code review only.

Details: `docs/audit/simv2/phase0.md` + figure.

## 3. Decision D59 (team, both students)
Python does all physics, training, testing and evaluation. Unreal and its C++ are for demo and visualization only:
- **Replay:** Unreal replays Python episode files (format v2).
- **Live demo:** Python runs the env + model and streams frames over the existing TCP bridge.
- **C++ core:** `WildfireCore` is frozen at sim-v1, with no more ports.

What changed for it:
- **Tests and CI:** `tests/test_ue_core.py` is skipped. CI keeps only a compile check of the C++ core.
- **Skills:** `/parity-port` is marked legacy, and every other skill and agent that asked for a C++ port was updated.
- **Docs:** brief rule 1, S1, Phases 1/4/4b/7, ARCHITECTURE, USER_GUIDE, README, CLAUDE.md and the `how-*` docs.
- **Moves:** the docs map files went from `docs/audit/` to `docs/`.

## 4. Phase 1: what was built
| Item | What | Why |
|---|---|---|
| **S2** 16 directions | 8 grid + 8 knight neighbours (2 cells along one axis, 1 along the other; 26.6°/63.4°, 67.1 m). A knight move needs fuel in **both cells it passes between**, so it never jumps a 1-cell firebreak, road, river or wet strip (tested). The threat map (Dijkstra) uses the same 16 edges. | With 8 directions a fire must zig-zag towards 26.6° off its head |
| **S9** wind walk | Ornstein–Uhlenbeck around the sampled (mean) wind, exact AR(1) step every 15 min, correlation time 60 min, long-run std 15° and 15 %. It has its own seeded generator, so the same seed gives the same wind and no other draw moves. The 1-h forecast is the *expected* wind: mean + offset·e^(−60/τ) + noise. | Real wind wanders; the agent should plan with a forecast that is honest about it |
| **S10** smoulder cap | `max_edge_burn_min` is now **per fuel**, but every fuel stays **360 min** (see §6) | The brief's goal was no hours-long "burning" rings around villages |
| Speed | NumPy rewrites: only (direction, target) pairs with a burning source, flat indices, cached max ROS, threat-map weights per direction on array slices | S2 first dropped fire-only to 540 steps/s |

**Proof the speed work changed no behaviour:** with `neighbours: 8` and the old caps, the new code reproduces sim-v1 **bit for
bit** (a benchmark fire and 3 full nearest-flames episodes).

## 5. Before → after (`scripts/diag_fire_direction.py`, `scripts/benchmark.py`)
| Measure | Before (sim-v1, 8 dir.) | After (16 dir. + walk) | Target |
|---|---|---|---|
| Slowest compass direction / ellipse rate (6 cases) | **0.59** (26.6° off the head) | **0.95** (all 16 rays ≥ 0.95) | ≥ 0.80 ✅ |
| L/B measured / Anderson: FM1 2 / 5 / 10 m/s | 1.03 / 1.21 / **2.85** | 1.03 / 1.02 / **1.71** | ±25 % (10 m/s ❌) |
| L/B measured / Anderson: FM4 2 / 5 / 10 m/s | 1.02 / **2.02** / **2.63** | 1.02 / **1.28** / **2.63** | ±25 % (5, 10 m/s ❌) |
| Phase 0 lean at 60 min (expected 10.8°; wind walk off) | 18.1° | 20.9° | ±15° ✅ |
| Phase 0 empty compass sectors (of 16) at 60 / 180 / 360 min | 7 / 1 / 0 | 7 / 0 / 0 | 0 at 360 ✅ |
| Window-edge reach, validation, do-nothing, 6 h | 43 % (26/60) | **48 %** (29/60) | Phase 2: ≤ 20 % |
| Fire only, 128 × 128 (steps/s) | 1,032 | 1,077–1,084 | ≥ 1,000 ✅ |
| Full env, 1 process (decisions/s) | 78.7 | 53.9–61.1 | ≥ 50 ✅ (thin) |
| 10 workers aggregate (decisions/s) | 393.7 | **213** (two runs) | ≥ 300 ❌ |
| No-wind fire area / circle | 0.900 (octagon) | 0.94 at R = 14 cells (→ 0.972, the 16-gon) | grid polygon ±5 % ✅ |

**Why L/B > 4 can't be fixed by 16 directions:** a fire with L/B 8 is widest only about 7° off its head as seen from the
ignition, and the closest grid direction is 26.6°. The three failing cases are `xfail(strict)` tests: they document the limit
without loosening the tolerance.

**Where the time goes now** (one env, per decision ≈ 15.8 ms):

| Part | Time per decision |
|---|---|
| Crews | 4.7 ms (unchanged) |
| Fire | 3.4 ms |
| Threat map (bigger fires) | 3.0 ms |
| ROS rebuilds from the wind walk | 2.5 ms (7.4 ms each, every 15 min) |

With 10 processes, the 16-direction arrays also double memory traffic.

## 6. What went wrong and was caught
1. **My S2 code slowed knight-bearing fires to 41–52 % of their speed.** The fire box was 1 cell larger than the fire, but knight
   targets can be 2 cells out. A new test with the wind along a knight bearing caught it. Fixed: margin 2, now 0.99–1.00.
2. **Short smoulder caps break normal spread.** A cell's waiting time is set by the *next* cell's speed (the front is crossing
   into it).
   - Grass 90 min stopped fires at grass→forest edges in calm weather (planar test).
   - Grass 180 min still blocked forest entry when backing into it or burning downhill (physics reviewer: 4–130 of 144 edge
     cells never lit).
   - Shrub and forest backing fronts need up to 385 and 424 min per cell.

   So every fuel stays at 360 for now.
3. **The thicker burning band is the price of real 16-direction spread.** The reviewer suggested keeping a source alive for
   knight pushes only while the in-between cells are unburned. That thinned the band back to sim-v1, but turned the no-wind
   16-gon back into an octagon (area 0.90), so it was reverted.
   - Cost: about 60 % more BURNING cells behind the front.
   - Those cells are past their flaming time: they throw no embers and the viewer draws them as embers.
4. **Two old tests needed honest updates, not looser tolerances:**
   - The no-wind area is now compared with the 16-gon (0.972), not the octagon.
   - The slow-front test measures the straight front, because a capped knight front can freeze the old "max over directions"
     metric while the real front keeps moving.

## 7. Tests
Full suite: **163 passed · 3 xfail (L/B > 4) · 13 skipped (C++ parity, D59) · 0 failed**. `ruff check` is clean and the contract
is unchanged (v1).

New tests:
- every direction ≥ 0.8 of its ellipse rate (6 cases);
- Anderson L/B ±25 % (6 cases, 3 xfail);
- knight-bearing head ±5 %;
- knight vs a 1-cell firebreak and a road;
- wind + slope at an off-grid angle (34.8° and 79.9°) ±15°;
- the Phase 0 real-terrain regression;
- per-fuel cap timing;
- wind walk: determinism, mean and σ, update timing, forecast, walk off.

The physics reviewer independently checked:
- **Barriers:** firebreak rows, wet rows and diagonal staircase lines all held at 10 m/s.
- **Walk statistics:** 200k steps, mean ≈ 0, σ 14.94° / 0.150, lag-1 correlation 0.777 vs 0.779 expected.

## 8. Decisions logged (`PROJECT.md` §16)
- D59 ✅ team: Python only.
- D60–D64 🟡 proposed: the 16-direction rule, S10 as a mechanism only, the wind-walk numbers, the NumPy rewrites, the
  acceptance tests.
- One 🟡 open row with three questions (§9).
- `sim_version` stays 1 until the Phase 6 freeze; results are told apart by `config_hash`.

## 9. Open questions for the team (needed before Phase 2)
1. **Villages ringed by smouldering cells for up to 6 h.** Proposal: key the cap on the *target* cell's fuel (e.g. a front may
   wait at most N min to light a village), not on the source's. It removes the rings without stopping natural backing fires.
2. **L/B > 4 too narrow (1.3–2.6×).** Options:
   - accept it and state it as a limitation;
   - add more directions (costly);
   - a lattice correction of the off-axis ROS.
3. **Throughput 213 < 300 decisions/s.** Options:
   - update the wind walk every 30 min;
   - a float32 ROS field;
   - the threat map every other decision;
   - Numba for the spread step (CLAUDE.md allows it once a benchmark misses).

   It matters because Phase 2 may enlarge the window (192 × 192 is about 2.25× more cells).

## 10. Next
- **After the team answers §9:** Phase 2 (window size chosen by edge reach, now 48 % at 128 cells; target ≤ 20 %).
- **Not pushed:** Charbel pushes the branches and opens the PRs.
- **Evidence:** `experiments/20261018-1912_diag_fire_direction_before`, `experiments/20261018-1948_diag_fire_direction_after`.
