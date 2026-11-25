# Wildfire project v2.1.0: speed, 384² tiles, a viewer with real roads and water

**Tag:** `project-v2.1.0` on 9c528ed (`main`, release notes of `web-viewer-v1.1.0`) · **Date:** 2026-10-27 · **Track:** project (the whole repository) · **Contract:** v2 ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **Speed (#28):** optional Numba kernels with identical results (D86), the threat map on the pooled grid (D88), and
  the window W = 192 chosen by the team (D89).
- **384² tiles (D90, D91):** the central 256² is identical to v1. Hold-out sizes are kept 3 km from every test and val
  tile.
- **[`web-viewer-v1.1.0`](web-viewer-v1.1.0.md):** real OpenStreetMap roads (D93), surroundings that match the window
  (D94), roadside water points (D95) and realistic water (D96). The viewer is also served by the website at
  `/simulator/`.
- A security override for the site (undici, #30).

**Compare:** [`project-v2.0.0...project-v2.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v2.0.0...project-v2.1.0)
