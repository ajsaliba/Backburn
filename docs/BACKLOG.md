# Backlog: must / can / later (updated 2026-11-11)

Everything we discussed and haven't done yet. Owner A = Charbel, B = Antonios. 🔴 = assumed value.
Goal (team, Nov 10): with a Lebanese-sized fleet, **catch fires early, otherwise limit damage** (value lost, crews,
flight cost). Containment rate is a report metric, not pass/fail.

## MUST, before the freeze (~Nov 14–15)
**Water audit + water/smoulder fix (2026-11-15, `fix/water-smoulder`):**
- [x] Water audit A1–A5 (`docs/audit/simv3/AUDIT_WATER_2026-11-15.md`)
- [x] D182 helicopter re-check ✅ · D183 smoulder allowance by fuel ✅ · D185 threat map counts the wet fade ✅ · D184 wet time by litres ❌ and D186 wet-line top-up ❌ reverted (`bc4b4d8`, `ca3df84`); gate medium containment 17 % (`WATER_SMOULDER_2026-11-15.md` round 3)
- [x] bank_28 crew test passes again: nozzle hysteresis D187 (0 dither, 0 caught), gate 17 % (`WATER_SMOULDER_2026-11-15.md` round 4)
- [ ] Team: with D187 the gate's all-60 crews caught for nearest went 4 → 6 (val_bentael_01_23: 0 → 2, 100 ha less burned): look at why
- [ ] Team: put-out cells not in `value_lost` (audit A3) · re-record the demo episodes for the viewer (Part 2)
**Batch 1 finish (A), prompt of Nov 10 night:**
- [x] Integration branch `integration/batch1-2026-11-10` (docs-install → line_ahead → containment → G1…G5), one PR into main (merged as #51, 2026-11-11; D153–D156 accepted)
- [x] Walk-back dithering bug (keep the route; re-plan only when it becomes unsafe or blocked) — D154: bank_28 nearest 0 dithering min, 0 caught
- [x] Strong-wind doctrine D153: no work on foot within 5 cells 🔴 of the fire in wind ≥ 9 m/s 🔴
- [x] Step 5 road-path check (station → near the ignition), training sampler only — D155, 8 % of draws re-drawn
- [x] Crews caught < 2 per 60 val per policy — **not met** (nearest 6 · line_ahead 6 · do-nothing 0, report §18); **accepted by the team 2026-11-11 as a known limitation**, stated in the report
- [x] Diagnostics for the report: no alarm delay · 6 helicopters (as 2× bucket: 3 slots) · containment by fire size at first arrival (report §18)
- [x] Verify on integration: full suite, physics-acceptance, gate, 4 demo fires, speed (1 and 8 workers) (report §18)
- [x] Mark D148–D152 accepted

**Step 6 (A):**
(branch `feat/step6-7`, stacked on the merged integration branch)
- [x] Episode checker (header, unit paths, fire diffs, drops ↔ cell changes, ending) — D173, CI step "Sample episodes" (`check_episode.py --all --true-north`)
- [x] Live = replay test (same seed, identical frames) — `tests/test_live.py`, also for a reused server env
- [x] Demo episodes recorded true north (rotation/mirror off) — D171, ids now `…k0`; links in site / web scripts / CI updated
- [x] `obs_mode` switch full | drone (same obs shape, no behaviour change now) — D170, replaces `partial_observability`
- [x] `metrics.flame_length_max_m` in frames (v2 amendment, no version bump) — D172 (written by CHRONICLE `recorder.py`, checked by `check_episode.py`)
- [x] `hour` parameter in `POST /api/live` (viewer gap 6) — also `true_north` (default true); bad hour → 400
- [x] Viewer: show `metrics.flame_length_max_m` (V1, D176)
- [ ] Viewer (B): the site hero video was cut from the old rotated Chouf episode (re-cut with `web/scripts/site-hero-video.mjs`)

**Step 7 (A): learnability**
- [x] 30-min MaskablePPO smoke run: reward curve, entropy, value loss, PPO vs do-nothing / nearest / line_ahead — **does not learn in 30 min** (50 k decisions; ends near do-nothing); by wind < 6 / ≥ 6 and training wind distribution in report §19.2
- [x] Determinism (same seed → same file), speed — identical weights CPU + CUDA; PPO 9.5 · 28.6 decisions/s (1 · 8 workers), budget 75 not met (§19.3)
- [ ] **Team decision:** under the current reward do-nothing has the best return of the 4 policies on val, mostly because of crews caught (×5) and flight cost (§19.2). Fewer caught crews (sim) or reward weights (team) — not changed by Claude
- [ ] Training settings for a real run: smaller learning rate / `target_kl` (KL 0.04–0.2 now), longer run (2 M decisions ≈ 20 h at 28/s), env speed
- [x] Viewer: live mode in the DEV server (React StrictMode posted `/api/live` twice) — fixed in V1 (D178): one start per page, checked on the dev server and the production build
- [ ] Re-run the learnability check now that the training component exists (COMMANDER, D207): the Step 7 harness (`ppo_learnability.py`) needed the removed smoke-test code, so it was not carried into the cleanup merge (it is in commit `4bd89e9` / tag `backup/step6-7-2026-11-14`; results stay in report §19)

**Phase 5, the rest (A):**
- [ ] Escape penalty scaled to the fire (replace the flat −10)
- [ ] Average-day weather: spring / summer / fall (no winter, no extremes); medium difficulty, fixed
- [ ] Loophole / reward-hacking tests (e.g. idle units, crew sacrifice, escape timing)
- [x] Sturdier escape rule (G5, D152)

**Freeze (Both):**
- [ ] Tag `sim-v2`, regenerate baselines + demo episodes, CONTRACT/format check, record config hashes

**Viewer (B), `VIEWER_GAPS_2026-11-10.md` + `BATCH2_VIEWER.md`:**
Plan: `docs/audit/viewer/VIEWER_PLAN_2026-11-14.md` (V1–V5, replaces `BATCH2_VIEWER.md`). Reports: `docs/audit/viewer/<batch>/REPORT.md`. Data the viewer needs but the episode does not record: `docs/audit/viewer/DATA_REQUESTS.md`.
- [x] **V1 truth and layers** (`viewer/v1-truth`, D174–D178 proposed): truth view + truth check (100 % of 2.21 M cells, units within 1 cell), layers, put-out cells, hose at the recorded crew, no "0 L" for hand crews, flame length, live start hour, speed label, north arrow, tile name
- [ ] V1 follow-ups: hose is a 1-pixel line (hard to see) → V3; threat map and per-cell heat need recorded data (requests 1, 2); team answers `DATA_REQUESTS.md` (5 rows, incl. hide or show switched-off drones); spray distance 30–54 m in the sim (crew far from the cell it sprays); site copy not rebuilt
- [x] **V1.5 UI rework** (`viewer/v1.5-ui`, D179 proposed): map-first HUD on the edges, console rail + panel, charts drawer, one token file; truth check still PASS, fps 115–168 replay / 152 live. Follow-ups: accessibility review, type scale in the files not rebuilt, site copy, phones (`docs/audit/viewer/v1.5/REPORT.md` §5)
- [ ] **V2c terrain prototype** (`viewer/v2c-terrain`): step 1 ground materials ACCEPTED (D180 ✅); steps 2 + 3 trees, houses, sites DONE on Chouf and Qaraoun, waiting for Charbel's review (D181 proposed, `docs/audit/viewer/v2c/REPORT.md`); then roll out and check all tiles. Open: Qaraoun dam wall and rivers (no data, `DATA_REQUESTS.md`), High preset 33 fps, flat lake water, station model is not Lebanese, HDRI light + AO, demo episodes at 09:00
- [ ] Later (ground polish, decided 2026-11-15: not now): pebbles, roots, waving grass (green, yellow, weeds and herbs)
- [x] **V2 audit Part 2 items 1–3** (`viewer/v2c-terrain`, D188 proposed): drawing = data (GPU draw check, 0 wrong on 5 fires), drop hover, jets in the right minute onto the recorded cell, fog from the point looked at (zoom-out blur), forest +25 %, tree models to 600 / 900 m, put-out houses roofless, station clear of tanks, hydrants beside their tank (`docs/audit/viewer/v2-audit/`)
- [ ] **Charbel's notes 2026-11-15:** b, c done and d measured (D190: station faces a drivable road on a levelled pad; road ends < 20 m short joined; ash-then-trees = the simulator, grass burns out before the timber cell ignites, median 32 min on Chouf). Open: (a) fire look (later phase), (d) decide whether the timber delay is physics to keep, (e) needs a link to the frame, (f) houses the fire goes around: village cells (FM8) rarely ignite even when surrounded (Chouf 25 of 25 never), simulator physics, team decision, (g) re-measure fps after a laptop restart (Medium 49 vs 53 for the pre-Part-2 build at the same time; 65 vs 87 in the morning). Original notes: (a) fire look: discontinuity / squares at the front and edges (later phase; the draw check bounds it to ±1.5 min); (b) the Civil Defence station needs a road in front of it (its recorded point is on a road, the drawn road stops short) and some minor roads are drawn disconnected; (c) the station model stands above the ground (floats; plinth or sink it); (d) **check:** areas turn to ash and trees inside burn later (a delay): simulator (slow front into forest, smoulder rule D67/S10, D183) or viewer (tree restyle / smooth front)? measure on a recorded cell; (e) a flat bright-orange square with no trees (one cell, flaming grass?) to identify
- [x] **V3 units and motion** (`viewer/v3-motion`, D191 proposed): bucket pendulum, crews in single file + hose along the walk, hand-crew carrier, fire line strip, caught / retreat, unit card with reason + activity strip; truth + draw check PASS, Medium 35 fps (`docs/audit/viewer/v3/REPORT.md`). Open: drones off in every demo episode; polyfork models = team decision; `/review-animations` by the user
- [x] **V3b real models + helibase** (`viewer/v3-motion`, D192 proposed): Polyfork helicopter (Bell 212 size, Lebanese Air Force paint), rigged firefighters (walk by metres walked, dig / hose poses), army truck for hand crews (tailgate), helibase with 3 decks into the wind; debug tools dev-only. Open: access road not joined (DATA_REQUESTS #7), drawn heli speed spikes, `/review-animations`. Report `docs/audit/viewer/v3b/REPORT.md`
- [x] **Regression check + names** (`viewer/v3-motion`, D193 + D194 proposed): truth check on every committed episode (was 3) and in CI (`viewer-truth`); fire light weak by day (it tinted far slopes like burned ground); tile catalogue names (place, caza) in the episode list, HUD and live panel, no raw tile ids
- [x] **V4 fire look** (`viewer/v4-v5`, D195 proposed): no cell squares (B-spline + warp + AA), heat band, flames by fuel + crown flames, GPU embers, plumes, steam where water meets fire; helicopter speed spikes smoothed (trapezoid timing)
- [x] **V5 HUD pass** (`viewer/v4-v5`, D196 proposed): map-first status strip (clock + speed, wind, burned, value lost, units), typed event timeline, panel closed below 1500 px
- [x] **V5 live mode** (`viewer/v4-v5`, D197 proposed): setup view on the real window, click to ignite, wind + hour + commander, wind shift mid-run, speed sent to the simulator, computing indicator
- [x] **V6** (`viewer/v6-ui`, D198–D201 accepted): episodes never mix, live sessions robust, lossless performance + flame wall, forest HUD, one-click launchers
- [x] **V6b** (`viewer/v6b-ui`, D202 proposed): console Rail · Panel · Large (never hidden, `[` `]`), gliding nav indicator, glass-lite surfaces, one 8 px grid, spread path anchored on the isochrones + spread check
- [ ] V4 fire, smoke, water · V5 experience, demo, final visual-truth check
- [ ] Charbel reviews D141–D145

## Training (Nov 16–29)
- [ ] PPO theory session + pre-training lecture (architecture, MDP, masks, reward, defence Q&A)
- [ ] MaskablePPO (CNN 14×96×96 + MLP), ≥ 5 seeds per config, parallel runs (one recipe: commit + config hash + uv.lock)
- [ ] Abstract MDP: value iteration + tabular Q-learning
- [ ] Baselines 1–5 (6 = rolling optimisation, if time)
- [ ] Curriculum: small/early fires first, then medium
- [ ] BC warm start from line_ahead (discuss with Dr. Fouad first)
- [ ] Plan B: if PPO doesn't learn after 1–2 days, tune 🔴 values one at a time (flame bands, safety factor, hose reach,
      wet time, fleet), with a log row for each
- [ ] Held-out evaluation: Damour, Horsh Ehden (frozen test set); final tables + plots; report; rehearse the demo (Dec 3)

**Update 2026-12-05 (validation of the 72 h run, `docs/audit/TRAINING_VALIDATION_2026-12-05.md`):**
- [x] 72 h MaskablePPO run, seed 1 (sim-v3, 6.22 M decisions, 69 h), curves + val-v2 checkpoint sweep + hard v1 val with all baselines and the abstract MDP; behaviour metrics; final test run once (report §5)
- [x] Abstract MDP (value iteration + Q-learning) evaluated next to PPO (D224)
- [ ] Seed 0 (PC 1): result zip not delivered; ≥ 5 seeds not reached (2 planned, 1 delivered)
- [ ] Antonios: re-send checkpoints `full_4366240_steps.zip`, `full_4866240_steps.zip` (corrupt in transfer)
- [ ] Team: fine-tune or not (report §6: from `full_3366240`, fresh entropy + LR, weak BC-KL for the whole fine-tune, choose on 60-fire val-v2)
- [x] Fine-tune plan written (D230–D232, `docs/audit/PLAN_FINETUNE_2026-12-05.md`), phase reports in `docs/audit/fine_tuning/`
- [x] Fine-tune Phase 2: hidden-bug checks, no bug; the BC clone itself is −0.35 below nearest (`docs/audit/fine_tuning/PHASE2_2026-12-05_hidden_bug_checks.md`)
- [x] Team: Phase 3 anchor: the start model itself (revised Phase 3 brief); start = the DAgger clone only if it scores ≥ −1.2 on val-v2 (it scored −1.236, so `full_3366240`)
- [x] Better BC clone: DAgger-lite of nearest, −1.236 on val-v2, +0.20 over the run clone, still −0.15 below nearest (D236; a per-slot sector head would be an architecture decision)
- [x] Phase 4 crash safety: checkpoint ~30 min, temp-name + rename, auto-restart supervisor (plan §Update 2026-12-05), test by killing a smoke run (done in Phase 3.3, D235: killed, resumed, finished; Phase 3 report §4.2)
- [x] ~~Fine-tune Phase 3: mini-sweep V1–V3 + `ppo_lookahead` smoke~~ replaced by the revised Phase 3: lookahead on 60 fires (−1.025, ties nearest, D234), doctrine (= nearest, D233), DAgger clone (D236) (`docs/audit/fine_tuning/PHASE3_2026-12-05_lookahead_clone_finetune.md`)
- [x] ~~Fine-tune Phase 3.4 (team go): overnight sweep R1–R3 from `full_3366240`, ~350 k decisions each~~ → sweep one run at a time (D237, 2026-12-05 brief):
  - [x] R1 from the DAgger clone (`docs/audit/fine_tuning/SWEEP_R1.md`: R1 −1.202; lookahead with R1 −0.929)
  - [x] R2 from `full_3366240`, β 0.05 · lr 1e-4 · ent 0.005 (`docs/audit/fine_tuning/SWEEP_R2.md`: R2 −1.273 = its start; lookahead with R2 −1.031)
  - [x] ~~R3 from `full_3366240`, β 0.2 · lr 5e-5 · ent 0.001~~ skipped (brief 2026-12-06)
- [ ] ~~Fine-tune Phase 4 (team OK): ~12 h overnight, 60-fire val-v2 eval every 250 k, choose on val, stop before test~~ replaced by `docs/audit/fine_tuning/NEXT_STEPS.md`
- [ ] ~~Team OK on `docs/audit/fine_tuning/NEXT_STEPS.md` (final = lookahead(R1), D238 to add): then the labelled test-v2 run (§2), demo replays lookahead vs nearest vs PPO (§3), report + slides (§4)~~ replaced by the final push plan below
- [x] Final push STEP 0 + 1 (2026-12-06): plan `docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md` (D238–D240 proposed), speed profile, learner-device option (D240)
- [ ] Final push STEP 2: build PPO-LEI (lookahead play, distill, PPO, val scoring), smoke round, pre-flight check (go needed)
- [ ] Final push STEP 3: round 1 (stop for go), round 2 + extension through the gates, until Monday 2026-12-07 06:30
- [ ] Monday 08:00: final pick on val (fallback lookahead(R1), D238), ONE labelled test-v2 run, demo replays, report + slides
- [ ] Intermittent access violation in the full pytest run (2026-12-05, 1 of 2 runs, laptop): `FireGrid._spotting` `rng.random` under `test_only_crown_cells_spot_far`; passes alone 3/3 and in the next full run (`docs/audit/fine_tuning/PHASE1_2026-12-05_document_and_push.md` §3.1)
- [ ] Team (architecture): trained model in the live commander list (BEACON accepts registered names only)
- [ ] Team: the 8 validation replays (commit 90f3a74) vs the viewer-truth CI job; truth-view overlay differs on 3 bentael replays (3D/2D 100 %)
- [ ] Behaviour flags to explain in the report: 12–15 % of PPO drops > 150 m from flames, few head-side orders in strong wind, misses easy engine kills

## CAN, after the first training results (if time)
- [ ] **Reinforcement waves** from neighbouring stations (e.g. +2 trucks at 1 h, +2 at 2 h 🔴), or a "request
      reinforcements" action with a cost. Realistic for Lebanon (Civil Defence, army, volunteers); helps fires not caught
      early. Needs mid-episode masks.
- [ ] Drone-only view (POMDP) as an ablation via `obs_mode = drone` (visibility mask + last seen)
- [ ] Speed step `perf/unit-step` (shared per-minute arrival map + road-out check; same hash)
- [ ] Ablations: number of helicopters, dip distance, bucket 700 vs 4,000 L, crew size 5/8/12
- [ ] Unit-unavailable events / variable fleet; 2–3 simultaneous fires
- [ ] Side-by-side viewer (RL vs baseline, same seed); fleet picker in the viewer

## LATER / future work (after Dec 3 or report only)
- On-foot nozzle model (archive branch `fix/hose-reach`)
- Spot-fire prediction for crews; far-fast-head check; hose lay routed through the black
- Burning out / backfiring (the main real tool on big fires), dozer lines, retardant lines
- Window 256 (rejected now: ~1.8× slower and a contract change; G5 handles the edge escapes)
- Validation against ForeFire / ELMFIRE; more Lebanese tiles; satellite texture, wind particles

## For the report
- Lebanese context: "Origin" column in assumptions (Lebanese / Mediterranean / US reference / assumption)
- Crew sizes 5 (engine) and 8 (hand crew) 🔴, with sensitivity 5/8/12; NWCG per-person rates scaled to our crews
- Finding: with a Lebanese-sized fleet, success depends on early response; big fires are a multi-day, weather-ended event
  (Oct 2019). The agent's job is triage and damage limitation in the first 6 h.
- Limitations: US fire science (Rothermel, Anderson) with mapped land cover; crown fire proxy (L1); no burning out
