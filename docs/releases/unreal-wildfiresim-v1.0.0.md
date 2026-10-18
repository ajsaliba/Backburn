# Unreal WildfireSim v1.0.0: C++ port of sim-v1 + Unreal Engine 5.8 project

**Tag:** `unreal-wildfiresim-v1.0.0` · **Date:** 2026-10-16 · **Commit:** `6ce64e6` · **Track:** Unreal port
(`unreal/WildfireSim/`, `unreal/core_build/`, `src/ue_bridge/`)

The Python sim-v1 simulator, ported line by line to C++ and wrapped in an Unreal Engine 5.8 project (decisions D21–D25).

## What's in it
- **`WildfireCore` C++ core:** pure C++17 with no Unreal types, exceptions or RTTI. It contains:
  - physics: Rothermel / ROS table / directional ROS + crown proxy, the FireGrid accumulator, burn-out, water,
    firebreaks, spotting
  - units: truck routing, threat map, helicopter / crew / drone scripts
  - env: step loop, observation, masks, reward, recorder, bridge protocol
  - its own RNG (xoshiro256**)
- **Standalone build without Unreal** (`unreal/core_build`, CMake): `wf_core_server` + `wf_core_tests`. Built with
  `scripts/build_ue_core.py --test`.
- **Python bridge** `src/ue_bridge`: `UnrealWildfireEnv` has the same spaces, masks and API as `WildfireEnv`. It runs
  over TCP (127.0.0.1:7777) or against the headless core (stdin/stdout). Episode setup comes from Python
  (`src/ue_bridge/setup.py`).
- **Parity:** `tests/test_ue_core.py` (13 tests). With the random draws switched off, whole episodes match Python
  cell by cell.
- **UE 5.8 project** `WildfireSim.uproject`:
  - `AWildfireSimActor` draws hillshaded terrain coloured by land cover and fire state, plus unit shapes
  - Demo and Bridge modes; the game mode builds the scene from code
  - orbit camera, HUD
  - three demo scenarios from training tiles (`scripts/export_ue_scenarios.py`)
- **Helpers:** `scripts/run_unreal.py` (find UE 5.8, build / editor / game / package) and `scripts/watch_in_unreal.py`
  (drive Unreal or the headless core with a baseline). Run guide in `unreal/README.md`.

## Known limits
- This version had not yet been compiled with Unreal. The first UE build is v1.1.0.
