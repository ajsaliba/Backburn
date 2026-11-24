# Python simulator v3.0.0: sim-v3 frozen (Phase 5 rules, contract v3 reward, training settings)

**Tag:** `python-sim-v3.0.0` = marker tag `sim-v3`, both on commit 2e1cadb of branch `phase5/rules` (not merged into
`main`) · **Date:** 2026-11-24 · **Track:** Python simulator ·
**`sim_version`:** 3 · **`config_hash`:** `ed3679a7f49d` (W 192)

The simulator, reward and training settings the two 72 h training runs (seeds 0 and 1) start from. `sim_version` goes
from 1 to 3: it was never bumped after sim-v1, and sim-v2 was never tagged (the alphas `python-sim-v2.0.0-alpha.*` were
its pre-releases). Full report: [`docs/audit/simv3/PHASE5_REPORT.md`](../audit/simv3/PHASE5_REPORT.md).

## Changes since v2.0.0-alpha.5
- **Phase 5 rules (D216–D220):** reward in value units with seven terms (value lost + ½ of water-put-out cells, village
  exposure, burning cell-minutes, helicopter flight minutes, crews caught, fire-out bonus, escape); average days of
  spring / summer / fall, winds ≤ 20 km/h with a smooth drift; frozen v2 evaluation sets (tag `test-set-v2`).
- **Contract v3 (D221):** only the reward terms change; `CONTRACT_VERSION` 3 in Python, TypeScript and the episode
  header; the viewer reads v1–v3 episodes; demos re-recorded.
- **Escape is never a cheap exit (D225):** penalty = max(projected path value, 2 × value lost, 3 × the value the fire
  reaches before 6 h). Hard v1 val set: escaping cheaper than burning on 16 / 23 → 0 / 23; val-v2 order unchanged.
- **Training (D222–D224, D226):** measured reward scale, val-v2 evaluations every 25k decisions next to nearest and
  do-nothing, health flags, loader refuses models of another contract, abstract MDP (value iteration + Q-learning),
  KL penalty towards the behaviour-cloned policy (β 0.5 → 0 over 20 % of the decisions), entropy 0.002 → 0.0005.

## Numbers (val-v2, 60 fires, mean return, 95 % CI in the report)
| policy | return |
|---|---|
| nearest | −1.085 |
| line_ahead | −1.177 |
| abstract MDP, Q-learning | −1.549 |
| abstract MDP, value iteration | −1.906 |
| do_nothing | −2.645 |
| random | −2.742 |

30-min PPO learnability run (12 val-v2 fires): PPO −0.51, nearest −0.45, do-nothing −1.63: the critic learns
(explained variance 0.93), the policy is not yet better than the rule it copied.

## Known limits
- `budget.decisions_per_s` is still the plan value 75; this PC measured 33.1 with learning. It is to be set from the
  slower training PC × 0.95 before the 72 h runs, in **sim-v3.1** (`python-sim-v3.1.0`); the tags of v3.0.0 stay.
- line_ahead scores below nearest on both evaluation sets (accepted as a finding).
- Tests: 474 passed, 2 expected failures (2026-11-24, i7-13650HX).

## Update 2026-11-25 (appended, D227)
- The tags have not moved. `phase5/rules` was merged into `main` by #60 (merge commit 09f0298), so 2e1cadb is now on
  `main`. The line above that says "not merged into `main`" was true when it was written.
- The project version that contains this release is [`project-v3.0.0`](project-v3.0.0.md). The docs that followed it
  are in [`project-v3.0.1`](project-v3.0.1.md), and the viewer side is in [`web-viewer-v2.4.0`](web-viewer-v2.4.0.md).
