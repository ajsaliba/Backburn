# 🏗️ Architecture: how the code is built, layer by layer

> **Audience:** both teammates and every Claude session (claude.ai chat, Claude Code). Read this before changing code you didn't write.
> **Scope:** the repo `ajsaliba/Wildfire-Multi-Agent` at `main` = `806e4b3` (2026-10-17). Facts were checked against the code that day.
> **Updated 2026-10-18:** team decision D59 (PROJECT.md §16): **Python is the only simulator**.
> If the code and this file disagree, the code wins and this file gets fixed in the same PR.
> Related: what each module does inside → `docs/how-*-works.md` · spec → `PROJECT.md` · commands → `docs/USER_GUIDE.md`.

---

## 1. The big picture

```mermaid
flowchart TB
  subgraph DATA["L0 · Data"]
    R["Copernicus DEM 30 m<br/>ESA WorldCover 10 m"] --> T["data/maps/&lt;tile&gt;/static.npz + meta.json<br/>(65 tiles)"]
    Y["configs/*.yaml<br/>(every number)"]
  end
  subgraph CORE["L1–L5 · Python core = SOURCE OF TRUTH"]
    F["src/fire<br/>Rothermel · spread"] --> E["src/env<br/>WildfireEnv (Gymnasium)"]
    U["src/units<br/>heli · crew · drone"] --> E
    E --> P["src/baselines · src/eval<br/>policies · evaluation"]
  end
  subgraph IFACE["L6 · Interfaces (contract v2; viewers frozen at v1)"]
    C["contract.py ⇄ contract.ts"]
    EP["Episode file<br/>(.json.gz, PROJECT.md §10.2)"]
  end
  subgraph CLIENTS["L7 · Clients (draw only)"]
    W["web/ viewer<br/>React + Three.js (replay)"]
  end
  T --> E
  Y --> E
  E --> EP --> W
```

**One sentence:** Python owns the physics, the environment, training, testing and evaluation (decision D59, 2026-10-18). Everything
else only *draws* what Python decided: the web viewer replays Python episode files (§5).

---

## 2. Languages, libraries and versions

| Layer | Language | Main libraries (locked versions, `uv.lock` / `package.json`) | Why this choice |
|---|---|---|---|
| Simulation, env, eval | **Python 3.11** (uv) | NumPy 2.4.6 · SciPy 1.17.1 (Dijkstra) · Gymnasium 1.4.0 · PyYAML 6.0.3 · Matplotlib 3.11.2 | Readable, vectorised, standard RL API |
| Map building (`--extra gis`) | Python | rasterio 1.4.4 (+ bundled GDAL/PROJ) | Reads the DEM / WorldCover rasters |
| Learning (`--extra rl`) | Python | PyTorch 2.14.1 **+cu130** · Stable-Baselines3 2.9.0 · sb3-contrib 2.9.0 (MaskablePPO) · TensorBoard 2.21 | Standard PPO with action masks, on the RTX 4050 |
| Quality | Python | pytest 9.1.1 · ruff 0.17.0 | Tests + lint (CI runs both) |
| Web viewer | **TypeScript** | React 18.3.1 · three 0.169 · @react-three/fiber 8.17.10 · drei 9.122 · Tailwind 4.3.3 (D80) · Vite 8.3.4 · uPlot 1.6.31 · Playwright 1.61.1 | Static replay viewer, deployable without a server |
| Project website (`site/`, D83) | **TypeScript** (Node ≥ 22) | Express 5.3.0 · React 18.3.1 · Tailwind 4.3.3 · Vite 8.3.4 · tsx 4.23.15 (dev + `node --test`) · concurrently 10.0.6 · font Inter (@fontsource-variable 5.3.1 / 5.3.0) | Descriptive page about the project; Express serves the content API and the built page locally; production on Cloudflare Workers (wrangler 4.152.0, D84) |
| Automation | YAML (GitHub Actions) + Python | `scripts/ci_pr_checks.py` (stdlib only) | Enforces the team rules on every PR |
| AI tooling | Markdown + Python hooks | `.claude/` skills, subagents, hooks; `.mcp.json` (Playwright MCP 0.0.83) | Keeps Claude Code inside the rules |

---

## 3. Layer by layer

### L0 · Data: from rasters to tiles
| File | Role |
|---|---|
| `src/mapprep/build_tile.py` | Cuts a 384×384-cell (11.5 km) tile from Copernicus DEM + ESA WorldCover; the central 256² is read on its own grid, so it is identical to the v1 tile (D90). Reads `data/raw/sources/` copies when present (`scripts/fetch_tile_sources.py`). Mosaics source tiles (fixes the fake-sea bug). Land cover → fuel / value / water layers. Uses rasterio's bundled PROJ data. |
| `scripts/build_tile_bank.py` | Screens Lebanon (120 m overviews), keeps windows with enough fuel, ≥ 6 km apart, ≥ 3 km from test/val regions → `configs/tile_bank.yaml` (60 tiles). `--build` builds the listed tiles (no re-pick) at 384², or smaller where needed to keep 3 km from test/val (D91). |
| `src/mapprep/tilemap.py` · `variation.py` · `synthetic.py` | Load a tile (`TileMap`); per-episode rotate/flip/noise/warp (wind rotated consistently); procedural maps for unit tests only. |
| `src/mapprep/roads.py` · `places.py` · `src/units/roadgraph.py` | OSM roads per tile with a frame check, rasterised into `TileMap.road_class`; nearest real Air Force base, real dip sites (sea, Qaraoun, Chabrouh, window water), roadside water points; a 30 m drivable road graph (Phase 4b, D101). |
| `configs/tiles.yaml` | Tile list + **split** (train / val / test). |
| `configs/test_set.yaml` · `val_set.yaml` | 🔒 60 + 60 **explicit** scenarios, tag `test-set-v1`; edits blocked by a hook and by CI. |
| `data/maps/<tile>/` | `static.npz` (layers) + `meta.json` (bbox, CRS, split). Committed: `chouf_01`, `akkar_01`, `bentael_01`, `damour_test`, `horsh_ehden_test`. The 60 `bank_*` tiles are git-ignored and rebuilt deterministically by `build_tile_bank.py --build`. |

### L1 · Configuration
`configs/{fire,units,scenario,reward,tiles}.yaml` hold **every number**. `src/config.py` loads them into one plain dict,
`deep_merge`s test overrides, and computes `config_hash` (sha256 of those five sections). `configs/sim.yaml` holds
`sim_version: 1`. Both values are written into every episode header and experiment folder.
**sim-v1 = `config_hash 018aa74ef341`.** On 2026-10-17 `main` still hashes to exactly this value.

### L2 · Fire physics (`src/fire/`)
```
rothermel.py   Rothermel (1972) + Albini (1976): R0, wind factor φw, slope factor φs (imperial units, ×0.3048 at the end)
     ↓
ros_field.py   RosTable per (fuel model × moisture class × load multiplier); directional_ros():
               wind + slope added as vectors → effective wind → Anderson (1983) L/B → ellipse → ROS into each of
               16 directions (8 grid + 8 knight, S2); caps tan θ ≤ 1 and head ROS ≤ 120 m/min; crown proxy (Rothermel 1991)
moisture.py    moisture class at the current hour (afternoon one class drier, night one class wetter)
terrain.py     slope + upslope bearing from the DEM (np.gradient, rows grow south)
     ↓
spread.py      FireGrid: per-direction ARRIVAL-TIME ACCUMULATOR (16 progress values per cell, knight moves need fuel
               in both in-between cells, ignite at max ≥ 1, lead carry-over), adaptive sub-steps (Courant ≤ 1, ≤ 4),
               per-cell lognormal ROS noise (σ 0.15), burn-out (flaming time + no front that arrives within
               120 min (D67) + no wet neighbour, 360 min cap), WET (delays, D1), FIREBREAK, spotting (flaming
               shrub/forest/village cells, 2–5 cells; crown cells 2–20, D70), D4 effective water
```

### L3 · Units (`src/units/`)
`base.py` (shared movement, time budget, `set_order`) → `helicopter.py` (phases landed/flying/filling/dropping/refueling,
night grounding, aim error) · `crew.py` (routed truck + walking with Tobler's slope speed, LINE / ATTACK / REFILL /
RETREAT, 16-direction safe escape) · `drone.py` (lawnmower scan, battery; **disabled in v1**) · `pathing.py` (sparse
graph built once per episode, Dijkstra, blocked edges = ∞).

### L4 · Environment (`src/env/`)
| File | Role |
|---|---|
| `wildfire_env.py` | `WildfireEnv(gym.Env)`: `reset(seed, options={"spec": …})`, `step(action)` = orders → 5 × [weather → units tick → fire step → losses] → threat map → reward → observation; `action_masks()`; `terminated` when no cell burns or the fire escapes (border cell burning, contract v2), `truncated` at 6 h |
| `scenario.py` | Samples an episode (tile by split, window, ignitions, wind, moisture, start hour 75 % day, bases, alarm/turnout); any number of fires on request (`n_fires`, D121); replays frozen specs exactly; refuses test tiles |
| `fires.py` | `FireTracker` (D121): which fire every burning/burned cell belongs to → `info["fires"]` (per-fire area, burning cells, out) |
| `observation.py` | 14 × W/2 × W/2 grid (W × W window pooled 2 × 2; contract channel order) + 85-float vector |
| `reward.py` | `r = −(value + 5000·caught + 1·heli-min − 500·out + 10000·escaped) / 1000` |
| `threat.py` | Channel 9: multi-source Dijkstra arrival time, horizon 360 min; computed on 2 × 2 blocks (60 m) by default (D88) |
| `../accel.py` | optional Numba kernels: fire accumulator step, truck Dijkstra (D86); identical results, `WILDFIRE_NUMBA=0` = off |
| `recorder.py` | Episode file for the viewer, format v2 (D122): one frame per sim-minute, sparse cell diffs, each unit's recorded `path` (+ the crew's walk), reasons, decision log, per-fire state, ending |
| `mock_env.py` · `debug_view.py` | Same spaces with fake dynamics (for early UI work) · matplotlib top-down view |

### L5 · Policies, evaluation, experiments
`src/baselines/simple.py` (`POLICIES = do_nothing, random, nearest`; interface `policy(obs, mask, fleet, rng)`) ·
`src/eval/run_set.py` (policy × frozen set → per-episode CSV, bootstrap 95 % CI, paired differences, per-tile summaries;
`--final` required for the test set; `--config KEY=VALUE` sensitivity runs) · `src/eval/realism.py` (direction lean,
islands, difficulty profile) · `src/experiments.py` (`experiments/<run_id>/` with config + seed + commit) ·
`src/parallel.py` (single-threaded BLAS in workers; Windows memory fix).
**Not built yet:** `src/agents/` (abstract MDP, value iteration, Q-learning, PPO), baselines 4–6 in Python, `src/server/` (FastAPI live mode).

### L6 · Interfaces (the contract)
| Interface | Defined in | Mirrors | Guard |
|---|---|---|---|
| Contract v2 (window/pooling/sectors, enums, channels, modes, nvec, vec size, escape) | `src/contract.py` | `web/src/contract.ts` stays at v1 (frozen; sync check compares against v1) | `check_contract_sync.py`, `test_contract.py`, CI |
| Episode file | `src/env/recorder.py` (PROJECT.md §10.2) | viewer `lib/replay.ts` | `test_recorder_frames_rebuild_the_final_state`, `scripts/check_episode.py` |

### L7 · Clients
| Client | Where | Built from | Notes |
|---|---|---|---|
| **Web viewer** | `web/` | episode files in `web/public/data/` | `lib/replay.ts` + `frameSource.ts` (replay now, live later) · `fireTiming.ts` (continuous front from 1-min frames) · components Terrain/Vegetation/Fire/Units/Hud/CameraRig/LabelDeclutter · presets Low/Med/High · `?perf=1` overlay with GPU name |
| **Project website** | `site/` | `site/shared/content.ts` (text copied from PROJECT.md/README), served at `/api/content` by Express (local) or the Cloudflare Worker (production), same `shared/api.ts` | describes the project, never runs the simulator; `docs/how-site-works.md` |

### L8 · Quality and automation
| Level | What | Count (2026-10-17) |
|---|---|---|
| Python unit + sanity + physics | `tests/` (spread speed ±1 %, 16-gon area, 16-direction rates, Anderson L/B (3 strict xfail, D68), smoulder rule, wind walk, Rothermel vs Anderson, units, env, maps, hooks, eval, realism) | 2026-10-24: 197 passed + 4 strict xfail (incl. the test set at W 192, D89) |
| Browser | `web/tests/*.spec.ts` (smoke, direction) | 5 (1 known flaky) |
| CI | `.github/workflows/`: `ci.yml` (lint, contract, pytest) · `integration.yml` (simulator episode → viewer build → headless browser) · `pr-checks.yml` (frozen sets, contract rows, experiment folders) · `pr-format.yml` (title + description) · `weekly.yml` · `release-notes.yml` · `label.yml` · Dependabot | runs on every PR into `main` |
| Claude tooling | `.claude/` skills (`/session-ritual`, `/fire-physics`, `/realism-audit`, …), subagents (`test-runner`, `physics-reviewer`, `contract-guardian`, `module-explainer`), hooks (`guard.py` blocks frozen-set edits, `post_edit.py` lint, `session_context.py`) | local only |

---

## 4. One decision, end to end

```mermaid
sequenceDiagram
  participant A as Agent / baseline
  participant E as WildfireEnv.step
  participant U as Units (scripts)
  participant F as FireGrid
  participant R as Recorder
  A->>E: action (sector, mode) × 6 slots + masks
  loop 5 physics minutes
    E->>E: weather (moisture class, wind) → ROS field if changed
    E->>U: tick(1 min): move, drop, cut line, spray, refill, retreat
    E->>F: step(1 min): ≤ 4 sub-steps of the accumulator, burn-out, spotting
    E->>E: losses of newly BURNED cells, crews caught, delayed ignitions
    E->>R: frame (sparse cell diffs, units, events, metrics)
  end
  E->>E: threat map (Dijkstra) + noisy 1-h forecast
  E-->>A: obs (14×W/2×W/2 + 85), reward, terminated, truncated, info
```

---

## 5. One simulator

> [!IMPORTANT]
> **Decision D59 (2026-10-18, both students):** only the Python simulator is used for physics, training, testing and evaluation.

> [!WARNING]
> Every result records `sim_version` + `config_hash`; results from different versions never go in the same table.

---

## 6. Determinism and versioning

| Thing | Rule |
|---|---|
| Seeds | Every random draw goes through a seeded generator (`np.random.Generator`). |
| `CONTRACT_VERSION` | 1 (frozen 2026-10-13). Changing shapes, channels, slots, modes, reward terms or the episode format → `/contract-change`, bump in `contract.py` + `contract.ts`, §16 row |
| `sim_version` / `config_hash` | 1 / `018aa74ef341`. Any physics or config-number change → `sim_version + 1`, re-run the baselines, §16 row, new tag `sim-vN` |
| Tags | `test-set-v1` (frozen sets) · `sim-v1` (frozen simulator) |
| Physics edits | change `src/fire|units|env` only, with Python tests |

---

## 7. Measured performance (date + machine)

| Measure | Value | When / where |
|---|---|---|
| Fire only, 128×128 | 1,052–1,120 steps/s (8 dir., sim-v1) → 1,044 (Phase 1b) → **1,017** (Phase 2) | 2026-10-15 / 2026-10-22, i7-13650HX |
| Full env, 1 process | 87.7–95.9 (sim-v1) → 73.6 (Phase 1b) → **69.0 at W 128 / 41.8 at W 192** (Phase 2, escape on) | same |
| 10 workers, process pool (`benchmark.py`) | 415.5 (sim-v1) → W 128: **264.9** ÷ slowest / **379.5** busy · W 192: 143.8 / 195.1 (env ceiling) | same (single-threaded BLAS) |
| **PPO training incl. learning** (`ppo_smoke.py`) | Phase S 73.5 → **Phase 2: 136.3 at W 128 / obs 64** (100k run 130.7, 2 M ≈ 4.1–4.3 h), 74.9 at W 192 / obs 96 (compact obs, 4 threads, 14 workers, n_steps 512); 555 MiB GPU; acceptance run 1 (16:27): 83.5 at W 192, 1 env 31.5 | 2026-10-22, i7-13650HX + RTX 4050 |
| Web viewer, High | 152 FPS (RTX 4050) · ~100 FPS (RTX 3050) | 2026-10-15/16 |

---

## 8. Change recipes: "if you touch X, also touch Y"

| You change… | Also do |
|---|---|
| a number in `configs/fire|units|scenario|reward|tiles.yaml` | `assumptions.md` row · §16 row · `sim_version + 1` · re-run baselines · regenerate the viewer episode files |
| physics code in `src/fire`, `src/units`, `src/env` | Python tests (`/physics-acceptance`) · `physics-reviewer` · `how-fire/units/env-works.md` |
| the contract | `/contract-change`: `contract.py`, `contract.ts`, §16, regenerate sample episodes |
| a command or workflow | `docs/USER_GUIDE.md` |

---

## 9. Known technical debt (2026-10-17)

| # | Item | Impact | Owner / next step |
|---|---|---|---|
| T3 | `order_changed` never reset (`src/units/base.py`): crews re-plan every decision | behaviour quirk | fixed in SIMV2 Phase 4 (S8) |
| T4 | REFUELING reported as REFILLING; caught crews report `grounded` | ambiguous observation | contract v2 (with fleet slots) |
| T5 | Very elongated fires (L/B > 4) still too narrow on the 16-direction grid (accepted limitation, D68); 48 % of do-nothing fires reach the window edge | realism of the training env | SIMV2_BRIEF Phase 2 (window) |
| T6 | No `src/agents/`, no Python baselines 4–5, no server | learning not started | next brief |
| T7 | CLAUDE.md setup line still shows separate `uv sync` calls; branch rule written two ways | confusion | docs sync |
| T8 | ~20 §16 rows still 🟡 proposed (D15–D58) | decisions not confirmed | team review |
