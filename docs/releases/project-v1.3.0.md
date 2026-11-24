# Wildfire project v1.3.0: Unreal Engine port and continuous integration

**Tag:** `project-v1.3.0` on 806e4b3 (`main` after #7–#9) · **Date:** 2026-10-17 · **Track:** project (the whole repository) · **Contract:** v1 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **Unreal Engine 5.8 track (later retired, D157):**
  - [`unreal-wildfiresim-v1.0.0`](retired/unreal-wildfiresim-v1.0.0.md): a C++ port of sim-v1 with a Python bridge
    and parity tests.
  - [`unreal-wildfiresim-v1.1.0`](retired/unreal-wildfiresim-v1.1.0.md): the first Unreal build, a realistic view,
    objects as data, finer terrain.
  - [`unreal-wildfire-v1.0.0`](retired/unreal-wildfire-v1.0.0.md): a standalone UE 5.8 project, copied into
    `unreal/Wildfire` (#7).
- **GitHub Actions (#8):** tests, a viewer build, team-rule checks and a weekly health run. Dependabot also started
  (#9).
- **[`web-viewer-v1.0.1`](web-viewer-v1.0.1.md):** a build toolchain update.

**Compare:** [`project-v1.2.0...project-v1.3.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v1.2.0...project-v1.3.0)
