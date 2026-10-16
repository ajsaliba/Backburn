---
name: env-dev
description: Develop the Gymnasium WildfireEnv — unit scripts (helicopter, crew, drone), modes, action masks, observation grid/vector, threat map, reward, scenario sampling, episode recorder and mock env. Use when touching src/env/, src/units/, configs/units.yaml, configs/scenario.yaml or configs/reward.yaml, or when a baseline/agent needs env behaviour explained.
---

# Environment development

Read `docs/how-env-works.md` (step loop diagram) and `docs/how-units-work.md` (state machines) first —
not the whole codebase.

Step loop (one `env.step` = one decision = 5 physics minutes):
```
apply orders → for 5 min: units.tick(1 min) (move/drop/cut/spray) → fire.step(1 min) → record frame
→ reward from newly burned value + flight min + crew caught + fire-out bonus → obs (grid 14ch + vec) → masks
```

| Concern | Where |
|---|---|
| obs channels / vector layout | `src/env/observation.py` (order fixed by `src/contract.py`) |
| action masks (MaskablePPO) | `WildfireEnv.action_masks()` in `src/env/wildfire_env.py` |
| reward | `src/env/reward.py` + `configs/reward.yaml` |
| threat map (time-to-arrival, Dijkstra) | `src/env/threat.py` |
| scenario sampling (tile, ignition, wind, moisture, hour, delay, dip distance) | `src/env/scenario.py` |
| units | `src/units/{helicopter,crew,drone}.py`, shared movement in `src/units/base.py` |
| episode JSON (§10.2) | `src/env/recorder.py` |
| fake env for B | `src/env/mock_env.py` |

Rules
- Units are **scripts**; only the commander learns (CLAUDE.md rule 6).
- Reward = outcomes only; never reward drops or line length.
- Shapes/enums/channel order are contract → `/contract-change`.
- Quick checks: `uv run pytest tests/test_env.py tests/test_units.py -q`;
  `uv run python -m src.env.debug_view --policy nearest --seed 0` (matplotlib top-down).
- Known bug (audit A4.2): helicopter refuelling reports `UnitStatus.REFILLING`; a caught crew reports `GROUNDED`.
  The fix (REFUELING status) changes the obs one-hot → contract v2 (`/contract-change`), planned with B1.
- Realism numbers for the env (difficulty, edge contact, first drop/crew times): `/realism-audit`.
- Gymnasium compliance: `tests/test_env.py::test_gymnasium_checker` runs `gymnasium.utils.env_checker`.
- C++ mirror for Unreal: `WfEnv.cpp`, `WfUnits.cpp`, `WfRouting.cpp`, `WfProtocol.cpp` in
  `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` — port every behaviour change, then `uv run pytest tests/test_ue_core.py -q`.
  Same env on the C++ core / in Unreal: `src.ue_bridge.UnrealWildfireEnv` (`unreal/README.md`).
