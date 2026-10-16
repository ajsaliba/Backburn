# How the environment works (`src/env/`)

**Purpose.** Wrap fire + map + units into a standard Gymnasium environment that MaskablePPO, the baselines
and the DP/Q-learning code all use the same way.

## One episode
```
reset(seed) ─► scenario.py: pick a training tile → ignition (burnable, boosted near villages/farms)
               → crop 128×128 window centred on it → variation (rot/flip, wind rotated) → wind, moisture,
               start hour, dispatch delay (15–30 min), dip-site distance
            ─► FireGrid + ROS field · staging point 1.5 km upwind · helibase 12 km off-map ·
               dip sites (sea/reservoir in window, else off-map 5–15 km) · water points · 6 unit scripts
step(action) = 5 × physics minute:
      weather update (daily moisture cycle, wind shift) → units.tick → fire.step → crews caught? →
      value lost (cells that became BURNED) → frame for the recorder
   ─► threat map (Dijkstra arrival times) ─► reward ─► obs {grid, vec} ─► masks
terminated = no burning cell (+5) · truncated = 360 min (cells still burning are counted as lost)
```

## Observation (contract §5.5) — `observation.py`
`grid` float32[14,128,128], each channel ~0–1 (see the contract for order). `vec` float32[85] =
13 global fields + 12 per unit slot × 6 slots. The spec said "~40"; the per-slot list it gives needs 12
numbers per slot, so 85 is the faithful size (implementation decision D9).
Positions in `vec` are fractions of the 3,840 m map; off-map units (helibase, far dip site) go outside 0–1
(clipped to −2…3).

## Threat map — `threat.py`
Earliest arrival time of the fire at every cell = shortest path where crossing to a neighbour costs
`d / ROS` minutes (+ remaining wet time). Solved with `scipy.sparse.csgraph.dijkstra` from all burning
cells at once; `threat = 1 − minutes / 360`. Units (helicopter targeting) and the commander both use it.

## Reward — `reward.py`
`r = −(Δvalue_lost + 5000·Δcrews_caught + 1·Δflight_min − 500·[fire out]) / 1000` (single divisor, all in value units, §5.6); the per-term breakdown is in
`info["reward_terms"]`. Value is counted when a cell becomes BURNED (a cell put out by water is not lost).

## Masks — `WildfireEnv.action_masks()`
Flat boolean vector over all MultiDiscrete choices (`sum(nvec)` = 406), the format of sb3-contrib
MaskablePPO. Sectors are always allowed; modes: helicopters at night → HOLD only; caught crews →
RETREAT only; disabled drones → RETURN only. A masked action sent anyway (e.g. by a baseline) falls back
to the unit's stand-down mode.

## Partial observability (v2) — `scenario.partial_observability: true`
The commander's fire map (`belief`) only updates where drones flew this decision or within 3 cells of a crew;
WET/FIREBREAK cells (our own actions) are always known. Channel 13 shows what was seen.

## Recorder — `recorder.py` → viewer
`WildfireEnv(record=True)` stores one frame per minute in the §10.2 format; `env.save_recording(dir, id)`
writes `maps/<map_id>.json` (static layers of the window) and `runs/<id>.json.gz`.
`scripts/make_sample_episode.py` does this for the demo set into `web/public/data/`.

## Baselines 1–3 — `src/baselines/simple.py`
Same interface as the agent: `policy(obs, mask, fleet, rng) → action`. Do-nothing · random · nearest-flames.
Snapshot (Chouf, seed 8, very dry/dry, 10.7 m/s): do-nothing 336 ha / value 79,153 · nearest-flames 207 ha /
value 48,504. These are *baselines*, not results — RL numbers must always be reported next to them.

## Speed
`scripts/benchmark.py`: ≈ 89 decisions/s (≈ 445 sim-minutes/s) for the full env on one core, i.e. one
6-hour episode in ~0.8 s. With 12 `SubprocVecEnv` workers, 1 M decisions ≈ 20–30 min.

**Running on the C++ core / in Unreal:** `src.ue_bridge.UnrealWildfireEnv` has the same API, spaces, masks and
info; it samples the scenario with this env and runs every step in the C++ simulator (`transport="headless"`)
or in the Unreal game (`transport="tcp"`). C++ core speed 130–384 decisions/s (i5-13420H, 2026-10-16).

## Mock env — `mock_env.py`
Same spaces, no physics, for Person B to build evaluation/server code against (§11 "mocks on day 1").

## C++ / Unreal Engine mirror

The same environment step loop also exists in C++ for the Unreal Engine 5.8 simulator: `WfEnv.cpp` (step, observation, masks, reward, recorder), `WfRouting.cpp` (threat map) and `WfProtocol.cpp` (bridge)` (under `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core`).
It is a line-for-line port and `tests/test_ue_core.py` checks that whole episodes match the Python version cell by
cell. **A change here must be made there too** (then `uv run python scripts/build_ue_core.py --test` and
`uv run pytest tests/test_ue_core.py -q`). How it works: [`how-unreal-works.md`](how-unreal-works.md); how to run
it in Unreal: [`../unreal/README.md`](../unreal/README.md).

## Questions the instructor may ask
1. *Is it an MDP?* v1: the obs contains the full fire state, unit states and the time; the remaining hidden
   state (RNG, exact sub-cell positions) makes it a near-MDP. v2 with drones is explicitly a POMDP.
2. *Why is the decision every 5 minutes, not every minute?* Temporally extended actions (options): units keep
   executing the order; fewer decisions → easier credit assignment (γ = 0.99 per decision ≈ 8 h horizon).
3. *Can the agent farm reward?* Only outcome terms exist; no reward for drops or line length.
