# REALISM BRIEF: check the environment before training (2026-10-15)

**From:** Charbel + claude.ai review chat · **Branch:** `work` · **Goal:** make sure the environment is realistic **and learnable**
before anyone trains on it. Charbel's concerns: the fire may spread against the wind or too fast; some areas don't burn; unit movement,
speed and scale may be unrealistic; 2 crews may be too few; the task may be impossible.

**Order:** Part A measures and changes nothing. Part B is a **proposed** batch of changes (`sim-v2`): apply it only after Charbel approves
Part A's numbers. Part C is the viewer, which continues in parallel. The scope rule (no learning algorithms) still applies.

> Status (2026-10-16): Part A done → `docs/audit/2026-10-16-realism.md`. Part C partly done (see `docs/log/STATUS.md`).
> Part B **not started — waiting for Charbel's OK**.

## Part A: Diagnostics (no physics changes; write `docs/audit/2026-10-16-realism.md`)
**A1. Fire direction, end to end (do this first; it blocks everything).**
- Run VIEWER_BRIEF V8 now:
  - (a) flat synthetic map, 10 m/s wind **from W** → the fire must stretch **east** in the episode data **and** in a screenshot;
  - (b) no wind, one slope → the fire runs upslope.
  Check one "wind from" convention through the sampler → physics → recorder → HUD → 3D.
- On the 60 validation scenarios (do-nothing):
  - Measure the angle between the ignition → burned-centroid vector and the **downwind** direction at 1 h and 3 h.
  - Group the angles by wind speed and by the wind-vs-slope factor (φw vs φs at the ignition).
  - Expected: when φw > φs, most fires lean downwind (±60°); when φs > φw (light wind, steep slope), they lean upslope.
  - List every case that breaks this and explain it.
- **A sign or convention bug here = stop and report** (it would invalidate `sim-v1`).

**A2. Unburned islands.** For `bank_28` seed 7 at T+2:30, list why cells inside the perimeter are unburned or still burning:
fuel type (slow FM8 villages), wet, non-fuel, or not reached yet. Produce one map image with the reason per cell.

**A3. Difficulty profile** (validation set; do-nothing and nearest-flames):
- burned ha at 1 / 3 / 6 h (median, p90);
- % of fires put out;
- % of fires reaching the **128×128 window edge**, and when;
- time to the first helicopter drop and the first crew arrival;
- the same numbers split by moisture class and wind bin.

The question to answer: in what share of scenarios do decisions still matter?

**A4. Units audit:** one table per unit:
- speed in the config vs a real reference;
- where it can move (what exactly counts as "drivable" for trucks; slope and land-cover limits);
- path type, take-off/landing and dip/hover times;
- hose reach, refill points and distances;
- status names.

Known suspect: **Helicopter 1 shows "Refilling" while landed at the helibase with a full bucket**. Is it refuelling? REFILL (water) and REFUEL (fuel)
must be different statuses everywhere: env `info`, recorder, HUD, labels.

**A5. Scale audit:** the drawn size vs the real size of tree crowns, houses, helicopter, truck, H-pad, reservoir and drop footprint, with every
current multiplier (trees ×1.7, units ×1.6, minimum pixel sizes).

## Part B: Proposed `sim-v2` batch (wait for Charbel's OK after Part A)
| # | Change | Why |
|---|---|---|
| B1 | **Fleet slots, contract v2:** max 3 helicopters · 4 crews · 2 drones (drones stay masked). Sample the fleet per episode (1–3 heli, 2–4 crews). Update obs `vec`, nvec, masks, baselines, `contract.ts`; `CONTRACT_VERSION = 2`. | 2 crews is few for Lebanese Civil Defense responses near villages. Variable fleet was already planned (Phase 2); doing it **before** training avoids retraining later. |
| B2 | **Calibrate scenario difficulty** (moisture and wind distributions, not physics). Target: baseline 5 (protect assets) puts out ~30–50 % of validation fires, with an easy/medium/hard mix. Keep a hard tail (very dry + strong hot dry wind days, like Oct 2019). | If almost nothing can be contained, every policy just watches things burn, and the RL result says little. |
| B3 | **Wind variability:** keep the per-episode base wind, add a slow seeded random walk (about ±20° and ±20 % over 30 min, 🔴) plus the existing shifts. | Real wind isn't fixed for 6 h. This also gives the noisy forecast in the observation a purpose. |
| B4 | **Roads for trucks:** OpenStreetMap roads/tracks for Lebanon (one small extract, ODbL attribution). Trucks drive on roads (speed by road class, slope penalty); crews walk the last stretch with Tobler's hiking function; ATTACK within hose reach (🔴 ~100 m); no driving through forest. | Today trucks go cross-country, which flatters crews and is unrealistic in steep forest. |
| B5 | **Episode length stays 6 h** (see the chat answer). Add a metric: share of fires that reach the window edge before 6 h. If it's > 20 %, report it; the fix then is window/scale, not a longer episode. | Longer episodes = more night (helicopters grounded), more edge exits, harder credit assignment, and 2× training cost. Truncation + bootstrap already account for losses after 6 h. |
| B6 | Water stays at 350/700 L (CL 1/2) for v1; CL 3/4 is a reported sensitivity. | It's already the most sensitive assumption; making suppression weaker on top of B2 would make the task harder still. |

After the approved changes:
1. Re-run all physics and env tests and the benchmarks.
2. Tag `sim-v2` and bump `sim_version`.
3. **Regenerate the test and validation sets** as `test-set-v2` (fleet variety, calibrated distribution). Keep `test-set-v1` as history.
   This is legitimate only because no model has been trained or tuned and the test set has never been run. Log it in §16 with that reason.
4. Re-run baselines 1–5 on validation.

## Part C: Viewer (continue VIEWER_BRIEF)
- **Drop the draw-call target.** On the RTX, FPS is 131–240 (target 60). Spend the time on looks, not on draw calls.
- **Scale:** **true size (1:1)** for everything within ~1 km of the camera. Beyond that, units get a constant-size icon or halo instead of
  being scaled up. Trees and houses are never inflated. Show a scale bar.
- Hide drones in the **resources panel and labels** too (one screenshot still showed drone labels and panel rows).
- Labels never overlap (e.g. "heli 1 … landed" on top of "Helibase").
- Reservoir: smooth shoreline + water shader. If the dip site is placed in the outskirts and not real water, label it "dip site (assumed)".
- Then continue V5 (continuous fire front) → V4 (ground blend, seam) → V6 (villages) → V7 (unit animation, following the B4 roads once approved) → V9.

## Answers to progress report 2, §8
1. **Courant 1.0: accept.** ROS changes (crown switching, drying) apply at sub-step boundaries, and a sub-step is ≤ 1 min, the same timing resolution as the physics step.
2. **Embers only while flaming: accept.** Lofting needs a flaming convection column; smouldering throws few embers.
3. **Escape off the window: accept for v1**, but A3's edge statistic decides whether the window is too small.
4. **Numba held back: correct**; PPO is learning-bound.
5. **Water: keep CL 1/2** (B6) and report CL 3/4 as a sensitivity.
6. **North-up and compass maths: correct.** A +θ rotation about +Y maps the offset (0, z) to (z sin θ, z cos θ), so the azimuth becomes −θ. The correction is +azimuth·k, and the arrow turns by −azimuth.
