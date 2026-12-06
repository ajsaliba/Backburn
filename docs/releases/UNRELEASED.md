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

- **Dependency updates (Dependabot):** `cross-spawn` 7.0.6 → 7.1.2 in `web/package-lock.json` (closes a critical
  advisory, GHSA-ghv9-86vm-4v8m and two more) (#63); `filelock` 4.2.1 → 4.3.0 in `uv.lock` (#64).
- **Site audit fixed (D230):** `site/package.json` overrides `ws` to 8.23.1 (wrangler's miniflare pinned 8.21.0, high
  advisory GHSA-37g9-w4hg-h9qr); the "Site packages" security check passes again.
- **Docs and screenshots after Side Brain / Big view Brain (D243):** the six viewer screenshots, the site's two
  whole-console pictures (`viewer-live.jpg`, `viewer-follow-heli.jpg`) and `site-simulator.jpg` retaken on `main`
  (they now show the **Side Brain** button); README gains the Big view Brain and guided-tour pictures; key lists and
  top-bar descriptions in README, `START_HERE.md`, `docs/how-viewer-works.md` and `site/README.md` use the new names.

## Python simulator
- **Brain trace (D241):** `train_commander.py --explain MODEL --tile T --seed S --hour H` writes what the trained
  network saw, computed and chose at every decision (activations, probabilities after the mask, saliency, evidence,
  teacher's order, V / TD error / GAE advantage) + the run's training story → `web/public/data/brain/`
  (`src/agents/_explain.py`, `tests/test_brain_trace.py`); `make_sample_episode.py --policy` takes `ppo:<path>`.

## Web viewer
- **Website version list brought up to date** (D227): it now shows `project-v3.0.1`, `python-sim-v3.0.0` and
  `web-viewer-v2.4.0` (`site/shared/content.ts`, the "Project" section).
- **Website roadmap brought up to date:** simulator frozen Nov 24, baseline model evaluated, enhanced model in
  progress, paper and slides finalized Dec 7, demo moved to Dec 8; the footer logo now links back to the top of the
  page (`site/shared/content.ts`, `site/client/src/sections/Roadmap.tsx`, `site/client/src/App.tsx`).
- **Brain mode (D241):** `B` / the **Brain** button opens a panel that explains the trained commander decision by
  decision, in step with the replay: forward pass, every unit's order and confidence, what the network saw, saliency,
  sector probabilities, evidence, the critic (V, TD error, advantage) and the training story; the selected unit's sector
  probabilities draped on the 3D terrain with an order arc per unit (`lib/brain.ts`, `BrainPanel.tsx`, `BrainOverlay.tsx`).
- **Brain mode big view and help (D242):** **Big view** / Shift + B opens Brain mode on its own browser tab (larger,
  two columns, no 3D) that stays on the same decision as the simulator tab and drives it (`BrainPage.tsx`,
  `lib/brainLink.ts`); an ⓘ explanation on every box, Explain all, a 32-term glossary and a 7-step guided tour that
  opens on the first visit (`BrainHelp.tsx`, `lib/brainHelp.ts`).
- **Side Brain and Big view Brain (D243):** the buttons are now **Side Brain** (B) and **Big view Brain** (Shift + B);
  the big view is a dashboard on the project's contour-line background (header, six key-figure cards, timeline, Views
  menu, boxes as plates); the Side Brain has an accent frame and band, and the status cards no longer run under it.
