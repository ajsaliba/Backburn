# Unreleased changes

Merged into `main` (or about to be) and not in any tagged version yet. **Every PR adds its lines here** (skill
`/docs-sync` step 5). At the next release, `/release-notes` moves them into the new notes file, and this list starts
again. Not a release: the publish workflow skips this file.

Format: one bullet per change, under the track it belongs to · `(#PR, Dnnn)` · newest at the bottom.

## Project
- **Version history rebuilt and protected (D227):**
  - a new `project-v*` track (16 versions, v0.1.0 … v3.0.1, tagged on their historical commits);
  - the gap versions `python-sim-v2.0.0-alpha.6`–`alpha.8` and `web-viewer-v2.2.0`–`v2.4.0`;
  - the Unreal notes restored in `docs/releases/retired/`;
  - `CHANGELOG.md`;
  - skills `/release-notes`, `/project-history` and `/docs-audit`;
  - an append-only history rule in `ci_pr_checks.py` and the guard hook.

- **FLEETWATCH (D228):** the admin PCs watch the training PCs and pause / resume / stop them by IP address. Four new components: SIGNAL (signed protocol), SENTRY (training-PC agent, `sentry.cmd`), WATCHTOWER (admin-PC hub, `deploy/fleet/watchtower.cmd`), LOOKOUT (`fleet-ui/` page); `configs/fleet.yaml`, workflow `fleet.yml`, skills `/fleet-ops` `/fleet-dev`, `docs/how-fleet-works.md`, `scripts/fleet_demo.py`. Architecture lock rewritten (D228).
- **Pause = pause the 72-hour budget (D229):** SENTRY writes `pause_ledger.json` into the run folder before resuming;
  COMMANDER's run clock (`src/agents/_clock.py`) leaves paused time out of the deadline, elapsed time, speed and ETA
  (`training_check.json` adds `paused_hours`). `configs/training.yaml` `budget.pause_file`, `pause_recheck_s`.
- **LOOKOUT redesigned:** master-detail console with a 72-hour budget strip (used, paused not counted, left, plan-fit
  warning), curriculum bar, sparklines, live log, Stop by typing the PC's name, light / dark theme, phone layout;
  illustrated guide `docs/FLEETWATCH_GUIDE.md` (9 screenshots in `docs/figures/fleet/`).
- **Training validation of the 72 h run** (2026-12-05, `docs/audit/TRAINING_VALIDATION_2026-12-05.md`): seed 1
  (sim-v3) imported, curves, val-v2 checkpoint sweep, hard val, behaviour metrics, final test once (test-v2: PPO
  −3.91, nearest −3.59, do-nothing −4.41); scripts `training_curves.py`, `validate_training.py`,
  `validation_report.py`, `record_validation_replays.py`; 8 validation replays (PPO vs nearest) recorded locally (commit `90f3a74`, kept off `main` until the viewer-truth CI question is decided).
- **Fine-tune plan** (2026-12-05, D230–D232 proposed, `docs/audit/PLAN_FINETUNE_2026-12-05.md`): diagnosis of the 72 h
  run, phased plan (bug checks → mini-sweep + critic-guided lookahead → overnight, choice on val only), rule for a
  second test use; report notes: results, paper framing, limitations L-RL1–6.
- **Fine-tune Phase 3** (2026-12-05, D233–D236 proposed, `docs/audit/fine_tuning/PHASE3_2026-12-05_lookahead_clone_finetune.md`):
  lookahead commander scored on val-v2; baseline `doctrine` (`src/baselines/_doctrine.py`); DAgger clone of nearest;
  fine-tune mode with 30-min checkpoints, resume and a restart supervisor (`src/agents/_finetune.py`,
  `train_commander.py --finetune <v> --supervise`, `configs/training.yaml finetune`), crash-tested on CPU (kill → resume → finish; a false restart after a shutdown crash fixed); overnight sweep driver (not run yet).
  Sweep settings (D237): 260 k decisions or 5 active hours per run, R1 from the DAgger clone, `--finetune-resume <run>`
  after a reboot, fsync before every rename, fallback to an older checkpoint.
  Sweep R1 scored (`docs/audit/fine_tuning/SWEEP_R1.md`): R1 −1.202, lookahead with R1's critic −0.929 on val-v2.
  Sweep R2 scored (`docs/audit/fine_tuning/SWEEP_R2.md`): R2 −1.273 (= its start), lookahead with R2's critic −1.031;
  R3 skipped. Next steps (final lookahead, labelled test-v2 run, demo replays, report): `docs/audit/fine_tuning/NEXT_STEPS.md`.
- **Fine-tune learner device (D240):** `finetune.learner_device` cpu | cuda | auto; simulator workers stay on the CPU; after a CUDA attempt that did not finish the supervisor continues on the CPU (`CUDA_VISIBLE_DEVICES=-1`); `_prepare(name=, overrides=)` for chained stages. CUDA learner 2.1× faster on the laptop (30.2 vs 14.4 decisions/s). Final-push plan (D238, D239): `docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md`.
- **Second test use (2026-12-07, D244 proposed):** labelled run on test-v2 + hard test, rules committed first; L1 ties
  nearest, beats the 72 h PPO on test-v2. Master report `docs/report/RL_EXPERIMENTS_2026.md` (§5.3) with figures in
  `docs/report/figures/` (training curves, reward terms val/test, val-v2 journey); tables `docs/audit/fine_tuning/TEST2_2026-12-07.md`.

## Python simulator
- *(nothing yet)*

## Web viewer
- **Trained commanders in live mode (D245):** the Live panel offers U1b and the lab PPO next to the rules (server-side
  name → model table in `src/server/live.py`); L1 stays replay-only. 20 demo replays added (4 val fires × do-nothing,
  nearest, lab PPO, U1b, L1; ids `<fire>_<policy>_demo1207`, appended to `runs/index.json`).
- **Website version list brought up to date** (D227): it now shows `project-v3.0.1`, `python-sim-v3.0.0` and
  `web-viewer-v2.4.0` (`site/shared/content.ts`, the "Project" section).
- **Launcher stability (D246 proposed):** `Replay.bat`/`Live.bat` froze after a while: Vite writes a line to the console
  (e.g. an /api proxy error) and a QuickEdit selection in that window blocks the write, so the viewer stopped answering;
  in Live a server exit also took the viewer down. `launch.py` now turns QuickEdit off, closes the servers' stdin, logs
  everything to `logs/launch/`, restarts an exited server (≤ 5 per 10 min) and binds `127.0.0.1` (Node 24 bound
  `localhost` to ::1, so the launcher's port check failed at start).
- **Crew look for the demo (viewer only):** Civil Defence engine crews wear a navy uniform with reflective stripes and a
  yellow helmet (the tan coat read as skin); the digging stroke leans the trunk at most ≈ 26° (was up to 0.7 rad on top of
  Idle); figures of a crew keep ≥ 1.1 m apart; the hose lies on the drawn terrain mesh, 0.7 m beside the walk.
