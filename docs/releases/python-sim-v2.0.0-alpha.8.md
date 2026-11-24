# Python simulator v2.0.0-alpha.8: COMMANDER, the training component, ready for the 72-hour runs

**Tag:** `python-sim-v2.0.0-alpha.8` on ee4eccb (merge of #59 into `main`) · **Date:** 2026-11-21 ·
**Track:** Python simulator · **`sim_version`:** 1 · **`config_hash`:** `37c7ea64a124` (unchanged since alpha.7: the
physics did not change) · **Tagged:** 2026-11-25, after the fact (D227)

The training component fills the slot that D168 prepared. Fire, units, env and reward are unchanged.

## Changes since v2.0.0-alpha.7
- **COMMANDER (D207):** `src/agents/` holds the SectorCNN network, behaviour cloning from the `nearest` rule, and a
  MaskablePPO curriculum (calm → windy → full). Its loader plugs a trained model into evaluation, recording and the
  live view (`ppo:<run>/model`). Entry point `scripts/train_commander.py`, settings `configs/training.yaml`.
  The design is explained in `docs/how-training-works.md`.
- **Learner fixes (D208):** separate actor and critic CNNs, ReLU heads, one fixed reward scale, and BC early stopping on
  a held-out split.
- **Each unit's current order is visible (D209, architecture change).** The network gets a per-slot order map and a
  learned "keep the current sector" logit bonus. BC keep agreement went from 13 % to 92 %.
- **Run budget (D210):** hours × decisions/s measured on the PC, stage shares, and a hard 72 h deadline. Episodes are
  procedural from the 62 training tiles, about 45 % of them at night.
- **Training package (D211):** `deploy/training/` packages, installs (uv, Python 3.11, CUDA PyTorch, tests, speed
  calibration), trains and collects, for Windows and Linux.
- **Two PCs (D212):** seeds 0 and 1, 72 h each. Setup guide and run plan in `docs/training-run/` (Markdown + PDF).
- **Per-component training logs (D213):** `train.log`, `worker_<k>.log` (+ `.jsonl`), crash tracebacks with their
  scenario, and an order-change metric.

## Numbers
- Full `pytest` suite passed (2026-11-21, i7-13650HX, RTX 4050). A clean-room install of the training package passed its
  tests and a 2-minute end-to-end training run.
- Full-size speed calibration does not fit the laptop's 8 GB of GPU memory. Each training PC measures its own speed
  (`install.cmd`).

## Known limits
- No trained model yet. The 72 h runs were then rebased on sim-v3 ([`python-sim-v3.0.0`](python-sim-v3.0.0.md)).

**Compare:** [`python-sim-v2.0.0-alpha.7...python-sim-v2.0.0-alpha.8`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.7...python-sim-v2.0.0-alpha.8)
