# START HERE

**Last updated:** 2026-12-07 · **Read this first** (people and AI assistants). It says where the project stands, what to read,
and where to continue. Keep it short and current: update it at the end of every work session.

## 1. The project in three lines
An RL **commander** learns to send helicopters, fire trucks (with their crews) and drones against wildfires on real Lebanese
terrain. Python does all physics, unit behaviour, training and evaluation. The **web viewer** (TypeScript + three.js) only draws
what Python recorded. COE550, LAU, Dr. Fouad Trad · Charbel Chaaya + Antonios Saliba · build done Nov 22, buffer to Nov 29.

## 2. Where we are (2026-12-07)
**Versions (D227):** the project is at [`project-v3.0.1`](docs/releases/project-v3.0.1.md). Every version since v0.1.0 is in [`CHANGELOG.md`](CHANGELOG.md), and per track in [`docs/releases/`](docs/releases/README.md). New changes go in `docs/releases/UNRELEASED.md`, versions are cut with `/release-notes`, and history is append-only (`/project-history`).

**Newest (2026-12-07, `work/2026-12-05`, local): second test use done, final commander L1.** Labelled "second test use (after fine-tuning, chosen on val)", rules committed before the run (`docs/audit/fine_tuning/TEST2_RULES_2026-12-07.md`). test-v2: **L1 −3.697 ties nearest −3.587** (−0.110, CI −0.477 … +0.256; +0.070 CI > 0 without one windy fire) and **beats the 72 h PPO** (+0.212, CI +0.100 … +0.324); no learned policy beats nearest; hard test: all tie. All six Dec 5 baselines reproduced fire for fire. Full write-up: [`docs/report/RL_EXPERIMENTS_2026.md`](docs/report/RL_EXPERIMENTS_2026.md) §5.3, tables [`docs/audit/fine_tuning/TEST2_2026-12-07.md`](docs/audit/fine_tuning/TEST2_2026-12-07.md), figures `docs/report/figures/*_2026-12-07.png`.

**Earlier (2026-12-06 afternoon, `work/2026-12-05`, local): final push until Monday 08:00.** Plan [`docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md`](docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md) (D238 Monday test plan + fallback lookahead(R1), D239 PPO-LEI + gates, D240 learner device; proposed). STEP 1: a CUDA learner is 2.1× faster than the CPU (30.2 vs 14.4 decisions/s at 10 envs; the PPO update is half the CPU time); `finetune.learner_device` with an automatic CPU fallback after a CUDA crash. Next: build PPO-LEI + smoke round, pre-flight check (waits for the team's go).

**Before that (2026-12-06, `work/2026-12-05`, local): fine-tune sweep done, final commander chosen on val.** Two fine-tunes on CPU (crash-safe, D235/D237): R1 from the DAgger clone −1.202, R2 from PPO best −1.273 (= its start); neither beats nearest (−1.085) alone. The best commander is the **critic-guided lookahead with R1's actor + critic, −0.929 on val-v2**: +0.35 vs PPO best (CI +0.11 … +0.59), +0.10 vs the other lookaheads, a tie with nearest (+0.16, CI −0.08 … +0.39; +0.04 without one fire). Reports `docs/audit/fine_tuning/SWEEP_R1.md`, `SWEEP_R2.md`; **next steps (team OK first): [`docs/audit/fine_tuning/NEXT_STEPS.md`](docs/audit/fine_tuning/NEXT_STEPS.md)** (final = lookahead(R1), one labelled test-v2 run, demo replays, report/slides). Backup of docs + code (no experiments/zips/replays): branch `results/2026-12-05`.

**Before that (2026-12-05, `work/2026-12-05`, local): the 72 h run is validated** ([`docs/audit/TRAINING_VALIDATION_2026-12-05.md`](docs/audit/TRAINING_VALIDATION_2026-12-05.md)). One run arrived (seed 1, Antonios' PC, sim-v3 + `decisions_per_s 24` from its calibration, 6.22 M decisions in 69 h; `experiments/20261125-1532_commander`, delivered files in `Training/`, gitignored). PPO clearly beats do-nothing but stays below nearest (val-v2: best checkpoint 3.37 M −1.28, final −1.33, nearest −1.09, do-nothing −2.65); it stopped improving after ~2–3 M decisions. Seed 0 not delivered; two checkpoints corrupt in transfer. Scripts: `training_curves.py`, `validate_training.py`, `validation_report.py`, `record_validation_replays.py` (evaluate in a worktree at the run's commit).

**Before that: Phase 5 done and sim-v3 frozen**, merged into `main` by #60 (09f0298, 2026-11-24; `python-sim-v3.0.0`, `web-viewer-v2.4.0`): contract v3 reward (D216, D221), escape never cheaper than burning on (D225), frozen v2 sets (tag `test-set-v2`), training settings (measured reward scale, val-v2 evals + health flags D223, KL penalty towards the BC policy + entropy 0.002 → 0.0005 D226), abstract MDP (D224), tag `sim-v3`. Report `docs/audit/simv3/PHASE5_REPORT.md` §1–§3. 30-min learnability: the critic learns, PPO not yet better than nearest. Next: set `budget.decisions_per_s` from the slower PC (Antonios measures it), then the two 72 h runs (seeds 0 and 1). The table below is the state of 2026-11-12.
**Demo feature (2026-12-06, `feat/brain-mode`, D241 proposed): Brain mode** in the viewer (**Side Brain**: `b` key or the top-bar button, a panel beside the replay; **Big view Brain**: Shift + B, the same as a dashboard on its own tab, D242/D243, merged #67–#69): for a trained PPO commander it shows decision by decision what the network sees, where it looked (saliency), the probability of every sector and mode after the mask, the critic's value and advantage, the layers, and the training story with the baselines next to it. Recorded, not live (BEACON may not import COMMANDER). Make a trace: `scripts/train_commander.py --explain experiments/<run>/model --tile <tile> --seed <s>` plus the matching episode `scripts/make_sample_episode.py --policy ppo:experiments/<run>/model`; see `docs/how-viewer-works.md` (Brain mode) and `docs/USER_GUIDE.md` §6.1a.

**Newest: Phase 5 done and sim-v3 frozen**, merged into `main` by #60 (09f0298, 2026-11-24; `python-sim-v3.0.0`, `web-viewer-v2.4.0`): contract v3 reward (D216, D221), escape never cheaper than burning on (D225), frozen v2 sets (tag `test-set-v2`), training settings (measured reward scale, val-v2 evals + health flags D223, KL penalty towards the BC policy + entropy 0.002 → 0.0005 D226), abstract MDP (D224), tag `sim-v3`. Report `docs/audit/simv3/PHASE5_REPORT.md` §1–§3. 30-min learnability: the critic learns, PPO not yet better than nearest. Next: set `budget.decisions_per_s` from the slower PC (Antonios measures it), then the two 72 h runs (seeds 0 and 1). The table below is the state of 2026-11-12.

**Now: simv3 Batch 1** (`docs/audit/simv3/`: plan `BATCH1_SIM_FIX.md`, report `batch1_report_2026-11-12.md`, **handoff `HANDOFF_2026-11-08.md`**). Steps 0, 1 and 2 final are on `main` (#48), tagged `python-sim-v2.0.0-alpha.4`; Step 2b (#49) is `python-sim-v2.0.0-alpha.5` (`fix/hose-reach` = archive, never merge).

| Area | State |
|---|---|
| Batch 1 Step 1: water controls the fire (put out = BURNED for good, 90 min pre-wet, `extinguish` event) | ✅ D135 accepted, merged (#48) |
| Batch 1 Step 0: env reset 1.33 → 0.36 s, 21.7 → 31.9 decisions/s | ✅ merged (#48, D137 proposed) |
| Batch 1 Step 2 final: 90 m hose, 3 min set-up, crew at the nozzle, 8 safety fixes, 0 crews caught | ✅ merged (#48, D136 proposed); ⚠ engines ~6× weaker: Step 2b engagement doctrine next (handoff) |
| Batch 1 Step 2b: engagement doctrine, flame length, fleet 3 · 4 · 3 · 3 | ✅ merged (#49, D139, D140 proposed): engines work again, 0 crews caught on the 4 demo fires (not 0 on every validation scenario), env about 18 % slower (`batch1_report_2026-11-12.md` §8) |
| Batch 1 Step 3: baseline 4 `line_ahead` + `contained` metric | ✅ on `feat/baseline-line-ahead` (D146 proposed): contains 23 % of the 60 val fires, nearest 25 % |
| Batch 1 Step 4: control tests + controllability gate | ⛔ **STOP, team decision**: on `test/containment` (D147 proposed); water and lines work cell by cell, but line_ahead contains 13 % of medium fires (< 40 %): too hard (`batch1_report_2026-11-12.md` §11) |
| Gate review G1–G5 (line rates, anchored line, engine indirect work, crew safety = Step 5, escape rule) | ⛔ **STOP, team decision**: done on `fix/g1-line-rates` … `fix/g5-escape-rule` (D148–D152 proposed); line_ahead still contains 13 % of medium fires; crews caught per 60 val episodes nearest 5 · line_ahead 7 · do-nothing 0 (`batch1_report_2026-11-12.md` §12–17) |
| Batch 1 integration, option (f) (dithering fix D154, strong-wind doctrine D153, road-path check D155, diagnostics D156) | ✅ merged (#51), D153–D156 accepted; crews caught 6 per 60 val accepted as a known limitation |
| Batch 1 Steps 6–7 (episode checker in CI, live = replay, true-north demos, `obs_mode`, flame-length metric, live hour; PPO learnability) | ✅ on `feat/step6-7` (D170–D173 proposed). **PPO does not learn in 30 min** (ends near do-nothing; under the current reward do-nothing has the best val return, mostly from crews caught + flight cost); determinism OK; PPO 28.6 decisions/s with 8 workers (budget 75 not met). Report §19 |
| Cleanup merge (main's D157–D169 + Steps 6–7) | ✅ on `integration/cleanup-merge` (merge commit, no rebase; tag `backup/step6-7-2026-11-14`). Step 6 decisions renumbered D170–D173; nothing lost: 10/10 episode hashes and 180/180 val rows identical (report §20) |
| Viewer visual phase V1 "truth and layers" (`docs/audit/viewer/VIEWER_PLAN_2026-11-14.md`) | ✅ on `viewer/v1-truth` (stacked on `integration/cleanup-merge`, D174–D178 proposed): truth view + truth check PASS (100 % of 2.21 M cells in truth / 3D / 2D, units within 1 cell), layers, the 6 gaps of 2026-11-10 closed; report `docs/audit/viewer/v1/REPORT.md`. Next: V2 terrain, V3 units |
| Batch 2 viewer (truth toggle, terrain + roads, unit motion incl. hose, fire/water look, IR layer, live = replay) | ⬜ after the Step 4 gate (`BATCH2_VIEWER.md`) |
| Fire physics (Rothermel, 16 directions, wind walk, smoulder cap, crown spotting) | ✅ validated, merged |
| Window 192 × 192 (5.76 km), agent view 96 × 96, 384² real tiles, optional Numba | ✅ merged |
| Contract v2 + escape rule + acceptance gate (`docs/audit/simv2/ACCEPTANCE.md`) | ✅ merged |
| Phase 4b real geography in the sim: OSM roads (all 65 tiles), real helibases, real dip sites, roadside water | ✅ on `feat/simv2-phase4` (D101) |
| Data in git: all 65 tiles + 65 road caches (53 MB) | ✅ on `feat/simv2-phase4` (D107) |
| Phase 4c unit types + 13 fixed slots + masks + fleet per episode | ✅ on `feat/simv2-phase4` (D102 accepted) |
| Phase 4d movement (engines on roads only, crews on foot from the truck; fleet default → 3 · 4 · 0 · 3) | ✅ merged (#45, D119 proposed) |
| Phase 4e minimum (statuses WAITING / REFUELING / CAUGHT, orders persist, interception) | ✅ merged (#45, D120 proposed) |
| ~~Several fires in one episode~~ → **one fire per map** | ✅ multi-fire (D121) removed in #46 (2026-11-03, user decision); recorded as D161 (2026-11-11). Frozen two-fire specs still replay as stored |
| **Phase 4g: episode format v2 written by Python** (per-minute `path`, crew walk, reasons, decision log, ending) | ✅ on `contract/v2-episode-format` (from `feat/sim-multi-fire`, D122 proposed), PR after the one above |
| Phase 4f (drones follow the front), 4h (short audit) | ⬜ 4f after the freeze (handoff 2026-11-03 §5) |
| Phase 5 rules (escape + penalty, seasonal weather, medium difficulty, loophole tests) | ✅ on `phase5/rules` (D216–D225 accepted 2026-11-24; report `docs/audit/simv3/PHASE5_REPORT.md`) |
| Phase 6 freeze | ✅ **sim-v3** tagged 2026-11-24 on `phase5/rules` (sim-v2 was never tagged) |
| Viewer v2 (read contract/episode v2, 192 window, draw only Python paths) + demo re-recorded on the real tiles | ✅ D108/D109 on `main`; **draws only the recorded paths since D122** (truck router + crew guess deleted, fire labels for several fires), demo re-recorded with the current simulator on 2026-11-08 (D145: fleet 3 · 4 · 3 · 3, daytime starts) |
| Website and viewer design (D141–D144): large spacious layout, hero clip of a recorded fire, viewer in the same design | ✅ on `feat/site-ops-console`, D141–D145 proposed |
| **System design pass (2026-11-11):** 18 named components + plain/technical docs (`docs/system/`, D160), exact route memo (D158, identical results, −6/−9 % per decision), RELAY batched workers + tile cache for training (D159, model +22 % at the same RAM; the RELAY transport was removed again by D168, the tile cache stays) | ✅ on `perf/system-design-pass` (D158–D160 proposed); D159 to confirm with `ppo_smoke.py --envs-per-worker` on the RTX laptop |
| **Architecture pass (2026-11-12):** unit registry + capabilities (D163), one policy interface for rules and trained models (D164), dependency rule checked by a test (D165), logistics placement out of the env (D166); guide `docs/system/EXTENDING.md` | ✅ on `perf/system-design-pass` (D163–D166 proposed): masks, observations, rewards, info and recorded frames of 9 episodes byte-identical; loading a real PPO checkpoint through `ppo:<path>` still to try on the RTX laptop |
| **Training slot (2026-11-12):** all training code removed (RELAY, smoke-test network, PPO loader and scripts) so the training component is designed from scratch; COMMANDER kept as a `planned` component (`src/agents/`, allowed imports declared and checked), `LOADERS` empty (one line plugs a trained model in), acceptance training rows NOT RUN; unused counters/methods removed | ✅ on `refactor/training-slot` (D168 proposed), from `perf/system-design-pass`; guide `docs/system/EXTENDING.md` §4 |
| **Architecture lock (2026-11-12):** the architecture after D168 is frozen in `docs/system/architecture.lock.json` (each component's public interface + every name it imports from another component); one GitHub check per component + one for the whole system (`architecture.yml`); PR rule: decision + human label `architecture-change`; Claude hooks (edit check, ask before architecture edits, stop gate) and skills `/architecture-guard`, `/architecture-change` | ✅ on `refactor/training-slot` (D169 proposed); merged (#54, CI fix #55); label created, `main` protected with the Architecture checks required (`docs/how-ci-works.md`) |
| **Training component (2026-11-17, D207):** COMMANDER built in `src/agents/`: behaviour cloning from `nearest` → MaskablePPO with a sector CNN through calm → windy → full stages (`configs/training.yaml`), env reward unchanged (decomposition in §16 D207); `scripts/train_commander.py` (`--smoke`), loader `ppo:<run>/model`, run checks feed the acceptance rows; `docs/how-training-works.md` | 🟡 on `feat/commander-training` (D207 proposed, lock rewritten, not committed); no trained model yet |
| Training: Q-learning on the abstract MDP; baselines 5–6 (baseline 4 `line_ahead` exists, D146) | ⬜ (owners TBD) |

## 3. Key decisions to know (full list: `PROJECT.md` §16)
- **D59 / D98:** Python is the only simulator. The web viewer is the demo and **draws only Python's recorded paths**.
- **Fleet (fixed, D103, D140):** 3 helicopters · 4 engines (each truck carries its crew, who walk out to cut lines) · 3 hand crews · 3 drones,
  the 13 slots of the contract (D102).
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
4. **The current plan:** `docs/audit/simv2/realism_check_2026-11-08.md` §10 (P0 truth view + sync checks → P1 water / hose / line fixes · P2 viewer →
   P3 Phase 4 close-out → P4 Phase 5 + freeze ~Nov 14–15), with the findings of 2026-11-08 (§1–§9)
5. Your task's guide:
   - simulator work → `docs/audit/simv2/phase4_design.md` (D100) + `docs/audit/simv2/phase4_progress.md`
   - viewer work → `docs/audit/simv2/VIEWER_V2_GUIDE.md` + episode format v2 in `docs/audit/simv2/phase4_design.md` §4
   - maps/data → `docs/audit/simv2/MAPS_SPEED_BRIEF.md` + `docs/how-maps-work.md`
6. `docs/audit/simv2/ACCEPTANCE.md`: the gate every change must keep
7. Only the `PROJECT.md` section you touch (it is long)
8. Background when needed: `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`, `docs/REPORT_NOTES.md`, `docs/JOURNAL.md`

## 5. Setup
**One click (Windows, D201):** double-click `Replay.bat` in the repo root (or `scripts/launch/Replay.bat`) (the replay viewer), `Live.bat` (the live
simulator + viewer, opened on the Live panel) or `Dev.bat` (Vite dev server + live simulator). They check uv, Python 3.11,
Node and npm, update the dependencies, start the servers, open the browser, and stop everything when the window closes
(`python scripts/launch/launch.py replay|live|dev` on any OS). Since 2026-12-07 (D246) the launcher turns QuickEdit off for its window (a click no longer freezes the servers),
writes all server output to `logs/launch/<date>_<mode>.log`, restarts a server that exits by itself (at most 5 times in
10 min) and serves on `127.0.0.1`.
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
- **Before any code change:** `/architecture-guard` (D169): code fits the locked architecture
  (`docs/system/architecture.lock.json`), never the reverse; `/architecture-change` only by team decision.
- **Before any structural change:** `docs/system/EXTENDING.md`: one place per kind of change, the dependency rule and the
  docs rule are tests (`check_architecture.py`, `check_component_docs.py`, both run by `pytest`). Big picture:
  `docs/system/END_TO_END.md`; components and measured costs: `docs/system/SYSTEM_DESIGN.md`.
- **Simulator (Charbel):** Batch 1 integration is on `main` (#51), so Batch 1 Steps 6–7 are unblocked (episode checker +
  `obs_mode` + flame-length metric + live hour, PPO learnability; `docs/audit/simv3/HANDOFF_2026-11-08.md`), then Phase 5
  rules and the Phase 6 freeze (~Nov 14–15).
- **This branch (Antonios):** `refactor/training-slot` (D168 + D169, local) sits on `perf/system-design-pass` (D158–D160,
  D163–D167), which sits on `chore/remove-unreal` (D157): merge in that order; the team reviews D158–D169. There is no
  training code to check on the RTX laptop any more: the training component starts from its slot.
- **Viewer:** Batch 2 (`docs/audit/simv3/BATCH2_VIEWER.md`) after the freeze.
- **Training (Antonios, `feat/commander-training`, D207):** `uv run python scripts/train_commander.py --smoke`, commit, then
  real runs planned for 72 h each on other PCs from the training package (D211: `deploy/training/package.ps1`, then
  `docs/training-run/` (Markdown + PDF): two PCs, seeds 0 and 1, 72 h each, started 2026-11-20, D212; the installer
  measures `budget.decisions_per_s`) and `run_set --set val` with the baselines next to it; `docs/how-training-works.md`.
- **Training now (2026-11-24, `phase5/rules` at tag `sim-v3`):** Antonios measures his PC's speed (`install.cmd` calibration or `train_commander.py --learnability --seed 1`); `budget.decisions_per_s` = the slower PC × 0.95, committed and tagged `sim-v3.1` / `python-sim-v3.1.0` (`sim-v3` stays at 2e1cadb), package built from it; then both PCs train 72 h (seeds 0 and 1) from the same package with `install.cmd -SkipCalibration`, checks at 6 h and 12 h in `PHASE5_REPORT.md` §3.
- **Training now (2026-12-05):** the seed 1 run is validated (report above, §6 = what a fine-tune would change). Open: seed 0's result zip, the two corrupt checkpoints re-sent, the trained model in live mode (architecture decision), the 8 validation replays vs the viewer-truth CI job (separate commit 90f3a74).
- **Fine-tune plan (2026-12-05, D230–D232, proposed):** [`docs/audit/PLAN_FINETUNE_2026-12-05.md`](docs/audit/PLAN_FINETUNE_2026-12-05.md). Diagnosis: drift after the BC anchor ended, updates frozen late, noisy 12-fire checkpoint choice. Phases: hidden-bug checks (no training) → mini-sweep V1–V3 from `full_3366240` + critic-guided lookahead `ppo_lookahead` → overnight run (team OK), choice on val only. A second test use is labelled and shown next to the first (D232). Phase reports: `docs/audit/fine_tuning/`.
- **Fine-tune now (2026-12-06):** final push, see [`docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md`](docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md) (sweep R1 + R2 done, R3 skipped; [`NEXT_STEPS.md`](docs/audit/fine_tuning/NEXT_STEPS.md) is the fallback). Fine-tune on this laptop only on CPU (`CUDA_VISIBLE_DEVICES=-1`, the GPU bluescreens under PPO); pause Windows Update during long runs.
- **Training PCs from the admin PCs (FLEETWATCH, D228, `feat/watchtower`):** start each run with `sentry.cmd -Hub <admin IP> -Seed N`, run `deploy/fleet/watchtower.cmd` on the admin PC and open http://127.0.0.1:8791 (skill `/fleet-ops`, `docs/how-fleet-works.md`, screens in `docs/FLEETWATCH_GUIDE.md`). A pause
  pauses the 72-hour budget too (D229). Rehearse with `scripts/fleet_demo.py`.
- **Demo (Dec 8): Brain mode (D241, `feat/brain-mode`):** generate the trace from the best 72-h model (the bundled one is a weak smoke model), check the "✓ N orders match the episode" chip, rehearse with `web/scripts/brain-shots.mjs`.
- **Both:** owners for baselines 5–6 (the abstract MDP is done: D224).

## 7. End of every session
Update `docs/log/STATUS.md`, `WORKLOG.md`, `JOURNAL.md`, `REPORT_NOTES.md` if a result appeared, `PROJECT.md` §16 for every
decision, and **this file's section 2 and 6**.
