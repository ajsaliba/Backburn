# START HERE

**Last updated:** 2026-10-30 · **Read this first** (people and AI assistants). It says where the project stands, what to read,
and where to continue. Keep it short and current: update it at the end of every work session.

## 1. The project in three lines
An RL **commander** learns to send helicopters, fire trucks (with their crews) and drones against wildfires on real Lebanese
terrain. Python does all physics, unit behaviour, training and evaluation. The **web viewer** (TypeScript + three.js) only draws
what Python recorded. COE550, LAU, Dr. Fouad Trad · Charbel Chaaya + Antonios Saliba · build done Nov 22, buffer to Nov 29.

## 2. Where we are (2026-10-30)
| Area | State |
|---|---|
| Fire physics (Rothermel, 16 directions, wind walk, smoulder cap, crown spotting) | ✅ validated, merged |
| Window 192 × 192 (5.76 km), agent view 96 × 96, 384² real tiles, optional Numba | ✅ merged |
| Contract v2 + escape rule + acceptance gate (`docs/audit/simv2/ACCEPTANCE.md`) | ✅ merged |
| Phase 4b real geography in the sim: OSM roads (all 65 tiles), real helibases, real dip sites, roadside water | ✅ on `feat/simv2-phase4` (D101) |
| Data in git: all 65 tiles + 65 road caches (53 MB) | ✅ on `feat/simv2-phase4` (D107) |
| Phase 4c unit types + 13 fixed slots + masks + fleet per episode | ✅ on `feat/simv2-phase4` (D102 accepted) |
| Phase 4d movement (engines on roads only, crews on foot from the truck; fleet default → 3 · 4 · 0 · 3) | ✅ on `feat/simv2-phase4d` (local, D119 proposed) |
| Phase 4e minimum (statuses WAITING / REFUELING / CAUGHT, orders persist, interception) | ✅ on `feat/simv2-phase4d` (local, D120 proposed) |
| Phase 4f–4h (drones as scouts, decision log + episode v2 writer, short audit) | ⬜ later |
| Phase 5 rules (escape + penalty, seasonal weather, medium difficulty, loophole tests) | ⬜ direction decided |
| Phase 6 freeze sim-v2 | ⬜ target Nov 1–2 (max Nov 6) |
| Viewer v2 (read contract/episode v2, 192 window, draw only Python paths) + demo re-recorded on the real tiles | ✅ on `feat/viewer-v2-maps` (D108, D109 proposed); full `path`/`crew`/`decision`/`ending` need Phase 4g |
| Training: Q-learning on the abstract MDP + PPO on the full env; baselines 4–5 | ⬜ after the freeze (owners TBD) |

## 3. Key decisions to know (full list: `PROJECT.md` §16)
- **D59 / D98:** Python is the only simulator. The web viewer is the demo and **draws only Python's recorded paths**. Unreal frozen.
- **Fleet (fixed, D103, 2026-10-30):** 3 helicopters · 4 engines (each truck carries its crew, who walk out to cut lines) · 3 drones.
  The 13-slot contract (D102) stays; hand-crew slots are masked as absent. Code default is still 2 · 2 · 0 · 2 until 4d.
- **Interception is a must** for helicopters and engines; **drones** are visible scouts following the fire front, the
  agent's observation does not change (D106).
- **Initial attack (D104):** a fire burning on the window border (several cells for ≥ 10 min) has escaped → `terminated` with a
  penalty scaled to an escaped fire's typical loss (sized in Phase 5). The 6 h limit is `truncated`.
- **Weather (Phase 5, D105):** average day of spring / summer / fall; medium difficulty, fixed; no extreme sampling; loophole tests.
- **Realism threshold:** Lebanese characteristics, not one-to-one fidelity. Simple option + 🔴 flag when unsure. No new research.
- **Git:** one branch per step, PR into `main`, "Create a merge commit". Never push to `main` directly.

## 4. Read in this order
1. `START_HERE.md` (this file)
2. `CLAUDE.md`: rules for AI assistants, code map, conventions
3. `docs/log/STATUS.md`: the latest session state and next step
4. Your task's guide:
   - simulator work → `docs/audit/simv2/phase4_design.md` (D100) + `docs/audit/simv2/phase4_progress.md`
   - viewer work → `docs/audit/simv2/VIEWER_V2_GUIDE.md` + episode format v2 in `docs/audit/simv2/phase4_design.md` §4
   - maps/data → `docs/audit/simv2/MAPS_SPEED_BRIEF.md` + `docs/how-maps-work.md`
5. `docs/audit/simv2/ACCEPTANCE.md`: the gate every change must keep
6. Only the `PROJECT.md` section you touch (it is long)
7. Background when needed: `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`, `docs/REPORT_NOTES.md`, `docs/JOURNAL.md`

## 5. Setup
```
uv sync --extra rl --extra gis --extra speed
uv run pytest -q
uv run python scripts/acceptance.py      # optional, ~6 min
npm --prefix web ci && npm --prefix web run build
```
**Or no setup at all (D113):** `docker run --rm ghcr.io/ajsaliba/wildfire-sim:latest`, `docker compose up --build`,
`kubectl apply -k deploy/k8s/base` (images published by `containers.yml`; guide `docs/how-containers-work.md`).
**Data comes with the repo, just `git pull`** (D107): all 65 tiles in `data/maps/<tile>/` (`meta.json` + `static.npz`) and
their OpenStreetMap road caches in `data/roads/<tile>.json.gz`, 53 MB in total. Nothing to download to run the simulator.
Attribution: © OpenStreetMap contributors (ODbL 1.0) · Copernicus DEM GLO-30 (© DLR, © Airbus, provided under COPERNICUS by the
EU and ESA) · ESA WorldCover 2021 (CC BY 4.0). Full text: README "License and data".

## 6. Where to continue
- **Charbel (sim):** 4d + 4e minimum done on `feat/simv2-phase4d` (PR into `main`, D119/D120 for review); next 4f–4h, Phase 5, the freeze.
- **Antonios (viewer):** viewer v2 is on `main` (PRs #32–#34, `feat/viewer-v2-maps`, `feat/viewer-road-motion`, `feat/viewer-site-look`;
  D108, D109, D111, D112 proposed). Open: the viewer still routes trucks itself (D109/D111 vs D98). Re-record the demo set once
  Phase 4g writes `path`/`crew`/`decision`/`ending`. After `git pull`, run `npm --prefix web ci` (new font packages since D112).
- **Both, after the freeze:** pre-training lecture, owners for baselines 4–5 / abstract MDP / PPO, then training.

## 7. End of every session
Update `docs/log/STATUS.md`, `WORKLOG.md`, `JOURNAL.md`, `REPORT_NOTES.md` if a result appeared, `PROJECT.md` §16 for every
decision, and **this file's section 2 and 6**.
