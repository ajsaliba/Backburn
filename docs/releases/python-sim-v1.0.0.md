# Python simulator v1.0.0: sim-v1, the first frozen simulator

**Tag:** `python-sim-v1.0.0` (same commit as the marker tag `sim-v1`) · **Date:** 2026-10-15 · **Commit:** `d1b2f72`
**`sim_version`:** 1 · **`config_hash`:** `018aa74ef341` · **Track:** Python simulator

The first frozen physics. From here on, any change to physics or to a number in the `fire`/`units`/`scenario`/`reward`/
`tiles` configs bumps `sim_version` and re-runs the baselines. Full notes:
[`docs/log/RELEASE-sim-v1.md`](https://github.com/ajsaliba/Wildfire-Multi-Agent/blob/main/docs/log/RELEASE-sim-v1.md).

## Changes since v0.2.0
- **Water delays a fire instead of stopping it** (team decision D1).
- **Embers only from flaming cells.** A WET neighbour keeps a cell smouldering only if the fire can actually reach it.
- **Crews never retreat into fire** and may escape off the window edge (D15, D16).
- Training start hours are weighted 75 % toward 08:00–18:00. With uniform hours, half the episodes ran at night with
  the helicopters grounded.
- **Speed:** three bit-identical speed-ups (spread front ring, cached graphs). Courant 1.0 with at most 4 sub-steps,
  measured to be as accurate as 0.5 / 8. Single-threaded BLAS in worker processes.
- Per-split / per-tile summaries and paired differences against a reference policy in the evaluation harness.

## Performance (2026-10-15, i7-13650HX)
| Budget | sim-v1 | Target (`PROJECT.md` §15) |
|---|---|---|
| Fire physics | 1,120 steps/s | ≥ 1,000 |
| Full env, 1 process | 95.9 decisions/s | ≥ 50 |
| 10 `SubprocVecEnv` workers | 415.5 decisions/s | ≥ 300 |

## Baselines on the frozen validation set (60 scenarios, 95 % CI)
| Policy | Value lost (pts) | Burned (ha) | Fires put out |
|---|---|---|---|
| do nothing | 7,124 [3,884, 10,739] | 177 [122, 236] | 0 % |
| random | 7,028 [3,844, 10,533] | 177 [122, 235] | 0 % |
| nearest flames | 5,755 [2,819, 9,137] | 146 [92, 206] | 42 % [30, 55] |

## Reproduce
```
git checkout python-sim-v1.0.0
uv sync --extra gis --extra rl
uv run pytest
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest
```

**Compare:** [`python-sim-v0.2.0...python-sim-v1.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v0.2.0...python-sim-v1.0.0)
