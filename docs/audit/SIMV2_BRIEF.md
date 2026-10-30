# SIM-V2 BRIEF: make the environment realistic before any learning (week of 2026-10-18)

**From:** Charbel + claude.ai review chat · **For:** Claude Code (with Antonios for the Unreal parts)
**Base:** `main` @ `806e4b3` (sim-v1, contract v1) · **Work on:** feature branches + PRs into `main` (CI must be green)
**Goal:** one realistic, tested environment (**sim-v2, contract v2**) that the agent can learn on, shown in **one** Unreal project.
**Scope rule:** environment, unit scripts, physics, data, Unreal integration. **No learning algorithms** in this brief.
**Revised 2026-10-30 (team, `PROJECT.md` §16 D103–D107):** fleet **fixed** 3 helicopters · 4 engines (crew on foot) · 3 drones (S4 sampling dropped; 13 slots, hand-crew slots absent); drones = visible scouts following the fire front, **observation unchanged** (S11 sensor model not in sim-v2); escape = terminated + a penalty scaled to an escaped fire's typical loss + sturdier rule; Phase 5 weather = average spring/summer/fall day, medium difficulty, loophole tests; interception a must; freeze target **Nov 1–2 (max Nov 6)**; tiles + roads committed to git. **Revised 2026-10-24 (team):** window **192**, freeze **Oct 31 – Nov 1**; Phases 3 and 4b only if time. **Revised 2026-10-22 (team, after Phase 2):** sim-v2 freeze Oct 29 (was Oct 27–28). New step **"Numba + window pick"**
before Phase 4. Phase 4 unit behaviour in Python `src/units` (D59), **one owner**. Phase 5 adds a sturdier escape rule, a
labelled scenario mix and the C_escape calibration. Every phase is checked against `docs/audit/simv2/ACCEPTANCE.md`
(`scripts/acceptance.py`). Order: 2 ✅ → Numba + window pick ✅ → 4 → 5 → (3, 4b if time) → 6 freeze Oct 31 – Nov 1 → 7.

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
| ✅ S1 | **Revised 2026-10-29 (team, D98): the web viewer (`web/`, TypeScript + three.js) is the demo viewer; Unreal is frozen.** The viewer replays Python episode files (format v2, `docs/audit/simv2/phase4_design.md` §f) and draws only Python's recorded paths. *Superseded text (2026-10-18):* **Unreal is the main viewer, for demo and visualization only**. Python does all physics, training, testing and evaluation. Unreal replays Python episode files (format v2); for the live demo, Python runs the env + model and streams frames to Unreal over the existing TCP bridge (Phase 7). `WildfireCore` is frozen at sim-v1 (no more ports); the standalone `unreal/Wildfire` **physics is retired**, its view code (sun, vegetation, units, camera, HUD) is reused for the viewer. Nothing is trained or evaluated in C++. |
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
| ✅ S12 | **Reward unchanged** (single-divisor form, numbers in `reward.yaml`). Phase 2 adds one term, `escape` (contract v2, D74). |
| ✅ S13 (2026-10-22) | **Initial attack + escape:** a fire reaching the window border has escaped → `terminated` + C_escape (placeholder 10,000 until Phase 5). Escape rate is a main metric. |
| ✅ S14 (2026-10-22) | **Window:** aim 192 / obs 96 (2 × 2 max-pool), 6 h episodes; final pick after the Numba step (192 if PPO training ≥ 100 dec/s, else 128 / 64). Web viewer contract stays v1. **2026-10-24 (team): 192 picked; rule replaced by a budget at 192 (PPO ≥ 75, 1 env ≥ 30), D89.** |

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
- **Outcome (2026-10-22, `docs/audit/simv2/phase2.md`):** ≤ 20 % is not reachable (W 256 still 35 %), so the task became
  initial attack with an escape rule (S13). Contract v2 (window from config, obs W/2 pooled 2 × 2, sectors W/8). Speed
  settings D77. PPO training 136 dec/s at 128 / 64, 75–84 at 192 / 96 → final pick in the next step (S14).

## Numba + window pick (approved 2026-10-22, before Phase 4; Numba for this step only)
- Numba on the hot paths of the Phase 2 profile (`docs/audit/simv2/phase2_profile.json`, ms per decision at W 192: threat map 6.2,
  crews 5.8 of which routing 4.4, ROS field 4.4, fire 3.3). One path at a time, each measured alone.
- Same numbers as NumPy: a test per path compares the Numba and NumPy results on the same input (exact for integer/state
  outputs, float tolerance stated); the NumPy version stays as the reference and fallback. Numba goes in `pyproject.toml`
  with a §16 row (CLAUDE.md: "Numba only if a benchmark proves it's needed"; Phase 2 is that benchmark).
- Then a 20k-decision `ppo_smoke.py` at 192 / 96 with the D77 defaults, interleaved with 128 / 64 (laptop drift 15–25 %).
  **≥ 100 dec/s → `scenario.window.cells: 192`, else 128.** Log the pick in §16.
- **Acceptance:** `scripts/acceptance.py --window <picked>`: physics + pipeline rows unchanged, speed rows reported (PPO
  ≥ 100 decides the pick; 1 env ≥ 50 is the §15 budget), all tests pass.

**Outcome (2026-10-24, branch `feat/simv2-speed`):** the team picked **192** before the speed runs and replaced the rule:
budget at 192 = PPO ≥ 75, 1 env ≥ 30 (training time accepted; D89). Done: Numba on the fire front and the truck route
(D86; identical results on 5 long val fires, `scripts/check_accel.py`), a fixed tie rule for equal-cost routes (D87), the
threat map on the pooled grid (D88, measured alone, `scripts/compare_threat.py`). Not done: ROS field (14 % of a decision,
rebuilt every 15 min) — PPO is learner-bound at obs 96, so it would not move the training number. Results (3 alternating
runs each): 1 env 41.2 → 53.1 (Numba) → final 59.9; PPO 74.6 → 75.7 (Numba, within noise) → 92.3 (+ pooled threat) →
final 93.3. Acceptance run 3: 11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL (train mix ≈ val). New facts: the 256² test
and bank tiles cannot hold 192 windows well (D89 (a), (b)): plan the 384² rebuild before Phase 6. **Done 2026-10-25
(`feat/simv2-tiles384`, `simv2/tiles384.md`): 62 tiles rebuilt, centre identical (D90), hold-out kept (D91); acceptance
run 4 still FAIL on train vs val (67 / 40 %): the validation tile mix, not the start positions.**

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

## Phase 4: Units, statuses, orders (adds to contract v2 before the freeze)
- **Unit behaviour lives in Python `src/units`** (D59: Python is the only simulator; nothing ported to C++). **One owner** for the
  whole phase (named when it starts), so statuses, orders and re-targeting stay one design.
- **S4 fleet slots** (3 · 5 · 2), sampled per episode; masks for absent slots; the Python baselines handle any fleet.
- **S5 statuses:** `REFUELING`, `CAUGHT`, `WAITING`; fix "refuelling shows as refilling" and "caught crew shows grounded".
- **S8 order persistence + intercept targeting:**
  - `set_order`: a repeated order keeps the current job (fixes `order_changed` never resetting); a new order re-plans.
  - Every minute the script **re-targets inside the ordered sector**, without re-planning from scratch: crews pick the line/attack cell where the fire's predicted arrival time (threat/arrival field) ≥ ETA + setup time + safety margin (🔴), closest to the asset being protected; helicopters drop on the cell the front reaches soonest after their ETA. Events (cell burned, path blocked, tank empty) trigger a re-plan.
- **Decision log (S5):** each decision step records, per unit, the order, the status, the target cell and a short reason code ("intercept", "refuel", "retreat: fire 2 cells"). It goes in `info` and in the episode file.
- `/contract-change`: `CONTRACT_VERSION = 2` was bumped in Phase 2 (2026-10-22); Phase 4 adds its slots, statuses and the
  decision log to v2 before the freeze (no v3). Only `contract.py` changes: `web/src/contract.ts` (frozen web viewer) and
  `WfContract.h` (frozen `WildfireCore`) stay at v1. Episode format v2 documented in PROJECT.md §10.2 (the Unreal viewer reads it).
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
  - ~~nearest-flames puts out **30–50 %** of fires; do-nothing ≈ 0 %~~ (2026-10-18 targets, replaced 2026-10-22 by the
    escape-based difficulty rows of `ACCEPTANCE.md`: do-nothing escape 35–55 %, nearest 15–35 %, nearest beats do-nothing
    on ≥ 70 % of fires (paired), training mix ≈ validation);
  - a hard tail stays (very dry + strong hot wind, like Oct 2019).
- **Sturdier escape rule (added 2026-10-22):** escaped = at least **k** BURNING cells in the **2-cell border band** for
  **≥ 10 min** (today: 1 border cell, at once). Measure k = 1 / 3 / 5 on validation (escape rates, false escapes from a
  single ember or a flank touching the edge); the team picks k. Contract v2 text + `info["escaped"]` keep their names.
- **Realistic scenario mix with labels (added 2026-10-22):** every training and validation scenario carries a label
  **easy / hard / extreme** (from wind, moisture class and start hour; thresholds in `scenario.yaml`, 🔴), the mix shares
  are config values, and every metric is reported per label. Acceptance run 1 showed why: training fires escape 63 %,
  validation 40 % (validation fires on training tiles 65 %, held-out Bentael 28 %).
- **C_escape calibration (added 2026-10-22):** replace the 10,000 placeholder (D74) with a measured value: replay the
  escaped validation fires on a larger window and take the value they burn outside the original window (mean, with CI).
- Report fires out, value lost, escape rate and edge reach per policy and per label, with CIs; `scripts/acceptance.py`
  difficulty rows must PASS.

## Phase 6: Freeze sim-v2 (Oct 31 – Nov 1)
1. `sim_version: 2`, new `config_hash`, tag `sim-v2`.
2. **Regenerate the test and validation sets** (`test-set-v2`, fleet variety, new window; test tiles rebuilt at 384²
   on 2026-10-25 (D90): all 60 v1 test fires fit W 192; consider a validation set over several held-out regions, see
   `simv2/tiles384.md` §3.5), with a §16 row: allowed because no model was ever trained, tuned or evaluated on the test set. Keep `test-set-v1` as history.
3. Re-run:
   - the realism audit A1–A3;
   - the benchmarks;
   - baselines 1–3 + **baselines 4–5 in Python** (head-fire first, protect assets first) on validation.
4. `scripts/acceptance.py` at the picked window: **every row PASS** (or a team-accepted exception logged in §16).
5. Write `docs/log/RELEASE-sim-v2.md`.

## Phase 7: The web viewer for demo and visualization (Antonios)
**Revised 2026-10-29 (team, D98):** the demo viewer is the web viewer (`web/`), not Unreal; both Unreal projects are frozen.
The viewer reads episode format v2 (`docs/audit/simv2/phase4_design.md` §f), supports window 192 and the escape ending, and draws
only the paths Python recorded (no viewer-side routing). Live mode, if time: Python streams the same frames (e.g. WebSocket). The
Unreal plan below is kept as history only.

*Superseded plan (2026-10-18):*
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
