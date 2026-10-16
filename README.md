# Wildfire-Multi-Agent — RL commander for wildfire containment

COE550 Reinforcement Learning, LAU (Fall 2026). An RL **commander** learns to send helicopters, engine
crews and drones to contain a simulated wildfire on **real Lebanese terrain** (Copernicus DEM + ESA
WorldCover), and is evaluated against dispatch rules on maps, fires and winds it never trained on.
Full spec, plan and decision log: [`PROJECT.md`](PROJECT.md). Knowledge base: [`docs/knowledge/`](docs/knowledge/README.md).

![Viewer: Chouf, minute 200](docs/figures/viewer_chouf_s8.png)

## What is built

| Part | Where | Status |
|---|---|---|
| Contract v1 (Python + TypeScript mirror) | `src/contract.py`, `web/src/contract.ts` | frozen 2026-10-13 |
| Rothermel fire engine (moisture cycle, wind/slope ellipse, spotting, wet/firebreak) | `src/fire/` | within 8 % of Anderson (1982) |
| Real tiles: Chouf, Bentael, Akkar (train) · Damour/Mechref (held out) | `src/mapprep/`, `data/maps/` | built |
| Helicopter / engine-crew / drone scripts | `src/units/` | refill cycle = 2d/v + fill (tested) |
| Gymnasium `WildfireEnv` + threat map + masks + recorder + mock env | `src/env/` | passes Gymnasium checker |
| Baselines 1–3 (do nothing, random, nearest flames) | `src/baselines/simple.py` | |
| 2.5D replay viewer (React Three Fiber) | `web/` | static, no backend needed |
| **Unreal Engine 5.8 simulator**: same physics in C++ (plugin `WildfireCore`), 3D view, Demo + Bridge modes | `unreal/`, `src/ue_bridge/` | C++ core = Python cell by cell (13 parity tests); UE side awaiting its first build ([`unreal/README.md`](unreal/README.md) §6) |

## Setup (Windows, Python 3.11 via uv)

```text
uv sync --extra gis --extra rl   # everything: core + rasterio (tiles) + CUDA PyTorch, SB3, sb3-contrib, TensorBoard
npm --prefix web ci              # viewer
```

Use **one** `uv sync` with all the extras you need: each `uv sync` makes the environment match exactly what you
asked for, so `uv sync --extra rl` on its own uninstalls rasterio (and vice versa).
**GPU (RTX 4050):** `pyproject.toml` pins torch to the official CUDA 13.0 wheels (`pytorch-cu130` index, needs an
NVIDIA driver that supports CUDA ≥ 13.0). Check it with
`uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"`
→ expect `2.x.x+cu130 True NVIDIA GeForce RTX 4050 Laptop GPU`.

## Run

```text
uv run pytest                                              # full suite incl. §15 sanity + Unreal parity tests
uv run python scripts/benchmark.py                         # fire ≥1,000 steps/s · env ≈90 decisions/s
uv run python -m src.mapprep.build_tile --tile chouf_01    # rebuild a tile from public data
uv run python -m src.env.debug_view --policy nearest       # matplotlib fallback animation
uv run python scripts/make_sample_episode.py               # record demo episodes for the viewer
npm --prefix web run dev                                   # 3D viewer at http://localhost:5173
```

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

```text
uv run python scripts/run_unreal.py where                   # which Unreal install + project will be used
uv run python scripts/run_unreal.py game --windowed         # build + run: Demo mode, baselines fight scenario fires
uv run python scripts/run_unreal.py game --bridge           # build + run: waits for Python on 127.0.0.1:7777
uv run python scripts/watch_in_unreal.py --episodes 3       # Python plays nearest-flames episodes in that window
uv run python scripts/run_unreal.py editor                  # open in the Unreal Editor, then press Play
uv run python scripts/run_unreal.py package                 # standalone unreal/Packaged/Windows/WildfireSim.exe
```

Same C++ simulator without Unreal (tests, 2-5x faster headless runs):

```text
uv run python scripts/build_ue_core.py --test               # CMake + MSVC or MinGW g++
uv run python scripts/watch_in_unreal.py --transport headless
```

```python
from src.ue_bridge import UnrealWildfireEnv
env = UnrealWildfireEnv(transport="tcp")       # or transport="headless"; same API, spaces and masks as WildfireEnv
```

## For Claude Code sessions

`CLAUDE.md` (auto-loaded) + `.claude/` provide hooks, skills (`/session-ritual`, `/env-dev`, `/fire-physics`,
`/map-tiles`, `/viewer-dev`, `/experiment-run`, `/contract-change`, `/feature-branch`, `/sanity-check`, `/realism-audit`) and
subagents (`test-runner`, `physics-reviewer`, `contract-guardian`, `module-explainer`).

## Data sources

Copernicus DEM GLO-30 (© DLR/Airbus, ESA) · ESA WorldCover 2021 v200 (CC-BY 4.0) · fuel models: Anderson (1982);
moisture scenarios: Scott & Burgan (2005).
