# SIM-V2 Phase 2: bigger area, escape rule, training speed (2026-10-22)

**Branch:** `feat/simv2-phase2` (from `fix/simv2-physics-close` @ `42396f8`, not merged yet) · **Machine:** i7-13650HX
(14 cores) / RTX 4050 Laptop 6 GB / 16 GB, Windows 11, AC power (another app held ~1.1 GB / ~20 % of the GPU)
**Contract:** v1 → **v2** (window W from config, 2 × 2 pooled agent grid, 8 × 8 sectors of W/8, escape) · tests 186/13/3
**Window: NOT chosen yet.** By your rule (192/96 only if its training speed is ≥ 100 dec/s) the measurement says **128/64**;
`configs/scenario.yaml` keeps `window.cells: 128` until you pick.

## 1. What was done
1. **Window by measurement (step 1).** `scripts/diag_window.py`: edge reach of the 60 validation fires for W = 128/160/192/256
   (do-nothing + nearest). The validation tiles (`bentael_01`, `chouf_01`, `akkar_01`) were rebuilt at 384² around the same
   centres so a 256 window fits; the frozen v1 specs replay in the same place of the map with a bigger frame (D73).
   **No window ≤ 256 reaches ≤ 20 %.** You decided: window AND obs size are config values (128 → 64², 192 → 96²), pick by
   training speed.
2. **Contract v2 (step 2, via /contract-change).** `src/contract.py` v2: `POOL = 2`, `obs_cells(W) = W/2`, sectors 8 × 8 of
   W/8 cells, `MAX_POOLED_CHANNELS` (burning, wet, threat, unit positions; the rest mean), new reward term `escape`, info
   `escaped`, event `escape`. The units keep the full 30 m window. The frozen web viewer (`contract.ts`) and C++ core stay at
   v1; `check_contract_sync.py` compares them against the v1 values (D72).
3. **Escape rule (your decision 2026-10-22).** Initial attack: a BURNING cell on the window border = the fire escaped →
   `terminated=True`, reward `−C_escape / V_norm` (`reward.yaml escape_penalty: 10000`, 🔴 placeholder, Phase 5 calibrates),
   `info["escaped"]`, an `escape` event in the episode file; the escape rate is a main metric of `run_set.py` (summary + paired).
   The fire-out bonus is not paid on an escape. Second fires now keep a 20-cell border margin (`ignition.border_margin_cells`),
   or they could "escape" at once (val v1: `val_akkar_01_04` starts 1 cell from the 128 border, "escapes" at minute 9).
4. **Speed work, PPO side (step 3).** `scripts/ppo_smoke.py` switches: `--window`, `--compact-obs` (uint8 binary + float16
   channels, `src/agents/compact_obs.py`; the env stays float32), `--torch-threads`, `--workers`, `--n-steps`.
   `GridVecExtractor` works for 64 and 96 grids (last stride n/32 → 8 × 8 sectors).
5. **Env profile + Numba estimate (step 4).** `scripts/profile_env.py` (ms per decision per env part, one process).
6. **End (step 5).** `benchmark.py --window` at both sizes; 100k smoke at 128/64; images of 3 val fires at both sizes.
7. **Found and fixed on the way:** the tile builder treated a failed DEM download as open sea (Bentael came out flat 0 m);
   it now stops with an error. Recorded runs replay from their header (`scenario_from_record`), not by re-sampling.

## 2. Numbers (2026-10-22, i7-13650HX + RTX 4050, AC)

### 2.1 Edge reach by window (60 val fires, physics after Phase 1b, BEFORE the escape rule) — `experiments/20261022-1115_diag_window_phase2_sweep`
| W (km) | do-nothing edge | nearest edge | Bentael only (do-nothing / nearest) | burned ha do-nothing / nearest | ms/decision* |
|---|---|---|---|---|---|
| 128 (3.84) | 53 % | 42 % | 38 / 28 % | 229 / 194 | 23 / 25 |
| 160 (4.80) | 42 % | 40 % | 30 / 28 % | 295 / 270 | 36 / 45 |
| 192 (5.76) | 40 % | 33 % | 28 / 20 % | 372 / 317 | 56 / 64 |
| 256 (7.68) | 35 % | 32 % | 25 / 20 % | 524 / 448 | 93 / 126 |

\* 10 processes in parallel (contention), so only the ratios matter. Fire extent from one W = 256 run (exact for do-nothing):
edge reach at 1 h / 3 h / 6 h = 25 / 40 / 52 % (W 128), 8 / 32 / 38 % (W 192), 2 / 25 / 35 % (W 256). The fires that reach
the edge are wind-driven runners: all 23 have 7–12 m/s wind, nearly all dry or very dry; ≤ 20 % at 6 h would need W > 256.

### 2.2 Rebuilt 384² tiles vs the old 256² tiles (inner 256²)
Elevation |Δ| mean 0.20–0.32 m (resampling); land cover differs in 164–171 cells (0.25 %); a few hydrant points moved near the
old edge (villages no longer cut). Replay check (`val_bentael_01_03`): old tile + new code do-nothing = 469.9 ha = Phase 1b
exactly; new tile 472.3 ha. Nearest on the new tile knocks this fire down at 47 min (was 449–486 ha): early knock-downs are
sensitive to small map differences (33 land-cover cells, 2 water points in the window).

### 2.3 PPO speed runs (~20k decisions each, no eval, decisions/s INCLUDING learning)
| Run | W | learner threads | workers | n_steps | compact | dec/s | 2 M decisions | folder |
|---|---|---|---|---|---|---|---|---|
| Phase S reference | 128 (obs 128²) | 14 | 10 | 256 | – | 73.5 | 7.6 h | `20261022-0945_ppo_smoke` |
| base | 192 | 14 | 10 | 256 | no | 59.8 | 9.3 h | `…1142_ppo_smoke_p2_base` |
| a compact obs | 192 | 14 | 10 | 256 | yes | 50.5 | 11.0 h | `…1148_…_a_compact` |
| b 1 thread | 192 | 1 | 10 | 256 | no | 45.6 | 12.2 h | `…1155_…_b_threads1` |
| b 2 threads | 192 | 2 | 10 | 256 | no | 62.6 | 8.9 h | `…1203_…_b_threads2` |
| b 4 threads | 192 | 4 | 10 | 256 | no | 71.5 | 7.8 h | `…1209_…_b_threads4` |
| c 12 workers | 192 | 14 | 12 | 256 | no | 74.5 | 7.5 h | `…1214_…_c_workers12` |
| c 14 workers | 192 | 14 | 14 | 256 | no | 75.5 | 7.4 h | `…1220_…_c_workers14` |
| d n_steps 512 | 192 | 14 | 10 | 512 | no | 69.3 | 8.0 h | `…1225_…_d_nsteps512` |
| d n_steps 1024 | 192 | 14 | 10 | 1024 | no | **crash**: out of memory, rollout buffer (10, 1024, 14, 96, 96) float32 = 4.92 GiB | – | (not kept) |
| base, repeat | 192 | 14 | 10 | 256 | no | 48.1 | 11.6 h | `…1237_…_base_rep` |
| b 4 threads, repeat | 192 | 4 | 10 | 256 | no | 52.1 | 10.7 h | `…1244_…_b_threads4_rep` |
| c 14 workers, repeat | 192 | 14 | 14 | 256 | no | 60.0 | 9.3 h | `…1251_…_c_workers14_rep` |
| combo float32 | 192 | 4 | 14 | 512 | no | **crash**: out of memory, (14, 512, 14, 96, 96) float32 = 3.45 GiB | – | (not kept) |
| combo compact | 192 | 4 | 14 | 512 | yes | 73.4 | 7.6 h | `…1302_…_combo_compact` |
| **size 128, run 1** | **128** | 4 | 14 | 512 | yes | **138.3** | 4.0 h | `…1308_…_size128_1` |
| **size 192, run 1** | **192** | 4 | 14 | 512 | yes | **73.8** | 7.5 h | `…1311_…_size192_1` |
| **size 128, run 2** | **128** | 4 | 14 | 512 | yes | **134.2** | 4.1 h | `…1316_…_size128_2` |
| **size 192, run 2** | **192** | 4 | 14 | 512 | yes | **76.0** | 7.3 h | `…1320_…_size192_2` |

**Reading.** Back-to-back single runs drift down 15–25 % (repeats of base / 4 threads / 14 workers: 59.8→48.1, 71.5→52.1,
75.5→60.0; laptop heating up over an hour of runs), so only the interleaved size runs are firm:
**128/64 = 136.3 dec/s (2 M ≈ 4.1 h), 192/96 = 74.9 dec/s (2 M ≈ 7.4 h)**, same settings, alternated 128-192-128-192.
Per change: 4 learner threads and more workers help; 1 thread hurts (−24 %); compact obs is not faster on its own but it
is what makes 14 workers × 512 steps fit in memory (buffer 1.4 GB instead of 3.45 GB). GPU memory 555 MiB (64²) / 981 MiB (96²),
utilisation 15–29 %: the GPU waits on the envs. Training episodes escape 69–77 % of the time with an untrained policy.

### 2.4 Full benchmark (`scripts/benchmark.py --window`, one run each)
| | W 128 / obs 64 | W 192 / obs 96 | budget |
|---|---|---|---|
| fire only | 1,017 steps/s ✅ | 1,052 ✅ | ≥ 1,000 |
| full env, 1 process | 69.0 dec/s ✅ | **41.8 ❌** | ≥ 50 |
| 10-worker pool, slowest / busy worker | 264.9 / 379.5 | 143.8 / 195.1 | env ceiling only |
| **PPO training (smoke test, §15 measure)** | **136.3 ❌ (≥ 73.5 pass ✅)** | **74.9 ❌** | ≥ 300 (target ≥ 150) |

### 2.5 Where one env decision goes (`scripts/profile_env.py`, 20 val fires, nearest, ONE process)
| part (ms per decision) | W 128 | W 192 |
|---|---|---|
| crews (incl. routing) | 3.42 | 5.76 |
| └ of which crew routing (SciPy Dijkstra) | 2.01 | 4.43 |
| threat map (SciPy Dijkstra, multi-source) | 2.96 | 6.20 |
| fire spread step | 2.95 | 3.25 |
| ROS rebuild (wind walk / moisture) | 2.11 | 4.44 |
| observation (build + 2 × 2 pool) | 1.09 | 2.28 |
| reset (spread over the episode) | 0.99 | 1.99 |
| helicopters + drones + vector + rest | 0.58 | 0.47 |
| **total (timed parts)** | **14.2** | **24.5** |

The 192/128 ratio of env cost (1.73×) matches the training-speed ratio (1.82×): **training is env-bound** at these settings.

### 2.6 Numba estimate (not implemented; your call)
Assumptions: the fire step is NumPy over active pairs → Numba 2–4×; crew routing is already C (SciPy Dijkstra), so the gain
needs a goal-directed search that stops early, ~2–4×; the rest of the crew script is Python objects (little gain).
| | W 128 | W 192 |
|---|---|---|
| saved per decision | fire 1.5–2.2 + routing 1.0–1.6 = 2.5–3.8 ms | fire 1.6–2.4 + routing 2.2–3.5 = 3.8–5.9 ms |
| env per decision | 14.2 → 10.4–11.7 ms | 24.5 → 18.6–20.7 ms |
| training (env-bound scaling) | 136 → **165–186 dec/s** | 75 → **89–99 dec/s** (still < 100) |
| effort | 0.5–1 day + parity tests | same |
Not in "fire + crews": the threat map is the largest part at 192 (6.2 ms, SciPy C). Computing it on the 2 × 2 pooled grid
(it only feeds channel 9, which is pooled anyway) would cut it ~4× without Numba; with that, 192 might reach ~110–125 dec/s.

### 2.7 Baselines with the escape rule (60 val fires, `experiments/20261022-1327_eval_val_cells{128,192}`)
| | W 128 / obs 64 | W 192 / obs 96 |
|---|---|---|
| escape rate do-nothing / random / nearest | 53 / 52 / 47 % | 40 / 40 / 33 % |
| fires out (nearest) | 35 % | 32 % |
| value lost in the window, do-nothing / nearest | 1,041 / 528 | 2,558 / 2,105 |
| return do-nothing → nearest | −6.37 → −5.26 | −6.56 → −5.54 |
| paired nearest − do-nothing: escaped | −7 pts [−17, +2] | **−7 pts [−13, −2]** |
| paired nearest − do-nothing: value lost | −512 [−1,211, −78] | −454 [−820, −51] |
| random − do-nothing | no difference | no difference |
Escapes ≤ 30 min (artefacts of v1 second fires next to the border): 3 at W 128, 1 at W 192.
The escape penalty dominates the return: C_escape = 10,000 ≈ 10× the mean in-window loss at W 128 → Phase 5 must calibrate it.

### 2.8 100k smoke run at 128/64 (`experiments/20261022-1338_ppo_smoke_p2_final_W128`, commit `2d82f8c`)
Settings: W 128 / obs 64, compact obs, 4 learner threads, 14 workers, n_steps 512, seed 0, train split.
| Check | Result |
|---|---|
| Training speed incl. learning | **130.7 dec/s** (100,352 decisions in 768 s; 2 M ≈ 4.25 h); fps 128–137 through the run |
| Masked actions | 0 ✅ · checkpoint reload: same weights, same actions ✅ |
| GPU | 555 MiB torch peak, utilisation mean 19 % (max 87 %) |
| Learning signals | explained variance 0.01 → 0.88; entropy −28.75 → −28.46 (still ~uniform); approx_kl 0.024–0.049, clip fraction 0.17–0.30 (large updates → learning brief) |
| Training episodes | 3,271, mean 30 decisions, escape 72–77 %, fire out 6–9 %, crews caught ≈ 0 |
| Val eval (`…1351_eval_val_cells128_ppo_smoke`) | PPO = do-nothing: escape 53.3 %, value lost 1,041, return −6.40 vs −6.37 (paired −0.035 [−0.057, −0.019]: its flight minutes) — as expected after 5 % of a run |

## 3. Tests
**202 tests: 186 passed · 13 skipped (C++ parity, D59) · 3 xfailed (L/B > 4) · 0 failed.** `ruff check` clean; contract
check: "contract.py (v2) and the frozen contract.ts (v1) agree on every shared value". New: contract v2 values, sector helpers for 96/128/160/192/256, 2 × 2 blocks never straddle a sector, max/mean pooling,
window must split into sectors, escape ends the episode (terminated, penalty, event, no bonus), compact obs rebuilds the grid,
second fires keep the border margin. Changed: shapes from `obs_cells`, unit tests pass the grid size, the 6 h truncation test
isolates the fire (it would now escape), Phase 0 replay rebuilt from its recording.

## 4. Problems found
- **No window ≤ 256 meets ≤ 20 % edge reach** (wind-driven runners leave any window ≤ 7.7 km within 6 h).
- **192 fails the per-env budget** (41.8 < 50 dec/s) and trains at 75 dec/s.
- **Failed DEM download = flat 0 m tile** (silent). Guarded now.
- **v1 second fires next to the border** escape at once; the training sampler and the set maker now keep a 20-cell margin;
  the frozen v1 val set keeps 5 such fires (3 instant escapes at W 128) until Phase 6 regenerates the sets.
- **Out of memory** for float32 rollouts with 1024 steps or 14 × 512 at 96² (4.9 / 3.45 GB).
- **Laptop drift** of 15–25 % over back-to-back runs; only interleaved comparisons are trustworthy.
- **Training mix escapes 69–77 %** with an untrained policy (val do-nothing: 53 % at 128): the training mix is harder than
  validation (Phase S already showed 346 vs 228 ha) → Phase 5.

## 5. Decisions for the team
1. **Window / obs: 128/64 or 192/96?** Measured: 192/96 trains at 74.9 dec/s (< your 100 threshold), fails the per-env
   budget, and Numba on fire + crews would reach ~89–99. **Recommendation: 128/64** (136 dec/s, 2 M ≈ 4.1 h), accept the
   escape rate (53 % do-nothing) as the task definition (initial attack), and revisit 192 only if Phase 5 shows the agent is
   limited by the small window. (Option: 192/96 + threat map on the pooled grid + Numba ≈ 110–125 dec/s, ~1 day of work.)
2. **Numba:** not needed at 128 to pass 73.5; it would bring 136 → ~165–186 (target 150). Recommendation: no now; reconsider
   after Phase 4/5 if the env gets slower.
3. **Speed settings** (proposed D78): compact obs + 4 learner threads + 14 workers + n_steps 512. Keep as the training default?
4. **C_escape = 10,000** is a placeholder that dominates the return (≈ 10× the in-window loss) → Phase 5.
5. **Bank tiles**: if 192 is picked, rebuild the bank at 384² (needs re-screening for the 3 km hold-out with bigger tiles).

## 6. Schedule
**About half a day over** the Oct 22–23 slot because the window rule could not be met and became a decision (your two
answers), plus the escape rule and the speed batch (~2.5 h of runs incl. repeats). Still on track for the Oct 27–28 freeze (moved to **Oct 29** by the team the same evening)
if Phase 4 (fleet/statuses, contract v2 additions) starts after your pick. Not done in Phase 2: rebuilding the bank tiles
at 384² (only needed if 192 is picked).

## 7. Images
`docs/audit/simv2/phase2_W128_*.png` and `phase2_W192_*.png`: do-nothing on `val_bentael_01_03` (strong wind),
`val_bentael_01_18` (village), `val_bentael_01_22` (escapes at 83 min in the 128 window via ember spots at the west edge; in
the 192 window it runs to the coast and stays inside for 6 h, 240 ha, 766 village cells). Phase 0 replay at 128: escapes at
244 min (119 ha). Escaped fires: red frame + "ESCAPED at t min"; the legend's 180/360-min rows then repeat the state at escape.

## 8. Docs
| Doc | Updated? |
|---|---|
| `docs/log/STATUS.md` | ✅ Phase 2 state, open decisions, traps |
| `docs/log/WORKLOG.md` | ✅ one line per commit/result |
| `docs/JOURNAL.md` | ✅ Phase 2 entry |
| `docs/REPORT_NOTES.md` | ✅ story (initial attack), MDP table (obs, reward, termination), L6, results rows, 3 lessons, 3 Q&A, speed |
| `PROJECT.md` | ✅ §5.1 map/sector, §5.5 obs + pooling, §5.6 info/reward/escape/ends, §8.1 L6, §10 cell index + escape event, §15 speeds (smoke-test measure), §16 rows: Phase S decisions ✅, D72 ✅/proposed, D73 proposed, D74 ✅ rule / C_escape proposed, D75 open, D76, D77 proposed |
| `CLAUDE.md` (repo root) | ✅ contract section → v2 (window, pooled obs, escape), budget line |
| `docs/knowledge/assumptions.md` | ✅ window, pooling, C_escape, border margin, speed settings |
| `docs/knowledge/implementation-decisions.md` | ✅ D72, D73, D74, D76, D77, L6 |
| `docs/how-env-works.md` | ✅ end flags, window, extra fires, obs pooling, reward + C_escape, recorder, speed, Q&A |
| `docs/how-eval-works.md` | ✅ escaped metric, escape-rate baselines, speed/diag table (diag_window, profile_env, benchmark --window, smoke) |
| `docs/how-maps-work.md` | ✅ W window, 384² tiles, DEM guard |
| `docs/ARCHITECTURE.md` | ✅ env/obs/reward rows, contract row, §7 measured performance |
| `docs/USER_GUIDE.md` | ✅ new commands/flags (benchmark --window, smoke switches, diag_window, profile_env, figure flags), glossary (sector, escape) |
| `README.md` | ✅ status, contract row, quick-start obs shape, test count 202 |
| `src/env/CLAUDE.md` | ✅ budget line, window/escape note |
| `docs/how-units-work.md` | not needed: behaviour unchanged; only the helpers `cell_of/on_map/sector_*` gained the grid size argument (D72) |
| `docs/how-fire-works.md`, `how-viewer-works.md`, `how-unreal-works.md`, `how-ci-works.md`, `src/fire/CLAUDE.md`, `src/units/CLAUDE.md` | not needed (not touched) |
| Sample episode for the web viewer (contract-change step 6) | **not regenerated on purpose**: the web viewer is frozen at v1 and refuses v2 episodes; Unreal reads v2 in Phase 7 |

## 9. Git
Branch `feat/simv2-phase2` (local, **not pushed**) on top of `fix/simv2-physics-close` @ `42396f8`: `f657455` contract v2 + escape
+ 384² val tiles + diag_window · `51b413d` speed switches + compact obs · `9f1c6a9` profile_env · `477848a` border margin, figure
script, run folders · `2d82f8c` benchmark --window · `6d0ec2e` docs + this report (+ this Git line). Crashed-run folders and the 256²
tile backup are outside the repo (scratchpad); the 256² tiles are in git history.

## 10. Close-out (2026-10-22 evening, after the team's answers to §5)
**Team decisions:** aim 192/96 (obs 96 × 96, 2 × 2 max-pool), 6 h episodes; final pick after a Numba speed step (192/96 if
PPO training ≥ 100 dec/s, else 128/64); Numba approved for that step only; D77 speed defaults yes; web viewer contract stays
v1; D73 OK until Phase 6; C_escape placeholder until Phase 5; freeze Oct 29. All logged in PROJECT.md §16 (✅ team).

**Acceptance table** (`ACCEPTANCE.md`, `scripts/acceptance.py`), run 1 at W 192, 2026-10-22 16:27, commit `f564896`,
i7-13650HX + RTX 4050, 7.6 min: **9 PASS / 5 FAIL**.

| Row | Measured | Verdict |
|---|---|---|
| Every direction ≥ 0.95 | 0.947 (FM4 10 m/s; unchanged since Phase 1, earlier reports rounded) | FAIL |
| Phase 0 lean ±15° | 10.9° | PASS |
| L/B ±25 %, U ≤ 5 m/s | 1.28 (FM4 5 m/s; unchanged since Phase 1) | FAIL |
| Caps ≤ 120 m/min | 120.0 | PASS |
| Smoulder ≤ flaming + 120 | 111.4 min | PASS |
| Do-nothing escape 35–55 % | 40 % | PASS |
| Nearest escape 15–35 % | 33 % | PASS |
| Nearest beats do-nothing ≥ 70 % paired | 73 % (44/60, 2 ties) | PASS |
| Train mix ≈ val (±10 pts) | 63 % vs 40 % (val on training tiles 65 %, Bentael 28 %) | FAIL |
| 1 env ≥ 50 dec/s | 31.5 | FAIL |
| PPO training ≥ 100 dec/s | 83.5 | FAIL |
| 0 masked actions | 0 | PASS |
| Reload identical | identical | PASS |
| 0 failed tests | 186 passed, 13 skipped, 3 xfailed | PASS |

**Brief:** `docs/audit/SIMV2_BRIEF.md` revised (Numba + window-pick step; Phase 4 in Python, one owner; Phase 5 sturdier
escape rule k = 1/3/5 in a 2-cell band for ≥ 10 min, easy/hard/extreme labels, C_escape calibration; freeze Oct 29).
