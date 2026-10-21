# STATUS — where we are (read this first after a context compaction)

**Updated:** 2026-10-22 (PLAN UNTIL TRAINING, approved 2026-10-21: env frozen by Tue Oct 28, then training)
**Branch:** `fix/simv2-physics-close` (local, 4 commits, not pushed) off `main` @ `5038707`. Phase 0 (#10) and Phase 1 (#11)
are **merged into main** (Antonios, 2026-10-18; tag `python-sim-v2.0.0-alpha.1`). **Tags:** `test-set-v1`, `sim-v1`, + D65 tags.
**Plan order:** 1b ✅ → **S (prepared, not run — waits for OK)** → 2 window → 4 fleet/contract v2 → 5 calibration → (3, 4b if time)
→ 6 freeze (Oct 27–28) → 7 Unreal later. Report after each phase in `docs/audit/simv2/phaseN.md`, then stop.
**Tests:** 181 passed · 13 skipped (C++ parity, D59) · 3 xfail (L/B > 4, accepted D68) · ruff clean. Config hash `9732ab8839b3`.

## SIMV2_BRIEF / plan until training
- [x] Phase 0 `docs/audit/simv2/phase0.md` — verdict (a) correct physics (slope beats light wind). Merged #10.
- [x] D59 (✅ team): Python is the only simulator; WildfireCore frozen at sim-v1.
- [x] Phase 1 `docs/audit/simv2/phase1.md`: S2 16 directions, S9 wind walk, S10 mechanism. Merged #11; D60–D64 ✅.
- [x] Sync report `docs/audit/2026-10-21-sync-report.md` (local, uncommitted at the user's request).
- [x] **Phase 1b** `docs/audit/simv2/phase1b.md`: smoulder rule X = 120 (D67) · float32 ROS (+9 % single env) · L/B > 4
  accepted (D68) · training mix = val rates (D69) · crown spotting 600 m (D70) · docs sync. Cells burning at 6 h 577 → 217.
  Speed 2026-10-22: fire 1,044 ✅ · env 73.6 ✅ · 10 workers 282 ± 35 by benchmark.py (❌) / 324 per busy worker (✅).
- [ ] Team: decisions in phase1b.md §5 (throughput metric, timber backing side effect).
- [~] **Phase S PPO smoke test — PREPARED, NOT RUN (paused by Charbel 2026-10-22 before compaction; run later on his OK).**
  Uncommitted WIP on the branch: `scripts/ppo_smoke.py` (MaskablePPO, 10 SubprocVecEnv, MaskCheck wrapper counts masked
  actions before the env fallback, VecMonitor → TensorBoard, save/reload check, val-set eval next to baselines 1–3, GPU
  sampler, report json), `src/agents/features.py` (GridVecExtractor: 4-conv CNN 14×128×128 → 64×8×8 → 256 + vec MLP 64;
  1.43 M params with pi/vf [256] — smoke default, needs a §16 proposed row), `src/eval/run_set.py` (`evaluate(...,
  extra_policies=, label=)`). Tests still 181/13/3, ruff clean.
  Dry run only (2 workers, 5,120 decisions, --skip-eval, `experiments/20261022-0024_ppo_smoke`, commit +dirty → discard):
  0 masked actions · checkpoint same weights + same actions ✅ · 39 dec/s incl. learning with 2 workers · GPU peak torch
  1.5 GB, util mean 26 % · 73 episodes. To run for real: commit the WIP, move untracked docs aside (else "+dirty"),
  `uv run python scripts/ppo_smoke.py` (100k decisions, 10 workers, ≤ 50 min + ~5 min val eval), then write phaseS.md.
  NOTE: `uv sync --extra rl` alone REMOVES the gis extras → always `uv sync --extra rl --extra gis`.
- [ ] Then Phase 2 → 4 → 5 → 6. `sim_version` stays 1 until Phase 6.
- Traps: benchmarks need AC power (battery = 3× slower) and alternating runs; compare versions from separate worktrees
  each with its own `uv sync` venv (the main venv's editable install imports the main tree whatever sys.path says);
  `git_commit()` marks untracked docs as "+dirty" — move them aside for real experiment runs; `pytest -q` twice hides
  the summary (addopts already has -q); UE 5.8.3 installed but no Visual Studio/MSVC/SDK yet.

## Unreal Engine 5.8 simulator (2026-10-16, branch `feat/unreal-sim`, merged into main and pushed)
- [x] sim-v1 physics + units + env ported to pure C++ (`unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core`)
- [x] standalone build + self-tests (`scripts/build_ue_core.py --test`, 56 checks) · Python bridge `src/ue_bridge`
- [x] parity: `tests/test_ue_core.py` 13 pass — whole episodes identical cell by cell with spotting/aim/forecast noise off
- [x] UE project: sim actor (terrain, fire, units, Demo + Bridge modes), TCP bridge, game mode, camera, HUD, 3 demo scenarios
- [x] run helpers `scripts/run_unreal.py` (where/build/editor/game/package) + `scripts/watch_in_unreal.py`; docs everywhere
- [x] **first build in Unreal** (2026-10-17, UE 5.8 + VS 2022 17.14): compiles first try, 0 errors / 0 warnings, 14.5 min
  (only 1 parallel compile: ~0.5 GB free RAM); Demo runs and loops the 3 scenarios, ~22–25 fps, no log errors
- [x] Unreal visuals fix (branch `fix/unreal-visuals`): scene was washed to white — manual exposure (−2 EV, unbound
  post-process volume, `-WildfireExposure=`) + vertex colours stored linearly (`bSRGBConversion=false`)
- [x] Code-only realistic view (D27): trees/bushes/houses that char, flame tongues, smoke, fire light, sun from the
  simulated hour + moonlight, unit models; ~65 fps at 1600×900 (i7-13650HX / RTX 4050, 2026-10-17)
- [x] Objects built the VisibleSim way (D28): looks as data in `unreal/WildfireSim/Content/Visuals/objects.json`
  (4 tree species, maquis, 2 house types, snag/ruin, AB 212 + Bambi bucket, 4×4 engine, quadcopter, fire/wind),
  one visual class per kind in `Private/View`; `tests/test_ue_visuals.py` (7) · rebuild 2026-10-17: 0 errors / 0 warnings
- [x] Fine terrain (D29): 4 × 4 vertices per cell, round colour blending, noise-bent boundaries — 30 m "pixels" gone;
  rebuild 0 errors / 0 warnings, verified in Demo (`docs/figures/screens/unreal_terrain_fine.png`)
- [ ] README §6 remaining: Bridge check (`watch_in_unreal.py`) · `run_unreal.py package` (check engine content gets cooked)
- [ ] team: D21–D25 + Q1 (`order_changed` never reset in `src/units/base.py`) in `implementation-decisions.md`
- Full suite after the change: 148 pass + 1 skip (stable_baselines3 not installed) · contract sync OK (2026-10-17, incl. 7 catalog tests).

## REALISM_BRIEF (2026-10-16)
- [x] **Part A** report `docs/audit/2026-10-16-realism.md` (commits ff79153 code · 249abac report · 1fc6b35 runs):
  no direction/convention bug (sim-v1 valid) · strong-wind fires ≈ 3× too narrow (grid, L3) · islands = slow villages
  ringed by smouldering cells · 43 % of do-nothing val fires reach the window edge (B5 > 20 %) · decisions matter in
  ~65 % of val scenarios · REFILL/REFUEL status bug confirmed (L4, needs contract v2).
- [ ] **Part B** (B1–B6 + proposed B7 16-neighbour spread, B8 smoulder cap, B9 dip sites, REFUELING status):
  NOT STARTED — Charbel decides on Part A's numbers first. Contract v2 via `/contract-change`.
- Part C (viewer, commit 485b662):
  - [x] draw-call target dropped · true size + icons beyond ~1 km + halo + scale bar · trees/houses 1:1 (forest kept dense)
  - [x] drones hidden in panel/labels (already by 38df04a; verified in after screens) · label declutter (+N merge, never over HUD)
  - [x] assumed dip site: label + smooth shore + water shader
  - [x] V5 continuous fire (fire-time texture, flaming/smouldering/burned, flames only while flaming); V5 extras open
        (drop curtain, fading wet patch, growing firebreak strip)
  - [x] V9 FrameSource seam · V8 direction check (data + screen, `web/tests/direction.spec.ts`)
  - [ ] V4 ground (10 m WorldCover blend, seam) · V6 villages · V7 unit animation (after B4 roads) · tree LOD/impostors
  - [ ] known flake: smoke.spec "flying N,E,S,W" edge-stop check fails ~1/3 (also before Part C)
- Measured after Part C: ≈ 100 FPS High, p95 ≤ 16 ms (RTX **3050** laptop, Antonios's machine — the "before" numbers
  were Charbel's RTX 4050; re-measure there).

## Traps learned this round
- Playwright's cached Chromium (1234) ≠ the build @playwright/test 1.61.1 wants (1228): use `PW_CHANNEL=chrome`.
- `new_run_dir` fails if two runs start in the same minute with the same name (exist_ok=False) — don't silence output.
- Commit code AND report/data before the final audit runs, or commit.txt says +dirty.

## Previous round (FIX_BRIEF / VIEWER_BRIEF)

## Commits this round (oldest → newest)
cd05b99 briefs · 7421578 Playwright MCP · 3679312 work log · e60d3e0 hook warns w/o uv · 2b53f8d drei 9.122 ·
7b276c5 **Phase 2 physics** · e0565b3 **CUDA torch** · 309c2d4 **Phase 3 env** · 70672c2 log ·
1cbf82e **Phases 4–5 maps + frozen sets** (tag test-set-v1) · ffd0eb2 **eval harness** · (this file)

## Checklist (REVIEW_ROUND2.md order of work — scope: environment + scripts only, NO learning this round)
- [x] Phases 0–5 + eval harness (see commits above)
- [x] R1 speed-ups committed (c11b2fa, bit-identical)
- [x] R2 D1 wet delays (a079195) + crew escape fixes D15/D16 (670b96e) + training start hours 75 % day (06bad28)
- [x] R3 Courant 1.0 / 4 sub-steps adopted (724c2b3) — identical errors, measured
- [~] R4 Numba HELD BACK: fixed benchmark meets all budgets in NumPy (6347677): fire 1,052 · env 87.7 · 10 workers 372.8
      → revisit only if the PPO throughput check < 300 dec/s (CLAUDE.md: Numba only if a benchmark proves it's needed)
- [x] physics-reviewer on D1 + crews: COMMIT; follow-ups applied (3324f7a: embers only from flaming cells)
- [x] R5 truncation + NaN tests (65a3db8)
- [x] R6 crown text, accepted rows, L2, coverage levels (56a445e) — fuel-model → coverage-level table still unverified
- [x] R7 Phase 6: ROS stats (bfc2198) · val baselines + sensitivity (87ee994) · PPO throughput 98.2 dec/s incl. learning,
      927 MiB GPU (6598e15, BLAS fix) · sim-v1 tagged (d1b2f72) · viewer samples (5737de1)
- [x] Phase 7 (FIX_BRIEF) measured + presets (4bf17a0) — superseded by docs/audit/VIEWER_BRIEF.md
- VIEWER_BRIEF (replaces FIX_BRIEF 7–8):
  - [x] V1 "crash" = North-up sign bug (f5a169a) · camera areas + context-loss note + browser tests (67beb28)
  - [x] V2 RTX: tests/report use Chromium --force_high_performance_gpu; GPU name in ?perf=1; BEFORE screens + RTX
        numbers (fe9a504): High 152 FPS / 208 calls / 5.4 M tris (FPS target met, calls not)
  - [~] V7 drones hidden · V8 compass mirror fix + wind dial turns + km/h (38df04a) — rest of V7/V8 open
  - [ ] V5 continuous fire (NEXT; frames every sim-minute → arrival field from frames, no format change)
  - [ ] V4 ground (10 m WorldCover blend, detail textures, seam, outer DEM to 15 km) · V6 villages
  - [ ] V3 draw calls ≤ 150 + tree LOD/impostors (+ full-detail trees near camera), BVH hover, heap over 3 replays
  - [ ] V7 unit animation · V8 direction check (W wind → fire east; slope → upslope) · V9 FrameSource
  - [ ] AFTER screens (node web/scripts/viewer-report.mjs after) + report
- [ ] FIX_BRIEF Phase 9 docs sync · Phase 10 baselines 4–5 only
- [ ] Environment completion report docs/audit/2026-10-15-round2.md → STOP and wait
- [x] Pushed 2026-10-15: origin/work + tags test-set-v1, sim-v1 (main untouched)
Open for the team: per-fuel smoulder cap (D17) · proposed rows D15/D16, Courant 1.0, embers · ~old D2–D14 list

## Key measured numbers (2026-10-14, i7-13650HX / RTX 4050)
- Planar spread vs Rothermel: head & back within ±1 % (before: 4.2× head, 4–5× back at no wind); no-wind area 0.900 πR².
- Crown FM10 very dry 10 m/s = 27.7 m/min (≈ 8× sheltered surface run; 3.34× FM10 at 0.4·U20).
- D4 effect on nearest-flames (20 seeds, train tiles): value lost +19 %, burned +51 %, fires out 12→6/20.
- Old audit numbers (before fixes): fire 1,276–1,323 steps/s, env 68.4 dec/s, 10 workers 329 dec/s — must be re-measured.

## Open questions for the team (also in PROJECT.md §16 as 🟡 proposed)
1. Crown rule: keep literal Rothermel 1991 (≈ 8× surface) or `ros_factor` ≈ 1.5 (3–4× surface)?
2. WET cells now stop a fire for good (drops much stronger) — keep 30 min wet duration?
3. Per-direction progress, burn-out rule, fuel-from-landcover, heli turnout 5–10 min, Ehden centre + cedar box,
   bank polygon, scenario-set details — accept / reject each.

## Traps learned (don't repeat)
- `uv` is NOT on Claude Code's PATH this session (installed after start): use `.venv/Scripts/python.exe`, run ruff by hand
  (`-m ruff format` AND `-m ruff check`). Restart Claude Code to fix PATH and load the Playwright MCP.
- PostgreSQL sets PROJ_LIB/GDAL_DATA globally → handled in `build_tile.use_bundled_proj_data()`.
- Python `write_text` on Windows writes CRLF → always pass `newline="\n"`.
- The guard hook denies any Bash line with a write command (`rm/cp/mv/sed -i/>`) next to `configs/test_set.yaml` or
  `val_set.yaml`, even inside a commit message → write commit messages to a file and use `git commit -F`.
- Brief rule: ask before > 5 min runs or > 1 GB downloads; one commit per item where files allow it.
- Never write code containing "
" through sed or a bash heredoc → the escape becomes a real newline (happened twice).
- Chromium throttles an occluded window to 1 FPS: Playwright FPS is indicative only; counts (calls, triangles) are reliable.
- Run parallel workers with src/parallel.single_threaded_workers() (OpenBLAS commit memory on Windows).
- Browser tests: `cd web && npx playwright test` (production build, RTX flag, ~1 min). Report: `node scripts/viewer-report.mjs <label>`
  with `npm run preview -- --port 4173` running.
- The server does not pick the GPU — the browser does (Windows Graphics + NVIDIA panel for Chrome; check ?perf=1 overlay).
