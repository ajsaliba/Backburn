# 🔥 Wildfire Commander: User Guide

> **COE550 Reinforcement Learning · LAU · Fall 2026** · Charbel Chaaya & Antonios Saliba
> **Part A** (§1–2) explains the project in plain words. **Part B** (§3–9) is the hands-on guide: install, commands, workflows.
> For how the code is built inside, see [`ARCHITECTURE.md`](ARCHITECTURE.md). Checked against `main` @ `806e4b3` on 2026-10-17.

---

# Part A · What it is

## 1. The project in plain words

A wildfire starts somewhere on a **real map of Lebanon** (Chouf, Akkar, Bentael, Damour, Horsh Ehden and 60 more places).
An AI **commander** gets a report every 5 simulated minutes. It decides, for each **helicopter** and each **fire-engine crew**,
*where* to go (one of 64 squares: 480 m with the 128-cell window, 720 m with 192) and *what* to do: drop water, cut a firebreak, spray, refill, pull back.
The crews and helicopters then carry out the order by themselves: they fly, drive, refill and refuel, and flee if the fire comes close.

The commander is scored on **what burns** (villages ≫ cedar reserves > farms > forest > shrub > grass), on **keeping
crews safe**, and lightly on flying time. It learns by trial and error (**reinforcement learning**). It is then tested on
**fires and places it has never seen**, against simple hand-written rules. We report honestly whether it does better.

**What makes the fire believable:** the speed at which fire spreads comes from the **Rothermel (1972)** model used by
real fire services, with wind, slope, fuel type and fuel dryness. It's checked against published values, and the fire
front moves within ±1 % of the model's speed. Fire spreads in **16 directions**, so its shape follows the wind ellipse;
the wind **wanders slowly** around its forecast and can **shift**; burning edges go out after at most 2 h of
smouldering; crown fires throw embers up to 600 m. Every simulator version is tagged (`docs/releases/`), and every
result records `sim_version` + `config_hash`, so numbers from different versions never get mixed.

## 2. The pieces you can see and run

| Piece | What you do with it | Status (2026-10-17) |
|---|---|---|
| **Simulator** (Python) | The real fire, units and scoring. Everything is trained and measured here | ✅ frozen as `sim-v1` |
| **Baselines** | Simple rules to beat: do nothing, random, nearest flames (more coming) | ✅ 1–3 |
| **Evaluation** | Run rules or an agent on a fixed set of scenarios and get averages with error bars | ✅ |
| **Web viewer** | Watch a recorded fire in 3D in the browser (no server) | ✅ |
| **Unreal Engine viewer `WildfireSim`** | Watch the *same* simulator in Unreal: demo loop, or driven live from Python | ✅ built, bridge check pending |
| **Unreal Engine project `Wildfire`** (standalone) | Rich 3D view; pick a seed or click to start a fire | ⚠️ **demo only**: its fire physics is a separate, untested copy |
| **Learning** (value iteration, Q-learning, PPO) | Train the commander | ⬜ not started |
| **Live mode** (pick a map, click a fire, the trained agent responds) | Final demo | ⬜ planned (Unreal client + Python server) |

> [!IMPORTANT]
> **Golden rule:** the Python simulator decides what burns. Viewers only draw it. The `WildfireSim` Unreal project is
> allowed to run the physics because 13 tests prove it gives *exactly* the same fire as Python. The standalone `Wildfire`
> project is not proven yet, so never train, evaluate or report numbers with it.

---

# Part B · How to use it

## 3. Install (Windows laptop)

| Step | Command | Check |
|---|---|---|
| 1. uv (Python manager) | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"`, then **open a new terminal** | `uv --version` |
| 2. Python 3.11 | `uv python install 3.11` | — |
| 3. Everything Python, **one command** | `uv sync --extra gis --extra rl --extra speed` | `uv run python -c "import rasterio, torch, numba"` |
| 4. GPU for training | `uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"` | `2.14.1+cu130 True` |
| 5. Web viewer | `npm --prefix web ci` | — |
| 6. Data | nothing to do: all 65 tiles (`data/maps/`) and their road caches (`data/roads/`) come with the repo (53 MB, D107); `git pull` updates them | `ls data/maps` shows 65 folders |
| 7. Tests | `uv run pytest` | all green (the 13 C++ parity tests are skipped: `WildfireCore` frozen at sim-v1, decision 2026-10-18) |

> [!WARNING]
> Never run `uv sync --extra gis` and `uv sync --extra rl` separately: each `uv sync` removes the extras you didn't name.

**Chrome on the NVIDIA GPU** (otherwise the web viewer crawls): Windows Settings › System › Display › Graphics › Chrome → *High
performance* **and** NVIDIA Control Panel › Manage 3D settings › Program settings › Chrome → *High-performance NVIDIA processor*.
Check: open the viewer with `?perf=1`; the overlay must end with **NVIDIA GeForce RTX 4050**.

**Unreal (only if you want the 3D Unreal view):** Unreal Engine **5.8** (Epic Games Launcher, ~40–60 GB) + Visual Studio 2022
17.14+ with *Game development with C++* and a Windows 11 SDK ≥ 10.0.22621. Full walkthrough: `docs/unreal-setup-guide.md`.

## 4. Quick start (5 minutes)

```powershell
uv sync --extra gis --extra rl --extra speed
uv run pytest
uv run python scripts/make_sample_episode.py --policy nearest --seed 7 --tile bank_28
npm --prefix web run build ; npm --prefix web run preview          # open http://localhost:4173, pick the run
uv run python -m src.eval.run_set --set val                        # baselines on the 60 validation scenarios
```

## 5. Command reference

### 5.1 Simulator, baselines, evaluation (Python)
| Task | Command | Notes |
|---|---|---|
| All tests | `uv run pytest` | In Claude Code: the `test-runner` subagent |
| Lint | `uv run ruff check .` | CI runs it too |
| Contract check | `uv run python scripts/check_contract_sync.py` | Python ↔ TypeScript |
| Speed benchmark | `uv run python scripts/benchmark.py [--workers 10] [--scenarios 60] [--window 128\|192] [--threat-pool 1\|2]` | Budgets: fire ≥ 1,000 steps/s · env ≥ 30 decisions/s at W 192 (≥ 50 at other windows; training speed is measured by the PPO smoke test). `WILDFIRE_NUMBA=0` runs without Numba. Prints the 10-worker number two ways (÷ slowest worker, busy workers); real training speed comes from the smoke test |
| PPO smoke test | `uv run python scripts/ppo_smoke.py [--decisions 100000] [--workers 14] [--window 128] [--compact-obs] [--torch-threads 4] [--n-steps 512] [--threat-pool 1\|2] [--skip-eval] [--label x]` | Needs `uv sync --extra rl --extra gis --extra speed` + GPU. ~25 min training + ~2 min val eval. Checks masks, TensorBoard, checkpoint, val eval; NOT a result |
| SIM-V2 acceptance | `uv run python scripts/acceptance.py [--window 192] [--workers 14] [--skip-ppo] [--skip-tests]` | One PASS/FAIL table: physics, difficulty (Phase 5 targets), speed, pipeline (`docs/audit/simv2/ACCEPTANCE.md`). ~8 min; commit first (the PPO run records the commit) |
| Window edge reach | `uv run python scripts/diag_window.py [--windows 128 160 192 256]` | Share of val fires reaching the window border, per size (Phase 2) |
| Numba = NumPy check | `uv run python scripts/check_accel.py [--episodes 12 45 6 49 22]` | Plays val fires with and without Numba, compares every minute (fire arrays, units, actions, rewards, obs); exit 1 if anything differs. ~2 min |
| Threat map 30 m vs 60 m | `uv run python scripts/compare_threat.py` | D88 measured alone: map difference, ms per call, escape / value lost with pool 1 vs 2. ~1 min |
| Env profile | `uv run python scripts/profile_env.py [--windows 128 192] [--scenarios 20]` | ms per decision per env part, one process |
| Fire figures | `uv run python scripts/figure_phase1b.py [--window 128\|192] [--specs name=val_id ...] [--prefix p]` | 3 top-down fires with the current configs; title shows X and the config hash |
| Record an episode | `uv run python scripts/make_sample_episode.py --policy do_nothing\|random\|nearest --seed N [--tile ID \| --split train\|val] [--fleet H,E,C,D] [--fires K]` | Writes `web/public/data/runs/<run>.json.gz` + `maps/<map>.json` + `runs/index.json`. **Never a test tile** |
| Evaluate (validation) | `uv run python -m src.eval.run_set --set val [--policies do_nothing random nearest] [--limit N]` | → `experiments/<run_id>/` (CSV, 95 % CIs, paired differences, plot) |
| Sensitivity run | `... run_set --set val --config fire.wet.duration_min=15` | Any `section.key=value` |
| **Final** test evaluation | `uv run python -m src.eval.run_set --set test --final` | ⛔ Final report only. Never tune on it |
| Realism audit | `uv run python scripts/realism_audit.py direction\|val\|islands` | Writes `experiments/<stamp>_realism_*` |
| Fire direction / shape check | `uv run python scripts/diag_fire_direction.py [lean\|shape\|dirs\|edge]` | Phase 0 lean, L/B vs Anderson, 16 direction rates, edge reach |
| Smoulder rule check | `uv run python scripts/diag_smoulder.py [--waits off 60 120 240]` | Cells still burning, fires out, burned ha, edge reach per X (validation set) |
| Fire-speed statistics | `uv run python scripts/ros_stats.py` | Max / p90 ROS, % at cap |
| Roads + real places (D101) | `uv run python scripts/fetch_tile_roads.py [tile ...]` then `uv run python scripts/phase4b_geography.py` | Overpass API, ~0.4 MB gz per tile, 1–10 min per tile depending on the server |
| Lebanon tile bank | `uv run python scripts/fetch_tile_sources.py` then `uv run python scripts/build_tile_bank.py [--build] [--check-holdout]` | Needs `--extra gis`; sources 233 MB once, then the bank builds in ~20 s |
| Rebuilt tiles = old centre? | `uv run python scripts/check_tile_centres.py --old <backup dir> --all` | Central 256² cell for cell vs the old tiles (D90) |
| Scenario sets | `uv run python scripts/make_scenario_set.py --set test\|val` | 🔒 refuses to overwrite a frozen set |
| PPO throughput check | `uv run python scripts/ppo_throughput_check.py` | Measures speed only, nothing is kept |
| Inspect a big file | `uv run python scripts/inspect_artifact.py <path>` | Instead of opening `.npz` / episodes |

### 5.2 Web viewer
| Task | Command |
|---|---|
| Dev server | `npm --prefix web run dev` → http://localhost:5173 (the interface: [README › The web viewer](../README.md#the-web-viewer), [how-viewer-works › Interface](how-viewer-works.md#interface)) |
| Fast production preview | `npm --prefix web run build ; npm --prefix web run preview` → http://localhost:4173 |
| Typecheck | `npm --prefix web run typecheck` |
| Browser tests | `cd web ; npx playwright test` (set `PW_CHANNEL=chrome` to use your Chrome) |
| Viewer screenshots for the docs | build and preview on port 4173, then `cd web ; node scripts/docs-shots.mjs` |
| Website screenshots and hero clip | in `site/`: `npm run build`, `$env:PORT=3001; npm start`; then in `web/`: `node scripts/site-shots.mjs <dir>` and `node scripts/site-hero-video.mjs <dir>` |

### 5.3 Unreal `WildfireSim` (the 3D viewer; its C++ physics is frozen at sim-v1)
Since 2026-10-29 (team, D98) both Unreal projects are **frozen**: the demo viewer is the web viewer. Since 2026-10-18 (D59) Unreal had been for demo and visualization only. Demo mode and `UnrealWildfireEnv` still run the frozen
sim-v1 C++ core, so use them only to show sim-v1; sim-v2 episodes will be replayed or streamed from Python (SIMV2_BRIEF Phase 7).
| Task | Command |
|---|---|
| Which engine/project will be used | `uv run python scripts/run_unreal.py where` |
| Compile | `uv run python scripts/run_unreal.py build` (first build ~15 min) |
| **Demo**: baselines fight the demo fires | `uv run python scripts/run_unreal.py game --windowed --speed 10` |
| **Bridge**: Python drives, Unreal shows | ① `uv run python scripts/run_unreal.py game --bridge --port 7777` ② `uv run python scripts/watch_in_unreal.py --policy nearest --episodes 3 [--record DIR]` |
| Editor | `uv run python scripts/run_unreal.py editor`, then **Play** |
| Standalone .exe | `uv run python scripts/run_unreal.py package` |
| New demo scenarios | `uv run python scripts/export_ue_scenarios.py --seeds 0 1 2` (training split only) |
| The frozen sim-v1 C++ core without Unreal | `uv run python scripts/build_ue_core.py --test` → `UnrealWildfireEnv(transport="headless")` (sim-v1 only) |
| Change how things look (no compile) | edit `unreal/WildfireSim/Content/Visuals/objects.json` → `uv run pytest tests/test_ue_visuals.py` |

In-game keys: **W/A/S/D** pan · **Q/E** turn · **R/F** tilt · wheel or **Z/X** zoom · right-drag orbit · **T** top view · **Space** pause ·
**+/-** speed · **N** next scenario · **B** restart · **P** demo policy · **L** day/night.

### 5.4 Unreal `Wildfire` (standalone, ⚠️ demo only)
Working copy: `Documents/Unreal Projects/Wildfire`. The repo copy in `unreal/Wildfire/` is refreshed with `scripts/sync_unreal_project.py`.
Setup, switches (`-WildfireTile=`, `-WildfireSeed=`, `-WildfireCommander=`…) and keys (**Ctrl+click** = start a fire, **1–6**
= follow a unit, **T** threat map, **G** sectors): `unreal/Wildfire/README.md`. Its physics is retired (S1, D59): its training server
and evaluation commandlet are **never** used for results; only its view code is reused.

## 6. Main workflows

### 6.1 Watch a policy on a map
Record an episode (§5.1) → open the web viewer → pick it in **Episode** → ▶ (speed 1×–40×). Unreal live view of Python episodes: SIMV2_BRIEF Phase 7 (not built yet).

### 6.2 Compare policies fairly
`run_set --set val`, then read the **paired** differences and the per-tile summary (losses are heavy-tailed). Report the Bentael
(held-out) rows separately from the Chouf/Akkar rows (training tiles).

### 6.3 Change a number
`configs/*.yaml` → `docs/knowledge/assumptions.md` → `PROJECT.md` §16 row → if it changes the physics: `configs/sim.yaml`
`sim_version + 1`, re-run the baselines, regenerate the viewer episode files, tag `sim-vN`.

### 6.4 Change the physics
Measure first and after: `uv run python scripts/diag_fire_direction.py all --label before|after` (Phase 0 lean,
L/B vs Anderson, 16-direction rates, window-edge reach → `experiments/`), plus `scripts/benchmark.py`.
Python only (`src/fire|units|env`) with its tests (`/physics-acceptance`) → `physics-reviewer` → update `docs/how-*-works.md`.
No C++ port: `WildfireCore` is frozen at sim-v1 (decision 2026-10-18, D59).

### 6.5 Change the contract
`/contract-change` skill: `src/contract.py`, `web/src/contract.ts`, `CONTRACT_VERSION + 1`, §16 row, regenerate episodes
(the C++ mirrors stay at v1 with the frozen core). Every trained model becomes invalid.

### 6.6 Git and pull requests
```powershell
git checkout main ; git pull
git checkout -b feat/<topic>          # prefixes CI expects: feat/ fix/ chore/ contract/ exp/
# … small commits …
git push -u origin feat/<topic>       # open a PR into main; CI must be green; the other teammate reviews
```
Frozen states are tags: `test-set-v1`, `sim-v1`. The CI blocks a PR that edits the frozen sets.

### 6.7 End of a work session (5 minutes)
Add a `docs/JOURNAL.md` entry → tick the tracker tasks → add a line to `docs/REPORT_NOTES.md` if a result or lesson appeared → commit.

## 7. Configuration files
| File | Holds |
|---|---|
| `configs/fire.yaml` | fuel models, wind factors, moisture cycle, 16 spread directions, smoulder rule (120 min), spotting (crown 600 m), crown proxy, caps, sub-steps, wet time, water amounts |
| `configs/units.yaml` | helicopter / crew / drone speeds, tanks, rates, endurance, routing, bases, delays |
| `configs/scenario.yaml` | how training episodes are sampled (wind + wind walk + shift 18 %, moisture, start hour 1/3 day like the frozen sets, second fire 32 %, `n_fires` + `extra_fire_delay_min` for several fires on purpose (D121), variation) |
| `configs/reward.yaml` | `V_norm` 1000 · `C_crew` 5000 · `c_fly` 1 · `B_out` 500 · value weights |
| `configs/tiles.yaml` · `tile_bank.yaml` | tiles, splits, hold-out regions |
| `configs/sim.yaml` | `sim_version` (1) |
| `configs/test_set.yaml` · `val_set.yaml` | 🔒 frozen scenarios |
| `unreal/WildfireSim/Content/Visuals/objects.json` | how every object looks in Unreal (view only) |

## 8. Troubleshooting
| Symptom | Fix |
|---|---|
| Web viewer slow | Chrome on the Intel GPU → §3; check `?perf=1` |
| `rasterio` (or Numba) vanished | `uv sync --extra gis --extra rl --extra speed` (one command; leaving out `speed` uninstalls Numba and the env runs slower) |
| `torch.cuda.is_available()` is False | re-run the one-command sync; the lock pins the cu130 build |
| Workers run out of memory | use `src.parallel.single_threaded_workers()` |
| rasterio PROJ errors | handled automatically (`build_tile.use_bundled_proj_data()`) |
| Edit to a frozen set blocked | intended (hook + CI) |
| Unreal "5.8 not found" | `--engine "D:\\Epic\\UE_5.8"` or set `UE_ROOT` |
| Unreal scene washed out / grey | `-WildfireExposure=-2`; see `unreal/README.md` §5 |
| `ConnectionRefusedError` from Python | Unreal not in Bridge mode or another port; the HUD shows the port |
| Browser test flaky "flying N,E,S,W" | known flake (~1 in 3) |

## Data sources and attribution
Copernicus DEM GLO-30 (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA) · ESA WorldCover 2021 v200 (© ESA WorldCover project, CC BY 4.0) · OpenStreetMap roads, places, coastline and water bodies (© OpenStreetMap contributors, ODbL 1.0, openstreetmap.org/copyright).
The tiles in `data/maps/` are derived from Copernicus DEM + WorldCover; `data/roads/` and `data/geo/` come from OpenStreetMap and stay under the ODbL.

## 9. Glossary
**Episode** one fire, ≤ 6 h = 72 decisions · **Sector** one of 8 × 8 = 64 squares of the window (480 m at W 128) · **Escape** the fire reached the window border: initial attack failed, the episode ends · **ROS** rate of spread (m/min) · **WET** recently
watered cell (delays the fire ~30 min) · **FIREBREAK** cut line (holds; embers can jump it) · **Truncated** time limit reached (the agent
estimates the rest) vs **terminated** (fire out) · **Baseline** hand-written rule · **sim-v1** frozen simulator · **Parity** two
implementations giving identical results (Python ↔ C++ for sim-v1; frozen since 2026-10-18) · **Bridge** the TCP connection between
Python and Unreal (from sim-v2 on it carries Python frames to the Unreal viewer).
