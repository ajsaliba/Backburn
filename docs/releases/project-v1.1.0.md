# Wildfire project v1.1.0: sim-v1 frozen, Lebanon tile bank, frozen evaluation sets

**Tag:** `project-v1.1.0` on 8330119 (merge of #1) · **Date:** 2026-10-15 · **Track:** project (the whole repository) · **Contract:** v1 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

The first frozen simulator, and the test set that no training may ever touch.

## What is in it
- **[`python-sim-v0.2.0`](python-sim-v0.2.0.md):**
  - corrected physics (arrival-time spread, crown-fire proxy, effective water);
  - one-divisor reward;
  - bases and an alarm instead of a patrol;
  - a 60-tile Lebanon bank with a geographic hold-out;
  - the **frozen test and validation sets** (tag `test-set-v1`, 2026-10-14).
- **[`python-sim-v1.0.0`](python-sim-v1.0.0.md) = `sim-v1`**, frozen 2026-10-15 (`config_hash 018aa74ef341`): water
  delays a fire instead of stopping it (D1), embers only from flaming cells, crews never retreat into fire.
- **[`web-viewer-v0.3.0`](web-viewer-v0.3.0.md):** measured performance, quality presets, camera and compass fixes,
  Playwright browser tests.

**Compare:** [`project-v1.0.0...project-v1.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v1.0.0...project-v1.1.0)
