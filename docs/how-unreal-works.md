# How the Unreal Engine simulator works

> Branch `feat/unreal-sim` · written 2026-10-16 · Unreal Engine **5.8** · contract **v1** · physics **sim-v1**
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
                                              Public/WildfireSimActor   terrain mesh, fire colours, units, Demo/Bridge
 unreal/WildfireSim/Source/WildfireSim        game mode (spawns everything), orbit camera, HUD
```

**Rule of thumb:** physics lives only in `Private/Core`. Everything Unreal-specific (meshes, sockets,
camera, HUD) only *reads* the environment. So when the physics changes, you change `src/fire/…` **and**
`Private/Core/…`, and the parity tests tell you whether the two still agree.

## 3. Why this design (decisions, all in `implementation-decisions.md` D21–D25)

| Choice | Why |
|---|---|
| Port the physics to C++ instead of embedding Python in Unreal | Unreal's Python plugin is editor-only (it does not run in a packaged game) and is too slow per cell; C++ is what Unreal runs. |
| Keep the core free of Unreal types | It must compile *outside* Unreal so it can be tested on any machine, against Python, by `pytest`. Unreal adds rendering only. |
| Python still samples scenarios | Tile loading, splits, map variation and the **frozen test/val sets** stay in exactly one place (`src/env/scenario.py`). Re-implementing them would risk a second, slightly different test set. Python exports the finished episode (window layers, scenario, bases, dip sites, water points, the per-cell ROS noise) as JSON. |
| Configs travel as JSON | `configs/*.yaml` stays the single source of truth; no number is hard-coded in C++ (CLAUDE.md rule 4). |
| Own RNG (xoshiro256**) instead of `<random>` | `<random>` distributions differ between MSVC (Unreal) and g++; ours gives identical draws everywhere. It cannot reproduce NumPy's draws, which is why the parity tests switch the random parts off (§6). |
| Binary payload for the 14×128×128 grid | ~0.9 MB per step; JSON text would be ~5× bigger and slower. |
| Scene built from C++ + engine content only | Binary `.umap`/`.uasset` files cannot be reviewed in a PR; the game mode spawns sun, sky, simulator and camera into the engine's empty `Entry` map. |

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
| Wind + slope as vectors, effective wind → Anderson (1983) L/B → ellipse to 8 neighbours; caps (tan θ ≤ 1, ROS ≤ 120 m/min) | `directional_ros` | `DirectionalRos()` |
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

## 5. What Unreal shows

`AWildfireSimActor` (placed automatically by `AWildfireGameMode`):

- **Terrain:** one quad per 30 m cell from the window's DEM (heights exaggerated ×1.5 for the view only),
  coloured by land cover and hillshaded from the north-west; fire state on top — BURNING flickers orange/yellow,
  BURNED is charcoal, WET is blue, FIREBREAK is brown. Map x = east → Unreal +X, y = south → Unreal +Y
  (Unreal is left-handed, so the map is *not* mirrored).
- **Units:** red cones = helicopters (120 m above ground), yellow cubes = engine crews, blue spheres = drones
  (hidden in v1, disabled). Drawn 40 m wide so they stay visible over 3.84 km (`UnitSizeM`); positions are
  interpolated between the 1-minute frames.
- **HUD:** time, local hour, wind arrow, burned ha, value lost, return, and a label beside each unit with its
  status, order and water; markers for drops/sprays (blue), spot fires (orange), firebreaks (brown), caught crews (magenta).
- **Demo mode** (default): plays `Content/Scenarios/*.json` (from `scripts/export_ue_scenarios.py`, training
  tiles only) with the C++ ports of baseline 3 *nearest flames* or baseline 1 *do nothing* (key **P**).
- **Bridge mode** (`-WildfireBridge`): Python drives. Every reset/step request is answered immediately; the view
  plays the simulated minutes behind it (it keeps the latest 3 h if training runs faster than the view).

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
- **Not verified on this laptop:** compiling and running the Unreal project itself (`Public/`, `Private/Wildfire*.cpp`,
  `Source/WildfireSim/`). Unreal Engine 5.8 and Visual Studio are not installed here and the >40 GB download was
  not possible on this network. That code uses only documented UE 5.8 APIs (checked against the 5.8 API
  reference: `UProceduralMeshComponent::CreateMeshSection_LinearColor/UpdateMeshSection_LinearColor`,
  `FTcpSocketBuilder`) and engine content (`/Engine/BasicShapes`, `/Engine/EngineDebugMaterials/VertexColorMaterial`),
  but **the first build on a machine with Unreal must be done and checked by a person** (`unreal/README.md` §4).

## 8. Changing things

- **A number** in `configs/*.yaml`: nothing to do in C++ (it arrives as JSON). Re-export demo scenarios.
- **Physics** in `src/fire`, `src/units` or `src/env`: make the same change in `Private/Core`, run
  `uv run python scripts/build_ue_core.py --test` and `pytest tests/test_ue_core.py`. A parity failure means the
  two simulators no longer agree — fix it before merging (it is a sim-version change for both).
- **Contract** (`/contract-change`): also update `WfContract.h`; `test_cpp_contract_mirror_matches_python` fails until you do.
