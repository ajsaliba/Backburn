# Wildfire-Multi-Agent

**Reinforcement-learning wildfire commander.** An RL commander learns to send helicopters, engine crews, hand crews and
drones to contain a simulated wildfire on real Lebanese terrain. It is tested against dispatch rules on maps, fires and
winds it never trained on.

The Wildfire-Multi-Agent name identifies the official project at
[wildfire-rl-site.ajsaliba.workers.dev](https://wildfire-rl-site.ajsaliba.workers.dev/) and this repository, so please
don't present a fork as the official project.

[![GitHub stars](https://img.shields.io/github/stars/ajsaliba/Wildfire-Multi-Agent?style=social)](https://github.com/ajsaliba/Wildfire-Multi-Agent/stargazers)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=flat&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Last commit](https://img.shields.io/github/last-commit/ajsaliba/Wildfire-Multi-Agent)](https://github.com/ajsaliba/Wildfire-Multi-Agent/commits/main)
[![Latest release](https://img.shields.io/github/v/release/ajsaliba/Wildfire-Multi-Agent?style=flat)](https://github.com/ajsaliba/Wildfire-Multi-Agent/releases/latest)

<p align="center">
  <a href="https://wildfire-rl-site.ajsaliba.workers.dev/"><img src="https://img.shields.io/badge/Website-wildfire--rl--site-blue?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Website"></a>&nbsp;
  <a href="https://wildfire-rl-site.ajsaliba.workers.dev/simulator/"><img src="https://img.shields.io/badge/Live_Simulator-%2Fsimulator%2F-dc2626?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Live Simulator"></a>&nbsp;
  <a href="docs/FINAL_MODELS.md"><img src="https://img.shields.io/badge/Final_Models-results_%2B_baselines-059669?style=for-the-badge&logo=pytorch&logoColor=white" alt="Final Models"></a>&nbsp;
  <a href="docs/system/README.md"><img src="https://img.shields.io/badge/System_Design-21_components-b45309?style=for-the-badge&logo=diagramsdotnet&logoColor=white" alt="System Design"></a>
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/uv%20sync-Python%203.11-3775A9?style=for-the-badge&logo=python&logoColor=white" alt="uv sync"></a>&nbsp;
  <a href="#programmatic-access"><img src="https://img.shields.io/badge/Gymnasium-WildfireEnv-0081A5?style=for-the-badge&logo=openaigym&logoColor=white" alt="Gymnasium WildfireEnv"></a>&nbsp;
  <a href="docs/how-containers-work.md"><img src="https://img.shields.io/badge/docker%20run-ghcr.io%2Fajsaliba%2Fwildfire--sim-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="docker run ghcr.io/ajsaliba/wildfire-sim"></a>&nbsp;
  <a href="docs/how-containers-work.md"><img src="https://img.shields.io/badge/docker%20run-ghcr.io%2Fajsaliba%2Fwildfire--site-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="docker run ghcr.io/ajsaliba/wildfire-site"></a>
</p>

<p align="center">
  <a href="https://github.com/ajsaliba/Wildfire-Multi-Agent/archive/refs/heads/main.zip"><img src="https://img.shields.io/badge/Download-Source_(.zip)-24292F?style=for-the-badge&logo=github&logoColor=white" alt="Download source"></a>&nbsp;
  <a href="Replay.bat"><img src="https://img.shields.io/badge/Windows-Replay.bat_%C2%B7_Live.bat-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Windows one-click launchers"></a>&nbsp;
  <a href="compose.yaml"><img src="https://img.shields.io/badge/Docker_Compose-compose.yaml-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose"></a>&nbsp;
  <a href="deploy/k8s/base"><img src="https://img.shields.io/badge/Kubernetes-deploy%2Fk8s-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white" alt="Kubernetes"></a>
</p>

<p align="center">
  <a href="docs/README.md"><strong>Documentation</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/ajsaliba/Wildfire-Multi-Agent/releases/latest"><strong>Releases</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

![Wildfire-Multi-Agent viewer: the nearest-flames rule at Talya, Baalbek, T+2:30](docs/figures/screens/viewer-overview.jpg)

## Ways to Use It

| Surface | Get it | Docs |
|---------|--------|------|
| **Website** | [wildfire-rl-site.ajsaliba.workers.dev](https://wildfire-rl-site.ajsaliba.workers.dev/) | [How the site works](docs/how-site-works.md) |
| **Web viewer** (2.5D replay + Brain mode) | [`/simulator/`](https://wildfire-rl-site.ajsaliba.workers.dev/simulator/) on the website, or `npm --prefix web run dev` | [How the viewer works](docs/how-viewer-works.md) |
| **One-click launchers** (Windows) | `Replay.bat` · `Live.bat` · `Dev.bat` in the repo root | [User guide](docs/USER_GUIDE.md) |
| **Python environment** | `uv sync`, then `from src.env.wildfire_env import WildfireEnv` | [How the env works](docs/how-env-works.md) |
| **Training and evaluation** | `scripts/train_commander.py` · `python -m src.eval.run_set` | [How training works](docs/how-training-works.md) · [How evaluation works](docs/how-eval-works.md) |
| **Containers** | `ghcr.io/ajsaliba/wildfire-sim` · `wildfire-viewer` · `wildfire-site`, `docker compose up`, `kubectl apply -k deploy/k8s/base` | [How the containers work](docs/how-containers-work.md) |

Brain mode shows how the trained commander decides, decision by decision: what the network sees, where it looked, the
probability of every sector and mode, and the critic's value. It is recorded with the episode, so the browser computes
nothing.

![Big view Brain: the trained commander's decisions on their own tab](docs/figures/screens/brain-bigview.jpg)

---

## What It Does

- **Real Lebanese terrain**: 65 tiles at 30 m from Copernicus DEM and ESA WorldCover, with OpenStreetMap roads, a
  60-tile training bank and a geographic hold-out for testing
- **In-house Rothermel (1972) fire engine**: moisture day/night cycle, wind and slope ellipse in 16 directions, spotting,
  a crown-fire proxy, validated against Anderson (1982)
- **Scripted units**: helicopters with buckets, engines that drive only on the road graph while their crews walk out to
  cut line, hand crews and drones, with bases, refills and crew safety
- **Gymnasium environment**: 13 unit slots, an 8 × 8 sector action per unit with masks, a threat map, and a reward in
  value units (value lost, villages exposed, crews caught, flight time, escape)
- **RL commander**: behaviour cloning, then MaskablePPO with a sector CNN through a curriculum, plus fine-tunes and a
  critic-guided lookahead
- **Baselines next to every result**: do-nothing, random, nearest flames, line ahead, doctrine, and an abstract MDP
  solved by value iteration and Q-learning
- **Frozen evaluation sets** with bootstrap confidence intervals and paired differences
- **2.5D web viewer** (React Three Fiber) that draws only what the simulator recorded, checked by a truth test
- **Website, containers and CI**: React + Tailwind site on Cloudflare Workers, three container images, GitHub Actions
- **Architecture as named components**, locked and checked in CI ([system design](docs/system/README.md))

For the full feature list, versions, every command and every directory, see the
**[repository reference](REPOSITORY.md)** and the **[documentation map](docs/README.md)**.

---

## Support Status

The simulator, the viewer and the website are built from one repository and versioned on three tracks
([`docs/releases/`](docs/releases/README.md), [`CHANGELOG.md`](CHANGELOG.md)). The table below shows which parts are safe
to depend on.

| Surface | Status | Notes |
|---------|--------|-------|
| Python simulator (`src/`, `configs/`) | Stable (frozen) | [`python-sim-v3.0.0`](docs/releases/python-sim-v3.0.0.md) = tag `sim-v3`, contract v3. The only simulator used for training, testing and evaluation |
| Web viewer (`web/`) | Stable | [`web-viewer-v2.4.0`](docs/releases/web-viewer-v2.4.0.md); Brain mode is merged and listed in [`UNRELEASED.md`](docs/releases/UNRELEASED.md) |
| Website (`site/`) | Stable | Deployed to Cloudflare Workers from `main` |
| Container images (`ghcr.io/ajsaliba/wildfire-*`) | Stable | Published from `main` by `containers.yml` |
| Trained models | Research | Two versions in the viewer (Original PPO 72 h, Fine-tuned U1b); see [Final models](docs/FINAL_MODELS.md) |
| FLEETWATCH (training-PC monitor) | Experimental | [FLEETWATCH guide](docs/FLEETWATCH_GUIDE.md) |

Issues filed against any of the above go to the same backlog: see the
[issues board](https://github.com/ajsaliba/Wildfire-Multi-Agent/issues).

---

## Quick Start

**One line with Docker** (no setup; the website with the live viewer):

```bash
docker run --rm -p 8080:8080 ghcr.io/ajsaliba/wildfire-site:latest
```

Then open [localhost:8080](http://localhost:8080). `docker compose up --build` runs the site (:8080) and the viewer
(:8081) from your checkout. Details: [How the containers work](docs/how-containers-work.md).

**Local development** (Python 3.11 via [uv](https://docs.astral.sh/uv/), Node.js for the viewer):

```bash
git clone https://github.com/ajsaliba/Wildfire-Multi-Agent.git
cd Wildfire-Multi-Agent
uv sync --extra gis --extra rl --extra speed   # core + map building + CUDA PyTorch/SB3 + Numba
npm --prefix web ci
npm --prefix web run dev
```

Open [localhost:5173](http://localhost:5173). The map data comes with the repository (65 tiles and their road caches,
53 MB), so nothing else needs downloading. Run **one** `uv sync` that lists every extra you need: each `uv sync`
removes the extras it was not given.

On Windows, the one-click launchers do all of this for you:

```bash
Replay.bat   # build the viewer if needed and replay recorded episodes
Live.bat     # the simulator and the viewer in live mode
Dev.bat      # development servers with hot reload
```

See the **[user guide](docs/USER_GUIDE.md)** and the **[repository reference](REPOSITORY.md#run)** for every command.

---

## Tech Stack

| Category | Technologies |
|----------|-------------|
| **Simulator** | Python 3.11, NumPy, SciPy, optional Numba kernels (identical results), Gymnasium |
| **Learning** | PyTorch (CUDA), Stable-Baselines3 + sb3-contrib (MaskablePPO), TensorBoard |
| **Maps** | Copernicus DEM, ESA WorldCover, OpenStreetMap (Overpass), rasterio |
| **Viewer** | React, TypeScript, Vite, Tailwind, Three.js via React Three Fiber + drei |
| **Website** | React + Tailwind (Vite), Express 5, Cloudflare Workers |
| **Deployment** | Docker, Kubernetes (kustomize), GitHub Packages, GitHub Actions |

Full details in the **[architecture docs](docs/ARCHITECTURE.md)** and the **[system design](docs/system/SYSTEM_DESIGN.md)**.

---

## Programmatic Access

Wildfire-Multi-Agent is built for scripts and agents as well as browsers:

- **Gymnasium environment**: the standard `reset` / `step` API, with action masks for MaskablePPO.

  ```python
  from src.env.wildfire_env import WildfireEnv
  env = WildfireEnv()                      # training tiles; WildfireEnv(split="test") for the held-out set
  obs, info = env.reset(seed=0)            # obs = {"grid": float32[14, W/2, W/2], "vec": float32[...]}
  obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
  masks = env.action_masks()               # flat boolean mask of allowed actions, for sb3-contrib MaskablePPO
  ```

- **Policy registry**: `get_policy("nearest")` for a rule, `get_policy("ppo:<run>/model")` for a trained model
  ([`src/policies.py`](src/policies.py)).
- **Evaluation harness**: `uv run python -m src.eval.run_set --set val --policies do_nothing random nearest` scores
  policies on a frozen set with bootstrap confidence intervals ([How evaluation works](docs/how-eval-works.md)).
- **Episode files**: every run can be recorded as JSON (unit paths in metres, sparse cell changes, the decision log)
  and checked with `scripts/check_episode.py`; format in [`PROJECT.md`](PROJECT.md) §10.2.
- **Extending**: one place per kind of change (a new unit, baseline, map or policy) in
  [`docs/system/EXTENDING.md`](docs/system/EXTENDING.md).

---

## Results

No learned policy beats the `nearest` rule on the held-out test set; the fine-tuned versions tie it and improve on the
original PPO. Mean reward per episode on test-v2 (60 fires; higher is better; 95 % bootstrap CI):

| Policy | test-v2 |
|--------|---------|
| Fine-tuned U1b (learned) | −3.437 (−5.032 … −1.841) |
| line_ahead (rule) | −3.573 (−5.269 … −1.877) |
| nearest (rule) | −3.587 (−5.413 … −1.761) |
| Lookahead L1 (learned + lookahead) | −3.697 (−5.838 … −1.556) |
| Original PPO 72 h (learned) | −3.909 (−6.119 … −1.699) |
| do-nothing (rule) | −4.409 (−6.595 … −2.223) |

The differences between the learned policies and `nearest` are within the confidence intervals. Every model, the
validation numbers and how the test set was used: [Final models](docs/FINAL_MODELS.md).

---

## Map Data

Terrain from [Copernicus DEM GLO-30](https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model)
(© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and
ESA), land cover from [ESA WorldCover 2021](https://esa-worldcover.org/) (CC BY 4.0), and roads, places and water from
[OpenStreetMap](https://www.openstreetmap.org/copyright) (© OpenStreetMap contributors, ODbL 1.0).

---

## Supported By

The website and the live viewer run on [Cloudflare Workers](https://workers.cloudflare.com/); the container images,
releases and CI run on [GitHub](https://github.com/ajsaliba/Wildfire-Multi-Agent).

---

## Data Sources

The committed `data/maps/` tiles are derived from Copernicus DEM and ESA WorldCover; `data/roads/` and `data/geo/` are
derived from OpenStreetMap and stay under the ODbL. Fuel models come from Anderson (1982) and moisture scenarios from
Scott & Burgan (2005). Every assumed number (speeds, tank sizes, line rates) is flagged in
[`docs/knowledge/assumptions.md`](docs/knowledge/assumptions.md); the full attribution is in the
[repository reference](REPOSITORY.md#license-and-data).

---

## Contributing

Contributions welcome! See [CONTRIBUTING.md](./CONTRIBUTING.md) for guidelines and
[CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md).

```bash
uv run pytest                    # unit, sanity and acceptance tests
npm --prefix web run build       # viewer production build
```

---

## License

**AGPL-3.0** for the source code. The map data keeps its own licences (above).

| Use Case | Allowed? |
|----------|----------|
| Personal / research / educational | Yes, under AGPL-3.0 |
| Self-hosted instance | Yes, under AGPL-3.0 |
| Fork and modify | Yes, keep the author's name and share the source under AGPL-3.0 |
| Commercial use / SaaS | Yes, under AGPL-3.0 when you comply with its obligations |
| Proprietary closed-source use, or presenting the work as your own | Not allowed |

See [LICENSE](LICENSE) for the full licence, including its section 7 terms on keeping the author's name.

Copyright (C) 2026 Antonios Saliba.

---

## Author

**Antonios Saliba**: [GitHub](https://github.com/ajsaliba)

Built as a course project for COE550 Reinforcement Learning at the Lebanese American University (Fall 2026).

## Contributors

<a href="https://github.com/ajsaliba/Wildfire-Multi-Agent/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=ajsaliba/Wildfire-Multi-Agent" alt="Contributors" />
</a>

## Security Acknowledgments

No security issues have been disclosed yet. Researchers who report one responsibly will be thanked here.

See our [Security Policy](./SECURITY.md) for responsible disclosure guidelines.

---

<p align="center">
  <a href="https://wildfire-rl-site.ajsaliba.workers.dev/">wildfire-rl-site.ajsaliba.workers.dev</a> &nbsp;·&nbsp;
  <a href="https://wildfire-rl-site.ajsaliba.workers.dev/simulator/">Live simulator</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Documentation</a> &nbsp;·&nbsp;
  <a href="https://github.com/ajsaliba/Wildfire-Multi-Agent/releases">Releases</a>
</p>

## Star History

<a href="https://star-history.dera.page/#ajsaliba/Wildfire-Multi-Agent&type=Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=ajsaliba/Wildfire-Multi-Agent&type=Date&theme=dark" />
   <img alt="Star History Chart" src="https://star-history.dera.page/svg?repos=ajsaliba/Wildfire-Multi-Agent&type=Date" />
 </picture>
</a>
