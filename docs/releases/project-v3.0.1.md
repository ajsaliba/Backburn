# Wildfire project v3.0.1: Phase 5 documentation on main

**Tag:** `project-v3.0.1` on 09f0298 (merge of #60 into `main`) · **Date:** 2026-11-25 · **Track:** project (the whole repository) · **Contract:** v3 ·
**Tagged:** 2026-11-25 (D227)

Documentation only: no simulator, reward or viewer behaviour changed after `project-v3.0.0`. This is the newest
project version, and it contains the commit of 2026-11-25 (`f32d469`).

## What is in it
- **f6b1d81:** sim-v3 / Phase 5 in README, START_HERE, STATUS, WORKLOG, the CLAUDE.md code map and the COMMANDER +
  ARENA component docs. Also release notes `python-sim-v3.0.0`, and the training-run plan and setup (one speed for both
  PCs, `-SkipCalibration`).
- **05a5cf8, 05d4d49:** `python-sim-v3.0.0` recorded as tagged on 2e1cadb; the speed setting moves to sim-v3.1
  (`python-sim-v3.1.0`, planned); the training-run PDFs rebuilt.
- **f32d469 (2026-11-25):** the docs follow the Phase 5 code.
  - `how-maps-work`: the D216 value weights, the value layer re-derived at load, `bank_38` excluded, the val-v2 /
    test-v2 sets.
  - `how-eval-works`: the D224 strategies `nearest_air` / `nearest_ground`.
  - `how-env-works`: §6 now points to the Phase 5 reward.
  - Also the DOCTRINE and ATLAS component docs, the README rows and the CLAUDE.md value weights.
- **[`web-viewer-v2.4.0`](web-viewer-v2.4.0.md)** is tagged on the same commit.

**Compare:** [`project-v3.0.0...project-v3.0.1`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v3.0.0...project-v3.0.1)
