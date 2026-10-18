# Wildfire simulator in Unreal Engine 5.8 — how to run it

> [!IMPORTANT]
> **Team decision 2026-10-18 (PROJECT.md §16 D59): Python is the only simulator.** All physics, training, testing and evaluation run
> in Python; Unreal is for demo and visualization only. `WildfireCore` below is **frozen at sim-v1** (no more C++ ports;
> `tests/test_ue_core.py` is skipped; CI only checks that the core compiles). From sim-v2 on, Unreal replays Python episode files and,
> for the live demo, draws frames that Python streams over the TCP bridge (`docs/audit/SIMV2_BRIEF.md` Phase 7). The standalone
> `Wildfire/` physics is retired (S1).

> **Two Unreal projects live in this folder.**
>
> | Folder | What | Guide |
> |---|---|---|
> | `WildfireSim/` + `core_build/` | **port** of the Python simulator (sim-v1) as a plugin, parity-tested against `src/` (`tests/test_ue_core.py`) | this file |
> | `Wildfire/` | **standalone** simulator written fresh in C++ from `PROJECT.md` §5 (own physics, env, baselines 1–5, TCP bridge, 16 automation tests, viewer). Copied here from `Documents/Unreal Projects/Wildfire` by `scripts/sync_unreal_project.py` | [`Wildfire/README.md`](Wildfire/README.md), [`Wildfire/CHANGELOG.md`](Wildfire/CHANGELOG.md) |
>
> Both keep contract v1, so a policy trained on one runs on the other. They are not parity-tested against each other.

The contract-v1 wildfire environment (sim-v1 physics) as an Unreal Engine 5.8 project, plus a build of the
same simulation core that runs **without** Unreal. How it works and how it was verified:
[`docs/how-unreal-works.md`](../docs/how-unreal-works.md). First time on a new PC? Follow the step-by-step
install + build + launch guide: [`docs/unreal-setup-guide.md`](../docs/unreal-setup-guide.md).

**Quick start (Unreal installed):**

```bash
uv run python scripts/run_unreal.py game --windowed        # build + run, Demo mode (baselines fight scenario fires)
uv run python scripts/run_unreal.py game --bridge          # build + run, waiting for Python on 127.0.0.1:7777
uv run python scripts/watch_in_unreal.py                   # ... then drive it from Python with a baseline
```

**Quick start (no Unreal):**

```bash
uv run python scripts/build_ue_core.py --test              # build the C++ core + run its self-tests
uv run python scripts/watch_in_unreal.py --transport headless
```

---

## 0. What is in this folder

```text
unreal/
  WildfireSim/                     the Unreal project (open WildfireSim.uproject)
    WildfireSim.uproject           engine 5.8, module WildfireSim, plugins ProceduralMeshComponent + WildfireCore
    Config/                        default map = engine Entry map, game mode, packaging rules
    Content/Scenarios/*.json       demo episodes (scripts/export_ue_scenarios.py, training tiles only)
    Source/WildfireSim/            game mode (builds the scene), orbit camera, HUD
    Plugins/WildfireCore/          the simulator plugin
      Source/WildfireCore/Private/Core/   pure C++ physics + env + protocol (shared with core_build, tested)
      Source/WildfireCore/Private/        TCP bridge, AWildfireSimActor implementation
      Source/WildfireCore/Public/         AWildfireSimActor (terrain, fire, units, Demo/Bridge modes)
  core_build/                      CMake build of Private/Core without Unreal
    server/main.cpp                wf_core_server (bridge over stdin/stdout, or --play a scenario)
    tests/core_tests.cpp           C++ self-tests
```

There are no binary `.uasset`/`.umap` files: the game mode spawns everything from C++ into the engine's empty
`Entry` map, using engine content only (`/Engine/BasicShapes`, `/Engine/EngineDebugMaterials/VertexColorMaterial`).

## 1. Install once (Windows)

1. **Epic Games Launcher** → Unreal Engine → Library → **+** → Engine version **5.8** → Install
   (default folder `C:\Program Files\Epic Games\UE_5.8`; ~40–60 GB). Other folder? set `UE_ROOT` or pass `--engine`.
2. **Visual Studio 2022 v17.14+** (2026 recommended) — workload **"Game development with C++"**, plus in
   *Individual components*: MSVC v143 (≥ 14.38), **Windows 11 SDK 10.0.22621 or newer**, .NET (UE 5.8 release notes).
   Visual Studio Build Tools with the same components also works.
3. Python side, as for the rest of the repo: `uv sync` (the bridge needs only the core packages).

Check: `uv run python scripts/run_unreal.py where` prints the engine and project paths it will use.

## 2. Build

```bash
uv run python scripts/run_unreal.py build
```

This runs `<UE>\Engine\Build\BatchFiles\Build.bat WildfireSimEditor Win64 Development -Project=<…>\WildfireSim.uproject`.
Equivalent by hand: double-click `WildfireSim.uproject` → "missing modules, rebuild now?" → **Yes**; or right-click the
`.uproject` → *Generate Visual Studio project files*, open `WildfireSim.sln`, build **Development Editor | Win64**.
Build output (`Binaries/`, `Intermediate/`, `Saved/`) is git-ignored.

## 3. Run

### 3a. Demo mode — nothing else needed

```bash
uv run python scripts/run_unreal.py game --windowed --speed 10
```

(= `UnrealEditor.exe <…>\WildfireSim.uproject -game -windowed -ResX=1600 -ResY=900 -WildfireSpeed=10`)

The scenarios in `Content/Scenarios/` play one after another, commanded by the C++ port of **baseline 3 "nearest
flames"** (press **P** for baseline 1 "do nothing"). Each runs to the fire going out or the 6 h limit, shows the
result for 6 s, then the next one starts. More or other scenarios:
`uv run python scripts/export_ue_scenarios.py --seeds 0 1 2 3 4` (training split only; re-run after config changes).

### 3b. Bridge mode — Python drives (baselines, evaluation, a trained agent)

```bash
uv run python scripts/run_unreal.py game --bridge --port 7777      # 1) Unreal waits: HUD "waiting for Python"
uv run python scripts/watch_in_unreal.py --policy nearest --episodes 3   # 2) Python plays; Unreal shows it
```

Your own code (e.g. a trained MaskablePPO policy) — same API as `WildfireEnv`:

```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="tcp", port=7777)        # scenarios sampled in Python (train split by default)
obs, info = env.reset(seed=0)                             # options={"spec": ...} works like WildfireEnv
action, _ = model.predict(obs, action_masks=env.action_masks())
obs, reward, terminated, truncated, info = env.step(action)
```

Unreal answers every request immediately and plays the simulated minutes behind it at `--speed`; if Python is
faster than the view (training), the view skips ahead and always shows the latest 3 hours of simulated time.
`--record DIR` on `watch_in_unreal.py` also saves the episodes for the web viewer (`npm --prefix web run dev`).
Only one Python client at a time; the bridge listens on 127.0.0.1 only.

### 3c. From the editor

```bash
uv run python scripts/run_unreal.py editor
```

Press **Play** (Alt+P). Demo mode by default. For Bridge mode in the editor: drag a **WildfireSimActor** into the
level (Place Actors → search "WildfireSim"), set **Mode = Bridge** in its Details panel, press Play. Every option is
on that actor: `BridgePort`, `MinutesPerSecond`, `DemoPolicy`, `ScenarioFolder`, `VerticalExaggeration` (view only),
`VisualCatalogFile` and `bTrueSizeUnits` (view only), `MaxBridgeRequestsPerFrame`. How every object looks (trees,
houses, helicopter, engine, drone, flames) is not on the actor: it is data in `Content/Visuals/objects.json` (§3e).

### 3d. Standalone package (no editor needed on the target PC)

```bash
uv run python scripts/run_unreal.py package        # RunUAT BuildCookRun → unreal/Packaged/Windows/WildfireSim.exe
unreal\Packaged\Windows\WildfireSim.exe -windowed -ResX=1600 -ResY=900                 # Demo
unreal\Packaged\Windows\WildfireSim.exe -WildfireBridge -WildfirePort=7777             # Bridge
```

### Command-line switches (game, editor `-game`, packaged exe)

| Switch | Meaning |
|---|---|
| `-WildfireBridge` | Bridge mode instead of Demo |
| `-WildfirePort=7777` | bridge port (127.0.0.1) |
| `-WildfireSpeed=10` | simulated minutes shown per real second (keys **+/-** change it live) |
| `-WildfireExposure=-2` | manual exposure bias in EV stops (higher = brighter); default −2 |
| `-WildfireFixedSun` | fixed afternoon sun instead of following the simulated hour (key **L** toggles) |
| `-WildfireTrueSize` | draw units at true size (17 m helicopter) instead of the enlarged display length |

### Controls

**W/A/S/D** pan · **Q/E** turn · **R/F** tilt · **mouse wheel** or **Z/X** zoom · **right-drag** orbit · **T** top view (north up) ·
**Space** pause · **+/-** speed ×2 / ÷2 · **N** next scenario · **B** restart · **P** switch demo policy · **L** day/night on/off.

### What you see

Terrain = the 128 × 128 window (3.84 km, 30 m cells), heights ×1.5 for the view, drawn 4 × 4 finer than the cells
(7.5 m) with smooth hills and natural, irregular boundaries (`terrain` block of `objects.json`). Colours: dark green forest,
olive maquis, yellow grass, light green crops, grey-brown villages, blue water; **ember red under flames = burning**,
**charcoal = burned**, **blue tint = wet**, **brown = firebreak**. On the cells: Calabrian and stone pines, oaks and
cedars in forest, maquis clumps in shrubland, flat-roof and red-tile houses in villages; burned trees become black
snags and houses ruins. Flames lean and smoke drifts with the wind. Units: red **AB 212 helicopter** with a Bambi
bucket on a longline, yellow **4×4 engine**, blue **quadcopter** (drones are disabled in v1), drawn enlarged
(`-WildfireTrueSize` for true size). HUD: time, local hour, wind (arrow points where the wind blows to), burned ha, value lost,
return, a label per unit (status, order, water) and markers: blue = drop/spray, orange = spot fire, brown = firebreak,
magenta = crew caught.

### 3e. Changing how things look (no compile)

Every object is described in `unreal/WildfireSim/Content/Visuals/objects.json`: a list of engine shapes at true size
in metres per object, which objects stand on each land cover, the unit models, and every fire/smoke/terrain colour.
Edit it, check it, restart the game:

```bash
uv run pytest tests/test_ue_visuals.py -q          # catalog complete and consistent
uv run python scripts/run_unreal.py game --windowed --no-build
```

A real 3D model can replace a shape: import it into `Content/` and use its path (e.g. `/Game/Models/SM_AB212.SM_AB212`)
as the part's `shape`, without `color`. Format and examples: `docs/how-unreal-works.md` §5.

## 4. Without Unreal (any machine with CMake + a C++17 compiler)

```bash
uv run python scripts/build_ue_core.py --test     # → unreal/core_build/build/{wf_core_server,wf_core_tests}
uv run pytest tests/test_ue_core.py -q            # 13 parity tests vs the Python simulator (skipped since 2026-10-18: frozen at sim-v1)
unreal/core_build/build/wf_core_server --play unreal/WildfireSim/Content/Scenarios/<file>.json nearest
```

```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="headless")      # C++ core as a subprocess, ~2–5× faster than WildfireEnv
```

Compiler: MSVC (VS Build Tools) or MinGW g++ (MSYS2 `C:/msys64/mingw64/bin`, found automatically).

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `run_unreal.py`: "Unreal Engine 5.8 not found" | install 5.8 (§1) or `--engine "D:\Epic\UE_5.8"` / `set UE_ROOT=…` |
| "WildfireSim could not be compiled" / missing modules | Visual Studio C++ workload + Windows SDK missing (§1); run `run_unreal.py build` to see the compiler errors |
| Black window for a minute after launch | first run after a code change compiles shaders for the new materials; wait (one-time) |
| Flames or smoke look like dark, opaque shapes | an engine material on an *instanced* mesh fell back to the default material; use plain components (see `docs/how-unreal-works.md` §5) |
| Washed-out, near-white colours | exposure too high: lower `-WildfireExposure` (default −2); vertex colours must be stored linearly (`bSRGBConversion = false`) |
| No trees, houses or units; HUD says "visual catalog error" | the log line `Visual catalog: …` names the problem in `Content/Visuals/objects.json`; run `pytest tests/test_ue_visuals.py` |
| Grey terrain | log says *VertexColorMaterial not found*: create a material whose Base Color = **Vertex Color**, assign it in `AWildfireSimActor::BeginPlay` |
| HUD "No episode yet" in Demo | `Content/Scenarios` empty → `uv run python scripts/export_ue_scenarios.py` |
| Python `ConnectionRefusedError` | Unreal not in Bridge mode or other port; HUD line 2 shows `127.0.0.1:<port> - waiting for Python` |
| Bridge "port in use" in the Output Log | another Unreal instance or program uses 7777 → `--port 7788` on both sides |
| View lags behind Python | expected while training; raise `--speed` or `--delay 0.2` in `watch_in_unreal.py` |

## 6. First build on a machine with Unreal — checklist

The Unreal-side files were written against the UE 5.8 API reference but **could not be compiled on the laptop where
they were written** (no Unreal / Visual Studio there, 2026-10-16). The simulation core *is* compiled and tested.
On the first build, check and note the result in `docs/log/STATUS.md`:

- [x] `run_unreal.py build` compiles (2026-10-17: UE 5.8 + VS 17.14, 0 errors / 0 warnings, 14.5 min first build) (fix API drift only in `Private/WildfireSimActor.cpp`,
      `Private/WildfireBridgeServer.cpp`, `Source/WildfireSim/*.cpp` — never in `Private/Core`).
- [x] Demo: coloured terrain (2026-10-17, after the exposure + linear vertex-colour fix), fire grows downwind (HUD arrow), units move, labels follow them.
- [ ] Bridge: `watch_in_unreal.py` resets and steps; the view follows; results match `--transport headless`
      for the same `--seed` when spotting/aim/forecast noise are off (they are seeded per simulator otherwise).
- [ ] `run_unreal.py package` produces a working `WildfireSim.exe`.
