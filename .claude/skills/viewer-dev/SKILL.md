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
- Browser tests: `cd web && npx playwright test` (production build, RTX flags; `PW_CHANNEL=chrome` uses the installed
  Chrome if Playwright's Chromium is missing). `web/tests/direction.spec.ts` = end-to-end wind/slope direction check.
  Known flake: the 4-direction flight's edge-stop check fails ~1 in 3 (pre-existing, see how-viewer-works.md).
- Look at a change: `npm run preview -- --port 4173` (background) + `node scripts/quick-shot.mjs <dir> "name=query"`;
  before/after report: `node scripts/viewer-report.mjs <label>`. Deep links: `?run=&t=&paused=1&view=fire|top|…`.
  Always say which GPU a number came from (`?perf=1` overlay).

Look rules (REALISM_BRIEF Part C)
- **True size.** Never scale trees, houses or unit models up to make them visible; use a constant-size icon/halo
  beyond ~1 km and say it in the UI. Keep forest density via trees per cell, not bigger trees.
- Fire comes from the per-cell ignite/leave minutes (`Replay.igniteT/leaveT`, `lib/fireTiming.ts`): flaming /
  smouldering / burned; flames only while flaming. `fireTiming.ts` mirrors `configs/fire.yaml burn_minutes`.
- Labels go through `LabelDeclutter` (no overlaps, never over `.glass` HUD panels or the top bar).
- Interface design: `web/CLAUDE.md` Rules (D144): square, thin lines, tokens only, dark and light.
- The Director reads a `FrameSource` (`lib/frameSource.ts`); don't make scene code depend on "the file is complete".

Performance rules (60 fps on an RTX 4050 laptop; the draw-call target was dropped 2026-10-16)
- Per-frame data lives in refs and is applied in `useFrame`; never put the frame index in React state
  that re-renders the scene (the timeline slider is the only exception, throttled).
- Fire → a half-float fire-time texture built once per episode + a `uNow` uniform per frame; WET/FIREBREAK →
  one 128² `DataTexture`, `needsUpdate` only when the frame changes.
- Trees → one `InstancedMesh` per tree type; burned trees recoloured via `setColorAt`, never re-created.
- Model files only when vetted (D192, `web/CLAUDE.md` Rules): free licence that allows the file in the repo (CC0 / CC BY 4.0 with credit), true size, low-poly, a row in `web/ASSETS.md` in the same commit; load once (`lib/unitAssets.ts`, `lib/treeModels.ts`). Debug helpers (`?dist=`, `crews()`, `events()`, `heliSpeeds()`) only in dev / `VITE_VIEWER_DEBUG=1` builds.
