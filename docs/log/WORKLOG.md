# Work log (chronological, newest last)

One entry per work batch: what was done, why, result, and the commit(s). Survives Claude context compaction and
feeds the report's "method" and "challenges" sections. The shared tracker gets a copy-paste entry at the end of
each session (Claude Code does not edit the tracker).

Format: `YYYY-MM-DD HH:MM · who · type (Work/Decision/Roadblock/Fix/Learned) · what — why/result (commit)`

---

- 2026-10-14 · Charbel + Claude · Work · Cloned repo, read all docs — baseline understanding.
- 2026-10-14 · Charbel + Claude · Work · Audit round 1 (verification only) — `docs/audit/2026-10-14-audit.md`
  (commits 5700994, 7363fee). Top finding: CA front speed 4× Rothermel at no wind.
- 2026-10-14 · Charbel + Claude · Work · Fix round 2 started from `docs/audit/FIX_BRIEF.md`. Branch renamed
  `chore/audit-2026-10-14` → `work`; briefs committed (cd05b99).
- 2026-10-14 · Claude · Roadblock · `git push -u origin work` blocked by Claude Code's permission classifier
  (outward action not approved in-session). Work stays local; Charbel pushes or allows `git push`.
- 2026-10-14 · Charbel · Decision · MCP: Playwright only (no chrome-devtools-mcp). GPU PPO smoke (≤ 3 min) approved.
- 2026-10-14 · Claude · Work · Phase 0: branch `work`, briefs committed (cd05b99), Playwright MCP 0.0.83 pinned in
  `.mcp.json` (7421578).
- 2026-10-14 · Claude · Work · Phase 1: CUDA torch 2.14.1+cu130 via uv index, verified on RTX 4050 (e0565b3); README
  one-command sync; post_edit hook warns when uv missing (e60d3e0); drei 9.122.0 → 0 production npm advisories (2b53f8d).
- 2026-10-14 · Claude · Learned · `uv sync --extra rl` alone uninstalled rasterio (each sync is exact) — use one sync
  with all extras. Also: Claude Code started before uv existed, so the post-edit hook can't see uv; ruff run by hand.
- 2026-10-14 · Claude · Fix · Phase 2 sim-v1 physics (7b276c5): deterministic accumulator, per-direction fronts, lead,
  noise σ 0.15, caps (tan ≤ 1, 120 m/min), adaptive sub-steps ≤ 8, crown proxy (U20), dynamic burn-out. Head/back speed
  now within ±1 % of Rothermel (was 4.2× / 4–5×). physics-reviewer: FIX FIRST (residence kept cells burning ~6 h) → fixed → COMMIT.
- 2026-10-14 · Claude · Learned · A shared progress value per cell over-predicts off-axis spread (+29 % area); one value
  per incoming direction = exact minimum-travel-time (area 0.900 πR², octagon theory 0.9003).
- 2026-10-14 · Claude · Roadblock · Brief contradiction: crown rule (3.34 × FM10 at 0.4·U20) gives ≈ 8× our sheltered
  surface run, not "3–4×". Kept the literature rule; §16 proposed row; team to confirm.
- 2026-10-14 · Claude · Work · Phase 3 (309c2d4): single-divisor reward, D10 cutoff metrics, D4 effective water
  (nearest-flames value lost +19 %, burned +51 %, fires out 12→6/20), drones masked, villages FM8, fuel from land cover at
  load, bases (helibase 8–25 km, Civil Defense station, alarm 10–20 + turnout 5–10). 81 tests pass.
- 2026-10-14 · Claude · Fix · build_tile read only one DEM/WorldCover source tile → Horsh Ehden (crosses lon 36°) got
  38 % fake sea; now mosaics all source tiles. PostGIS PROJ_LIB broke rasterio → bundled PROJ data.
- 2026-10-14 · Claude · Work · Phases 4–5 (1cbf82e, tag test-set-v1): 60-tile Lebanon bank (5.4 min build), Ehden test
  tile (58 % forest, cedar box), Bentael → val, regional 3 km hold-out test, frozen test_set.yaml (60) + val_set.yaml (60),
  guard/settings protect them. Eval harness + experiment folders (ffd0eb2). 100 tests pass.
- 2026-10-14 · Claude · Learned · My first guard regex spanned newlines and blocked my own commit; narrowed + 13 tests.
- 2026-10-14 · Charbel · Decision · Pause before compaction; resume at Phase 6 (see docs/log/STATUS.md).
- 2026-10-15 · Claude · Roadblock · Phase 6 benchmark: sim-v1 is slow — fire-only 170 steps/s (budget 1,000), env 26
  dec/s (budget 50). Cause: ~5 Courant sub-steps per minute × 8 directional layers (accuracy cost of Phase 2).
- 2026-10-15 · Claude · Work · Three speed-ups, proven bit-identical (recorded 4 fire + 4 env runs before; np.array_equal
  after; side-by-side sub-step check over 400 min): front-ring + batched 8-direction spread, routing graph built once
  (blocked edges = ∞), threat-graph structure cached. Now 355 steps/s, ~32 dec/s. 100 tests pass. NOT committed yet.
- 2026-10-15 · Claude · Learned · `NEIGHBOR_DIST_CELLS` is float64 → `rate` is float64; the old code compared the
  float32-stored progress. A speed-up must round the same way or ignition times drift by ~1e-6 min.
- 2026-10-15 · Charbel · Decision (pending) · Numba for the spread sub-step (recommended) vs relax Courant vs accept.
- 2026-10-15 · Claude · Work · Progress report for external review: `docs/audit/2026-10-15-progress-report.md`.
- 2026-10-15 · Charbel · Decision · REVIEW_ROUND2.md: wet delays (D1), keep crown (D2), water + sensitivity (D3), accept
  proposed rows (D4), Numba approved with conditions (D5). Scope: environment + scripts only, no learning this round.
- 2026-10-15 · Claude · Work · Speed-ups committed (c11b2fa). D1 wet rule + 3 tests (a079195): nearest-flames value
  +1.5 %, fires out 3/20 both, spot fires unchanged. Not comparable to the Phase-3 "+19 %" (old tiles).
- 2026-10-15 · Claude · Fix · Crews retreated onto burning cells / were cornered at the window edge: 4 caught in 20
  episodes → 0 (670b96e, D15/D16 proposed). Nearest-flames return −10.09 → −8.97 (do-nothing −9.26).
- 2026-10-15 · Claude · Learned · 5/20 episodes with zero flight = night starts (uniform 0–24 h start, grounded
  18–06). Correct per spec; ~half of scenarios start at night → question for the team.
- 2026-10-15 · Charbel · Decision · Training start hours 75 % in 08:00–18:00 (🔴); test/val sets stay frozen (06bad28).
- 2026-10-15 · Claude · Work · Courant 1.0 trial (review claim 3): identical planar/octagon/slow-front errors (worst
  0.70 %), real terrain identical with spotting off → adopted 1.0 / 4 sub-steps (724c2b3, 🟡).
- 2026-10-15 · Claude · Fix · Physics review of D1 + crews: COMMIT. Follow-ups applied (3324f7a): embers only from
  flaming cells (spot fires 18.8 → 10.5 /episode, area −0.5 %), wet keeps a cell alive only if reachable. Open for
  the team: per-fuel smoulder cap (conflicts with D1's 360 min cap and grass → forest spread).
- 2026-10-15 · Claude · Work · Fixed benchmark on the 60 frozen val scenarios: fire 1,052 steps/s · env 87.7 dec/s ·
  10 workers 372.8 dec/s (i7-13650HX) — all budgets met in NumPy → Numba held back (CLAUDE.md: only if a benchmark
  proves it's needed); revisit if the PPO throughput check drops below 300.
- 2026-10-15 · Claude · Learned · The val set's 20 Chouf/Akkar scenarios are on TRAINING tiles (intentional, §16);
  report val results split held-out (Bentael) vs training-tile.
- 2026-10-15 · Claude · Work · ROS stats, 300 training scenarios (bfc2198): max 120 (cap; audit 316), cell p90 29 m/min,
  0.41 % cells capped (worst scenario 30 %), 27 % of steps use the max 4 sub-steps, crown in 28 %.
- 2026-10-15 · Claude · Work · Val baselines 1–3 (pre-tag run): nearest − do-nothing paired value −1,369 [−2,160, −749],
  better in 97 % of scenarios; random ≈ do-nothing. Harness now writes per-split/per-tile summaries + paired.csv (1ed013f).
- 2026-10-15 · Claude · Roadblock → Fix · PPO throughput check died with ArrayMemoryError: NumPy+SciPy OpenBLAS commit
  1,269 MiB per process (20 threads) vs 48 MiB single-threaded; 10 workers hit the Windows commit limit.
  `src/parallel.single_threaded_workers()` → runs; aggregate env 372.8 → 415.5 dec/s.
- 2026-10-15 · Claude · Learned · PPO with the default MultiInputPolicy (29.4 M params, grid flattened): 98.2 dec/s
  INCLUDING learning, 927 MiB GPU → learning, not the env, is the bottleneck (2 M decisions ≈ 5.7 h). Rollout buffer
  = 0.92 MB per obs (1.17 GB at n_steps 128 × 10; 18.8 GB at SB3's default 2048). For the training brief: CNN
  extractor, small n_steps, compact obs storage. Nothing learned was kept (scope rule).
- 2026-10-15 · Claude · Work · sim-v1 tagged (d1b2f72, config_hash 018aa74ef341). Val baselines + sensitivity on a clean
  tree (87ee994): nearest − do-nothing value −1,369 [−2,114, −750]; wet 15/45 ≈ same; water 1,050/1,400 L halves the
  benefit (−661 [−1,276, −217]) → the water amount is the sensitive assumption. Viewer samples regenerated (5737de1).
- 2026-10-15 · Claude · Fix · eval harness: --config overrides, safe/unique run labels, experiments' own folders no longer
  mark runs "+dirty". Trap: sed/heredoc turned "\n" into a real newline twice → use the Edit tool for code with escapes.
- 2026-10-15 · Claude · Work · Phase 7a measured (prod build, Playwright Chromium = Intel UHD iGPU, 1339×951 @1):
  24.2 M triangles/frame, ~22 M trees drawn twice (camera + shadow pass); shadows off → half the triangles, 2× FPS;
  DPR/bloom/labels/flames ≈ no effect. Trap: Chromium throttles an occluded window to 1 FPS → only counts are reliable,
  FPS indicative; React Profiler is dev-only.
- 2026-10-15 · Claude · Work · Phase 7b (4bf17a0): ≤ 264 tris/tree, presets Low/Medium/High (budget 10k/25k/50k thinned
  evenly, tree shadows High only, DPR caps, bloom High only), auto via PerformanceMonitor, shadow map 2048, Scene memo +
  HUD 4 Hz (Scene renders 0/s). iGPU: Low 2.1 M tris ≈ 30 FPS (was 24.2 M ≈ 10). RTX/Chrome numbers need Charbel.
- 2026-10-15 · Charbel · Decision · VIEWER_BRIEF.md replaces FIX_BRIEF Phases 7–8: V1 crash · V2 RTX + GPU string ·
  V3 perf without losing quality (LOD/impostors, ≤ 150 calls) · V4 smooth Lebanese ground + no seam · V5 continuous fire ·
  V6 villages · V7 unit animation · V8 HUD + direction check · V9 FrameSource. Then FIX_BRIEF 9–10, report, STOP.
- 2026-10-15 · Claude · Learned · Brief review traps: Playwright's Chromium is a separate exe (Chrome's GPU setting doesn't
  apply) → launch with --force_high_performance_gpu + no occlusion throttling; V5 depends on frame cadence (check first);
  V4 outer terrain needs new data exports; V3 LOD must restore full-detail trees near the camera.
- 2026-10-15 · Claude · Fix · V1 "crash" = North-up sign bug (f5a169a): rotate +θ about +Y gives azimuth − θ, code
  turned by −azimuth·k → turned away from north, then shook around ±180° forever (compass −50 → −107 → ±180).
  Charbel's hint (jitter after North up) found it; a 2-min north flight on the RTX showed no crash/errors at all.
- 2026-10-15 · Claude · Work · V1/V2: camera areas (window + 2 km or near a site; stop at edge, ease back from far),
  context-loss overlay, powerPreference high-performance, GPU name in ?perf=1; @playwright/test 1.61.1 with RTX flag
  (Chromium: Intel without --force_high_performance_gpu, RTX with it); web/tests/smoke.spec.ts — load/play, North-up
  from 3 angles (never turns away, arrives < 1°, stays), 4-direction flight (stops at an edge, no errors/context loss,
  geometries bounded). 3/3 pass ×3 runs (one earlier North-up failure not reproduced).
- 2026-10-15 · Claude · Learned · My first clamp eased only → lost against a held key (≈ 3 km overshoot); and "nearest
  allowed point" would slide the camera to a far helibase → now "stay in your area".
- 2026-10-15 · Claude · Work · V2 RTX baseline (fe9a504): web/scripts/viewer-report.mjs → docs/audit/screens/before-*.jpg
  + before-perf.json. RTX, native 2008×1427: High 152 FPS p95 10.5 ms 208 calls 5.4 M tris; Medium 141/180; Low 192/62.
  FPS target met ~2.5×; draw calls (≤ 150) not. Low/fire "1 FPS" was a one-off glitch (re-measured 240 = refresh cap).
- 2026-10-15 · Claude · Fix · Compass needle was MIRRORED (+azimuth instead of −azimuth); wind dial now turns with the
  camera; km/h first; drones hidden via header.config.drones_enabled (38df04a). Verified needle vs projected north 0–4°.
- 2026-10-15 · Charbel · Decision · Pause for compaction. Next: V5 continuous fire (frames are every sim-minute →
  arrival times from frames, no format change) → V4 ground/seam → V6 villages → V3 draw calls/LOD → V7 units → V8
  direction check → V9 FrameSource → after-screens → report → FIX_BRIEF 9–10 → STOP.
- 2026-10-15 · Charbel · Decision · Approved the push: branch `work` + tags `test-set-v1`, `sim-v1` pushed to origin (main untouched).
- 2026-10-16 · Charbel · Decision · REALISM_BRIEF: Part A measures only; Part B (sim-v2, contract v2) after his OK; Part C continues.
- 2026-10-16 · Claude · Work · A1 direction (ff79153, 249abac): synthetic wind from W → lean 89.9° in the recorded data,
  90.4° on screen; slope rising NE → 44.7° / 56.9°. Val set: 96 % (1 h) / 95 % (3 h) within ±60°; all 4 outliers are
  light-wind wind-vs-slope ties or a ridge crest. No sign/convention bug → sim-v1 valid. Sampler rot/flip test (8 cases).
- 2026-10-16 · Claude · Learned · Strong-wind fires are ≈ 3× too narrow on the 8-neighbour grid (180 m vs 535 m wide
  after 60 min, FM4 10 m/s): lateral growth ≤ R(45°)·sin 45°. Proposed B7 (16 neighbours / FBP L/B).
- 2026-10-16 · Claude · Work · A2 bank_28 s7 T+2:30: 22 % of the perimeter is smouldering (D2 rule), 6.6 % unburned
  villages (FM8). A3: do-nothing 0 % out, 43 % reach the window edge (B5 triggered); nearest 42 % out; first crew work
  29 min, first drop 30 min (only 30/60: night starts). Decisions change the outcome in ~65 %.
- 2026-10-16 · Claude · Roadblock → Fix · "Refilling at the helibase" = refuelling reported as REFILLING (L4). Needs a new
  UnitStatus → contract v2; proposed with B1, not changed.
- 2026-10-16 · Claude · Work · Part C (485b662): true size + icons, scale bar, label declutter, assumed dip site + water
  shader, V5 continuous fire from the 1-min frames (no format change), V9 FrameSource. ≈ 100 FPS High on an RTX 3050.
- 2026-10-16 · Claude · Learned · My first direction pixel test counted the HUD (orange chart line) and failed the small
  slope fire; restricting to a disc around the ignition fixed it. The flight test's edge-stop check is flaky (2/3 fail
  on the commit BEFORE Part C too).
- 2026-10-16 · Claude · Roadblock · Unreal Engine 5.8 / Visual Studio not installed on this laptop and the >40 GB download
  is impossible on this network → C++ core built and tested with MinGW g++ 16.2 (MSYS2) + CMake instead; UE-side code
  written against the 5.8 API docs, first UE build still to do (unreal/README.md §6).
- 2026-10-16 · Claude · Work · Unreal Engine simulator on `feat/unreal-sim` (cae2bb4, 61340c2, 8ea5cd5): C++ port of sim-v1,
  bridge protocol, `UnrealWildfireEnv`, UE plugin + game module, demo scenarios. Parity: 0 differing cells in 15 whole
  episodes (random draws off); C++ 130–384 decisions/s vs Python 37–80 (i5-13420H).
- 2026-10-16 · Claude · Learned · Exact parity needs NumPy's dtype rules reproduced (float32 storage, float64 maths,
  NEP 50 keeps `python float + float32 array` in float32) — with them, not even the ROS-threshold crossings differ.
- 2026-10-16 · Claude · Decision (proposed) · Q1: `Unit.set_order` never resets `order_changed` (crews re-plan LINE,
  drones restart scans every decision). Copied as-is for parity; team to decide.
- 2026-10-16 · Claude · Work · Docs: run guide `unreal/README.md`, `scripts/run_unreal.py` + `watch_in_unreal.py`, README,
  how-*.md mirror notes, nested CLAUDE.md, skills, agents, PROJECT.md §10.
- 2026-10-18 · Charbel · Decision · SIMV2_BRIEF adopted (S1–S12 ✅); Phase 0 only for now, no code change; added skills
  /parity-port, /physics-acceptance, /sim-release.
- 2026-10-18 · Claude · Work · SIMV2 Phase 0 (`docs/audit/simv2/phase0.md`): chouf_01 do_nothing s3 leans 13–18° (NNE) vs
  downwind 333.5° and upslope 29°; φw 2.50 / φs 4.82 (7×7) → Rothermel sum 11°. Head N 210 m @60 min, NE 806 m @180;
  back 30 / 85 m; 16-sector gaps 7 → 1 → 0. Recorded = Python re-run = C++ core: 0 differing cells. 8 tile runs: lean
  within ~7° of the expected direction at 30–60 min. Verdict (a) correct physics. i7-13650HX.
- 2026-10-18 · Claude · Roadblock → Fix · No CMake/VS/UE on this laptop: built `wf_core_server`/`wf_core_tests` with MSYS2
  g++ 15.1 (CMake flags, -Werror clean); self-tests 56/56; parity 13/13 via a scratch pytest plugin (the fixture
  otherwise skips). `unreal/Wildfire` cannot run without UE 5.8 (> 1 GB download → ask).
- 2026-10-18 · Charbel + Antonios · Decision · D59 ✅: Python is the only simulator; Unreal/C++ demo + visualization only;
  WildfireCore frozen at sim-v1 (no ports).
- 2026-10-18 · Claude · Work · D59 applied: §16 row + implementation-decisions D59; SIMV2_BRIEF (rule 1, S1, Phases 1/4/4b/7);
  skills (parity-port legacy; feature-branch, session-ritual, sim-release, physics-acceptance, env-dev, sanity-check,
  fire-physics, contract-change), agents (physics-reviewer, contract-guardian), CLAUDE.md + nested CLAUDE.md, ARCHITECTURE,
  USER_GUIDE, README, how-*.md, unreal/README; `tests/test_ue_core.py` skipped; ci.yml = C++ compile check only. Moved
  ARCHITECTURE/JOURNAL/USER_GUIDE/REPORT_NOTES/README to docs/ (links checked: 0 new broken). JOURNAL Phase 0 + D59 entries,
  REPORT_NOTES validation row + Q&A "Why did the fire go right of the wind arrow?".
- 2026-10-18 · Claude · Work · SIM-V2 Phase 1 (`f181edc` diag script, `77ef749` physics): S2 16 directions + via rule, S9 wind walk,
  S10 per-fuel cap mechanism (values 360). Every ray ≥ 0.95 of its ellipse rate (was 0.59); L/B FM1 5 m/s 1.21 → 1.02, 10 m/s
  2.85 → 1.71; edge reach 43 → 48 %; fire 1,032 → 1,080 steps/s, env 78.7 → 54–61, 10 workers 394 → 213 (< 300). i7-13650HX.
- 2026-10-18 · Claude · Fix · Caught by tests/review: fire box margin 1 halved knight-bearing heads; grass cap 90/180 blocked
  grass→forest spread (backing/downhill); thinner-band rule broke the 16-gon. All fixed or reverted; see `docs/audit/simv2/phase1.md`.
- 2026-10-18 · Claude · Learned · NumPy speed: flat indices into contiguous arrays and active-pair compaction ≈ 2× on the spread
  step; threat weights per direction on 2-D slices 4× faster; proven behaviour-neutral (8-dir mode = sim-v1 bit for bit).
- 2026-10-21 · Claude · Work · Sync + verification report `docs/audit/2026-10-21-sync-report.md` (local): #10/#11 merged
  by Antonios, main 166/14/3, UE 5.8.3 installed without Visual Studio, 21 merged branches safe to delete, docs drift list.
- 2026-10-21 · Charbel · Decision · PLAN UNTIL TRAINING approved: env frozen Oct 28; order 1b → S → 2 → 4 → 5 → (3, 4b) → 6 → 7.
- 2026-10-21 · Claude · Roadblock → Fix · Benchmarks on battery: 386 steps/s, 11.7 dec/s (3× slow). Laptop plugged in; rerun.
- 2026-10-21 · Charbel · Decision · Smoulder rule X = 120 (of 60/120/240 measured), D67.
- 2026-10-21 · Claude · Work · `479f95f` target-fuel smoulder rule: val do-nothing cells burning at end 577 → 214, burned ha
  −4 %, villages still burn at 11 m/s. Side effect: timber backing against ≥ 2 m/s wind and calm village creep abandoned (tested).
- 2026-10-21 · Claude · Fix · Smoulder rule v1 measured "from now" let staggered fronts chain a source 340 min past flaming;
  caught by the new test, rule now counts from the flaming time.
- 2026-10-22 · Claude · Work · `88c7a30` float32 ellipse in directional_ros: 7.9 → 5.4 ms per ROS rebuild; env 67.6 → 73.6
  dec/s; 10 workers 266.5 ± 17 → 281.9 ± 35 (< 300). Diag before/after identical except one rounding digit. i7-13650HX, AC.
- 2026-10-22 · Claude · Learned · benchmark.py divides by the SLOWEST worker (6 scenarios each, 194–432 decisions): idle
  workers count. Per busy worker (as SubprocVecEnv training) the same run is 324 dec/s.
- 2026-10-22 · Claude · Fix · First alternating benchmark contaminated (working-tree edits; then the editable install imported
  the main tree from a worktree). One worktree + one uv venv per version, import path printed.
- 2026-10-22 · Claude · Work · `5027538` steps 4–6: L/B > 4 accepted (D68); training mix = val rates (second fire 0.32, shift
  0.18, 1/3 day starts; own generator so no other draw moves) (D69); crown spotting 2–20 cells (D70). Edge reach 48 → 50 %.
- 2026-10-22 · Claude · Work · Docs sync (sync report §9 + STATUS/WORKLOG/JOURNAL/REPORT_NOTES); `docs/audit/simv2/phase1b.md`.
- 2026-10-22 · Claude · Work · Phase S prepared (uncommitted WIP: scripts/ppo_smoke.py, src/agents/features.py, run_set extra_policies); 2-worker dry run OK (0 masked actions, checkpoint reload identical). Paused by Charbel before compaction; full smoke run later.
- 2026-10-22 · Claude · Work · `7928d3e` Phase S code: `scripts/ppo_smoke.py`, `src/agents/features.py` (GridVecExtractor, 1.43 M
  params), `run_set.evaluate(extra_policies=, label=)`; D71 proposed.
- 2026-10-22 · Claude · Work · PPO smoke run `experiments/20261022-0945_ppo_smoke` (102,400 decisions, 10 workers, RTX 4050): 0 masked
  actions, checkpoint reload identical, val eval PPO = do-nothing (−22 [−96, +37] value lost). 73.5 dec/s incl. learning (2 M ≈ 7.6 h).
- 2026-10-22 · Claude · Learned · Timing breakdown per 2,560 decisions: env via SubprocVecEnv ~17 s (153 dec/s alone, vs 279/342
  in the pool benchmark), policy forward ~11 s (42 % of rollout), update ~9 s. Neither benchmark number predicts training.
- 2026-10-22 · Claude · Work · `4f136ad` 2026-10-21 sync report + images committed as the verification record.
- 2026-10-22 · Charbel · Decision · Throughput (a)+(b), no Numba; timber backing abandonment accepted (L5).
- 2026-10-22 · Claude · Work · `benchmark.py` prints slowest-worker and busy-worker numbers (same day: 278.8 / 341.7);
  `scripts/figure_phase1b.py` (X from config) regenerated phase1b_final_* with hash 9732ab8839b3 (numbers unchanged);
  L5 in §8.1/D67/REPORT_NOTES; `docs/audit/simv2/phaseS.md`; docs pass (stale speed numbers in README, ARCHITECTURE,
  how-env-works, how-eval-works fixed).
- 2026-10-22 · Charbel · Decision · Phase S accepted; speed tuning moves into Phase 2, no Numba yet; D71 stays proposed; §15
  300 target measured with the PPO smoke test. Phase 2 on `feat/simv2-phase2`.
- 2026-10-22 · Claude · Work · Window sweep (`scripts/diag_window.py`, val, W 128/160/192/256): edge reach do-nothing
  53/42/40/35 %, nearest 42/40/33/32 % — no window ≤ 256 meets ≤ 20 %. Val tiles rebuilt at 384².
- 2026-10-22 · Claude · Fix · Tile builder built Bentael flat at 0 m after a failed DEM download ("no data = sea"); now raises.
- 2026-10-22 · Charbel · Decision · Window + obs size become config (128→64, 192→96), pick by training speed (192 only if
  ≥ 100 dec/s). Escape rule: burning border cell → terminated + C_escape, escape rate main metric, contract v2.
- 2026-10-22 · Claude · Work · `f657455` contract v2 (window, 2×2 pooling, sectors W/8, escape, v1 mirrors frozen);
  `51b413d` speed switches + compact obs; `9f1c6a9` profile_env; `477848a` border margin + figures + runs;
  benchmark --window. Tests 202 (186/13/3).
- 2026-10-22 · Claude · Work · Speed runs W 192 (one change at a time, ~20k decisions): base 59.8, compact 50.5, 1/2/4 threads
  45.6/62.6/71.5, 12/14 workers 74.5/75.5, n_steps 512 69.3, n_steps 1024 out of memory; repeats drift −15–25 %; combo
  float32 out of memory, combo compact 73.4. Interleaved: **128/64 138.3/134.2, 192/96 73.8/76.0 dec/s**.
- 2026-10-22 · Claude · Learned · Env per decision 14.2 ms (128) / 24.5 ms (192); training is env-bound. Numba on fire +
  crews est. 128 → 165–186, 192 → 89–99 dec/s; the threat map (SciPy) is the biggest part at 192.
- 2026-10-22 · Claude · Work · Baselines with escape (val): W 128 escape 53/52/47 %, W 192 40/40/33 %; benchmark W 128
  1,017 / 69.0 / 264.9 / 379.5, W 192 1,052 / 41.8 / 143.8 / 195.1; 100k smoke 128/64: 130.7 dec/s, PPO = do-nothing.
- 2026-10-22 · Claude · Work · Docs pass + `docs/audit/simv2/phase2.md`.
- 2026-10-22 · Charbel · Decision · Phase 2 §5: aim 192/96, final pick after a Numba speed step (≥ 100 dec/s, else 128/64); Numba approved for that step only; D77 yes; web contract v1; D73 OK until Phase 6; C_escape until Phase 5; freeze Oct 29. Remaining Phase 2 tasks listed in STATUS (acceptance script, brief update, docs audit, push).
- 2026-10-22 · Claude · Work · `scripts/acceptance.py` + `docs/audit/simv2/ACCEPTANCE.md` (team targets). Run 1 W 192
  (`experiments/20261022-1627_acceptance_W192`, commit `f564896`): 9 PASS / 5 FAIL (direction 0.947, L/B 1.28, train/val
  escape 63/40 %, 1 env 31.5, PPO 83.5). 0 masked, identical reload, 186 passed / 13 skipped / 3 xfail.
- 2026-10-22 · Claude · Fix · "Every direction ≥ 0.95" was a rounded 0.947 since Phase 1 → docs corrected, §16 row.
- 2026-10-22 · Claude · Work · SIMV2_BRIEF revised (Numba + window pick step, Phase 4 Python/one owner, Phase 5 escape band +
  labels + C_escape calibration, freeze Oct 29); docs audit; §16 team rows ✅ (D72 mirrors, D73, D74 C_escape, D75 aim, D77).
- 2026-10-24 · Claude · Work · Verification of origin: Antonios merged #18/#19 (merge commits) + #20–#27; no Phase 4 / baselines
  4–5 / MDP anywhere; acceptance W 128 on main 9 PASS / 5 FAIL (`experiments/20261024-1905_acceptance_W128`).
- 2026-10-24 · Charbel · Decision · Window 192; budget at 192 PPO ≥ 75 / 1 env ≥ 30; D78 accepted; 0.947 + L/B 1.28 accepted
  exceptions; D79–D85 accepted; freeze Oct 31 – Nov 1; Phases 3/4b only if time.
- 2026-10-24 · Claude · Work · `feat/simv2-speed`: optional Numba (fire front, truck route; D86) identical on 5 long val fires;
  route tie rule (D87); threat map on the pooled grid (D88); window 192 default (D89); acceptance budgets/exceptions.
  PPO 74.6 → 92.3 dec/s (3 alternating runs each), 1 env 41.2 → 53.1 (Numba) / 59.9 (final). Acceptance run 3:
  11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL (train vs val escape). 197 passed / 13 skipped / 4 xfail.
- 2026-10-24 · Claude · Roadblock · 256² test + bank tiles cannot hold a 192 window well (54/60 test fires do not replay;
  training fires start in the central 65 × 65 cells) → 384² rebuild before the freeze, team to schedule.
- 2026-10-24 · Claude · Fix · benchmark.py `--threat-pool` was missing from its CLI (first 9 one-env runs failed, rerun);
  fire-only now warms up the compiled kernels before timing.
- 2026-10-25 · Charbel · Decision · D86–D88 accepted; push `feat/simv2-speed` approved; tag `python-sim-v2.0.0-alpha.2` on
  `146bb02` approved (pushing the tag needs a separate OK); rebuild bank + test tiles at 384² now (`feat/simv2-tiles384`).
- 2026-10-25 · Claude · Work · §16 D86–D88 → ✅ team; annotated tag `python-sim-v2.0.0-alpha.2` created locally on `146bb02`
  (`LATEST` stays alpha.1 until the tag is pushed); pushed `feat/simv2-speed`.
- 2026-10-25 · Claude · Work · `feat/simv2-tiles384`: bank + test tiles at 384², central 256² read on its own grid
  (D90) → 62/62 identical to the old tiles (`check_tile_centres.py`); hold-out sizes (D91: 4 × 336², bank_22 256²);
  same 60 centres; all 60 test fires fit W 192. Acceptance run 4: 11 PASS · 2 ACC. EXC. · 1 FAIL (train 67 / val 40 %).
- 2026-10-25 · Claude · Roadblock · Per-tile HTTP reads ~50 MB per tile (~3 GB for the bank) → stopped after 7 tiles,
  asked; Charbel approved downloading the 6 whole source files once (233 MB); local builds identical to HTTP builds.
- 2026-10-25 · Claude · Learned · A plain 384² build changes the old centre (GDAL row interpolation); the train/val
  escape gap is the validation tile mix (Bentael 28 %, Chouf/Akkar 65 %, training 67 %), not the start positions.
- 2026-10-27 · Antonios · Work · `feat/viewer-roads` merged into main (`3389bbd`, local merge, no PR): OSM roads in the
  web viewer (D93, `src/mapprep/roads.py`, `data/roads/`), detailed world around the window (D94), roadside water points
  (D95), realistic water (D96), viewer on the website at `/simulator/` (D97); tag `web-viewer-v1.1.0`. All visual; viewer
  still contract v1. Also merged `feat/simv2-tiles384` (`235741e`, renumbered his undici decision to D92).
- 2026-10-29 · Claude · Work · Verification of main (no code): pytest 274/13/3, acceptance = run 4, 1 env 55.6 dec/s;
  viewer refuses current v2 / W 192 episodes (browser check); unit audit on 3 val fires (no teleporting; walking/escape
  cross impassable cells; refuel shows REFILLING; Chouf dips at a synthetic point 11.4 km away).
- 2026-10-29 · Claude · Fix · Road caches `data/roads/*.json` are in the old 256² frame (origin 1,920 m E / S of the 384²
  tile corner); `fetch_tile_roads` never checks the frame → new recordings would misplace roads. Fix planned in 4b.
- 2026-10-29 · Charbel · Decision · Demo viewer = web viewer, Unreal frozen (D98); fleet max 3·4·3·3 (D99); Phase 4 sim
  is ours, viewer Antonios; freeze Nov 6; merges only through PRs; tag alpha.2 pushed.
- 2026-10-29 · Claude · Work · `feat/simv2-phase4`: PHASE4_GUIDE + MAPS_SPEED_BRIEF committed (fleet 3·4·3·3, web
  viewer), docs drift fixed (ARCHITECTURE T2, SIMV2_BRIEF S1/Phase 7, CLAUDE.md, README, recorder docstring), Phase 4
  design `docs/audit/simv2/phase4_design.md` (D100, proposed).
- 2026-10-29 · Charbel · Decision · D100 accepted as a whole; 🔴 numbers → sensitivity list; drones = visible scouts
  until 4b; bucket 700 L (1,100 L ablation); cut order drones → heli intercept → WAITING → hose lay; push approved.
- 2026-10-30 · Claude · Work · Phase 4b (D101, proposed): road caches with a frame check (CRS + origin + coverage,
  exact translation, gz), `TileMap.road_class`, `RoadGraph`, nearest real helibase, real dip sites (sea via OSM
  coastline, Qaraoun, Chabrouh, window water ≥ 3×3), roadside water points; 18 tests; per-tile table.
- 2026-10-30 · Claude · Roadblock · Overpass: dead servers cost 180 s each try (now probed first); 1–9 min per tile,
  a DNS outage mid-run → only the 6 tiles needed were fetched; 59 bank caches need an OK (1–3 h).
- 2026-10-30 · Claude · Learned · Real bases/dips are far (median 34 / 18 km): nearest-flames saves a quarter of
  what it did (paired value −125 vs −529); acceptance "nearest beats do-nothing" 77 → 62 % (FAIL).
- 2026-10-30 · Charbel + Claude · Decision · Team: D101 accepted; extra dip sites only with a source each; bank road
  caches approved in the background; then 4c → 4d.
- 2026-10-30 · Claude · Work · 9 extra dip sites from OSM (named still water in Lebanon passing the 3 × 3 bucket rule),
  each with its OSM link — all 18 far tiles closer, 11 now ≤ 30 km, median 17.7 → 11.8 km (8f087fa, run 20261030-0723).
- 2026-10-30 · Claude · Work · Road fetch retries failed tiles and resumes (ac481de); 59 bank caches downloading (~3 min/tile).
- 2026-10-30 · Claude · Work · Phase 4c (D102 proposed): 4 unit types, 13 slots 3·4·3·3, masks, fleet per episode
  (`src/env/fleet.py`, sampler, `--fleet`), hand crew script; main test over all 320 fleets + absent slots never act;
  316 tests (300 passed).
- 2026-10-30 · Claude · Fix · With the fleet sampler on, the number of turnout draws moved the scenario's later draws
  (hour, alarm): sampled fleet and its turnouts now use their own seeded streams.
- 2026-10-30 · Claude · Work · Bank road caches done: 59 bank tiles fetched, 0 failures → 65/65 tiles have OSM roads (10.9 MB gz, gitignored).
- 2026-10-30 · Charbel + Antonios · Decision · D102 accepted; no unnamed water bodies; D103 fixed fleet 3 heli · 4 engines
  (crew on foot) · 3 drones; D104 escape = terminated + penalty + sturdier rule; D105 Phase 5 weather/difficulty/loophole
  tests; D106 interception a must, drones follow the fire front, 4e–4h minimum, freeze Nov 1–2 (max Nov 6); D107 data in git.
- 2026-10-30 · Claude · Work · Delivery: 60 bank tiles + 59 road caches committed (all 65 tiles now in git, 53.4 MB, largest
  file 0.67 MB); START_HERE.md (root) + VIEWER_V2_GUIDE.md checked against the code and committed; attributions in README +
  USER_GUIDE; docs synced; 4d drafts committed as WIP; feat/simv2-phase4 pushed.
- 2026-10-30 · Claude (Antonios, B) · Work · Viewer maps: old sim-v1 demo data deleted, demo set re-recorded with sim-v2 (window 192,
  384² tiles, real roads, helibases, dip sites, water points, named in the viewer); viewer reads v2 episodes and any window size;
  export no longer cuts dip sites / water points; direction + smoke browser tests fixed for window 192 (D108 proposed).
- 2026-10-30 · Claude (Antonios, B) · Work · Viewer v2 (VIEWER_V2_GUIDE checklist done): one loader for today's files and
  format v2; units only along recorded paths (viewer truck routing deleted; worst position gap 1 mm); crews on foot,
  9 statuses, decision log, ending card + banner, data credits; new browser test for the v2 fields (D109 proposed).
- 2026-10-30 · Claude (Antonios, B) · Work · Unit motion: a road-network / crews-on-foot version and then a simulator-recorded
  path + height version (D110) were built and both reverted at the user's request; the viewer's own motion (routing, curves,
  flight heights, parking, offsets) is back as on main. Demo results identical to main.
- 2026-10-30 · Claude (Antonios, B) · Work · Viewer unit motion (D111, branch `feat/viewer-road-motion`): trucks on the road graph (A*, per trip) on the road's centre line, crews on foot when the recorded position is off the road, smooth speed along one path per unit, convoy along the road, helicopter pitch with acceleration. 8 real demo episodes: trucks on a road centre line 96–100 % of the time, top 9–49 km/h, aircraft minute positions kept (≤ 0.8 m). Sim issue found: drop + return in one minute up to 335 km/h on some helicopter minutes.
- 2026-10-31 · Claude (Antonios, B) · Docs · README + site/README rewritten for the viewer v2 interface and the site's UI; viewer + site screenshots retaken (docs/figures/screens, site/client/public/images, viewer v2 from the site's /simulator/ copy); how-viewer-works, how-site-works, USER_GUIDE (dev port 5173) updated; new skill `/docs-sync` + CLAUDE.md rule 9 (every change updates every concerned .md). Site tests 12/12, site build OK.
- 2026-11-03 · Claude (Charbel, A) · Work · Phase 4d: engines drive only on the road graph, crews walk out on foot to cut line, no stacking, fleet 3 · 4 · 0 · 3 (D119 proposed); found + fixed `order_changed` never resetting (repeated orders restarted their job).
- 2026-11-03 · Claude (Charbel, A) · Work · Phase 4e minimum: WAITING / REFUELING / CAUGHT (contract v2 amendment), interception for helicopters + engines from the arrival map, arrival safety (D120 proposed); speed 18 → 38.8 dec/s after two fixes; val eval + acceptance re-run.
- 2026-11-03 · Antonios + Claude · Work · **Several fires in one episode (D121, proposed)** on `feat/sim-multi-fire`: `n_fires` from config / `WildfireEnv(n_fires=)` / `reset(options={"n_fires": K})` / `--fires K` (`make_sample_episode.py`, `ppo_smoke.py`); extra fires on their own generator (a seed keeps weather, hour, fleet) and `extra_fire_delay_min` (🔴 [0]); new `src/env/fires.py` labels each burning/burned cell with its fire → `info["fires"]`; `ignite` events carry `fire`; demo set + bank_28 s13 with 3 fires. Default sampling and frozen sets unchanged. 3-fire do-nothing seed 7: 426 + 328 + 21 = 775 ha = burned_ha; tracker cost within timing noise. Tests `tests/test_fires.py` (6).
- 2026-11-08 · Claude (Charbel, A) · Work · Pulled `main` (#45–#47 merged; 318 passed · 13 skipped · 3 xfailed). Read-only realism + viewer-connection check: viewer replays Python's recordings exactly (8/8 demo runs re-run, burned ha equal to 0.01, config hash `0de62edea6eb`); JS 'physics' = the cosmetic water-ripple sim (D125); live mode exists (D124); 65 tiles, viewer has 6 maps / 10 runs, demo maps rotated/mirrored by map variation, land outside the 5.76 km window procedural; fire direction downwind ±10° (3/4), head speed at or below the 10 % rule; default playback '5×' = 300× real time; water: 64–95 % of wetted cells burn later (30 min dry-out, put-out cells come back as fuel); unit audit 0 cap breaks / 0 stacking, 2 off-road corner minutes (D123). Plan P0–P4 + Unreal implications + skills inventory; vendored design skills (D134 proposed) — `docs/audit/simv2/realism_check_2026-11-08.md` (branch `docs/realism-plan-2026-11-08`, local)
- 2026-11-08 · Claude (Charbel, A) · Work · **simv3 Batch 1** (`docs/audit/simv3/batch1_report_2026-11-12.md`): Step 1 water control done on `fix/water-control` (`189c2fd`, `45070ee`, D135 proposed: put-out → BURNED for good + `extinguish` event, wet 90 min + fade, D1 revised via the smoulder limit) — put-out reignition 89–100 % → 0 %, chouf nearest 310 → 167 ha, pre-wet burning later 84 → 20 %; 321 passed · 13 skipped · 3 xfailed. Step 2 (hose on foot, 30 m) built as WIP on `fix/hose-reach` (`44775ff`), NOT READY: engines spray 4–10× less, burned area up; bugs found (crew jump, coarse arrival map for people on foot, stuck trucks on cut roads). Step 0 push blocked by permissions. Speed: main 22.8 dec/s (< 30, was 38.8 Nov 3, not Batch 1). Stopped for the Step 2 decision
- 2026-11-08 · Claude (Charbel, A) · Fix · Batch 1 Step 0 speed bisect: main's reset 1.33 s (was 0.22 s) — `window_roads` per-segment Python loop over the whole tile (#46) — vectorised + road cache per tile (D137 proposed) on `perf/reset-speed`; identical roads (264 cases) and episode hash; A/B 21.7 → 31.9 decisions/s mean (W 192, 1 worker, i7-13650HX, AC). Laptop speed drifts ±50 % between runs today: compare only interleaved runs.
- 2026-11-08 · Claude (Charbel, A) · Fix · **Batch 1 Step 2 final** on `fix/hose-final` (D136 proposed): truck-side hose capped at 90 m straight (`hose_reach_m`), 3 min set-up per nozzle (`hose_setup_min`), crew recorded at the nozzle (reason `hose_setup` / `hose`, no format change), the 5 WIP safety fixes + 3 found by tracing caught crews (truck never leaves its crew, trapped truck drives as far as the open road allows, crew next to a threatened truck gets in). 4 demo fires × nearest: 0 crews caught, 0 off-road / over-cap truck minutes; engine sprays 493 → 81, put-outs 76 → 7, burned 167 → 337 ha (Chouf): the 2-cell truck safety zone leaves only 4 sprayable cells inside 90 m. Tests 325/13/3/0 (i7-13650HX, AC).
- 2026-11-08 · Claude (Antonios, B) · Chore · Merged Charbel's four Batch 1 branches in the handoff's order into `chore/simv3-batch1-integration` for one PR instead of four (Antonios's choice); `fix/hose-reach` left out. Conflicts only in log tables and `START_HERE`, both sides kept. No code changed by the merge. ruff + contract sync clean; pytest 318 passed · 21 skipped · 3 xfailed · 0 failed (this environment has no Numba or RL extras, hence the extra skips).
- 2026-11-08 · Claude (Antonios, B) · Release · Tagged `python-sim-v2.0.0-alpha.3` (`4683d75`, overdue since Oct 30), `python-sim-v2.0.0-alpha.4` (`5628bf8`, #48) and `web-viewer-v2.0.0` (`9b92c99`, #46); notes, version tables and `LATEST` updated. Not `sim-v2`: the freeze stays ~Nov 15.
- 2026-11-08 · Claude (Antonios, B) · Feature · Batch 1 Step 2b on `fix/engagement-doctrine` (PR to `main`, D139 + D140 proposed): flame length (within 7 % of Anderson 1982), direct-attack limits, stand-off that follows the flames, open road out, 120 m hose, roadside-only at ≥ 6 m/s, hand crews on roads, fleet 3·4·3·3. 339 passed · 21 skipped · 3 xfailed. Chouf engine put-outs 7 → 52 on the same fires. 0 crews caught on the 4 demo fires; 30 val scenarios: 7 caught (`main` 4, same 3.3 % per crew). Env 5.07 → 4.13 decisions/s, about 18 % slower (three interleaved runs each, W 192, Numba, i7-13650HX, machine throttled that day).
- 2026-11-08 · Claude (Antonios, B) · Work · Website restyled (D141), motion and recorded fire clip in the hero (D142), layout after idealworks.com's UX (D143), the same design in the viewer (D144) on `feat/site-ops-console`; all viewer and site screenshots and the hero clip retaken — team request; site tests 12/12, viewer browser tests 8/8 (not committed yet).
- 2026-11-08 · Claude (Antonios, B) · Work · `feat/site-ops-console` moved onto `main` after #49; demo episodes re-recorded with the current simulator, hand crews named in the viewer, site facts and project docs brought up to date, all screenshots and the hero clip retaken (D145) — team request.
- 2026-11-08 · Claude (Antonios, B) · Release · Notes for `python-sim-v2.0.0-alpha.5` (#49) and `web-viewer-v2.1.0` (D141–D145) added in the design PR; the tags go on its merge commit (`docs/releases/README.md`).
- 2026-11-10 · Claude (Charbel, A) · Work · State check: all Batch 1 branches merged (#48, #49), fire unchanged (do-nothing fire hash identical before/after Step 2b), 341 tests pass, env 17–22 decisions/s (accepted, speed step after Step 7); docs: install with `--extra speed`, D137–D140 accepted; Step 2b effect table (report §9); viewer gaps for Antonios (`VIEWER_GAPS_2026-11-10.md`)
- 2026-11-10 · Claude (Charbel, A) · Work · Step 3 `line_ahead` (D146) on `feat/baseline-line-ahead`: 60 val, contained do-nothing 7 % · nearest 25 % · line_ahead 23 %
- 2026-11-10 · Claude (Charbel, A) · Roadblock · Step 4 controllability gate (D147) on `test/containment`: line_ahead contains 13 % of 30 medium val fires (< 40 %) → STOP, team decision (report §11 options a–f). Control tests pass; wet band holds 76 min (plan ≥ 81), a line ring with spotting is crossed in 14 / 20 runs
- 2026-11-10 · Claude (Charbel, A) · Work · G1 (D148) on `fix/g1-line-rates`: line rate = NWCG per-person rate (sustained Type II indirect 4.2 ch/h ÷ 20) × crew size (engine 5, hand crew 8, Lebanese context); gate: line_ahead 13 % at hand crew 5 / 8 / 12 and with initial-action rates, no change → G2; wet-band test uses the D135 fade formula (75.2 vs 76 min)
- 2026-11-10 · Claude (Charbel, A) · Work · G2 (D149) on `fix/g2-anchored-line`: LINE = anchored isochrone line (start at burned / non-fuel, tie in); gate: line_ahead 13 %, nearest 10 %: no change (at the G1 rates a crew finishes 0–10 cells per episode) → G3
- 2026-11-10 · Claude (Charbel, A) · Work · G3 (D150) on `fix/g3-engine-indirect`: engines wet a line / cut beside the road when direct attack is barred; gate: line_ahead 17 % (+1 fire), nearest 17 %, escapes 27 → 23 % → G4
- 2026-11-10 · Claude (Charbel, A) · Work · G4 (D151) on `fix/g4-crew-safety`: station alarm, ember zone, walk-back retreat, 90 m ignition-free zone (600 m rejected: re-drew 65 % of ignitions); crews caught per 60 val episodes do-nothing 6 → 0, nearest 11 → 5, line_ahead 17 → 6 (target < 1 met for do-nothing only); 2 more rules tried and reverted (worse); gate line_ahead 13 % → G5
- 2026-11-10 · Claude (Charbel, A) · Roadblock · G5 (D152) on `fix/g5-escape-rule`: escape = the fire holds the border (≥ 3 cells, 10 min); gate line_ahead 13 %. G1–G5 done, gate not passed → STOP, team decision (option f by Nov 13); report §16–17
- 2026-11-11 · Claude (Charbel, A) · Work · Integration branch `integration/batch1-2026-11-10` (option f): D154 no back-and-forth on foot (bank_28 nearest 0 dithering min, 0 caught), D153 strong-wind stand-down (9 m/s, 5 cells), D155 road-path check (8 % re-drawn), D156 diagnostics; crews caught /60 val 0 · 6 · 6 (target < 2 not met); diagnostics: dispatch at ignition 17 → 20 %, 2× heli water 17 → 17 %, held fires all < 1 ha at first work and mostly in wind < 6 m/s → bottleneck = line capacity in wind; suite 399 / 0 failed; report §18
- 2026-11-11 · Claude (Antonios, B) · Chore · `chore/remove-unreal`: Unreal Engine removed from the repo (D157): `unreal/`, `src/ue_bridge/`, 5 scripts, 2 tests, 2 docs, 4 release notes, 2 screenshots, `/parity-port`; CI C++ compile step gone; current docs, skills, site and ignore files updated. Branches and tags kept.
- 2026-11-11 · Claude (Antonios, B) · Perf + docs · `perf/system-design-pass`: system design pass. D158 exact route memo (WAYFINDER): identical fingerprints, −6/−9 % per decision on mixed episodes, terrain searches −76 % on a route-heavy sample; D159 RELAY (`src/agents/relay*.py`: batched workers, per-process tile cache, `relay_barrier.py`): lockstep model +22 % (10 × 4, same RAM) to +59 % (14 × 4), extra env ~98 MB (was ~312); D160 18 named components, plain + technical docs with diagrams, `/component-docs` + `/system-design` skills, doc checker + test. Not confirmed end to end (no PyTorch here).
- 2026-11-11 · Claude (Antonios, B) · Docs · One fire per map (D161, supersedes D121): the code has had one fire per map since #46 (2026-11-03, user decision); PROJECT §5.7/§10.2 + new §16 row, implementation-decisions, CLAUDE.md, README, START_HERE, ARCHITECTURE, how-env/how-viewer-works, assumptions, USER_GUIDE, src/env + web CLAUDE.md, docs/system (ARENA, RELAY wording) brought in line; frozen two-fire specs still replay as stored.
- 2026-11-11 · Claude (Antonios, B) · Refactor · One responsibility per component (D162): recording → CHRONICLE `recorder.py` (env calls hooks only, `save_recording(env, …)`, `map_file(env)`); tile catalogue → ATLAS `src/mapprep/catalog.py` (26 importers); ALMANAC sole config loader (`read_config_file`); file owner = writer; registry `responsibility` field + double-ownership check. 16 recorded episodes fingerprint-identical before/after.
- 2026-11-11 · Claude (Antonios, B) · Docs · `docs/ARCHITECTURE.md` refreshed as the layer-by-layer code reference under `docs/system/` (main architecture doc): scope 2026-11-11, versions checked against the lockfiles, one fire per map, ATLAS catalogue + CHRONICLE recorder (D162), BEACON/RELAY/COMMANDER, 392 tests, 12 workflows, contract v2 (vec 208), current performance and debt; vec size fixed to 208 in the component docs and three code docstrings.
- 2026-11-12 · Claude (Antonios, B) · Refactor + docs · `perf/system-design-pass`: architecture pass for change-resistance. D163 unit registry (`src/units/registry.py`) + capabilities on `Unit` (the env asks the unit, never its class); D164 policy interface + registry (`src/policies.py`, `src/agents/policy.py`: trained model = policy spec `ppo:<path>`); D165 dependency rule as a test (`depends_on`, `scripts/check_architecture.py`, `tests/test_architecture.py`), cycles ARENA ⇄ DOCTRINE and VANGUARD ⇄ WAYFINDER removed; D166 `src/env/logistics.py`. Result: 9 episode fingerprints identical, 403 tests passed, ruff + contract sync clean. New guide `docs/system/EXTENDING.md` (one place per kind of change, training design). Tracker tasks: none closed (structural work).
- 2026-11-12 · Claude (Antonios, B) · Cleanup + docs · `perf/system-design-pass`: D167. Removed the mock env + its test, `scripts/measure_demo_fires.py`, `scenario.tiles_split` (unread; config hash changes, behaviour does not), `recorder.save_map_json`, `simple.POLICIES` re-export and `run_set.all_policies` (all callers on `get_policy`). `check_component_docs.py` now fails on stale paths in living docs: 23 fixed (skills, PANORAMA doc, README, how-site/containers); START_HERE §2/§6 refreshed. Tracker tasks: none closed.
- 2026-11-12 · Claude (Antonios, B) · Refactor + docs · `refactor/training-slot`: D168. Removed all training code (RELAY transport, compact obs, smoke-test CNN, PPO loader, `ppo_smoke.py`, `ppo_throughput_check.py`, `relay_barrier.py`, their tests) so the training component is designed from scratch; COMMANDER kept as a `planned` component (`src/agents/`, declared imports, new `planned` rule in `check_architecture.py`), empty `LOADERS` + fake-loader test, `parallel.py` → AFTERBURNER, acceptance training rows NOT RUN, library-free truncation test; vulture pass removed 5 unused items. Docs: components.yaml, COMMANDER/AFTERBURNER + 8 component pages, EXTENDING §4 (arrival checklist), END_TO_END, SYSTEM_DESIGN, system README, ARCHITECTURE, README, CLAUDE.md files, START_HERE, USER_GUIDE, how-eval/env/ci, assumptions, ACCEPTANCE note, skills. Tests: 395 passed, 0 skipped, 3 xfailed (full run 2026-11-12 + rerun of the 3 tests fixed after it); ruff clean; contract sync, architecture and component-docs checks OK.
- 2026-11-12 · Claude (Antonios, B) · Tooling + docs · `refactor/training-slot`: D169 architecture lock and guards. `architecture.lock.json` generated from the code (interfaces + communication per component); `check_architecture.py` extended (lock compare, per component, per file, write with a logged decision); `architecture.yml` (one check per component + whole system); `ci_pr_checks.py` architecture rule (§16 decision + human label); hooks (guard asks, edit check, stop gate `architecture_gate.py`); skills `/architecture-guard`, `/architecture-change`; docs (CLAUDE.md rule 10, EXTENDING §1/§7, how-ci-works, HANGAR, SYSTEM_DESIGN, CONTRIBUTING, START_HERE). Tests: 430 passed, 0 skipped, 3 xfailed (full run 2026-11-12); ruff clean; architecture and component-docs checks OK.
- 2026-11-12 · Claude (Antonios, B) · Fix · `fix/docs-check-ignored-dirs`: `Architecture / afterburner` and `/ whole system` failed on #54's first CI run: the docs check treated the gitignored `src/__pycache__` (named in AFTERBURNER's TECHNICAL.md) as missing on a fresh checkout, because git matches the folder rule `__pycache__/` only for a path it can see as a folder. `check_component_docs._ignored` now also asks for `path/`; regression test added. Passed before only where Python had already created the folder.
- 2026-11-11 · Charbel + Claude · Work · Batch 1 Step 6 on `feat/step6-7` (from merged main `75d8b06`): episode replay checker + CI step (D173), live = replay test, demo episodes re-recorded true north (D171, ids `k0`), `obs_mode` full|drone (D170), `metrics.flame_length_max_m` (D172), `hour` in POST /api/live — 407 tests: 391 passed, 0 failed (`73e4295`, `dce81a4`, `6e2a950`)
- 2026-11-11 · Charbel + Claude · Learned · Step 7: 30-min MaskablePPO (50,816 decisions, 28.2 dec/s, Numba on) does not learn: entropy 64.1 → 63.6, reward flat, critic explained variance 0.87; on 60 val PPO ≈ do-nothing (−6.70 vs −6.62; nearest −6.97, line_ahead −6.87). Under the current reward do-nothing has the best return: crews caught (×5) + flight cost outweigh the value the rules save, even in light wind where nearest holds 67 % vs 22 %. Reward NOT changed. Determinism: identical weights CPU + CUDA. Speed: PPO 9.5 · 28.6 dec/s (1 · 8 workers), env 12.6 per process — budget not met (report §19)
- 2026-11-14 · Charbel + Claude · Work · Cleanup merge: `feat/step6-7` merged into the cleaned-up main on `integration/cleanup-merge` (merge commit `96a84e3`, tag `backup/step6-7-2026-11-14`). 9 conflicts resolved (main's structure kept; flame metric moved into CHRONICLE); Step 6 fitted inside the D169 lock with private names; our D157–D160 → D170–D173; `ppo_learnability.py` dropped (needs D168-removed code). Verified: 439 passed / 0 failed, 10/10 episode hashes identical vs the backup tag, gate = §18.4, 180/180 val rows identical, configs unchanged, viewer build + replay + live (preview) 0 console errors (report §20)
- 2026-11-14 · Charbel + Claude · Work · Viewer V1 "truth and layers" on `viewer/v1-truth` (stacked on `integration/cleanup-merge`, no `src/` / `configs/` / contract change): truth view (raw cells, recorded unit dots, events on their cell) and truth check PASS (3 demo episodes × 20 frames: 100 % of 2,211,840 cells in the truth, 3D and 2D views, every unit within 1 cell, 0 console errors); layers (heat, fire arrival, wet time left, firebreaks, roads, sectors, unit paths; threat map "no data"); gaps of 2026-11-10 closed (put-out cells, hose at the recorded crew, no "0 L" for hand crews, flame length, live start hour, dev-server live bug); fps on the RTX 4050 laptop, Chrome, Medium: 3D 132 · 2D 65 · truth 75 · live 106 (budget 45 / 30). The check found parked helicopters drawn up to 90 m from their record: now within 22 m (D177). D174–D178 proposed. Report `docs/audit/viewer/v1/REPORT.md`, data requests `docs/audit/viewer/DATA_REQUESTS.md`.
- 2026-11-14 · Charbel + Claude · Work · Viewer V1.5 UI rework on `viewer/v1.5-ui` (viewer only): design critique (10 findings), layout spec, one token file (`web/src/tokens.css`); the map fills the window with the HUD on its edges (status strip, view bar, unit column, console rail + panel, charts drawer, 52 px transport bar), fixed places for V2–V5; motion only on state changes. Truth check PASS (100 % of 2,211,840 cells, units within 1 cell), fps 3D Medium 115–168, live 152 (RTX 4050), 9 / 9 browser tests, 0 console errors. D179 proposed. `modern-web-guidance` search refused by the permission system: not consulted. Report: `docs/audit/viewer/v1.5/REPORT.md`.
- 2026-11-15 · Charbel + Claude · Work · Viewer V2c step 1 (ground materials) on `viewer/v2c-terrain` (from V2 `1fc8fc2`; the V2b satellite drape was rejected and stays unmerged on `viewer/v2b-realism`): 5 Poly Haven CC0 ground textures blended by land cover with soft borders, 3 texture sizes, normal maps, triplanar rock, one palette; camera clearance, edge walls and label clutter fixed; relief ×1 by default. Truth check PASS (100 % of 2,211,840 cells), DEM within 0.57 m on Chouf, 107 fps 3D Medium (RTX 4050 Laptop, 2026-11-15), 0 console errors. Trees (step 2) and houses (step 3) wait for the OK. D180 proposed.
- 2026-11-15 · Charbel + Claude · Work · Viewer V2c steps 2 + 3 on `viewer/v2c-terrain` (ground accepted, D180 ✅): trees by species from canopy cover (130,000 on Medium), lean, sunk base, shadow disc, burned state = charred trunk with bare branches; five house kinds on plinths along streets and contours, no overlaps, garden walls and olives, burned = roofless and black; Polyfork site models (credits in `web/ASSETS.md`); Qaraoun demo episode (`bank_42`, seed 29, 09:00). Fix: the Qaraoun map's 8,946 lake water points froze the page; each distinct point is kept once and lake points draw nothing. Scene check PASS (0 overlapping houses of 1,820; burned cells: 0 leaves, 0 uncharred trunks, 0 roofs), truth check PASS, 88 fps Medium / 33 fps High (RTX 4050 Laptop, 2026-11-15), 0 console errors. Not done: dam wall, rivers. D181 proposed.
- 2026-11-15 · Charbel + Claude · Fix · Water audit (A1–A5, `docs/audit/simv3/AUDIT_WATER_2026-11-15.md`) then `fix/water-smoulder`: D182 helicopter flies to a re-checked target; D183 smoulder allowance next to water by fuel (grass 10 · shrub 30 · forest 60 · village 60 min 🔴; architecture change `FireGrid(smoulder_min=)`, lock D183); D184 wet time by litres (90 × min(1, L/350) 🔴). Gate (60 val × 3 policies): medium contained nearest/line_ahead 17 % → 10 % (D184 alone; D182+D183 keep 17 %), do-nothing unchanged. Full suite 445/447: `test_bank_28_crews_do_not_dither_and_are_not_caught` FAILS (D184: 2 engine crews caught, 1 dither minute), not fixed. Fire-only 1,565 steps/s, full env 13.0 decisions/s (i7-13650HX, 2026-11-15). Report `docs/audit/simv3/WATER_SMOULDER_2026-11-15.md`. D182–D184 proposed.
- 2026-11-15 · Charbel + Claude · Fix · Round 2 of the water fix on `fix/water-smoulder`: D185 arrival/threat map counts the wet fade (fully wet part + f^2/2F), D186 engine tops wet-line cells up to 90 min. Gate medium containment nearest/line_ahead: before 17 % · D182+D183 17 % · +D184 10 % · +fix 1 10 % · +fix 2 10 %. bank_28 crew test still fails (1 crew caught, 0 dither). STOP per Charbel's rule: team decides whether to drop D184. D185, D186 proposed.
- 2026-11-15 · Charbel + Claude · Decision · D184 + D186 dropped (revert commits ca3df84, bc4b4d8; ❌ in §16), D182/D183/D185 ✅. Gate medium containment 17 % (nearest, line_ahead). Full suite 442 passed / 1 failed: bank_28 crew test, 1 dither minute (engine_4, from D183), 0 crews caught. STOP for the team.
- 2026-11-15 · Charbel + Claude · Fix · D187 engine nozzle hysteresis (keep cell + nozzle unless a new cell is 2 cells nearer the target, or the current one is unsafe): bank_28 crew test passes unchanged; full suite 443 passed; gate 17 % both policies; nearest all-60 crews caught 4 → 6 (open). D187 proposed.
- 2026-11-15 · Charbel + Claude · Fix · Viewer data → drawing audit on `viewer/v2c-terrain` (D188): terrain shader gates on the pixel's own cell (old: 51k–64k wrong cell checks per demo fire, new 0, new GPU draw check `web/scripts/draw-check.mjs`), unfiltered wet overlay, glow only on BURNING cells; helicopter hovers drop_min over its cell; jets drawn in the right minute (was 1 min late), from the recorded nozzle onto the recorded cell (uphill fixed). Demo episodes re-recorded with the water fix. D188 proposed.
- 2026-11-15 · Charbel + Claude · Work · Viewer V2.5 tile names (D189): all 65 tiles named from OpenStreetMap (place, caza, governorate), profile (land cover, elevation, villages, type 🔴), Live panel tile list grouped by governorate · type, test tiles hidden; do-nothing hash unchanged.
- 2026-11-15 · Charbel + Claude · Fix · Charbel's viewer notes (D190): station faces a drivable road on a levelled pad (no longer floats); road ends < 20 m short joined (the simulator's raster is continuous there). Measured: ash-then-trees and houses the fire goes around are both the SIMULATOR (slow timber / village cells next to grass that burns out first; Chouf 25 of 25 surrounded house cells never ignite), not the viewer. Do-nothing demo episodes re-recorded. Truth 100 %, draw check 0 wrong, scene check PASS; fps for later (laptop not restarted: the pre-Part-2 build also dropped 87 → 53). Report `docs/audit/viewer/v2-audit/REPORT.md`.
- 2026-11-15 · Charbel + Claude · Work · Branches consolidated into `integration/batch2-2026-11-15` (pushed, 444 tests pass; 29 local + 59 remote merged branches deleted, `archive/*` tags for v2b-realism and hose-reach). Viewer V3 unit motion (D191) on `viewer/v3-motion`: bucket pendulum, single-file crews + hose along the walk, hand-crew carrier (was a fire engine), fire line strip, caught / retreat, unit card (reason, activity strip); truth + draw check PASS, Medium 35 fps (RTX 4050)
- 2026-11-16 · Charbel + Claude · Work · Viewer V3b (D192): vetted Polyfork models allowed (rule + ASSETS credits); helicopter (×1.13 Bell 212, rotor 14.6 m, LAF olive/sand), rigged firefighters (Walk by metres walked, dig/hose poses in code), army cargo truck for hand crews (tailgate), helibase rebuilt (3 decks 22 m apart across the wind, each heli on its own pad into the wind, hangar, bowser, tank, windsock, floodlights, access road not joinable); debug tools dev-only; heli speed check (record 120 km/h = config; Bell 212 cruise 186 km/h; drawn spikes to ~320 km/h). Truth check PASS (3 fires, 100 %, units ≤ 22 m), RTX 4050 laptop.
- 2026-11-16 · Charbel + Claude · Fix · Viewer regression check (D193, D194): the burned strip beyond the T+1 h line did not reproduce (draw check 0 wrong on Chouf do-nothing; truth / 2D / 3D agree; likely an old dev server); the fire's point light tinted far slopes orange by day → 12 % by day, 900 m. Truth check now on all 11 committed episodes + CI job `viewer-truth`: cells 100 % everywhere; trucks stacked at the station were drawn up to 84 m from their record → three abreast, ≤ 22 m; PASS (RTX 4050 laptop). Tile catalogue names (place, caza) in the episode list, HUD and live panel; no raw tile ids.

- 2026-11-16 · Work · V4 fire look (D195): smooth warped cell shapes, heat band, flames by fuel, crown flames, GPU embers, plumes, steam on water; trapezoid unit timing (heli p90 120-129 km/h). Truth + draw checks PASS on all 11 episodes (0 wrong, 0 console errors), RTX 4050 laptop.
- 2026-11-16 · Work · V5 HUD pass (D196): map-first status strip, typed event timeline, panel closed below 1500 px. Looked at 1280×720, 1600×900, light theme.
- 2026-11-16 · Work · V5 live mode (D197): setup view, click to ignite, wind/hour/commander, wind shift mid-run (server: ignition/wind overrides, `first` route, `wind` cmd; no physics change). Browser smoke test: setup → start → 90 frames → shift applied (11 km/h from N), 0 console errors; tests/test_live_overrides.py 2 passed.
- 2026-11-16 · Work · V6 (viewer/v6-ui): episodes never mix (D198, scene keyed on run id + terrain uniform boxes), live sessions closed / reconnected / explained; lossless performance (tree chunks, far 3D trees, cached shadow map + unit shadow pass, render on demand) + 3D flame tufts and flame wall (D199); forest-palette HUD with left gooey nav, status cards, sparklines, thinking orb (D200); one-click launchers (D201). Final check in docs/audit/viewer/v6/REPORT.md.
- 2026-11-16 · Work · V6b UI polish (viewer/v6b-ui, D202): console in three sizes, never hidden (fixes the V6 hide-with-no-way-back bug), spring-gliding sage indicator, cross-faded sections with kept scroll, glass-lite surfaces + blurred status cards, one 8 px grid, logo on the rail; the orange line on 'Wind from the west' is the Fire history spread path and matches the recorded heads; on Chouf the head jumped lobes and drew a 3.9 km line across burned ground, so each hourly arrow now starts on the previous isochrone (spread-check).
- 2026-11-17 · Antonios + Claude · Fix + docs · PR #56: viewer CI under software WebGL (D203, proposed: full-scene error check + light-scene playback; truth check CI sample 3 × 5 frames); docs of ATLAS, VANGUARD, ARENA, CHRONICLE, VERDICT, PANORAMA, SHOWCASE, HANGAR, how-maps / how-site / how-viewer / how-ci, README; viewer screenshots and site pictures + hero clip retaken from V6b; site text and controls updated.
- 2026-11-17 · Antonios + Claude · Fix · Viewer CI (`integration.yml` job `viewer`) failed on main: under SwiftShader the clock never moved during playback. The test now steps the replay with `.` / `,` (React state, no drawn frames needed) on the one full-scene load (D204, proposed); passes locally under SwiftShader in ~40 s.
- 2026-11-17 · Antonios + Claude · Work · COMMANDER training component built (D207, branch `feat/commander-training`,
  not committed): `src/agents/` SectorCNN (one feature cell per action sector), behaviour cloning from `nearest`
  (actor NLL under the mask + critic fit to the teacher's discounted return), MaskablePPO through calm → windy → full
  curriculum stages (`configs/training.yaml`), loader `ppo:<run>/model`; `scripts/train_commander.py`; acceptance
  training rows read `training_check.json`; registry + lock rewritten (D207). Reward left unchanged after a term-by-term
  decomposition of the 2026-11-15 validation run: the rules score below do-nothing (−7.06 vs −6.62) because of caught
  crews (−0.5 to −0.67 per episode), and escapes are 58 % of every policy's loss. No trained model yet.
- 2026-11-18 · Antonios + Claude · Work · COMMANDER review before the first real run (D207, all private, lock unchanged): run-wide linear lr decay (`lr_final_fraction` 0.1), TensorBoard outcome terms per episode, curriculum override keys checked, `n_envs: auto`, `checks` block (no number left in code), BC fleet refresh after reset. PyTorch 2.14.1+cu130 + sb3-contrib 2.9.0 installed; mask-audit locals verified in sb3-contrib. `--smoke` OK (0 masked actions, identical reload); smoke model played through `run_set --set val --limit 2`. `tests/test_agents.py` 7 tests. GPU unusable until the NVIDIA driver is ≥ 580 (560.94 = CUDA 12.6): CPU fallback.
- 2026-11-20 · Antonios + Claude · Verify + fix · Reward and learner checked against the env and unit dynamics (D208, proposed, all private to COMMANDER). Reward terms match the contract and how units act (flight cost only airborne; caught crew counted once; escape terminated, 6 h truncated + bootstrapped). Gradient probes found two learner defects and fixed them: shared CNN dominated by the critic (~440 vs ~0.4) → separate actor / critic CNN; tanh heads saturated (actor gradient 0.0000 at its CNN) → ReLU (13.3). **D213 (training logs):** `experiments/<run>/logs/` train.log + worker_<k>.log (+ .jsonl), every line tagged with its component; episode blocks (ARENA, ATLAS, EMBER, VANGUARD, PACT), rollout blocks + PPO update lines, BC progress, crash tracebacks in the crashing worker's log; first runs showed drones off by design and the smoke policy's 70-76 % order changes (teacher ~15 %). **D212 (two PCs, tonight):** seeds 0 and 1, 72 h each, Fri 20 → Mon 23 Nov; report states n = 2 (§7 wants ≥ 5); `docs/training-run/SETUP_TRAINING_PC` + `TRAINING_RUN_PLAN` as Markdown + PDF (`deploy/training/build_docs.py`), shipped in the package. **D211 (training package):** `deploy/training/package.ps1` → 52.5 MB zip; `install.cmd` / `train.cmd` / `collect.cmd` (+ Linux .sh), speed calibration into `budget.decisions_per_s`, keep-awake, results zip; runs record the commit from `BUILD_INFO.json` without git; fixed backslash zip entries; `target_kl` 0.03 → 0.15 (every update stopped in its first epoch). Clean-folder install tested (57 tests, smoke OK). **D210 (training episodes, 72-hour budget):** episodes stay procedural from the 62 train tiles (3,000 draws per stage: all tiles hit, 99.8–100 % distinct ignitions, night 14 / 38 / 52 % of episode time in calm / windy / full); `budget` 72 h × 75 decisions/s = 19.44 M decisions ≈ 480k episodes, stage shares 0.10 / 0.20 / 0.70, wall-clock stop at 72 h, checkpoints every 500k (45.6 MB each). **D209 (architecture change, user decision: option B):** COMMANDER now imports `N_SLOTS`, `VEC_GLOBAL_FIELDS`, `VEC_UNIT_FIELDS` from PACT; SectorCNN adds each slot's current order as a one-hot 8×8 channel and a private `_KeepOrderPolicy` adds a learned per-slot logit bonus at the current sector (start 4.0). Probe: the teacher repeats 84 % of sectors, plain BC repeated 13 % (map alone 12 %), map + bonus 92 %; held-out loss 39.3 → 15.8. Lock rewritten `--decision D209`. Reward × 0.05 for learning only (return std 19.3 → 0.96). BC now stops at the best epoch on held-out episodes (with ReLU it learns the teacher: per-order agreement 0.85 on its samples vs 0.63 for tanh, which only copied the most common orders; later epochs over-fit). All CI checks, the full test suite and `--smoke` pass. Open: the current order reaches the policy only as a scalar (orders reset when changed).
- 2026-11-24 · Charbel + Claude · Work · Phase 5 follow-up on `phase5/rules`: escape check on the hard v1 val set, Phase 0 lean row without the drift (PASS 12.7°), Akkar spread check explained (a tie), contract v3 (D221) + demos re-recorded + tag `test-set-v2`, COMMANDER updates (D223: measured reward scale, val-v2 evals, health flags, entropy schedule, v3 loader; D222 lock), abstract MDP + VI + Q-learning (D224: Q −1.55, VI −1.91, nearest −1.09, do-nothing −2.65 on val-v2).
- 2026-11-24 · Charbel + Claude · Decision · Escape penalty ≥ 3 × burn-on estimate (D225): escaping cheaper than burning on 16/23 → 0/23 on the hard v1 val set, val-v2 order unchanged.
- 2026-11-24 · Charbel + Claude · Learned · 30-min learnability run: critic learns (explained variance 0.93), policy drifts from the clone and stays below nearest (−0.51 vs −0.45). → KL penalty towards the BC policy (β 0.5 → 0 over 20 % of decisions) + entropy 0.002 → 0.0005 (D226), smoke run confirms both. D221–D225 accepted. Freeze `sim-v3` (sim_version 3), pushed with the branch and `test-set-v2`.
- 2026-11-25 · Antonios + Claude · Docs · Docs follow-up for PR #60 (`phase5/rules`): `how-maps-work` (D216 value weights + value layer re-derived at load, D217 `bank_38` excluded, D218 val-v2/test-v2), `how-eval-works` (D224 strategies `nearest_air` / `nearest_ground`, v2 sets), `how-env-works` §6 pointer to the Phase 5 reward, DOCTRINE + ATLAS component docs, README status/layout rows, CLAUDE.md value weights. No code change.
- 2026-11-25 · Antonios + Claude · Docs/CI · Version history rebuilt (D227): `project-v0.1.0` … `project-v3.0.1` (16 tags on their historical commits, newest = 09f0298 with f32d469), gap versions `python-sim-v2.0.0-alpha.6`–`alpha.8` and `web-viewer-v2.2.0`–`v2.4.0`, Unreal notes restored in `docs/releases/retired/`, `CHANGELOG.md`, `UNRELEASED.md`; append-only history rule (hard rule 11, `/project-history`, guard rule 5, PR-check error 5); skills `/release-notes`, `/docs-audit`. No existing tag or notes line changed.
- 2026-11-25 · Antonios + Claude · Feature/Architecture · FLEETWATCH (D228) on `feat/watchtower` (sub-branches `-signal` `-sentry` `-hub` `-lookout` `-launchers` `-ci` `-architecture`, each merged with --no-ff): SIGNAL (mutual HMAC handshake, signed + numbered messages), SENTRY (training-PC agent: process-tree pause / resume / stop, reads `train.jsonl`, CPU/RAM/GPU), WATCHTOWER (admin hub, HTTP + SSE, CSRF guard), LOOKOUT (`fleet-ui/`). 28 Python tests pass on Windows and Linux (WSL), 5 LOOKOUT tests; `fleet.yml` passes actionlint; lock rewritten with `--decision D228`. Measured (i5-13420H): heartbeat 1.3 KB / 5 s, pause round trip 22 ms.
- 2026-11-25 · Antonios + Claude · Feature/UI/Docs · FLEETWATCH round 2 on `feat/watchtower` (sub-branches `-pause-budget`, `-lookout-v2`, `-docs-screens`): a pause now pauses the 72-h budget (D229: SENTRY's `pause_ledger.json` + COMMANDER's `_RunClock`; end-to-end test: 1.5 s pause → budget 1.3–2.2 s behind the wall clock, Windows + Linux); LOOKOUT redesigned (master-detail, budget strip, plan-fit warning, live log, Stop by name, themes, phone); `docs/FLEETWATCH_GUIDE.md` with 9 screenshots; real LAN addresses replaced by examples in the docs; six test files reformatted by mistake restored from main.
- 2026-12-05 · Charbel + Claude · Work · Training validation of the 72 h sim-v3 run (seed 1, 6.22 M decisions, 69 h): sync (main + phase5/rules → work/2026-12-05), import, curves, val-v2 sweep of 9 checkpoints + 6 baselines, hard v1 val, behaviour metrics (drops vs the front, head side, re-orders, crews caught), final test once, 8 replays at 09:00 — PPO beats do-nothing (test-v2 +0.50 ✔) but stays below nearest (−0.32 ✔); stops improving after ~3 M decisions; seed 0 missing; live mode needs an architecture decision (`docs/audit/TRAINING_VALIDATION_2026-12-05.md`; 099c4ed, 90f3a74)
- 2026-12-05 · Charbel + Claude · Decision · Fine-tune plan after the 72 h run (D230–D232 proposed): `docs/audit/PLAN_FINETUNE_2026-12-05.md` (diagnosis: BC-anchor drift, frozen late updates, noisy 12-fire checkpoint choice; plan: bug checks → V1–V3 mini-sweep from full_3366240 + ppo_lookahead → overnight, val only; second test use labelled next to the first); report notes (framing + limitations); results branch `results/2026-12-05` pushed with the report, tables and the 4 evaluation scripts only.
- 2026-12-05 · Charbel + Claude · Work · Fine-tune Phase 2, hidden-bug checks on full_3366240 (val-v2, 60 fires): no bug (masks, train/eval observation parity bit for bit, deterministic ≥ stochastic); BC clone rebuilt exactly and scored −1.437 vs nearest −1.085 (−0.35 ✔ worse): it follows 7.6 % of nearest's sector moves, the network alone gets 55 % of sectors; refits (40 epochs, no keep bonus) do not play better; Phase 3 should anchor to the start model; Phase 4 crash-safety plan written (`docs/audit/fine_tuning/PHASE2_2026-12-05_hidden_bug_checks.md`)
- 2026-12-05 · Charbel + Claude · Work · Fine-tune Phase 3 (val-v2, 60 fires): lookahead −1.025 ties nearest (+0.06, CI −0.19 … +0.31) and beats PPO best (+0.25 ✔); doctrine = nearest; DAgger clone −1.236 (+0.20 ✔ over the run clone, −0.15 ✔ below nearest); fine-tune mode with checkpoints/resume/supervisor, crash test passed on CPU after fixing a false restart on shutdown crash; laptop GPU bluescreens under PPO → CPU only; overnight sweep R1–R3 ready, not started (D233–D236 proposed; `docs/audit/fine_tuning/PHASE3_2026-12-05_lookahead_clone_finetune.md`)
- 2026-12-06 · Charbel + Claude · Work · Fine-tune sweep R1 (from the DAgger clone, β 0.1, 261 k decisions): R1 −1.202 on val-v2, tie with its start, −0.12 ✔ worse than nearest; lookahead with R1's critic −0.929, +0.35 ✔ vs PPO best, +0.10 ✔ vs the Phase 3.1 lookahead, +0.16 vs nearest (tie); GPU crashed 3/4 attempts, finished on CPU via --finetune-resume (`docs/audit/fine_tuning/SWEEP_R1.md`)
- 2026-12-06 · Charbel + Claude · Work · Fine-tune sweep R2 (from full_3366240, β 0.05, 259 k decisions, CPU): R2 −1.273 on val-v2 = its start (+0.003); lookahead with R2's critic −1.031 = Phase 3.1 lookahead, −0.10 ✔ worse than lookahead(R1); R3 skipped; final commander on val = lookahead(R1) −0.929 (ties nearest; +0.04 without one fire); Windows Update reboot mid-run, resumed from checkpoint; next steps written (`docs/audit/fine_tuning/SWEEP_R2.md`, `NEXT_STEPS.md`); docs + code backup pushed to `results/2026-12-05`
- 2026-12-06 · Charbel + Claude · Work · Final push STEP 0 + 1: plan PLAN_FINAL_PUSH_2026-12-06.md (D238–D240 proposed: Monday test plan + fallback lookahead(R1), PPO-LEI + gates + STOP rules, learner device); speed profile: CPU learner 14.4 decisions/s at 10 envs (update = half the time), CUDA learner 30.2 (2.1×); `finetune.learner_device` + CPU fallback after an unfinished CUDA attempt (test added).
- 2026-12-06 · Charbel + Claude · Work · Final push STEP 2: PPO-LEI driver experiments/20261206-1310_lei/lei.py (one round per call, gates, STOP rules, resume, LEI_ROUND/LEI_GATES/STOPPED reports, local commit + tag per round); 3 smoke rounds: found + fixed the 6 h return-to-go bootstrap (R1 critic MSE 136 → 1.0), play RAM (6 workers: 3.2 GB left), loader model_meta, Windows file lock, resume adoption; STOP path tested; CUDA learner 30 decisions/s. Waiting for the pre-flight 'go'.
- 2026-12-06 · Charbel + Claude · Work · Long run A: 113 existing models checksummed + read-only (tag pre-longrun); unit-centric actor (D241, src/agents/_unitnet.py, R1's critic) fitted by imitation on DAgger + LEI round-1 data (GPU, 8 min); GATE A PASSED: held-out sector acc 0.925 (R1 0.902), move recall 0.317 (R1 0.322), val-v2 −1.163 vs R1 −1.202 (+0.039, CI −0.040 … +0.118), nearest −1.085; lookahead variants L2–L4 built + smoked (D242); STOP before B.
- 2026-12-06 · Charbel + Claude · Work · Long run A2 (U1b): same unit actor, imitation with moves/stays equal weight, epoch by held-out move recall (rule committed 3209a46 before training): move recall 0.82 nearest / 0.49 lookahead (U1 0.32 / 0.26), whole action 0.56 / 0.10; val-v2 U1b -1.112 (U1 -1.163, R1 -1.202, nearest -1.085): U1b-R1 +0.090 (CI +0.008..+0.172), U1b-U1 +0.051 (CI crosses 0), U1b-nearest -0.027 (CI crosses 0). LA(U1) -0.946, LA(U1b) -0.951 vs L1 -0.929 (both CIs cross 0). B to start from U1b after the human go. Checksums unchanged. docs/audit/fine_tuning/U1B.md
- 2026-12-07 · Charbel + Claude · Work · Long run B: PPO fine-tune of U1b (β 0.1, lr 1e-4, ent 0.002, anchor U1b, CUDA, one attempt) ~2.6 active h / 105k decisions (laptop standby 06:31–09:03 cut it short); KL anchor fixed (D243 proposed). 20-fire checks vs U1b -0.504: 64k -0.506, 84k -0.499 (B best), 105k -0.525. 60-fire val-v2: B best -1.107 vs U1b -1.112 (+0.005, CI -0.083..+0.092), LA(B) -1.048 vs L1 -0.929. Monday rule: final = L1 (no candidate beats it with a CI above 0). B_REPORT.md; checksums 113 unchanged; tag pre-test (local). · Test set not run.
- 2026-12-07 · Charbel + Claude · Work · Second test use (labelled, rules 94fbea1): test-v2 L1 -3.697 vs nearest -3.587 (-0.110, CI -0.477..+0.256, tie; +0.070 CI>0 without one fire), L1 - lab PPO +0.212 (CI +0.100..+0.324, beats); U1b -3.437 tie; R1 loses (-0.173); hard test all tie. Baselines identical fire for fire. LA(U1b) hard test dropped (team); reruns after 2 pool hangs + 1 bluescreen (0x4E, CPU-only), ABANDONED.txt each. Master doc §5.3, TEST2_2026-12-07.md, figures *_2026-12-07. D244 proposed.
- 2026-12-07 · Charbel + Claude · Work · Live mode: U1b and lab PPO selectable in the Live panel (private name→model table in src/server/live.py, D245 proposed; L1 replay-only, ~2 s/decision); headless live test chouf_01 with clicked ignition + set wind, U1b 30 sim-min: first decision 6 s (model load) then 0.03–0.08 s, no freeze; rules still work; live + architecture tests pass; tag pre-live (local). 20 demo replays (4 val fires × do-nothing, nearest, lab PPO, U1b, L1; *_demo1207) added to the viewer, all pass check_episode; pack dist/final_models_2026-12-07_b.zip (124 MB). Slide results table in RL_EXPERIMENTS_2026 §5.3. Backup videos: by hand (Playwright tool unavailable).
- 2026-12-07 · Charbel + Claude · Fix · Launcher freezes: cause = console writes from vite preview (proxy errors) block while a QuickEdit selection is active (Node writes to a console synchronously); in Live, any server exit stopped all. No node crash in the event log. Fix in launch.py: QuickEdit off, stdin closed, dated log in logs/launch/, auto-restart (≤5/10 min), host 127.0.0.1 (Node 24 bound ::1, start check failed). Test: 20+ min, 34 replay↔live switches, Python server killed once → back in 2 s; ports freed on stop. D246 proposed.
- 2026-12-07 · Charbel + Claude · Fix · Crew visuals (viewer only): CD uniform navy + yellow helmet (unitAssets.ts), dig pose capped (trunk ≤ ~26°, arms carry the stroke), min 1.1 m gap between figures (Units.tsx spreadFile), hose on meshGroundY + 5 cm, 0.7 m beside the walk (WaterFx.tsx). Typecheck + build pass; before/after shots in .playwright-mcp/crew_before|crew_after (local). Truth check not rerun (offsets ≤ 3.3 m, inside a 30 m cell).
- 2026-12-07 · Charbel + Claude · Work · Antonios's viewer merged on local branch integrate/viewer-1207 (worktree in the session scratchpad, commit c4e3f7e, not pushed): 8 conflicts, all add/add; docs keep both sides, runs index = union by id (39), train_commander keeps --finetune* and --explain; D247 proposed (D230, D241-D243 used twice). Checks: typecheck + build, test_brain_trace + live tests 14 passed, check_episode --all 39/39, browser: demo replay plays, live U1b 53 sim-min, Brain mode opens (his PPO trace only, from a smoke-test model), crew look kept, no console errors.
- 2026-12-08 · Charbel + Claude · Work · Final submitted copy imported: local main fast-forwarded to origin/main 7310c49 (#71), feat/final-models-brain tracked, worktree ../Codebase_final_submitted on main. Tracked the 2026-12-07 report figures (journey, reward terms, training curves, results table) and the final package README + checksum (identical to main; the zip stays ignored here, it is in LFS on main). Branches pushed for Antonios, no merge, no rebase.
