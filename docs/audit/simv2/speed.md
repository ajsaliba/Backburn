# SIM-V2 "Numba + window pick": window 192, optional Numba, threat map on the pooled grid (2026-10-24)

**Branch:** `feat/simv2-speed` (from `main` @ `4f09f20`, local, not pushed) · **Machine:** i7-13650HX (14 cores) / RTX 4050
Laptop 6 GB / 16 GB, Windows 11, **AC power, Windows power mode "Best performance"** (checked before the runs)
**Contract:** v2, unchanged (W from config; this step sets W = 192) · **Tests:** 214 = 197 passed / 13 skipped / 4 strict xfail
**`config_hash`:** `3723aa4705e9` (this branch: W 192, threat pool 2) · main `adeb891a7c70` (W 128) · `sim_version` still 1
**Verdict:** acceptance at W 192 = **11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL** (training fires escape more than validation).

## 0. Starting point (verification, same day)
- `origin/main` (`4f09f20`) holds all SIM-V2 work: Antonios merged PR #18 (Phase 2 into `fix/simv2-physics-close`) and PR #19
  (`feat/simv2-phase2` into `main`) on 2026-10-22, both as **merge commits** (full history kept), then his own PRs #20–#27
  (D79 CI split, D80 Tailwind 4 build fix in `web/`, D81 security CI, D82 bot PR titles, D83–D84 project site `site/`, D85
  certifi). No changes to `src/`, `configs/` or `unreal/`; no Phase 4, baselines 4–5 or abstract MDP anywhere. D59 intact.
- Acceptance on main at **W 128** (`experiments/20261024-1905_acceptance_W128`): 9 PASS / 5 FAIL. Speed passes (1 env 71.4,
  PPO 130.8) but the difficulty rows fail (nearest escape 47 %, nearest beats do-nothing 62 %, train/val 73 / 53 %).
  At W 192 (run 1, 2026-10-22) it was the other way round: difficulty passes, speed fails (1 env 31.5, PPO 83.5).
  **Neither window passed every row.**

## 1. Team decisions (Charbel, 2026-10-24) that framed this step
1. **Window 192 / obs 96 × 96**, 6 h episodes. Training time is accepted (overnight runs on several machines), so the rule
   "192 only if PPO ≥ 100 dec/s, else 128" is replaced by a **§15 budget at 192: PPO ≥ 75 dec/s, 1 env ≥ 30**.
2. D78 (how each acceptance target is measured) accepted.
3. The two physics FAILs are **accepted grid-limit exceptions**: every direction 0.947 (target 0.95), L/B 1.28 at FM4 5 m/s
   (target ±25 %).
4. D79–D85 accepted; D80 noted as a build fix only (web contract stays v1).
5. sim-v2 freeze **Oct 31 – Nov 1**; Phases 3 and 4b only if time.
6. This step: Numba on the fire spread step + crew routing (optional, NumPy fallback, proven identical), threat map on the
   pooled grid (an observation change, measured alone), ≥ 3 alternating 20k PPO runs before/after.

## 2. What was done
1. **Window 192 by default** (`configs/scenario.yaml`, D89). `scripts/acceptance.py`: speed budgets per window
   (`SPEED_BUDGETS = {192: (30, 75)}`, others 50 / 100) and a new verdict **ACCEPTED EXCEPTION**, shown only while a physics row
   is no worse than the accepted value (0.947, 1.28); a worse value is FAIL again.
2. **Where the time went (profile before any change, W 192, 12 val fires, nearest-flames, cProfile):** of ~25 ms per decision,
   threat map ~23 %, crew route search ~20 % (SciPy Dijkstra over the whole 36,864-cell map, 5.7 ms per call), ROS field rebuild
   ~14 % (every 15 min), fire step ~15 %, `nearest_passable` ~8 % (scanned the whole map at every call), observation ~10 %.
3. **Optional Numba kernels (D86), `src/accel.py`.**
   - `front_update`: the accumulator part of `FireGrid._spread_substep` (every UNBURNED target × 16 directions with a burning
     source, knight in-between check, smoulder rule) as one compiled loop. The NumPy version moved unchanged into
     `FireGrid._front_numpy`; the burn-out bookkeeping into `_burn_out` (shared by both).
   - `route_distances`: a binary-heap Dijkstra on the truck graph that applies the "burning cell cuts the edge" rule inline
     and **stops once the goal is reached** (SciPy always searched the whole map).
   - Identical results by construction: every float operation copies NumPy's types (float32 where NumPy stays float32, e.g.
     `dt + lead` and the stored progress; float64 where NumPy promotes, e.g. rate and overshoot).
   - Optional extra `speed` (`numba>=0.62`, installed 0.68.0). `accel.enabled()` = Numba importable and `WILDFIRE_NUMBA` ≠ "0";
     worker processes inherit the variable. `cache=True` stores compiled code in `__pycache__` (~0.4 s once per process).
4. **Fixed tie rule for equal-cost truck routes (D87).** On flat ground several routes cost exactly the same, and SciPy's
   predecessor array picks one by the order of its heap, which the Numba heap cannot copy. Now the route is read back from
   the goal: step to the neighbour `u` with `dist[u] + cost(u → cell) == dist[cell]` exactly, the lowest cell index if several
   do. SciPy and Numba compute the same distances, so they return the same route. Also: `nearest_passable` caches the
   passable cells once per map (same result, no full scan).
5. **Threat map on the pooled grid (D88), `scenario.threat.pool: 2`.** The agent sees the threat at 60 m (the observation
   max-pools it), so it is computed on 2 × 2 blocks: a block burns if any cell burns; it can receive fire if any cell is
   UNBURNED or WET; wet delay = smallest wet time left (0 if a cell is dry); ROS per direction = mean over the block's cells
   with ROS > 0; edges 60 / 84.9 / 134.2 m. Repeated back to 30 m for the helicopter script (most-threatened asset = value ×
   threat). The first version was barely faster (building the pooled inputs cost ~4.4 ms); the final one caches the pooled ROS
   until the wind walk replaces the ROS field and uses strided block sums (§3.4). `pool: 1` = Phase 2 behaviour.
6. **Tools:** `scripts/check_accel.py` (plays val fires with and without Numba, compares after every physics minute, exit 1
   on any difference; also replays every route with the old SciPy rule) · `scripts/compare_threat.py` (threat 30 m vs 60 m:
   map difference, ms, outcomes) · `--threat-pool` on `ppo_smoke.py` and `benchmark.py`; reports record `numba` and
   `threat_pool`; `benchmark.py` warms up the compiled kernels before timing fire-only.
7. **Consequences of 192 handled in tests:** the mock env follows the configured window; the v1 test-set replay test runs at
   W 128 (the window the v1 sets were cut for); a strict xfail `test_every_test_scenario_fits_the_default_window` keeps the
   open test-tile problem visible (§5).

## 3. Numbers (2026-10-24, W 192, i7-13650HX + RTX 4050, AC, "Best performance")
Setups: **A** = NumPy only, threat on the 30 m grid (≈ main) · **B** = Numba, threat on 30 m · **C** = Numba, threat on 60 m.
Runs alternate A/B/C (or B/C) so that laptop drift hits every setup alike. **Between batches the same code moved ~10 %**
(B: PPO 75.7 → 83.5, 1 env 53.1 → 46.0), so only setups from the **same batch** are compared.

### 3.1 Numba = NumPy (`experiments/20261024-1944_check_accel_W192`, commit `d36bbdd`, clean)
5 long validation fires (6 h each, chosen as the nearest-flames runs with the most helicopter work):

| Val fire | Minutes | Decisions | Truck routes | Identical | Routes changed by D87 vs old rule |
|---|---|---|---|---|---|
| 12 bentael_01 | 360 | 72 | 33 | yes | 0 |
| 45 chouf_01 | 360 | 72 | 120 | yes | 0 |
| 6 bentael_01 | 360 | 72 | 50 | yes | 0 |
| 49 chouf_01 | 360 | 72 | 102 | yes | 0 |
| 22 bentael_01 (240 ha coastal fire) | 360 | 72 | 36 | yes | 0 |

"Identical" = after every physics minute the exact bytes of state, edge progress, burn age, lead, wet time and water
applied, every attribute of every unit, and at every decision the action, reward, terminated/truncated and observation hash.
Plus `tests/test_accel.py`: fire runs with wind, slope, water, firebreaks, spotting, 8 and 16 neighbours, smoulder rule on and
off; 60 routes with fire blocking the way (incl. unreachable goals); the Numba distances equal SciPy's.

### 3.2 One env and fire only (`benchmark.py --workers 1`, 60 val fires, nearest-flames, resets included)
| Batch | Setup | Fire only (steps/s, 128², big fire) | Full env (dec/s) |
|---|---|---|---|
| 1 (commit `8d17cf1`) | A | 1,031 · 1,006 · 1,026 | 41.6 · 41.0 · 41.1 (mean 41.2) |
| 1 | B | 1,693 · 1,646 · 1,649 | 53.1 · 53.1 · 53.2 (mean **53.1**, +29 %) |
| 1 | C (first pooled version) | 1,664 · 1,632 · 1,657 | 51.2 · 51.6 · 51.1 (51.3) |
| 2 (commit `1c0d515`) | B | 1,522 · 1,641 · 1,514 | 45.4 · 45.2 · 47.3 (46.0) |
| 2 | C (final) | 1,511 · 1,644 · 1,680 | 55.8 · 50.5 · 63.6 (**56.6**, +23 %) |

C plays slightly different episodes (2,148 vs 2,142 decisions) because the helicopters read the threat map.

### 3.3 PPO training (`ppo_smoke.py`, 20k decisions, D77 settings: compact obs, 4 learner threads, 14 workers, n_steps 512)
| Batch | Setup | dec/s incl. learning | Mean | Spread |
|---|---|---|---|---|
| 1 (`d36bbdd`) | A | 71.5 · 76.3 · 76.0 | 74.6 | 71.5–76.3 |
| 1 | B | 59.6 · 85.0 · 82.4 | 75.7 | 59.6–85.0 |
| 1 | C (first pooled version) | 76.2 · 88.2 · 76.2 | 80.2 | 76.2–88.2 |
| 2 (`1c0d515`) | B | 85.7 · 81.6 · 83.1 | 83.5 | 81.6–85.7 |
| 2 | C (final) | 94.0 · 88.9 · 94.0 | **92.3** | 88.9–94.0 |

0 masked actions in every run. GPU utilisation 17–21 % on average.
**Reading:** Numba made no clear difference to training (batch 1: 74.6 vs 75.7, inside the spread; the 59.6 run is an
unexplained outlier). The pooled threat map gave **+10 %** (batch 2: 83.5 → 92.3). Why Numba does not help PPO: with 14
workers the env side now delivers far more than 90 decisions/s (one env alone does 53–60), so the learner process (CNN
forward on 96 × 96 + PPO update) sets the pace. The threat change still helps because the threat map runs once per decision
inside the step the learner waits for. Cross-batch A → final C (74.6 → 92.3, +24 %) is indicative only.

### 3.4 Threat map 30 m vs 60 m, measured alone
- **Cost per call**, one process, 72 states of val fire 45: 30 m **5.7–6.1 ms** · 60 m first version 5.8 (inputs 4.3–4.6,
  Dijkstra 1.5) · 60 m final **2.9 ms** (inputs 1.2, Dijkstra 1.5; pooled ROS recomputed 1.4 ms only when the field changes).
- **Map and outcomes** (`experiments/20261024-2053_compare_threat_W192`, 60 val fires, nearest-flames, commit `1c0d515`):

| | 30 m (pool 1) | 60 m (pool 2) |
|---|---|---|
| What the agent sees: mean \|Δ\| vs the max-pooled 30 m map (cells the fire can reach) | – | **0.09** (median per-fire 95th percentile 0.31) |
| Escape rate | 33.3 % | 33.3 % (same verdict on 60/60 fires) |
| Mean value lost | 2,105 | 2,029 |
| Mean episode return | −5.54 | −5.30 |

The map is coarser (one value per 60 m block, block-mean ROS), which the agent saw anyway after max-pooling, but values
inside a block can differ by up to ~0.3 near the front. Nearest-flames does slightly better with it (helicopters choose
targets from the 60 m map).

### 3.5 Acceptance table, run 3 (`experiments/20261024-2127_acceptance_W192`, commit `1c0d515`, clean, 6.5 min)
| Group | Check | Target | Measured | Verdict |
|---|---|---|---|---|
| physics | Every direction | ≥ 0.95 | 0.947 | **ACCEPTED EXCEPTION** |
| physics | Phase 0 lean | ±15° | 10.9° | PASS |
| physics | L/B (U ≤ 5 m/s) | 1 ± 0.25 | 1.28 | **ACCEPTED EXCEPTION** |
| physics | ROS cap | ≤ 120 m/min | 120.0 | PASS |
| physics | Smoulder | ≤ 120 min | 111.4 | PASS |
| difficulty | Do-nothing escape | 35–55 % | 40 % | PASS |
| difficulty | Nearest escape | 15–35 % | 33 % | PASS |
| difficulty | Nearest beats do-nothing | ≥ 70 % | 77 % | PASS |
| difficulty | Train mix ≈ val | \|Δ\| ≤ 10 pts | 63 % vs 40 % | **FAIL** |
| speed | 1 env | ≥ 30 dec/s | 59.9 | PASS |
| speed | PPO training | ≥ 75 dec/s | 93.3 (2 M ≈ 6.0 h) | PASS |
| pipeline | Masked actions | 0 | 0 | PASS |
| pipeline | Reload identical | identical | identical | PASS |
| pipeline | Tests | 0 failed | 197 / 13 skipped / 4 xfail | PASS |

Run 1 → run 3: same physics, difficulty unchanged except nearest-beats 73 → 77 % (D88 changes helicopter targets), speed
31.5 → 59.9 and 83.5 → 93.3. An intermediate run (`20261024-2033`, `d36bbdd`, first pooled version) gave the same verdicts
with 1 env 52.9 and PPO 88.5.

## 4. Tests
- 214 tests: **197 passed**, 13 skipped (frozen C++ parity, D59), 4 strict xfail (3 × L/B > 4 grid limit, D68; 1 × the test set
  at W 192, §5). Ruff clean, contract sync OK (Python v2 vs frozen viewer v1).
- New: `tests/test_accel.py` (6), `test_pooled_threat_map_matches_the_fine_one_on_uniform_fuel`,
  `test_every_test_scenario_fits_the_default_window` (strict xfail).
- Changed: `test_units_start_at_their_bases…` (window centre from `env.size_m`, was hard-coded for 128),
  `test_a_test_scenario_replays_exactly…` (runs at W 128), mock env follows the window (was fixed at 64).

## 5. Problems found
1. 🔴 **Frozen test tiles vs W 192.** The two test tiles are 256 × 256; a 192 window around 54 of the 60 v1 test fires leaves the
   tile, so the test set cannot be replayed at 192. The frozen files were **not** touched. D73 already plans to regenerate the
   sets at the freeze; before that the test tiles must be rebuilt at 384² (as done for the validation tiles in Phase 2).
2. 🔴 **Training tiles vs W 192.** The 60 bank tiles are 256 × 256 too. A centred 192 window forces every training fire to
   start in the central 65 × 65 cells of its tile (~6 % of its area), so training sees far fewer start positions than
   intended. Likely part of the remaining FAIL (training fires escape 63 % vs validation 40 %). Phase 2 §5 item 5 already said:
   rebuild the bank at 384² if 192 is picked. Needs map data downloads and re-checking the 3 km hold-out → **ask first**.
3. **Numba alone does not raise training speed** at obs 96 (§3.3). Further env work (e.g. the ROS field, 14 % of a decision)
   would not move the PPO number either; learner-side settings would (not in scope).
4. **My errors, fixed:** `benchmark.py` lacked `--threat-pool` on its command line, so the first 9 one-env runs failed
   (output was filtered; rerun, not used anywhere). The first Numba fire-only number (521 steps/s) included the one-time
   ~0.4 s load of the compiled code; `bench_fire` now warms up first. The first pooled threat map was not faster (§3.4).
5. Laptop drift between batches (~10 %): only same-batch comparisons are reported as effects.

## 6. Decisions (PROJECT.md §16)
| Row | What | Status |
|---|---|---|
| Speed step decisions | window 192, budget 75 / 30 at 192, D78, exceptions, D79–D85 (+ D80 note), freeze Oct 31 – Nov 1 | ✅ team 2026-10-24 |
| D89 | window 192 default, per-window budgets; facts (a) test tiles, (b) training tiles | ✅ team (window) · (a), (b) open |
| D86 | optional Numba kernels, identical results | ✅ team 2026-10-25 |
| D87 | fixed tie rule for equal-cost truck routes | ✅ team 2026-10-25 |
| D88 | threat map on the pooled grid (observation change) | ✅ team 2026-10-25 |

**For the team:** (1) accept D86–D88? (2) when to rebuild the bank + test tiles at 384² (downloads, hold-out re-screen)?
(3) push `feat/simv2-speed` (you open the PR into `main`)? (4) create tag `python-sim-v2.0.0-alpha.2` on `146bb02`?

**Answers (team, 2026-10-25):** (1) D86–D88 accepted; (2) rebuild now, branch `feat/simv2-tiles384` (report `docs/audit/simv2/tiles384.md` there); (3) push approved; (4) tag approved (pushing the tag needs a separate OK).

## 7. Schedule
This step took one day (Oct 24) including the verification. Remaining before the freeze: Phase 4 (2–3 days), Phase 5
(1–1.5 days) and Phase 6 (0.5–1 day) → **Oct 31 – Nov 1 holds only if the 384² tile rebuild fits inside Phase 5/6** (about half
a day of building plus the hold-out check, if the source data downloads work). Phases 3 and 4b only if time.

## 8. Docs (each checked)
| Doc | State |
|---|---|
| `PROJECT.md` (header, §5 note, §13, §15, §16) | ✅ updated |
| `CLAUDE.md` (budget at 192, code map `src/accel.py`, setup `--extra speed`) | ✅ updated |
| `docs/audit/simv2/ACCEPTANCE.md` (exceptions, budgets, runs 2 and 3) | ✅ updated |
| `docs/audit/SIMV2_BRIEF.md` (S14 outcome, step outcome, freeze date, Phase 6 test tiles) | ✅ updated |
| `docs/log/STATUS.md`, `WORKLOG.md`, `docs/JOURNAL.md`, `docs/REPORT_NOTES.md` | ✅ updated |
| `README.md` (version table + real config hashes, status, setup, scripts, test count) | ✅ updated |
| `docs/releases/python-sim-v2.0.0-alpha.2.md` (new), releases `README.md`, alpha.1 (0.947 note) | ✅ updated (tag not created) |
| `docs/ARCHITECTURE.md`, `USER_GUIDE.md`, `how-env-works.md`, `how-fire-works.md`, `how-units-work.md`, `how-eval-works.md`, `knowledge/README.md` | ✅ updated |
| `docs/knowledge/assumptions.md` (window row, threat grid row), `implementation-decisions.md` (D86–D89) | ✅ updated |
| `.claude/skills/contract-change/SKILL.md` (freeze date) | ✅ updated |
| `site/shared/content.ts` | ⚠️ not edited (Antonios' area): says W2 "done" (baselines 4–5 / MDP not started), W3 from Oct 26 |
| `web/` | not needed (frozen viewer, contract v1) |

## 9. Git (local, not pushed)
`99e5113` W 128 verification run · `fbeaa36` Numba kernels + route tie rule · `d36bbdd` window 192, pooled threat map, budgets ·
`8d17cf1` benchmark fix · `1c0d515` faster pooled threat map · `e1aaa7c` experiment folders (speed runs, 127 files) ·
`626e351` docs pass · + this report. Every measurement ran on a clean commit (`commit.txt` without "+dirty").
