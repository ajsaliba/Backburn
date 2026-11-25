# Unreal WildfireSim v1.1.0: first Unreal build, realistic view, objects as data, finer terrain

**Tag:** `unreal-wildfiresim-v1.1.0` · **Date:** 2026-10-17 · **Commit:** `8bf865e` · **Track:** Unreal port

View-only changes: the C++ physics is still sim-v1 and matches Python cell by cell.

## Changes since v1.0.0
- **First Unreal build (D26):** compiled first try with UE 5.8 and VS 17.14 (0 errors, 0 warnings). The Demo view was
  washed out to white; fixed with manual exposure −2 EV (`-WildfireExposure=`) and terrain vertex colours stored
  linearly.
- **Code-only realistic view (D27):**
  - trees and houses that char; flame tongues, smoke and fire light
  - the sun placed from the simulated hour; unit models
  - ~65 fps; no art assets in git
- **Objects built from a data catalog (D28):** what each thing looks like is stored as data in
  `Content/Visuals/objects.json`:
  - 4 Lebanese tree species and maquis
  - 2 village house types, snags and ruins
  - AB 212 helicopter + Bambi bucket, 4×4 engine, quadcopter
  - flames, smoke and wind lean

  The view code is split into one class per kind of thing under `Private/View`. `tests/test_ue_visuals.py` checks the
  catalog.
- **Terrain finer than the cells (D29):** 4 × 4 squares per 30 m cell (7.5 m vertices, 263k vertices), smooth bicubic
  heights, colours blended between cells with natural-looking boundaries.

**Compare:** [`unreal-wildfiresim-v1.0.0...unreal-wildfiresim-v1.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/unreal-wildfiresim-v1.0.0...unreal-wildfiresim-v1.1.0)
