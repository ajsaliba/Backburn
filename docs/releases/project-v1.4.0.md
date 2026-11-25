# Wildfire project v1.4.0: SIM-V2 begins (16 spread directions, wind walk), versions and release notes

**Tag:** `project-v1.4.0` on 5038707 (`main` after #10–#15) · **Date:** 2026-10-18 · **Track:** project (the whole repository) · **Contract:** v1 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **D59 (team): Python is the only simulator.** Unreal is frozen at sim-v1 as a viewer only
  ([`unreal-wildfiresim-v1.1.1`](retired/unreal-wildfiresim-v1.1.1.md)).
- **[`python-sim-v2.0.0-alpha.1`](python-sim-v2.0.0-alpha.1.md):** 16 spread directions (knight moves), a wind that
  wanders (wind walk), a per-fuel smoulder cap mechanism, and behaviour-neutral speed-ups.
- **Versions and release notes (#13):** `docs/releases/`, one tag line per simulator, and a workflow that publishes
  GitHub Releases.
- **CI (#14, #15):** a simulator ↔ viewer integration job, and checkouts that fetch tags for the frozen-set check.

**Compare:** [`project-v1.3.0...project-v1.4.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v1.3.0...project-v1.4.0)
