# FIX BRIEF (round 2): Wildfire Containment RL, for Claude Code

**Date:** 2026-10-14 · **From:** Charbel (reviewed with the claude.ai chat) · **Follows:** `docs/audit/2026-10-14-audit.md`

## Goal
Apply every fix from the audit, freeze the test set and the simulator, make the viewer fast and smooth,
then report back. This round **you are the builder**. The audit's "no `src/` edits" rule no longer applies.
Work through the phases in order, because each one depends on the one before.

## Ground rules
1. **One branch only: `work`.** Rename the audit branch (`git branch -m chore/audit-2026-10-14 work`) and push it
   (`git push -u origin work`). Never commit to `main`, and don't create other branches. The team merges or
   cherry-picks `work` into `main` at milestones.
2. **One commit per item** (e.g. `fix(fire): deterministic spread accumulator`), so items can be cherry-picked.
   Before every push, run `git pull --rebase` (Antonios uses the same branch). Push at the end of each phase.
3. **The decisions below are already made by the team.** Log each one in `PROJECT.md` §16 as `✅ team 2026-10-14`
   (not `proposed`). Anything *new* you decide while coding gets a `proposed` row (hard rule 7).
4. **Docs:** make small, targeted line edits only (the list is in Phase 9). Don't rewrite or restructure `PROJECT.md` or `CLAUDE.md`.
5. **Ask first** before: anything that runs longer than 5 min, downloads over 1 GB, installing MCP servers, `npm audit fix --force`,
   or any contract change (shapes, channels, slots, modes, reward terms, episode format). None should be needed.
6. Every number you report needs a date, the machine, and the command. Write "not verified" when you couldn't check it.
7. Run tests through `test-runner`, and ask `physics-reviewer` to review Phase 2 before you commit it.
8. If a phase gets stuck for more than about 30 min, write down what's blocking it, skip to the next phase, and report it at the end.

## Team decisions (2026-10-14, round 2)
| # | Decision |
|---|---|
| Q1 | **Spread Fix A:** a deterministic arrival-time accumulator plus seeded per-cell ROS noise (Phase 2) |
| Q2 | **Reward code** changes to the single-divisor §5.6 form; config: `V_norm` 1000 · `C_crew` 5000 · `c_fly` 1 · `B_out` 500 |
| Q3 | **CUDA PyTorch** through `[tool.uv.sources]` plus a re-lock (approved). README: one command, `uv sync --extra gis --extra rl` |
| Q4 | **Test set** in `configs/test_set.yaml` and **validation set** in `configs/val_set.yaml`, with explicit scenarios, frozen today (Phase 5) |
| Q5 | Slope cap `tan θ ≤ 1.0`, ROS cap **120 m/min** (🔴), and **adaptive sub-steps** (Courant ≤ 0.5) |
| Q6 | Keep the crew line rates. One "crew" = one engine + ~15–20 people (Civil Defense plus volunteers, 🔴, sensitivity ÷4 later). **D4:** extinguishing uses effective water (Phase 3). FIREBREAK breach = Could |
| Q7 | **D10:** no still-burning count in the training reward at truncation. Report it in the eval metrics (`burning_at_cutoff_ha`, `value_at_risk_at_cutoff`) |
| Q8 | Commit `AUDIT_BRIEF.md` and this file to `docs/audit/` |
| + | Drones `enabled: false` in v1 (masked; behaviour comes in W5) · villages use **FM8** (low spread) instead of FM9 · accept D3 (amended by Q5), D5, D7, D8, D9 (add a `VEC_DIM = vec_size(6)` constant, not a contract change), D11–D14 · **D2 accepted:** a cell must burn at least as long as the front takes to cross it, or the CA front stalls |
| + | **Crown-fire proxy is pulled into this round** so the frozen simulator includes it |
| + | **Units start from bases, no patrol** (Phase 3) |
| + | **The training maps come from all of Lebanon**: a tile bank with geographic hold-out (Phase 4) |

---

## Phase 0: Branch and tools
- Rename and push the branch (rule 1). Commit `AUDIT_BRIEF.md` + `FIX_BRIEF.md` into `docs/audit/` (Q8).
- **Ask Charbel first**, then install two official, browser-testing MCP servers at project scope (commit `.mcp.json`).
  Pin the exact versions (`npm view <pkg> version`):
  - `claude mcp add --scope project playwright -- cmd /c npx @playwright/mcp@<version>` (Microsoft)
  - `claude mcp add --scope project chrome-devtools -- cmd /c npx chrome-devtools-mcp@<version> --isolated` (Google; `--isolated` = temporary
    browser profile, so it never touches Charbel's own Chrome profile. If the flag doesn't exist in that version, report it and use a separate profile)
- Install nothing else (no community skill packs).

## Phase 1: Setup
- **CUDA torch (Q3).** Follow uv's official "Using uv with PyTorch" guide: add a `pytorch-cu1xx` index (`explicit = true`) and
  `[tool.uv.sources] torch = { index = ... }`. Pick the CUDA tag that pytorch.org lists for the locked torch version and that
  driver 617.14 supports. Re-lock, then run `uv sync --extra gis --extra rl`.
  Verify: `torch.__version__` ends in `+cu…`, `torch.cuda.is_available()` is `True`, the device name is the RTX 4050, **and rasterio still imports**.
- README: one sync command, the correct test count, and the GPU check command.
- `post_edit.py`: if `uv` isn't on PATH, print a one-line warning instead of skipping silently.
- `npm audit`: list the advisories, separating production from dev-only. Fix production ones with non-breaking updates only.

## Phase 2: Fire engine (sim-v1 physics)
**2a. Spread Fix A** (`src/fire/spread.py`, the code around `:156-174`)
- Every unburned cell keeps `progress ∈ [0, 1)`. On each sub-step:
  `progress += max over burning neighbours k of (ROS_k→cell · dt_sub / d_k)` (d = 30 m or 42.4 m). The cell ignites when progress ≥ 1.
  Use **max, not sum**. Progress persists across steps. WET cells don't accumulate, and their progress resets to 0 when they are wetted.
  FIREBREAK and NONFUEL never accumulate.
- **Per-cell ROS noise:** a multiplicative lognormal factor per cell per episode, σ = 0.15 (🔴, in `fire.yaml`), seeded from the episode
  rng. Without it fronts become perfect octagons and episodes look alike.
- Keep spotting stochastic, as it is now.
- **D2:** keep residence = flaming + crossing time. Re-check the 60-min cap: with persistent progress, slow fronts (FM8 village,
  FM10 with no wind) must still advance (test below).
- The threat map uses the same arrival logic, so its predictions now match the CA. Re-check it.

**2b. Caps and sub-steps (Q5)** (`fire.yaml` + `ros_field.py`)
- `max_tan_slope: 1.0`, `max_ros_m_min: 120` (🔴), applied **after** the crown multiplier.
- Adaptive sub-steps: `n = clamp(ceil(max_active_ROS · 1 min / (0.5 · 30 m)), 1, 8)`. "Active" means cells within 2 cells of a burning cell.
  This replaces the fixed 6.

**2c. Crown-fire proxy (accepted, pulled forward)**
- Plug-in points: `ros_field.directional_ros` (after `r_head`) and `spread._spotting`.
- Rule: cell is conifer-eligible (forest or cedar cells, 🔴) **and** the current moisture class is very dry **and** the 10-m wind ≥ 7 m/s →
  `r_head = max(r_head, 3.34 × R_FM10(same moisture, midflame = 0.4 × 10-m wind))`. Spotting probability ×2 from crown cells.
  All thresholds go in `fire.yaml` (🔴). Add a debug flag to the per-cell output so the viewer can tint crown cells later.

**2d. New tests** (add to `PROJECT.md` §15; noise off unless stated):
- Planar front: head **and** backing speed within ±15 % of Rothermel for FM1, FM4 (or our shrub model), FM10 × wind 0 / 4 / 8 m/s.
- No-wind circle: burned area after T within ±20 % of π(R·T)².
- With noise on: mean head speed within ±10 % of noise-off.
- Slow fronts don't stall: FM8 village and FM10 at no wind keep advancing for 60 min.
- Crown: a crown run on a conifer cell is 3–4× faster than the surface run on that cell.
- Caps: no cell exceeds 120 m/min, and the sub-step count is ≤ 8 under the most extreme sampled scenario.
- Also add the missing tests the audit listed: threat map on a 1-D strip (arrival time = d/ROS), north-up orientation, wind shift
  enabled, `n_fires = 2`.
- Re-run the audit's 6-case planar table and put a before/after table in the report.

## Phase 3: Environment and units
- **Reward (Q2):** `reward.py` → `r = −(value + C_crew·caught + c_fly·heli_min − B_out·fire_out) / V_norm`. Set `reward.yaml` to the Q2
  numbers. Update `test_reward_value_term_adds_up_to_value_lost`, the docstring, `mock_env.py:70` and `docs/how-env-works.md`.
- **D10 (Q7):** `count_burning_at_truncation: false` for training. Put the two cutoff metrics in `info` and in the eval output.
- **Drones:** `units.yaml:58` `enabled: false`. Slots stay in obs/action (contract) but are masked to the single no-op option, and the
  drone channel stays 0. Test: every drone sub-action has exactly one valid option.
- **Villages:** `tiles.yaml:16` FM9 → **FM8**. Re-check the village burn-time cap against 2a.
- **D4 (effective water, Q6):** each BURNING cell keeps `water_applied`. It is extinguished when
  `water_applied ≥ extinguish_L[fuel]` (🔴: grass 350, shrub 700, forest 700, village 700 *effective* litres).
  Delivery efficiency: helicopter 0.5 (drift and canopy loss), crew hose 1.0. So one 700 L drop puts out a grass cell, and forest needs
  two drops. A crew uses about 700 L per forest cell. Keep wetting UNBURNED cells as before. Measure how much weaker nearest-flames
  becomes and report it.
- **Bases, no patrol** (answers "where do units start?"). First **report what the code does now** (D11/D12, dispatch delay
  §5.7). Then make it this, everything in config with 🔴:
  - **Helicopters** start at the helibase, off-map, distance sampled 8–25 km in a random direction (replaces the fixed 12 km).
  - **Crews** start at a **Civil Defense station** = the nearest village cluster ≥ 6 cells in the 256² tile (else off-map, 5 km away).
    Turnout delay 5–10 min, then a routed drive (`pathing.py`).
  - **Alarm delay** 10–20 min from ignition before anyone is dispatched. Make sure this isn't counted twice with the old "dispatch delay".
  - No patrols, no pre-positioning. Write the helibase/station positions into the episode header (inside `config`, no format change)
    so the viewer can show them.
- Low priority, if time allows: move the magic numbers listed in audit §7 into configs.

## Phase 4: Maps from all of Lebanon (stops the agent overfitting one region)
- Extend the existing tile pipeline (`build_tile.py`, the same DEM + WorldCover sources) to all of Lebanon. Raw rasters go in `data/raw/`
  (gitignored). Ask first if the download is > 1 GB.
- **Tile bank:** slide a 256² (7.7 km) tile over Lebanon with a 4 km stride. Keep a tile if the central 128² window is ≥ 35 % burnable,
  has at least one valued asset (village or farm), and is ≤ 30 % water. Take up to ~60 tiles. Commit
  `configs/tile_bank.yaml` (ids, bboxes, criteria, seed) and the script; `.npz` files are gitignored and rebuilt deterministically by the script.
- **Geographic hold-out** (regions, not just tiles; exclude bank tiles within **3 km** of them):
  - **Test:** Damour–Mechref (the existing Damour tile, Oct 2019 fires) + **Horsh Ehden** (build a new tile near ≈ 34.30 N, 35.99 E;
    verify the forest share and adjust the centre if needed). Coastal pine + northern high-altitude mixed forest = two different climates.
  - **Validation:** the Bentael region (move it out of training).
  - **Training:** Chouf, Akkar, and all bank tiles.
  - Extend `test_test_tiles_are_never_used_for_training` to cover regions plus the buffer.
- **FIRMS ignition weighting (w1-04):** only if Charbel provides a free NASA FIRMS `MAP_KEY` (env var `FIRMS_MAP_KEY`). Otherwise keep the current
  weighting and say so in the report.
- Keep `synthetic.py` procedural maps for unit tests and curriculum only. Never use them for evaluation.
- Lakes: draw only the water that WorldCover actually has (reservoirs such as Qaraoun or Chabrouh, the sea on coastal tiles). No invented lakes.

## Phase 5: Freeze the test set and validation set (Q4)
- `scripts/make_scenario_set.py --set test|val --seed 20261014` writes **explicit** scenarios, so later sampler changes can't silently
  change the test set. One entry per scenario:
  `id, tile, window_center, ignitions [[row, col, t_min]], start_hour, wind {speed, dir_deg}, wind_shift (null or {t_min, speed, dir_deg}),
  moisture, fleet {heli: 2, crew: 2, drone: 2 (masked in v1)}, helibase {dist_km, bearing_deg}, station, alarm_delay_min, variation: none, sim_seed`.
- **Test set:** 60 scenarios (2 regions × 30): 40 with one fire + 20 with two fires (the W4 Must; frozen now so we never touch the file later), and 10 with a
  wind shift. Start hours cover day, dusk and night. About 50 % of ignitions lie within 1 km of a village or farm (§5.7).
- **Validation set:** 40 scenarios on Bentael, plus 20 held-out seeds on training tiles. Use these for tuning and early stopping.
  **Nobody tunes on the test set.**
- `guard.py`: protect `configs/test_set.yaml` and `configs/val_set.yaml` (block edits) and remove the old `data/test_set/` path. Update the hook message.
- Commit and tag `test-set-v1`. This doesn't depend on the physics, so do it as soon as Phase 4's regions exist, even if Phase 2 is still open.

## Phase 6: Measure, then freeze the simulator
After Phases 2–5 pass:
- Benchmarks: fire-only steps/s, full-env decisions/s, aggregate with 10 workers. Budgets: ≥ 1,000 / ≥ 50 / ≥ 300.
- ROS statistics over 300 training scenarios: max, p90, % of cells at the cap, % of steps using 8 sub-steps.
- Baselines 1–3 on the **validation set**: return, value lost, ha burned, fires out, as mean ± 95 % CI. This replaces the old "−79". Use the real numbers.
- **GPU PPO smoke (≤ 3 min, ask first):** `MaskablePPO` `MultiInputPolicy` with 10 `SubprocVecEnv` on CUDA. Report decisions/s
  **including learning**, and GPU memory. This tells us whether the W3 training plan fits.
- Add `configs/sim.yaml` (`sim_version: 1`). Every episode header's `config` and every experiment folder records `sim_version` + a config hash.
  Commit and tag **`sim-v1`**. From now on any physics or config change = new `sim_version` + baselines re-run + a §16 row.
- Regenerate the viewer sample runs: ≥ 4 tiles (incl. one validation tile, **no test tiles**) × {do-nothing, nearest} and update `runs/index.json`.

## Phase 7: Viewer performance (Charbel sees 1–2 FPS; must be fixed before anything visual)
**7a. Measure before changing anything.** Use the **production build** (`npm run build && npm run preview`; dev mode is slower).
- Which GPU does Chrome use? Check `chrome://gpu` (renderer string). On this Dell G16, Chrome may be running on the Intel iGPU. If so, tell Charbel
  to set Windows Settings › System › Display › Graphics › Chrome → **High performance**, and confirm hardware acceleration is on.
- Record: FPS, CPU and GPU frame time, `renderer.info` (draw calls, triangles, geometries, textures), React commits/s
  (Profiler), JS heap over 3 replays, and the canvas size × DPR.
- **Bisect** with URL flags you add: `?trees=0&bloom=0&shadows=0&labels=0&world=0&flames=0&dpr=1`. Report the FPS for each flag
  so we know the real culprit instead of guessing.

**7b. Likely fixes** (apply what the measurements point to):
- Quality presets Low / Medium / High, auto-picked with drei `PerformanceMonitor`, plus a manual switch in Display. Cap DPR at `[1, 1.5]`.
- Trees: split the instanced meshes into **spatial chunks** (e.g. 8×8), because one giant InstancedMesh never gets frustum-culled. Tree budget
  inside the window: High 50k / Medium 25k / Low 10k. Outside the window, no 3D trees beyond ~1.5 km; the ground texture shows the canopy.
  ≤ 300 triangles per tree. Build matrices once; burned trees change through an instance colour attribute, never a rebuild.
- Flames and smoke: one pooled InstancedMesh (cap ~2,000), updated only when the sim frame changes (10 Hz). Flicker comes from a time uniform in the shader.
- Labels: no `occlude` on drei `<Html>` (it raycasts the whole scene every frame). At most ~8 DOM labels.
- Bloom only on High (half resolution). Shadows: one sun, 2048 map, frustum fitted to the window, trees cast only on High,
  `shadowMap.autoUpdate = false` and refresh only when the sun moves.
- React: sim data reaches the 3D scene through refs or a store with transient subscriptions (zustand). **0 React commits per second inside
  `<Canvas>` during playback**; HUD panels update at ≤ 4 Hz. Use `frameloop="demand"` when paused.
- Dispose geometries and textures when switching episodes.

**7c. Targets** (production build, 2560×1600 laptop screen):
- RTX 4050, High: **≥ 60 FPS**, p95 frame time ≤ 20 ms.
- Intel iGPU, Low: **≥ 30 FPS**.
- ≤ 150 draw calls.
- Heap stable within ±10 % over 3 replays.
- Report a before/after table.

## Phase 8: Viewer feel ("smooth it, don't rebuild it")
The open world already exists. Polish it:
- **Seam between the real window and the outskirts:** blend height and colour over a 300–600 m band so there is no step, cliff or colour jump. Use the real
  256² tile data first; use procedural terrain only beyond it. **No visible mirrored or repeated copies**: Charbel's top-down screenshot shows an X-shaped
  symmetric pattern. Procedural terrain = domain-warped noise with Lebanon-like structure (ridges running NNE–SSW, height rising eastward,
  sea to the west on coastal tiles). The outskirts are view-only, with no simulation and lower detail.
- **Clear play-area boundary:** a thin glowing line draped on the terrain at the 3.84 km window edge, the outside slightly desaturated with sparser trees,
  and an optional sector-grid toggle (P2).
- **Fog relative to the camera *target*,** not the camera itself: `near = dist(camera, target) + 1.5 km`, `far = near + 8 km`. The sky colour matches the fog.
  This fixes the washed-out top-down view (screenshot 2) and still hides the horizon edge.
- **Camera:** OrbitControls or drei `CameraControls` with damping; min distance 150 m, max ~12 km; max polar angle 85°; never below
  terrain + 30 m; target clamped to the window + 2 km. Presets: Overview / Top-down / Follow unit / Free, with smooth fly-to.
  Keys: arrows/WASD to pan, R to reset, F to follow, 1–3 for presets. List the controls in Help.
- **Labels:** merge units in the same spot into one label (`heli 1+2 · DROP S28`), add leader lines, hide labels when zoomed far out and show them on
  hover, never overlap HUD panels. Fix the overlapping "engines · drone battery swap" and "Staging" text.
- Tooltip: round numbers (`value 0.30000001192092896` → `0.3`). Hide disabled drones (v1).
- Show the Civil Defense station(s) and an arrow at the window edge pointing toward the helibase (Phase 3).
- **Lebanese look** (cheap versions only; keep the Phase 7 budgets):
  - Stone/brutia pine (umbrella crown) below ~1,000 m.
  - Oak/maquis as dark rounded shrubs.
  - Cedar (flat layered tiers) and juniper in cedar cells at high altitude.
  - Olive groves in rows on farm cells; dry yellow-brown grass in fire season.
  - Pale limestone on steep slopes (slope-based colour blend in the terrain shader; true triplanar = Could).
  - Villages: mostly flat-roofed beige/white concrete houses with a few red-tile roofs.
- **Consistent scale:** trees ≈ real size (×1.0–1.2, not ×1.7), so houses (10–15 m) and trees read correctly. Units keep their minimum on-screen size.
  Show the relief exaggeration on the HUD.
- **Smooth transitions:** cell state changes fade over ~0.5 s instead of popping (shader uniform). Units already interpolate.
- Episode selector: list the new sample runs from Phase 6.

**8b. Terrain, texture and tree density (keep within the Phase 7 budgets):**
- **DEM:** Copernicus 30 m is the best free DEM for Lebanon, so improve how it's drawn, not the source. Use smooth (bicubic/Catmull-Rom) interpolation,
  normals computed from the smoothed surface, and keep the ±2.5 m micro-relief noise only close to the camera. Outskirts: the real DEM at coarser
  resolution (e.g. 90 m) out to ~15 km, procedural only beyond that. Report the vertex counts.
- **Ground texture:** the 1024² ground texture (≈ 3.75 m per pixel) is blurry up close. Add a tiling **detail texture** (grass, soil, rock, mixed
  by land cover and slope) that fades in near the camera, plus a slope-based rock blend. Full triplanar texturing = Could, only if FPS allows.
  Sea and reservoirs get a simple water material.
- **Tree density from data, not a fixed count:** trees per cell = canopy % × the max per cell for that species (🔴, e.g. pine ≈ 10–15 per 30 m cell
  at 100 % canopy, maquis shrubs denser, grass none). Positions: seeded jitter with a minimum spacing (no overlaps, no grid pattern). Near the camera
  draw real counts at real size; far away, fewer trees with the canopy colour carried by the ground texture, so dense forest still *looks* dense.
  Report trees per cell and the total count for each preset.
- Villages: house count from built-up density (1–3 per cell), real footprints (10–15 m), roads/paths between them = not now.

**8c. Controls check:** add a Playwright test (`web/tests/smoke.spec.ts`, `npm run test:e2e`) that:
- loads a run;
- plays, pauses, scrubs, and changes speed;
- toggles each Display layer;
- follows a unit and switches camera presets;
- fails on any console error;
- saves screenshots of 3 presets to `docs/audit/screens/`.

## Phase 9: Docs sync (small line edits only)
- `PROJECT.md`:
  - §5.2 villages FM8.
  - §5.3 spread rule (accumulator + noise + caps + adaptive sub-steps), crown proxy implemented.
  - §5.4 crew definition, effective-water rule, bases/no patrol, drones off.
  - §5.6 replace "do-nothing ≈ −79" with the Phase 6 numbers.
  - §5.7 tile bank + regions + delays.
  - §7 test/val sets.
  - §11.4 → "one shared branch `work`, one commit per item, merge to `main` at milestones".
  - §15 new tests + checkboxes + new benchmark numbers.
  - §16 rows (team decisions above + your `proposed` ones).
  - §18 ticks.
- `CLAUDE.md`:
  - Setup line.
  - Test/val set path + freeze date.
  - Hard rule: "work only on `work`, never `main`".
  - Every-session step 3 ("feature branch" → `work`).
  - `sim_version` rule.
- Rename the `/feature-branch` skill to `/work-branch` and rewrite it for the rule above.
- Fix every stale reference in audit §7 (fuel_models.py, FM10 = 11, experiments.py, test_recorder.py, 80 decisions/s, "freeze end of W2",
  W1 dates in `session_context.py`, "A*" → Dijkstra, old reward text).
- `docs/knowledge/assumptions.md`: add every new 🔴 number from this round.
- `implementation-decisions.md`: mark D2–D14 with the team outcome.
- **Do not modify the tracker artifact.** Print a log entry instead.

## Phase 10: Rule baselines 4–5 (scripts only, no learning)
> **Scope rule (Charbel, 2026-10-15):** this brief finishes the **environment and the scripts only**. Do **not** start any learning
> algorithm: no abstract MDP, value iteration, Q-learning or PPO training. Those get their own brief later. The Phase 6 GPU PPO smoke test
> is an environment and throughput check only; nothing learned from it is kept or reported as a result.

- **Baselines 4–5** (`src/baselines/rules.py`, same `policy(obs, mask, fleet, rng)` interface):
  - **4. Head-fire first:** helicopters DROP on the head sector (fastest burning cell); crews LINE on the head's flanks.
  - **5. Protect assets first:** rank assets by value / threat-time; helicopters DROP between the fire and the top asset; crews LINE in front of it.
- Run baselines 1–5 on the **validation set** with the existing harness and add them to the report table.
- **Deferred to a later brief (do not start):** abstract sector MDP + value iteration, tabular Q-learning, PPO training, baseline 6.

## Report back, then STOP
Write `docs/audit/2026-10-15-round2.md` (≤ 300 lines) as the **environment completion report**, and commit it (Charbel pushes).
After printing the items below, **stop and wait** for the team. Don't start any learning work. Print in the chat:
1. **Summary:** what is done or not done, per phase, as a checklist.
2. **Before/after tables:**
   - planar spread speeds;
   - ROS stats;
   - benchmarks + the GPU PPO smoke;
   - baselines 1–3 (and 4–5 if done) on the validation set;
   - viewer FPS/draw calls per quality preset;
   - the 7a bisect table.
3. **Unit scripts status:** helicopter / crew / drone, done or partial and what's missing, with test names.
4. **Tracker update:** `task id → status`, plus one draft log entry (`date · role · type · what · why/result · task ids`).
5. **§16 rows** you added (team vs `proposed`), and every new 🔴 assumption.
6. **What you need from Charbel or Antonios:**
   - Chrome GPU setting;
   - FIRMS key;
   - GitHub branch protection on `main` (web UI, since `gh` is missing);
   - approvals you were waiting on;
   - anything you skipped and why.
7. Commits list and tags (`test-set-v1`, `sim-v1`).
