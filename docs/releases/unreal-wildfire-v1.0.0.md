# Standalone Unreal Wildfire v1.0.0: a fresh C++ build of the spec in Unreal Engine 5.8 · current version

**Tag:** `unreal-wildfire-v1.0.0` · **Date:** 2026-10-17 · **Commit:** `5a8f910` (PR #7) · **Track:** standalone Unreal
simulator (`unreal/Wildfire/`) · source state `e12a310` of the working project `Documents/Unreal Projects/Wildfire`

**This is the current (and final) version of the standalone Unreal simulator.** It was written fresh from
`PROJECT.md` §5 (contract v1) using Unreal's own tools; it is not a port of the Python code. It is not parity-tested
against Python. Since D59 (2026-10-18) its physics is retired (SIMV2_BRIEF S1): Python is the only simulator.

## What's in it
History of the working project (from `unreal/Wildfire/CHANGELOG.md`):
- **`a91dec9` simulation module `WildfireSim`** (D30–D43):
  - Rothermel fire grid with exact per-cell coefficients, unit scripts
  - Gymnasium-style env with the contract-v1 observation / action / reward
  - baselines 1–5, a localhost TCP bridge for Python, episode recorder
  - training and evaluation commandlets
  - 15 automation tests: Anderson (1982) within 9.6 %, crown 27.7 m/min, helicopter cycle 4.00 min
- **`0ba9f97` the Unreal viewer** (D44–D47):
  - terrain, instanced vegetation that burns, pooled flames / smoke / fire lights
  - AB 212, 4×4 engine and quadcopter models
  - orbit camera, Slate HUD, real sun position
  - assets built by `Tools/build_assets.py`
- **`48613f6` crew safety and bridge fix** (D48–D52):
  - LCES crew safety: 1 crew caught in 200 crew-episodes
  - fixed a crash when the bridge reconnects
  - 10 parallel envs = 854 decisions/s aggregate
- **`e12a310` view pass** (D53–D57):
  - hills reach 12 km beyond the tile, so units fly over terrain, not a void
  - the night is readable (auto-exposure EV100 −3…16)
  - sharp follow camera; asset build can be re-run

## Verified
The copy in this repo builds from scratch (UE 5.8, 0 errors) and passes **16/16** automation tests.

## Use
Setup and every switch: [`unreal/Wildfire/README.md`](https://github.com/ajsaliba/Wildfire-Multi-Agent/blob/main/unreal/Wildfire/README.md).
Decisions D30–D57: `unreal/Wildfire/docs/DECISIONS.md`. Refresh the copy from the working project with
`uv run python scripts/sync_unreal_project.py`.
