# Web viewer v0.2.0: realistic unit motion, logistics, endless world, new UI

**Tag:** `web-viewer-v0.2.0` · **Date:** 2026-10-13 · **Commit:** `aaa4fae` · **Track:** web viewer

## Changes since v0.1.0
- **Unit tracks are computed ahead of playback** (`lib/tracks.ts`). Trucks follow the simulator's routing rules between
  the 1-minute samples. Aircraft fly Catmull-Rom paths with bank and pitch, at an altitude that follows the terrain and
  the fire: they climb over smoke, descend to drop height, hover at the dip site and land.
- **Logistics:** reservoir (dip site) with ripples, helibase, staging/ICP, water points.
- **Endless world:** procedural terrain streams around the camera, with no map clamp. Sky, stars and sun follow the
  camera.
- **Redesigned UI:**
  - top bar, incident card, camera toolbar (helibase / reservoir / north)
  - KPI side panel with a resource roster (click a unit to follow it)
  - scrubbable timeline, help dialog, keyboard shortcuts, deep links (`view`, `follow`)
- Flames and smoke, bloom, camera rig.

**Compare:** [`web-viewer-v0.1.0...web-viewer-v0.2.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v0.1.0...web-viewer-v0.2.0)
