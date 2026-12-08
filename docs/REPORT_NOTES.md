# 📝 Report Notes: material for the final report

> **Purpose:** collect, **as we go**, everything the final report and the presentation need: what to say in each section, the
> evidence behind it, the figures to make, and what is still missing. When it's time to write, each section is mostly assembled.
>
> **How to use:** when a result, figure, decision or lesson appears, add one line under the right section with a pointer
> (commit · file · test · number with date + machine). Status: ✅ have it · 🟡 partial · ⬜ missing.

---

## 0. One-paragraph story (keep this updated)
> We trained an RL commander to dispatch helicopters and engine crews against simulated wildfires on real Lebanese terrain.
> The task is **initial attack**: keep a new fire inside its first few kilometres; a fire that reaches the edge of the
> simulated window has **escaped** and the episode ends with a penalty.
> The fire model is Rothermel's surface-fire equations on a 30 m grid, validated against published spread rates. The agent is compared
> with rule-based dispatch baselines on held-out regions of Lebanon. *(Results, 2026-12-05, one seed:)* after 72 h of
> training (behaviour cloning of the nearest-flames rule, then PPO over a wind curriculum), the commander clearly beats
> doing nothing, random dispatch and an abstract-MDP planner, but stays below the nearest-flames rule it was cloned
> from (test-v2, 60 unseen fires: −3.91 vs −3.59, paired −0.32 [−0.79, −0.04]). We report this as found and analyse why.
> *(Second test use, 2026-12-07, after fine-tuning, chosen on val:)* the final commander L1 (critic-guided lookahead over
> a fine-tuned policy) **ties** nearest-flames on test-v2 (−3.70 vs −3.59, paired −0.11 [−0.48, +0.26]) and **beats** the
> 72 h PPO (+0.21 [+0.10, +0.32]). RL plus planning reached the rule's level, not above it.

---

## 1. Introduction & motivation · ✅
- Lebanon, Oct 2019: the Chouf / Damour / Mechref fires; slow initial attack; few aircraft. → PROJECT.md §4, research report.
- Why RL: sequential decisions under uncertainty (wind, spotting), delayed consequences, trade-offs (villages vs forest, flying cost, crew safety).
- Contribution: an MDP formulation + a validated, fast simulator on real terrain + an honest comparison against strong rules.

## 2. Related work · 🟡
- Literature review 2024–2026 (research report, PROJECT.md §3). ⬜ Pick the 8–10 papers we actually cite and say how each differs.
- Fire models: Rothermel 1972; Anderson 1982 (fuel models); Anderson 1983 (length-to-breadth); Rothermel 1991 (crown); Finney (minimum travel time).

## 3. Problem formulation (MDP) · ✅
| Element | Our choice | Where |
|---|---|---|
| State / observation | 14 × W/2 × W/2 map channels (W × W window of 30 m cells pooled 2 × 2: 64² at W 128, 96² at W 192) + 85-float status vector (contract v2) | PROJECT.md §5.5 |
| Action | MultiDiscrete: per unit (sector 0–63, mode), invalid actions masked | §5.6 |
| Reward | `r = −(value burned + 5000·crews caught + 1·heli-min − 500·fire out + 10000·escaped) / 1000` (C_escape placeholder) | §5.6, `configs/reward.yaml` |
| γ, horizon | 0.99 · 72 decisions (6 h), 5 sim-min per decision | §5.1 |
| Termination vs truncation | fire out or **escaped** (a burning window-border cell) → terminated; 6 h → **truncated** (PPO bootstraps) | tests `TimeLimit.truncated`, `test_fire_on_the_window_border_escapes` |
| Why model-free | the simulator *is* a model, but too large to write as P(s′\|s,a); DP only on an **abstract** MDP | §6 |
| Hierarchy | scripted units = temporally extended actions (options); only the commander learns | §6 |
- Say clearly: **MDP in v1** (full view); **POMDP** once drones / partial view are on.

## 4. Environment & simulator · ✅ (most important section)
**4.1 Terrain and fuels:** Copernicus DEM 30 m + ESA WorldCover 10 m → fuel models (Anderson 13); villages = FM8 (burnable, slow); 60-tile Lebanon bank.
**4.2 Fire spread:**
- Rothermel ROS **in-house** (FM10 = 7.9 ch/h = 2.64 m/min at Anderson's reference conditions).
- Grid rule = per-direction **arrival-time accumulator**: a cell ignites when the fastest neighbour path reaches it (minimum travel time).
- Wind adjustment factors, elliptical spread (Anderson 1983), daily moisture cycle, spotting (only from flaming cells).
- Crown proxy (Rothermel 1991: 3.34 × FM10 at 0.4·U20) when very dry + wind ≥ 7 m/s.
- Caps: tan θ ≤ 1, ROS ≤ 120 m/min; adaptive sub-steps (Courant ≤ 1).

**4.3 Validation evidence** (make this a table + 2 figures):
| Check | Result | Evidence |
|---|---|---|
| Rothermel vs Anderson 1982 | ≤ 8 % (6 fuel models) | `tests/test_rothermel.py` |
| Planar front head/back speed | within **±1 %** (before the fix: 4.2× head, 4–5× back) | `tests/test_spread_physics.py`, audit 2026-10-14 |
| No-wind point fire | area 0.900 πR² vs 8-neighbour theory 0.9003 (sim-v1) → 16-gon 0.972 with 16 directions (S2) | same |
| Upslope faster, downwind elongation, firebreak stops, wet delays | pass | §15 sanity tests |
| Determinism | same seed → byte-identical episode | tests |
| Fire direction end to end (wind from W → spreads E) | lean 89.9° (data) / 90.4° (screen) vs 90°; slope NE 44.7° vs 45°; 95 % of 60 val fires within ±60° of the predicted direction | `docs/audit/2026-10-16-realism.md` A1 |
| Wind vs slope on real terrain (chouf_01 · seed 3 · do-nothing, light 2.9 m/s wind up a 23° slope) | φw 2.5 / φs 4.8 at the ignition → Rothermel vector sum **11°**; measured lean **13–18°** at 30/60/360 min (wind blew to 334°, upslope 29°); all 16 directions burned by 360 min | `docs/audit/simv2/phase0.md`, figure `docs/audit/simv2/phase0_chouf_01_r10c24k1_do_nothing_s3.png` (2026-10-18, i7-13650HX) |
| Every direction spreads at its Rothermel rate (16 neighbours, SIM-V2 S2) | all 16 compass rays ≥ 0.947 of the ellipse rate (FM4 10 m/s slowest) (8 neighbours: 0.59–0.83 off-axis) | `scripts/diag_fire_direction.py`, `experiments/20261018-1948_diag_fire_direction_after`, test `test_every_direction_spreads_at_its_ellipse_rate` |
| Fire shape vs Anderson (1983) L/B | measured/Anderson FM1 2/5/10 m/s 1.03/1.02/1.71, FM4 1.02/1.28/2.63 (8 neighbours: 1.03/1.21/2.85, 1.02/2.02/2.63) | same; L/B > 4 = known limit (xfail tests) |

**4.4 Units:** helicopter (700 L, 2 km/min, refill cycle 2d/v + fill + drop, 2 h fuel, night grounding), engine crews (line, spray,
refill, auto-retreat, routed driving), alarm 10–20 min + turnout 5–10 min, bases off-map.
**4.5 Speed:** sim-v1: fire 1,120 steps/s · env 96 decisions/s · 10 workers 415 decisions/s (2026-10-15, i7-13650HX).
Now (16 directions, 2026-10-22): fire 1,044 · env 73.6 · 10-worker pool 279 (÷ slowest) / 342 (busy) · **real PPO training
73.5 decisions/s incl. learning** (RTX 4050; 2 M decisions ≈ 7.6 h; `docs/audit/simv2/phaseS.md`).
Phase 2 (contract v2, escape on): W 128 / obs 64: env 69.0 · **PPO training 136.3 decisions/s** (2 M ≈ 4.1 h; compact
observations, 4 learner threads, 14 workers, n_steps 512) · W 192 / obs 96: env 41.8 · PPO 74.9 (`phase2.md`).
Acceptance run 1 (W 192, same settings, 2026-10-22 16:27): env 31.5 · PPO 83.5 (laptop runs drift 15–25 %; quote ranges).
**Speed step (2026-10-24, W 192 chosen by the team, 3 alternating runs per setting, AC + "Best performance"):** optional
Numba for the fire front + truck route (identical results, D86) → 1 env 41.0–41.6 → 53.1–53.2 dec/s, fire only 1,006–1,031 →
1,646–1,693 steps/s, PPO 71.5–76.3 → 59.6–85.0 (no clear change); threat map on the pooled grid (D88) → PPO 81.6–85.7 →
88.9–94.0, 1 env 45.2–47.3 → 50.5–63.6 (second batch, drift between batches ~10 %). Final acceptance: 1 env 59.9 · PPO 93.3
(2 M ≈ 6.0 h). Budget at 192 (team): PPO ≥ 75, 1 env ≥ 30.

## 5. Methods · ⬜
- 5.1 Abstract sector MDP + value iteration (exact optimum on the abstraction) · ⬜
- 5.2 Tabular Q-learning on the same MDP vs the VI optimum (convergence plot) · ⬜
- 5.3 MaskablePPO with a CNN on the full grid; hyper-parameters; curriculum / behaviour cloning if used · ⬜
  (smoke test 2026-10-22: 4-conv CNN to the 8×8 sector grid, 1.43 M params, pipeline verified — masks, logging,
  checkpoints, val eval; after 100k decisions PPO = do-nothing on val, as expected; D71 proposed)
- 5.4 Baselines 1–6 (definitions in one table) · 🟡 (1–3 done, 4–5 next, 6 Should)

## 6. Experimental setup · ✅
- Splits: **training** = 60 bank tiles + Chouf + Akkar; **validation** = Bentael (+ held-out seeds); **test** = Damour + Horsh Ehden.
  ≥ 3 km buffer between regions. Tags `test-set-v1`, `sim-v1`.
- Test set: 60 explicit scenarios (20 two-fire, 10 wind shifts, 30 near assets). It runs only with `--final`.
- Metrics: value lost, ha burned, fires out, time to out, water used, flight-min, crews caught. Mean ± 95 % bootstrap CI, **paired** differences, ≥ 5 training seeds.
- Claim wording: generalization to **unseen locations in Lebanon**, not to unseen landscape types. Report results per test region.

## 7. Results · 🟡
| Result | Value | Evidence |
|---|---|---|
| Nearest-flames vs do-nothing (validation, paired value lost) | −1,369 [−2,114, −750]; better in 97 % | `57cf1d0`, progress report 2 |
| Random vs do-nothing | not different (CI includes 0) | same |
| Difficulty profile (val, do-nothing → nearest) | fires out 0 % → 42 %; 43 % / 37 % reach the window edge in 6 h; decisions change the outcome in ~65 % of scenarios | realism report A3 |
| Baselines with the escape rule (val, W 128) | escape 53 / 52 / 47 % (do-nothing / random / nearest); nearest − do-nothing: escape −7 pts [−17, +2], value lost −512 [−1,211, −78]; W 192: 40 / 40 / 33 % | `experiments/20261022-1327_eval_val_cells{128,192}`, `phase2.md` |
| Edge reach by window (val do-nothing / nearest, 6 h, before the escape rule) | 128: 53/42 % · 160: 42/40 % · 192: 40/33 % · 256: 35/32 % | `experiments/20261022-1115_diag_window_phase2_sweep` |
| SIM-V2 acceptance table, run 1 (W 192) | 9 PASS / 5 FAIL. PASS: lean 10.9°, caps 120, smoulder 111 min, escape do-nothing 40 % / nearest 33 %, nearest beats do-nothing on 73 % of fires (44/60), 0 masked actions, identical reload, 0 failed tests. FAIL: every direction 0.947 (target 0.95), L/B 1.28 at FM4 5 m/s, training fires escape 63 % vs val 40 % (val on training tiles 65 %, Bentael 28 %), 1 env 31.5, PPO 83.5 | `docs/audit/simv2/ACCEPTANCE.md`, `experiments/20261022-1627_acceptance_W192` |
| SIM-V2 acceptance, run 2 (verification, W 128, main `4f09f20`, 2026-10-24) | 9 PASS / 5 FAIL: difficulty fails at 128 (nearest escape 47 %, nearest beats do-nothing 62 %, train/val 73 / 53 %), speed passes (1 env 71.4, PPO 130.8) | `experiments/20261024-1905_acceptance_W128` |
| SIM-V2 acceptance, run 3 (W 192, after the speed step, `1c0d515`, 2026-10-24) | **11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL**: exceptions = every direction 0.947, L/B 1.28 (grid limits, team); FAIL = training fires escape 63 % vs val 40 %. Escape do-nothing 40 % / nearest 33 %, nearest beats do-nothing 77 % (46/60), 1 env 59.9, PPO 93.3, 0 masked, identical reload, 197 tests passed | `docs/audit/simv2/ACCEPTANCE.md` §4, `experiments/20261024-2127_acceptance_W192` |
| Numba = NumPy (D86) | 5 long val fires (6 h, 1,800 physics minutes, 360 decisions, 341 truck routes): identical after every minute (fire arrays, unit attributes, actions, rewards, observations); tie rule changed 0 of 341 routes | `experiments/20261024-1944_check_accel_W192` |
| Threat map 30 m vs 60 m (D88) | mean |Δ| 0.09 (median per-fire p95 0.31); same escape verdict on 60/60 val fires; value lost 2,105 → 2,029, return −5.54 → −5.30 (nearest-flames); 5.7 → 2.9 ms per call | `experiments/20261024-2053_compare_threat_W192` |
| RL vs baselines | ⬜ (100k smoke run = do-nothing, as expected) | |
| **RL vs baselines, 72 h run, seed 1 (2026-12-05)** | test-v2 (60 fires, run once): PPO −3.909 · nearest −3.587 · line_ahead −3.573 · MDP Q −4.006 · MDP VI −4.166 · do-nothing −4.409 · random −4.491. Paired PPO − nearest −0.32 [−0.79, −0.04] (13/42 fires); PPO − do-nothing +0.50 [+0.30, +0.76]. Val-v2: −1.276 vs nearest −1.085 (−0.19 [−0.47, +0.05]). Hard test: escape decides the mean; < 6 m/s fires PPO − nearest −0.66 ✔ | `docs/audit/TRAINING_VALIDATION_2026-12-05.md` §3, §5; tables in `docs/audit/training_validation_2026-12-05/` |
| **Second test use, after fine-tuning, chosen on val (2026-12-07)** | test-v2: L1 −3.697 · LA(U1b) −3.616 · U1b −3.437 · B best −3.644 · R1 −3.759 · nearest −3.587. L1 − nearest −0.110 [−0.477, +0.256] tie (30/16 fires; +0.070 [+0.007, +0.133] without one windy fire); L1 − lab PPO +0.212 [+0.100, +0.324] beats; R1 − nearest −0.173 loses. Hard test: all tie nearest. Paired t-intervals (Dec 5 used bootstrap). LA(U1b) not run on the hard test (team) | `docs/audit/fine_tuning/TEST2_2026-12-07.md`, `docs/report/RL_EXPERIMENTS_2026.md` §5.3 |
| Training curves (72 h) | explained variance 0.83 → 0.97; approx KL ≪ 0.15 (0.0035 at the end); BC-KL β 0 at 1.24 M; val-v2 over checkpoints −1.45 (0.5 M) → −1.28 (2.4–3.4 M) → −1.33 (6.2 M): learned in ~2 M decisions, flat after | same §2, `20261125-1532_commander_curves.png`, `val_v2_checkpoints.png` |
- **Paper framing (2026-12-05):** the result is a *negative-but-informative* one, and the paper says so in the abstract.
  (1) The simulator and the evaluation protocol are the main contribution (validated Rothermel, real terrain and
  logistics, frozen held-out sets, paired CIs). (2) PPO learns a useful commander (beats do-nothing, random, MDP) but
  does not reach the hand-designed rule it was cloned from within 72 h of one laptop-class PC. (3) The analysis says
  why: drift once the BC anchor ended, updates frozen by the decaying schedules, checkpoint choice on too few fires
  (`docs/audit/PLAN_FINETUNE_2026-12-05.md` §1), and behaviour a firefighter would spot (far drops, missed easy
  engine kills, few head-side orders in strong wind; validation report §4). (4) Any fine-tune result is a *second*
  test use and is printed next to the first (D232).
- **Framing after the second test use (2026-12-07):** "fine-tuning and a critic-guided lookahead lifted the commander from
  below the rule (first test) to level with it (second test); it beats the 72 h PPO on unseen fires but not the rule".
  Always print both test uses together, the second labelled.
- Figures to make: 🟡 learning curves (`20261125-1532_commander_curves.png`) · 🟡 bar chart with CIs per method (`*_returns.png`) · ⬜ per-region results · ⬜ example replay frames (viewer screenshots) · ⬜ VI vs Q-learning convergence.

## 8. Sensitivity & ablations · 🟡
- Water needed per cell is the most sensitive assumption: at ≈ 3× water (CL 3/4), nearest-flames' benefit halves (−661 vs −1,369). ✅
- Wet duration 15 / 45 min: small effect. ✅
- ⬜ PPO without the threat map · ⬜ fleet size · ⬜ dip-site distance.

## 9. Limitations (state them honestly) · ✅
- L1 crown fire is a proxy, not a physical crown model.
- L2 grid anisotropy: with 16 directions a no-wind fire is a 16-gon (area 0.972 of the circle) and every direction spreads at ≥ 0.947 of its ellipse rate (slowest: FM4 at 10 m/s; earlier reports rounded this to 0.95) (8 neighbours in sim-v1: octagon, 0.90, up to 7.6 % slow at 22.5°); ROS is taken at the target cell.
- L3 very elongated fires: L/B above ~4 stays too narrow (FM1 10 m/s 1.71×, FM4 10 m/s 2.63× vs Anderson); accepted as a stated limitation (D68).
- L5 smoulder rule (D67): a cell burns at most its flaming time + 120 min; consequence: backing fire in dry timber against ≥ 2 m/s wind and calm village-to-village creep are abandoned, where a real fire could creep on for hours. Accepted by the team 2026-10-22: these fronts move metres per hour, and the rule removes 6-hour "flame rings" around villages (cells burning at 6 h 577 → 217). Measured, tested.
- No Lebanese fuel-behaviour map: fuels are mapped from land cover.
- Unit numbers (bucket, speeds, line rates, water per cell) come from news / US tables → 🔴 in `assumptions.md`.
- L3 strong-wind fires ~3× too narrow on the 8-neighbour grid (lateral growth ≤ R(45°)·sin 45°); fix proposed (16 neighbours, B7).
- 43 % of do-nothing fires reach the 3.84 km window edge within 6 h → the window is small for the worst fires (B5).
- Trucks drive cross-country (no road network) and the station is close to the ignition → crews may be flattered (B4).
- 2 test regions only; 6 h horizon.
- L6 initial attack only: a fire reaching the window border has escaped and the episode ends; what it burns afterwards is
  only the escape penalty (placeholder, calibrated in Phase 5). Wind-driven runners (7–12 m/s, dry) leave any window
  ≤ 7.7 km within 6 h: 53 % of validation do-nothing fires escape a 3.84 km window, 40 % a 5.76 km one, 35 % a 7.68 km one.
  We report escape rate + value lost inside the window, never "total area burned".
- Training compute: 73.5 decisions/s on one laptop → 2 M decisions ≈ 7.6 h, so few configurations × seeds fit before
  the deadline (Phase S, 2026-10-22). After the speed step at W 192: ~93 decisions/s → 2 M ≈ 6 h (2026-10-24).
- The threat map the agent sees is computed at 60 m (D88), so its fine detail is coarser than the 30 m physics.
- **L-RL1 one seed.** Only seed 1 of the 72 h run exists (seed 0 not delivered); PROJECT.md §7 asks for ≥ 5 seeds for a
  success claim, so every RL number is one training run (2026-12-05).
- **L-RL2 checkpoint chosen on val-v2.** `full_3366240` was chosen on the 60 val-v2 fires, so its val-v2 number is
  slightly optimistic; the test sets and the hard val set are independent of the choice.
- **L-RL3 run = sim-v3 + a calibrated speed setting** (`decisions_per_s` 24 from its own calibration, not a committed
  value; `sim-v3.1` never tagged). Two checkpoints (4.37 M, 4.87 M) arrived corrupt and are not in the sweep.
- **L-RL4 60 fires per set.** Paired CIs are about ±0.25–0.4 on test-v2; differences smaller than that are not claimed.
- **L-RL5 hard (v1) sets are escape-dominated** (42–45 % escape for every policy): the mean ranks which fires escaped;
  we report its < 6 m/s split and say so.
- **L-RL6 compute.** 6.2 M decisions in 69 h on one PC (25 decisions/s); no hyper-parameter search was affordable.

## 10. Challenges & lessons (the "what went wrong" story the instructor likes) · ✅
| Problem | How we found it | Fix | Lesson |
|---|---|---|---|
| Fire 4× too fast | planar-front measurement in the audit | arrival-time accumulator | test the *emergent* speed, not only the equations |
| Point fires 29 % too big | octagon area test | one accumulator per direction | sums of paths ≠ fastest path |
| Reward scale hid the crew penalty | worked examples | one divisor in value units | write reward terms in the same unit |
| Crews ran into another fire front | 4/40 crews caught in measurement | 16-direction safe escape | measure safety, don't assume it |
| Fake sea in the Ehden tile | 38 % water in a mountain tile | mosaic all source rasters | sanity-check maps visually |
| PyTorch CPU-only, extras uninstalling each other | setup audit | uv index + one sync command | pin the GPU build |
| 10 workers out of memory | throughput test crashed | single-threaded BLAS per worker | Windows BLAS reserves memory per thread |
| Viewer at 1–2 FPS | perf overlay showed the Intel GPU | GPU preference + LOD presets | always print which GPU ran the test |
| Viewer "crash" | browser test | North-up sign error fixed | test camera maths with numbers |
| Wind fires 2–3× too narrow | Phase 0/1 diagnosis vs Anderson L/B | 16 spread directions with a via-cell barrier rule | measure shape, not only speed |
| My own 16-direction code slowed knight-bearing heads to 50 % | a test with wind along a knight bearing | fire box margin 2 | test the directions the grid does NOT align with |
| A shorter smoulder cap stopped grass→forest spread | planar test + physics reviewer on slopes | caps back to 360; target-fuel cap proposed | a cell's wait depends on its neighbour's speed |
| "Refilling" shown while refuelling | realism audit A4 | contract v2 status (planned) | status names are part of the observation |
| A bigger window could not stop fires reaching the edge | edge-reach sweep 128–256 cells (Phase 2) | define the task as initial attack: border = escape (terminated + penalty) | measure the rule before trusting it; a 20 % target was not reachable |
| "Every direction ≥ 0.95" was really 0.947 | the acceptance script compared the raw number with the target | docs corrected, the row stays FAIL until fixed or accepted | round only when printing, compare raw numbers |
| A tile came out flat at 0 m | rebuilt tile compared with the old one | builder now refuses a failed DEM download | silent fallbacks ("no data = sea") hide failures |
| Training at 192² was half the speed | interleaved 20k PPO runs at both sizes | a speed rule written beforehand (192 only if ≥ 100 decisions/s); the team aims for 192 and decides after a Numba speed step. Outcome (2026-10-24): neither window passed every row (128 fails difficulty, 192 fails speed), so the team picked 192 for the task and replaced the rule with a budget at 192 (≥ 75), stated openly | decide by a rule written before the measurement, and say so when you change it |
| Benchmarks promised 282–342 dec/s, PPO trained at 73.5 | PPO smoke test + timing breakdown | (open: PPO-side speed work, phaseS.md §5) | measure the loop you will actually run: lock-step workers, pipes, forward pass and update all cost time |
| Numba made the env 29 % faster but PPO no faster | 3 alternating 20k PPO runs per setting (2026-10-24) | kept Numba (free, identical); the threat map on the pooled grid gave the PPO gain (+10 %) | at obs 96 the learner, not the env, limits training: profile the whole loop before optimising a part |
| The "pooled" threat map was first no faster | micro-benchmark per part | pooled ROS cached per wind update, strided block sums (5.7 → 2.9 ms) | a smaller graph does not help if building its inputs costs as much |
| A 192 window does not fit the 256² test and training tiles | switching the default to 192: 3 tests failed | test-set replay pinned to W 128 + strict xfail; 384² rebuild planned before the freeze | changing one number can quietly shrink the data: check where the window may sit |
| Rebuilding a tile bigger changed its centre | cell-for-cell check of a 384² rebuild vs the old 256² tile (62,262 elevation cells moved up to 1.46 m) | read the centre on its own grid (D90): 62/62 tiles identical | "same place, bigger frame" must be tested, not assumed |
| Training fires escaped 67 % vs validation 40 % even after the rebuild | inputs next to outcomes per fire (`diag_train_val.py`) | (open) the validation set is 2/3 one easy region (Bentael 28 %); val fires on training-region tiles 65 % | check the yardstick before tuning the system to it |
| Equal-cost truck routes depended on heap order | proving Numba = NumPy | fixed tie rule (lowest index), same in both | "identical" needs every tie broken the same way |

## 11. Tools & process (short paragraph) · ✅
Contract-first development; frozen test set; config-only numbers; every decision logged (§16); Claude Code as pair programmer
with audits and independent review rounds (claude.ai); feature branches + reviewed PRs into `main`; GitHub Actions CI
(lint, contract sync, full pytest, team-rule check that blocks edits to the frozen sets).
Python is the only simulator (decision 2026-10-18); the web viewer replays Python episodes.

## 12. Presentation & demo · 🟡
- Replay of RL vs baseline on the same scenario (side by side) · ⬜
- Live mode: pick a map, click an ignition, the agent responds · ⬜ (needs a Python server)
- Backup: static web replay (works without a server).

---

## Defence Q&A bank (add as questions come up)
| Likely question | Our answer (short) |
|---|---|
| Why model-free RL if you have a simulator? | The simulator is a sampler, not a written P(s′\|s,a). Its state space is astronomically large. DP is only possible on the abstract MDP, which we also solve. |
| Why truncation, not termination, at 6 h? | The fire keeps burning after the cutoff. Truncation lets PPO bootstrap the future loss; termination would teach it that unfinished fires are free. |
| How do you know the fire model is right? | Rothermel vs Anderson 1982 (≤ 8 %), emergent front speed within ±1 %, 16-gon area test, every one of 16 directions ≥ 0.947 of its ellipse rate, fire shape vs Anderson (1983) L/B, sanity tests, deterministic replays. |
| Why did the fire go right of the wind arrow? | Because the slope beat the wind. In that run the wind was light (2.9 m/s, blowing to 334°) and the ignition sat on a 23° slope rising to 29°. Rothermel adds the wind factor (φw = 2.5) and the slope factor (φs = 4.8) as vectors: the sum points to 11°, and the fire leaned 13–18°, i.e. uphill and to the right of the arrow. Same run in a second implementation: identical. With a strong wind (φw ≈ 14) our fires lean within ~5° of downwind. Figure: `docs/audit/simv2/phase0_*.png`. |
| Why is the fire so narrow in strong wind? | It was (8 neighbours: ≈ 3× too narrow). With 16 directions shapes match Anderson within ±25 % up to L/B ≈ 3; only very elongated fires (L/B > 4, e.g. grass at 10 m/s) stay too narrow, because the grid can't spread closer than 26.6° to the head. Measured, tested (strict xfail) and stated as a limitation (D68). |
| Is the agent just memorizing maps? | Train / validation / test are different regions, ≥ 3 km apart, plus per-episode map variation. |
| Why is training so slow if the env passes its speed budget? | A single env does 74 decisions/s and a pool of 10 does 279–342, but PPO with 10 `SubprocVecEnv` workers does 73.5: the workers step in lock-step (each step waits for the biggest fire), 10 observations of 917 KB cross process pipes every step, and the policy forward pass and the update don't overlap with stepping. Measured: per 2,560 decisions 17 s env, 11 s forward, 9 s update (phaseS.md §2.3). |
| Why does the episode end when the fire reaches the edge? | The task is initial attack. Cells outside the window are not simulated, so without a rule those losses would be free and the agent could learn to push fires out. Reaching the border = escape: the episode ends (terminated) with a penalty standing for the losses that follow. Escape rate is a main metric. |
| Why a 5.76 km window (192 cells)? | Measured: 192 cells cut the do-nothing escape rate from 53 % to 40 % and is the only size where the difficulty targets pass (nearest 33 %, beats do-nothing 77 %); even 256 cells left 35 % escaping. It halved training speed at first (136 → 75 decisions/s); after the speed step it trains at ~93 (2 M ≈ 6 h). The team accepted the longer training (overnight, several machines) and set the budget at 192 to ≥ 75 (2026-10-24). |
| Does Numba change the simulation? | No: the compiled loops repeat the NumPy arithmetic step by step; 5 long validation fires were compared after every physics minute (every cell, unit, action, reward, observation) and matched exactly. Without Numba the same code runs, only slower. |
| Why does the agent see 64 × 64 if the fire runs on 128 × 128? | 2 × 2 pooling (60 m pixels) halves the network input; burning cells are max-pooled so a single burning cell stays visible; the units still act on the full 30 m grid. |
| What if RL doesn't beat the rules? | We report it honestly with CIs. Strong rules are a real benchmark (the firebreak literature shows ~1.6 % gains). |

## Claims we must NOT make
- (2026-12-05) "RL beats the dispatch rules": it does not (test-v2 PPO − nearest −0.32 [−0.79, −0.04]). Say "beats doing
  nothing, random and the MDP planner; below nearest-flames". Never quote a fine-tuned test number without the first
  test result next to it (D232).
- (2026-12-07) "L1 beats nearest on test": it ties (CI crosses 0). The +0.070 without one fire is a sensitivity check.
- "Realistic fire behaviour for Lebanon": we have *validated Rothermel*, not *validated against Lebanese fires*.
- "Generalizes to any terrain": only to unseen *locations in Lebanon*.
- Any RL number without the baselines and CIs next to it.
- (2026-10-30, Phase 4b) Real geography: helicopters fly from the nearest real Air Force base (median 34 km) and dip
  at the nearest real water (median 18 km; 18 of 65 tiles > 30 km). With it the dispatch baseline saves ~¼ of the
  value it saved with random nearby bases/dips (paired −125 vs −529 on val): a finding about Lebanon's logistics,
  worth a figure; RL results must use the same geography as the baselines.
- (2026-10-30, Phase 4c) Fixed action shape for any fleet: 13 slots (3 heli · 4 engines · 3 hand crews · 3 drones),
  absent slots masked to a single no-op — 875 logits instead of 404; one policy can be trained on random fleets
  and tested on any. Worth a sentence in the method and a cost row in the PPO speed table.
- (2026-10-30) Dip sites: 9 named reservoirs/lakes from OpenStreetMap, each sourced; median nearest dip 17.7 → 11.8 km.
- (2026-10-30) Fleet fixed at 3 helicopters · 4 engines · 3 drones (D103), engines carry their own crew who cut line on foot:
  matches how Lebanese Civil Defense trucks work; one fleet keeps RL vs baselines comparable. Escape = terminated with a
  penalty scaled to an escaped fire's typical loss (D104). Data: Copernicus DEM, ESA WorldCover, OpenStreetMap (ODbL) —
  cite in the report's data section.
- (2026-11-03) Engines on roads only, crews on foot (D119): a truck never leaves the OSM road network; its crew walks over passable terrain (Tobler) to cut line, ≤ 500 m from the truck. Interception (D120): helicopters and engines aim at the cell the fire reaches soonest after their ETA, from the threat (arrival) map, re-picked every minute. Audit: 0 off-road truck minutes, 0 stacked engines, 98 % of drops on unburned cells ahead of the front. Val (60 fires, fleet 3 · 4 · 0 · 3): do-nothing 40 % escape / value lost 2,508; random 38 % / 2,466; nearest-flames 35 % / 2,001; nearest − do-nothing value lost −507 [−908, −137] (better on 72 %).
- (2026-11-08) Viewer = replay of the Python simulator's recordings (verified: re-running the 8 demo episodes gives the same burned area to 0.01 ha); nothing physical is computed in the browser. Suppression realism: with the v2 rules a wetted cell resists fire for 30 min (🔴) and a cell put out by water is fuel again afterwards, so water alone delays rather than contains (64–95 % of wetted cells burned later in the 4 demo fires; burned area −12 to −32 % vs do-nothing) — to be revised (plan P1-A) and reported as a modelling choice. Playback in the viewer defaults to 300× real time; demo maps were rotated by the training map variation.
