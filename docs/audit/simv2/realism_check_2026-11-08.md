# Realism + viewer-connection check, and the plan from here, 2026-11-08

**Measured on:** `main` `92bf81f` (after PRs #45–#47), `config_hash 0de62edea6eb`, i7-13650HX laptop.
**Changes:** the check (§1–§8) changed nothing. Part 2 (§9–§12) adds this plan, the docs sync and the vendored design skills
on branch `docs/realism-plan-2026-11-08`. That branch is committed locally and **not pushed**.
**Method:**
- the `realism-audit` and physics-acceptance tests;
- `scripts/audit_units.py` on 3 val fires;
- a read-only script that re-runs the 4 demo fires with the current Python code and measures them minute by minute;
- a code read of `web/src`.

The scratch scripts are in the session scratchpad, not in the repo.

## 0. What was asked today (Charbel, 2026-11-08)
1. **Pull the latest changes;** say what has been worked on, show progress and what is scheduled. (Answered in chat:
   PRs #45–#47 merged, full suite 318 passed · 13 skipped · 3 xfailed · 0 failed; summary in §9.1.)
2. **Quick realism check, report here + an md file, change nothing:**
   - fire realism: spread size, direction, speed;
   - fire control and putting fires out with water;
   - unit movement;
   - is the physics in Python or in the viewer's JavaScript? Is the viewer live, or does it play recorded sessions?
   - map size and geographic accuracy ("I can't see them much in Lebanon");
   - the layers and the connection between them;
   - how many maps there are ("the viewer shows about 10, we have about 65").
   → §1–§8.
3. **Prepare a plan** in this report:
   - the issues to fix: water only slows the fire, crews don't cut line, trucks spray far away and keep spraying in burned
     cells, truck movement on roads looks wrong;
   - the visualizer: rendering, going live, recording sessions, how it takes data, controls, points of view, trajectories,
     heat maps;
   - how to sync the visualizer and clean the layers so the operations show directly;
   - what is left of Phase 4 (interception, short audit, states).
   → §10.
4. **Skills:** list what we have and what we need, and prepare emilkowalski/skills, pbakaus/impeccable and
   Leonxlnx/taste-skill. → §11.
5. **Sync the docs,** and put everything asked today into this file. → §12.
6. (later, mid-session) **Building the env in Unreal Engine:** implications and consequences; keep our own equations or
   migrate them to C++ and train in Unreal, or convert data; what it would do to our systems. → §13.
7. (later) **The skills should live in `.claude/skills/`; what Anthropic skills we need.** → §11 (moved to
   `.claude/skills/`).

---

# Part 1: the check (read-only)

## 1. Where the physics runs: the layers

```
 PYTHON (the only simulator, D59/D98)                                  BROWSER (web/, draws only)
 ┌──────────────────────────────────────────────┐   episode file   ┌──────────────────────────────────┐
 │ data/maps/<tile>  real DEM + WorldCover + OSM │  .json.gz (v2)  │ replay.ts  applies recorded cell │
 │ src/fire/   Rothermel spread, wind, slope,    │ ─────────────▶ │            changes, frame by frame│
 │             spotting, water, dry-out          │  web/public/   │ tracks.ts  draws the recorded     │
 │ src/units/  heli / engine+crew / drone scripts│  data/runs/    │            unit paths, nothing else│
 │ src/env/    WildfireEnv (Gymnasium) =         │                 │ fireTiming.ts flames/embers from  │
 │             what PPO trains on + recorder     │  or LIVE (D124) │            the recorded ignite minute│
 │ src/server/live.py  runs the env, streams     │ ─────────────▶ │ waterSim.ts ripples on the dip-site│
 │             frames (Server-Sent Events)       │  ?live=1&tile=… │            water surface (cosmetic)│
 └──────────────────────────────────────────────┘                  │ landscape.ts procedural land     │
                                                                    │            OUTSIDE the window     │
                                                                    └──────────────────────────────────┘
```

- **Fire physics, water and units are all computed in Python**, in the same code PPO trains on. A search of `web/src`
  finds no spread model. The viewer only applies the cell changes in the file (`replay.ts:110`) and draws the recorded
  per-minute unit paths (`tracks.ts`, D122: "never routes a unit").
- **The JavaScript "physics" your friend saw** is most likely `web/src/lib/waterSim.ts` (D125). It's a wave equation for
  the **ripples on the dip-site reservoir surface** when a bucket dips in. It's purely visual and never touches the fire.
  `fireTiming.ts` (flame height between minutes) and `WindFlow.tsx` (wind streamlines) are visual too.
  - Until D122 (2026-11-03) the viewer *did* route trucks itself (D109/D111). That's gone now; it may be what you remember.
- **Proof the viewer shows the Python results:** I re-ran all 8 demo episodes with today's Python code. Every burned area
  matches the recorded file to 0.01 ha, with the same config hash (`0de62edea6eb`).

## 2. Is the viewer live?
- **By default, no.** It replays **pre-recorded** episodes from `web/public/data/runs/` (written by
  `scripts/make_sample_episode.py`).
- **Live mode exists** (D124, merged in #46): run `uv run python -m src.server.live` and open the viewer with
  `?live=1&tile=<tile>&policy=<baseline>&seed=<n>`. Python runs the env step by step and streams each decision's 5 frames as
  they're computed (Server-Sent Events, standard library only). `tests/test_live.py` passes. I did **not** open live mode
  in a browser in this check.
- The PPO commander isn't hooked up to the viewer yet. Training hasn't started, so only the baselines (do-nothing, random,
  nearest) can be shown.

## 3. Maps: how many, how big, how accurate

| | |
|---|---|
| Tiles in the repo | **65**: 62 train (`chouf_01`, `akkar_01` + 60 `bank_*`), 1 val (`bentael_01`), 2 test (`damour_test`, `horsh_ehden_test`) |
| Tile size | 384 × 384 cells × 30 m = **11.52 km** square (a few bank tiles are 336² / 256², D91) |
| What one episode simulates | a **192 × 192 window = 5.76 km** square centred on the fire, cut from the tile |
| In the viewer | **6 maps / 10 recordings**: 4 real (chouf_01, akkar_01, bank_28, bentael_01) × 2 policies + 2 synthetic test maps. That's the "10" you saw. The other 61 tiles are used in training/eval but have no recorded demo. |
| Data | Copernicus DEM GLO-30 elevation + ESA WorldCover 2021 land cover + OpenStreetMap roads, all real |

**Why the maps don't look like Lebanon in the viewer (three reasons, all confirmed in code):**
1. **The demo maps are rotated or mirrored.** Map variation ("training only", `configs/scenario.yaml` `rotate_flip: true`)
   is applied to every non-test tile at reset (`src/env/scenario.py:322`), and the demo recorder samples like training.
   - Measured in the demo seeds: chouf_01 **turned 90°**, bank_28 **turned 90°**, bentael_01 **turned 180°**, akkar_01
     **mirrored**.
   - The wind is rotated with the map, so the physics is consistent, but north on screen is not real north.
2. **Only the 5.76 km window is real.** Everything drawn around it is **procedural** land made up to look like Mount
   Lebanon (`web/src/lib/landscape.ts`: "Outside it is procedural … dithered … so the boundary does not show").
3. Nothing in the viewer shows place names, coordinates or a basemap, so you can't tell where a window is.

**Geographic accuracy of the tiles themselves:**
- All 65 tile centres are inside Lebanon (lat 33.12–34.61 N, lon 35.18–36.52 E). The central 192 window is **100 % inside
  the project's Lebanon border polygon on average** (`configs/tile_bank.yaml`; the worst is bank_59 at 88 %).
- The **whole 384² tile** extends beyond the border in 10 tiles:
  - 69–77 % inside for bank_57/58/59 on the southern border (lat 33.12);
  - 84–86 % for bank_00 (north) and bank_24/38 (east);
  - 81–86 % for coastal tiles (damour, bentael, bank_09/49), where the outside part is mostly sea.
- The bank was screened when only the central **128²** window had to be inside Lebanon. A window that moves inside a
  384² tile can therefore include some non-Lebanese land on ~6 border tiles. **Minor.**

## 4. Fire: size, speed, direction (current Python code, the 4 demo fires, do-nothing)

| Fire | Wind (blows towards) | Moisture | Burned at 1 h / 3 h / 6 h | Head distance from ignition | Average head speed | Head bearing vs downwind |
|---|---|---|---|---|---|---|
| chouf_01 s13 | 2.8 m/s → 352° | dry | 18 / 85 / 353 ha | 560 m (1 h), 1.38 km (3 h), 2.35 km (6 h) | ~6.5 m/min | 342–349° ✅ |
| akkar_01 s8 | **10.7 m/s** → 97° | dry | 0.7 / **306 ha at 2 h**, escaped at 139 min | 124 m (1 h) → 2.83 km (2 h) | ~45 m/min in the 2nd hour | 104–109° ✅ |
| bank_28 s13 | 2.8 m/s → 352° | dry | 20 / 163 ha, escaped at 217 min | 2.11 km (3 h) | ~12 m/min | 345–354° ✅ |
| bentael_01 s7 | 5.0 m/s → 220° | very dry | 7 / 23 / 49 ha | 1.17 km (6 h) | ~3.3 m/min | 225° early, then turns to 252–273° (slope/fuel) 🟡 |

- **Direction is right.** The head runs downwind within 10° in 3 of 4 fires. The Bentael head bends 30–50° off the wind
  later, which is the slope/fuel pull that `test_wind_and_slope_at_an_angle_lean_at_the_vector_sum` checks.
  - Synthetic end-to-end direction runs pass (`test_direction_end_to_end_in_the_recorded_data`, wind and slope).
  - Map rotation keeps the wind relative to the terrain (8/8 rot/flip cases).
- **Speed is in the normal range in simulated time.** The project's yardstick is the "10 % of wind speed" rule for
  grass/shrub (Cruz & Alexander 2019, `docs/how-fire-works.md`).
  - At 10.7 m/s that gives ~64 m/min; Akkar's head averaged ~45 m/min. Single cells reach the 120 m/min cap there, and the
    crown-fire proxy plus spotting switch on at ≥ 7 m/s / ≥ 6 m/s.
  - At 2.8 m/s the rule gives ~17 m/min; Chouf and bank_28 are at 6.5–12 m/min.
- **Why it looks "way too fast" in the viewer: the playback speed.** The default is **"5×"**, but the playhead moves
  `speed × seconds` **frames**, and one frame = 1 sim-minute (`Director.tsx:30`). So "5×" is **5 sim-minutes per real
  second = 300× real time**, and "40×" is 2,400×.
  - The whole 6 h episode plays in 72 s.
  - The Akkar run (2.7 km in one sim-hour) passes in **12 real seconds**.
- **Shape:** the physics tests pass, with 3 known xfails. Strong-wind fires come out too **wide**, because a 16-direction
  grid can't reach a length/breadth ratio above ~4 (known limit L3); Anderson's ellipse is longer than that at 10 m/s.
- "Head distance" = the burned cell farthest from the ignition, so it can include a spot fire. The Chouf 6 h bearing of
  145° is such a jump and is left out.

## 5. Water and fire control (the same 4 fires, `nearest` baseline vs do-nothing)

| Fire | Water used | Burning cells put out by water | Cells ever wet | **Of those, burned later** | Burned: nearest vs do-nothing |
|---|---|---|---|---|---|
| chouf_01 | 102,700 L | 72 | 188 | **178 (95 %)** | 310 vs 353 ha (−12 %) |
| akkar_01 | 44,900 L | 2 | 85 | 54 (64 %) | 417 vs 614 ha (−32 %); both escaped |
| bank_28 | 40,600 L | 17 | 82 | 78 (95 %) | 117 vs 163 ha at 3 h (−28 %). It escaped later (331 vs 217 min), so the 6 h total is bigger |
| bentael_01 | 126,200 L | 44 | 142 | 113 (80 %) | 34 vs 49 ha (−31 %) |

- **Water does put fire out, and it does reduce the burned area (−12 to −32 %).** The water tests pass.
- **But it only delays the fire, which matches what you saw.** The rules:
  - **Dry-out:** a wet cell resists ignition for **30 min** (`wet.duration_min` 🔴), then dries back to UNBURNED and can
    burn. **64–95 % of the cells the units wetted burned later.**
  - **A cell put out by water gets its full fuel back.** It becomes WET and then, 30 min later, fresh UNBURNED fuel
    (`src/fire/spread.py` `apply_water` → `_update_wet`). The fire can burn the same place a second time at full strength.
    That's the biggest "uncontrollable" factor in the code.
  - **Drop size:** one helicopter drop = 700 L × 50 % reaching the fuel (🔴) ≈ 1 cell of 900 m². A burning forest/shrub
    cell needs 700 effective L, so **2 drops per cell**.
  - **Delivery rate:** with 3 helicopters on 5–11 min cycles, that's a few cells every ~10 min against a front that's tens
    of cells wide.
  - **The baseline never builds a line:** in `nearest`, engines only spray (ATTACK) and never cut line (LINE), so nothing
    permanent is left behind.
- **Direction is unchanged by water,** which is physically correct: wind and slope set it.
- **Helicopters can be late or grounded:** turnout is 15–30 min after the alarm, and they're grounded 18:00–06:00.
  Val fire bentael_01_07 is a night fire with no drops at all.

## 6. Unit movement (`scripts/audit_units.py`, 3 val fires, both policies)

| Check | nearest | nearest + crews cutting line |
|---|---|---|
| Truck minutes off the road graph | **2** (bentael_01_07) | 0 |
| Crew minutes on impassable cells | 0 | 0 |
| Two engines on one cell | 0 | 0 |
| Minutes over any speed cap | 0 | 0 |
| Fastest truck | 661 m/min = 39.7 km/h (major-road cap 40) | same |
| Fastest crew on foot | – | 55.5 m/min = 3.3 km/h (cap 60 m/min) |
| Drops ahead of the front | 38/39, 3/3 | 37/38, 2/2 |
| Engines caught | 1 (escaping fire) | 1 |

- The **2 off-road minutes** are new since D123: trucks now follow the OSM line between diagonal road cells, which can clip
  a corner cell the road raster left out. The test was relaxed for it.
- **Movement is within its rules.** What can still look "bizarre":
  - **Playback speed:** at the default 300×, a 120 km/h helicopter crosses 10 km per real second.
  - **Long waits:** helicopters sit idle during turnout, engines show WAITING when no safe road cell is near the target,
    and night grounding.
  - **Drones never move:** they're disabled (Phase 4f).
  - **Older viewer builds** before D122 re-routed trucks in JavaScript. Pull `main` and run `npm --prefix web ci`.

## 7. Tests run for this check
- Full suite on `92bf81f`: **318 passed · 13 skipped · 3 xfailed · 0 failed**.
- Fire / realism subset: **80 passed · 3 xfailed** (the L/B > 4 limit).

## 8. Summary: real issues vs perception

| What you saw | Verdict | Cause |
|---|---|---|
| "Physics is in JavaScript" | ❌ not true | Python does all fire/water/unit physics; JS only has a cosmetic water-ripple model and draws the recorded frames (recordings = current Python to 0.01 ha) |
| Viewer live? | Pre-recorded by default; live mode exists | `?live=1` + `python -m src.server.live` |
| Fire way too fast | Mostly **perception** | Default "5×" = 300× real time; in sim time the head speed is at or below the 10 % rule; strong-wind fires too wide (L3) |
| Water doesn't stop it | **Real behaviour of the current rules** | 30 min dry-out 🔴; a cell put out comes back as full fuel; 2 drops per burning cell; baseline engines don't cut line |
| Fire keeps its direction | ✅ correct | Wind and slope set the direction |
| Bizarre unit movement | Within the rules now | 0 cap breaks / stacking; 2 off-road minutes (D123 corners); playback speed + waits + parked drones look odd |
| Maps don't look like Lebanon | **Real**, three causes | Demo maps rotated/mirrored; only the 5.76 km window is real; no labels/coordinates |
| Only ~10 maps | Expected | 65 tiles exist; the viewer has 6 maps / 10 recordings |

---

# Part 2: plan (2026-11-08, for the team)

## 9. Where we are

### 9.1 Status on `main` (`92bf81f`)
- ✅ **Done:**
  - Fire physics (validated);
  - window 192, 384² real tiles;
  - contract v2 with the escape rule;
  - 4b geography, 4c slots;
  - **4d** trucks on roads + crews on foot, **4e** statuses / interception (#45);
  - several fires (D121);
  - **4g** episode format v2 written by Python, plus live mode (D122/D124, #46);
  - crews walk to the truck (D133, #47).
- ⬜ **Open:**
  - **4f** drones;
  - **4h** short audit;
  - the station-in-fire scenario fix;
  - **Phase 5** rules (escape, penalty, seasonal weather, loophole tests);
  - **Phase 6** freeze (target Nov 6–7, **missed**);
  - training (Q-learning on the abstract MDP, PPO, baselines 4–5).
- 🟡 **For review:** D119–D122, D126 and D133 are `proposed`. D121/D122 are contract additions.
- **Time:** build done Sun **Nov 22**, so **14 days** are left. Training needs about a week, so the simulator should freeze
  by **~Nov 14–15**.

### 9.2 New code findings on your observations (read today)

| Observation | Found in code | Verdict |
|---|---|---|
| "Crews don't cut line" | `src/baselines/simple.py` `WORK`: engines always get **ATTACK** in the `nearest` baseline (and so in every demo); LINE is only used when a policy asks for it. With LINE ordered, crews do walk out and cut (audit `nearest_line`: crew on foot ≤ 55.5 m/min, 0 impassable). | **Real gap in the baseline / demo,** not in the crew script. No baseline builds containment line. |
| "Trucks spray water far away" | `Engine._spray_cell` (`src/units/engine.py:466`): the hose hits any BURNING cell of the sector within `hose_reach_cells: 3` (Chebyshev), **up to 90–127 m** from the truck, straight from the truck. | **Real.** A nozzle stream reaches ~15–30 m; 90 m only makes sense as a hose lay, with the crew walking the nozzle out. The viewer draws it from the truck. |
| "Trucks keep spraying in a burned cell" | The spray target is BURNING or UNBURNED, never BURNED, so water on a BURNED cell can't happen in Python. But **water on a burning cell that burns out before reaching 700 L is lost**, and nothing stops a truck from **standing** on a road cell inside the burned area. | **To measure in P0** (spray events on cells that are BURNED at that minute; trucks inside the black). Could be a drawing issue (spray drawn from the truck to an old target) or the lost-water case. |
| "Water only slows the fire, uncontrollable" | §5: 30 min dry-out, full fuel after being put out, 2 drops per cell, no line. | **Real model gap**: needs a decision (§10 P1-A). |
| "Movement on roads looks wrong" | Python: 0 cap breaks, 0 stacking, 2 corner minutes (D123). Viewer: draws the recorded path; at 300× a truck covers ~3 km per real second. | **Mostly speed and drawing;** verify in P0 with the truth view. |

## 10. The plan

Order: **P0 first**, because we can't fix what we can't see. Then the simulator (P1) and the viewer (P2) in parallel, then the
Phase 4 close-out and Phase 5 (P3), then the freeze (P4). Every new number is 🔴 in a config with a §16 row (rule 7).
Contract changes go through `/contract-change`.

### P0: Truth view + sync checks (1–1.5 days, both; first)
**Goal:** see the operations exactly as Python computed them, with nothing cosmetic in between, and catch any mismatch
automatically.

1. **Viewer "Truth" mode** (`?view=truth`, one toggle).
   - Turns off every cosmetic layer: procedural landscape, flames/embers interpolation, water ripples, post-FX, vegetation,
     wind streamlines, dust.
   - Draws instead:
     - the raw cell states per minute: 6 flat colours, one quad per 30 m cell, real-window terrain only;
     - each unit's **recorded** position per minute, as a dot plus a heading tick (no smoothing);
     - its order sector box, `target` cell and status/mode label;
     - each **drop/spray event at its exact recorded cell**, with a line from the unit;
     - the decision log of the minute.
   - Speed buttons in **real-time multiples** (1×, 10×, 60×, 300×) and a **minute stepper**.
2. **Layer inventory** (`docs/how-viewer-works.md` §layers): every layer tagged **DATA** (drawn only from the episode
   fields, which ones) or **LOOK** (cosmetic). Anything that changes a DATA meaning must go.
3. **Python-side checker** (`scripts/check_episode.py --physics`): per recorded episode, fail on:
   - a unit step over its speed cap;
   - a truck off the road graph;
   - a crew on an impassable cell;
   - a spray more than the stream reach from the nozzle;
   - spray/drop events on BURNED cells;
   - a truck parked on a BURNING cell;
   - water lost on cells that burned out.
4. **Viewer ↔ Python agreement test** (Playwright, extends `web/tests/direction.spec.ts`).
   - At minutes 30/120/360 in Truth view (`?view=top`), read the drawn cell colours back and compare them with the
     Python raster from the same file. Target: 100 % of cells.
   - Unit dots within 1 m of the recorded `x, y`.
5. Re-run §4–§6 of this report on the new demo set as the **baseline of record**.

### P1: Simulator fixes (Charbel, ~3 days)

**A. Water effectiveness (decision needed; recommended = 1 + 2 + 4).**
1. **A cell put out by water stays put out:** it becomes WET, then dries into **BURNED** (fuel consumed / charred), not
   fresh UNBURNED. No contract change (same 6 states). This alone stops the "burns twice" loop.
2. **Pre-wetting holds longer, and fades instead of flipping:** `wet.duration_min` 30 → a value decided by the team (🔴,
   plain water, Mediterranean summer). While drying, the spread into a cell is multiplied by the remaining wet fraction
   (`wet_left / duration`). Channel 2 (wet 0–1 remaining) already exists, so no obs change.
3. *(optional)* **Wet line:** cells next to a FIREBREAK line that were drop-wetted hold the line against radiant spread
   (no change to spotting). Only if 1 + 2 + 4 isn't enough.
4. **Containment acceptance rows** (`scripts/acceptance.py`, new):
   - with the full fleet, **a line-building scripted policy contains a low-wind (≤ 3 m/s) dry shrub fire within 6 h in
     ≥ X % of val fires**;
   - at ≥ 10 m/s, initial attack mostly fails (escape ≥ Y %).

   X and Y are team numbers; this makes "it can't be solved" testable.

**B. Engine hose model.**
- The truck parks on the road; the crew walks the **nozzle** out along a hose lay up to `hose_lay_m` (🔴, e.g. 90 m) over
  passable cells, and sprays only cells within `stream_reach_m` (🔴, ~20–30 m) of the nozzle.
- The crew's position = the nozzle, which is recorded (format v2 already has `crew`). Spray events carry the nozzle
  position, so the viewer draws hose + stream from the right place.
- Never target a cell that will burn out before the water puts it out. Stop spraying and **move** when no burning/target
  cell is in reach.

**C. Crews cut line.**
- New baseline **`line_ahead`** (baseline 4 candidate): engines LINE on the flanks/head ahead of the arrival map, helicopters
  DROP on the head, drones SCAN. Keep `nearest` as-is for comparability.
- Use it in the demo set.
- Check the line rates (2 m/min forest for 15–20 people, 🟡) against what's on screen.

**D. Truck road motion.** Measure the D123 corner cells; if > 1 % of truck minutes, add the corner cells to the drivable mask
instead of relaxing the test. Check headings and parking on the burned side.

**E. Station-in-fire scenario fix** (open from 4d): move the station or turnout so engines aren't caught the minute they
leave.

### P2: Viewer (Antonios, the largest part, ~5–6 days in parallel with P1)
1. **Data intake (one path):** a recorded file and live mode both feed the same `Replay` (already so). Remove any field
   the viewer derives instead of reads, and list the fields used per layer (from P0-2).
2. **Map truth:**
   - re-record the demo set with **map variation off** (`rotate_flip: false` only for demo recording), so north is real
     north;
   - show the tile name, lat/lon of the window centre, a north arrow, a scale bar and the 1 km grid (exists in 2D);
   - show the window boundary, and grey out or switch off the procedural land outside it in Truth view.
3. **Recording sessions:** one command (`make_sample_episode.py --demo`) records the demo set:
   - real orientation, fixed daytime hours, policies `do_nothing` / `nearest` / `line_ahead`;
   - more tiles: at least 1 per region, ~8 maps;
   - writes the index with commit + config hash and **refuses `+dirty`**.
4. **Live mode as a first-class view:** the Live button in the top bar picks tile / policy / seed / speed; pause, step one
   decision; status of the Python server. Later, a `ppo` policy in `src/server/live.py` once a checkpoint exists.
5. **Controls and points of view:**
   - top/plan view (default for the truth check), orbit, follow unit, chase/cockpit (exist, D129);
   - keyboard map in Help;
   - the camera never auto-moves in Truth view.
6. **Trajectories:** toggle all units' recorded paths for the last N minutes, the target lines, and the hose lay /
   line-cut cells (FIREBREAK cells are already in the state).
7. **Heat maps:**
   - **arrival / threat map** per decision (Python writes it: an optional episode key, a contract **addition** via
     `/contract-change`, pooled 96² uint8 per decision ≈ small);
   - **burn-time isochrones** (exist, D128);
   - **water applied** (from events);
   - **value at risk** (map value × threat).
8. **Performance:** measure FPS on the RTX 4050 (open from D126) in Truth view and in full look.

### P3: Phase 4 close-out (Charbel, ~2 days)
- **4f drones (minimum):** follow the front (D106), SCAN reveals the `seen` mask (channel 13), battery swap; masks stay as
  they are.
- **Interception check:** share of drops/sprays on cells that burn within 30 min after the water (the target is right) vs
  never (the water is wasted).
- **States:** document the state machine per unit type (IDLE → TRAVELING → WORKING/WAITING → REFILLING/REFUELING → …,
  GROUNDED, CAUGHT) in `how-units-work.md`, with one test per transition that isn't covered yet.
- **4h short audit:** `audit_units.py` + `check_episode.py --physics` on the new demo set and 3 val fires; report in
  `phase4_progress.md` §6.

### P4: Phase 5 rules + Phase 6 freeze (Charbel, ~2 days)
- Phase 5 minimum: sturdier escape rule (≥ 10 min, several cells, D104), scaled escape penalty, seasonal/average-day weather
  (D105), loophole tests.
- Phase 6: acceptance table all PASS or accepted exception, `sim_version` bump, config hash, release notes, tag
  `python-sim-v2.0.0` (needs an OK), then **training**.

### Proposed calendar (to agree)

| Days | Charbel (sim) | Antonios (viewer) |
|---|---|---|
| Nov 9–10 | P0-3 checker, P1-A water decision + code, P1-E | P0-1 Truth view, P0-2 layer inventory, P0-4 test |
| Nov 11–12 | P1-B hose, P1-C `line_ahead`, P1-D, containment rows | P2-2 map truth, P2-3 demo recording, speed labels |
| Nov 13–14 | P3 4f + 4h, P4 Phase 5, **freeze ~Nov 14–15** | P2-4 live, P2-5/6 POVs + trajectories |
| Nov 15–21 | training (PPO + baselines 4–5), eval | P2-7 heat maps, P2-8 FPS, demo build |
| Nov 22 | build done | build done |

**Risk:** training gets ~1 week. If P1/P3 slip past Nov 15, cut 4f to "drones follow the front" only and keep Phase 5 to the
escape rule + penalty.

### Decisions needed from the team
1. Water: P1-A options 1 + 2 (+ 4), the new `wet.duration_min`, and the containment targets X / Y.
2. Hose model numbers (`hose_lay_m`, `stream_reach_m`).
3. `line_ahead` as baseline 4, and in the demo set.
4. Demo set recorded with variation off (training keeps variation).
5. Threat/arrival map in the episode file (contract addition).
6. Review the open `proposed` rows D119–D122, D126, D133 and the new D134 (skills).
7. New freeze date (~Nov 14–15).

## 11. Skills: what we have, what we added, what we still need

**Have, in the project** (`.claude/skills/`): `session-ritual` `env-dev` `fire-physics` `map-tiles` `viewer-dev`
`experiment-run` `contract-change` `feature-branch` `sanity-check` `realism-audit` `physics-acceptance` `sim-release`
`site-dev` `containers` `docs-sync` (+ legacy `parity-port`). Agents: `test-runner`, `physics-reviewer`, `contract-guardian`,
`module-explainer`.

**Have, from Claude Code plugins** (no install needed):
- `modern-web-guidance` (must run first for HTML/CSS/JS work);
- `dataviz` (charts, heat-map colour scales);
- `design:design-critique` / `accessibility-review` / `ux-copy`;
- `engineering:debug` / `testing-strategy` / `code-review`;
- `run` (launch the app and screenshot it), `simplify`, `web-artifacts-builder`.

**Added today (vendored and reviewed, all in `.claude/skills/` so every session and both teammates see them; D134
proposed).** The text was scanned for hidden instructions, network calls and install commands; nothing was found beyond
links to docs. Provenance is in `.claude/skills/VENDORED.md`.

| Skill | From | Licence | Use it for | Left out |
|---|---|---|---|---|
| `emil-design-eng`, `animation-performance`, `review-animations`, `improve-animations`, `choreograph`, `animation-vocabulary`, `find-animation-opportunities`, `break-ui`, `pick-ui-library` | [emilkowalski/skills](https://github.com/emilkowalski/skills) `c8a7962` | MIT | Viewer motion: unit movement feel, camera transitions, frame budget, UI polish, stress-testing the panels | `animate`, `animate-expo`, `mobile-native`, `write-swift`, `apple-design`, `ask-sonner`, `prototype`, `remove-animations` (not relevant to an R3F console) |
| `impeccable` (+ `reference/`) | [pbakaus/impeccable](https://github.com/pbakaus/impeccable) `687bc38` | Apache-2.0 (LICENSE + NOTICE kept) | `audit`, `critique`, `layout`, `clarify`, `harden` on the viewer console ("Operate" mode: precision and restraint) | `scripts/`: the launcher runs a downloaded platform binary. Not added; the skill has a documented fallback ("Launcher unavailable") that reads `PRODUCT.md`/`DESIGN.md` instead |
| `taste-skill` (`design-taste-frontend` + `references/`) | [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) `f6b7657` | MIT | **The project website (`site/`) only.** Its description triggers on "landing page / company site"; don't use it on the simulator viewer, where it would push marketing-page looks | `assets/` (36 MB images/components) and `scripts/` (Node gate/checkers). Add them only if the site work needs the browser gate |
| `webapp-testing` | [anthropics/skills](https://github.com/anthropics/skills) `2c5958e` | Apache-2.0 | **Playwright checks of the viewer** (P0-4 agreement test, screenshots, console logs); `scripts/with_server.py` starts the dev server and waits for its port | – |
| `frontend-design` | anthropics/skills `2c5958e` | Apache-2.0 | Aesthetic direction for new viewer panels (Truth view, heat-map legends) | – |

**Anthropic skills: already available here vs what we need.** The `anthropic-skills` plugin already provides `docx`,
`pdf`, `pptx`, `xlsx`, `skill-creator`, `web-artifacts-builder`, `deep-research` and `learn`, so there's nothing to
install for those. What we'll use them for:
- **`docx` / `pdf`:** the final report (Nov 23–29);
- **`pptx`:** the presentation;
- **`xlsx`:** the result tables, if wanted;
- **`skill-creator`:** building the 4 project skills listed below, the right way.

From the anthropics/skills repo we only vendored the two missing ones that fit (`webapp-testing`, `frontend-design`). The
others (`canvas-design`, `theme-factory`, `algorithmic-art`, `slack-gif-creator`, `mcp-builder`, `brand-guidelines`,
`internal-comms`, …) don't serve this project.

**Still need (to create when the work starts, not created yet):**
- `/viewer-sync-check`: Truth view + `check_episode.py --physics` + the Playwright agreement test (P0), one command, a
  pass/fail table.
- `/unit-audit`: `audit_units.py` + the new spray/line/hose checks, with the expected numbers.
- `/suppression-calibration`: the containment acceptance rows (P1-A4), and how to read and tune them with a §16 row.
- `/demo-record`: record the demo set the right way (variation off, daytime, policies, refuse `+dirty`, index).
- Update `viewer-dev` with the layer inventory (DATA vs LOOK) and live mode.

## 12. Docs synced today (branch `docs/realism-plan-2026-11-08`)
- This report;
- `START_HERE.md` §2 + §6 + read list;
- `docs/log/STATUS.md` (header);
- `docs/log/WORKLOG.md`, `docs/JOURNAL.md`, `docs/REPORT_NOTES.md`;
- `PROJECT.md` §16 D134 (proposed);
- `docs/knowledge/implementation-decisions.md` (D134);
- `CLAUDE.md` tooling;
- `.claude/skills/VENDORED.md`.

No code or config changed.

## 13. "Build the env in Unreal Engine?": implications (asked today, mid-session)

**Where we stand (team decisions):**
- **D59** (2026-10-18, ✅ team): Python is the only simulator; Unreal is for demo/visualization only.
- **D98** (2026-10-29, ✅ team): the web viewer is the demo viewer; `unreal/WildfireSim`, `unreal/Wildfire` and
  `src/ue_bridge/` are **frozen**.
- The Unreal C++ core is a copy of **sim-v1**: contract v1, 128 window, no roads, no crews on foot, no interception, no
  escape rule, no 16-direction spread.
- `unreal/Wildfire` is a separate fresh UE 5.8 build of the old v1 spec (2 · 2 · 2 fleet).

**The three ways it could go:**

| Option | What it means | Consequences |
|---|---|---|
| **A. Keep Python physics; Unreal only draws** (replays episode v2 files, or Python streams frames live over the existing TCP bridge) | Same role as `web/`, a second viewer | ✅ No change to physics, tests, training, results. ❌ The Unreal reader is at v1: it needs the episode-v2 reader (paths, crews, statuses, several fires, 192 window, 384² tiles), i.e. **the same viewer work twice** (web + UE). UE install 40–60 GB, Windows + VS 2022, heavy GPU. Doesn't fix any of today's issues, which are in the model, not the drawing |
| **B. Move the physics to C++ in Unreal and train there** | Port fire (Rothermel table, 16 directions, wind walk, spotting, crown proxy, water/dry-out, moisture), units (road graph, walk router, interception, statuses, claims), env, threat map, recorder, reward; train PPO through a Gym wrapper over TCP | ❌ **Not feasible before Nov 22.** D59 estimated it would roughly double the physics work; since then sim-v2 has grown (4b–4g). Every one of the 318 tests needs a C++ twin with exact parity (the `parity-port` work sim-v1 took). **Training speed:** PPO needs ≥ 75 decisions/s from ~14 parallel envs; 14 headless UE processes on a 16 GB laptop won't fit, and per-step TCP adds latency. **Two sources of truth** for the report, and the frozen test set results would not carry over (new simulator = new numbers). The audit history (§15 sanity tests, acceptance runs, val evals) would have to be redone |
| **C. "Convert the data"** | Unreal reads Python's tiles (`unreal/Wildfire/Tools/export_tile.py` exists) and Python's episode files | This is option A. Data conversion is easy; behaviour must stay in one place |

**What option B would do to our systems:**
- contract (`src/contract.py` ↔ `WfContract.h` at v1, so v2 would need porting);
- CI (the C++ compile check exists, the parity tests are skipped);
- hard rule 6 / D59 / D98 (team decisions to reverse with a §16 row);
- `PROJECT.md` §5/§10/§13;
- every how-it-works doc;
- the acceptance table;
- the report's method chapter;
- Antonios's web viewer (which would then have no physics source to replay unless UE also writes episode v2).

**Recommendation:** **keep the physics and training in Python** (no migration). If the team wants Unreal visuals, do option
A **after the freeze and after P0/P2 of the web viewer**, so there's one verified truth view first. Unreal should read the
same episode v2 files, with no physics in Unreal. Until then, Unreal stays frozen (D98). Reversing D59/D98 is a team
decision; it would cost the training and evaluation weeks.
