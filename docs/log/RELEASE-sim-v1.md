# sim-v1 — simulator release notes

**Tag:** `sim-v1` · **Frozen:** 2026-10-15 (`d1b2f72`) · **`config_hash`:** `018aa74ef341` · **`sim_version`:** 1

This is the first frozen simulator version (CLAUDE.md / `configs/sim.yaml` rule: any later change to physics or to a
number in `fire`/`units`/`scenario`/`reward`/`tiles` configs bumps `sim_version`, re-runs the baselines, and gets a
`PROJECT.md` §16 row). Every episode header and every `experiments/` run folder records `sim_version` +
`config_hash`, so results from different simulators never get mixed together.

## What's in it
- **Contract v1** (frozen 2026-10-13): 30 m cells, 128×128 window, 5-minute decisions, 14-channel observation grid +
  85-value status vector, `MultiDiscrete` actions with masking. See [`how-env-works.md`](../how-env-works.md).
- **Rothermel fire engine**: deterministic arrival-time spread accumulator (max over neighbours) with seeded
  per-cell lognormal ROS noise (σ 0.15) — the earlier stochastic-sum rule ran fronts ~4× too fast with no wind and
  backed 4–5× too fast. Head/back now track Rothermel within ±1%, no-wind area ≈ 0.90·πR² (octagon). Includes
  caps (tan θ ≤ 1.0, ROS ≤ 120 m/min before the wind/slope ellipse), a crown-fire proxy (Rothermel 1991, thresholds
  in `fire.yaml`), spotting restricted to flaming cells, and Courant 1.0 / max 4 sub-steps (measured bit-identical
  to the earlier 0.5 / 8 setting on planar fronts and 12 real-terrain episodes — within 2.3% area, mean 0.34%).
  Water now delays a fire instead of extinguishing it outright (team decision D1). See
  [`how-fire-works.md`](../how-fire-works.md).
- **Real Lebanese terrain**: Copernicus DEM + ESA WorldCover tiles, a 60-tile Lebanon training bank with a 3 km
  geographic hold-out, frozen test set (Damour–Mechref, Horsh Ehden) and validation set (Bentael), tag
  `test-set-v1`. Villages are fuel model 8 (burnable but low-spread). See [`how-maps-work.md`](../how-maps-work.md).
- **Units**: helicopters, engine crews (routed over passable terrain, not straight lines) and drones (disabled in
  v1 — masked, channel 12 empty). Crews never retreat into fire and may escape off the window edge (D15/D16).
  Effective water accounting (D4): grass 350 L / other fuels 700 L to extinguish, heli efficiency 0.5, hose 1.0.
  Helibases (8–25 km out), a Civil Defense station, a 10–20 minute alarm delay plus per-unit turnout — no patrol.
  See [`how-units-work.md`](../how-units-work.md).
- **Reward**: single-divisor form (an earlier version divided only the value term), numbers in `reward.yaml`
  (`V_norm` 1,000 · `C_crew` 5,000 · `c_fly` 1/min · `B_out` 500). Training start hours weighted 75% toward
  08:00–18:00 (uniform 0–24h had put ~half of episodes at night with helicopters grounded). See
  [`how-env-works.md`](../how-env-works.md).
- **Evaluation**: `src/eval/run_set.py` harness (frozen scenario sets, percentile-bootstrap 95% CIs, paired
  differences against a reference policy), reproducible `experiments/<run_id>/` folders (config + seed + git
  commit), baselines 1–3 (do-nothing, random, nearest-flames). See [`how-eval-works.md`](../how-eval-works.md).
- **Viewer**: static 2.5D React Three Fiber replay, no backend needed. See
  [`how-viewer-works.md`](../how-viewer-works.md).

## Performance (measured 2026-10-15, i7-13650HX)
| Budget | sim-v1 | Target (`PROJECT.md` §15) |
|---|---|---|
| Fire physics | 1,120 steps/s | ≥ 1,000 steps/s |
| Full env, single process | 95.9 decisions/s | ≥ 50 decisions/s |
| Full env, 10 `SubprocVecEnv` workers | 415.5 decisions/s | ≥ 300 decisions/s aggregate |

## Baseline results on the frozen validation set (60 scenarios)
From `experiments/20261015-1034_eval_val` — see [`how-eval-works.md`](../how-eval-works.md) for the full table,
per-tile breakdowns and paired differences.

| Policy | Value lost (pts) | Burned (ha) | Fires put out |
|---|---|---|---|
| do nothing | 7,124 [3,884, 10,739] | 177 [122, 236] | 0% |
| random | 7,028 [3,844, 10,533] | 177 [122, 235] | 0% |
| nearest flames | 5,755 [2,819, 9,137] | 146 [92, 206] | 42% [30, 55] |

## Proposed changes rejected from sim-v1 (deferred to sim-v2)
These were measured and written up during the pre-freeze review but intentionally **not** folded into sim-v1;
accepting any of them later triggers a `sim_version` bump:
- Embers only from flaming cells (burn age < flaming time); a WET neighbour keeps a cell smouldering only if the
  fire could actually spread into it. Measured effect (do-nothing, 20 seeds): spot fires 18.8 → 10.5 per episode,
  burned area −0.5%.
- (Courant 1.0 / max 4 sub-steps was proposed alongside these two and *was* accepted into sim-v1 — see above.)

## Known realism findings (Part A audit, not yet actioned)
The 2026-10-16 realism audit (`docs/audit/2026-10-16-realism.md`) found **no wind/slope direction bug** — sim-v1
stays valid for training. It did flag follow-up work for a future `sim-v2`, currently waiting on team approval
(Part B, see [`docs/audit/REALISM_BRIEF.md`](../audit/REALISM_BRIEF.md)):
- Strong-wind fires run ~3× too narrow (8-neighbour grid artifact) → proposed 16-neighbour spread.
- Villages get ringed by hours of smouldering cells → proposed per-fuel smoulder cap.
- 43% of do-nothing validation fires reach the window edge (budget: ≤ 20%).
- A `REFUELING` unit status is missing (helicopters refuelling currently report `refilling`); this rides with the
  contract v2 bump.

## How to reproduce
```
git checkout sim-v1
uv sync --extra gis --extra rl
uv run pytest                                                       # 96 tests incl. §15 sanity tests
uv run python scripts/benchmark.py                                  # confirm the speed budgets above
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest
```

## Commit range
`634ddb8` (initial commit, 2026-10-09) … `d1b2f72` (freeze, 2026-10-15), 48 commits.
