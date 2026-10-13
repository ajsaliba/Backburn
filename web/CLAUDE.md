# web/ — notes for Claude (loads only when working in the viewer)

Stack (team decision 2026-10-13): Vite + React 18 + TypeScript + Tailwind 3 + Three.js via React Three
Fiber + drei, uPlot for charts. Human explanation: `docs/how-viewer-works.md`.

| File | Role |
|---|---|
| `src/contract.ts` | mirror of `src/contract.py` — change only via `/contract-change` |
| `src/lib/data.ts` | loads `public/data/` (runs index, maps, gzipped episodes); same shapes as the future API |
| `src/lib/replay.ts` | `Replay`: sparse diffs → full cell state at any frame (keyframes every 20 frames) |
| `src/lib/terrain.ts` | world frame (1 unit = 1 m, X east, Z south, centred), `groundY()` bilinear height |
| `src/components/Director.tsx` | advances the playhead in `useFrame` (priority −1), throttled `onTick` to React |
| `src/components/Terrain.tsx` | DEM mesh + land-cover/fire `DataTexture` + emissive glow for burning cells |
| `src/components/Vegetation.tsx` | instanced trees/shrubs/houses; restyles only changed cells |
| `src/components/Units.tsx` | primitive helicopter/truck/drone, interpolated positions, labels |
| `src/components/Effects.tsx` | pooled meshes for drops, sprays, spot fires, crews caught |
| `src/components/Environment.tsx` | sun/sky/fog from the sim clock (night = grounded), sea plane |
| `src/components/SectorGrid.tsx` | debug overlay: 8×8 sectors + each unit's ordered sector |
| `src/components/Hud.tsx` | timeline, metrics, wind compass, uPlot chart, unit table, legend |

Rules
- Per-frame data in refs + `useFrame`; React state only for the throttled frame index (≈10 Hz).
- Never allocate in `useFrame` (reuse pools, matrices, colours); update textures/instances only when
  `replay.version` changes.
- No model files: units are built from primitives.
- Checks: `npm --prefix web run typecheck` and `npm --prefix web run build`.
- Demo data: `uv run python scripts/make_sample_episode.py` (never hand-edit `public/data/`).
