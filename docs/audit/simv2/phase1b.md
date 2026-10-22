# SIM-V2 Phase 1b: close the physics (2026-10-21/22)

**Branch:** `fix/simv2-physics-close` (off `main` @ `5038707`) · **Machine:** i7-13650HX / RTX 4050 / 16 GB, Windows 11, on AC power
**Commits:** `479f95f` smoulder rule X = 120 · `88c7a30` float32 ROS · `5027538` steps 4–6 · (docs commit after this file)
**Config hash:** `bbab7d2615a6` (Phase 1) → **`9732ab8839b3`** (end of Phase 1b; the first `phase1b_final_*` figures showed `dac175f460b0` because the figure script overrode X with the float 120.0 — same physics; regenerated 2026-10-22 with X from the config, titles now show `9732ab8839b3`) · `sim_version` stays 1 until the Phase 6 freeze.

## 1. What was done
1. **Target-fuel smoulder rule (D67, team X = 120).** A burning cell keeps burning for a front into a neighbour only if
   that front arrives at most 120 min after the cell's own flaming time. Slower fronts are abandoned, so a cell burns
   at most flaming time + 120 min instead of up to 6 h. `fire.spread.max_front_wait_min`, `src/fire/spread.py` burn-out.
2. **float32 ROS field.** The 16-direction ellipse expansion in `directional_ros` now runs in float32. It was float64
   and then cast to float32. Per-cell physics stays float64.
3. **L/B > 4 accepted as a stated limitation (D68):** PROJECT.md §8.1 L3, implementation-decisions L2/L3, xfail reasons.
4. **Training scenarios match the validation mix (D69):** a second fire 32 % of the time, a wind shift 18 % of the
   time, start hours 1/3 by day (53 % outside 06–18; the validation set has 52 %).
5. **Long-range spotting from crown cells (D70):** 2–20 cells (600 m); surface cells keep 2–5.
6. **Docs sync** of everything in §9 of the 2026-10-21 sync report, plus STATUS, WORKLOG, JOURNAL and REPORT_NOTES.

## 2. Numbers

### 2.1 Smoulder rule: sweep on the 60 validation fires (`scripts/diag_smoulder.py`)
Clean run: `experiments/20261021-2300_diag_smoulder_phase1b_clean` (commit `479f95f`). X = 60/240 come from
`20261021-2246_…_sweep`: same code, but that run's commit file says "+dirty".

| X | Policy | Cells BURNING at end (mean) | Fires out before 6 h | Burned ha mean / median | Edge reach | Oldest cell past flaming |
|---|---|---|---|---|---|---|
| off (Phase 1) | do-nothing | 577 | 0 | 233 / 120 | 48 % | 358 min |
| off | nearest | 438 | 20 | 202 / 92 | 42 % | 358 |
| 60 | do-nothing | 122 | 4 | 207 / 97 | 48 % | 58 |
| **120 (picked)** | do-nothing | **214** | 1 | **223 / 116** | 48 % | 114 |
| 120 | nearest | 171 | 21 | 198 / 83 | 42 % | 148* |
| 240 | do-nothing | 333 | 0 | 230 / 119 | 50 % | 226 |

\* Next to water: smouldering beside a WET cell (D1) is a separate rule, capped only by the 360-min cap.

**Side effect, measured and tested.** A front slower than 30 m per (flaming time + 120) min is abandoned. In
practice that means backing fire in dry or moderate **timber against a wind of 2 m/s or more** (189–356 min per cell)
and **calm village-to-village creep** (282+ min per cell). Grass and maquis are never affected. The test
`test_default_x_abandons_timber_backing_against_wind_but_not_grass` keeps this visible.

### 2.2 Speed (float32), alternating runs, 2026-10-22, i7-13650HX on AC
Each version ran from its own git worktree with its own `uv` environment.

| | Before `479f95f` (3 runs) | After `88c7a30` (3 runs) | Budget |
|---|---|---|---|
| ROS rebuild (`directional_ros`, one call) | 7.87 ms | **5.37 ms (−32 %)** | – |
| Fire only, steps/s | 1,022 / 1,002 / 1,063 → 1,029 | 1,004 / 1,058 / 1,071 → **1,044** | ≥ 1,000 ✅ |
| Full env, 1 process, decisions/s | 66.6 / 66.4 / 69.9 → 67.6 | 70.5 / 75.6 / 74.6 → **73.6 (+9 %)** | ≥ 50 ✅ |
| 10 workers, `benchmark.py` (total ÷ slowest worker) | 267.8 / 248.6 / 283.1 → 266.5 ± 17 | 274.5 / 319.7 / 251.6 → **281.9 ± 35** | ≥ 300 ❌ |
| 10 workers, counted per busy worker (one run) | – | **323.5** | ≥ 300 ✅ |

Behaviour-neutral proof: `diag_fire_direction.py` before (`20261021-2359_…_before_f32`) and after
(`20261022-0001_…_after_f32`) agree on every stored value except one rounding digit (FM4 10 m/s L/B ratio 2.63 → 2.62,
i.e. 21.00 / 8.00 = 2.625). ROS values change by at most 7 × 10⁻⁶ relative.

**Why the two 10-worker numbers differ.** The 60 validation scenarios are split 6 per worker, and the workers end up
with 194 to 432 decisions (some fires go out early). `benchmark.py` divides all decisions by the **slowest** worker's
time, so workers that finished early count as idle. In training, `SubprocVecEnv` workers start a new episode right
away and never sit idle. Counted that way (Σ dᵢ/tᵢ), the same run gives 324. The real check is Phase S.

### 2.3 End of Phase 1b, all changes (`5027538`, X = 120 + crown spotting)
`experiments/20261022-0017_diag_smoulder_phase1b_final`, `20261022-0018_diag_fire_direction_phase1b_final`

| Measure | Phase 1 (`c22181e`) | End of Phase 1b |
|---|---|---|
| Cells BURNING at 6 h, val do-nothing (mean) | 577 | **217** |
| Fires out before 6 h, do-nothing / nearest | 0 / 20 | 1 / 21 |
| Burned ha mean, do-nothing / nearest | 233 / 202 | 228 / 203 |
| Edge reach, do-nothing / nearest | 48 % / 42 % | 50 % / 45 % (crown embers fly farther) |
| Phase 0 lean at 60 min (expected 10.8°) | 20.9° | 20.9° ✅ |
| Every compass direction / ellipse rate | ≥ 0.95 | ≥ 0.95 ✅ |
| L/B vs Anderson FM1 10 m/s / FM4 10 m/s | 1.71 / 2.63 | 1.71 / 2.62 (accepted limitation) |

### 2.4 The 3 sync runs (do-nothing; burned ha at 360 min / village cells burned / cells BURNING at 360 min)
| Run | Phase 1 | X = 60 | X = 120 | X = 240 | **End of 1b** |
|---|---|---|---|---|---|
| Phase 0 chouf_01 s3 | 179 / 16 / 626 | 171 / 0 / 126 | 177 / 5 / 189 | 179 / 16 / 324 | **177 / 5 / 189** |
| Strong wind val_bentael_01_03 | 487 / 23 / 478 | 447 / 12 / 278 | 466 / 13 / 342 | 487 / 24 / 387 | **470 / 13 / 365** |
| Village val_bentael_01_18 | 1,128 / 1,219 / 1,265 | 1,082 / 732 / 476 | 1,121 / 1,166 / 661 | 1,125 / 1,213 / 760 | **1,116 / 1,196 / 634** |

Images: `phase1b_X{off,60,120,240}_*.png` (sweep) and `phase1b_final_*.png` (end of Phase 1b). The village run's
60-min area grows 135 → 204 ha with crown spotting (very dry, 11 m/s, forest crowning).

## 3. Tests
**181 passed · 13 skipped (C++ parity, D59) · 3 xfailed (L/B > 4, accepted) · 0 failed.** `ruff check` clean, contract in sync.
New tests:
- `tests/test_smoulder_rule.py` (11): forest still entered at 5 m/s; a village still burns at 10 m/s; no cell past
  flaming time + X over 6 h (×3 X values each); "off" = the Phase 1 rule; the default X abandons timber backing but
  not grass.
- `test_only_crown_cells_spot_far`.
- `test_training_mix_matches_the_validation_set` and `test_training_mix_draws_do_not_move_the_other_draws`.

Changed tests:
- 3 mechanism tests (planar backing speed, slow fronts, per-fuel cap) run with the rule off (`MECHANISM`).
- The wind-shift test sets `prob: 1.0`.
- The start-hour test was renamed to `test_training_start_hours_follow_day_prob`.

## 4. Problems found and fixed
- **Smoulder rule v1 chained.** Measured "from now", staggered fronts kept a source alive 340 min past flaming. The
  new test caught it; the rule now counts from the flaming time.
- **Mechanism tests broke under X = 120.** They test the accumulator, not the burn-out policy, so they run with the
  rule off. The real side effect (timber backing) is now its own test.
- **Benchmarks on battery** ran about 3× slow (386 steps/s); discarded, and the laptop was plugged in.
- **The first alternating benchmark was contaminated.** The loop swapped files in the working tree while I edited
  `spread.py`. A worktree attempt still imported the main tree through the editable install's import hook. Fixed with
  one worktree + one `uv` environment per version, checked by printing the imported file path.
- **Phase 0 replay vs the new training mix.** The new start-hour numbers change the main generator's values, and
  second-fire/shift draws would move every later draw. Fixed: the mix draws use their own generator, and
  `phase0_lean` pins the sim-v1 mix. The figure script needed the same pin (a first image showed 87 ha, not 177).
- **Test-count noise.** The crown spotting test had too few throws (20 landings, needed > 20); now 20,000 tries.

## 5. Decisions for the team
1. **10-worker throughput.** (a) Accept the env as meeting the budget on the busy-worker count (324) and let
   Phase S's real PPO number decide. (b) Change `benchmark.py` to report both numbers. (c) Numba for the spread step
   (0.5–1 day, needs your OK). **Recommendation: (a) + (b).** Phase S measures what actually matters; Numba only if
   PPO training is env-bound below 300.
2. **Timber backing against wind is now abandoned (D67 side effect).** (a) Accept it and state it (backing fires in
   timber are slow and are usually mopped up). (b) Make X per target fuel, e.g. forest 240 (one more config number +
   tests, about 1 h). **Recommendation: (a)**; burned area changed only −4 % and villages still burn.
3. **Edge reach rose to 50 %** with crown spotting. Nothing to decide now; Phase 2 (bigger window) is the fix.

**Decided by the team 2026-10-22:** (1) **(a) + (b)**, no Numba: `benchmark.py` now prints both numbers, and Phase S's
real training speed decides (see `phaseS.md`). (2) **(a)**: accepted and stated as limitation L5 (PROJECT.md §8.1, D67
text, REPORT_NOTES §9). The figure titles were regenerated with the real config hash `9732ab8839b3`
(`scripts/figure_phase1b.py` reads X from the config).

## 6. Schedule
**On time** for the Oct 28 freeze. Phase 1b took about one evening, as planned. Phase S next, then Phase 2 (Oct 22–23).

## 7. Docs updated
- `PROJECT.md`: §5.3 spread/spotting/wind text, §8.1 L2 + new L3, §15 speeds, §16 rows D67–D70 ✅ team, D60–D64 ✅,
  open-questions row closed.
- `docs/knowledge/assumptions.md`: smoulder X, spotting, start hour, training mix.
- `docs/knowledge/implementation-decisions.md`: D67, D69, D70, L2, L3.
- `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`, `docs/REPORT_NOTES.md`, `docs/how-env-works.md`, `docs/how-unreal-works.md`.
- `README.md` (test count), `src/fire/CLAUDE.md`, `src/env/CLAUDE.md`.
- `docs/log/STATUS.md`, `docs/log/WORKLOG.md`, `docs/JOURNAL.md`.

## 8. Git
Branch `fix/simv2-physics-close`, 4 commits on top of `main` (3 code + 1 docs). **Nothing pushed.**
