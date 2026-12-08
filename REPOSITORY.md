# Wildfire-Multi-Agent: repository reference

The full reference that used to be the README: versions, project status, the viewer's interface, every command and
every directory. The short landing page is [`README.md`](README.md).

COE550 Reinforcement Learning, LAU (Fall 2026). An RL **commander** learns to send helicopters, engine crews and drones
to contain a simulated wildfire on **real Lebanese terrain** (Copernicus DEM + ESA WorldCover). It is evaluated against
dispatch rules and an optimization baseline on maps, fires and winds it never trained on.

- Full spec, plan and decision log: [`PROJECT.md`](PROJECT.md)
- Documentation map (one file per question): [`docs/README.md`](docs/README.md)
- Knowledge base (module map, assumptions, decisions): [`docs/knowledge/`](docs/knowledge/README.md)
- System design (17 named components, how they talk, measured costs): [`docs/system/`](docs/system/README.md) · start to finish: [`END_TO_END.md`](docs/system/END_TO_END.md)
- Versions and release notes: [`CHANGELOG.md`](CHANGELOG.md) (project versions) · [`docs/releases/`](docs/releases/README.md) (every track, rules, `UNRELEASED.md`) · the repository's GitHub Releases

![Viewer overview: nearest-flames baseline at Talya, Baalbek, T+2:30](docs/figures/screens/viewer-overview.jpg)

> **New here? Read [`START_HERE.md`](START_HERE.md) first** (state of the project, reading order, where to continue).

## Current version (main, 2026-11-25)
The repository has three version lines, each with tags and release notes: the **project** as a whole, the **Python
simulator** and the **web viewer**. The full history, from v0.1.0 (2026-10-13) to today, is in
[`CHANGELOG.md`](CHANGELOG.md) and [`docs/releases/`](docs/releases/README.md). The history is append-only (D227).

| Track | Current version | What it is |
|---|---|---|
| **Project** (the whole repo) | **[`project-v3.0.1`](docs/releases/project-v3.0.1.md)** ⭐ Latest | contract v3 · sim-v3 · Phase 5 documentation on `main`. The major version follows the contract version |
| **Python simulator** (`src/`, `configs/`) | [`python-sim-v3.0.0`](docs/releases/python-sim-v3.0.0.md) = marker tag `sim-v3` | Frozen 2026-11-24 (`sim_version` 3, `config_hash ed3679a7f49d`, W 192): the Phase 5 rules and reward (contract v3, D216/D221/D225), the training settings for the two 72 h runs (D223/D226), and the frozen v2 evaluation sets (tag `test-set-v2`). The only simulator used for training, testing and evaluation (D59). Report: [`PHASE5_REPORT.md`](docs/audit/simv3/PHASE5_REPORT.md) |
| **Web viewer** (`web/`) | [`web-viewer-v2.4.0`](docs/releases/web-viewer-v2.4.0.md) | 2.5D React Three Fiber replay that **draws only what the simulator recorded** (D122) and proves it with a truth check (D174, D193). Live mode (D197), the "Fireline" incident-tool look (D205), and episodes of contract v1–v3. Also on the project website at `/simulator/`. See [The web viewer](#the-web-viewer) |

Changes merged since the newest version are listed in [`docs/releases/UNRELEASED.md`](docs/releases/UNRELEASED.md).

The first **frozen** physics was **sim-v1** (`python-sim-v1.0.0` = marker tag `sim-v1`, `config_hash 018aa74ef341`, notes
[`docs/log/RELEASE-sim-v1.md`](docs/log/RELEASE-sim-v1.md)). The v1 evaluation sets are frozen at tag `test-set-v1`.

**Where the project stands:**
- SIM-V2 Phases 1, 1b, S and 2 are merged into `main` (PRs #18, #19, 2026-10-22): physics window W × W from config,
  agent grid pooled 2 × 2, 8 × 8 sectors of W/8, and **escape**: a fire reaching the window border ends the episode with a
  penalty (initial attack). Reports: `docs/audit/simv2/phase1b.md`, `phaseS.md`, `phase2.md`, `speed.md`, `tiles384.md`, `ACCEPTANCE.md`.
- **Speed step** (`feat/simv2-speed`, 2026-10-24, team): window **192** (obs 96 × 96); optional Numba kernels with identical
  results (D86); threat map on the pooled grid (D88). PPO smoke test incl. learning **93.3 decisions/s at W 192** (2 M ≈
  6.0 h; budget at 192 ≥ 75, team), 1 env 59.9 (≥ 30). Validation escape at 192: 40 % do-nothing, 33 % nearest-flames.
  Acceptance table: 11 PASS · 2 accepted exceptions (grid limits) · 1 FAIL (training mix harder than validation).
- **Phase 4d/4e** (PR #45, 2026-11-03, D119/D120): engines drive only on the OpenStreetMap road graph and their crews
  walk out on foot to cut line; fleet 3 helicopters · 4 engines · 3 hand crews · 3 drones (D140); statuses WAITING / REFUELING / CAUGHT;
  interception for helicopters and engines. Report `docs/audit/simv2/phase4_progress.md`.
- **One fire per map** (D161, supersedes D121): every training episode has exactly one ignition at the window centre;
  no second fire is sampled. The frozen v1 val/test sets keep their stored two-fire scenarios and replay unchanged.
- **Episode format v2 written by Python** (D122, Phase 4g, proposed): each unit's per-minute `path`, the crew's walk,
  reason codes, the decision log, per-fire state and the ending (`docs/audit/simv2/phase4_design.md` §4); checked by
  `scripts/check_episode.py`. The viewer draws only that.
- **simv3 Batch 1** (PRs #48 and #49, 2026-11-08): a fire put out stays out and pre-wetting holds (D135), honest hose reach and crew safety (D136), the engagement doctrine with flame length and hand crews on the road network (D139, D140). Tagged `python-sim-v2.0.0-alpha.5`. Report `docs/audit/simv3/batch1_report_2026-11-12.md`.
- **Demo episodes** in the viewer and on the website were re-recorded with this simulator on 2026-11-08 (D145).
- Schedule (handoff 2026-11-08): Batch 1 ~Nov 12, Phase 5 Nov 13–14, **sim-v2 freeze ~Nov 15**, training Nov 16–29, demo Dec 3.
- Very elongated fires (L/B > 4) are too narrow (a limit of the grid, accepted D68).
- **Training component built (2026-11-17, D207), no trained model yet.** COMMANDER (`src/agents/`): behaviour cloning from the `nearest` rule, then MaskablePPO with a sector CNN through a calm → windy → full curriculum, on the env's own reward (unchanged). `uv run python scripts/train_commander.py --smoke` checks the pipeline; `docs/how-training-works.md` explains every choice.

| Part | Where | Status | Doc |
|---|---|---|---|
| Contract v2 (Python; the web viewer's TypeScript mirror stays v1 until it reads episode format v2, Phase 4/7) | `src/contract.py`, `web/src/contract.ts` | v2 2026-10-22 (v1 frozen 2026-10-13) | [§5 of PROJECT.md](PROJECT.md) |
| Rothermel fire engine: moisture cycle, wind/slope ellipse, **16 spread directions**, spotting, crown proxy, wet/firebreak, wind walk | `src/fire/`, `src/env/scenario.py` | every compass ray ≥ 0.947 of its ellipse rate; within 8 % of Anderson (1982) | [how-fire-works](docs/how-fire-works.md) |
| Real tiles + 60-tile Lebanon bank, geographic hold-out (test: Damour–Mechref, Horsh Ehden · val: Bentael) | `src/mapprep/`, `scripts/build_tile_bank.py` | built at 384² (central 256² = v1, D90; hold-out sizes D91); test/val sets frozen (`test-set-v1`) | [how-maps-work](docs/how-maps-work.md) |
| Helicopter / engine (on roads, crew on foot) / hand crew / drone scripts, bases + alarm, interception; every unit records its per-minute path and a reason code | `src/units/` | drones still idle scouts (4f later) | [how-units-work](docs/how-units-work.md) |
| Gymnasium `WildfireEnv` (13 unit slots, one fire per map, threat map, masks, reward, episode recorder format v2, mock env) | `src/env/` | passes the Gymnasium checker | [how-env-works](docs/how-env-works.md) |
| Baselines 1–3, evaluation harness (bootstrap CIs, paired differences), realism probes | `src/baselines/`, `src/eval/` | sim-v1 validation results in `experiments/` | [how-eval-works](docs/how-eval-works.md) |
| 2.5D replay viewer (React Three Fiber), interface in the website's design (D144) | `web/` | static, no backend needed; reads episode format v2 (and older files); draws only the recorded paths (D122) | [how-viewer-works](docs/how-viewer-works.md) |
| GitHub Actions (tests, simulator ↔ viewer integration, team rules, PR format, lint, CodeQL, CI health, weekly health, release notes) | `.github/` | runs on every PR into `main` | [how-ci-works](docs/how-ci-works.md) |
| Project website (descriptive, not a simulator): one-page React + Tailwind site (night and day modes), the live viewer at `/simulator/`, Express API, Cloudflare Worker | `site/` | runs locally; Cloudflare deploy ready (needs the two secrets, D84) | [how-site-works](docs/how-site-works.md) · [site/README](site/README.md) |
| Abstract MDP (value iteration + Q-learning over 5 rule strategies, D224) | `src/agents/_mdp.py`, `src/baselines/_strategies.py` | built; on val-v2 still below `nearest` / `line_ahead` (`experiments/20261124-1310_abstract_mdp`) | [how-training-works](docs/how-training-works.md) |
| Optimisation baseline, FastAPI live mode | — | planned (`PROJECT.md` §13) | |

### Baselines 1–3 on the frozen validation set (sim-v1, 60 scenarios)
These come from `experiments/20261015-1034_eval_val`. Brackets show the 95 % bootstrap CI. They have not been re-run
on the current sim-v2 alpha; that happens at the sim-v2 freeze (`/sim-release`). Details are in
[how-eval-works](docs/how-eval-works.md).

| Policy | Value lost (pts) | Burned (ha) | Fires put out |
|---|---|---|---|
| do nothing | 7,124 [3,884, 10,739] | 177 [122, 236] | 0 % |
| random | 7,028 [3,844, 10,533] | 177 [122, 235] | 0 % |
| nearest flames | 5,755 [2,819, 9,137] | 146 [92, 206] | 42 % [30, 55] |

## The web viewer
`npm --prefix web run dev` (http://localhost:5173) or the website's `/simulator/` replays a recorded episode in 3D.
Nothing is computed in the browser: it plays the files that `scripts/make_sample_episode.py` recorded with the
Python simulator. The interface has the same design as the project website (D143, D144): the map runs edge to edge under a see-through top
bar, with square corners and thin lines, dark by default with a day mode in View. Fonts are bundled from npm.

| Where | What you see |
|---|---|
| **Top bar** | flame mark + "Wildfire RL", the **episode picker** (grouped by terrain and map, policies named in words), *Replay* / *Live* and the time span, **Side Brain** (B) and **Big view Brain** (Shift + B, episodes with a brain trace; D243), **Display** (theme, quality Auto/Low/Medium/High, relief exaggeration) and **Help** (H); see-through, over the map |
| **Over the 3D view** | incident card (local time, day/night, time since ignition, fuel moisture, wind dial), camera toolbar (overview · fire · helibase · reservoir · north up · help), collapsible legend, cursor readout, "Following …" chip, scale bar, ending banner |
| **Sidebar** | three expanding headings. **Layers**: 3D / 2D and the switches (trees & houses, labels, fire history, peaks, wind, 8 × 8 sector grid, glow). **Incident**: overview, weather and fire behaviour. **Command** (open at first): **Situation** (burned ha, value lost, water used, flight time, each with its last-10-minutes trend, active/out status), the **ending** card (fire out · escaped · time limit), **Resources** (status in words, order, tank, fuel; click to follow), the **decision log** (every unit's order at the latest decision, NEW when it changed, ETA and reason in format v2) and the episode's identity (tile, window, config hash, simulator version) |
| **Dock** | restart · back/forward one minute · play, a scrubbable timeline (night shaded, water drops and crews caught as ticks), speed 1× to 40× sim-minutes per second; foldable columns: damage over time, rate of spread, elevation profile, key events / water log |
| **Brain mode** (B, D241): **Side Brain** + **Big view Brain** buttons (D243) | on an episode played by the trained commander: a panel that explains every decision (forward pass, each unit's order and confidence, what the network saw, where it looked, sector and mode probabilities, the critic's value and advantage, the training story next to the baselines) and, in 3D, the selected unit's sector probabilities draped on the terrain with an order arc per unit; recorded by `train_commander.py --explain`, so the browser still computes nothing; **Big view Brain** (Shift + B, D242, a dashboard since D243) opens it on its own browser tab, in step with the replay, and every box has an ⓘ explanation, a glossary and a guided tour for first-time viewers |

Mouse: left-drag pans, right-drag rotates/tilts, the wheel zooms to the cursor, double-click flies there, clicking a unit
follows it (Esc releases). Keys: Space play/pause · B Side Brain · `<` `>` one decision · Shift + B Big view Brain (a new tab) · `,` `.` one minute · W A S D / Q E / R F move, turn, zoom · H help.
Deep links for demos: `?run=<id>&t=<min>&paused=1&view=overview|fire|helibase|reservoir|top&follow=heli_1&quality=high` (add `&brain=1` to open Brain mode).
Full description: [how-viewer-works](docs/how-viewer-works.md#interface).

## Screenshots
Viewer on `main` after Side Brain + Big view Brain (D243), retaken 2026-12-06 (RTX 4050 laptop GPU, quality High). The top bar
shows **Side Brain** on every episode and **Big view Brain** on episodes with a brain trace:

| | |
|---|---|
| ![Fire close-up](docs/figures/screens/viewer-fire.jpg) | ![Top-down view of Chouf](docs/figures/screens/viewer-top.jpg) |
| Fire close-up, Talya (Baalbek) at T+2:30: burned ground and smouldering cells around village houses | Top view (true north, D171), Kfar Nabrakh (Chouf) at T+3:20: under a west wind the burn has run east toward the village |
| ![Helibase](docs/figures/screens/viewer-helibase.jpg) | ![Following a helicopter](docs/figures/screens/viewer-follow-heli.jpg) |
| Helibase: pads, hangar and fuel tanks at true size | Following helicopter 1 on a DROP order, bucket empty: its camera picture, telemetry and activity strip |
| ![Side Brain](docs/figures/screens/brain-decision.jpg) | ![Side Brain, why one unit got its order](docs/figures/screens/brain-why.jpg) |
| **Side Brain** (B; D241, D243: framed panel with its own band beside the replay), Kfar Nabrakh (Chouf) at 10:00, decision 13 of 72: the forward pass, every unit's order and confidence; in 3D the selected unit's sector probabilities and the order arcs. Demo model = a smoke-test model, labelled as such | Why Engine 1 got its order: what the network sees, where it looked (saliency, log scale), how likely each sector is, what the order leaned on, the mode probabilities |
| ![Big view Brain](docs/figures/screens/brain-bigview.jpg) | ![Big view Brain, guided tour](docs/figures/screens/brain-guide.jpg) |
| **Big view Brain** (Shift + B; D242, D243): the Brain mode dashboard on its own tab, in step with the replay: header, six key-figure cards, timeline, Views menu, then the forward pass and orders beside why Engine 1 got its order | The guided tour that opens on the first visit, here on the timeline; every box also has an ⓘ explanation and there is a glossary ([how-viewer-works](docs/how-viewer-works.md#brain-mode-d241-how-the-trained-commander-decides)) |

The project website ([`site/`](site/README.md)), day mode (first section) and night mode (first screen):

| | |
|---|---|
| ![Website, light](docs/figures/screens/site-hero-light.jpg) | ![Website, dark](docs/figures/screens/site-hero-dark.jpg) |

LOOKOUT, the admins' console of FLEETWATCH (D228, D229), with three demo PCs; every screen in the
[FLEETWATCH guide](docs/FLEETWATCH_GUIDE.md):

| | |
|---|---|
| ![LOOKOUT overview](docs/figures/fleet/01-overview-dark.png) | ![A paused run](docs/figures/fleet/03-paused.png) |
| The fleet and the selected PC: 72-hour budget strip, curriculum, evaluation next to the nearest rule, machine load | A paused run: every process suspended and the budget clock stopped, so the pause costs no training time |

| Chouf training tile (hillshade · land cover · value) | Matplotlib debug view (nearest flames) |
|---|---|
| ![Chouf tile](docs/figures/tile_chouf_01.png) | ![Debug view](docs/figures/debug_nearest_s3.gif) |

To refresh the viewer screenshots, run `npm --prefix web run build`, then `npm --prefix web run preview -- --port 4173`,
then `cd web && node scripts/docs-shots.mjs`. For the website: `npm --prefix site run build`, `PORT=3001 npm --prefix
site start`, then `cd web && node scripts/site-shots.mjs <out-dir>`.

## Setup (Windows, Python 3.11 via uv)
```
uv sync --extra gis --extra rl --extra speed   # everything: core + rasterio (tiles) + CUDA PyTorch, SB3, TensorBoard + Numba
npm --prefix web ci              # viewer
```
**Data comes with the repo** (since 2026-10-30, D107): all 65 tiles (`data/maps/`) and their OpenStreetMap road caches
(`data/roads/`), 53 MB in total, so `git clone` / `git pull` is enough; nothing to download to run the simulator.
Attribution: see [License and data](#license-and-data).
Run **one** `uv sync` that lists every extra you need. Each `uv sync` makes the environment match exactly what you
asked for, so running `uv sync --extra rl` on its own uninstalls rasterio, and the reverse is also true. `speed` (Numba) is
optional: without it the same code runs in NumPy/SciPy with identical results, only slower (`WILDFIRE_NUMBA=0` forces that).

**GPU:** `pyproject.toml` pins torch to the official CUDA 13.0 wheels (the `pytorch-cu130` index). These need an
NVIDIA driver that supports CUDA ≥ 13.0. To check:
`uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"`.

To use an older version, check out its tag, for example `git checkout python-sim-v1.0.0` for the frozen sim-v1.

## Run
**One click (Windows, D201):** `Replay.bat` · `Live.bat` · `Dev.bat` in the repo root (shortcuts to `scripts/launch/`) (or `python scripts/launch/launch.py
replay|live|dev`): tools checked, dependencies updated (web dependencies only when the lock changed: `npm ci` first time, then `npm install`), viewer built only when its
sources changed, servers started in order, browser opened; Ctrl+C or closing the window stops every process and frees
the ports.
```
uv run pytest                                                       # unit + §15 sanity + acceptance tests
uv run python scripts/benchmark.py                                  # fire ≥1,000 steps/s · env (≥30 at W 192) · process-pool env ceiling
uv run python scripts/acceptance.py --window 192                    # SIM-V2 PASS/FAIL table (physics, difficulty, speed, pipeline; ~8 min)
uv run python scripts/diag_fire_direction.py                        # fire lean, L/B vs Anderson, 16 direction rates, edge reach
uv run python -m src.mapprep.build_tile --tile chouf_01             # rebuild a named tile from public data
uv run python scripts/fetch_tile_sources.py                         # the 6 map source files once (233 MB)
uv run python scripts/fetch_tile_roads.py                           # OSM roads per tile + coastline (Overpass, ~0.4 MB gz per tile)
uv run python scripts/build_tile_bank.py --build                    # rebuild the 60-tile training bank
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest   # evaluation → experiments/
uv run python scripts/realism_audit.py val                          # realism probes (direction, islands, difficulty)
uv run python -m src.env.debug_view --policy nearest                # matplotlib fallback animation
uv run python scripts/make_sample_episode.py                        # record demo episodes for the viewer (daytime starts, D126)
uv run python scripts/make_sample_episode.py --policy nearest --seed 13 --tile chouf_01 --start-hour 10   # one run, fixed clock
uv run python scripts/make_sample_episode.py --policy ppo:experiments/<run>/model --tile chouf_01 --seed 13 --start-hour 9   # the trained commander's episode
uv run python scripts/train_commander.py --explain experiments/<run>/model --tile chouf_01 --seed 13 --hour 9      # its brain trace for Brain mode (D241, needs --extra rl)
uv run python scripts/check_episode.py --all --true-north           # replay-check every committed demo episode (CI)
uv run python scripts/viewer_truth_reference.py ref.json            # truth-check reference; then in web/: node scripts/truth-check.mjs out ref.json
npm --prefix web run dev                                            # 3D viewer at http://localhost:5173
npm --prefix site ci; npm --prefix site run dev                     # project website at http://localhost:5174 (API :3001)
```
The test set is refused unless you pass `--final`. Use it only for the final report (CLAUDE.md rule 2).

```python
from src.env.wildfire_env import WildfireEnv
env = WildfireEnv()                      # train tiles; WildfireEnv(split="test") for held-out evaluation
obs, info = env.reset(seed=0)            # obs = {"grid": float32[14,64,64] (W 128 pooled 2×2), "vec": float32[85]}
obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=...))
env.action_masks()                       # for sb3-contrib MaskablePPO
```

## Run with Docker or Kubernetes (no setup)
Every push to `main` publishes three container images as GitHub Packages of this repository (D113, guide
[`docs/how-containers-work.md`](docs/how-containers-work.md)): `ghcr.io/ajsaliba/wildfire-sim` (Python simulator, no
PyTorch), `wildfire-viewer` (web viewer on nginx) and `wildfire-site` (project website + viewer at `/simulator/`).
```
docker run --rm ghcr.io/ajsaliba/wildfire-sim:latest                  # record + check one episode
docker run --rm -p 8080:8080 ghcr.io/ajsaliba/wildfire-site:latest    # website on http://localhost:8080
docker compose up --build                                             # site :8080 + viewer :8081 from your checkout
kubectl apply -k deploy/k8s/base                                      # site, viewer and a simulator Job on a cluster
```
The packages are public like the repository (since 2026-12-08): `docker pull` works without logging in.

## Repository layout
Every tracked directory, top to bottom.

### Root files
| File | What |
|---|---|
| `PROJECT.md` | spec, plan, roadmap, sanity tests (§15) and the decision log (§16), the source of truth |
| `CLAUDE.md` | rules and code map for Claude Code sessions (loaded automatically) |
| `README.md` | the landing page: what the project is, ways to use it, quick start, results, licence |
| `REPOSITORY.md` | this file: versions, status, viewer interface, every command and directory |
| `CHANGELOG.md` | every project version, newest first, linking to its notes (D227) |
| `LICENSE` | GNU AGPL-3.0, © 2026 Antonios Saliba (code only; map data keeps its own licence, below) |
| `CODE_OF_CONDUCT.md` | Code of Conduct (Contributor Covenant 2.1, adapted): expected behaviour, how to report a problem privately, enforcement steps |
| `CONTRIBUTING.md` | how to contribute: architecture overview, setup, one change from start to PR, which checks per change, CI workflows, PR rules, AI-assisted development, coding standards, contract, generated files, adding tiles or baselines, bug reports |
| `SECURITY.md` | security policy: supported versions, how to report a vulnerability privately, response times, how each part is protected, scope |
| `pyproject.toml` · `uv.lock` · `.python-version` | Python 3.11 project (`wildfire-rl`), extras `gis` and `rl`, CUDA 13.0 torch index, ruff settings · locked versions |
| `.gitattributes` · `.gitignore` | line endings and binary files · ignored env files (D118), raw data, tile bank, checkpoints, `node_modules`, build output |
| `.mcp.json` | project Playwright MCP server (pinned) for browser checks |
| `compose.yaml` · `.dockerignore` | run the container images on one machine (`docker compose up`) · what never goes into an image build (D113) |

### `src/`: the Python simulator, environment and evaluation
| Path | What |
|---|---|
| `src/contract.py` | **contract v2**: constants, window/pooling/sector helpers, cell states, channel indices, unit modes, action `nvec`, reward terms (incl. escape), `CONTRACT_VERSION` |
| `src/config.py` | loads `configs/*.yaml` into one `SimConfig`; `config_hash` identifies a physics version |
| `src/fire/` | `rothermel.py` (Rothermel 1972 ROS table) · `moisture.py` (scenarios + day/night cycle) · `ros_field.py` (wind/slope ellipse, caps, crown proxy) · `terrain.py` (slope/aspect, 16 neighbours) · `spread.py` (`FireGrid`: arrival-time spread, burn-out, water, firebreaks, spotting) |
| `src/mapprep/` | `build_tile.py` (DEM + WorldCover → 30 m tile) · `catalog.py` (tile catalogue: `MAPS_DIR`, `load_tiles`, `tile_split`, D162) · `tilemap.py` (`TileMap`) · `synthetic.py` (generated maps) · `variation.py` (rotate/flip/perturb) · `preview.py` (figures) |
| `src/units/` | `base.py` (shared movement, the per-minute `path` and `report` reason codes, D122) · `helicopter.py` · `engine.py` (trucks on roads, crews on foot, D119) · `crew.py` (v1 crew rules) · `handcrew.py` · `drone.py` · `roaddrive.py` + `roadgraph.py` (road routing) · `pathing.py` (terrain router, crews on foot) · `registry.py` (unit registry: type → script, `build_unit`, D163) |
| `src/env/` | `wildfire_env.py` (Gymnasium env; calls the recorder's hooks only) · `scenario.py` (scenario sampling: one fire per map, D161; wind walk) · `fleet.py` (13 slots, fleet per episode) · `observation.py` · `reward.py` · `threat.py` (fire-arrival threat map) · `recorder.py` (episode files, format v2)· `debug_view.py` (matplotlib) · `logistics.py` (where staging, station, helibase, water and roads are placed, D166) |
| `src/baselines/` | `simple.py`: do-nothing, random, nearest-flames (baselines 1–3) · `line_ahead.py` (baseline 4) · `_strategies.py`: `nearest_air` / `nearest_ground` strategies for the abstract MDP (D224); each registers itself by name |
| `src/policies.py` | the policy interface and registry (D164): `@register`, `get_policy("nearest")`; `LOADERS` turns a trained model into a policy (`get_policy("<loader>:<path>")`), empty until the training component adds its loader |
| `src/eval/` | `run_set.py` (policies × frozen set → bootstrap CIs, paired differences) · `realism.py` (realism probes) |
| `src/agents/` | COMMANDER (D207): `network.py` (SectorCNN), `bc.py` (behaviour cloning), `train.py` (BC → MaskablePPO curriculum, run checks), `loader.py` (`ppo:<run>/model` → policy) · `_explain.py` (brain trace for the viewer's Brain mode, D241) |
| `src/experiments.py` · `src/parallel.py` | reproducible `experiments/<run_id>/` folders (config + seed + commit + hash) · worker pools with single-threaded BLAS |
| `src/fleet/` | **FLEETWATCH** (D228): `signal.py` (SIGNAL: handshake + signed messages) · `sentry/` (SENTRY: agent on each training PC, runs and reports the training, pause / resume / stop) · `watchtower/` (WATCHTOWER: hub on each admin PC + LOOKOUT's API). Standard library only; `docs/how-fleet-works.md` |

Nested `CLAUDE.md` files in `src/fire/`, `src/units/`, `src/env/` hold the rules for working in that module.

### `configs/`: every tunable number
| File | What |
|---|---|
| `fire.yaml` · `units.yaml` · `scenario.yaml` · `reward.yaml` | physics, unit, scenario and reward numbers (assumptions flagged 🔴/🟡) |
| `tiles.yaml` · `tile_bank.yaml` | named tiles and their split · the 60-tile Lebanon bank and the geographic hold-out |
| `sim.yaml` | `sim_version` (bumped at each physics freeze) |
| `test_set.yaml` · `val_set.yaml` | **frozen** evaluation scenarios (tag `test-set-v1`; a hook and CI refuse edits) |

### `scripts/`: command-line tools
| Script | What |
|---|---|
| `benchmark.py` | speed budgets (fire, env, process-pool ceiling); training speed incl. learning is measured by every training run (`training_check.json`, D207) |
| `acceptance.py` · `diag_window.py` · `profile_env.py` | SIM-V2 PASS/FAIL table (`docs/audit/simv2/ACCEPTANCE.md`) · edge reach per window size · ms per env part |
| `check_accel.py` · `compare_threat.py` | Numba vs NumPy: whole val episodes compared minute by minute (D86) · threat map 30 m vs 60 m: map difference, ms, outcomes (D88) |
| `diag_fire_direction.py` · `ros_stats.py` · `realism_audit.py` | fire lean / L/B / direction rates / edge reach · ROS statistics · realism audit |
| `build_tile_bank.py` · `make_scenario_set.py` · `make_sample_episode.py` | build the tile bank (`--check-holdout`) · write the frozen sets · record viewer episodes (`--policy nearest` or a trained model `ppo:<run>/model`) |
| `fetch_tile_roads.py` · `phase4b_geography.py` | OSM road caches + coastline (D101) · per-tile helibase / dip / road-reach table |
| `fetch_tile_sources.py` · `check_tile_centres.py` · `diag_train_val.py` · `figure_tiles384.py` | map source files once (D90) · realism check: central 256² of rebuilt tiles = old tiles · train vs val escape inputs next to outcomes · training start positions figure |
| `launch/launch.py` · `launch/*.bat` | one-click Replay / Live / Dev launchers (D201) |
| `check_episode.py` · `viewer_truth_reference.py` | episode format v2 + whole-episode replay checks (`--all --true-north` in CI, D173) · the simulator's reference for the viewer truth check: replays the committed demo episodes (D193) |
| `tile_profiles.py` · `viewer_topo_compare.py` · `add_viewer_ground_textures.py` | tile names and profiles from OpenStreetMap → `data/maps/tile_profiles.json` + `web/public/data/tiles.json` (D189) · the viewer's 2D map next to a real topographic map (VIEWER_PLAN V2) · Poly Haven ground textures for the viewer (D180) |
| `check_contract_sync.py` · `ci_pr_checks.py` · `inspect_artifact.py` | Python ↔ TypeScript contract check · PR team-rule checks (CI) · safe summary of rasters/`.npz`/episodes |

### `tests/`: pytest suite (379 tests: 374 pass, 2 skipped without torch / stable-baselines3, 3 strict xfail; 2026-11-11)
Fire physics and Rothermel (`test_rothermel.py`, `test_fire_sanity.py`, `test_spread_physics.py`, `test_wind_walk.py`),
maps, units and routing (`test_maps.py`, `test_units.py`, `test_pathing.py`), env and contract (`test_env.py`,
`test_contract.py`), evaluation and frozen sets (`test_eval.py`, `test_scenario_sets.py`, `test_realism.py`,
`test_parallel.py`), tooling (`test_hooks.py`, `test_ci_pr_checks.py`). Shared fixtures are in `conftest.py` and `fire_helpers.py`.

### `data/` and `experiments/`
| Path | What |
|---|---|
| `data/maps/<tile>/` | built named tiles (`meta.json` + `static.npz`): `chouf_01`, `akkar_01` (train), `bentael_01` (val), `damour_test`, `horsh_ehden_test` (test) **and the 60 bank tiles `bank_00`–`bank_59`** (committed since 2026-10-30, D107; rebuildable with `scripts/build_tile_bank.py --build`). 384² cells (D90; some bank tiles smaller, D91). Raw rasters (`data/raw/`) are not committed |
| `data/roads/<tile>.json.gz` | OpenStreetMap roads, tracks and footpaths per tile (tile metres, frame-checked, D101): the simulator's road layer and the viewer's (D93). **All 65 committed** (2026-10-30, D107; refetch with `scripts/fetch_tile_roads.py`). © OpenStreetMap contributors, ODbL 1.0 |
| `data/geo/coastline_lb.json` | OpenStreetMap coastline of Lebanon (lat/lon), for the sea dip site (D101). © OpenStreetMap contributors, ODbL 1.0 |
| `data/geo/osm_places_lb.json`, `osm_admin_lb.json` | OpenStreetMap places and admin boundaries (governorate, caza) of Lebanon, for tile names (D189, `scripts/tile_profiles.py`). © OpenStreetMap contributors, ODbL 1.0 |
| `data/maps/tile_profiles.json` | each tile's name, caza, governorate, land-cover %, elevation range, villages and type (D189); `web/public/data/tiles.json` is the same without the test tiles |
| `experiments/<run_id>/` | one folder per run: `config.yaml`, `seed.txt`, `commit.txt`, `sim.txt`, results. Includes the sim-v1 validation baselines + sensitivity runs (2026-10-15), realism audit runs (2026-10-15) and the SIM-V2 Phase 1 before/after diagnostics (2026-10-18) |

### `web/`: the 2.5D replay viewer
| Path | What |
|---|---|
| `web/src/App.tsx` · `main.tsx` · `index.css` · `contract.ts` | app shell (top bar, Display menu, camera toolbar, help) · entry · colour tokens, the same design as `site/` (D144) · TypeScript mirror of the contract |
| `web/src/components/` | interface: `Hud` (incident card, situation, chart, ending, resources, decision log, transport bar), `EpisodePicker`, `LabelDeclutter`, `icons` · scene: `Scene`, `Terrain`, `Vegetation`, `Roads`, `Fire`, `Units`, `Logistics`, `WaterFx`, `World`, `Environment`, `Effects`, `PostFx`, `SectorGrid`, `CameraRig`, `Director`, `PerfProbe` · Brain mode (D241): `BrainPanel` (the panel), `BrainOverlay` (3D sector probabilities + order arcs), `BrainPage` (its big view on its own tab, D242), `BrainHelp` (ⓘ explanations, glossary, guide, D242) |
| `web/src/lib/` | episode loading for format v2 and older files (`episode`, `data`), replay (`replay`, `frameSource`, `fireTiming`, `decisions`), unit motion from the recorded paths (`tracks`; `roads` lays truck points onto the drawn road), words for ids (`labels`), the brain trace (`brain`, D241), Brain mode's help words (`brainHelp`) and tab link (`brainLink`, D242), terrain/landscape/patch/noise/sky, water points, camera, colours, quality presets, perf |
| `web/public/data/` | sample episodes and their maps (training/validation tiles only, recorded with today's simulator at window 192, D108) + `runs/index.json`; `brain/` brain traces of trained-commander episodes + `brain/index.json` (D241) |
| `web/tests/` · `web/scripts/` | Playwright browser tests: laptop GPU (smoke, direction, format v2) and `web/tests/ci/` (headless integration, `npm run test:ci`, config `playwright.ci.config.ts`) · screenshot (`docs-shots`, `site-shots`, `brain-shots`) and report tools |
| `web/CLAUDE.md` | rules for viewer work |

### `site/`: the project website (descriptive, not a simulator)
| Path | What |
|---|---|
| `site/shared/content.ts` | every sentence and number the site shows, typed; served by the API and rendered by the page |
| `site/shared/api.ts` | the API rules + security headers, used by both servers below |
| `site/server/` | Express 5 app for Node (local, `npm start`): the API and the built page + `app.test.ts` (Node test runner) |
| `site/worker/` · `site/wrangler.jsonc` | Cloudflare Worker (production): `/api/*`; Cloudflare serves the built page as static assets |
| `site/client/` | Vite + React + TypeScript + Tailwind 4 page: `site/client/src/sections/` (one file per section), `site/client/src/components/` (`Header`, `ui`), `site/client/src/index.css` (colour tokens, light + dark), `public/images/` (viewer v2 screenshots, `team/` portraits), `public/_headers` |
| `site/scripts/check-viewer.mjs` · `site/build/client/simulator/` (built) | checks the viewer copy built into the site (no course words, no external files) · the live viewer at `/simulator/` (D97) |
| `site/README.md` · `site/CLAUDE.md` | quick start · rules for site work (skill `/site-dev`, full doc `docs/how-site-works.md`) |

### `fleet-ui/`: LOOKOUT, the admins' page (FLEETWATCH, D228)
| Path | What |
|---|---|
| `fleet-ui/src/lib/` | `fleet.ts` (pure helpers, tested by `fleet.test.ts` with `tsx --test`) · `api.ts` (event stream + commands) · `types.ts` (the hub's shapes) |
| `fleet-ui/src/lib/budget.ts` · `history.ts` | the 72-hour budget view (used, paused, left, plan fit) · sparkline history |
| `fleet-ui/src/components/` | `TopBar`, `FleetList`, `PcDetail`, `BudgetStrip`, `Metrics`, `LogView`, `EventList`, `StopDialog`, `icons` |
| `fleet-ui/CLAUDE.md` | rules for working on the page (skill `/fleet-dev`) |

### `docker/` and `deploy/k8s/`: containers (D113)
| Path | What |
|---|---|
| `docker/sim.Dockerfile` · `viewer.Dockerfile` · `site.Dockerfile` | the three images (two-stage builds, non-root users), published as `ghcr.io/ajsaliba/wildfire-{sim,viewer,site}` |
| `docker/viewer-nginx.conf` | nginx for the viewer image: static files, the site's security headers, `/healthz` |
| `deploy/k8s/base/` | kustomize: namespace `wildfire` (Pod Security `restricted`), Deployments + Services `site` and `viewer`, Job `sim`; images from GHCR |
| `deploy/k8s/overlays/local/` | the same with self-built `wildfire-*:local` images (kind, Docker Desktop, CI) |
| `deploy/training/` | **training package for other PCs** (D211): `package.ps1` builds `dist/wildfire-training-<release>-<commit>.zip` (code, 65 tiles, `uv.lock`, scripts); on the training PC `install.cmd` (uv + Python 3.11 + locked packages, GPU check, tests, smoke run, speed calibration), `train.cmd -Seed N` (72 h, keeps the PC awake, log), `collect.cmd` (results zip), `tensorboard.cmd`; Linux `install.sh` / `train.sh` / `collect.sh`; `build_docs.py` (Markdown → PDF); guides in `docs/training-run/` |
| `docs/training-run/` | **how to run the training** (D212), Markdown + PDF: `SETUP_TRAINING_PC.md` (install and run one PC) · `TRAINING_RUN_PLAN.md` (two PCs, seeds 0 and 1, timeline, checks, what to do if a run stops) |
| `deploy/training/sentry.{cmd,ps1,sh}` · `deploy/fleet/` | **FLEETWATCH launchers** (D228): on a training PC `sentry.cmd -Hub <admin IP> -Seed N` trains under SENTRY; on an admin PC `deploy/fleet/watchtower.cmd` runs the hub (`--new-token` once) and LOOKOUT at http://127.0.0.1:8791 |

### `docs/`: documentation
| Path | What |
|---|---|
| `docs/README.md` | documentation map: which file answers which question |
| `docs/USER_GUIDE.md` · `ARCHITECTURE.md` · `JOURNAL.md` · `REPORT_NOTES.md` | how to use it · all layers and interfaces · the project story · notes for the report and defence |
| `docs/how-*-works.md` | one per module: fire, maps, units, env, eval, viewer, site, ci, containers, fleet |
| `docs/system/` | **system design** (D160): 21 named components (`components.yaml`), `SYSTEM_DESIGN.md` (how they communicate, measured costs, deployment), `README.md` (plain language), `components/<id>/README.md` + `TECHNICAL.md` · `EXTENDING.md` (one place per kind of change, the tested dependency rule, training design; D163–D166) |
| `docs/releases/` | **one notes file per version** of every track (`project-v*`, `python-sim-v*`, `web-viewer-v*`), the version index and rules (`README.md`), `UNRELEASED.md` (changes not in a version yet), `LATEST`, `retired/` (Unreal notes, D157). Append-only (D227) |
| `docs/knowledge/` | `README.md` (module map) · `assumptions.md` (every assumed number) · `implementation-decisions.md` (D1–D160) |
| `docs/log/` | `STATUS.md` (where the last session stopped) · `WORKLOG.md` (commit-level log) · `RELEASE-sim-v1.md` |
| `docs/audit/` | audits, briefs and reviews (FIX, REALISM, VIEWER, SIMV2), `realism/`, `simv2/` reports, `screens/` |
| `docs/figures/` | tile figures and viewer screenshots (`screens/`) |

### `.github/` and `.claude/`: automation
| Path | What |
|---|---|
| `.github/workflows/` | `ci.yml` (lint, contract sync, pytest) · **`architecture.yml`** (one check per component + whole system against `docs/system/architecture.lock.json`, D169) · **`integration.yml`** (current simulator records an episode and `scripts/check_episode.py` checks it; the frozen v1 viewer builds and plays a committed episode headless; artifacts `episode-current-sim`, `viewer-build`) · **`site.yml`** (project website: type check, tests, build, smoke test, Cloudflare dry run; artifact `site-build`) · **`deploy-site.yml`** (site on Cloudflare Workers: a preview per PR, production on merge into `main`) · **`security.yml`** (pip-audit + npm audit) · **`containers.yml`** (build the three images → test them in a kind Kubernetes cluster → publish to GitHub Packages) · **`workflow-lint.yml`** (actionlint) · `pr-checks.yml` (team rules) · **`pr-format.yml`** (PR title + description) · `weekly.yml` (benchmark + val baselines) · **`release-notes.yml`** (GitHub Releases from `docs/releases/`) · `label.yml` · **`viewer-truth.yml`** (viewer draws 3 committed episodes as recorded; on PRs only with the label `truth-check`, D250) · **`lint.yml`** (unicode safety + Markdown ratchet, D250) · **`codeql.yml`** (daily CodeQL) · **`ci-health.yml`** (weekly rolling `ci-health` issues) · **`contributor-trust.yml`** (`trust:*` label on outside PRs) · **`claude-review.yml`** (AI review on the label `claude-review`) — every action pinned to a commit SHA |
| `.github/dependabot.yml` · `labeler.yml` · `pull_request_template.md` · `ISSUE_TEMPLATE/` · `CODEOWNERS` · `scripts/` | action + container base image updates, security-only Python/npm updates (D250) · PR labels by path · PR description (What / Why / How it was tested) · bug report, feature request and realism report **forms**, blank issues off (D117, D250) · owner review on team-decision files · CI-only scripts (`markdown_ratchet.py`, `check_ci_health.py`) |
| `AGENTS.md` · `.githooks/` · `Makefile` · `.markdownlint-cli2.jsonc` | instructions for any AI coding agent (D250) · git pre-commit / pre-push hooks (`make hooks`) · `make verify` and the other everyday commands · the three Markdown rules · overview of all of it: [`docs/how-tooling-works.md`](docs/how-tooling-works.md) |
| `.claude/skills/` | `/session-ritual` `/env-dev` `/fire-physics` `/map-tiles` `/viewer-dev` `/experiment-run` `/contract-change` `/feature-branch` `/sanity-check` `/realism-audit` `/physics-acceptance` `/sim-release` `/site-dev` `/containers` `/docs-sync` · `/review-wildfire-change` `/verify-wildfire` (D250) · … (full list in `CLAUDE.md`) |
| `.claude/agents/` | `test-runner`, `physics-reviewer`, `contract-guardian`, `module-explainer` |
| `.claude/hooks/` · `settings.json` | session context, guard (frozen sets, rasters, contract), ruff + contract check after edits |

## License and data
The code is © 2026 Antonios Saliba and released under the [GNU Affero General Public License v3](LICENSE)
(AGPL-3.0): copies and derived works must keep the author's name, stay under the same licence with their source
code, and must not be presented as anyone else's work. The map data comes from third parties and keeps its own
licence:
Copernicus DEM GLO-30 (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS
by the European Union and ESA) · ESA WorldCover 2021 v200 (© ESA WorldCover project, CC BY 4.0) · OpenStreetMap roads,
helibase/dip-site/coastline and water-body data (© OpenStreetMap contributors, Open Database License ODbL 1.0,
https://www.openstreetmap.org/copyright). The committed `data/maps/` tiles are derived from Copernicus DEM + WorldCover;
`data/roads/` and `data/geo/` are derived from OpenStreetMap and stay under the ODbL.
Fuel models come from Anderson (1982) and moisture scenarios from Scott & Burgan (2005).
