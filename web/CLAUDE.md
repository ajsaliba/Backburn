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
| `src/lib/tracks.ts` | precomputed unit tracks from the **recorded** per-minute `path` only (D98, D122): trucks on the drawn road (recorded road cells laid onto it), Catmull-Rom aircraft curves through the recorded points, the crew's recorded walk, Hermite timing, altitude rules, heading/bank/pitch; V3 (D191): crew walks joined (`crewArc`, `crewPointAt`), bucket pendulum (`sampleSwing`). **Never route a unit here** |
| `src/lib/episode.ts` | the viewer's one episode shape: `normaliseEpisode` reads format v2 (`path`, `crew`, `decision`, `ending`, `statuses`, `places`, `header.map`, `fires`) and older files |
| `src/lib/labels.ts` | ids → words for the screen (policy, map/tile, moisture, unit modes, unit names, hectares); the data files keep their ids. Maps and tiles are named from the tile catalogue (`tileName`: "place, caza", D194); never show a raw tile id |
| `src/components/EpisodePicker.tsx` | top-bar episode list: grouped by real terrain / direction checks and map, policies in words, burned area, keyboard (listbox) |
| `src/lib/roads.ts` | OpenStreetMap roads of the map file (D93): per-cell road class + nearest road point (`nearest()`: recorded truck points onto the ribbon), `onRoad()` / `nearestDirection()` (vegetation), `meshGroundY()` exact terrain-mesh height |
| `src/lib/noise.ts` | deterministic value noise / fBm for procedural detail |
| `src/lib/camera.ts` | `CameraBus` mailbox: fly-to goal, followed unit, preset view |
| `src/components/Director.tsx` | advances the playhead in `useFrame` (priority −1), throttled `onTick` to React |
| `src/components/Terrain.tsx` | smooth DEM mesh, (8·n)² ground texture (n = window cells, 192), half-float fire-time texture → continuous front (flaming / smouldering / burned), n² WET/FIREBREAK overlay (onBeforeCompile), skirt, pick mesh |
| `src/components/Vegetation.tsx` | instanced cedars/pines/oaks, shrubs, houses (Lebanese facade texture, night windows, parapets, hip roofs, rooftop tanks, solar heaters, balconies, D127); restyles only changed cells |
| `src/components/Fire.tsx` | flames by fuel on FLAMING cells as crossed-plane 3D tufts (D199) + a flame wall on the front edges, crown flames on the drawn trees via `lib/crowns.ts`, GPU embers, smoke plumes, steam where water meets fire, fire point light (D195) |
| `src/lib/treeChunks.ts` | trees in 960 m chunks (culling) + far 3D shapes beyond 1.4 km (D199) |
| `src/lib/shadowCache.ts` · `src/components/UnitShadows.tsx` | cached sun shadow map (redrawn on sun step / view snap / dirty) + the units' own per-frame shadow pass (D199) |
| `src/components/RenderPump.tsx` | render on demand when paused and idle (D199) |
| `src/lib/fireNoise.ts` | baked tileable noise for the flames (D199) |
| `src/lib/episodeReset.ts` | clears per-episode state outside the scene (D198) |
| `src/components/ThinkingOrb.tsx` | the loading / computing orb (D200) |
| `src/lib/consoleSize.ts` | the console's three sizes (Rail · Panel · Large), keys `[` `]`, remembered per browser, deep link `?console=` (D202) |
| `src/lib/crowns.ts` | where the drawn trees stand per cell (Vegetation writes, Fire reads) for crown flames (D195) |
| `src/components/Units.tsx` | places the models along `tracks.ts`: **true size** + constant-size icon beyond ~1 km, halo rings, overlap offset, click-to-follow, wheel roll + steering, contact shadows (D127); V3 (D191): bucket on its pendulum, crew in single file, fire shelters (caught), amber ring + chevron (retreat), recorded target marker |
| `src/components/UnitModels.tsx` | the unit models: from vetted model files (D192, `lib/unitAssets.ts`) the helicopter (Bell 212 size, Lebanese Air Force two-tone, rotors turning, nav lights, our Bambi bucket), the firefighter (`Figure`: Walk clip by metres walked, Idle, work poses added in code: digging, hose; `CrewPose`), the hand crew's army truck (`CrewTruck`); from primitives (D127) the 4×4 wildland engine, fire shelter, drone |
| `src/lib/unitAssets.ts` | loads and prepares the vetted unit and helibase models once (D192): axes, true-size scale, paint (vertex colours), moving parts on their pivots, the firefighter's skinned parts merged |
| `src/lib/helibase.ts` | the helibase layout (D192): turned to the first frame's wind, three pads in a row across it (22 m apart, ≤ 22 m from the record); shared by Logistics (draws) and Units (parks each helicopter on its pad, into the wind) |
| `src/lib/debug.ts` | `DEBUG_TOOLS`: dev server or `VITE_VIEWER_DEBUG=1` builds only (D192) |
| `src/components/UnitFx.tsx` | followed unit's **recorded** route (Line2, solid past / dashed ahead), rotor downwash dust, engine dust on dirt (D127) |
| `src/lib/vehicleLook.ts` | shared vehicle materials + PMREM sky reflection on vehicles only, rebuilt when the light changes (D127) |
| `src/components/LabelDeclutter.tsx` | 10 Hz pass: labels never overlap each other or the HUD; stacked unit labels merged as "+N" |
| `src/components/CameraRig.tsx` | MapControls + keyboard, fly-to (snap for deep links), follow (wheel zoom keeps it, a press on the map ends it), north-up, compass, ground clearance — no map clamp |
| `src/components/Roads.tsx` | road / street / track / footpath ribbons at true width on the terrain mesh, one mesh per class, surface textures along the road (markings, ruts) + gravel shoulders (D127) |
| `src/components/World.tsx` | endless terrain: chunks streamed around the camera (time budget per frame); near the point looked at DETAIL chunks drawn exactly like the window (D94), then forest clumps, then coarse |
| `src/lib/waterPoints.ts` | where each water-point tank is drawn (roadside of its cell, D95), its footprint kept free of trees/houses; lake points are kept once and not drawn (`drawnWaterSites`, D181) |
| `src/lib/groundMaterial.ts` | the ground's material detail (D180): five Poly Haven ground textures as two texture arrays + `groundPatch`, the shader patch every detailed ground material takes (three tile sizes, height blend, normal maps, triplanar rock). Colour = macro colour × texture ÷ its average |
| `src/lib/patch.ts` | a square of cells anywhere (window or chunk) + the shared ground-texture recipe, so outside the window looks like inside |
| `src/components/Logistics.tsx` | dip site (smooth shore + water shader + interactive patch), helibase (D192: hardstand, three landing decks with edge lights, hangar, fuel bowser, water tank, windsock on the recorded wind, floodlights, access road), staging/ICP, water points — true size |
| `src/lib/waterSim.ts` | dip-site wave simulation (D125): GPU heightfield in SI units, rotor downwash (momentum theory) + bucket displacement (Archimedes) |
| `src/components/icons.tsx` | inline SVG icons (no icon library) |
| `src/components/PostFx.tsx` | bloom (three's EffectComposer + UnrealBloomPass, 4× MSAA target), toggle "glow" |
| `src/components/FireHistory.tsx` | hourly perimeter isochrones (marching squares on `igniteT`), spread path + arrows, ignition markers, DEM peak labels (D128) |
| `src/components/SensorView.tsx` | followed aircraft's EO/IR camera, picture-in-picture (render target every 4th frame, scissor blit, D129) |
| `src/components/RidePanels.tsx` | Orbit/Chase/Cockpit buttons, unit card (order, status, recorded reason and target, telemetry, activity strip over the episode, D191), sensor HUD frame (D129) |
| `src/lib/selection.ts` | followed unit's telemetry, PIP layout, SYMBOL_LAYER (map symbols the sensor does not see) (D129) |
| `src/lib/mapMode.ts` | 2D topographic map: `TOPO` uniforms + `topoPatch` for every ground material (D130) |
| `src/components/Analysis.tsx` | side-panel key events, rate of spread, elevation profile, water log (D131) |
| `src/components/WindFlow.tsx` | wind streamlines from the recorded wind (D131) |
| `src/components/Effects.tsx` | pooled meshes for spot fires and crews caught |
| `src/components/WaterFx.tsx` | water released on the fire as GPU particles (D96): bucket drops (core + mist, aimed, splash) and hose streams (hose line + jet), closed-form drag flight in the vertex shader |
| `src/lib/sky.ts` | the current sun / sky colours, written by Environment each frame, read by the water |
| `src/components/Environment.tsx` | gradient sky dome, sun, haze, stars from the sim clock (night = grounded), sea plane |
| `src/components/FireLines.tsx` | V3 (D191): the LINE strip (scraped + cleared band) through every recorded `firebreak` cell, growing from the minute its crew is at the cell to the recorded minute; one mesh per layer, `aReveal` + one `uNow` uniform |
| `src/components/SectorGrid.tsx` | debug overlay: 8×8 sectors + each unit's ordered sector |
| `src/tokens.css` | **the one design-token file** (D179): colours of both themes, type scale (`text-micro` … `text-display`), layout sizes (`--bar-h`, `--rail-w`, `--panel-w`, `--drawer-h`, `--edge`), motion |
| `src/components/Shell.tsx` | the HUD around the map (D179; the picture is at the top of the file): `Console` (rail + one panel over the map: Command / Incident / Layers / Live), `Dock` (transport bar), `ChartsDrawer` (charts + events / water log over the bottom of the map) |
| `src/lib/layers.ts` | layers and the truth view (D174, D175): `LAYERS` shared state, `cellOverlay` (the one per-cell colour function: wet time left, firebreak, put-out, heat, arrival), `TRUTH_RGB` / `truthClass`, the three views (`VIEWS`, `viewOf`, `setView`) |
| `src/components/TruthView.tsx` | the raw truth view (2D canvas, north up, one square per cell, recorded unit dots, events on their cell); `window.__truth` for the truth check. **Never smooth or interpolate here** |
| `src/components/UnitPaths.tsx` | "Unit paths" layer: every unit's recorded path so far (draw range, nothing routed) |
| `src/components/LiveBar.tsx` | live mode start form, in the console's Live panel (tile from a list grouped by governorate · type from `public/data/tiles.json`, D189; commander, seed, start hour → setup view); `LiveSetup` (click the ignition, wind, hour, commander → `?ign&wind`) and `WindShift` (mid-run) (D197) |
| `src/components/IgnitionMarker.tsx` | live setup: the chosen ignition (ring + column of light, constant screen size from far) from `bus.mark` (D197) |
| `src/lib/probe.ts` | `window.__viewer` (seek, drawn unit positions, the cell classes the terrain draws) for `scripts/truth-check.mjs` |
| `src/components/Hud.tsx` | transport bar + timeline (typed event marks, D196), status strip `IncidentCard` (clock + speed, wind, burned, value lost, units; D196), side panel (KPIs, uPlot chart, resource roster), legend |

Rules
- Look (V7 "Fireline", D205, replaces the D200 colours): the palette in `src/tokens.css` (Char, Smoke, Ash, Nomex yellow + 75/50/25 % steps); Nomex yellow is the interface accent; orange / red (`--fire`, `--danger`) ONLY for fire and danger. Data labels use `telemetry` (small capitals); one font family, Inter, everywhere (`font-mono` maps to it, D206); surfaces carry faint contour lines (`--topo`, `scripts/make-topo.mjs`); `heat-fill` for progress; `hazard` only for an escaped fire or a crew caught. Colours only via tokens, dark by default and light under `[data-theme="light"]`; never raw hex in HUD components. Cards: `card` (20 px corners, thin border, soft shadow, hover lift), plates `glass` (no backdrop blur over the canvas), trend `chip`, one sans (Inter), tabular figures. The console (`Shell.tsx`, D202) has three sizes and is never hidden: Rail 72 · Panel 360 · Large 600 (`lib/consoleSize.ts`); one indicator (soft yellow pill + 3 px bar) glides between sections; sections cross-fade and keep their scroll. Surfaces: `surface` (glass-lite: smoke → char gradient, top highlight, contour lines, shadow, no blur), `glass` = surface with 16 px corners; backdrop blur only on the small status `card`s. One 8 px grid (`--edge`): rail, panel, cards, drawer share edges, gaps and radii (20 surfaces / 16 plates). `section-title` = a group's title, `.glass` = a flat plate over the map. Buttons: `btn` (outlined), `btn-primary` (solid accent: Nomex yellow dark, char light), `icon-btn`; the selected option of a group is accent text on a soft pill. The mark is `Logo` in `icons.tsx`. Layout (D179, `docs/audit/viewer/v1.5/REPORT.md` §2): the map fills the window, every HUD part is a plate in a fixed place on an edge (`components/Shell.tsx`); panels open over the map and never resize the canvas; a plate beside the console or above the drawer takes `hud-clear-*`; a new HUD plate gets `.glass` or `data-hud` so labels stay off it. Sizes, type and motion only from `src/tokens.css`. Motion only on a state change. The top bar lies over the map and keeps the dark tokens (`.console-dark`) in both themes. Check 1600 × 900 and 1280 × 720 (`SHOT_SIZE=1280x720 node scripts/quick-shot.mjs …`). Check dark **and** light (`?theme=light`). Exception: the sensor HUD over the camera picture uses `--sensor-ink` / `--sensor-rec`, the same in both themes (D129).
- Per-frame data in refs + `useFrame`; React state only for the throttled frame index (≈10 Hz).
- Never allocate in `useFrame` (reuse pools, matrices, colours); update textures/instances only when
  `replay.version` changes.
- Model files (D192): vetted third-party GLB models are allowed in `public/models/` (units, sites, trees). Vetted = a free licence that lets the file sit in this repository (CC0, or CC BY 4.0 with the credit line), checked on the model page, at true size, low-poly (≲ 5k triangles for a unit), and a row in `web/ASSETS.md` in the same commit: file, credit line ("<title>" by <author>, <page URL>, CC BY 4.0), what it is used for, and every change made in code (scale, paint, merged parts, axes). Load them once per page (`lib/unitAssets.ts` for units and the helibase, `lib/treeModels.ts` for trees and sites), share the geometries, keep moving parts on their own pivots, merge the rest into one mesh. The fire engine and the drone are still built from primitives. Ground textures: `public/textures/ground/` (V2c), same rule.
- Debug tools (D192, `lib/debug.ts`): helpers made for screenshots and checks (`?dist=`, `window.__viewer.crews()`, `.events()`, `.heliSpeeds()`) exist only in the dev server or a build made with `VITE_VIEWER_DEBUG=1`; the published build does not carry them. The truth / draw / scene checks use only the probe calls every build has.
- Checks: `npm --prefix web run typecheck` and `npm --prefix web run build`.
- The project website publishes this viewer at `/simulator/` (D97): `vite build --mode site` (in `vite.config.ts`:
  no Google Fonts, neutral page text; `IN_SITE` in `App.tsx`: no course name, "← Project site" link). Keep both modes
  working; `site/scripts/check-viewer.mjs` fails the site build if the site copy names the course or loads external files.
  Screenshots of the site copy: `node scripts/site-shots.mjs <dir>` with the site server running; the hero clip: `node scripts/site-hero-video.mjs <dir>`. Run both after a change to the map's size or position: the clip must end on `hero-map.jpg`.
- Demo data: `uv run python scripts/make_sample_episode.py` (never hand-edit `public/data/`). Roads only:
  `uv run --no-sync python scripts/add_viewer_roads.py` (uses the `data/roads/` cache; `--refresh` downloads again).
- **No cell squares** (D195): the terrain draws every per-cell state as a smooth, warped, anti-aliased shape (`smoothCover` in `Terrain.tsx`); only a cell's core must show its exact state. Never add a per-cell colour that shows the grid (the truth view is the one exception).
- **True size** (REALISM_BRIEF Part C): never scale trees, houses or unit models up to make them visible; use an
  icon/halo of constant screen size instead, and say it in the UI.
- Browser tests: `npx playwright test` (add `PW_CHANNEL=chrome` if Playwright's Chromium is missing);
  `tests/direction.spec.ts` = the end-to-end wind/slope direction check (`?view=top`).
- **Truth first** (VIEWER_PLAN_2026-11-14): the viewer only draws what the episode records. Missing data → a "no data" state and a row in `docs/audit/viewer/DATA_REQUESTS.md`, never a guess. After any change to how cells or units are drawn, run the truth check: `uv run python scripts/viewer_truth_reference.py ref.json` (repo root), then `node scripts/truth-check.mjs <out> ref.json` (preview on 4173); pass = 100 % of cells, units within 1 cell. The reference covers every run of `public/data/runs/index.json` (D193; `--runs <id …>` for some) and CI runs a sample of it on every PR (`integration.yml` job `viewer-truth`: 3 episodes × 5 frames, decorative layers off, D203; software WebGL is too slow for the full check). After any change to the terrain shader, drops or sprays also run `node scripts/draw-check.mjs <out>` (V6: `SWITCH_FROM=<run>,<run>` runs both checks right after switching episodes in the page) (the GPU's own pixels vs the episode, 0 cells wrong; drops hover `drop_min`; jets from the recorded nozzle onto the recorded cell). After any change to trees or houses also run `node scripts/scene-check.mjs <out>` (0 overlapping houses; burned cells show no leaves, only charred trunks, and roofless houses). After a change to the Fire history layer run `node scripts/spread-check.mjs <out> ref.json` (the drawn hourly heads vs the simulator's, D202). FPS table: `node scripts/fps-table.mjs <out>`; live: `node scripts/live-check.mjs <out> <name>`.
- Screenshots of any deep link: `node scripts/quick-shot.mjs <dir> "name=query"` (preview server on 4173). Things that
  happen while playing (a drop): `SPEED=1 node scripts/burst-shot.mjs <dir> <name> "<query>" 500,1500` (`STEP=1` steps one frame paused).
