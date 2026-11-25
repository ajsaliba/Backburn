# Wildfire project v2.5.0: Batch 1 gate, baseline 4, Unreal removed, named components, architecture lock

**Tag:** `project-v2.5.0` on 7949528 (`main` after #51–#55) · **Date:** 2026-11-12 · **Track:** project (the whole repository) · **Contract:** v2 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **[`python-sim-v2.0.0-alpha.6`](python-sim-v2.0.0-alpha.6.md):** baseline 4 `line_ahead` (D146), the controllability
  gate (D147), gate fixes G1–G5 (D148–D152), and option (f) (D153–D156).
- **Unreal Engine removed (D157, #52).** Its tags and GitHub Releases are kept. The four notes files that #52 deleted
  were restored in `docs/releases/retired/` by D227.
- **Change-resistant architecture (#53–#55):**
  - 17 named components, each with a plain and a technical doc (`docs/system/`, D160, D162);
  - a dependency rule (D165) and a policy registry (D164);
  - training code removed with a slot kept for it (D168);
  - the **architecture lock** with one CI check per component (D169).
  - Simulator behaviour is unchanged, apart from the doctrine fixes above.

**Compare:** [`project-v2.4.0...project-v2.5.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v2.4.0...project-v2.5.0)
