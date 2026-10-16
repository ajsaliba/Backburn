# Wildfire simulator in Unreal Engine 5.8

The contract-v1 wildfire environment (sim-v1 physics) as an Unreal Engine 5.8 project, plus a standalone
build of the same simulation core. How it works and how it was verified: [`docs/how-unreal-works.md`](../docs/how-unreal-works.md).

```
unreal/
  WildfireSim/                     Unreal project (open WildfireSim.uproject)
    Plugins/WildfireCore/          the simulator plugin
      Source/WildfireCore/Private/Core/   pure C++ physics + env + protocol (shared with core_build)
      Source/WildfireCore/Private/        TCP bridge, AWildfireSimActor implementation
      Source/WildfireCore/Public/         AWildfireSimActor (terrain, fire, units, Demo/Bridge modes)
    Source/WildfireSim/            game mode, orbit camera, HUD
    Config/                        default map = engine Entry map, game mode, packaging rules
    Content/Scenarios/*.json       demo episodes (scripts/export_ue_scenarios.py, training tiles only)
  core_build/                      CMake build of Private/Core without Unreal
    server/main.cpp                wf_core_server (bridge over stdin/stdout, or --play a scenario)
    tests/core_tests.cpp           C++ self-tests
```

## 1. Without Unreal (any machine with CMake + a C++17 compiler)

```bash
uv run python scripts/build_ue_core.py --test     # builds unreal/core_build/build/, runs the C++ self-tests
uv run pytest tests/test_ue_core.py -q            # parity with the Python simulator (13 tests)
unreal/core_build/build/wf_core_server --play unreal/WildfireSim/Content/Scenarios/<file>.json nearest
```

Use it from Python exactly like `WildfireEnv`:

```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="headless")      # C++ core, ~2-5x faster than the Python env
obs, info = env.reset(seed=0)                     # same scenario sampling, splits, test/val specs as WildfireEnv
obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=...))
env.action_masks()                                # MaskablePPO format
```

## 2. Requirements for the Unreal project

From the UE 5.8 release notes (Windows): Visual Studio 2022 v17.14+ (2026 recommended) with the
"Game development with C++" workload, MSVC ≥ 14.38, Windows SDK ≥ 10.0.22621.0; Unreal Engine 5.8 from the Epic
Games Launcher. No marketplace content and no binary assets are needed: everything is C++ plus engine content.

## 3. Open, build, run

1. Right-click `WildfireSim/WildfireSim.uproject` → **Generate Visual Studio project files** (or let the editor
   offer to build the modules when you double-click the `.uproject`).
2. Build `WildfireSimEditor` (Development Editor, Win64) and open the project.
3. Make sure demo scenarios exist: `uv run python scripts/export_ue_scenarios.py` (3 are committed).
4. Press **Play**. The game mode spawns the sun, sky, simulator and camera in the empty Entry map.

**Demo mode** (default): scenarios play one after another, commanded by baseline 3 (nearest flames).

**Bridge mode** (Python drives, e.g. watch PPO or an evaluation):

```bash
# start the game with the bridge on (or set Mode = Bridge on a placed WildfireSimActor in the editor)
UnrealEditor.exe <path>/WildfireSim.uproject -game -WildfireBridge -WildfirePort=7777 -WildfireSpeed=20
```

```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="tcp", port=7777, map_source="tiles", split="train")
```

Controls: **W/A/S/D** pan · **Q/E** turn · **R/F** tilt · **wheel** or **Z/X** zoom · **right-drag** orbit ·
**T** top view · **Space** pause · **+/-** speed · **N** next scenario · **B** restart · **P** switch policy.

## 4. First build on a machine with Unreal — checklist

The Unreal-side files were written against the UE 5.8 API docs but **could not be compiled on the laptop where
they were written** (no Unreal/Visual Studio there). The simulation core *is* compiled and tested. On the first
build, check and note in `docs/log/STATUS.md`:

- [ ] `WildfireSimEditor` compiles without errors (fix any API drift in `Private/WildfireSimActor.cpp`,
      `Private/WildfireBridgeServer.cpp`, `Source/WildfireSim/*.cpp` only — never in `Private/Core`).
- [ ] Play shows coloured terrain (if it is grey: `/Engine/EngineDebugMaterials/VertexColorMaterial` was not found;
      the log says so — make a material that outputs Vertex Color and set it in `AWildfireSimActor::BeginPlay`).
- [ ] The fire grows downwind (HUD arrow) and units move; the HUD labels follow them.
- [ ] Bridge: `UnrealWildfireEnv(transport="tcp")` resets and steps; the view follows.
- [ ] Optional: run `tests/test_ue_core.py`-style parity through `transport="tcp"` once.
