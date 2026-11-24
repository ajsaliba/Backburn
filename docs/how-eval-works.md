# How evaluation works (`src/baselines/`, `src/eval/`, `src/experiments.py`, `scripts/`)

**Purpose.** Play every policy on the same frozen list of scenarios, then report mean ± 95 % CI and the paired
difference to a reference policy. Every run is saved with its config, seed, git commit and simulator version.

```
configs/val_set.yaml  (60 frozen scenarios)  ─┐
configs/test_set.yaml (60, needs --final)     ─┤
                                              ▼
  src/eval/run_set.py  evaluate()  ── for each scenario spec, for each policy:
        │                                 WildfireEnv(split).reset(seed=spec.sim_seed, options={"spec": spec})
        │   policy(obs, mask, fleet, rng) ◄── get_policy(name) (src/policies.py, D164): a registered baseline, or <loader>:<path> for a trained model
        ▼
  rows (one per policy × scenario) ─► summarize()          ─► summary.csv  (all · per split · per tile)
                                   ─► paired_differences() ─► paired.csv   (policy − reference, per scenario)
                                   ─► plot_summary()       ─► value_lost.png
  src/experiments.py new_run_dir() ─► experiments/<YYYYMMDD-HHMM>_eval_<set>[_override]/
                                        config.yaml · seed.txt · commit.txt · sim.txt · [overrides.txt]
```

## 1. Baselines 1–4 — `src/baselines/simple.py`, `line_ahead.py`
Every baseline has the agent's interface: `policy(obs, mask, fleet, rng) -> int64[2 × len(fleet)]`, i.e. one
`(sector, mode)` pair per unit slot. It sees only the observation and the action mask, like the agent, so the
comparison is fair: no baseline reads hidden simulator state.

| Baseline | Sector | Mode | Why it exists |
|---|---|---|---|
| `do_nothing` | 0 (ignored) | stand down: heli HOLD, crew RETREAT, drone RETURN | lower bound; shows how bad the fire is on its own |
| `random_policy` | uniform 0–63 | uniform over the **allowed** modes | "is the agent better than noise?" |
| `nearest_flames` | sector of the burning cell nearest the unit (drones: the sector with most burning cells) | heli DROP, crew ATTACK, drone SCAN | the simple rule a dispatcher might use |
| `line_ahead` (D146) | hand crews: the sector ahead of the head (±60°, nearest its axis) the fire reaches no sooner than travel 30 + first cut 30 + margin 20 min, plus its two neighbours across the head · engines: burning flank sectors, left/right in turn · helicopters: 2 on the head sector, 1 on the burning sector nearest the line · drones: most burning | hand crew LINE, engine ATTACK, heli DROP, drone SCAN | the doctrine tactic (anchor, flank, line ahead); also the BC teacher |

**`line_ahead` in more detail** (`src/baselines/line_ahead.py`, numbers in `configs/baselines.yaml`). The threat map
(channel 9) is the fire's arrival time: arrival = (1 − threat) × 360 min. The head direction is the mean offset, from
the fire's centre, of the unburned blocks the fire reaches within 60 min (wind and slope already in it); downwind if
there are none. A crew keeps the LINE it is cutting while the fire is still ≥ 15 min from that sector (the units script
treats a repeated order as "keep doing it"), and an engine keeps a burning flank sector (a new nozzle costs set-up).
Empty slots of the episode's fleet get sector 0 + no-op. It never reads hidden state; the flame-length limits are the
units' own (D139).

**How masks are used.** The flat mask holds, per slot, 64 sector bits then that unit type's mode bits.
`_mode_mask()` cuts out one slot's mode bits. `_pick(mode, allowed, fallback)` uses the wanted mode if it is
allowed, else the fallback (the stand-down mode), else the first allowed mode. A baseline therefore never
sends an impossible action (e.g. DROP with an empty bucket, or any flight at night).
`nearest_flames` reads unit positions from `obs["vec"]` (x, y as fractions of the map) and falls back to
`do_nothing` when no burning cell is visible. Stand-down modes ignore the sector, so `do_nothing` sends 0.

**Abstract-MDP strategies (D224, `src/baselines/_strategies.py`).** The abstract MDP (`src/agents/_mdp.py`,
[how-training-works](how-training-works.md)) does not choose sectors. Each decision it picks one of 5 rule
**strategies**. Three are existing baselines (`do_nothing`, `nearest`, `line_ahead`). Two are registered for it here:
- `nearest_air`: helicopters go to the nearest flames, engines and hand crews stand down ("air attack only");
- `nearest_ground`: engines and hand crews go to the nearest flames, helicopters hold ("ground attack only").

In both, drones always scout. Each one is `nearest_flames` for some unit types and `do_nothing` for the rest, chosen
per action slot. They register after baselines 1–4, so the baseline numbering in tables stays the same. Their function
names are private, so DOCTRINE's interface is unchanged. They are building blocks of the abstract MDP, not baselines
in their own right.

`run_episode(env, policy, seed)` plays one *sampled* scenario (used by scripts); the harness uses `run_one()`
instead because it replays an *explicit* frozen spec.

## 2. Frozen scenario sets
`configs/val_set.yaml` and `configs/test_set.yaml` (both v1, generated 2026-10-14 by
`scripts/make_scenario_set.py --seed 20261014`) list each scenario explicitly: tile, window centre, ignitions,
start hour, wind (+ shift), moisture, fleet, helibase, station, alarm and turnout delays, and `sim_seed`.

| Set | n | Tiles | Use |
|---|---|---|---|
| val | 60 | 40 on `bentael_01` (held-out tile) + 10 `chouf_01` + 10 `akkar_01` (training tiles) | tuning, early stopping, diagnostics |
| test | 60 | `damour_test`, `horsh_ehden_test` (2 held-out regions) | final report only |
| val-v2 | 60 | same scenarios as val, Phase 5 weather (D218) | Phase 5 tuning, eval during training |
| test-v2 | 60 | same scenarios as test, Phase 5 weather (D218) | final report only |

The v2 sets (`configs/val_v2_set.yaml`, `configs/test_v2_set.yaml`, tag `test-set-v2`) come from the v1 sets through
`scripts/make_scenario_set_v2.py`. Each has one fire, a mean wind ≤ 20 km/h, no wind shift, and `very_dry` becomes
`dry`. Details are in [how-maps-work](how-maps-work.md) §5. The v1 sets remain the "hard" sets.

**Why explicit specs and not just seeds.** A seed only reproduces a scenario if the sampler code never
changes. A written spec replays the same fire even after the sampler is edited.
**Why frozen.** The test set is a final exam. If we look at test results while choosing hyperparameters,
we fit the test set and the reported number becomes optimistic. The guard hook blocks edits to both files,
and `run_set.py --set test` stops with an error unless `--final` is given (`tests/test_eval.py`).

## 3. The harness — `src/eval/run_set.py`
```
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest
uv run python -m src.eval.run_set --set val --config fire.wet.duration_min=15      # sensitivity run
uv run python -m src.eval.run_set --set test --final --policies ...                # final report only
```
- **`load_set(name)`** reads the scenario list.
- **`run_one(env, policy, spec)`** resets with `seed=spec["sim_seed"]` and the spec, plays to the end, and
  returns one metric row: `episode_return, value_lost, burned_ha, escaped, fire_out, minutes, water_used_L,
  flight_min, crews_caught, burning_at_cutoff_ha, value_at_risk_at_cutoff, contained, growth_last_hour_ha`.
  **`contained`** (D146): not escaped, and the burned area grew by ≤ `evaluation.contained_growth_ha` (1 ha) in the
  last hour of the episode, or the fire went out. The policy's own RNG is also seeded
  with `sim_seed`, so even the random baseline gives the same numbers on every run.
- **`evaluate()`** builds one env per tile split (the env replays a spec only in its tile's split), runs every
  policy on every scenario, and writes the CSVs and the plot. `extra_policies={name: fn}` adds policies that are
  not baselines (same signature `fn(obs, masks, fleet, rng) -> action`) and `label` is added to the folder name; a
  trained model normally comes through `get_policy("<loader>:<path>")` instead (D164; `ppo:experiments/<run>/model` since D207).
- **`--workers N`** plays the scenarios in a process pool (same rows, same order); 60 × 3 policies take ~2 min with 8.
- **`bootstrap_ci(values)`** returns (mean, 2.5th, 97.5th percentile) of 2,000 resampled means (seed 0).
- **`summarize()`** gives mean ± CI per policy for `all`, per `split:*` and per `tile:*`.
  Why per group: the val set mixes held-out and training-tile scenarios, and the test set has only 2 regions;
  one CI over everything hides differences between regions (review 2026-10-15, claim 8).
- **`paired_differences()`** subtracts the **first** listed policy (default `do_nothing`) scenario by
  scenario for `episode_return`, `value_lost`, `burned_ha`; reports mean, CI, `share_better`, `share_equal`.
- **`parse_overrides()`** turns `fire.wet.duration_min=15` into a nested dict (values parsed as YAML, so
  `{grass: 1050, ...}` works), merged into the config. The override is also put in the folder name
  (`_duration_min15`) and written to `overrides.txt`.

### Equations
Episode return (frozen reward, `configs/reward.yaml`, value units / V_norm, dimensionless):

    G = Σ_t r_t,   r_t = −(Σ value(newly burned) + C_crew·crews_caught + c_fly·flight_min − B_out·fire_out + C_escape·escaped) / V_norm

**Escape rate** (contract v2) is a main metric: share of episodes in which the fire reached the window border (initial
attack failed). `summary.csv` reports it per group and `paired.csv` gives `escaped` differences against the reference.
Phase 2 baselines (val, W 128): escape 53 / 52 / 47 % for do-nothing / random / nearest; nearest − do-nothing
−7 points [−17, +2], value lost −512 [−1,211, −78] (`experiments/20261022-1327_eval_val_cells128`; W 192: 40 / 40 / 33 %).

with V_norm = 1,000, C_crew = 5,000, c_fly = 1 per heli-minute, B_out = 500. The harness sums r without γ:
the report shows real losses, γ = 0.99 only matters for learning.

Percentile bootstrap (Efron & Tibshirani 1993): from n values draw n with replacement, take the mean,
repeat B = 2,000 times; the CI is the 2.5th and 97.5th percentile of those means. It assumes no normal
distribution, which matters because value lost is heavy-tailed.

Paired difference for policy P vs reference R on scenario i: `d_i = metric_P(i) − metric_R(i)`; report
`mean(d)` with the bootstrap CI of `d`. For value lost, negative = P saves value.

### Worked example (real rows, `experiments/20261015-1034_eval_val/episodes.csv`)
Rewards first. On `val_bentael_01_00`, nearest-flames puts the fire out with 0 value lost and 35 helicopter
flight minutes: G = −(0 + 0 + 1·35 − 500)/1000 = **+0.465**, as in the CSV. Do-nothing loses 143.8 value
units: G = −143.8/1000 = −0.144.

Paired difference on the first five val scenarios (value lost, value units):

| Scenario | do_nothing | nearest | d = nearest − do_nothing |
|---|---|---|---|
| val_bentael_01_00 | 143.8 | 0 | −143.8 |
| val_bentael_01_01 | 73.0 | 0 | −73.0 |
| val_bentael_01_02 | 418.3 | 0 | −418.3 |
| val_bentael_01_03 | 4,497.7 | 0 | −4,497.7 |
| val_bentael_01_04 | 195.3 | 144.1 | −51.2 |
| mean | 1,065.6 | 28.8 | **−1,036.8** (better in 5/5) |

Two bootstrap resamples of the five d's show why the CI is wide: `[−73, −73, −418.3, −51.2, −4,497.7]` has
mean −1,022.6; `[−143.8, −51.2, −73, −51.2, −418.3]` has mean −147.5. Whether scenario 03 is drawn decides
the result. Now the full 60 scenarios: the separate CIs **overlap** (do-nothing 7,124 [3,884, 10,739],
nearest 5,755 [2,819, 9,137]), yet the paired difference is −1,369 [−2,114, −750] and nearest is better in
97 % of scenarios. Pairing removes the scenario-to-scenario spread (the worst 10 % of val scenarios carry
~60 % of the loss), leaving only the policy effect.

## 4. Results on file: baselines 1–3, sim-v1, val set
Run `experiments/20261015-1034_eval_val/` · sim_version 1 · config_hash `018aa74ef341` · commit
`57cf1d0` (clean) · n = 60 · mean [95 % CI].

| Policy | Return | Value lost | Burned ha | Fires out |
|---|---|---|---|---|
| do_nothing | −7.12 [−10.74, −3.88] | 7,124 [3,884, 10,739] | 177 [122, 236] | 0 % |
| random | −7.18 [−10.69, −3.98] | 7,028 [3,844, 10,533] | 177 [122, 235] | 0 % |
| nearest | −5.69 [−9.06, −2.68] | 5,755 [2,819, 9,137] | 146 [92, 206] | 42 % [30, 55] |

| Paired vs do_nothing | Value lost | Return | Better / equal |
|---|---|---|---|
| random | −95 [−289, +73] | −0.05 [−0.22, +0.14] | value: 30 % / 53 % |
| nearest | −1,369 [−2,114, −750] | +1.43 [+0.82, +2.18] | value: 97 % / 2 % |

Held-out Bentael only (n = 40): value lost do-nothing 7,724 vs nearest 6,014; nearest puts out 52.5 % there
vs 20 % on the training tiles. Sensitivity (nearest − do-nothing, value lost, same folder stamp):
wet 15 min −1,153 [−1,871, −552] · wet 45 min −1,347 [−2,122, −718] · extinguish 1,050/1,400 L
−661 [−1,276, −217]. The water amount is the sensitive assumption; wet duration barely matters.
No RL results exist yet (scope rule 2026-10-15); when they come, they go in this table next to these rows.

## 5. Run folders — `src/experiments.py`
`new_run_dir(name, cfg, seed)` creates `experiments/<YYYYMMDD-HHMM>_<name>/` with `config.yaml` (the merged
config actually used), `seed.txt`, `commit.txt` and `sim.txt` (`sim_version` + `config_hash`). `git_commit()`
appends **`+dirty`** if `git status` shows uncommitted changes, because a result from uncommitted code cannot
be reproduced from the hash. `experiments/` itself is excluded from that check: otherwise two parallel runs
marked each other dirty. `mkdir(exist_ok=False)` refuses to overwrite an existing folder.
Folders today: `20261015-1034_eval_val` (+ `_duration_min15`, `_duration_min45`,
`_extinguish_Lgrass1050shr`), `20261015-2357_realism_direction`, `20261015-2357_realism_islands`,
`20261015-2358_realism_val`. Checkpoints and TensorBoard logs are gitignored.

## 6. Parallel workers — `src/parallel.py`
Owned by AFTERBURNER (D168). Used by `run_set --workers`, `acceptance.py`, `benchmark.py` and the diagnostics; the
training component must call it before starting its workers ([EXTENDING](system/EXTENDING.md) §4).

`single_threaded_workers()` sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS`, `MKL_NUM_THREADS` to 1 (unless
already set) before workers start. Measured 2026-10-15 on the i7-13650HX: NumPy and SciPy each bundle
OpenBLAS, which reserves ~32 MB per CPU thread, i.e. 1,269 MiB per process with 20 threads vs 48 MiB with one.
Ten workers hit the Windows commit limit and PPO crashed (`ArrayMemoryError`). The env works on small arrays,
so it loses nothing from one thread; aggregate throughput went 372.8 → 415.5 decisions/s.

## 7. Realism probes — `src/eval/realism.py`, `scripts/realism_audit.py`
They measure the simulator and change nothing in it. Full report: [`audit/2026-10-16-realism.md`](audit/2026-10-16-realism.md).
- **`direction`**: two synthetic episodes (flat, 10 m/s from W; no wind, 15° slope up to NE), measured from
  the recorded frames. Lean at 60 min: 89.9° (expected 90°), 44.7° (expected 45°).
- **`val`**: `ProbeEnv` (a `WildfireEnv` subclass that logs every physics minute) plays the 60 val scenarios
  with do-nothing and nearest. The lean = bearing from ignition to the centroid of the main burned component,
  compared with downwind (if φw ≥ φs) or upslope. Within ±60°: 96 % at 1 h, 95 % at 3 h.
- **`islands`**: why cells inside a perimeter are unburned (bank_28, seed 7, T+2:30): 21.7 % still
  "smouldering" (burn-out rule), 6.6 % slow-burning village.
- **Difficulty (A3)**: do-nothing puts out 0 % of fires, nearest 42 %; 43 % of fires reach the window edge;
  decisions decide the outcome in 42 % of scenarios, partly in 23 %, barely in 35 %.

![Lean angle vs phi_s/phi_w](audit/realism/lean_angles.png)
![Islands, bank_28 seed 7, do-nothing](audit/realism/islands_bank_28_r80c70k2_do_nothing_s7.png)

## 8. Speed and statistics scripts
| Script | Measures | Last result (i7-13650HX, 2026-10-15) | Budget (§15) |
|---|---|---|---|
| `scripts/benchmark.py` | fire-only steps/s; full env with nearest on the 60 val scenarios; 10-process pool | 1,120 steps/s · 95.9 dec/s · 415.5 dec/s (sim-v1 tag) | ≥ 1,000 · ≥ 50 · ≥ 300 |
| `scripts/benchmark.py` (2026-10-22, 16 directions) | same; 10 workers printed two ways: ÷ slowest worker and Σ per busy worker | 1,044 · 61.6 · 278.8 / 341.7 | ≥ 1,000 · ≥ 50 · ≥ 300 |
| PPO smoke test (Phase S, 2026-10-22; removed, D168) | MaskablePPO + `GridVecExtractor` CNN (1.43 M params), 10 `SubprocVecEnv`, GPU; masks, checkpoint, val eval | **73.5 dec/s incl. learning**, 1.5 GB GPU, 0 masked actions | ≥ 300 ❌ |
| `scripts/diag_window.py` (Phase 2) | edge reach per window size (val, do-nothing + nearest) | W 128/160/192/256: 53/42/40/35 % do-nothing | ≤ 20 % (not met) |
| `scripts/profile_env.py` (Phase 2) | ms per decision per env part, one process | 14.2 ms (W 128) · 24.5 ms (W 192) | – |
| `scripts/benchmark.py --window` (Phase 2) | as above, per window | W 128: 1,017 · 69.0 · 264.9 / 379.5 · W 192: 1,052 · 41.8 · 143.8 / 195.1 | – |
| PPO smoke test, Phase 2 settings (removed, D168) | compact obs, 4 threads, 14 workers, n_steps 512 | **W 128 / obs 64: 136.3 dec/s** (100k run 130.7) · W 192 / obs 96: 74.9 | ≥ 300 (team: measured here) |
| `scripts/acceptance.py` (2026-10-22, run 1, W 192) | the 14 acceptance rows (`docs/audit/simv2/ACCEPTANCE.md`) | **9 PASS / 5 FAIL**: direction 0.947, L/B 1.28, train/val escape 63/40 %, 1 env 31.5, PPO 83.5 | all PASS (or accepted exception) at the Oct 31 – Nov 1 freeze |
| `scripts/acceptance.py` (2026-10-24, run 3, W 192, after the speed step) | the same 14 rows | **11 PASS · 2 ACCEPTED EXCEPTION (0.947, 1.28) · 1 FAIL** (train/val escape 63/40 %); 1 env 59.9, PPO 93.3 | train mix ≈ val: Phase 5 |
| PPO throughput check (older; removed, D168) | MaskablePPO, default `MultiInputPolicy`, 10 `SubprocVecEnv`, GPU, time budget | 98.2 dec/s incl. learning, 927 MiB GPU, 29.4 M params | (≥ 300 is the env target) |
| `scripts/ros_stats.py` | head ROS per cell at reset, share at the 120 m/min cap, sub-steps used (300 training scenarios) | cell p90 29 m/min · 0.41 % capped · 27 % of steps at 4 sub-steps · crown in 28 % | – |

The benchmark uses the frozen val scenarios so the number does not depend on what a seed happens to
sample. The PPO rows are history: both PPO scripts were removed with the rest of the training code (D168). With the CNN
and the 16-direction env, a PPO round of 2,560 decisions spent ~17 s stepping envs, ~11 s in the policy forward pass
and ~9 s updating (2 M decisions ≈ 7.6 h; `docs/audit/simv2/phaseS.md`).

## Assumptions
All numbers with sources and confidence: [`knowledge/assumptions.md`](knowledge/assumptions.md). Evaluation-specific:

| Item | Value | Where | Conf. |
|---|---|---|---|
| CI method | 95 % percentile bootstrap, 2,000 resamples, seed 0 | `run_set.py` (code constant, not in `configs/`) | 🟡 |
| Reference for paired differences | first policy on the command line (default do_nothing) | `run_set.py` | – |
| Set sizes | val 60 (40 held-out + 20 training-tile), test 60 (2 regions) | `configs/*_set.yaml`, frozen | – |
| Return reported without γ | Σ r, γ only in training | `run_one()` | – |
| Lean tolerance | ±60° | `realism_audit.py LEAN_OK_DEG` (from the brief) | 🟡 |
| "Decisions matter" classes | saves ≥ 10 % / worse > 5 % value | `realism_audit.py` | 🔴 |
| Per-tile CIs at n = 10 | percentile bootstrap is too narrow for small n | `summarize()` | 🟡 |

## Questions the instructor may ask
1. *Why paired differences instead of comparing two means?* Both policies play identical scenarios. Scenario
   difficulty varies by orders of magnitude (73 vs 4,498 value lost above), so separate CIs overlap even when
   one policy wins 97 % of scenarios. The per-scenario difference cancels that shared difficulty.
2. *Why a bootstrap and not mean ± 1.96·σ/√n?* Value lost is heavy-tailed and n = 60; the normal
   approximation is poor there. The bootstrap uses the data's own distribution. Caveat: with n = 10 per tile
   it is still too narrow, so treat per-tile CIs as indicative.
3. *Random has lower value lost than do-nothing but a worse return. How?* Random sometimes drops water
   (−95 value) but pays for every flight minute (c_fly), which outweighs it. Its value CI includes 0.
4. *How do you know you did not tune on the test set?* The harness refuses `--set test` without `--final`, a
   hook blocks edits to the set file, and every run folder records config, seed and commit, so a test run
   would be visible in `experiments/`.
5. *Is nearest-flames a strong enough baseline?* No, it is baseline 3 of 6. It already puts out 42 % of val
   fires; RL must be compared with rules 4–5 and the optimization baseline 6 before any claim is made.

## Controllability gate (Batch 1 Step 4, D147) — `scripts/controllability_gate.py`
```
uv run python scripts/controllability_gate.py --workers 8      # or --from-run experiments/<val run with the 3 policies>
```
Plays do-nothing, nearest and line_ahead on the 60 val scenarios, picks the 30 **medium** ones with do-nothing only (`configs/baselines.yaml` `evaluation.medium`), and reports containment / escape / burned / crews caught with CIs; `gate.md` + `gate.csv` in the run folder. Verdict: line_ahead must contain 40–95 % (handoff). 2026-11-10: medium 30 of the val set (chosen with do-nothing only), fleet 3·4·3·3: contained do-nothing 0 % · nearest 13 % [3, 27] · line_ahead 13 % [3, 27]; escaped 30 / 27 / 27 %; burned 151 / 126 / 125 ha (`experiments/20261110-1402_eval_val_gate`) → **STOP, too hard**. The control tests of the same step are `tests/test_containment.py`.

## Baseline 4 `line_ahead`, first result (Batch 1 Step 3, 2026-11-10)
60 val scenarios, fleet 3·4·3·3, run `experiments/20261110-1355_eval_val` (commit `0d59fd1`): contained do-nothing 7 % · nearest 25 % · line_ahead 23 %; escaped 40 / 38 / 38 %; burned 124 / 110 / 105 ha; crews caught 6 / 17 / 14. Details and reading: `docs/audit/simv3/batch1_report_2026-11-12.md` §10.
