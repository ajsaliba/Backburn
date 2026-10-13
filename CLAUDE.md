# CLAUDE.md — Wildfire Containment RL (COE550, LAU, Fall 2026)

You are helping two undergraduate students build a course project. They must be able to
explain every line in their report and in front of the instructor (Dr. Fouad Trad).
Teach as you build: explain *why*, keep code simple and readable, no clever tricks.

## The project in one line
An RL **commander** learns to send helicopters, engine crews and drones to contain a simulated
wildfire on real Lebanese terrain, and is tested against dispatch rules and an optimization
baseline on maps, fires and winds it never trained on.

## Deadline
Build done **Sun 2026-11-22**. Nov 23–29 = debug, verify, report, rehearse.

## Source of truth
- `PROJECT.md` holds the full spec, plan and decisions. **Read only the section you need** (it is long):
  env/units/obs/action/reward/scenarios §5 · learning §6 · evaluation §7 · scope §8 · viewer §9 ·
  stack/API/episode file §10 · sync rules §11 · roles §12 · roadmap §13 · sanity tests §15 · decisions §16
- Code knowledge: `docs/knowledge/README.md` (module map) → `docs/how-<module>-works.md`.
  Every flagged number: `docs/knowledge/assumptions.md`.
- Shared tracker (tasks + work log): https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G

## Roles
- **A — Engine & brain:** map pipeline, fire engine, unit scripts, Gymnasium env + recorder,
  threat map, map variation, PPO training.
- **B — Baselines, evaluation & app:** baselines 1–6, abstract MDP (value iteration, Q-learning),
  evaluation + ablations, FastAPI server, React/R3F 2.5D viewer.

## Contract v1 (FROZEN 2026-10-13) — do not change without the team (`/contract-change`)
`CONTRACT_VERSION = 1` lives in `src/contract.py` and is mirrored in `web/src/contract.ts`.
- Cell 30 m · map window 128×128 (centered on the fire) · sector 16×16 cells → 8×8 = 64 sectors
- Physics step 1 sim-minute · decision every 5 sim-minutes · episode ≤ 72 decisions (6 h)
- Cell states: UNBURNED, BURNING, BURNED, WET, FIREBREAK, NONFUEL
- Observation `grid` float32[14,128,128], channel order:
  0 burning · 1 burned · 2 wet (0–1 remaining) · 3 firebreak · 4 non-fuel · 5 spread potential ·
  6 elevation · 7 slope · 8 value map (log) · 9 threat map · 10 heli pos · 11 crew pos ·
  12 drone pos · 13 seen mask
- Observation `vec`: time sin/cos, night flag, minutes to dark, wind speed + dir sin/cos,
  noisy 1 h forecast, moisture one-hot, then per unit slot: available, x, y, status one-hot,
  water, fuel/battery, current sector, current mode
- Action: MultiDiscrete, per unit slot = (sector 0–63, mode)
  - helicopter modes: DROP, REFILL, HOLD · crew modes: LINE, ATTACK, REFILL, RETREAT · drone modes: SCAN, HOLD, RETURN
  - v1 fleet 2·2·2 → `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]`; impossible actions masked
- Reward per decision: − Σ value(newly burned) / V_norm − 0.001·heli flight min
  − 10·(crew caught by fire) + 5·(fire out before limit). γ = 0.99. **Outcomes only.**
- Value weights: village 100 · cedar reserve 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3
- `env.step` returns `obs, reward, terminated, truncated, info`
  (info: burned_ha, value_lost, water_used_L, flight_min, crew_min, fire_out, units)
- Episode file for the viewer: format in `PROJECT.md` §10.2 (positions in meters, sparse cell diffs)

## Hard rules
1. Never change the contract above without telling the humans to log it in `PROJECT.md` §16
   and bump `CONTRACT_VERSION` on both sides.
2. Never report an RL result without baselines next to it. Never train on the test tiles or
   touch the frozen test set (frozen end of W2).
3. Every experiment saves: config YAML + seed + git commit hash → `experiments/<run_id>/`.
4. Flag every number that is an assumption (bucket size, speeds, tank, line rates...).
   Put it in a config file, never hard-coded in logic.
5. Be honest when RL isn't beating the rules. Small or negative results are reported, not hidden.
6. Units are **scripts**; only the commander learns. Don't add learning to units unless asked.

## Code map (where things are — don't explore, look here first)
| Path | What |
|---|---|
| `src/contract.py` | constants, enums, channel indices, action nvec, `CONTRACT_VERSION` |
| `src/config.py` | loads `configs/*.yaml` into one `SimConfig` |
| `src/fire/` | Rothermel table, moisture cycle, directional ROS field, `FireGrid` spread/spotting |
| `src/mapprep/` | real tiles (DEM + WorldCover), synthetic maps, map variation, `TileMap` |
| `src/units/` | helicopter / crew / drone scripts on a shared movement base |
| `src/env/` | `WildfireEnv` (Gymnasium), scenario sampling, threat map, obs, reward, recorder, mock env, debug view |
| `src/baselines/simple.py` | do-nothing, random, nearest-flames (baselines 1–3) |
| `configs/` | `fire.yaml` `units.yaml` `scenario.yaml` `reward.yaml` `tiles.yaml` |
| `scripts/` | benchmark, sample episode, contract sync check, artifact inspector |
| `web/` | Vite + React + TS + Tailwind + R3F viewer (see `web/CLAUDE.md`) |

## Claude tooling in this repo (use it — it saves tokens)
- **Skills** (`.claude/skills/`, load on demand): `/session-ritual` `/env-dev` `/fire-physics` `/map-tiles`
  `/viewer-dev` `/experiment-run` `/contract-change` `/feature-branch` `/sanity-check`
- **Subagents** (`.claude/agents/`): `test-runner` (run tests, return only failures — use it instead of
  running pytest here) · `physics-reviewer` · `contract-guardian` · `module-explainer`
- **Hooks** (`.claude/settings.json`): session context on start · guard blocks reading rasters/.npz/
  episodes/node_modules (use `scripts/inspect_artifact.py`), blocks test-set edits, asks before contract
  edits · ruff + contract-sync check after edits (silent when clean)
- Nested `CLAUDE.md` files in `src/fire/`, `src/units/`, `src/env/`, `web/` load only when you work there.

## Code conventions
- Python 3.11 (`uv`) · NumPy first (Numba only if a benchmark proves it's needed) · type hints ·
  short functions with docstrings that say what and why.
- Gymnasium API; Stable-Baselines3 + sb3-contrib (MaskablePPO); PyTorch; TensorBoard.
- Configs in `configs/*.yaml`; no magic numbers in code.
- Tests with `pytest` in `tests/`; the simulator sanity tests are in `PROJECT.md` §15.
- Seeds: every random call goes through a seeded `np.random.Generator`.
- Large files (raw rasters, checkpoints) never go in git; keep them in `data/raw/` (gitignored)
  or release assets.
- Frontend: React + TypeScript + Tailwind (Vite), Three.js via React Three Fiber + drei.
  Keep per-frame sim data in refs / `useFrame`, not React state.
- Windows laptops (i7-13650HX, RTX 4050, 16 GB): install PyTorch **with CUDA**; scripts that
  use `SubprocVecEnv` need an `if __name__ == "__main__":` guard.
- Setup: `uv sync` (core) · `uv sync --extra gis` (map building) · `uv sync --extra rl` (training).

## Every session
1. Read this file; read the `PROJECT.md` section for the area you'll touch.
2. Ask the human which tracker tasks they are working on (or read them from the tracker if you
   have artifact tools).
3. Work in small steps on a feature branch; explain each step; run the tests (via `test-runner`).
4. Before ending, write a short **log entry** for the human to paste into the tracker
   (template in `/session-ritual`): date · role (A/B) · type · what · why/result · tasks done.
