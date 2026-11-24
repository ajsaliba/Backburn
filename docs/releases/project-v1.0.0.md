# Wildfire project v1.0.0: first complete system (fire, maps, units, env, baselines, viewer)

**Tag:** `project-v1.0.0` on ca63e54 (last of the day's merges into `main`) · **Date:** 2026-10-13 · **Track:** project (the whole repository) · **Contract:** v1 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

Every part of the system works end to end for the first time: a simulated fire on real Lebanese terrain, scripted
units, a Gymnasium environment an RL commander can act in, three baselines, and a 3D replay viewer.

## What is in it
- **Python simulator, [`python-sim-v0.1.0`](python-sim-v0.1.0.md):**
  - an in-house Rothermel (1972) fire engine (`src/fire/`);
  - the map pipeline (Copernicus DEM + ESA WorldCover, 30 m);
  - unit scripts (helicopters, crews, drones);
  - `WildfireEnv` with its threat map and action masks;
  - baselines 1–3 (do-nothing, random, nearest flames).
- **Web viewer, [`web-viewer-v0.1.0`](web-viewer-v0.1.0.md) and [`v0.2.0`](web-viewer-v0.2.0.md):** a React Three
  Fiber replay of recorded episodes, with unit tracks, logistics, an endless world and a redesigned UI.

**Compare:** [`project-v0.1.0...project-v1.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v0.1.0...project-v1.0.0)
