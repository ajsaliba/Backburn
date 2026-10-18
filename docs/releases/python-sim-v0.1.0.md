# Python simulator v0.1.0: first complete simulator

**Tag:** `python-sim-v0.1.0` · **Date:** 2026-10-13 · **Commit:** `ca63e54` · **Track:** Python simulator (`src/`, `configs/`)
**Status:** superseded. The fire spread rule in this version was found to be too fast (fixed in v0.2.0).

The first version where every layer of the simulator exists and runs end to end: a Gymnasium environment on real
Lebanese terrain, with a Rothermel fire, scripted units and three baselines.

## What's in it
- **Contract v1** (frozen 2026-10-13): `src/contract.py` + TypeScript mirror `web/src/contract.ts`. It defines 30 m cells,
  a 128×128 window, 5-minute decisions, a 14-channel observation grid, the status vector and a masked `MultiDiscrete` action.
- **Rothermel (1972) fire engine** in NumPy (`src/fire/`): a rate-of-spread table per fuel × moisture × load, a wind + slope
  ellipse (Anderson 1983), spread probability `p = 1 − exp(−ROS·dt/d)` with sub-steps, WET / FIREBREAK / NONFUEL rules
  and spotting. Within 8 % of Anderson (1982) for every fuel model used. About 1,100 fire-only steps/s on 128×128.
- **Map pipeline** (`src/mapprep/`): Copernicus DEM GLO-30 + ESA WorldCover reprojected to 30 m UTM 36N, with land cover
  mapped to fuel models, value weights, canopy, water points and dip sites. 4 tiles: `chouf_01`, `bentael_01`,
  `akkar_01` (train) and `damour_test` (held out). Map variation (rotate/flip with the wind turned to match,
  fuel/canopy/terrain noise). Synthetic maps.
- **Unit scripts** (`src/units/`): helicopter dip/fill/drop cycles with drift compensation, fuel and night grounding;
  engine crews cut lines or spray from a 1,500 L tank and retreat on their own; drones scan in lawnmower lanes. Engine
  crews are **routed over passable terrain** with Dijkstra: no water, grades > 35 %, village cores or burning cells.
- **`WildfireEnv`** (`src/env/`): Gymnasium API, threat map (Dijkstra fire-arrival times), action masks for MaskablePPO,
  outcome-only reward, episode recorder for the viewer, mock env, matplotlib debug view.
- **Baselines 1–3** (`src/baselines/simple.py`): do-nothing, random, nearest-flames.
- The `PROJECT.md` §15 sanity checklist passes.

## Numbers
| Measure | v0.1.0 |
|---|---|
| Fire only | ~1,100 physics steps/s |
| Full env, 1 process | ~64 decisions/s (was ~89 before crew routing) |

## Known issues (fixed later)
- The stochastic-sum spread rule ran fronts ~4× too fast with no wind and backed 4–5× too fast. It was replaced by a
  deterministic arrival-time accumulator in v0.2.0.
- Water put fires out instantly. From v1.0.0 it only delays them (team decision D1).

## Commit range
`634ddb8` (initial commit, 2026-10-09) … `ca63e54` (2026-10-13).
Docs: [how-fire-works](https://github.com/ajsaliba/Wildfire-Multi-Agent/blob/main/docs/how-fire-works.md) ·
[how-env-works](https://github.com/ajsaliba/Wildfire-Multi-Agent/blob/main/docs/how-env-works.md)
