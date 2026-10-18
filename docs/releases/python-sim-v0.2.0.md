# Python simulator v0.2.0: corrected physics, Lebanon tile bank, frozen evaluation sets

**Tag:** `python-sim-v0.2.0` · **Date:** 2026-10-14 · **Commit:** `ffd0eb2` · **Track:** Python simulator
**Status:** superseded by v1.0.0 (the frozen `sim-v1`).

The 2026-10-14 audit found that the fire ran several times too fast. This version is FIX_BRIEF Phases 2–5 plus the
evaluation harness.

## Changes since v0.1.0
**Fire physics** (`7b276c5`)
- **Deterministic arrival-time spread accumulator:** a cell's arrival time is the max over its neighbours, with one
  front per incoming direction. It adds seeded per-cell lognormal ROS noise (σ 0.15) and adaptive sub-steps. Head and
  back fire speeds are now **within ±1 % of Rothermel** (before: 4.2× too fast, and 4–5× for backing fires).
- Caps: tan θ ≤ 1.0, head ROS ≤ 120 m/min before the ellipse, and a burn-out cap of 360 min.
- **Crown-fire proxy** (Rothermel 1991): 3.34 × FM10 ROS for a conifer cell that is very dry with a 10-m wind
  ≥ 7 m/s. Crown cells spot 2×.
- Villages are fuel model 8: they can burn, but slowly.

**Environment** (`309c2d4`)
- **Reward with a single divisor:** `r = −(value + 5000·crews + 1·heli_min − 500·fire_out) / 1000`.
- **D4 effective water:** extinguishing a cell takes 350 L for grass and 700 L for other fuels. Helicopter delivery
  efficiency is 0.5 and hose efficiency 1.0.
- **Bases and alarm instead of patrol:** the helibase is 8–25 km away at a random bearing and crews start at a Civil
  Defense station. A 10–20 min alarm delay is followed by a 5–10 min turnout per unit.
- Drones are disabled (masked, channel 12 empty).

**Maps and evaluation sets** (`1cbf82e`, tag `test-set-v1`)
- A **60-tile Lebanon training bank** (`scripts/build_tile_bank.py`) with a 3 km geographic hold-out.
- New test tile `horsh_ehden_test`. Bentael moves to the validation split.
- **Frozen test set** (60 scenarios: Damour + Horsh Ehden) and **validation set** (60: Bentael, Chouf, Akkar). A hook
  and CI protect them.
- `configs/sim.yaml` (`sim_version`) + `config_hash` in every episode header.

**Evaluation and setup** (`ffd0eb2`, `e0565b3`)
- `src/eval/run_set.py`: policies × frozen set → mean + 95 % percentile-bootstrap CI. The test set is refused
  without `--final`.
- `src/experiments.py`: every run folder saves config, seed, commit and `sim_version` + hash.
- CUDA 13.0 PyTorch through a uv index, set up with one command.

97 tests pass.

**Compare:** [`python-sim-v0.1.0...python-sim-v0.2.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v0.1.0...python-sim-v0.2.0)
