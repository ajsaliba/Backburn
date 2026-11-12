# SIM-V2 acceptance: one PASS / FAIL table

**Targets:** team, 2026-10-22 (Charbel); interpretations accepted, physics exceptions and the speed budget at 192 set on
2026-10-24. **Script:** `scripts/acceptance.py` (measures only, re-uses the phase diagnostics).
**When each group must pass:** physics + pipeline: always (every PR that touches them) · speed: at the window pick (the
"Numba + window pick" step, SIMV2_BRIEF) · difficulty: end of Phase 5 (they are the Phase 5 targets) · **all rows: the sim-v2
freeze (Phase 6, Oct 31 – Nov 1)**, as PASS or ACCEPTED EXCEPTION.

```
uv sync --extra rl --extra gis --extra speed
uv run python scripts/acceptance.py --window 192      # ~8 min on the i7-13650HX; --skip-tests for quick reruns
```
Output: `experiments/<stamp>_acceptance_W<W>/results.json` (every episode) + the printed table. Commit first: the run
records the commit hash and any uncommitted change outside `experiments/` marks it "+dirty".

**Since 2026-11-12 (D168):** the training code, including `ppo_smoke.py`, was removed so the training component can be
designed from scratch. The three rows that came from the PPO run (PPO training speed, masked actions, reload identical)
keep their targets and print **NOT RUN** until the training component measures them (`training_rows` in
`scripts/acceptance.py`). The run results below are history.

## 1. The rows

| Group | Row | Target | How it is measured |
|---|---|---|---|
| physics | Every direction | slowest of 16 rays ≥ **0.95** × ellipse rate | `diag_fire_direction.direction_case`: point fire, flat, uniform fuel, no noise/spotting; FM1 + FM4 × 2 / 5 / 10 m/s; 8 grid + 8 knight rays |
| physics | Phase 0 lean | **±15°** | `phase0_lean`: chouf_01 · seed 3 · do-nothing replayed from its recording (W 128), lean of the burned area at **60 min** vs the wind + slope vector sum (the Phase 1 criterion) |
| physics | L/B | measured / Anderson (1983) within **±25 %** for **U ≤ 5 m/s** | `shape_case`: FM1 + FM4 × 2 / 5 m/s, head 60 cells out |
| physics | Caps | no cell > `caps.max_ros_m_min` (120 m/min) | `directional_ros`, every fuel, driest class, 12 m/s, 60° upslope = downwind, ×1.3 noise draw |
| physics | Smoulder | oldest BURNING cell ≤ flaming time **+ 120 min** | end of the 60 validation runs, **do-nothing** (next to a WET cell a separate 360-min cap applies, D1, so nearest-flames is not used) |
| difficulty | Do-nothing escape | **35–55 %** | 60 validation fires, chosen window |
| difficulty | Nearest escape | **15–35 %** | same fires, nearest-flames |
| difficulty | Nearest beats do-nothing | **≥ 70 %** of fires, paired | same fire + seed; "beats" = higher episode return (value lost + escape + crews + flight, i.e. the reward); ties count as not better |
| difficulty | Train mix ≈ val | do-nothing escape, **\|train − val\| ≤ 10 pts** | 60 training scenarios from the sampler (seeds 50,000–50,059) vs the 60 validation fires |
| speed | PPO training | **≥ 75 dec/s at W 192** (other windows ≥ 100) incl. learning | `ppo_smoke.py`, 20k decisions, D77 defaults (`--compact-obs --torch-threads 4 --workers 14 --n-steps 512`) |
| speed | 1 env | **≥ 30 dec/s at W 192** (other windows ≥ 50), one process | `benchmark.run_scenarios`: nearest-flames on the 60 validation fires, resets included |
| pipeline | Masked actions | **0** | the same PPO run: counted per step **before** the env's fallback could hide a bad action |
| pipeline | Reload identical | identical | the same PPO run: checkpoint save → load → identical weights + identical deterministic actions on 5 fresh steps |
| pipeline | Tests | **0 failed** | the full pytest suite |

**Our interpretations (✅ team 2026-10-24, PROJECT.md §16 D78):** lean checked at 60 min (as in Phase 1) · smoulder on do-nothing only ·
"beats" = higher episode return, ties not counted · train ≈ val means the do-nothing escape rate within 10 points, on 60
sampled training fires · "reload identical" = the PPO checkpoint (Phase S check), not an episode file.

**ACCEPTED EXCEPTION (team 2026-10-24):** every direction **0.947** and L/B **1.28** (FM4 5 m/s) are grid limits the team
accepted. The script prints ACCEPTED EXCEPTION while a row is no worse than that value and FAIL if it gets worse.
**Speed budget at 192 (team 2026-10-24, D89):** training time is accepted (overnight runs on several machines), so the
earlier rule "PPO ≥ 100 dec/s, else window 128" is replaced by PPO ≥ 75 and 1 env ≥ 30 at W 192.

## 2. Run 1: 2026-10-22 16:27, window 192 (obs 96²), commit `f564896` (clean)
Machine: i7-13650HX + RTX 4050 Laptop, Windows 11, on AC. 7.6 min. `experiments/20261022-1627_acceptance_W192`,
PPO run `experiments/20261022-1630_ppo_smoke_accept_W192`. Rows: `acceptance_run1_W192.json`.

| Group | Row | Target | Measured | Verdict |
|---|---|---|---|---|
| physics | Every direction | ≥ 0.95 | **0.947** (FM4 10 m/s, 206.6°; other cases 0.959–0.997) | **FAIL** |
| physics | Phase 0 lean (60 min) | ±15° | 10.9° | PASS |
| physics | L/B, U ≤ 5 m/s | 1 ± 0.25 | **1.28** (FM4 5 m/s: 5.55 vs 4.32; the other 3 cases 1.02–1.03) | **FAIL** |
| physics | Caps | ≤ 120 m/min | 120.0 | PASS |
| physics | Smoulder | ≤ 120 min | 111.4 | PASS |
| difficulty | Do-nothing escape | 35–55 % | 40 % | PASS |
| difficulty | Nearest escape | 15–35 % | 33 % | PASS |
| difficulty | Nearest beats do-nothing | ≥ 70 % | 73 % (44/60) | PASS |
| difficulty | Train mix ≈ val | \|Δ\| ≤ 10 pts | **63 % vs 40 %** | **FAIL** |
| speed | 1 env | ≥ 50 dec/s | **31.5** | **FAIL** |
| speed | PPO training | ≥ 100 dec/s | **83.5** (21,504 decisions in 258 s; 6.7 h per 2M) | **FAIL** |
| pipeline | Masked actions | 0 | 0 | PASS |
| pipeline | Reload identical | identical | identical | PASS |
| pipeline | Tests | 0 failed | 186 passed, 13 skipped, 3 xfailed | PASS |

**9 PASS · 5 FAIL.**

### What the FAILs mean
- **Every direction 0.947.** Not new: Phase 1 and 1b measured exactly 0.947 (`experiments/20261022-0018_diag_fire_direction_phase1b_final`);
  the reports rounded it to "0.95". Only the strongest wind (10 m/s, FM4) misses, by 0.003, on a knight ray behind the flank.
- **L/B 1.28 (FM4 at 5 m/s).** Not new either (Phase 1 table: 1.28). Fast shrub at 5 m/s is a long fire (L/B 4.3) and the grid
  makes it 28 % too long and narrow; the brief's ±25 % holds for the other three ≤ 5 m/s cases. Same grid limit as the
  3 strict-xfail tests (L/B > 4).
- **Train mix 63 % vs 40 %.** The gap is mostly the **validation tile, not the sampler**: the 20 validation fires on training
  tiles (chouf, akkar) escape **65 %** (13/20), close to the sampler's 63 %; the 40 held-out Bentael fires escape **28 %**
  (11/40). Phase 5 (scenario mix with easy/hard/extreme labels) has to make the training mix and the validation set match.
- **Speed at W 192.** PPO 83.5 dec/s (Phase 2 measured 74.9 with the same settings; laptop run-to-run drift is 15–25 %),
  1 env 31.5 (Phase 2: 41.8). Below both targets at 192 without Numba. This is the job of the Numba + window-pick step.
- For reference at **W 128** (Phase 2, not re-run here): PPO 136.3 · 1 env 69.0 · do-nothing / nearest escape 53 / 47 %
  (nearest outside 15–35 %).

## 3. Run 2 (verification, 2026-10-24 19:05, W 128, main `4f09f20`)
9 PASS / 5 FAIL: physics as run 1 (0.947, 1.28 FAIL); difficulty at 128 FAILS where 192 passes: nearest escape **47 %**,
nearest beats do-nothing **62 %**, train/val 73 / 53 %; speed passes at 128 (1 env 71.4, PPO 130.8); 190 tests passed.
`experiments/20261024-1905_acceptance_W128`. So neither window passed every row; the team picked 192 and set its speed budget.

## 4. Run 3 (after the speed step, 2026-10-24 21:27, W 192, commit `1c0d515`, clean)
i7-13650HX + RTX 4050, AC power, Windows "Best performance"; Numba on, threat map on the pooled grid (D86, D88); 6.5 min.

| Group | Check | Target | Measured | Verdict |
|---|---|---|---|---|
| physics | Every direction | ≥ 0.95 | 0.947 | **ACCEPTED EXCEPTION** |
| physics | Phase 0 lean | ±15° | 10.9° | PASS |
| physics | L/B | 1 ± 0.25 | 1.28 | **ACCEPTED EXCEPTION** |
| physics | Caps | ≤ 120 m/min | 120.0 | PASS |
| physics | Smoulder | ≤ 120 min | 111.4 | PASS |
| difficulty | Do-nothing escape | 35–55 % | 40 % | PASS |
| difficulty | Nearest escape | 15–35 % | 33 % | PASS |
| difficulty | Nearest beats do-nothing | ≥ 70 % | 77 % | PASS |
| difficulty | Train mix ≈ val | \|Δ\| ≤ 10 pts | 63 % vs 40 % | **FAIL** |
| speed | 1 env | ≥ 30 dec/s | **59.9** | PASS |
| speed | PPO training | ≥ 75 dec/s | **93.3** (2 M ≈ 6.0 h) | PASS |
| pipeline | Masked actions | 0 | 0 | PASS |
| pipeline | Reload identical | identical | identical | PASS |
| pipeline | Tests | 0 failed | 197 passed, 13 skipped, 4 xfailed | PASS |

**11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL.** `experiments/20261024-2127_acceptance_W192`. An earlier run the same evening
(`20261024-2033`, commit `d36bbdd`, first version of the pooled threat map) gave the same verdicts with 1 env 52.9, PPO 88.5.
Nearest beats do-nothing rose 73 → 77 % between run 1 and run 3: the pooled threat map changes which assets the helicopters
protect (D88).

**Still open:** train mix ≈ val (Phase 5: the held-out Bentael tile is easier than the training tiles) and, behind it, the
256² training tiles: with a 192 window every training fire starts in the central 65 × 65 cells of its tile (D89 (b)).
Rebuilding the bank at 384² is likely needed before this row can pass.

## 5. Run 4 (384² bank + test tiles, 2026-10-25 10:53, W 192, commit `c67c141`, clean)
Same table as run 3 except: train mix ≈ val **67 % vs 40 % → FAIL** (run 3: 63 %), 1 env **62.9**, PPO **107.7**, tests
199 passed / 13 skipped / 3 xfailed. Physics and val rows identical (val tiles untouched).
**11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL.** `experiments/20261025-1053_acceptance_W192`.

The rebuild did **not** close the train/val gap. `scripts/diag_train_val.py` (`experiments/20261025-1101_diag_train_val`):
the scenario inputs are matched (wind 8.2 vs 7.9 m/s, moisture, alarm, second fire); validation fires on the held-out
Bentael tile (40 of 60) escape 28 %, validation fires on the training-region tiles Chouf + Akkar (20) escape 65 %, training
fires 67 %. The gap is the validation set's tile mix, not the sampler. Proposal (`tiles384.md` §3.5): do not tune training
toward Bentael; build the Phase 6 validation set from several held-out regions; until then report the row both ways.
