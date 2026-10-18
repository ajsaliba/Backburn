# Web viewer v0.3.0: measured performance, quality presets, camera and compass fixes

**Tag:** `web-viewer-v0.3.0` · **Date:** 2026-10-15 · **Commit:** `8330119` (PR #1) · **Track:** web viewer

## Changes since v0.2.0
- **Performance, measured first** (`4bf17a0`).
  - `?perf=1` overlay + `window.__perf`: FPS, p95 frame time, draw calls and triangles over all passes, memory.
  - Switch-off flags for each effect.
  - The old scene drew 24.2 M triangles per frame, ~22 M of them trees drawn twice (camera + shadow pass).
- **Quality presets Low / Medium / High** (`?quality=`) with an automatic mode. Tree budgets 10k / 25k / 50k, shadows
  and bloom by preset, DPR caps.
  - Measured on an Intel iGPU: Low runs at ~30 FPS (was ~10).
- **Camera (V1):**
  - Free navigation stays within the window + 2 km, or within 1.5 km of the helibase / a reservoir.
  - Fixed: "north up" turned the wrong way and shook around south.
  - WebGL context-loss overlay with a Reload button.
- **Compass (V7/V8):**
  - The north arrow was mirrored; fixed.
  - The wind dial turns with the camera and shows km/h first.
  - Disabled drones are hidden everywhere.
- **Browser tests:** Playwright (`web/tests/smoke.spec.ts`) checks loading, playback, GPU, north-up and flight to
  every edge. The report tool `web/scripts/viewer-report.mjs` saves screenshots and RTX numbers.
- Sample runs regenerated on the frozen simulator sim-v1.
- `@react-three/drei` 9.114 → 9.122 (production npm advisories).

**Compare:** [`web-viewer-v0.2.0...web-viewer-v0.3.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v0.2.0...web-viewer-v0.3.0)
