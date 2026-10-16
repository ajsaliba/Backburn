---
name: fire-physics
description: Work on the wildfire spread engine — Rothermel rate of spread, fuel models, moisture scenarios and daily cycle, wind/slope direction, spread probability, spotting, wet/firebreak cells, burn duration. Use when changing or debugging src/fire/, tuning configs/fire.yaml, or explaining the physics for the report.
---

# Fire physics

Read `docs/how-fire-works.md` for the full derivation (equations, units, sources). Summary:

| File | What |
|---|---|
| `src/fire/fuel_models.py` | loads Anderson-13 style fuel models from `configs/fire.yaml` |
| `src/fire/rothermel.py` | Rothermel (1972) no-wind/no-slope ROS `R0` + wind/slope coefficients per (fuel, moisture) → `RosTable` |
| `src/fire/moisture.py` | moisture classes (Scott & Burgan D/L), per-episode scenario + afternoon/night shift |
| `src/fire/ros_field.py` | per-cell, per-direction ROS (m/min) from wind vector + slope, elliptical spread (Anderson 1983 L/B) |
| `src/fire/spread.py` | `FireGrid`: deterministic arrival-time accumulator (one front per direction, lead carry-over, adaptive sub-steps), burn-out rule, WET timers, D4 water, firebreaks, spotting |
| `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core/WfFirePhysics.cpp`, `WfFireGrid.cpp` | C++ mirror of all of the above for the Unreal simulator (must stay identical) |

Rules
- Units: Rothermel is computed in **imperial** (lb, ft, BTU) exactly as published, converted to m/min at the
  end. Never mix units inside the equations.
- Every number lives in `configs/fire.yaml` with a 🔴/🟡 tag in `docs/knowledge/assumptions.md`.
- All randomness through the `np.random.Generator` passed in (same seed → same fire).
- After any change run: `uv run pytest tests/test_rothermel.py tests/test_fire_sanity.py -q`
  (PROJECT.md §15 tests) and the speed benchmark `uv run python scripts/benchmark.py`.
- Reference ROS sanity values (Anderson FM, 8% dead moisture, 5 mi/h midflame, flat): FM1 ≈ 78 ch/h,
  FM4 ≈ 75 ch/h, FM10 ≈ 11 ch/h (BehavePlus order of magnitude). `tests/test_rothermel.py` checks ranges.
- Delegate a physics review to the `physics-reviewer` subagent before merging physics changes.
- Physics changes must also go into the C++ mirror (Unreal simulator, `docs/how-unreal-works.md`); check with
  `uv run python scripts/build_ue_core.py --test` and `uv run pytest tests/test_ue_core.py -q`.
