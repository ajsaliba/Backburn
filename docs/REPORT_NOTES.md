# 📝 Report Notes: material for the final report

> **Purpose:** collect, **as we go**, everything the final report and the presentation need: what to say in each section, the
> evidence behind it, the figures to make, and what is still missing. When it's time to write, each section is mostly assembled.
>
> **How to use:** when a result, figure, decision or lesson appears, add one line under the right section with a pointer
> (commit · file · test · number with date + machine). Status: ✅ have it · 🟡 partial · ⬜ missing.

---

## 0. One-paragraph story (keep this updated)
> We trained an RL commander to dispatch helicopters and engine crews against simulated wildfires on real Lebanese terrain.
> The fire model is Rothermel's surface-fire equations on a 30 m grid, validated against published spread rates. The agent is compared
> with rule-based dispatch baselines on held-out regions of Lebanon. *(Results sentence: to write after training.)*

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
| State / observation | 14 × 128 × 128 map channels + 85-float status vector (v1) | PROJECT.md §5.5 |
| Action | MultiDiscrete: per unit (sector 0–63, mode), invalid actions masked | §5.6 |
| Reward | `r = −(value burned + 5000·crews caught + 1·heli-min − 500·fire out) / 1000` | §5.6, `configs/reward.yaml` |
| γ, horizon | 0.99 · 72 decisions (6 h), 5 sim-min per decision | §5.1 |
| Termination vs truncation | fire out → terminated; 6 h → **truncated** (PPO bootstraps) | test `TimeLimit.truncated` |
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
| Wind vs slope on real terrain (chouf_01 · seed 3 · do-nothing, light 2.9 m/s wind up a 23° slope) | φw 2.5 / φs 4.8 at the ignition → Rothermel vector sum **11°**; measured lean **13–18°** at 30/60/360 min (wind blew to 334°, upslope 29°); Python re-run and the C++ core identical (0 cells); all 16 directions burned by 360 min | `docs/audit/simv2/phase0.md`, figure `docs/audit/simv2/phase0_chouf_01_r10c24k1_do_nothing_s3.png` (2026-10-18, i7-13650HX) |
| Every direction spreads at its Rothermel rate (16 neighbours, SIM-V2 S2) | all 16 compass rays ≥ 0.95 of the ellipse rate (8 neighbours: 0.59–0.83 off-axis) | `scripts/diag_fire_direction.py`, `experiments/20261018-1948_diag_fire_direction_after`, test `test_every_direction_spreads_at_its_ellipse_rate` |
| Fire shape vs Anderson (1983) L/B | measured/Anderson FM1 2/5/10 m/s 1.03/1.02/1.71, FM4 1.02/1.28/2.63 (8 neighbours: 1.03/1.21/2.85, 1.02/2.02/2.63) | same; L/B > 4 = known limit (xfail tests) |
| C++ port = Python for **sim-v1** (Unreal `WildfireCore`) | 0 differing cells over 15 whole episodes (random draws off); re-checked 2026-10-18 on the Phase 0 run | `tests/test_ue_core.py` (13; skipped since the core was frozen, D59) |

**4.4 Units:** helicopter (700 L, 2 km/min, refill cycle 2d/v + fill + drop, 2 h fuel, night grounding), engine crews (line, spray,
refill, auto-retreat, routed driving), alarm 10–20 min + turnout 5–10 min, bases off-map.
**4.5 Speed:** sim-v1: fire 1,120 steps/s · env 96 decisions/s · 10 workers 415 decisions/s (2026-10-15, i7-13650HX).
Now (16 directions, 2026-10-22): fire 1,044 · env 73.6 · 10-worker pool 279 (÷ slowest) / 342 (busy) · **real PPO training
73.5 decisions/s incl. learning** (RTX 4050; 2 M decisions ≈ 7.6 h; `docs/audit/simv2/phaseS.md`).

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
| RL vs baselines | ⬜ | |
- Figures to make: ⬜ learning curves · ⬜ bar chart with CIs per method · ⬜ per-region results · ⬜ example replay frames (viewer screenshots) · ⬜ VI vs Q-learning convergence.

## 8. Sensitivity & ablations · 🟡
- Water needed per cell is the most sensitive assumption: at ≈ 3× water (CL 3/4), nearest-flames' benefit halves (−661 vs −1,369). ✅
- Wet duration 15 / 45 min: small effect. ✅
- ⬜ PPO without the threat map · ⬜ fleet size · ⬜ dip-site distance.

## 9. Limitations (state them honestly) · ✅
- L1 crown fire is a proxy, not a physical crown model.
- L2 grid anisotropy: with 16 directions a no-wind fire is a 16-gon (area 0.972 of the circle) and every direction spreads at ≥ 0.95 of its ellipse rate (8 neighbours in sim-v1: octagon, 0.90, up to 7.6 % slow at 22.5°); ROS is taken at the target cell.
- L3 very elongated fires: L/B above ~4 stays too narrow (FM1 10 m/s 1.71×, FM4 10 m/s 2.63× vs Anderson); accepted as a stated limitation (D68).
- L5 smoulder rule (D67): a cell burns at most its flaming time + 120 min; consequence: backing fire in dry timber against ≥ 2 m/s wind and calm village-to-village creep are abandoned, where a real fire could creep on for hours. Accepted by the team 2026-10-22: these fronts move metres per hour, and the rule removes 6-hour "flame rings" around villages (cells burning at 6 h 577 → 217). Measured, tested.
- No Lebanese fuel-behaviour map: fuels are mapped from land cover.
- Unit numbers (bucket, speeds, line rates, water per cell) come from news / US tables → 🔴 in `assumptions.md`.
- L3 strong-wind fires ~3× too narrow on the 8-neighbour grid (lateral growth ≤ R(45°)·sin 45°); fix proposed (16 neighbours, B7).
- 43 % of do-nothing fires reach the 3.84 km window edge within 6 h → the window is small for the worst fires (B5).
- Trucks drive cross-country (no road network) and the station is close to the ignition → crews may be flattered (B4).
- 2 test regions only; 6 h horizon.
- Training compute: 73.5 decisions/s on one laptop → 2 M decisions ≈ 7.6 h, so few configurations × seeds fit before
  the deadline (Phase S, 2026-10-22).
- The standalone Unreal simulator (`unreal/Wildfire`) is not validated; none of its numbers are used.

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
| Two physics implementations could drift | a C++ port for Unreal | sim-v1: parity tests cell by cell + CI; **2026-10-18: froze the C++ core, Python is the only simulator (D59)** | porting every change twice cost more than a viewer is worth: one implementation to test and defend |
| A second, untested C++ simulator appeared | repo audit 2026-10-17 | restricted to viewing/demos | write down which simulator may produce results |
| "Refilling" shown while refuelling | realism audit A4 | contract v2 status (planned) | status names are part of the observation |
| Unreal scene washed to white | first UE build | manual exposure + linear vertex colours | rendering defaults are not physics |
| Benchmarks promised 282–342 dec/s, PPO trained at 73.5 | PPO smoke test + timing breakdown | (open: PPO-side speed work, phaseS.md §5) | measure the loop you will actually run: lock-step workers, pipes, forward pass and update all cost time |

## 11. Tools & process (short paragraph) · ✅
Contract-first development; frozen test set; config-only numbers; every decision logged (§16); Claude Code as pair programmer
with audits and independent review rounds (claude.ai); feature branches + reviewed PRs into `main`; GitHub Actions CI
(lint, contract sync, C++ core build, full pytest, team-rule check that blocks edits to the frozen sets).
Unreal Engine 5.8 used as a 3D window only: Python is the only simulator (decision 2026-10-18); Unreal replays Python episodes
(the sim-v1 C++ port was proven identical to Python, then frozen).

## 12. Presentation & demo · 🟡
- Replay of RL vs baseline on the same scenario (side by side) · ⬜
- Unreal `WildfireSim` bridge: the trained agent plays in Python, Unreal shows it live · 🟡 (bridge built; first check pending)
- Live mode: pick a map, click an ignition, the agent responds · ⬜ (needs a Python server or the bridge + an ignition message)
- Backup: static web replay (works without a server).

---

## Defence Q&A bank (add as questions come up)
| Likely question | Our answer (short) |
|---|---|
| Why model-free RL if you have a simulator? | The simulator is a sampler, not a written P(s′\|s,a). Its state space is astronomically large. DP is only possible on the abstract MDP, which we also solve. |
| Why truncation, not termination, at 6 h? | The fire keeps burning after the cutoff. Truncation lets PPO bootstrap the future loss; termination would teach it that unfinished fires are free. |
| How do you know the fire model is right? | Rothermel vs Anderson 1982 (≤ 8 %), emergent front speed within ±1 %, 16-gon area test, every one of 16 directions ≥ 0.95 of its ellipse rate, fire shape vs Anderson (1983) L/B, sanity tests, deterministic replays. |
| Why not Unreal physics? | Unreal has no wildfire-spread model. We keep the validated Python engine as the **only** simulator (decision 2026-10-18): Unreal only draws Python episodes (replayed files, or frames streamed live over a TCP bridge). A C++ copy proven identical for sim-v1 exists but is frozen: porting every change twice was not worth it for a viewer. |
| Why did the fire go right of the wind arrow? | Because the slope beat the wind. In that run the wind was light (2.9 m/s, blowing to 334°) and the ignition sat on a 23° slope rising to 29°. Rothermel adds the wind factor (φw = 2.5) and the slope factor (φs = 4.8) as vectors: the sum points to 11°, and the fire leaned 13–18°, i.e. uphill and to the right of the arrow. Same run in a second implementation: identical. With a strong wind (φw ≈ 14) our fires lean within ~5° of downwind. Figure: `docs/audit/simv2/phase0_*.png`. |
| Why is the fire so narrow in strong wind? | It was (8 neighbours: ≈ 3× too narrow). With 16 directions shapes match Anderson within ±25 % up to L/B ≈ 3; only very elongated fires (L/B > 4, e.g. grass at 10 m/s) stay too narrow, because the grid can't spread closer than 26.6° to the head. Measured, tested (strict xfail) and stated as a limitation (D68). |
| Is the agent just memorizing maps? | Train / validation / test are different regions, ≥ 3 km apart, plus per-episode map variation. |
| Why is training so slow if the env passes its speed budget? | A single env does 74 decisions/s and a pool of 10 does 279–342, but PPO with 10 `SubprocVecEnv` workers does 73.5: the workers step in lock-step (each step waits for the biggest fire), 10 observations of 917 KB cross process pipes every step, and the policy forward pass and the update don't overlap with stepping. Measured: per 2,560 decisions 17 s env, 11 s forward, 9 s update (phaseS.md §2.3). |
| What if RL doesn't beat the rules? | We report it honestly with CIs. Strong rules are a real benchmark (the firebreak literature shows ~1.6 % gains). |

## Claims we must NOT make
- "Realistic fire behaviour for Lebanon": we have *validated Rothermel*, not *validated against Lebanese fires*.
- "Generalizes to any terrain": only to unseen *locations in Lebanon*.
- Any RL number without the baselines and CIs next to it.
