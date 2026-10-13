---
name: viewer-dev
description: Work on the 2.5D web viewer in web/ — React + TypeScript + Tailwind (Vite) + React Three Fiber/drei terrain, instanced trees, fire state colouring, unit models and interpolation, replay controls, uPlot metrics, static demo build. Use when touching web/, generating sample episodes for the viewer, or debugging rendering/performance.
---

# Viewer development

Read `web/CLAUDE.md` (component map + perf rules) before editing. Quick facts:

- Run: `npm --prefix web install` once, then `npm --prefix web run dev` → http://localhost:5173
- Data: static files in `web/public/data/` (maps `maps/<id>.json`, episodes `runs/<id>.json.gz`, index
  `runs/index.json`). Regenerate from Python: `uv run python scripts/make_sample_episode.py --policy nearest --seed 0`.
- Types mirror `src/contract.py` in `web/src/contract.ts` — a contract change goes through `/contract-change`.
- Checks: `npm --prefix web run typecheck` and `npm --prefix web run build` (static, deployable to Netlify).

Performance rules (60 fps on an RTX 4050 laptop)
- Per-frame data lives in refs and is applied in `useFrame`; never put the frame index in React state
  that re-renders the scene (the timeline slider is the only exception, throttled).
- Fire states → one `DataTexture` (128×128 RGBA) sampled by the terrain material; update `needsUpdate`
  only when the frame changes.
- Trees → one `InstancedMesh` per tree type; burned trees recoloured via `setColorAt`, never re-created.
- Never import a 3D model file; low-poly units are built from primitives in code.
