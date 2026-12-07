# System design — Wildfire Containment RL

> **Audience:** engineers (both teammates, every Claude session). Plain-language version: [README.md](README.md).
> **Scope:** the whole repository on branch `perf/system-design-pass`, 2026-11-11; updated 2026-11-12 for D168 (training
> code removed) and 2026-11-17 for D207 (COMMANDER built). Registry of components:
> [`components.yaml`](components.yaml) (checked by `scripts/check_component_docs.py`). Per component:
> `components/<id>/README.md` (plain) and `TECHNICAL.md` (engineers). Layer-by-layer code notes: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).
> Decisions of this pass: D158 (route memo), D159 (RELAY batched workers + tile cache; the transport was removed again
> by D168, the tile cache stays), D160 (named components + docs), D163–D167 (2026-11-12: unit registry, policy registry,
> tested dependency rule, logistics out of the env, cleanup + docs rule), D168 (training code removed, slot prepared).
> **Before adding or changing anything structural:** [EXTENDING.md](EXTENDING.md) (one place per kind of change).
> **Start here for the big picture:** [END_TO_END.md](END_TO_END.md), how all components work together from building
> the maps to the final report (six stages, hand-off products, component × stage matrix).

## 1. Purpose
An RL commander learns to dispatch helicopters, fire engines, hand crews and drones against wildfires on real Lebanese
terrain, and is evaluated against rule baselines on maps, fires and winds it never trained on. The system has three
jobs: **simulate** (physics + scripted units), **learn and evaluate** (millions of decisions, honest comparisons),
**show** (replay and live 3D, website). Training throughput is the binding constraint for the coming weeks, so this
pass measured every component boundary on the training path and optimised what the numbers pointed at. The training
code was removed on 2026-11-12 (D168) and rebuilt from scratch on 2026-11-17 (COMMANDER, D207: behaviour cloning + MaskablePPO).

## 2. The components

| Codename | Tier | Role | Code |
|---|---|---|---|
| [ATLAS](components/atlas/README.md) | data | terrain forge: rasters + OSM → tiles, windows, variation, places | `src/mapprep`, `data/` |
| [ALMANAC](components/almanac/README.md) | platform | every number; config loader + hash | `configs/`, `src/config.py` |
| [PACT](components/pact/README.md) | platform | contract v2: shapes, slots, modes, file keys; the policy interface | `src/contract.py`, `src/policies.py`, `web/src/contract.ts` |
| [EMBER](components/ember/README.md) | core | Rothermel fire physics on the 30 m grid | `src/fire` |
| [AFTERBURNER](components/afterburner/README.md) | core | optional Numba kernels, bit-identical; one BLAS thread per worker | `src/accel.py`, `src/parallel.py` |
| [VANGUARD](components/vanguard/README.md) | core | scripted units: heli, engine, hand crew, drone; unit registry | `src/units/*` (scripts, `registry.py`, `roaddrive.py`) |
| [WAYFINDER](components/wayfinder/README.md) | core | routes: terrain, walking, roads; route memo | `src/units/{pathing,roadgraph,route_memo,grid}.py` |
| [ARENA](components/arena/README.md) | core | Gymnasium env: one decision = 5 sim-minutes | `src/env/*` |
| [CHRONICLE](components/chronicle/README.md) | core | episode recorder + format check | `src/env/recorder.py` |
| [COMMANDER](components/commander/README.md) | training | training loop (BC + MaskablePPO curriculum), its workers, trained model → policy (D207) | `src/agents`, `scripts/train_commander.py` |
| [DOCTRINE](components/doctrine/README.md) | evaluation | rule baselines | `src/baselines` |
| [VERDICT](components/verdict/README.md) | evaluation | frozen sets, CIs, realism, acceptance | `src/eval`, frozen sets |
| [LOGBOOK](components/logbook/README.md) | evaluation | reproducible run folders | `src/experiments.py` |
| [BEACON](components/beacon/README.md) | delivery | live SSE server | `src/server` |
| [PANORAMA](components/panorama/README.md) | delivery | 3D viewer | `web/` |
| [SHOWCASE](components/showcase/README.md) | delivery | project website | `site/` |
| [HANGAR](components/hangar/README.md) | platform | CI, containers, releases | `.github/`, `docker/`, `deploy/` |
| [SIGNAL](components/signal/README.md) | operations | FLEETWATCH protocol: token handshake, signed messages, commands (D228) | `src/fleet/signal.py` |
| [SENTRY](components/sentry/README.md) | operations | agent on each training PC: runs, reports and pauses / stops the training | `src/fleet/sentry`, `deploy/training/sentry.*` |
| [WATCHTOWER](components/watchtower/README.md) | operations | hub on each admin PC: PCs' status, commands, LOOKOUT's API | `src/fleet/watchtower`, `deploy/fleet` |
| [LOOKOUT](components/lookout/README.md) | operations | the admins' page | `fleet-ui/` |

Naming rule (skill `/system-design`): one English word naming the role by analogy; code keeps its own names.

## 2b. One responsibility per component (D162)

Each component does one job, and no other component does it. The registry (`components.yaml`, field `responsibility`)
states it; `scripts/check_component_docs.py` fails if two components claim the same file or folder, or state the same job.

| Component | Its one responsibility | It does NOT (who does) |
|---|---|---|
| ATLAS | the maps: build tiles, keep the catalogue and splits, load tiles, crop and vary the window | sample scenarios (ARENA), own parameter files (ALMANAC) |
| ALMANAC | the parameters: every hand-written number file, the only loader of `configs/*.yaml`, the config hash | own generated catalogues (tile bank → ATLAS, frozen sets → VERDICT) |
| PACT | the shared data shapes, in Python and the viewer's TypeScript mirror | hold numbers (ALMANAC) or behaviour |
| EMBER | fire behaviour | decide anything about units (VANGUARD) |
| AFTERBURNER | speed-ups that never change a result: compiled kernels, one thread per worker | change results |
| VANGUARD | unit behaviour from one order per unit | plan routes (WAYFINDER), learn (COMMANDER) |
| WAYFINDER | route planning and its memo | decide where a unit wants to go (VANGUARD) |
| ARENA | the episode loop: sampling, setup, decisions, observation, masks, reward, end | load tiles (ATLAS), format or save recordings (CHRONICLE), open configs (ALMANAC) |
| CHRONICLE | recording: env state → episode and map files, and their check | change the env, run in training |
| COMMANDER | learning: training loop, its workers, model → policy | simulate (ARENA), define shapes (PACT), judge (VERDICT) |
| DOCTRINE | rule baselines | read simulator internals, open config files |
| VERDICT | judging: frozen sets, evaluation, statistics, realism, acceptance | edit frozen sets, open parameter files |
| LOGBOOK | reproducible run folders | compare runs |
| BEACON | live streaming of one episode | serve the viewer's files, train |
| PANORAMA | 3D visualisation | simulate or route anything |
| SHOWCASE | the public website | run the simulator |
| HANGAR | delivery: CI, images, deployment, releases | train or benchmark at scale |

**File rule:** whoever writes a file owns it. The frozen sets stay at `configs/test_set.yaml` / `val_set.yaml` (the guard
hook and the CI rule check those paths) but belong to VERDICT; `configs/tile_bank.yaml` (written by `build_tile_bank.py`)
belongs to ATLAS; `web/src/contract.ts` belongs to PACT. **What moved in D162** (pure relocations, 16 recorded episodes
fingerprint-identical): recording from `wildfire_env.py` to CHRONICLE's `recorder.py`; tile loading from ARENA's
`scenario.py` to ATLAS's `src/mapprep/catalog.py`; `baselines.yaml` reads from DOCTRINE and VERDICT to ALMANAC's
`read_config_file`.

```mermaid
flowchart LR
  subgraph BEFORE["before D162"]
    E1["wildfire_env.py<br/>episode loop + recording"]
    S1["scenario.py<br/>sampling + tile loading"]
    B1["line_ahead.py / run_set.py<br/>each open baselines.yaml"]
  end
  subgraph AFTER["after D162"]
    E2["ARENA wildfire_env.py<br/>episode loop, calls hooks"] -->|hooks| R2["CHRONICLE recorder.py<br/>all recording"]
    S2["ARENA scenario.py<br/>sampling"] -->|load_tiles / load_tile| C2["ATLAS catalog.py<br/>tile catalogue"]
    B2["DOCTRINE / VERDICT"] -->|read_config_file| A2["ALMANAC config.py<br/>only loader"]
  end
  BEFORE -.-> AFTER
```
Each arrow on the right is now a call into the one component that owns the job.

## 3. Context

```mermaid
flowchart LR
  STU["Students (A: engine & brain, B: baselines, eval & app)"] --> SYS
  INS["Instructor / jury"] -->|"watches demos, reads report"| SYS
  subgraph SYS["Wildfire Containment RL"]
    direction TB
    CORE["simulate"] --- LEARN["learn & evaluate"] --- SHOW["show"]
  end
  COP["Copernicus DEM · ESA WorldCover"] -->|"once, offline"| SYS
  OSM["OpenStreetMap"] -->|"once, offline"| SYS
  SYS -->|"images"| GHCR["GitHub Packages"]
  SYS -->|"site"| CF["Cloudflare Workers"]
  SYS -->|"CI"| GHA["GitHub Actions"]
```
External data is fetched once and committed (D107), so everything runs offline.

## 4. Components and how they depend on each other

```mermaid
flowchart TB
  subgraph PLATFORM["platform"]
    ALMANAC
    PACT
    HANGAR
  end
  subgraph DATA["data"]
    ATLAS
  end
  subgraph CORE["core simulator (one Python process per env)"]
    ARENA --> EMBER
    ARENA --> VANGUARD
    VANGUARD --> WAYFINDER
    VANGUARD --> EMBER
    EMBER -.-> AFTERBURNER
    WAYFINDER -.-> AFTERBURNER
    ARENA --> CHRONICLE
  end
  subgraph TRAIN["training (planned)"]
    COMMANDER
  end
  subgraph EVAL["evaluation"]
    VERDICT --> DOCTRINE
    VERDICT --> LOGBOOK
  end
  subgraph DELIVERY["delivery"]
    BEACON
    PANORAMA
    SHOWCASE --> PANORAMA
  end
  COMMANDER -.-> ARENA
  VERDICT --> ARENA
  DOCTRINE --> ARENA
  BEACON --> ARENA
  ATLAS --> ARENA
  CHRONICLE -->|files| PANORAMA
  COMMANDER -->|brain trace file| PANORAMA
  BEACON -->|SSE| PANORAMA
  COMMANDER --> VERDICT
  COMMANDER --> LOGBOOK
```
Layer rule, now tested (D165): a component imports only what its `depends_on` in `components.yaml` lists, and the
lists have no cycle (`scripts/check_architecture.py`, diagram in [EXTENDING.md](EXTENDING.md) §2). So EMBER imports
neither VANGUARD nor ARENA, VANGUARD and WAYFINDER never import ARENA, and WAYFINDER no longer imports VANGUARD.

## 5. Communication map (every boundary, its channel and its measured cost)

Measured 2026-11-11, i7-13650HX, W 192, nearest-flames, training tiles, Numba on.

| From → to | Channel | Payload | Frequency | Cost |
|---|---|---|---|---|
| COMMANDER ↔ ARENA workers | SB3 `SubprocVecEnv` (spawn) + `VecMonitor`, `n_envs: auto` = logical CPUs − 2, capped at 12 workers (D207) | obs 505 KiB (float32 contract), info ~3 KiB, masks `bool[875]`, actions | per env step | measured with the removed transport: pickling ~0.1 ms, pipe round trip ~23 µs; a lockstep barrier left ~70 % of worker time idle at 14 × 1 (model) |
| ARENA → EMBER | in-process call | `ros[16,W,W]`, state | per minute (step), per wind change (ROS) | ~17 % of time |
| ARENA → VANGUARD | in-process call, `WorldContext` | orders; context with per-minute caches | per minute × 13 units | ~58 % of time (ground units) |
| **VANGUARD → WAYFINDER** | in-process call | start, goal, closed mask `bool[W,W]` | ~6 per decision | **was ~25 % of a step, 59 % repeats** → route memo (D158) |
| ARENA → CHRONICLE | in-process (record=True only) | frame dicts | per minute | off in training |
| CHRONICLE → PANORAMA | files (gzip JSON) | episode + map | per episode | offline |
| COMMANDER → PANORAMA | file (gzip JSON), `web/public/data/brain/<run>.json.gz` + `brain/index.json` (D241) | per decision: changing input channels, activations, per-unit probabilities, saliency, V / TD / GAE (8-bit maps) | once per explained episode | offline; ~25 s for 72 decisions on a laptop CPU, ~5 MB |
| BEACON → PANORAMA | HTTP + Server-Sent Events | frames, 5 per decision | paced (default 2 sim-min/s) | not compute-bound |
| ALMANAC → workers | overrides dict pickled at spawn; YAML re-read per process | small | per process | ms |
| ATLAS → ARENA | tile files → per-process tile cache (D159) | ~300 MB of tiles | once per process (was once per env) | ~98 MB per extra env (was ~312 MB) |
| SENTRY → WATCHTOWER (D228) | TCP by IP (port 8790), SIGNAL: JSON lines, HMAC-signed, numbered | status 1.2–1.5 KB, events, replies | every 5 s per hub | 0.3 KB/s per PC (measured 2026-11-25, i5-13420H) |
| WATCHTOWER → SENTRY | same connection | command {id, cmd, args} | on an admin click | pause round trip 22–23 ms |
| COMMANDER → SENTRY | file `experiments/<run>/logs/train.jsonl`, read incrementally | new records only | every 5 s | bytes added since the last read |
| WATCHTOWER ↔ LOOKOUT | HTTP + SSE on 127.0.0.1:8791 | snapshot 6 KB (3 PCs) | ≤ 2 per s, on change | ping 1.6 ms median |

## 6. One training step, end to end

As built by COMMANDER (D207): MaskablePPO over `SubprocVecEnv` workers; behaviour cloning comes before the first step.
```mermaid
sequenceDiagram
  autonumber
  participant P as COMMANDER learner
  participant W as worker process (planned)
  participant A as ARENA
  participant U as VANGUARD
  participant N as WAYFINDER (+ memo)
  participant F as EMBER
  P->>W: actions (one int[26] per env)
  W->>A: action_masks() (for the next decision) · step(action)
  loop 5 sim-minutes
    A->>U: tick
    U->>N: route? (memo hit → answer)
    U->>F: water / line
    A->>F: step(1 min)
  end
  A->>A: threat map, reward, observation
  A-->>W: obs, reward, terminated, truncated, info
  W-->>P: results (reset when an episode ends)
```
Everything from ARENA down exists and is measured (§5, §7); how workers and learner talk is the training component's
choice. Lessons from the removed transport are in [COMMANDER's technical page](components/commander/TECHNICAL.md).

## 7. Where the time goes (one env, after this pass)

```mermaid
pie title 200 decisions incl. resets, 17.4 s (2026-11-11, W 192, nearest, cProfile)
  "Engine + hand-crew scripts" : 57.6
  "Fire step + ROS rebuild" : 16.8
  "Resets" : 14.4
  "Threat map" : 4.7
  "Observation, info, reward" : 4.0
  "Helicopters, drones, bookkeeping" : 2.5
```
Before D158 the same sample took 41.9 s under cProfile with a quarter in route searches.

## 8. What this pass changed, and why

| # | Change | Component | Evidence | Result |
|---|---|---|---|---|
| D158 | **Exact route memo** (answers per closed mask; complete distance maps reused for other goals) + plain-Python `cell_index` | WAYFINDER | 59 % of route questions were repeats; 71 % unreachable (full-window search) | identical fingerprints on 32 episodes (2 policies); −6 to −9 % per decision on mixed episodes; terrain searches −76 % and ≈ 2× less CPU on a route-heavy sample |
| D159 | **RELAY**: one module for the training transport, **batched workers** (k envs per process), **per-process tile cache** (transport removed by D168; the tile cache stays) | RELAY, ARENA | lockstep efficiency 0.30 at 14 × 1 (model); ~312 MB per env from duplicated tiles | +22 % (10 × 4, same RAM) to +59 % (14 × 4) decisions/s in the model; ~98 MB per extra env |
| D160 | **Named components**, registry, two docs per component, `/component-docs` and `/system-design` skills, doc checker + test | all | — | every `src/` module owned and documented; CI-free check |
| D163 | **Unit registry + unit capabilities**: the env asks each unit, never its class | VANGUARD, ARENA, CHRONICLE, VERDICT | a unit type was hard-wired in 6 files of 4 components | one file + one registry line per type; 9 fingerprints identical |
| D164 | **Policy interface + registry**: rules and trained models by one spec | PACT, DOCTRINE, COMMANDER, VERDICT, BEACON | hand-kept dict, circular import, no way in for a trained model | `get_policy("nearest")` / `get_policy("<loader>:<path>")` everywhere |
| D165 | **Dependency rule as a test** (`depends_on`, `check_architecture.py`) | all | 2 import cycles found (ARENA ⇄ DOCTRINE, VANGUARD ⇄ WAYFINDER) | both removed; undeclared imports and cycles now fail pytest |
| D166 | **Logistics placement** out of the env (`src/env/logistics.py`) | ARENA | `_setup_world` was 180 lines with three jobs | env 721 → 605 lines; 9 fingerprints identical |
| D167 | **Cleanup + docs rule**: unused mock env, script, config key and helper removed; one policy lookup; living docs checked for stale paths | all | 23 stale paths in living docs; code kept only for compatibility | docs check in pytest; nothing left that nothing uses |
| D169 | **Architecture lock + guards**: `architecture.lock.json` (interfaces + communication per component, generated), one GitHub check per component + whole system (`architecture.yml`), PR rule (decision + human label), Claude hooks (edit check, ask before architecture edits, stop gate) and skills `/architecture-guard`, `/architecture-change` | all, HANGAR | user request: no change may drift from the agreed architecture | any public-name, communication or registry drift fails the owning component's check; no code behaviour change |
| D168 | **Training code removed, slot prepared**: RELAY, the smoke-test network, the PPO loader and scripts deleted; COMMANDER kept as a `planned` component with its allowed imports; `LOADERS` empty; unused counters and methods removed | COMMANDER, AFTERBURNER, VERDICT, EMBER, VANGUARD, WAYFINDER | team wants the training component designed from scratch | the architecture check knows `planned`; acceptance training rows NOT RUN; simulator results unchanged |
| D209 | **COMMANDER reads each unit's current order**: new PACT → COMMANDER communication (`N_SLOTS`, `VEC_GLOBAL_FIELDS`, `VEC_UNIT_FIELDS`), order map in SectorCNN + learned keep-order logit bonus | COMMANDER, PACT | orders persist only while repeated (Phase 4e); BC repeated 13 % of the teacher's kept sectors (teacher 84 %) | 92 % with map + bonus; held-out BC loss 39.3 → 15.8; lock `--decision D209` |

**Measured and deliberately not changed:** the info dict (~3 KiB, 1.1 ms ≈ 1 % of a step) and the extra mask round trip
(~23 µs): removing them would touch the contract's info keys or the learning library's internals for < 1 %.

## 9. Deployment views

```mermaid
flowchart TB
  subgraph LAPTOP["Training laptop (i7-13650HX 14 cores, RTX 4050, 16 GB) · COMMANDER (D207)"]
    subgraph LP["learner process"]
      PPO["COMMANDER: learner + network (CUDA)"]
      BUF["rollout buffer"]
    end
    subgraph WK["N worker processes (1 BLAS thread each, src/parallel.py)"]
      ENV["ARENA ⊃ EMBER, VANGUARD, WAYFINDER, AFTERBURNER"]
      TC[("tile cache per process")]
    end
    EXP[("experiments/&lt;run&gt;/ (LOGBOOK)")]
    PPO <-->|pipes| WK
    PPO --> EXP
  end
  subgraph DEMO["Demo"]
    BE["BEACON :8765"] -->|SSE| WEB["PANORAMA (Vite dev or nginx image)"]
  end
  subgraph CLOUD["Hosted"]
    CFW["SHOWCASE on Cloudflare Workers (+ /simulator/)"]
    GH["GitHub Actions (HANGAR) → GHCR images"]
  end
```
Memory measured with the removed transport on 16 GB: ~660 MB per worker process + ~100 MB per extra env in the same
process (D159; the per-process tile cache that makes the second number possible stays).

## 10. Performance budget and status

| Budget (`PROJECT.md` §15, D89 at W 192) | Target | Latest | Note |
|---|---|---|---|
| Fire only | ≥ 1,000 steps/s | 1,017 (W 128, 2026-10-22) | EMBER |
| Full env per process | ≥ 30 decisions/s | 13.5 (nearest) – 18.4 (line_ahead) /s on mixed train episodes, 2026-11-11 | below budget: the unit doctrine of Batch 1 added much work since the budget was set; D158 recovered 6–9 % |
| Training aggregate incl. learning | ≥ 75 decisions/s | 93.3 (2026-10-24, removed PPO smoke test; one env then 53–60 /s) | no training code since D168: the training component measures it; the acceptance rows say NOT RUN. One env is now 13.5–18.4 /s, so training will be env-bound |

## 11. Next steps for the training phase (ranked by measured payoff)
1. **Write the training component in its slot** ([EXTENDING.md](EXTENDING.md) §4) and measure the training budget
   with it; several envs per worker process paid +22 % in the model of the removed transport (D159).
2. **VANGUARD safety analysis** (`_safety_retreat` 27 %, `road_escape`/`open_pieces` 16 %, `local_arrival_min` 10 % of a
   step): profile and restrict to the fire's box.
3. **Hide resets** (14 % of time; ~0.4–0.8 s inside one worker's step): prepare the next episode while waiting.
4. An asynchronous collector would remove the barrier entirely (model ceiling ~169 decisions/s at 14 cores) but needs
   a different algorithm setup; only worth it if 1–3 are not enough.

## 12. How to keep this document true
`/system-design` for structural changes, `/component-docs` per touched component, `/docs-sync` before every PR;
`uv run python scripts/check_component_docs.py` (also `tests/test_component_docs.py`) and
`uv run python scripts/check_architecture.py` (also `tests/test_architecture.py`, `tests/test_architecture_lock.py`).
A change to how components depend on or talk to each other is an architecture change: `/architecture-change`, then
`check_architecture.py --write-lock --decision Dnnn` (D169).
