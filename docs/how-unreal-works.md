# How the Unreal Engine simulator works

> [!IMPORTANT]
> **Frozen at sim-v1 (team decision 2026-10-18, PROJECT.md §16 D59).** Python is the only simulator: all physics, training,
> testing and evaluation run in Python. This C++ core is no longer ported, `tests/test_ue_core.py` is skipped and CI only checks
> that it still compiles. Unreal is for demo and visualization: it replays Python episode files, and for the live demo Python
> streams frames over the TCP bridge (SIMV2_BRIEF Phase 7). The text below describes the sim-v1 port as it was built.

> Branch `feat/unreal-sim` · written 2026-10-16 · updated 2026-10-17 (object catalog, §5) · Unreal Engine **5.8** · contract **v1** · physics **sim-v1**
> Practical setup and run steps: [`unreal/README.md`](../unreal/README.md) · from a clean PC, step by step:
> [`unreal-setup-guide.md`](unreal-setup-guide.md). Spec: `PROJECT.md` §5. Python originals:
> [`how-fire-works.md`](how-fire-works.md), [`how-units-work.md`](how-units-work.md), [`how-env-works.md`](how-env-works.md).

## 1. What it is, in one paragraph

The wildfire environment now also runs in **Unreal Engine 5.8**. The physics we agreed on for sim-v1
(Rothermel 1972 spread, the ROS table, elliptical directional spread, the deterministic arrival-time
accumulator, burn-out rules, crown-fire proxy, spotting, D4 effective water, the daily moisture cycle,
the helicopter / crew / drone scripts, the threat map, the observation, the masks and the reward) was
**ported line by line to C++**. That C++ is compiled **inside Unreal** (plugin `WildfireCore`), where it
drives a 3D view of the Lebanese terrain, the fire and the units. The same C++ is also compiled **without
Unreal** (`unreal/core_build`) so that `pytest` can prove, cell by cell, that it is the same simulator as
the Python one. Python can drive either copy through one bridge protocol, so PPO can train or be watched
in Unreal with no change to the agent code.

## 1b. How to run it (short version — full guide in [`unreal/README.md`](../unreal/README.md))

One-time install (Windows): **Unreal Engine 5.8** from the Epic Games Launcher, and **Visual Studio 2022 17.14+**
(or 2026) with the "Game development with C++" workload and a Windows SDK ≥ 10.0.22621.

| I want to… | Command |
|---|---|
| check which Unreal install will be used | `uv run python scripts/run_unreal.py where` |
| compile the project | `uv run python scripts/run_unreal.py build` |
| watch the baselines fight the demo fires | `uv run python scripts/run_unreal.py game --windowed` |
| drive Unreal from Python (baseline, eval, trained agent) | `uv run python scripts/run_unreal.py game --bridge`, then `uv run python scripts/watch_in_unreal.py` (or `UnrealWildfireEnv(transport="tcp")` in your own code) |
| open it in the editor | `uv run python scripts/run_unreal.py editor` → **Play** |
| make a standalone `.exe` | `uv run python scripts/run_unreal.py package` |
| new demo scenarios after a config change | `uv run python scripts/export_ue_scenarios.py --seeds 0 1 2` |
| the same simulator without Unreal | `uv run python scripts/build_ue_core.py --test` · `UnrealWildfireEnv(transport="headless")` |

In-game keys: W/A/S/D pan · Q/E turn · R/F tilt · wheel zoom · T top view · Space pause · +/- speed · N next ·
B restart · P switch demo policy.

## 2. The layers

```text
 Python (unchanged)                         C++  (unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore)
 ─────────────────────────                  ─────────────────────────────────────────────────────────────────
 src/env/scenario.py  tiles, splits,        Private/Core/   ← pure C++17, no Unreal types, no exceptions/RTTI
 frozen test/val sets, map variation          WfContract.h      contract v1 mirror (3rd copy, test-checked)
        │                                      WfConfig.*        typed view of configs/*.yaml (sent as JSON)
 src/ue_bridge/setup.py  export_setup()        WfFirePhysics.*   Rothermel, ROS table, directional ROS, moisture, slope
        │  (episode setup JSON)                WfFireGrid.*      spread accumulator, burn-out, water, firebreaks, spotting
        ▼                                      WfRouting.*       truck Dijkstra (pathing.py) + threat map (threat.py)
 src/ue_bridge/remote_env.py                   WfUnits.*         helicopter / crew / drone scripts
   UnrealWildfireEnv (gym.Env)                 WfEnv.*           step loop, observation, masks, reward, info, recorder
        │                                      WfProtocol.*      bridge protocol + baselines 1 & 3
        │ transport.py                         WfJson.h, WfMath.h  JSON, NumPy-exact math helpers, seeded RNG
        ├── HeadlessTransport ─ stdin/out ──► unreal/core_build/server  wf_core_server(.exe)   (tests, fast runs)
        └── TcpTransport ───── 127.0.0.1:7777 ► Private/WildfireBridgeServer  (inside the Unreal game/editor)
                                              Public/WildfireSimActor   terrain, sun, minute queue, sync step, Demo/Bridge
                                              Private/View/             how each kind of object looks (section 5):
                                                WildfireVisualCatalog     reads Content/Visuals/objects.json
                                                WildfireCellObjects       trees, shrubs, houses (instanced; char on BURNED)
                                                WildfireUnitVisual        helicopter / engine / drone models + behaviour
                                                WildfireFireVisual        flames, smoke, fire light, pushed by the wind
                                                WildfireTerrain           the ground, drawn 4 x 4 finer than the cells
                                                WildfireShapeLibrary      shared meshes + one material per colour
 unreal/WildfireSim/Source/WildfireSim        game mode (spawns everything), orbit camera, HUD
```

**Rule of thumb:** physics lives only in `Private/Core`. Everything Unreal-specific (meshes, sockets,
camera, HUD, `Private/View`) only *reads* the environment. So when the physics changes, you change `src/fire/…` **and**
`Private/Core/…`, and the parity tests tell you whether the two still agree.

## 3. Why this design (decisions, all in `implementation-decisions.md` D21–D28)

| Choice | Why |
|---|---|
| Port the physics to C++ instead of embedding Python in Unreal | Unreal's Python plugin is editor-only (it does not run in a packaged game) and is too slow per cell; C++ is what Unreal runs. |
| Keep the core free of Unreal types | It must compile *outside* Unreal so it can be tested on any machine, against Python, by `pytest`. Unreal adds rendering only. |
| Python still samples scenarios | Tile loading, splits, map variation and the **frozen test/val sets** stay in exactly one place (`src/env/scenario.py`). Re-implementing them would risk a second, slightly different test set. Python exports the finished episode (window layers, scenario, bases, dip sites, water points, the per-cell ROS noise) as JSON. |
| Configs travel as JSON | `configs/*.yaml` stays the single source of truth; no number is hard-coded in C++ (CLAUDE.md rule 4). |
| Own RNG (xoshiro256**) instead of `<random>` | `<random>` distributions differ between MSVC (Unreal) and g++; ours gives identical draws everywhere. It cannot reproduce NumPy's draws, which is why the parity tests switch the random parts off (§6). |
| Binary payload for the 14×128×128 grid | ~0.9 MB per step; JSON text would be ~5× bigger and slower. |
| Scene built from C++ + engine content only | Binary `.umap`/`.uasset` files cannot be reviewed in a PR; the game mode spawns sun, sky, simulator and camera into the engine's empty `Entry` map. |
| Looks are data (`Content/Visuals/objects.json`) + one visual class per kind of thing (D28) | VisibleSim's split between a simulated block and its look: the view can change without touching the parity-tested physics, every look number sits in one reviewed text file, and new objects or real 3D models need no C++ (§5). |

## 4. One decision in C++, step by step

Identical order to `WildfireEnv.step` (`src/env/wildfire_env.py`):

1. **Orders.** `WildfireEnv::Step(action)` applies `(sector, mode)` per slot; masked modes fall back to the
   unit's stand-down mode (same as Python).
2. **Five physics minutes** (`PhysicsMinute`): weather (`UpdateConditions` recomputes the ROS field when the
   moisture class of the daily cycle or the wind changes) → every unit `Tick(1 min)` → `FireGrid::Step(1 min)`
   → crews caught? → value lost of newly BURNED cells → delayed ignitions → belief map → frame.
3. **Threat map** (`ThreatMap`, Dijkstra from all burning cells, horizon 360 min) and the noisy 1-h wind forecast.
4. **Reward** — outcomes only, value units, one divisor:
   `r = −(Σ value newly burned + 5000·crews caught + 1·heli flight min − 500·[fire out]) / 1000`.
5. **Observation** (`Observation`): the 14 channels in contract order + the 85-float status vector; **masks**
   (`ModeMasks`): helicopters HOLD-only at night, caught crews RETREAT-only, disabled drones RETURN-only.

### The fire physics, file by file

| Physics (sim-v1) | Python | C++ |
|---|---|---|
| Rothermel (1972) R0, φw, φs, live Mx (Albini 1976) — imperial units, ×0.3048 at the end | `src/fire/rothermel.py` | `WfFirePhysics.cpp` `Rothermel()` |
| ROS table per (fuel, moisture class, load multiplier) | `ros_field.py` `RosTable` | `RosTable` |
| Wind + slope as vectors, effective wind → Anderson (1983) L/B → ellipse to 8 neighbours (the frozen sim-v1 C++; Python uses 16 directions since S2); caps (tan θ ≤ 1, ROS ≤ 120 m/min) | `directional_ros` | `DirectionalRos()` |
| Crown proxy: forest + very dry + U10 ≥ 7 m/s → head ≥ 3.34 × FM10 (Rothermel 1991), embers ×2 | `RosTable.crown_*` | `RosTable::CrownRos/CrownConditions` |
| Daily moisture cycle (afternoon drier, night wetter) | `moisture.py` | `MoistureClassAt()` |
| Slope / aspect from the DEM (`np.gradient` edges) | `terrain.py` | `SlopeAndUpslope()` |
| Arrival-time accumulator, one front per direction, lead carry-over, adaptive sub-steps (Courant 1) | `spread.py` `_spread_substep`, `n_substeps` | `FireGrid::SpreadSubstep`, `NumSubsteps` |
| Burn-out: flaming time + nothing to push into + no WET neighbour, 360-min cap (D2, D1, D17) | same | same function |
| Spotting from flaming shrub/forest/village cells, 2–5 cells downwind | `_spotting` | `FireGrid::Spotting` |
| D4 effective water, WET cells dry out, firebreaks | `apply_water`, `_update_wet`, `make_firebreak` | same names |

**NumPy dtypes are reproduced on purpose.** Python stores grids as `float32` but computes in `float64`, and
NumPy 2 keeps a Python float + a float32 array in float32 (NEP 50). The C++ does the same casts in the same
places, e.g. `progress = float(double(old) + rate · double(float(dt) + lead))`. That is why whole episodes match
to the cell, not just "roughly".

### Units

`WfUnits.cpp` is a 1:1 port of `src/units/*.py`: the 1-minute time budget, the helicopter phase machine
(landed/flying/filling/dropping/refueling, refuel rule, night grounding, target "one cell ahead of the front"),
the crew (routed truck driving with Tobler slope speed, walking the last cells, LINE planning on the sector edge
facing the fire, ATTACK from hose reach, auto-refill, D15/D16 safest escape direction, caught check), and
the drone (lawnmower scan, hold, battery swap).

**A Python quirk was copied on purpose and is reported here:** `Unit.set_order` sets `order_changed = True`
when the order changes but nothing ever sets it back to `False` (and it starts `True`). So crews re-plan their
LINE and drones restart their lawnmower **every decision**, even for a repeated order. The C++ does the same
so the two simulators stay identical; whether this is intended is a question for the team (a fix would be a
sim-v2 physics change in both languages).

## 5. What Unreal shows, and how each object is built

### 5.1 The idea: a simulated thing and its look are two objects

We took the structure from **VisibleSim** (the FEMTO-ST modular-robot simulator, kept for reference in
`VisibleSim/`; GPL, so we copy its design, not its code). VisibleSim keeps every robot as two objects: a
`BuildingBlock` that *is* the robot (state, position, neighbours, clock) and a `GlBlock` that only knows how to
*draw* it. Each robot type has one shared `.obj` mesh (loaded once by an `ObjLoader`) and its own subclasses
(`Catoms3DBlock` / `Catoms3DGlBlock`…). The world changes a robot's look only through one call,
`World::updateGlData(block, colour | position)`. Scenarios are data (XML), not code.

| VisibleSim | Our Unreal simulator | Where |
|---|---|---|
| `BuildingBlock` (the robot: state, position) | the simulated cell / unit / wind (`wf::FireGrid`, `wf::Unit`, `MinuteFrame`) | `Private/Core` (unchanged, parity-tested) |
| `GlBlock` + per-type subclass | `UWildfireUnitVisual` + `UWildfireHelicopterVisual`, `UWildfireEngineVisual`, `UWildfireDroneVisual`; `UWildfireCellObjects`; `UWildfireFireVisual` | `Private/View` |
| `.obj`/`.mtl` per robot type, one `ObjLoader` | one **catalog entry** per object kind (`Content/Visuals/objects.json`), meshes and colours shared by `UWildfireShapeLibrary` | catalog + `WildfireShapeLibrary` |
| `Lattice` (cells and neighbours) | the 128 × 128 fire grid; objects are placed per cell from its land cover | `UWildfireCellObjects::Populate` |
| `World::updateGlData` (the only bridge) | the actor's once-a-minute sync: terrain colours, `CellObjects->ApplyCellStates`, `Fire->Update`, `UnitVisual->Apply(A, B, alpha)` | `AWildfireSimActor::Tick` |
| `BlockCodeBuilder` (type → code factory) | `UWildfireUnitVisual::Create` (unit type → visual class), the one place to register a new unit type | `WildfireUnitVisual.cpp` |
| XML scenario (`<world><blockList>…`) | episode setup JSON from Python (`export_ue_scenarios.py`) | `Content/Scenarios` |

Why this is the sustainable way: the physics never depends on the look (the parity tests stay valid whatever we
draw); every look number is **data** in one file (CLAUDE.md rule 4: no magic numbers in logic), checked by
`tests/test_ue_visuals.py`; adding a kind of tree or a new vehicle is a catalog edit, and a real 3D model can
replace a shape assembly later without touching the C++ (§5.4).

### 5.2 The catalog: every real-world object as shapes at true size

`unreal/WildfireSim/Content/Visuals/objects.json` (**view only** — the physics never reads it):

- `shapes` — names for the engine's basic meshes (`cube`, `sphere`, `cylinder`, `cone`; 1 m across, centred).
- `objects` — each object is a list of **parts**: `shape`, linear `color`, `center_m` and `size_m` in metres,
  optional `rotation_deg` `[pitch, yaw, roll]` and `group`. Frame: x = forward, y = right, z = up, origin = the
  point that touches the ground. `size_m` is in the shape's own axes before rotation (a cylinder's length is its z).
  `groups` are moving sub-assemblies (`pivot_m`, optional `spin_axis` + `spin_rpm`): rotors, propellers, the bucket.
  `burned` names the object that replaces it when its cell burns.
- `units` — which object draws each unit type, its true `length_m`, the drawn `display_length_m`, height above
  ground and nose pitch in cruise.
- `land_cover` — per ESA WorldCover code: ground colour, flame height, and which objects stand on each cell
  (`objects_per_cell`, weighted kinds, random `scale` range).
- `terrain` — how finely the ground is drawn (`vertices_per_cell`, `edge_jitter_cells`, `edge_softness_cells`,
  `detail_noise`) and the fire-state colours.
- `fire` — every flame / smoke / light number.

The objects (dimensions from public specifications; the matching sim numbers are in `configs/units.yaml`):

| Object | Real-world model | Built from |
|---|---|---|
| `pine_brutia` | Calabrian pine, the commonest tree of Lebanon's low/middle slopes (12 m ref.) | trunk + 2 stacked cones |
| `pine_pinea` | stone (umbrella) pine of the Metn/Chouf (12 m ref.) | tall trunk + flat wide crown |
| `oak_calliprinos` | Kermes/Palestine oak of the maquis-forest mosaic (7 m ref.) | short trunk + round crown |
| `cedar_libani` | Lebanon cedar (20 m ref.) | trunk + 3 flat foliage tiers + top cone |
| `maquis_shrub` | Calicotome/Cistus/Sarcopoterium clumps, 1–3 m | 2 overlapping spheres |
| `house_flat_roof` | village house, concrete/stone, flat roof, rooftop water tank (10 × 8 × 6 m) | walls, roof slab, tank, window |
| `house_tile_roof` | traditional sandstone house, red-tile pitched roof (11 × 8 m, ridge 9 m) | walls + a cube turned 45° as the roof |
| `snag`, `house_ruin` | what a burned tree / house leaves | black trunk + bare branches · low black walls + one gable |
| `helicopter_ab212` | Agusta-Bell 212 / Huey II: 17.4 m with rotors, 14.7 m two-blade rotor (324 rpm), 2.6 m tail rotor, 700 L Bambi bucket on a 15 m line | 16 parts, groups `main_rotor`, `tail_rotor`, `bucket` |
| `engine_4x4` | light 4×4 wildland engine (Unimog class), 6.9 × 2.4 × 3.0 m, 1,500 L | chassis, cab, windscreen, tank body, hose reel, light bar, 4 wheels |
| `quadcopter_m300` | Matrice 300-class scout drone: 0.81 × 0.67 m, 0.9 m diagonal, 0.53 m props | body, 2 diagonal arms, legs, gimbal, 4 propeller groups |

Forest cells mix the four trees 4 : 2 : 3 : 1 (4 per cell, scaled ×0.6–1.33); shrub cells get 3 clumps; village
cells 2 houses (3 flat-roof : 1 tile-roof). Units are modelled at true size but **drawn enlarged** (helicopter and
engine 40 m long, drone 20 m) because a 17 m helicopter is a few pixels on a 3.84 km map; `-WildfireTrueSize`
(or `bTrueSizeUnits`) shows them at true size. The colours stay red / yellow / blue so units read on screen.

![Chouf demo, T+337 min, fixed sun: mixed pine/oak/cedar forest, flat-roof and tile-roof villages, ruins and snags on the burned ground, the 4×4 engine attacking the flank, flames leaning downwind](figures/screens/unreal_objects.png)

*Demo scenario seed000 (Chouf), 2026-10-17, UE 5.8, 1600×900 window.*

![Fine terrain (D29): 7.5 m vertices, round colour blending and noise-bent boundaries — no 30 m pixels](figures/screens/unreal_terrain_fine.png)

### 5.3 What each visual does

- **Terrain** (`FWildfireTerrain`, D29): the simulator's cells are 30 m, but drawing each as one flat square
  looks like big pixels. The ground is drawn **4 × 4 times finer** (`terrain.vertices_per_cell`; a vertex every
  7.5 m, 263,000 vertices): heights follow a smooth bicubic curve through the cell-centre elevations (×1.5 for the
  view only); each fine vertex's colour is a blend of the **3 × 3 nearest cell centres weighted by round distance**
  (Gaussian, `edge_softness_cells` 0.3), so boundaries are curves, not squares; the sample point is first bent by
  a smooth noise (`edge_jitter_cells` 0.5) so forest edges and burn scars are irregular like real ones, and a
  ±7 % mottle (`detail_noise`) keeps a field from being one flat colour. Every colour still comes from the
  simulator's own cell (land cover ±15 % per cell; fire state on top — BURNING ember red, BURNED charcoal, WET
  blue, FIREBREAK brown): nothing is invented, only drawn finer. The mesh has one section per sector; each minute
  only sections within 3 cells of a cell that changed state are recoloured and re-uploaded. Map x = east → Unreal +X, y = south → Unreal +Y (Unreal is
  left-handed, so the map is *not* mirrored). Vertex colours are stored linearly (`bSRGBConversion = false`) and
  the camera has a fixed exposure (−2 EV) — without both the scene washes to white (D26).
- **Cell objects** (`UWildfireCellObjects`): every part of every kind is **one instanced mesh** (instance *k* of a
  kind is index *k* in each of its parts), so ~60,000 tree parts cost a few draw calls. Placement uses a fixed seed
  (same layout every time). When a cell turns BURNED, its objects are hidden and their `burned` kind is added at
  the same place, heading and size (trees → snags, houses → ruins, shrubs → nothing).
- **Units** (`UWildfireUnitVisual`): built once per unit from the catalog; every frame it gets this minute's and
  next minute's snapshot and places the model between them, facing the direction of travel. Type behaviour lives in
  the subclass: the **helicopter** flies 120 m above ground, dips its nose 8° while moving and turns its rotors
  while airborne (still when parked or grounded); the **engine** sits on the ground with its body tilted to the
  slope under its wheels (pitch and roll from the drawn terrain); the **drone** hovers at 80 m with four
  counter-rotating propellers (hidden in v1, drones disabled). Hidden: units far off the map, caught crews.
- **Fire** (`UWildfireFireVisual`): fire is a property of cells, not a shape, so it is redrawn from the BURNING
  cells: 3 glowing flame tongues per cell (additive `EmissiveMeshMaterial`), height by fuel (forest 22 m, shrub
  10 m, village 9 m, grass/crop 4 m), flickering; smoke puffs over the 16 largest burning sectors; orange point
  lights over the 6 largest. Flames and smoke are plain components, not instanced: these engine materials are not
  flagged for instanced meshes, and outside the editor Unreal silently replaces them with the default material.
- **Wind** (`FWildfireWind`): the simulator's 10 m wind for the minute on screen, turned into a "blows to" vector.
  Flames lean downwind in proportion to its speed (`lean_per_mps`, clamped to `lean_range`) and smoke drifts
  downwind with height (stronger wind = flatter plume). The HUD arrow shows the same wind.
- **Sun and sky** (actor): the sun follows the simulated local hour (rises 06:00 in the east, sets 19:30 in the
  west — view only); at night a dim bluish moonlight remains and the fire light dominates. Key **L** or
  `-WildfireFixedSun` = fixed afternoon sun. The sky's luminance is multiplied by 6 because the sun is only 8 lux.
- **HUD:** time, local hour, wind arrow, burned ha, value lost, return, and a label beside each unit with its
  status, order and water; markers for drops/sprays (blue), spot fires (orange), firebreaks (brown), caught crews
  (magenta). If the catalog cannot be read, the status line says so and the log names the problem.
- **Demo mode** (default): plays `Content/Scenarios/*.json` (from `scripts/export_ue_scenarios.py`, training
  tiles only) with the C++ ports of baseline 3 *nearest flames* or baseline 1 *do nothing* (key **P**).
- **Bridge mode** (`-WildfireBridge`): Python drives. Every reset/step request is answered immediately; the view
  plays the simulated minutes behind it (it keeps the latest 3 h if training runs faster than the view).

### 5.4 Adding or changing an object

| I want to… | Do this |
|---|---|
| make the ground finer or coarser | `terrain.vertices_per_cell` (1 = the old one-square-per-cell look, 4 default, up to 8; 8 = 4× the vertices) |
| change a colour, size or count | edit `objects.json`, run `pytest tests/test_ue_visuals.py`, restart the game (no compile) |
| add a tree species / house type | add an object under `objects` (with `burned`), list it under the land cover with a `weight` |
| use a real 3D model | import it into `Content/` (e.g. `/Game/Models/SM_AB212`) and use that path as a part's `shape`; leave out `color` to keep its own materials |
| add a unit type (contract change first) | catalog entry under `units` + a `UWildfireUnitVisual` subclass if it behaves differently + one `case` in `UWildfireUnitVisual::Create` |
| add a moving part | put the parts in a `group` with a `pivot_m` (and `spin_axis`/`spin_rpm` to spin it) |

## 6. How we know it is the same simulator (`tests/test_ue_core.py`)

| Test | What it proves |
|---|---|
| `test_cpp_contract_mirror_matches_python` | `WfContract.h` constants, cell states, channels, modes, statuses, names = `src/contract.py` |
| `test_cpp_self_tests_pass` | C++ self-tests (56 checks): all 7 fuel models within 15 % of Anderson (1982) (FM10 ≈ 7.9 ch/h), FM1 extinct at 12 %, daily cycle, symmetric no-wind spread, downwind head, firebreak holds, water delays, RNG |
| `test_reset_matches_python` | after reset: slope, aspect, ROS noise identical; ROS field within 1e-5 relative; threat, observation, masks equal |
| `test_whole_episode_matches_python_cell_by_cell` (3 cases) | **every decision of a whole 6-h episode**: same fire state (all 16,384 cells), reward (1e-9), burned ha, value lost, water, flight/crew minutes, unit status/order/position, observation, masks — incl. drones on, a wind shift and two simultaneous fires |
| `test_same_seed_gives_identical_episode_in_cpp` | with all random parts ON, a seed reproduces the episode |
| `test_cpp_episode_file_rebuilds_the_final_state` | the C++ recorder writes a valid §10.2 episode file (sparse diffs replay to the final state; the web viewer can play it) |
| `test_unreal_env_passes_gymnasium_checker` | `UnrealWildfireEnv` is a valid Gymnasium env |
| `test_cpp_baselines_match_python_baselines` | the demo-mode policies are the real baselines 1 and 3 |
| `test_tcp_transport_speaks_the_bridge_protocol` | the Python TCP client (used for Unreal) frames messages correctly |
| `test_demo_scenarios_play_in_the_cpp_core` | every committed demo scenario loads and runs to the end |

**What "deterministic mode" switches off:** only the three random draws whose generator differs —
spotting, the helicopter's aiming error and the forecast noise. The per-cell ROS noise *is* kept (Python
draws it and exports it). Measured on 2026-10-16: 0 differing cells in 15 full episodes (5 synthetic + 10 on
the Chouf and Akkar training tiles, nearest-flames and random policies, drones on); ROS field max relative
difference 5 × 10⁻⁷ (float32 rounding of `sin`/`cos`).

**With the random parts on**, the two simulators draw *different* random numbers, so individual episodes
differ the way two seeds differ. Equal *distributions* (not equal episodes) are the claim there.

### Speed (2026-10-16, laptop i5-13420H, 1 process, `-O3` MinGW g++ 16.2)

| | decisions / s |
|---|---|
| C++ core, do-nothing, real tiles (`wf_core_server --play`) | 276 – 384 |
| C++ core, nearest flames (crew routing every minute) | 130 – 169 |
| C++ via the bridge from Python, incl. 0.9 MB obs transfer + Python baseline | ≈ 140 – 200 |
| Python `WildfireEnv`, same episodes | ≈ 37 – 80 |

Budget (`PROJECT.md` §15): full env ≥ 50 decisions/s per process — met by both; the C++ path is 2–5× faster.

## 7. What is verified and what is not

- **Verified here:** every line under `Private/Core` (it is the code the tests build and run, with Unreal's
  constraints: `-fno-exceptions -fno-rtti -Wshadow -Werror`), the protocol, the Python bridge, the demo scenarios.
- **Built and run (2026-10-17, UE 5.8 + VS 2022 17.14, i7-13650HX / RTX 4050):** the Unreal project compiles with
  0 errors / 0 warnings and Demo mode runs all 3 scenarios at ~65 fps (1600×900) with the full view above.
- **Not yet verified:** Bridge mode end to end (`watch_in_unreal.py`) and packaging. The view loads engine content
  by path (`/Engine/BasicShapes`, `/Engine/EngineDebugMaterials/*`, `/Engine/EngineMaterials/EmissiveMeshMaterial`);
  a packaged build may need these listed in the cook settings — check on the first `run_unreal.py package`.

## 8. Changing things

- **A number** in `configs/*.yaml`: nothing to do in C++ (it arrives as JSON). Re-export demo scenarios.
- **Physics** in `src/fire`, `src/units` or `src/env`: make the same change in `Private/Core`, run
  `uv run python scripts/build_ue_core.py --test` and `pytest tests/test_ue_core.py`. A parity failure means the
  two simulators no longer agree — fix it before merging (it is a sim-version change for both).
- **Contract** (`/contract-change`): also update `WfContract.h`; `test_cpp_contract_mirror_matches_python` fails until you do.
- **The look of something** (tree, house, vehicle, flame, colour): `Content/Visuals/objects.json` (§5.4); no
  physics, observation or contract change. `pytest tests/test_ue_visuals.py` checks the file.
