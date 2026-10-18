# SIM-V2 BRIEF: make the environment realistic before any learning (week of 2026-10-18)

**From:** Charbel + claude.ai review chat · **For:** Claude Code (with Antonios for the Unreal parts)
**Base:** `main` @ `806e4b3` (sim-v1, contract v1) · **Work on:** feature branches + PRs into `main` (CI must be green)
**Goal:** one realistic, tested environment (**sim-v2, contract v2**) that the agent can learn on, shown in **one** Unreal project.
**Scope rule:** environment, unit scripts, physics, data, Unreal integration. **No learning algorithms** in this brief.

## Ground rules
1. **Python is the only simulator** (team decision 2026-10-18, §16). All physics, units, env, training, testing and evaluation run in
   Python. Unreal (and its C++) is for demo and visualization only. `WildfireCore` is **frozen at sim-v1**: no more C++ ports, and
   `tests/test_ue_core.py` is skipped. A change is "done" when its Python tests pass.
2. **No silent decisions:** every choice gets a §16 row (`proposed`, unless listed as ✅ in "Decisions" below).
3. Every new number goes in `configs/*.yaml` + `docs/knowledge/assumptions.md` (🔴 if assumed, with its source).
4. Each phase ends with its **acceptance tests passing** (listed per phase) and a short note in `docs/log/WORKLOG.md`.
5. Ask before: downloads > 1 GB, runs > 10 min, deleting anything in `unreal/Wildfire`.
6. Freeze the **web viewer**: no new features. Keep it building in CI as the fallback.

## Decisions (✅ = team-approved 2026-10-18; change only with Charbel's OK)
| # | Decision |
|---|---|
| ✅ S1 | **Unreal is the main viewer, for demo and visualization only** (revised 2026-10-18). Python does all physics, training, testing and evaluation. Unreal replays Python episode files (format v2); for the live demo, Python runs the env + model and streams frames to Unreal over the existing TCP bridge (Phase 7). `WildfireCore` is frozen at sim-v1 (no more ports); the standalone `unreal/Wildfire` **physics is retired**, its view code (sun, vegetation, units, camera, HUD) is reused for the viewer. Nothing is trained or evaluated in C++. |
| ✅ S2 | **Wider fires:** 16-neighbour spread (add the 8 "knight" directions at 26.6°/63.4°, distance √5·30 m). |
| ✅ S3 | **Bigger area:** choose the window by measurement (Phase 2). Default candidate: 192 × 192 cells (5.76 km) at 30 m physics; the agent observes a pooled 96 × 96 grid (60 m pixels, burning = max-pooled); 8 × 8 sectors of 720 m. |
| ✅ S4 | **Fleet slots:** max 3 helicopters · 5 crews · 2 drones. **Training:** fleet sampled per episode (1–3 heli, 2–5 crews, 0–2 drones). **Manual:** the fleet can be fixed by hand everywhere: scenario spec field `fleet`, CLI `--fleet heli=2,crew=4,drone=2` on every script that runs episodes, and a fleet picker in Unreal. |
| ✅ S5 | **Statuses:** add `REFUELING`, `CAUGHT`, `WAITING`. The status label stays visible, plus a toggleable **decision log**. |
| ✅ S6 | **Roads:** trucks drive on OpenStreetMap roads/tracks. Short off-road only on gentle open ground. Otherwise park and walk + hose lay. If blocked, try another route, else walk. |
| ✅ S7 | **Real water:** helicopters dip in real water (sea, reservoirs, lakes) from a Lebanon water list; crews refill at road-connected village water points and hydrants. Helibases = real airbases. |
| ✅ S8 | **Orders persist:** a repeated order continues the current job. Crews and helicopters re-target every minute toward an **intercept point** (where the fire will be when they arrive). |
| ✅ S9 | **Wind changes slowly** (seeded random walk) + the existing shifts. |
| ✅ S10 | **Per-fuel smoulder cap** (grass short, forest/village longer) so villages aren't ringed by hours of "flames". |
| ✅ S11 | **Drones ON + a sensor model.** The agent should only know what sensors tell it. Two observation modes, chosen in config: `full` (perfect knowledge, MDP, for the first training stage and as an upper bound) and `sensed` (POMDP: fire cells are known only where a drone, helicopter, crew or the initial report has seen them; the map shows the last seen state + time since seen). Weather comes from a station (noisy wind) + the noisy forecast; terrain/fuel/value maps are known. See Phase 4b. |
| ✅ S12 | **Reward unchanged** (single-divisor form, numbers in `reward.yaml`). |

---

## Phase 0: Diagnose Charbel's "fire went the wrong way" lap (first, half a day)
Charbel watched a recorded fire in the **web viewer** (Python simulator). The wind arrow pointed **north, ~10–25° to the west** (the arrow shows where the
wind blows **to**), but the fire ran mostly "to the right" and uphill, almost only forward. Most likely run: `do_nothing · seed 3 · chouf_01`
(HUD: 2.9 m/s **from SE 154°**, so blowing to ~334°, NNW). Check the other sample runs too.
1. Replay that run from its frames. Report:
   - the lean angle (ignition → burned centroid) at 30/60/120/360 min vs the downwind bearing **and** vs the upslope bearing at the ignition;
   - φw and φs averaged over the 7 × 7 cells around the ignition;
   - the head / flank / back distances in metres at 60 and 180 min.
2. Make the **same run** in `WildfireCore` (headless) and in the standalone `unreal/Wildfire` with the same wind, ignition and tile. Compare the three lean angles and burned areas.
3. Produce a top-down image with the ignition, the wind-to arrow, the upslope arrow and the burned area at 60/180/360 min (`docs/audit/simv2/phase0_<run>.png`).
4. Conclude: (a) correct physics (slope beats a light wind), (b) a viewer/HUD bug, (c) a bug in the standalone simulator, or (d) a bug in the port.
   Also answer plainly: **does the fire spread in every direction, and at what rate** (head/flank/back), for this run?
**Acceptance:** a one-page answer with the numbers, the image and the verdict. **No physics change in Phase 0.**

**✅ Done 2026-10-18 (`docs/audit/simv2/phase0.md`): verdict (a).** φw 2.5 vs φs 4.8 → Rothermel vector sum 11°; measured lean 13–18° (30/60/360 min),
up to 54° at 120 min while the head climbed an east-side grass slope. Python re-run = C++ core (0 cells differ); viewer arrow verified;
`unreal/Wildfire` not run (no UE on this laptop). Flanks/back in timber 0.2–0.4 m/min → "forward only" look. Window edge reached at 291 min.

## Phase 1: "Fire spreads in all directions" + width (physics, Python only)
- Implement **S2** (16 neighbours) in `src/fire/spread.py` + `ros_field.py` (ROS into the 8 new directions from the same ellipse). Keep the
  per-direction accumulators (now 16). Keep Courant ≤ 1 using the shortest distance.
- Implement **S10** (per-fuel smoulder cap in `fire.yaml`) and **S9** (wind random walk in `scenario.py`, seeded; the forecast uses it).
- **New tests** (`tests/test_spread_physics.py`):
  - every one of the 16 directions advances at **≥ 80 % of its ellipse rate**: no direction stuck at 0 when the ellipse says > 0 (backing and flanking included);
  - **fire shape vs Anderson (1983) L/B**: wind 2 / 5 / 10 m/s, FM1 + FM4. The burned area's length/width is within ±25 % of the ellipse's L/B (fails today at 10 m/s by ~3×);
  - the planar front (head/back ±5 %) and no-wind area (now closer to πR²) tests still pass; update the expected octagon → 16-gon constant;
  - wind random walk: same seed → same wind; the mean stays at the sampled wind;
  - smoulder cap: a cell stops "burning" after its fuel's cap; villages no longer ringed for hours;
  - **wind + slope at an angle** (synthetic, from Phase 0): uniform slope + a crossing wind, φw/φs chosen so the expected direction is **not**
    one of the 16 grid directions → lean at the Rothermel **vector sum** ± 15°;
  - **real-terrain regression** (the Phase 0 run, scenario pinned from its recorded spec, wind walk off): chouf_01 · seed 3 · do-nothing →
    lean at 60 min within ± 15° of 11°; 0 of 16 sectors empty at 360 min. Report it **before and after** S2.
- Commit the Phase 0 measurement script as `scripts/diag_fire_direction.py` (Python only: the C++ comparison is dropped, `WildfireCore`
  is frozen at sim-v1) and use it for the before/after numbers.
- `physics-reviewer` approves. No C++ port (decision 2026-10-18).

## Phase 2: Bigger area, chosen by measurement
- For window sizes 128 / 160 / 192 / 256 cells, measure on the validation scenarios (do-nothing, physics after Phase 1): % of fires reaching the window edge within 6 h.
  **Pick the smallest window with ≤ 20 %.**
- Tiles are 256 × 256: if the window needs more margin, rebuild the bank at 384 × 384 (`build_tile_bank.py --build`, deterministic) and restrict ignitions so the window fits.
- Observation: average-pool to the agent's grid (burning, wet and threat channels max-pooled so a single burning cell stays visible). Sectors 8 × 8.
  Measure memory per observation and the env speed (budget ≥ 50 decisions/s per env, ≥ 300 aggregate).
- **Acceptance:** an edge-reach table per window size, the chosen size, and the speed numbers.

## Phase 3: Logistics on real geography
- **Roads (S6):**
  - one OpenStreetMap extract for Lebanon (Geofabrik, ODbL: add the attribution to README) → a road layer per tile (class → speed: primary 60, secondary 40, track 15 km/h; 🔴);
  - trucks route on roads/tracks; off-road ≤ 200 m on grass/crop/bare with slope < 15 %; otherwise park at the nearest reachable point, then walk (Tobler) + hose lay ≤ 150 m (🔴);
  - fire-blocked road → re-route; no route → walk.
- **Water (S7):**
  - helicopter dip sites = nearest real water from a list (sea coast, Qaraoun, Chabrouh, Brissa, Qaisamani, other OSM/WorldCover water bodies ≥ 3 ha); keep the bucket-depth rule;
  - crew refill = road-connected village water points (one per village cluster) + hydrants (🔴 assumption, documented);
  - **helibases** = the nearest of the real Lebanese Air Force bases that operate helicopters (verify the list and coordinates, cite sources).
- Report per tile: dip-site distance, helibase distance, % of the window reachable by truck within 30 min.
- **Tests:**
  - no truck position off the road network except the allowed off-road cells;
  - every water point is reachable by road;
  - the helicopter cycle uses the real dip distance;
  - ETA from routing ≥ straight-line distance / max speed.

## Phase 4: Units, statuses, orders (contract v2, one bump for everything)
- **S4 fleet slots** (3 · 5 · 2), sampled per episode; masks for absent slots; the Python baselines handle any fleet.
- **S5 statuses:** `REFUELING`, `CAUGHT`, `WAITING`; fix "refuelling shows as refilling" and "caught crew shows grounded".
- **S8 order persistence + intercept targeting:**
  - `set_order`: a repeated order keeps the current job (fixes `order_changed` never resetting); a new order re-plans.
  - Every minute the script **re-targets inside the ordered sector**, without re-planning from scratch: crews pick the line/attack cell where the fire's predicted arrival time (threat/arrival field) ≥ ETA + setup time + safety margin (🔴), closest to the asset being protected; helicopters drop on the cell the front reaches soonest after their ETA. Events (cell burned, path blocked, tank empty) trigger a re-plan.
- **Decision log (S5):** each decision step records, per unit, the order, the status, the target cell and a short reason code ("intercept", "refuel", "retreat: fire 2 cells"). It goes in `info` and in the episode file.
- `/contract-change` → `CONTRACT_VERSION = 2` in `contract.py` and `contract.ts`. Episode format v2 documented in PROJECT.md §10.2 (the Unreal
  viewer reads it; `WfContract.h` stays at v1 with the frozen `WildfireCore`).
- **Tests:**
  - shapes/masks for every fleet size;
  - a repeated LINE order → the line keeps growing (monotonic), with no replan;
  - a new order → replan;
  - intercept target arrival margin ≥ ETA + setup;
  - crews caught ≤ 1 per 200 crew-episodes;
  - status sequence of a full helicopter cycle (fly → fill → drop → … → refuel at base = REFUELING);
  - decision-log entries for every unit at every step.

## Phase 4b: Sensors and drones (same contract-v2 bump as Phase 4)
- **Sensors (`src/env/sensors.py`, Python only):**
  - **drones:** thermal footprint 7 × 7 cells (🔴), 10 m/s, 30 min battery + 10 min swap; night OK;
  - **helicopters:** see 5 cells around them while flying (🔴);
  - **crews:** see 3 cells (🔴), not through ridges if cheap (optional line-of-sight);
  - **initial report:** the ignition cell ± 1 cell at the alarm (🔴);
  - optional fixed lookout points from a config list.
- **Belief map** (observation channels 0–3 in `sensed` mode): the last seen state of every cell; channel 13 = seen mask; add a "minutes since seen" channel **or** encode it in channel 13 as 1 − age/60 (pick one, contract v2).
- **Drone script:** SCAN on a sector = follow the fire perimeter inside it (not only a lawnmower); with no order, drones auto-track the largest unseen part of the perimeter (🔴), so a policy that ignores drones still gets data.
- **Tests:**
  - in `sensed` mode a fire cell never seen is not shown;
  - a drone over a burning cell reveals it within 1 minute;
  - `full` mode = today's observation, bit for bit;
  - the belief map age grows by exactly 1 per minute until re-seen;
  - drone battery cycle timing.
- **Report:** how much of the fire perimeter is known over time with 0 / 1 / 2 drones (validation scenarios, nearest-flames + auto drones).

## Phase 5: Difficulty calibration (scenario mix, not physics)
- Tune `scenario.yaml` distributions (moisture mix, wind speed distribution, start hours) so that on validation:
  - nearest-flames puts out **30–50 %** of fires;
  - do-nothing ≈ 0 %;
  - a hard tail stays (very dry + strong hot wind, like Oct 2019).
- Report fires out, value lost and edge reach per policy, with CIs.

## Phase 6: Freeze sim-v2
1. `sim_version: 2`, new `config_hash`, tag `sim-v2`.
2. **Regenerate the test and validation sets** (`test-set-v2`, fleet variety, new window), with a §16 row: allowed because no model was ever trained, tuned or evaluated on the test set. Keep `test-set-v1` as history.
3. Re-run:
   - the realism audit A1–A3;
   - the benchmarks;
   - baselines 1–3 + **baselines 4–5 in Python** (head-fire first, protect assets first) on validation.
4. Write `docs/log/RELEASE-sim-v2.md`.

## Phase 7: One Unreal project for demo and visualization (with Antonios)
Decision 2026-10-18: **Unreal replays Python episode files (format v2); for the live demo, Python runs the env + model and streams frames
to Unreal over the existing TCP bridge.** No physics runs in Unreal for sim-v2.
- Base: the `unreal/WildfireSim` project. Bring over the standalone project's view pieces (sun position, 12 km hills, instanced vegetation,
  AB 212/engine/drone models, camera, HUD, fleet picker). Its physics stays out of the build (historical folder only).
- **Replay mode:** open an episode file (format v2) and play it (play/pause/scrub, like the web viewer).
- **Live mode:** Python runs `WildfireEnv` + a policy (baseline or trained model) and streams each frame over the TCP bridge; Unreal only
  draws. Ctrl+click ignition and the wind/fleet panel send a request to Python, which starts a new episode.
- Decision-log panel toggle (key **L** or **D**), the status label per unit, a scale bar, true-size units close up.
- **Acceptance:**
  - the Phase 0 scene and the direction tests look right on screen (replayed from the Python episode file);
  - live mode: a Python episode streamed over the bridge matches the same episode file frame for frame;
  - the packaged `.exe` runs;
  - 60+ fps at 1600 × 900 on the RTX 4050.

## Report back
`docs/audit/2026-10-2x-sim-v2.md`: per phase, what changed, tests added, numbers before/after (shape ratio, edge reach, fires out,
speed), and the open questions. Update `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`, `docs/JOURNAL.md` in the same PRs. Then **stop**
and wait for the learning brief.
