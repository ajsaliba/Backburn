# 🏗️ Architecture: how the code is built, layer by layer

> **Main architecture document:** [`system/`](system/README.md). It names the 17 components (ATLAS … HANGAR), says how
> they work together from start to finish ([`END_TO_END.md`](system/END_TO_END.md)), what each one is responsible for and
> what each boundary costs ([`SYSTEM_DESIGN.md`](system/SYSTEM_DESIGN.md)), with one plain and one technical page per
> component. **This file is the code reference underneath it:** the layers, languages, libraries, interfaces and change
> recipes, for someone about to edit a file.
>
> **Scope:** branch `perf/system-design-pass` on 2026-11-11 (on top of `main` + D157). Facts checked against the code
> that day. If the code and this file disagree, the code wins and this file gets fixed in the same PR.
> Related: what each module does inside → `docs/how-*-works.md` · spec → `PROJECT.md` · commands → `docs/USER_GUIDE.md`.

---

## 1. The big picture

```mermaid
flowchart TB
  subgraph DATA["L0 · Data (ATLAS)"]
    R["Copernicus DEM 30 m · ESA WorldCover 10 m · OpenStreetMap"] --> T["data/maps/&lt;tile&gt;/ + data/roads/&lt;tile&gt;.json.gz<br/>(65 tiles, in git)"]
  end
  subgraph CFG["L1 · Configuration (ALMANAC)"]
    Y["configs/*.yaml — every number"]
  end
  subgraph CORE["L2–L5 · Python core = SOURCE OF TRUTH"]
    F["src/fire · EMBER"] --> E["src/env · ARENA (Gymnasium)"]
    U["src/units · VANGUARD + WAYFINDER"] --> E
    E --> P["src/baselines · DOCTRINE<br/>src/eval · VERDICT"]
    E -.-> AG["src/agents · COMMANDER (BC + MaskablePPO)"]
  end
  subgraph IFACE["L6 · Interfaces (PACT, contract v2)"]
    C["src/contract.py (+ v1 mirror web/src/contract.ts)"]
    EP["Episode file format v2 (CHRONICLE)"]
  end
  subgraph CLIENTS["L7 · Clients (draw only)"]
    W["web/ · PANORAMA (replay + live)"]
    S["site/ · SHOWCASE"]
    B["src/server · BEACON (live SSE)"]
  end
  T --> E
  Y --> E
  E --> EP --> W
  E --> B --> W
  W --> S
```

**One sentence:** Python owns the physics, the units, the environment, training, testing and evaluation (D59, 2026-10-18);
everything else only *draws* what Python recorded (D98, D122).

---

## 2. Languages, libraries and versions

| Layer | Language | Main libraries (locked, `uv.lock` / `package.json`) | Why this choice |
|---|---|---|---|
| Simulation, env, eval | **Python 3.11** (uv) | NumPy 2.4.6 · SciPy 1.17.1 (Dijkstra, connected components) · Gymnasium 1.4.0 · PyYAML 6.0.3 · Matplotlib 3.11.2 | Readable, vectorised, standard RL API |
| Speed (`--extra speed`) | Python | Numba 0.68.0 (AFTERBURNER, optional, bit-identical) | Hot loops compiled (D86) |
| Map building (`--extra gis`) | Python | rasterio 1.4.4 (+ bundled GDAL/PROJ) | Reads the DEM / WorldCover rasters |
| Learning (`--extra rl`) | Python | PyTorch 2.14.1 **+cu130** · Stable-Baselines3 2.9.0 · sb3-contrib 2.9.0 (MaskablePPO) · TensorBoard 2.21.0 | Standard PPO with action masks on the RTX 4050 |
| Quality | Python | pytest 9.1.1 · ruff 0.17.0 | Tests + lint (CI runs both) |
| Web viewer | **TypeScript** 5.6.3 | React 18.3.1 · three 0.169.0 · @react-three/fiber 8.17.10 · drei 9.122.0 · Tailwind 4.3.3 · Vite 8.3.4 · uPlot 1.6.31 · Playwright 1.61.1 | Static replay viewer, live mode over SSE |
| Project website | **TypeScript** (Node ≥ 22) | Express 5.3.0 · React 18.3.1 · Tailwind 4.3.3 · Vite 8.3.4 · tsx 4.23.15 · wrangler 4.152.0 | Descriptive page; Cloudflare Workers in production (D84) |
| Containers | Dockerfile, kustomize YAML | three images on GHCR, kind in CI (D113) | Run anything with one command |
| Automation | YAML (GitHub Actions) + Python | `scripts/ci_pr_checks.py`, `ci_pr_format.py` (stdlib only) | Team rules on every PR |
| AI tooling | Markdown + Python hooks | `.claude/` skills, subagents, hooks | Keeps Claude Code inside the rules |

---

## 3. Layer by layer

### L0 · Data: from rasters to tiles (ATLAS)
| File | Role |
|---|---|
| `src/mapprep/build_tile.py` | Cuts a 384 × 384-cell (11.5 km) tile from Copernicus DEM + ESA WorldCover; the central 256² is read on its own grid, identical to the v1 tile (D90) |
| `scripts/build_tile_bank.py` | Screens Lebanon, keeps windows with enough fuel, ≥ 6 km apart, ≥ 3 km from test/val → writes `configs/tile_bank.yaml` (60 tiles); `--build` builds them (D91) |
| `src/mapprep/catalog.py` | Tile catalogue (D162): `MAPS_DIR`, `load_tiles` (once per process and config, D159), `load_tile`, `tile_split` (the config is authoritative), `refresh_fuel` |
| `src/mapprep/tilemap.py` · `variation.py` · `synthetic.py` | `TileMap` (layers, save/load, crop that copies); per-episode rotate/flip/noise/warp (training only); procedural maps for tests |
| `src/mapprep/roads.py` · `places.py` | OSM roads per tile (frame-checked cache, rasterised `road_class`, `window_roads`); nearest Air Force helibase, real dip sites, roadside water points (D101) |
| `data/maps/<tile>/` · `data/roads/<tile>.json.gz` | all 65 tiles (`static.npz` + `meta.json`) and their road caches, 53 MB, in git (D107) |

### L1 · Configuration (ALMANAC)
`configs/{fire,units,scenario,reward,tiles,sim,baselines}.yaml` hold every hand-written number. `src/config.py` is the
only code that opens them (D162): `load_config(overrides)` reads the sections fire, units, scenario, reward, tiles,
tile_bank, sim and deep-merges overrides; `read_config_file("baselines")` serves DOCTRINE and VERDICT; `config_hash`
(sha256 of fire, units, scenario, reward, tiles) goes into every episode header and run folder. Today: `sim_version: 1`,
`config_hash 463dc3a94400`; simulator versions are tracked by release tags (`python-sim-v2.0.0-alpha.5`, D65).
`configs/test_set.yaml` / `val_set.yaml` are VERDICT's frozen sets (tag `test-set-v1`), `tile_bank.yaml` is ATLAS's.

### L2 · Fire physics (`src/fire/`, EMBER)
```
rothermel.py   Rothermel (1972) + Albini (1976): R0, wind factor φw, slope factor φs (imperial internally, m/min out)
     ↓
ros_field.py   RosTable per (fuel model × moisture class × load); directional_ros(): wind + slope as vectors → Anderson L/B
               ellipse → ROS into 16 directions (8 grid + 8 knight); caps; crown proxy (Rothermel 1991)
moisture.py    moisture class at the hour (afternoon drier, night wetter)
terrain.py     slope + upslope bearing, 16-neighbourhood, knight in-between cells
     ↓
spread.py      FireGrid: per-direction arrival-time accumulator, adaptive sub-steps, lognormal ROS noise, burn-out +
               smoulder rule, WET (fade-in, put-out cells stay out, D135), FIREBREAK, spotting, fireline intensity (D139)
```
Optional Numba kernel for the front update: `src/accel.py` (AFTERBURNER, D86).

### L3 · Units (`src/units/`, VANGUARD + WAYFINDER)
| File | Role |
|---|---|
| `base.py` | `Unit` (movement, 1-minute budget, `set_order`, per-minute `path`, `report` reasons, D122), `WorldContext` with per-minute caches (`fire_gap`, `local_arrival_min`, `road_escape`) |
| `helicopter.py` | phases landed / flying / filling / dropping / refueling; 700 L; night grounding; interception (D106) |
| `engine.py` · `crew.py` | truck on roads + crew on foot (D119), hose 120 m + 3 min set-up, LINE / ATTACK / REFILL / RETREAT, engagement doctrine (D139), safety (D136, D151, D153) · v1 crew rules for maps without roads |
| `handcrew.py` · `anchored_line.py` | hand crew LINE / RETREAT / HOLD (D102) · anchored line on a fire isochrone (D149) |
| `drone.py` | SCAN / HOLD / RETURN; **disabled in configs** (`units.drone.enabled: false`): masked and not drawn |
| `registry.py` · `roaddrive.py` | unit registry (`UNIT_CLASSES`, `build_unit`, D163) · driving a vehicle along a road route (VANGUARD since D165) |
| `pathing.py` · `roadgraph.py` · `route_memo.py` · `grid.py` | WAYFINDER: terrain + walking router, road graph, exact route memo (D158), `cell_index` |
Default fleet 3 helicopters · 4 engines · 3 hand crews · 3 drones (D140) over the 13 fixed slots.

### L4 · Environment (`src/env/`, ARENA + CHRONICLE)
| File | Role |
|---|---|
| `wildfire_env.py` | `WildfireEnv(gym.Env)`: `reset(seed, options={"spec"|"scenario"|"tile_id"|"start_hour"})`, `step(action)` = orders → 5 × [weather → units tick → fire step → losses] → threat map → reward → observation; `action_masks()`; `terminated` (fire out or escape, D152), `truncated` at 6 h; calls CHRONICLE's hooks when `record=True` |
| `scenario.py` | samples an episode from the tiles ATLAS gives: window, **one fire per map** (D161), wind + walk + shift, moisture, start hour, bases, alarm/turnout, road-path check (D155); replays frozen specs exactly (incl. their stored two-fire entries) |
| `fleet.py` | episode fleet over the 13 slots (override → set → sampler → config, D102) |
| `observation.py` | `float32[14, W/2, W/2]` grid (2 × 2 pooled) + `float32[208]` vector (13 global + 15 per slot) |
| `threat.py` | multi-source Dijkstra arrival time on 60 m blocks (D88), horizon 360 min |
| `reward.py` | `r = −(value + 5000·caught + 1·heli-min − 500·out + 10000·escaped) / 1000` |
| `recorder.py` | CHRONICLE: `EpisodeRecorder` + everything that turns the env into episode format v2 (`start_recording`, `record_minute`, `episode_ending`, `map_file`, `save_recording(env, …)`, D122, D162) |
| `logistics.py` | where staging, station, helibase, water and roads are placed (D166) |
| `debug_view.py` | matplotlib view for `render()` |

### L5 · Policies, training, evaluation, experiments
| File | Role |
|---|---|
| `src/baselines/simple.py` · `line_ahead.py` | DOCTRINE: `do_nothing`, `random`, `nearest`, `line_ahead` (D146); interface `policy(obs, mask, fleet, rng)` |
| `src/agents/` · `scripts/train_commander.py` | COMMANDER (D207): `SectorCNN`, behaviour cloning, MaskablePPO through a curriculum, `load_policy` (`LOADERS["ppo"]`), the brain trace for Brain mode (`_explain.py`, D241); settings `configs/training.yaml` |
| `src/parallel.py` | AFTERBURNER: one BLAS thread per worker process (evaluation pools today, training workers later) |
| `src/eval/run_set.py` · `realism.py` · `scripts/acceptance.py` | VERDICT: policies × frozen set → CSV, bootstrap CIs, paired differences (`--final` for the test set); realism probes; acceptance table |
| `src/experiments.py` | LOGBOOK: `experiments/<run_id>/` with config + seed + commit + sim version |
**Not built yet:** a trained model (the training code exists since D207, no run yet), the abstract MDP (value iteration, Q-learning) and the optimisation baseline (`PROJECT.md` §7).

### L6 · Interfaces (PACT)
| Interface | Defined in | Read by | Guard |
|---|---|---|---|
| Contract v2: window / pooling / sectors, enums, 14 channels, 13 slots, modes, `ACTION_NVEC` (26 dims, 875 logits), vec 208, escape | `src/contract.py` | ARENA, COMMANDER, DOCTRINE, CHRONICLE | `tests/test_contract.py`, `check_contract_sync.py` (the viewer's `web/src/contract.ts` stays at v1) |
| Episode file format v2 (`EPISODE_*` keys) | `src/contract.py` + `src/env/recorder.py` | PANORAMA (`lib/episode.ts`, `lib/replay.ts`), BEACON | `scripts/check_episode.py` (CI integration), `test_recorder_frames_rebuild_the_final_state` |
| Live stream | `src/server/live.py` (SSE, same frames) | PANORAMA `lib/live.ts` | `tests/test_live.py` |
| Brain trace (D241): per decision the inputs, layer activations, probabilities after the mask, saliency, V / TD error / GAE | `src/agents/_explain.py` → `web/public/data/brain/<run>.json.gz` + `brain/index.json` | PANORAMA (`lib/brain.ts`, `BrainPanel`, `BrainOverlay`) | `_Brain.check` (= `model.predict` every decision) · `traceMatches` (= the episode's decision log) · `tests/test_brain_trace.py` |

### L7 · Clients
| Client | Where | Built from | Notes |
|---|---|---|---|
| **Web viewer** (PANORAMA) | `web/` | episode + map files in `web/public/data/`, or BEACON's live stream | draws only recorded paths (D122); console layout (D132); presets Low/Med/High; `?perf=1` |
| **Live server** (BEACON) | `src/server/live.py` | a running `WildfireEnv` + a DOCTRINE policy | standard library only, one session at a time (D124) |
| **Project website** (SHOWCASE) | `site/` | `site/shared/content.ts`, Express locally, Cloudflare Worker in production | hosts the viewer at `/simulator/` (D97) |

### L8 · Quality and automation (HANGAR)
| Level | What | Count (2026-11-11) |
|---|---|---|
| Python tests | `tests/` (physics, units, env, maps, roads, routing memo, architecture, contract, eval, hooks, CI scripts, component docs) | count after D168: see `docs/log/STATUS.md` (2026-11-12) |
| Browser | `web/tests/` (smoke, direction, format-v2) + `web/tests/ci/` (headless integration) | run in CI and with `PW_CHANNEL=chrome` locally |
| CI | `.github/workflows/`: `ci` · `integration` · `pr-checks` · `pr-format` · `label` · `weekly` · `security` · `workflow-lint` · `site` · `deploy-site` · `containers` · `release-notes` + Dependabot | every PR into `main` (path filters) |
| Docs | `scripts/check_component_docs.py`: registry paths exist, one owner per path, one responsibility per component, both docs per component | in `tests/test_component_docs.py` |
| Claude tooling | `.claude/` skills (`/system-design`, `/component-docs`, `/docs-sync`, …), subagents (`test-runner`, `physics-reviewer`, `contract-guardian`, `module-explainer`), hooks (`guard.py`, `post_edit.py`, `session_context.py`) | local only |

---

## 4. One decision, end to end

```mermaid
sequenceDiagram
  participant A as Policy (DOCTRINE, or COMMANDER once it exists)
  participant E as ARENA · WildfireEnv.step
  participant U as VANGUARD units
  participant W as WAYFINDER
  participant F as EMBER · FireGrid
  participant R as CHRONICLE (record=True only)
  A->>E: action int[26] = (sector, mode) × 13 slots, masked
  loop 5 physics minutes
    E->>E: weather (moisture class, wind walk) → ROS field if changed
    E->>U: tick(1 min): move, drop, spray, cut line, refill, retreat
    U->>W: routes (memo first, D158)
    E->>F: step(1 min): accumulator sub-steps, burn-out, spotting
    E->>E: losses, crews caught, escape check
    E->>R: record_minute (sparse cell diffs, units with paths, events)
  end
  E->>E: threat map + noisy 1 h forecast
  E-->>A: obs (14 × W/2 × W/2 + 208), reward, terminated, truncated, info
```

---

## 5. One simulator

> [!IMPORTANT]
> **D59 (2026-10-18):** only the Python simulator is used for physics, training, testing and evaluation. The viewer
> draws only what Python recorded (D98, D122). The Unreal Engine port was removed from the repository (D157).

> [!WARNING]
> Every result records `sim_version` + `config_hash`; results from different simulator versions never go in the same table.

---

## 6. Determinism and versioning

| Thing | Rule |
|---|---|
| Seeds | Every random draw goes through a seeded `np.random.Generator` (wind walk, wind shift and map variation have their own derived generators, D69). Same seed → same episode (tested). |
| `CONTRACT_VERSION` | **2** (v1 frozen 2026-10-13, v2 2026-10-22, amended by D100/D102/D120/D122). Changes → `/contract-change`, `PROJECT.md` §16 row |
| Simulator version | release tags `python-sim-v*` (latest `python-sim-v2.0.0-alpha.5`) + `config_hash` in every result (`463dc3a94400` on 2026-11-11); `sim_version` in `configs/sim.yaml` is 1 |
| Tags | `test-set-v1` (frozen sets) · `sim-v1` · `python-sim-v*` · `web-viewer-v*` (latest `web-viewer-v2.1.0`) |
| Speed-ups | must leave results identical: fingerprint whole episodes before/after (method in `system/components/wayfinder/TECHNICAL.md`) |

---

## 7. Measured performance (date + machine)

| Measure | Value | When / where |
|---|---|---|
| Fire only, 128 × 128 | 1,017 steps/s (budget ≥ 1,000) | 2026-10-22, i7-13650HX |
| Full env, 1 process, W 192 | 53–60 decisions/s after Numba + pooled threat map → **13.5 (nearest) / 18.4 (line_ahead)** after the Batch 1 unit doctrine, with the route memo (D158) | 2026-10-24 → 2026-11-11, i7-13650HX |
| PPO training incl. learning | 74.9 → **93.3 decisions/s** at W 192 with the removed PPO smoke test (compact obs, 4 torch threads, 14 workers, n_steps 512); no training code since D168 | 2026-10-22/24, i7-13650HX + RTX 4050 |
| Lockstep efficiency (model) | 0.30 at 14 × 1 → 0.51 at 10 × 4 envs per worker (D159, removed transport) | 2026-11-11, i7-13650HX |
| Web viewer, High | 152 FPS (RTX 4050) · ~100 FPS (RTX 3050) | 2026-10-15/16 |
Where the time goes, per component: [`system/SYSTEM_DESIGN.md`](system/SYSTEM_DESIGN.md) §5–§7.

---

## 8. Change recipes: "if you touch X, also touch Y"

| You change… | Also do |
|---|---|
| a number in `configs/*.yaml` | `assumptions.md` row · §16 row · re-run baselines · regenerate viewer episodes |
| physics code in `src/fire`, `src/units`, `src/env` | Python tests (`/physics-acceptance`) · `physics-reviewer` · `how-*-works.md` · component docs (`/component-docs`) |
| a speed-up | fingerprint before/after (identical), §16 row, the component's §Performance |
| the contract | `/contract-change`: `contract.py`, §16, regenerate sample episodes, `contract-guardian` |
| a module's owner or a new module | `system/components.yaml` (one owner, one responsibility, `depends_on`) · `/system-design` |
| a unit type, a baseline, the training component, logistics placement | the one place listed in `system/EXTENDING.md` §3 (D163–D166); never an `isinstance` or a concrete policy import in a caller |
| an import across components | allowed only if `depends_on` lists it and no cycle appears: `scripts/check_architecture.py` |
| a command or workflow | `docs/USER_GUIDE.md` |

---

## 9. Known technical debt (2026-11-11)

| # | Item | Impact | Next step |
|---|---|---|---|
| T1 | One env runs at 13.5–18.4 decisions/s, below the W 192 budget of 30 | training slower than planned | team: new budget, or optimise VANGUARD's safety analysis (`_safety_retreat`, `road_escape`, `local_arrival_min` ≈ 50 % of a decision) |
| T2 | Resets cost 0.36–0.8 s (≈ 14 % of time) and stall a lockstep worker | lost training throughput | cheaper setup or prepare the next episode while waiting |
| T3 | Training code built (D207), no trained model yet | no learning result; training acceptance rows NOT RUN until a run writes `training_check.json` | run `scripts/train_commander.py` (≥ 5 seeds), evaluate on val next to the baselines |
| T4 | Frozen v1 sets still hold 19 + 20 two-fire scenarios while training has one fire per map (D161) | evaluation slightly harder than training | team decision (sets are frozen) |
| T5 | Very elongated fires (L/B > 4) too wide on the 16-direction grid (D68) | accepted limitation | — |
| T6 | Viewer contract mirror frozen at v1 | the viewer reads episode v2 fields directly | keep, or bump with `/contract-change` |
| T7 | Many §16 rows still 🟡 proposed (incl. D158–D162) | decisions not confirmed | team review |
