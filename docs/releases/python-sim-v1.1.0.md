# Python simulator v1.1.0: sim-v1 with sensitivity runs and realism diagnostics

**Tag:** `python-sim-v1.1.0` · **Date:** 2026-10-16 · **Commit:** `1852edc` (PR #2) · **Track:** Python simulator
**`sim_version`:** 1 · **`config_hash`:** `018aa74ef341` (unchanged: **same physics as v1.0.0**)

Tools to measure the frozen simulator. Episodes are bit-identical to v1.0.0.

## Changes since v1.0.0
- **Sensitivity runs:** `run_set --config KEY=VALUE` merges a YAML override into the config. The override is saved in
  the run folder (`overrides.txt`) and gives the run its own `config_hash`.
- **Validation results committed** (`experiments/20261015-1034_eval_val*`). Nearest-flames vs do-nothing, paired value
  lost: −1,369 [−2,114, −750], better in 97 % of scenarios. Wet duration (15 / 45 min) barely matters. The amount of
  water needed to put out a cell is the sensitive assumption (1,050/1,400 L: −661 [−1,276, −217]).
- **Realism diagnostics** (REALISM_BRIEF Part A, measures only): `src/eval/realism.py` (`ProbeEnv`: lean, edge contact,
  first drop / crew work, burned area at 1/3/6 h, island reasons) and `scripts/realism_audit.py direction|val|islands`.
  Finding: **no wind/slope direction bug**. Two problems were flagged for sim-v2: fires reach the window edge (43 %) and
  strong-wind fires are too narrow.
- **Viewer sample runs** regenerated on sim-v1 (4 tiles, including validation; never test). Sample recordings now carry
  the split and `sim_version`.

**Compare:** [`python-sim-v1.0.0...python-sim-v1.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v1.0.0...python-sim-v1.1.0)
