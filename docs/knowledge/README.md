# Project knowledge — start here

This folder is the long-term memory of the project for humans **and** Claude sessions.
Read the one note you need; don't read everything.

| Note | Read it when |
|---|---|
| [`../../PROJECT.md`](../../PROJECT.md) | the spec / plan / decision log (source of truth) |
| [`../system/SYSTEM_DESIGN.md`](../system/SYSTEM_DESIGN.md) | the 21 named components (ATLAS … LOOKOUT), how they communicate, measured costs; per component `../system/components/<id>/` (plain + technical) |
| [`../../README.md`](../../README.md) | the **current version** of every track and what lives in **every directory** of the repo |
| [`../releases/README.md`](../releases/README.md) | versions: the two tracks (Python simulator, web viewer), current version of each, all tags with release notes, how to make a release (D65) |
| [`assumptions.md`](assumptions.md) | you need a number's value, source and confidence (🔴/🟡), or you add one |
| [`implementation-decisions.md`](implementation-decisions.md) | you wonder *why* the code does X where the spec was silent or ambiguous |
| [`../how-fire-works.md`](../how-fire-works.md) | Rothermel, moisture, directional spread, spotting, wet/firebreak cells |
| [`../how-maps-work.md`](../how-maps-work.md) | DEM + WorldCover → tiles, the 60-tile Lebanon bank, synthetic maps, map variation, geographic hold-out, frozen test/val sets |
| [`../how-units-work.md`](../how-units-work.md) | helicopter / crew / drone state machines and timing |
| [`../how-env-works.md`](../how-env-works.md) | `WildfireEnv` step loop, observation, masks, reward, threat map (60 m blocks, D88), recorder |
| `src/accel.py` (in [`../how-fire-works.md`](../how-fire-works.md), [`../how-units-work.md`](../how-units-work.md)) | optional Numba kernels: fire front, truck route (D86, D87) |
| [`../how-eval-works.md`](../how-eval-works.md) | baselines 1–3, the evaluation harness (frozen sets, bootstrap CIs, paired differences), run folders, worker pools, benchmarks |
| [`../how-training-works.md`](../how-training-works.md) | COMMANDER (D207): why MaskablePPO, the sector CNN, the reward decomposition (why it is left unchanged), behaviour cloning, the curriculum, the run checks; looking inside the trained network for Brain mode (D241) |
| [`../how-viewer-works.md`](../how-viewer-works.md) | the 2.5D React Three Fiber viewer (with screenshots) |
| [`../how-site-works.md`](../how-site-works.md) | the descriptive project website in `site/`: Express API + React/Tailwind page, where its text lives (`shared/content.ts`), design and accessibility rules, CI (D83) |
| [`../how-containers-work.md`](../how-containers-work.md) | the Docker images (`docker/`), Docker Compose, the Kubernetes files (`deploy/k8s/`), how `containers.yml` tests them in kind and publishes them as GitHub Packages, pull secrets, limits (D113) |
| [`../how-ci-works.md`](../how-ci-works.md) | the GitHub Actions workflows: what each one checks, when it runs, what a red check means, how to run the same checks locally |
| [`../FLEETWATCH_GUIDE.md`](../FLEETWATCH_GUIDE.md) | using LOOKOUT screen by screen (screenshots): the budget strip, pause / resume, log, stop, troubleshooting |
| [`../how-fleet-works.md`](../how-fleet-works.md) | FLEETWATCH (D228): watching and commanding the training PCs from the admin PCs: SENTRY, WATCHTOWER, LOOKOUT, SIGNAL, the handshake, pause / stop of the process tree |
| [`../audit/2026-10-16-realism.md`](../audit/2026-10-16-realism.md) | is the simulator realistic and learnable? direction check, unburned islands, difficulty, units, scale (`src/eval/realism.py`, `scripts/realism_audit.py`) |

## Module dependency graph
```
configs/*.yaml ─► src/config.py ─┬─► src/fire/      (physics, no knowledge of units or RL)
                                 ├─► src/mapprep/   (static layers → TileMap)
src/contract.py ◄────────────────┼─► src/units/     (scripts; read FireGrid + TileMap, write water/firebreaks)
                                 └─► src/env/       (glues everything, Gymnasium API, recorder → web/)
                                          ▲
                     src/baselines/ ──────┤ (same action interface as the agent)
                     src/eval/ ───────────┘ (runs policies on frozen scenario sets → experiments/)
```
Rule of thumb: `fire` never imports `units` or `env`; `units` never imports `env`. That keeps each layer
testable alone and explainable alone.
