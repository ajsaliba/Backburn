# web/ — notes for Claude (loads only when working in the viewer)

Stack (team decision 2026-10-13): Vite + React 18 + TypeScript + Tailwind 3 + Three.js via React Three
Fiber + drei, uPlot for charts. Human explanation: `docs/how-viewer-works.md`.

| File | Role |
|---|---|
| `src/contract.ts` | mirror of `src/contract.py` — change only via `/contract-change` |
| `src/lib/data.ts` | loads `public/data/` (runs index, maps, gzipped episodes); same shapes as the future API |
| `src/lib/replay.ts` | `Replay`: sparse diffs → full cell state at any frame (keyframes every 20 frames) |
| `src/lib/terrain.ts` | world frame (1 unit = 1 m, X east, Z south, centred), `elevationAt()`/`groundY()` height **anywhere** (DEM in the window, procedural outside, levelled pads + reservoir basin) — the only height function |
| `src/lib/landscape.ts` | land cover anywhere (real map in the window, procedural outside) |
| `src/lib/tracks.ts` | precomputed unit tracks: routed trucks (mirror of `src/units/pathing.py`), Catmull-Rom aircraft paths, altitude rules, heading/bank/pitch |
| `src/lib/noise.ts` | deterministic value noise / fBm for procedural detail |
| `src/lib/camera.ts` | `CameraBus` mailbox: fly-to goal, followed unit, preset view |
| `src/components/Director.tsx` | advances the playhead in `useFrame` (priority −1), throttled `onTick` to React |
| `src/components/Terrain.tsx` | smooth DEM mesh, 1024² ground texture, 128² state overlay (onBeforeCompile), skirt, invisible pick mesh (hover/double-click) |
| `src/components/Vegetation.tsx` | instanced cedars/pines/oaks, shrubs, houses (facade texture, night windows); restyles only changed cells |
| `src/components/Fire.tsx` | flame billboards (shader), smoke particle pool, fire point light |
| `src/components/Units.tsx` | primitive helicopter / fire engine + crew / drone driven by `tracks.ts`, min on-screen size, ground rings, overlap offset, click-to-follow |
| `src/components/CameraRig.tsx` | MapControls + keyboard, fly-to (snap for deep links), follow, north-up, compass, ground clearance — no map clamp |
| `src/components/World.tsx` | endless terrain: chunks streamed around the camera (time budget per frame), forest clumps |
| `src/components/Logistics.tsx` | reservoir (dip site), helibase, staging/ICP, water points |
| `src/components/icons.tsx` | inline SVG icons (no icon library) |
| `src/components/PostFx.tsx` | bloom (three's EffectComposer + UnrealBloomPass), toggle "glow" |
| `src/components/Effects.tsx` | pooled meshes for drops, sprays, spot fires, crews caught |
| `src/components/Environment.tsx` | gradient sky dome, sun, haze, stars from the sim clock (night = grounded), sea plane |
| `src/components/SectorGrid.tsx` | debug overlay: 8×8 sectors + each unit's ordered sector |
| `src/components/Hud.tsx` | transport bar + timeline, incident card (clock, wind), side panel (KPIs, uPlot chart, resource roster), legend |

Rules
- Per-frame data in refs + `useFrame`; React state only for the throttled frame index (≈10 Hz).
- Never allocate in `useFrame` (reuse pools, matrices, colours); update textures/instances only when
  `replay.version` changes.
- No model files: units are built from primitives.
- Checks: `npm --prefix web run typecheck` and `npm --prefix web run build`.
- Demo data: `uv run python scripts/make_sample_episode.py` (never hand-edit `public/data/`).
