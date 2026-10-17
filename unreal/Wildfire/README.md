# Wildfire Containment Simulator (Unreal Engine 5.8)

An RL **commander** sends 2 water-bombing helicopters, 2 engine crews and 2 scout drones to contain a
wildfire on **real Lebanese terrain** (Copernicus DEM + ESA WorldCover). The fire spreads by
**Rothermel (1972)**. The commander is tested against dispatch rules. COE550 Reinforcement Learning,
LAU, Fall 2026. The spec is `PROJECT.md` §5 of the course repo (contract v1, frozen 2026-10-13).

This project is a fresh build of that spec in Unreal, using the engine's own tools: C++ modules,
a World Subsystem, Developer Settings, Enhanced Input, Slate, SunPosition, GeoReferencing,
Procedural Mesh, instanced meshes, editor Python for asset authoring, the Automation test framework
and commandlets.

**Where it lives.** The working project is `Documents/Unreal Projects/Wildfire` (its own git history).
A copy of its source is kept in the course repo at `unreal/Wildfire/` (GitHub `ajsaliba/Wildfire-Multi-Agent`),
refreshed with `scripts/sync_unreal_project.py` from the course repo. What changed and when: [`CHANGELOG.md`](CHANGELOG.md).
Every choice made where the spec was silent: [`docs/DECISIONS.md`](docs/DECISIONS.md).

---

## 1. First-time setup (Windows)

| Step | What | Check |
|---|---|---|
| 1 | **Unreal Engine 5.8** from the Epic Games Launcher (Library → + → 5.8 → Install, ~40–60 GB). Default folder `C:\Program Files\Epic Games\UE_5.8` | `UnrealEditor.exe` exists under `Engine\Binaries\Win64` |
| 2 | **Visual Studio 2022 17.14+** with workload *Game development with C++*, MSVC v143, Windows 11 SDK 10.0.22621+ (the `.vsconfig` file lists them: VS Installer → More → Import configuration) | `Build.bat` below runs |
| 3 | **Map tiles.** `Data/Tiles/` is not in git: it is generated from the course repo's `data/maps`. From the course repo root: `uv run --no-sync python unreal/Wildfire/Tools/export_tile.py --repo .` (for the copy in the repo) or `... python "<project>/Tools/export_tile.py" --repo .` (for the working project) | 5 folders in `Data/Tiles/`, each with `tile.json` + 6 `.bin` files |
| 4 | **Build** the C++ (editor closed) | `Result: Succeeded` |
| 5 | **Assets** (only if `Content/Wildfire` is missing, or after editing `Tools/build_assets.py`) | log ends with `WILDFIRE ASSETS BUILT` |

In the commands below, `UE` = `C:\Program Files\Epic Games\UE_5.8\Engine` and `<project>` = the folder holding
`Wildfire.uproject`. Run them from **PowerShell or cmd** (Git Bash mangles the quoted `-Project=` path for `Build.bat`).

```powershell
# 4. build (about 2.5 min incremental; a first build of both modules takes much longer on 8 GB RAM)
& "$UE\Build\BatchFiles\Build.bat" WildfireEditor Win64 Development "-Project=<project>\Wildfire.uproject" -WaitMutex

# 5. materials + level from code
& "$UE\Binaries\Win64\UnrealEditor-Cmd.exe" "<project>\Wildfire.uproject" "-ExecutePythonScript=<project>\Tools\build_assets.py" -unattended -nullrhi -nosplash
```

A running editor or game blocks the build (Live Coding holds the DLLs): close it first.

## 2. Run it

| What | How |
|---|---|
| **Watch it** (editor) | open `Wildfire.uproject`, press **Play** |
| **Watch it** (game window) | `UnrealEditor.exe <project>\Wildfire.uproject -game -windowed -ResX=1600 -ResY=900 -WildfireTile=chouf_01 -WildfireSeed=7 -WildfireCommander=protect_assets` |
| **Tests** (16) | `UnrealEditor-Cmd.exe <project>\Wildfire.uproject "-ExecCmds=Automation RunTests Wildfire;Quit" -unattended -nullrhi -nosplash -stdout` → look for `Test Completed. Result={Success}` |
| **Training server** | `UnrealEditor-Cmd.exe <project>\Wildfire.uproject -run=WildfireServer -port=7777`, then `UnrealWildfireEnv` from `Tools/wildfire_client.py` |
| **Evaluate baselines** | `UnrealEditor-Cmd.exe <project>\Wildfire.uproject -run=WildfireEval -split=val -episodes=20` → `Saved/Eval/<run_id>/` |
| **Speed benchmark** | `UnrealEditor-Cmd.exe <project>\Wildfire.uproject -run=WildfireEval -benchmark` |
| **Python check** of a running server | `uv run --no-sync python Tools/wildfire_client.py --check` (one episode) · `--bench 200` · `--parallel 10 --bench 200` · `--live --seed 4` (drives the open viewer) |
| **Re-export tiles** | `uv run --no-sync python Tools/export_tile.py --repo <course repo>` |

`UnrealEditor.exe` (the window) returns to the shell at once; in PowerShell use
`Start-Process <exe> -ArgumentList "..." -Wait` when a script must wait for it to close.

### Using it from Python (RL)

```python
from wildfire_client import UnrealWildfireEnv  # Tools/wildfire_client.py, needs only numpy

env = UnrealWildfireEnv(port=7777)  # a WildfireServer or the open viewer
obs, info = env.reset(seed=3, options={"tile": "chouf_01", "variation": 0})
action, _ = model.predict(obs, action_masks=env.action_masks())  # e.g. MaskablePPO
obs, reward, terminated, truncated, info = env.step(action)
```

Same observation (`grid` 14×128×128, `vec` 85), action (MultiDiscrete, masked) and reward as `src/contract.py`.
One server process serves many envs (one thread per connection), so ten `SubprocVecEnv` workers share one process.

### Viewer command-line switches

| Switch | Meaning | Default |
|---|---|---|
| `-WildfireTile=chouf_01` | tile id from `Data/Tiles` (`synthetic` = generated map). Test tiles are refused | Project Settings → Wildfire → Simulation (`chouf_01`) |
| `-WildfireSeed=7` | scenario seed (same seed = same episode) | 7 |
| `-WildfireHour=14` | local time of the first decision, hours | sampled |
| `-WildfireWind=8` · `-WildfireWindFrom=250` | 10-m wind speed (m/s) · direction it blows **from** (°) | sampled |
| `-WildfireMoisture=1` | 1 very dry · 2 dry · 3 moderate | sampled |
| `-WildfireCommander=nearest_flames` | `do_nothing`, `random`, `nearest_flames`, `head_fire_first`, `protect_assets`, `external` (Python drives), `manual` | nearest flames |
| `-WildfireSpeed=4` | simulated minutes per real second | settings |
| `-WildfireCamDist=2600` | start camera distance, m | 2600 |
| `-WildfireFollow=1` | start following unit slot 1–6 | free camera |
| `-WildfireNoHelp` | hide the help panel | shown |
| `-WildfireShots=3` · `-WildfireShotEvery=15` | automated visual check: N screenshots every S seconds to `Saved/Screenshots/`, then quit; keyboard and mouse are ignored meanwhile | off |

### Controls

**H** help · **Space** pause · **N** one decision · **+/-** speed · **R** new seed · **C** commander ·
**T** threat map · **G** sectors · **X** wind shift · **P** save episode · **Ctrl+click** start a fire ·
**WASD**/wheel/**Q**/**E**/right-drag camera · **F** frame the fire · **1–6** follow a unit · **Esc** free camera.

Every number (physics and view) is in **Project Settings → Wildfire** (Simulation, Visuals), saved in
`Config/DefaultGame.ini`. View settings include the exposure range and night bias (D54), vegetation density,
flame counts and the sun date.

## 3. How it is built

```text
Source/WildfireSim/   the simulation: no rendering, also runs headless
  WildfireContract.h        contract v1: 30 m cells, 128x128 window, 64 sectors, cell states, channels, modes
  WildfireConfig.h          every number (fire.yaml, units.yaml, scenario.yaml, reward.yaml), tagged SOURCED / ASSUMPTION
  WildfireSimSettings.h     Project Settings > Wildfire > Simulation (saved in Config/DefaultGame.ini)
  Fire/Rothermel            Rothermel 1972 + Albini 1976, wind/slope vector sum, Anderson 1983 ellipse
  Fire/FireGrid             cell states, arrival-time spread, burn-out, water, firebreaks, spotting, crown proxy
  Map/WildfireTerrain       tiles (Data/Tiles), synthetic maps, land cover -> fuel, slope, map variation
  Units/                    helicopter, engine crew, drone scripts; A* truck routing (Tobler)
  Env/WildfireSimulation    reset/step, observation (14x128x128 + 85), action mask, reward, terminated vs truncated
  Env/WildfireScenario      per-episode sampling (§5.7); test tiles refused unless allowed
  Env/ThreatMap             channel 9: Dijkstra arrival time with the fire's own spread rates
  Env/EpisodeRecorder       the §10.2 episode file for the web viewer
  Commanders/               baselines 1-5 (do nothing, random, nearest flames, head fire first, protect assets)
  Bridge/                   localhost TCP bridge to Python (headless sessions or the live viewer)
  Commandlets/              WildfireServer (training), WildfireEval (baselines, CIs, benchmark)
  WildfireSimSubsystem      runs an episode in real time for the viewer
  Tests/                    automation tests: §15 sanity tests + Rothermel vs Anderson 1982

Source/Wildfire/      what you see (never changes physics)
  WildfireWorld             builds and updates the view from the subsystem's events
  WildfireViewFrame         sim metres <-> world cm; ground height, and the drawn surface beyond the tile (SurfaceZ)
  WildfireTerrainComponent  terrain mesh of the whole tile + 12 km of hills; StateTex/OverlayTex drive the terrain material
  WildfireVegetationComponent  instanced pines, cedars, oaks, maquis, olive trees, houses; burn states
  WildfireFireComponent     pooled flame cards, smoke puffs, fire lights
  WildfireSkyComponent      real sun position (SunPosition plugin) for the tile and the simulated hour; daylight 0-1
  WildfireUnitActor         AB 212 + Bambi bucket, 4x4 engine, quadcopter; drops and hose sprays
  WildfireMeshKit           procedural true-scale meshes (replace with assets in Project Settings > Visuals)
  WildfireCameraPawn        command camera: orbit/pan/zoom, follow a unit, exposure range and night bias
  PlayerController / HUD (Slate) / GameMode (start-up switches, automated screenshots)

Tools/   build_assets.py (materials + level), export_tile.py (repo tiles -> Data/Tiles), wildfire_client.py (Gymnasium env)
Data/Tiles/   5 real tiles (generated, not in git): chouf_01, akkar_01 (train) · bentael_01 (val) · damour_test, horsh_ehden_test (TEST, frozen)
Content/      SimBlank template (sky level) + Wildfire materials and level, all made by Tools/build_assets.py
```

### The rules this code keeps

* **Contract v1 is frozen.** Shapes, channel order, slots, modes, reward terms and episode format
  match `src/contract.py`, so a policy trained on either simulator runs on the other.
  `Wildfire.Contract.*` tests check this.
* **Outcomes only.** The reward is `-(value lost + 5000 x crews caught + 1 x heli flight min - 500 x fire out) / 1000`,
  per decision, with nothing for activity. At the 6 h limit `truncated=True`, never `terminated`.
* **No hidden numbers.** Every number lives in `FWildfireConfig`, and each assumption is tagged in
  its tooltip. A changed number is one line in `Config/DefaultGame.ini`.
* **Frozen test set.** Tiles with split `test` are refused unless a request sets
  `bAllowTestTiles` (`-allowtest` for `WildfireEval`). Splits come from the course repo's `configs/tiles.yaml`.
* **Reproducible.** The same request and seed give the same episode (test). `WildfireEval` writes the
  config hash, seeds, git commit and machine next to the results.
* **The view never changes the physics.** Everything in `Source/Wildfire` only reads the simulation.

### Time and space

* World: 1 uu = 1 cm, **+X east, +Y south, +Z up**, with the window's top-left corner at the origin.
  This is the episode-file frame scaled by 100. GeoReferencing (flat planet, UTM 36N) converts any point to lat/lon.
* An episode starts at the **alarm**. The fire was lit 10–20 min earlier and spread unattended until then.
  Then 72 decisions of 5 physics minutes each.

## 4. Verified (2026-10-17, i5-13420H, 8 GB RAM, RTX 3050 6 GB laptop)

* **16 automation tests pass.** Rothermel vs Anderson (1982): error 0.3–9.6 % (limit 15 %). Crown head
  27.7 m/min at 10 m/s. Helicopter cycle 4.00 min = 2·d/v + fill + drop. Same seed gives the same
  episode (also through the bridge). Crews keep clear of an 8 m/s very-dry fire.
* **Speed (§15 budgets):**

  | Budget | Required | Measured |
  |---|---|---|
  | Fire only, 128×128 | ≥ 1,000 steps/s | 11,427 steps/s |
  | Full env, 1 thread | ≥ 50 decisions/s | 780 decisions/s |
  | Python over TCP, 1 client | — | 199 decisions/s |
  | 10 parallel envs on one server | ≥ 300 decisions/s | **854 decisions/s** |
* **Viewer:** 70–88 fps at 1600×900. The Chouf tile draws 123k trees and houses, with a 12 km terrain skirt.
  After the D53–D57 view pass (1280×720): 82–97 fps following a helicopter or over the fire, 55 fps in a 9 km wide view.
  Checked by screenshots: day follow camera over the hills beyond the tile, 9 km overview, moonlit night at 22:00.
* **Baselines**, train tiles, seeds 100–119, no map variation (`-run=WildfireEval -split=train -episodes=20`):
  protect-assets loses the least value (5,914 ± 5,575), then nearest-flames (6,072), head-fire-first (6,180),
  do-nothing (6,866) and random (6,930). Each scripted baseline puts out 5–6 of 20 fires; do-nothing and
  random put out none. The CIs overlap heavily: 20 episodes is too few to separate them.
* **Crew safety:** 1 crew caught in 200 crew-episodes, by an ember landing on its truck while driving (a
  real, unpredictable hazard; kept). Before the LCES rules (D48), both crews were caught in one 8 m/s run.

## 5. Known limits

* Not parity-tested against the Python `WildfireEnv` (a different implementation of the same spec): compare the
  two on the frozen val set before mixing their results.
* Meshes are procedural placeholders (true size, simple shapes); swap real assets in Project Settings → Visuals.
* The ground beyond the tile is generic (no real DEM there): it only gives the helicopters' trips to the helibase
  and dip site something to fly over.
