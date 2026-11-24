# Wildfire project v2.7.0: COMMANDER, the training component

**Tag:** `project-v2.7.0` on ee4eccb (merge of #59) · **Date:** 2026-11-21 · **Track:** project (the whole repository) · **Contract:** v2 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **[`python-sim-v2.0.0-alpha.8`](python-sim-v2.0.0-alpha.8.md):**
  - behaviour cloning from `nearest`, then a MaskablePPO curriculum (D207);
  - learner fixes (D208);
  - each unit's current order visible to the policy, an architecture change (D209);
  - a 72-hour run budget (D210);
  - a training package for other PCs (D211);
  - two training PCs with seeds 0 and 1 (D212);
  - per-component training logs (D213).
- `docs/how-training-works.md` and `docs/training-run/` (setup guide and run plan, Markdown + PDF).

**Compare:** [`project-v2.6.0...project-v2.7.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v2.6.0...project-v2.7.0)
