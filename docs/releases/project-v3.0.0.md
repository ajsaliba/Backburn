# Wildfire project v3.0.0: contract v3, sim-v3 frozen (Phase 5)

**Tag:** `project-v3.0.0` on 2e1cadb (= `sim-v3` = `python-sim-v3.0.0`; merged into `main` by #60) · **Date:** 2026-11-24 · **Track:** project (the whole repository) · **Contract:** **v3** (major: the reward terms changed) ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

The simulator, reward and training settings that the two 72-hour training runs start from.

## What is in it
- **[`python-sim-v3.0.0`](python-sim-v3.0.0.md) = `sim-v3`:**
  - the audit of 2026-11-24, with stuck-unit rules (D214) and the wind adjustment factor (D215);
  - the Phase 5 reward and land values (D216);
  - average-weather scenarios, with `bank_38` excluded (D217);
  - the frozen val-v2 / test-v2 sets (D218, tag `test-set-v2`);
  - helicopter speeds (D219);
  - **contract v3** (D221);
  - training updates and the abstract MDP (D222–D224);
  - an escape penalty that is never cheaper than burning on (D225);
  - a KL penalty towards the cloned policy (D226).
- **Viewer:** slow playback and a zoomable timeline. Both shipped in [`web-viewer-v2.4.0`](web-viewer-v2.4.0.md) on the
  merge commit.

## Numbers (val-v2, 60 fires, mean return)
nearest −1.085 · line_ahead −1.177 · abstract MDP Q-learning −1.549 · value iteration −1.906 · do-nothing −2.645 ·
random −2.742. In the 30-min PPO learnability run, PPO scored −0.51 against −0.45 for nearest: it is not yet better
than the rule it copied (reported, rule 5).

**Compare:** [`project-v2.7.0...project-v3.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v2.7.0...project-v3.0.0)
