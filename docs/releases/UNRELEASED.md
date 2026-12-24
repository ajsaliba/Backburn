# Unreleased changes

Merged into `main` (or about to be) and not in any tagged version yet. **Every PR adds its lines here** (skill
`/docs-sync` step 5). At the next release, `/release-notes` moves them into the new notes file, and this list starts
again. Not a release: the publish workflow skips this file.

Format: one bullet per change, under the track it belongs to · `(#PR, Dnnn)` · newest at the bottom.

## Project
- **Licence changed to GNU AGPL-3.0 (D249):** `LICENSE` names Antonios Saliba as sole copyright holder, with AGPL §7
  terms that keep the author's name on every copy and forbid presenting the work as someone else's; README and
  CONTRIBUTING follow. Map data keeps its own licences.

- **README restructured for open source:** `README.md` is now a short landing page with the same sections and
  layout as the World Monitor README (badges, ways to use it, what it does, support status, quick start, tech stack,
  programmatic access, results with baselines, data, contributing, licence table, author, contributors, security,
  star history), linking to this project's own site, viewer, releases and images. The old README's full reference
  (versions, status, viewer interface, every command and directory) moved unchanged to `REPOSITORY.md`; CONTRIBUTING,
  USER_GUIDE, `docs/README.md`, CLAUDE.md and `/docs-sync` point there.
- **Repository and container images public (2026-12-08):** `ghcr.io/ajsaliba/wildfire-{sim,site,viewer}` pull without
  logging in; `REPOSITORY.md` and `docs/how-containers-work.md` no longer say a login is needed. Outside collaborators
  removed and interactions (issues, pull requests, comments) limited to collaborators until 2027-06-08.
- **Open-source engineering tooling, modelled on World Monitor (D250):** `AGENTS.md` for any AI coding agent;
  skills `review-wildfire-change` and `verify-wildfire`; `docs/solutions/` (problems solved once), a threat model
  (`docs/security/threat-model.md`), `CODEOWNERS`, issue forms (bug, feature, realism report); git hooks
  (`make hooks`) and a `Makefile` (`make verify`); new workflows Lint (unicode safety + no new Markdown blank-line
  violations), CodeQL (daily), CI health (weekly rolling issues), Contributor trust and an opt-in Claude review (label
  `claude-review`); every GitHub Action pinned to a commit SHA, concurrency and fork guards on all workflows;
  Dependabot security updates for Python and npm. The viewer truth check now has its own workflow: three parallel
  jobs (it timed out on every run before), on PRs only when the label `truth-check` is added. Overview: `docs/how-tooling-works.md`.
- **CodeQL green on a private repository (D254):** the daily scan failed on 2026-12-09/10 because code scanning is off
  while the repository is private. It now checks the visibility first: private → results kept as a SARIF artifact,
  public → uploaded to Security → Code scanning as before.
- **Public-repository fixes (D251):** the PR labeler works again (GitHub blocks `pull_request_target` in public
  repositories; it now uses `pull_request`), Contributor trust runs in two safe stages, the live server accepts only
  plain ids of existing tiles, and GitHub-side protections are on (Dependabot security updates, private vulnerability
  reporting, `Unicode safety` required on `main`, a working no-force-push / no-delete ruleset on `main`).
- **Site deploy unblocked:** the workflow-level concurrency group D250 added to `deploy-site.yml` had the same name as
  the production job's own group on pushes to `main`, so the job deadlocked, failed before starting and left the
  `production` deployment "queued". The workflow-level group is removed; each job keeps its own.
- **README star history fixed:** the chart comes from `api.star-history.com` (the `star-history.dera.page` mirror has
  no data for this repository and returned "Repo not included in the dataset yet").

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

- **Dependency updates (Dependabot):** `cross-spawn` 7.0.6 → 7.1.2 in `web/package-lock.json` (closes a critical
  advisory, GHSA-ghv9-86vm-4v8m and two more) (#63); `filelock` 4.2.1 → 4.3.0 in `uv.lock` (#64).
- **Site audit fixed (D230):** `site/package.json` overrides `ws` to 8.23.1 (wrangler's miniflare pinned 8.21.0, high
  advisory GHSA-37g9-w4hg-h9qr); the "Site packages" security check passes again.
- **Docs and screenshots after Side Brain / Big view Brain (D243):** the six viewer screenshots, the site's two
  whole-console pictures (`viewer-live.jpg`, `viewer-follow-heli.jpg`) and `site-simulator.jpg` retaken on `main`
  (they now show the **Side Brain** button); README gains the Big view Brain and guided-tour pictures; key lists and
  top-bar descriptions in README, `START_HERE.md`, `docs/how-viewer-works.md` and `site/README.md` use the new names.
- **LOOKOUT in the project's look, FLEETWATCH logic fixes (D252):** the training-fleet console now looks like the
  viewer and site (Fireline surfaces, telemetry labels, heat line, hazard band, status cards, Help on the first visit and
  `?`, three-way command toasts). Fixes: training progress no longer counts finished curriculum stages twice from the
  second stage on, and "Stage ends in" is the current stage's time (SENTRY now reads COMMANDER's run-wide counter
  correctly); an infinite `deadline_h` can no longer freeze the page; the log tab's polling no longer floods the hub's
  window and the PC's command history; the busy state is per PC; the pause timer ignores clock differences between PCs.
  Guide screenshots retaken (`docs/FLEETWATCH_GUIDE.md`, 10 screens); LOOKOUT's architecture documented in
  `docs/system/components/lookout/TECHNICAL.md`.
- **Project renamed Backburn (D255):** every live mention of "Wildfire RL" / "Wildfire Containment RL" /
  `wildfire-rl` is now Backburn: docs, website, viewer, LOOKOUT, launch scripts, the Python package (`backburn`), the
  k8s `part-of` label. The site's Worker is now `backburn-site` (`backburn-site.ajsaliba.workers.dev`). New mark: two
  flames meeting over the containment line, on the site, viewer, LOOKOUT and favicons. History records keep the old name.
- **Dependency vulnerabilities resolved (D256):** vite 8.4.4 in the viewer, site and LOOKOUT (#82, critical dev-server
  RCE fixed in 8.3.7), semver 7.8.6 in the site; pillow's CVE-2026-137940 has no fixed release yet, so `security.yml`
  ignores that one advisory id (reason in the workflow) until Pillow ships a fix.
- **Repository renamed `ajsaliba/Backburn` (D257):** links, badges, clone commands and titles use
  https://github.com/ajsaliba/Backburn; the scheduled workflows' repository guards follow, so the weekly, security,
  CodeQL and CI-health schedules keep running. History records keep the old URL (GitHub redirects it).
- **Packages named Backburn, open-source framing (D258):** container images are now `ghcr.io/ajsaliba/backburn-{sim,viewer,site}`
  (the `wildfire-*` images get no new versions), npm packages `backburn-viewer` / `backburn-project-site` /
  `backburn-lookout`, training bundle `backburn-training-…zip`, Kubernetes namespace `backburn`. Every live document and
  policy now presents Backburn as an open-source project under the GNU AGPL-3.0, with no course, semester or deadline;
  CONTRIBUTING accepts outside pull requests after an issue, and the website says open source.
- **Screenshots show Backburn (D259):** every documentation, website and LOOKOUT picture that showed the old
  Wildfire RL top bar was retaken with the Backburn name and logo (viewer, Side Brain, website, LOOKOUT).
- **Flaky SENTRY budget-clock test fixed:** `test_pause_also_pauses_the_training_budget_clock` keeps the clock
  reading its wait accepted instead of reading the file again, which could catch it half-written (failed once on `main`).

- **Search engine optimisation of the site, simulator and Lookout (D260):** the site page is prerendered at build time (full text in the HTML, content embedded, hydrated in the browser); title, description, canonical, Open Graph/Twitter and schema.org data from `content.seo`; new `robots.txt`, `sitemap.xml` and `llms.txt`; the simulator and Lookout demo get their own search tags, a crawlable intro and a font preload; hero picture as AVIF (51-334 kB instead of 494 kB); Lookout help lists are valid `<dl>` markup.
- **SEO follow-up (D261):** ARD manifest for AI agents at `/.well-known/ard.json` + `ai-catalog.json`, listing an agent
  skill (`/agent-skills/backburn/SKILL.md`: how to open recorded episodes); hero AVIFs
  re-encoded smaller (12.7–73 kB); the stylesheet is inlined and the Inter font preloaded, so the first paint waits for no
  other file.
- **Lookout demo, PageSpeed follow-up (D262):** stylesheet inlined, the help dialog's background preloaded per colour
  scheme, Stop dialog, Log tab and getting-started guide loaded on demand (less JavaScript up front).
- **Code scanning (D263):** the 4 open CodeQL alerts fixed: the Express site server is rate-limited
  (`express-rate-limit` 8.7.5, 600 requests/min per address); two screenshot scripts no longer build a regular
  expression from a command-line argument or strip `../` with a one-off replace. The page hydrates from the content in
  its own bundle instead of reading it back out of the page, and the viewer copy check matches tags in any case.
- **Google Search Console (D264):** the site's page carries the Search Console verification tag, so Google can
  confirm ownership and accept the sitemap.
- **Website content (D265):** the "Code, versions and stack" section is gone; the evaluation shows the learned
  commanders next to the rules on test-v2 and says none beats nearest flames; reward, baselines, abstract model and
  milestones match the project; the episode links compare four commanders on one fire; new portrait of Antonios;
  "Backburn" in the headline and search description.
- **Skill `/deliver-pr` (D266):** Claude commits, pushes, opens the PR, waits for the checks, fixes failures and notifies
  the PR's author after every finished change; merging still needs an explicit request.
- **Product website (D267):** the page presents Backburn in plain words. New sections Compare (one recorded fire, four
  responses, pick one and open its replay), Lookout and Questions replace Learning, Evaluation and Roadmap; Problem,
  Approach and Team keep their text. New skill `/site-seo`, `npm run seo:check` / `seo:accept` and the Stop hook
  `seo_gate.py` make sure the search tags are reviewed after every text change.

- **Website clicks and social links (D268):** buttons answer a click with a flash and a moving arrow, answers in Questions
  slide open and closed, the menu icon turns into a cross; LinkedIn buttons under the creators' names; Backburn's social
  links in the footer (only GitHub shows until the other addresses are filled in).

## Python simulator
- **Brain trace (D241):** `train_commander.py --explain MODEL --tile T --seed S --hour H` writes what the trained
  network saw, computed and chose at every decision (activations, probabilities after the mask, saliency, evidence,
  teacher's order, V / TD error / GAE advantage) + the run's training story → `web/public/data/brain/`
  (`src/agents/_explain.py`, `tests/test_brain_trace.py`); `make_sample_episode.py --policy` takes `ppo:<path>`.

## Web viewer
- **Search tags and two ARIA fixes in the site copy (D260):** `/simulator/` gets its own title, description, canonical,
  Open Graph, a crawlable intro and an Inter font preload (`sitePage`); the north arrow has `role="img"` and the Legend
  button names the legend only while it is shown (Lighthouse accessibility 85 → 96).
- **Trained commanders in live mode (D245):** the Live panel offers U1b and the lab PPO next to the rules (server-side
  name → model table in `src/server/live.py`); L1 stays replay-only. 20 demo replays added (4 val fires × do-nothing,
  nearest, lab PPO, U1b, L1; ids `<fire>_<policy>_demo1207`, appended to `runs/index.json`).
- **Two RL versions in the simulator and Brain mode (D246):** **Original PPO (72 h)** and **Fine-tuned (U1b)**. Brain mode explains the unit-centric U1b (`_explain.py` hooks on the head's own forward pass) and gets a map + version switcher with each version's result on the fire (`BrainSwitcher.tsx`); 8 brain traces next to the 4 demo fires; `--explain --label --spec --run-id`; light model load (no 1.3 GB buffer); demo replays tagged `spec` / `model` and skipped by the viewer-truth reference; `docs/FINAL_MODELS.md` (every final model, results, files, use).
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
- **Website roadmap finished** (2026-12-08): all seven milestones (W0–W1 … Demo) are marked done, the roadmap intro
  is in the past tense and the status date is 2026-12-08; the site test now allows no milestone in progress.
- **LOOKOUT demo on the website (D253):** the training-fleet console is published at `/lookout/` as an in-browser
  demo (three simulated PCs, no hub; `fleet-ui/src/lib/demo.ts`, `vite build --mode demo`, site `build:lookout`), with
  an **Open Lookout** button next to every **Launch simulator**; site CI, the deploy and the site image build it.
