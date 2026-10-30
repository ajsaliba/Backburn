# web/ — notes for Claude (loads only when working in the viewer)

Stack (team decision 2026-10-13): Vite + React 18 + TypeScript + Tailwind (v4 since 2026-10-22, D80: tokens in `@theme` in `src/index.css`, no `tailwind.config.js`) + Three.js via React Three
Fiber + drei, uPlot for charts. Human explanation: `docs/how-viewer-works.md`.

| File | Role |
|---|---|
| `src/contract.ts` | mirror of `src/contract.py` — change only via `/contract-change` |
| `src/lib/data.ts` | loads `public/data/` (runs index, maps, gzipped episodes); same shapes as the future API |
| `src/lib/replay.ts` | `Replay`: sparse diffs → full cell state at any frame (keyframes every 20 frames); per-cell ignite/leave minutes, `smouldering(cell)`, `timeAt(position)` |
| `src/lib/fireTiming.ts` | flaming minutes by land cover (mirror of `configs/fire.yaml burn_minutes`) for V5 |
| `src/lib/frameSource.ts` | `FrameSource` seam for the Director (Replay now, LiveSource later, V9) |
| `src/lib/terrain.ts` | world frame (1 unit = 1 m, X east, Z south, centred), `elevationAt()`/`groundY()` height **anywhere** (DEM in the window, procedural outside, levelled pads + reservoir basin) — the only height function |
| `src/lib/landscape.ts` | land cover anywhere (real map in the window, procedural outside) |
| `src/lib/tracks.ts` | precomputed unit tracks: routed trucks (mirror of `src/units/pathing.py`, preferring real roads, D93), Catmull-Rom aircraft paths, altitude rules, heading/bank/pitch |
| `src/lib/episode.ts` | the viewer's one episode shape: `normaliseEpisode` reads today's files and format v2 (`path`, `crew`, `decision`, `ending`, `statuses`, `places`, `header.map`) |
| `src/lib/labels.ts` | ids → words for the screen (policy, map/tile, moisture, unit modes, unit names, hectares); the data files keep their ids |
| `src/components/EpisodePicker.tsx` | top-bar episode list: grouped by real terrain / direction checks and map, policies in words, burned area, keyboard (listbox) |
| `src/lib/roads.ts` | OpenStreetMap roads of the map file (D93): per-cell road class + nearest road point (truck router), `onRoad()` / `nearestDirection()` (vegetation), `meshGroundY()` exact terrain-mesh height |
| `src/lib/noise.ts` | deterministic value noise / fBm for procedural detail |
| `src/lib/camera.ts` | `CameraBus` mailbox: fly-to goal, followed unit, preset view |
| `src/components/Director.tsx` | advances the playhead in `useFrame` (priority −1), throttled `onTick` to React |
| `src/components/Terrain.tsx` | smooth DEM mesh, (8·n)² ground texture (n = window cells, 192), half-float fire-time texture → continuous front (flaming / smouldering / burned), n² WET/FIREBREAK overlay (onBeforeCompile), skirt, pick mesh |
| `src/components/Vegetation.tsx` | instanced cedars/pines/oaks, shrubs, houses (facade texture, night windows); restyles only changed cells |
| `src/components/Fire.tsx` | flame billboards on FLAMING cells only (shader), smoke particle pool, fire point light |
| `src/components/Units.tsx` | primitive helicopter / fire engine + crew / drone driven by `tracks.ts`, **true size** + constant-size icon beyond ~1 km, halo rings, overlap offset, click-to-follow |
| `src/components/LabelDeclutter.tsx` | 10 Hz pass: labels never overlap each other or the HUD; stacked unit labels merged as "+N" |
| `src/components/CameraRig.tsx` | MapControls + keyboard, fly-to (snap for deep links), follow, north-up, compass, ground clearance — no map clamp |
| `src/components/Roads.tsx` | road / street / track / footpath ribbons at true width on the terrain mesh, one mesh per class |
| `src/components/World.tsx` | endless terrain: chunks streamed around the camera (time budget per frame); near the point looked at DETAIL chunks drawn exactly like the window (D94), then forest clumps, then coarse |
| `src/lib/waterPoints.ts` | where each water-point tank is drawn (roadside of its cell, D95), its footprint kept free of trees/houses |
| `src/lib/patch.ts` | a square of cells anywhere (window or chunk) + the shared ground-texture recipe, so outside the window looks like inside |
| `src/components/Logistics.tsx` | assumed dip site (smooth shore + water shader), helibase, staging/ICP, water points — true size |
| `src/components/icons.tsx` | inline SVG icons (no icon library) |
| `src/components/PostFx.tsx` | bloom (three's EffectComposer + UnrealBloomPass), toggle "glow" |
| `src/components/Effects.tsx` | pooled meshes for spot fires and crews caught |
| `src/components/WaterFx.tsx` | water released on the fire as GPU particles (D96): bucket drops (core + mist, aimed, splash) and hose streams (hose line + jet), closed-form drag flight in the vertex shader |
| `src/lib/sky.ts` | the current sun / sky colours, written by Environment each frame, read by the water |
| `src/components/Environment.tsx` | gradient sky dome, sun, haze, stars from the sim clock (night = grounded), sea plane |
| `src/components/SectorGrid.tsx` | debug overlay: 8×8 sectors + each unit's ordered sector |
| `src/components/Hud.tsx` | transport bar + timeline, incident card (clock, wind), side panel (KPIs, uPlot chart, resource roster), legend |

Rules
- Look = the project website's (D112): colours only via the tokens in `src/index.css` (`bg-surface`, `text-muted`, `border-line-soft`, `text-accent-ink`, `text-danger`…; values equal to `site/client/src/index.css`), never raw hex or `white/…` in HUD components, so dark mode keeps working. Buttons: `btn` (outlined), `btn-primary` (ink), `icon-btn`. The mark is `Logo` in `icons.tsx` (same SVG as the site's favicon). Check light **and** dark (Playwright `colorScheme`).
- Per-frame data in refs + `useFrame`; React state only for the throttled frame index (≈10 Hz).
- Never allocate in `useFrame` (reuse pools, matrices, colours); update textures/instances only when
  `replay.version` changes.
- No model files: units are built from primitives.
- Checks: `npm --prefix web run typecheck` and `npm --prefix web run build`.
- The project website publishes this viewer at `/simulator/` (D97): `vite build --mode site` (in `vite.config.ts`:
  no Google Fonts, neutral page text; `IN_SITE` in `App.tsx`: no course name, "← Project site" link). Keep both modes
  working; `site/scripts/check-viewer.mjs` fails the site build if the site copy names the course or loads external files.
  Screenshots of the site copy: `node scripts/site-shots.mjs <dir>` with the site server running.
- Demo data: `uv run python scripts/make_sample_episode.py` (never hand-edit `public/data/`). Roads only:
  `uv run --no-sync python scripts/add_viewer_roads.py` (uses the `data/roads/` cache; `--refresh` downloads again).
- **True size** (REALISM_BRIEF Part C): never scale trees, houses or unit models up to make them visible; use an
  icon/halo of constant screen size instead, and say it in the UI.
- Browser tests: `npx playwright test` (add `PW_CHANNEL=chrome` if Playwright's Chromium is missing);
  `tests/direction.spec.ts` = the end-to-end wind/slope direction check (`?view=top`).
- Screenshots of any deep link: `node scripts/quick-shot.mjs <dir> "name=query"` (preview server on 4173). Things that
  happen while playing (a drop): `SPEED=1 node scripts/burst-shot.mjs <dir> <name> "<query>" 500,1500` (`STEP=1` steps one frame paused).
