# Progress report 2: review round 2 applied, simulator frozen, viewer brief started (2026-10-15)

**Project:** Wildfire Containment RL (COE550, LAU, Fall 2026). An RL commander dispatches helicopters and engine crews
against a simulated wildfire on real Lebanese terrain.
**Prepared for:** an independent reviewer (Claude on claude.ai) **without access to the repository**. Each claim gives
its evidence (commit, test, measured number) so it can be checked or challenged.
**Prepared by:** Claude Code with Charbel Chaaya · **Branch:** `work` (local; Charbel pushes) · **Tags:** `test-set-v1`, `sim-v1`
**Follows:** `docs/audit/2026-10-15-progress-report.md` (report 1) and its review `docs/audit/REVIEW_ROUND2.md`.
**Instructions applied:** `REVIEW_ROUND2.md` (order of work 1–7), `FIX_BRIEF.md` Phase 6, then `VIEWER_BRIEF.md` (V1–V9, in progress).
**Scope rule (Charbel, 2026-10-15):** environment and scripts only. No learning algorithms this round (no MDP, value
iteration, Q-learning or PPO training).
**Machine:** Windows 11, i7-13650HX (6P+8E, 20 threads), RTX 4050 Laptop 6 GB, 16 GB RAM, Python 3.11, NumPy 2.4.6.

---

## 1. Summary

| Area | Status | Key evidence |
|---|---|---|
| Review step 1: speed-ups committed | done | bit-identical before/after (`c11b2fa`) |
| Step 2: D1 water delays fire · crew safety | done | 3 + 2 new tests; crews caught 4 → 0 in 20 episodes |
| Training start hours (Charbel) | done | 75 % in 08–18 h; frozen sets unchanged |
| Step 3: Courant 1.0 trial | adopted | identical errors to 0.5 |
| Step 4: Numba | **held back** | all speed budgets met in NumPy |
| Physics review of D1 + crews | COMMIT + follow-ups | embers only from flaming cells |
| Step 5: truncation + NaN tests | done | 3 tests |
| Step 6: docs (crown text, rows, L2, water citation) | done (one item unverified) | §16 rows accepted |
| Phase 6: ROS stats, val baselines, sensitivity, PPO throughput, `sim-v1` | done | §5 below |
| FIX_BRIEF Phase 7: viewer measured + presets | done, superseded by VIEWER_BRIEF | §6 |
| VIEWER_BRIEF V1 (crash), V2 (RTX) | done | browser tests 3/3 |
| VIEWER_BRIEF V7/V8 (partial): drones hidden, compass fix, wind km/h | done | probe-verified |
| VIEWER_BRIEF V3–V6, rest of V7–V8, V9 | **not started** | next session |

Tests: **113 Python tests pass**, **3 browser tests pass** (3 runs in a row). Ruff clean, contract in sync (v1).

---

## 2. Review steps 1–3

**Speed-ups (bit-identical).** The spread step now works only on the ring of unburned cells touching the fire, with
all 8 directions batched. Crew routing and the threat map build their sparse graphs once and cut blocked edges with
weight ∞ instead of rebuilding them.
- **Proof:** 4 fire-only and 4 full env runs recorded before; every array `np.array_equal` after; old/new sub-step compared after every call for 400 min.
- **Trap found:** float64 `rate` vs float32 stored progress gave ~1e-6 differences until the new code rounded the same way.

**D1, water delays fire (team decision).** A burning cell does not burn out while any neighbour is WET, so it
smoulders. The WET cell gains no progress until it dries. So a drop buys ≈ wet time left + d/ROS. The 360 min cap and
FIREBREAK as the permanent barrier stay.
- **Tests:** wet ring delays ignition by wet + d/ROS (±2 min); smouldering is capped; a firebreak ring stops the fire for good.
- **Effect on nearest-flames** (20 seeds): value lost +1.5 %, fires out 3/20 either way. This baseline drops directly on flames, not on lines.

**Crew safety bug (found while measuring).** 4 of 40 crew-episodes ended with the crew caught. Cause: the crew
retreated straight away from the *nearest* burning cell onto an already-burning cell of another part of the fire; one
crew was cornered at the window edge.
- **Fix:** check 16 directions, reject paths crossing fire, take the end point farthest from any fire; the escape point may lie off the window (D15/D16, proposed).
- **Result:** caught 4 → 0. Two regression tests, each verified to fail under the old rule.

**Training start hours (Charbel).** 5/20 nearest-flames episodes had zero helicopter time because they started at
night (helicopters are grounded 18–06 h, starts were uniform 0–24 h). Training now starts 75 % in 08–18 h. The frozen
test and validation sets keep their own day/dusk/night mix.

**Courant 1.0 (review claim 3, measured as asked).**
- Planar head/back (FM1/FM4/FM10 × 0–12 m/s), octagon area and slow fronts give **identical** errors at 0.5 and 1.0 (worst 0.70 %).
- 12 real-terrain episodes: area within 2.3 % (mean 0.34 %); **identical with spotting off**.
- The remaining differences are burn-out timing (≤ ½ min), amplified by the spotting random stream.
- Why it works: the lead carry-over keeps the accumulator exact while a front moves ≤ 1 cell per sub-step. Adopted (proposed row).

## 3. Speed decision (review step 4)

| Benchmark (fixed: 60 frozen val scenarios, nearest-flames) | NumPy now | Budget |
|---|---|---|
| fire-only, steps/s | 1,052–1,120 | ≥ 1,000 |
| full env, decisions/s | 87.7–95.9 | ≥ 50 |
| 10 workers, decisions/s | 372.8 → **415.5** after the BLAS fix (§5) | ≥ 300 |

All budgets are met, so Numba was **held back**: CLAUDE.md allows it "only if a benchmark proves it's needed". It stays
the plan if PPO throughput turns out env-bound.

## 4. Physics review follow-ups and docs (review steps 5–6)

- **Embers only from flaming cells.** Smouldering and slow-front edge cells no longer spot. Spot fires per do-nothing episode 18.8 → 10.5; area −0.5 %.
- **Wet neighbour rule.** A wet neighbour keeps a cell smouldering only if ROS toward it is > 0.
- **Not applied, for the team:** the reviewer's per-fuel smoulder cap (e.g. grass 10 min). It conflicts with D1's 360 min cap and would stop grass → slow-forest spread.
- **Tests for claims 6–7:**
  - Same clock time + 3 h more elapsed episode time gives an identical observation (no episode clock).
  - After SB3 `DummyVecEnv` the 72nd step has `TimeLimit.truncated = True`.
  - All graph weights during an episode are NaN-free.
- **Docs:** crown "3–4×" wording fixed; 9 §16 rows marked team-accepted; L2 (grid anisotropy, ROS at target cell) added.
- **Water figures:** USFS coverage level N = N US gal/100 ft² (NWCG glossary) = N × 367 L per 900 m² cell, so ours ≈ CL 1/2. **Not verified:** the fuel-model → coverage-level table (the USFS PDFs could not be downloaded).

## 5. Phase 6 results

**ROS statistics** (300 training scenarios, do-nothing, 108,000 physics steps):

| Measure | Value |
|---|---|
| Max head ROS | **120.0 m/min** (cap; the audit had 316) |
| Median scenario max | 94.4 m/min |
| Cell p90 | 29.2 m/min |
| Cells at the cap | 0.41 % (worst scenario 30 %) |
| Steps using the max 4 sub-steps | 27.3 % |
| Scenarios with crown fire | 28 % |

**Validation baselines on `sim-v1`** (60 frozen scenarios, clean commit `57cf1d0`):
- nearest-flames − do-nothing, paired value lost **−1,369 [−2,114, −750]**, better in **97 %** of scenarios; return +1.43 [+0.82, +2.18].
- Random ≈ do-nothing (CI includes 0).
- Value lost is heavy-tailed: the worst 10 % of scenarios carry 61 % of the loss, so the harness now reports **paired** differences and per-split/per-tile summaries (review claim 8).

**Sensitivity** (nearest-flames vs do-nothing, paired value lost):

| Setting | Value lost vs do-nothing | Return gain |
|---|---|---|
| wet 15 min | −1,153 | – |
| wet 45 min | −1,347 | – |
| water 1,050/1,400 L (≈ CL 3/4) | **−661** [−1,276, −217] | +0.39 [−0.17, +1.07], not significant |

→ **The water amount is the sensitive assumption.**

**PPO throughput check** (not training; nothing kept):
- MaskablePPO, default MultiInputPolicy (29.4 M parameters, grid flattened), 10 SubprocVecEnv, RTX 4050.
- **98.2 decisions/s including learning**, 927 MiB GPU. Learning, not the env, is the bottleneck.
- Rollout buffer = 0.92 MB per observation (18.8 GB at SB3's default n_steps 2048 × 10).
- First it crashed: NumPy + SciPy each bundle OpenBLAS, which commits ~32 MB per CPU thread on Windows (1,269 MiB per process, 48 MiB single-threaded). Fixed with `src/parallel.single_threaded_workers()`.

**`sim-v1`** tagged with config_hash `018aa74ef341`. Any later physics change = new sim_version + baselines re-run.

## 6. Viewer: FIX_BRIEF Phase 7 (then superseded)

Measured first (production build, `?perf=1` overlay that sums draw calls over all render passes, switch-off flags):
- The scene drew **24.2 M triangles/frame**, ~22 M of them trees drawn twice (camera + shadow map).
- Shadows off halved the triangles; DPR, bloom and labels barely mattered.

Fixes:
- 80-triangle crowns (≤ 264 tris/tree).
- Presets Low/Medium/High with an even tree thinning budget; tree shadows on High only.
- Shadow map 4096 → 2048.
- `Scene` memoised + HUD at 4 Hz: Scene renders **0 /s** during playback (was 8–9).
- **Trap:** the first measurements ran on the **Intel iGPU** (Playwright's Chromium is a separate program; Chrome's GPU setting doesn't apply), and Chromium throttles a covered window to 1 FPS.

## 7. Viewer brief so far

**V1, the reported "crash".**
- **Charbel's description:** camera shaking and the scene seeming to freeze after rotating and pressing North up.
- **Root cause, a sign error.** Rotating the camera offset by +θ about +Y changes the azimuth to (azimuth − θ), but the code turned by −azimuth·k, so the camera turned *away* from north.
  - Measured: −50° → −73° → −107° → −159°.
  - It then shook around ±180° forever, and North-up mode never ended, fighting the mouse.
- **Fixed:** −48.5° → −31° → … → −0.1° in ~1.5 s, and it stays (`f5a169a`).
- **Also:**
  - Free navigation stays within the window + 2 km or near the helibase/reservoir it is in. It stops at the edge when pushed and eases back when far outside; fly-to and follow are unrestricted.
  - WebGL context loss shows a message.

**Browser tests** (`web/tests/smoke.spec.ts`, `@playwright/test` 1.61.1 pinned, proposed row):
- loads + plays on the GPU;
- North-up from 3 angles: never turns away, arrives < 1°, stays;
- N/E/S/W flight: stops at an edge, no errors or context loss, geometries bounded.

**V2, the RTX.** Chromium with `--force_high_performance_gpu` renders on the RTX 4050 (without it: Intel UHD). The GPU
name is in every measurement. **Before** numbers (native 2008×1427 px):

| Preset | FPS | p95 frame time | Draw calls | Triangles |
|---|---|---|---|---|
| High | 152 | 10.5 ms | **208** | 5.4 M |
| Medium | 141 | – | 180 | – |
| Low | 192 | – | 62 | – |

The FPS target (≥ 60) is met ~2.5×; **draw calls (≤ 150) are not**. 5 "before" screenshots are in `docs/audit/screens/`.

**V7/V8 so far.**
- **Drones hidden** via `header.config.drones_enabled` (free-form header metadata, not a format change).
- **The compass needle was mirrored.** A north arrow must turn by −azimuth; it turned by +azimuth, so it was right only facing exactly N or S. Verified against the projected world-north: 0–4° at 0/+57/−89/+104°.
- The HUD wind dial now turns with the camera; wind reads "18 km/h · 5.0 m/s · from NE".

## 8. Claims we most want checked

1. **Courant 1.0 equivalence.** With per-direction accumulators and lead carry-over, is the accumulator exact for any sub-step where a front moves ≤ 1 cell? Is there a non-uniform case (fuel edges, crown switching mid-minute, wet cells drying mid-step) where 1.0 is worse than 0.5?
2. **Embers only while flaming.** Physically defensible, or should smouldering cells still loft some embers?
3. **Escape off the window.** A crew outside the 3.84 km window cannot be caught (fire there isn't simulated). Acceptable for v1?
4. **Holding back Numba.** All per-env budgets are met; PPO is learning-bound (98 decisions/s). Is that the right call?
5. **Water sensitivity.** Halving nearest-flames' benefit at CL 3/4 water suggests our D4 litres favour suppression. Should v1 move toward CL 3 for pine/maquis before training?
6. **North-up and compass maths.** Azimuth = atan2(−offset.x, offset.z) with X east, Z south. Rotating the offset by +θ about +Y gives azimuth − θ, so the correction is +azimuth·k and a north arrow turns by −azimuth.

## 9. Open decisions for the team

1. **Proposed rows:**
   - crew escape (D15/D16)
   - Courant 1.0
   - embers only from flaming cells
   - `@playwright/test`
   - viewer camera areas
2. **Per-fuel smoulder cap** (reviewer suggestion vs D1's 360 min cap).
3. **PPO plan for W3:** CNN extractor, small n_steps, compact observation storage. For the training brief, not this round.

## 10. Next (VIEWER_BRIEF order)

1. **V5 continuous fire.** Episodes store a frame every sim-minute, so a per-cell arrival-time field can be built from the frames with no format change, interpolated on the GPU and drawn as a contour.
2. **V4** ground (10 m WorldCover blend, seam, outer terrain to 15 km) and **V6** villages.
3. **V3** draw calls ≤ 150 with tree level-of-detail/impostors (full-detail trees near the camera), BVH hover, heap over 3 replays.
4. **V7** unit animation, **V8** direction check (W wind → fire east; slope → upslope), **V9** FrameSource.
5. "After" screenshots + report, then FIX_BRIEF Phases 9–10, the environment completion report, and **stop**.
