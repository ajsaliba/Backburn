# Wildfire-Multi-Agent — RL commander for wildfire containment

COE550 Reinforcement Learning, LAU (Fall 2026). An RL **commander** learns to send helicopters, engine
crews and drones to contain a simulated wildfire on **real Lebanese terrain** (Copernicus DEM + ESA
WorldCover). It is evaluated against dispatch rules and an optimization baseline on maps, fires and winds it never
trained on.

- Full spec, plan and decision log: [`PROJECT.md`](PROJECT.md)
- Knowledge base (module map, assumptions, decisions): [`docs/knowledge/`](docs/knowledge/README.md)

![Viewer overview: nearest-flames baseline on Lebanon tile bank_28, T+2:30](docs/figures/screens/viewer-overview.jpg)

## Status (main, 2026-10-16)
Simulator **sim-v1** is frozen (`config_hash 018aa74ef341`). Baselines 1–3 have been evaluated on the frozen
validation set. The realism audit (Part A) found no wind or slope direction bug, and its follow-up fixes (Part B)
are waiting for team approval. PPO training has not started yet.

| Part | Where | Status | Doc |
|---|---|---|---|
| Contract v1 (Python + TypeScript mirror) | `src/contract.py`, `web/src/contract.ts` | frozen 2026-10-13 | [§5 of PROJECT.md](PROJECT.md) |
| Rothermel fire engine (moisture cycle, wind/slope ellipse, spotting, crown proxy, wet/firebreak) | `src/fire/` | within 8 % of Anderson (1982) | [how-fire-works](docs/how-fire-works.md) |
| Real tiles + 60-tile Lebanon bank, geographic hold-out (test: Damour–Mechref, Horsh Ehden · val: Bentael) | `src/mapprep/`, `scripts/build_tile_bank.py` | built; test/val sets frozen (`test-set-v1`) | [how-maps-work](docs/how-maps-work.md) |
| Helicopter / engine-crew / drone scripts, bases, terrain-aware crew routing (Dijkstra) | `src/units/` | drones disabled in v1 | [how-units-work](docs/how-units-work.md) |
| Gymnasium `WildfireEnv` (threat map, masks, reward, recorder, mock env) | `src/env/` | passes the Gymnasium checker | [how-env-works](docs/how-env-works.md) |
| Baselines 1–3, evaluation harness (bootstrap CIs, paired differences), realism probes | `src/baselines/`, `src/eval/` | val results in `experiments/` | [how-eval-works](docs/how-eval-works.md) |
| 2.5D replay viewer (React Three Fiber) | `web/` | static, no backend needed | [how-viewer-works](docs/how-viewer-works.md) |
| **Unreal Engine 5.8 project** (demo/visualization; its sim-v1 C++ physics `WildfireCore` is **frozen**, decision 2026-10-18), 3D view, Demo + Bridge modes, `UnrealWildfireEnv` | `unreal/`, `src/ue_bridge/` | sim-v1 C++ core = Python cell by cell (13 parity tests, now skipped); Python is the only simulator from sim-v2 on; UE side built and running (2026-10-17); objects (trees, houses, AB 212, 4×4 engine, drone, fire) described as data in `Content/Visuals/objects.json` | [how-unreal-works](docs/how-unreal-works.md) · [run guide](unreal/README.md) |
| Baselines 4–6, abstract MDP, PPO, FastAPI live mode | — | planned (`PROJECT.md` §13) | |

### Baselines 1–3 on the frozen validation set (sim-v1, 60 scenarios)
These come from `experiments/20261015-1034_eval_val`. Brackets show the 95 % bootstrap CI. Details are in
[how-eval-works](docs/how-eval-works.md).

| Policy | Value lost (pts) | Burned (ha) | Fires put out |
|---|---|---|---|
| do nothing | 7,124 [3,884, 10,739] | 177 [122, 236] | 0 % |
| random | 7,028 [3,844, 10,533] | 177 [122, 235] | 0 % |
| nearest flames | 5,755 [2,819, 9,137] | 146 [92, 206] | 42 % [30, 55] |

## Screenshots
| | |
|---|---|
| ![Fire close-up](docs/figures/screens/viewer-fire.jpg) | ![Top-down view of Chouf](docs/figures/screens/viewer-top.jpg) |
| Fire close-up: burned ground and smouldering cells around village houses | Top view (north up), Chouf: the fire runs NW with a SE wind |
| ![Helibase](docs/figures/screens/viewer-helibase.jpg) | ![Following a helicopter](docs/figures/screens/viewer-follow-heli.jpg) |
| Helibase: pads, hangar and fuel tanks at true size | Following helicopter 1 on a DROP order |

| Chouf training tile (hillshade · land cover · value) | Matplotlib debug view (nearest flames) |
|---|---|
| ![Chouf tile](docs/figures/tile_chouf_01.png) | ![Debug view](docs/figures/debug_nearest_s3.gif) |

To refresh the viewer screenshots, run `npm --prefix web run build`, then `npm --prefix web run preview -- --port 4173`,
then `cd web && node scripts/docs-shots.mjs`.

## Setup (Windows, Python 3.11 via uv)
```
uv sync --extra gis --extra rl   # everything: core + rasterio (tiles) + CUDA PyTorch, SB3, sb3-contrib, TensorBoard
npm --prefix web ci              # viewer
```
Run **one** `uv sync` that lists every extra you need. Each `uv sync` makes the environment match exactly what you
asked for, so running `uv sync --extra rl` on its own uninstalls rasterio, and the reverse is also true.

**GPU:** `pyproject.toml` pins torch to the official CUDA 13.0 wheels (the `pytorch-cu130` index). These need an
NVIDIA driver that supports CUDA ≥ 13.0. To check:
`uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"`.

## Run
```
uv run pytest                                                       # unit + §15 sanity tests (C++ parity skipped: frozen at sim-v1)
uv run python scripts/benchmark.py                                  # fire ≥1,000 steps/s · env ≥50 dec/s · 10 workers ≥300 dec/s
uv run python -m src.mapprep.build_tile --tile chouf_01             # rebuild a named tile from public data
uv run python scripts/build_tile_bank.py --build                    # rebuild the 60-tile training bank
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest   # evaluation → experiments/
uv run python scripts/realism_audit.py val                          # realism probes (direction, islands, difficulty)
uv run python -m src.env.debug_view --policy nearest                # matplotlib fallback animation
uv run python scripts/make_sample_episode.py                        # record demo episodes for the viewer
npm --prefix web run dev                                            # 3D viewer at http://localhost:5173
```
The test set is refused unless you pass `--final`. Use it only for the final report (CLAUDE.md rule 2).

```python
from src.env.wildfire_env import WildfireEnv
env = WildfireEnv()                      # train tiles; WildfireEnv(split="test") for held-out evaluation
obs, info = env.reset(seed=0)            # obs = {"grid": float32[14,128,128], "vec": float32[85]}
obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=...))
env.action_masks()                       # for sb3-contrib MaskablePPO
```

## Run in Unreal Engine 5.8
Needs Unreal Engine 5.8 (Epic Games Launcher) + Visual Studio 2022 17.14+/2026 with "Game development with C++".
Full guide (install, build, editor, packaging, controls, troubleshooting): [`unreal/README.md`](unreal/README.md).
```
uv run python scripts/run_unreal.py where                   # which Unreal install + project will be used
uv run python scripts/run_unreal.py game --windowed         # build + run: Demo mode, baselines fight scenario fires
uv run python scripts/run_unreal.py game --bridge           # build + run: waits for Python on 127.0.0.1:7777
uv run python scripts/watch_in_unreal.py --episodes 3       # Python plays nearest-flames episodes in that window
uv run python scripts/run_unreal.py editor                  # open in the Unreal Editor, then press Play
uv run python scripts/run_unreal.py package                 # standalone unreal/Packaged/Windows/WildfireSim.exe
```
The same C++ simulator without Unreal (tests, 2–5× faster headless runs):
```
uv run python scripts/build_ue_core.py --test               # CMake + MSVC or MinGW g++
uv run python scripts/watch_in_unreal.py --transport headless
```
```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="tcp")       # or transport="headless"; same API, spaces and masks as WildfireEnv
```

## Repository layout
| Path | What |
|---|---|
| `src/contract.py` · `src/config.py` | frozen constants and enums · loads `configs/*.yaml` into one `SimConfig` |
| `src/fire/` · `src/mapprep/` · `src/units/` · `src/env/` | physics · terrain tiles · unit scripts · Gymnasium env |
| `src/baselines/` · `src/eval/` · `src/experiments.py` · `src/parallel.py` | baselines · eval harness + realism probes · run folders · worker pools |
| `configs/` | every tunable number (`fire`, `units`, `scenario`, `reward`, `tiles`, `tile_bank`) + the frozen `test_set` / `val_set` |
| `scripts/` | benchmark, tile bank, scenario sets, sample episodes, realism audit, artifact inspector, contract sync check, Unreal build/run (`build_ue_core.py`, `run_unreal.py`, `watch_in_unreal.py`, `export_ue_scenarios.py`) |
| `experiments/` | one folder per run: config, seed, git commit, results |
| `web/` | Vite + React + TypeScript + Tailwind + React Three Fiber viewer |
| `unreal/` · `src/ue_bridge/` | Unreal Engine 5.8 project + C++ simulator core (mirror of the Python physics) · Python bridge `UnrealWildfireEnv` |
| `docs/` | how-it-works guides, knowledge base, audits, work log |

## For Claude Code sessions
`CLAUDE.md` (loaded automatically) and `.claude/` provide hooks, skills (`/session-ritual`, `/env-dev`,
`/fire-physics`, `/map-tiles`, `/viewer-dev`, `/experiment-run`, `/contract-change`, `/feature-branch`,
`/sanity-check`, `/realism-audit`) and subagents (`test-runner`, `physics-reviewer`, `contract-guardian`,
`module-explainer`).

## License and data
The code is released under the [MIT License](LICENSE). The map data comes from third parties and keeps its own
licence:
Copernicus DEM GLO-30 (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS
by the European Union and ESA) · ESA WorldCover 2021 v200 (© ESA WorldCover project, CC BY 4.0).
Fuel models come from Anderson (1982) and moisture scenarios from Scott & Burgan (2005).
