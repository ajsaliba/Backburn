# Viewer plan: visual phase (replaces BATCH2_VIEWER.md) · 2026-11-14

**For:** Claude Code (Charbel + Antonios) · **Base:** `main` after the cleanup-merge PR
**Read first:** this file, `docs/audit/simv3/VIEWER_GAPS_2026-11-10.md`, `docs/system/` (architecture + lock), the `viewer-dev` skill.
**Goal:** a viewer that shows **exactly** what the simulator did, looks like **Lebanon**, and is ready for drones.

## Rules (all batches)
1. **The viewer only draws.** Every position, cell state, drop, status and number comes from the episode file / live stream.
   Interpolate between frames for smoothness only. Never invent a path, a fire or a sensor reading.
2. **No backend changes** (`src/`, `configs/`, contract). If the viewer needs data that isn't recorded, write it in
   `docs/audit/viewer/DATA_REQUESTS.md` (field, why, format) and draw a clear "no data" state. Don't fake it.
3. One branch per batch (`viewer/v1-truth`, `viewer/v2-terrain`, …), commit locally, the human pushes, PRs with
   "Create a merge commit", no rebase. Respect the architecture lock (D169).
4. **Performance:** Chrome on the NVIDIA GPU (check `?perf=1` shows "RTX 4050"). Budget: **≥ 45 fps replay, ≥ 30 fps live**
   on the laptop at the default quality. Heavier effects are allowed, but behind a quality setting (Low / Medium / High),
   with Medium as the default.
5. **Every batch ends with:** webapp-testing screenshots in `docs/audit/viewer/<batch>/`, 0 console errors, the fps table,
   and docs updated (viewer docs, `docs/BACKLOG.md`, WORKLOG, a §16 decision row for each design choice).
6. Third-party assets: check and record the license first (`web/ASSETS.md`: name, source, license, author). GLB only,
   compressed (Draco/Meshopt), with LOD.

## Skills to use
| When | Skill |
|---|---|
| Always first | `viewer-dev` (ours), `modern-web-guidance` |
| Every check | `webapp-testing` (Playwright: screenshots, console, pixel/truth checks), `sanity-check`, `realism-audit` |
| HUD, panels, layout | `frontend-design`, `impeccable`, `design:design-critique`, `design:accessibility-review`, `design:ux-copy` |
| Motion | `emil-design-eng`, `improve-animations`, `animation-performance`, `choreograph`, `review-animations`, `animation-vocabulary` |
| Charts (sensors, metrics) | `dataviz` |
| Map data (only if rebuilt) | `map-tiles` |
| Website (separate) | `site-dev`, `taste-skill` |

## Resources
- **3D models:** https://polyfork.dev/assets (free low-poly GLB + ES modules; helicopters, fire engine, pine trees,
  buildings, fire station). Use them as a base; HD or added detail where it's close to the camera. License check first.
- **Fire / particles (WebGPU):** https://threejs.org/examples/webgpu_volume_fire.html ·
  https://threejs.org/examples/webgpu_particles.html. Our stack is React Three Fiber on WebGL. Test a WebGPU path
  behind a flag first (`?renderer=webgpu`), with WebGL kept as the fallback. Switch the default only if it's stable and
  faster on the laptop. If it isn't, build the same look with WebGL instanced particles.

---

## V1: truth and layers (first; everything else is checked against it)
- **View modes:** 3D, 2D (top-down map), and a **truth overlay** (raw cells, recorded unit positions as dots,
  drops/sprays on their exact cell).
- **Layers (toggles):** normal · heat / IR (fire intensity, flame length) · threat / arrival map · wet cells (time left) ·
  firebreaks · roads · sectors · unit paths.
- **Fix the open gaps** (`docs/audit/simv3/VIEWER_GAPS_2026-11-10.md`):
  - put-out cells look different from burned-out ones (`extinguish` event);
  - the hose is drawn during `hose_setup`/`hose`, with the nozzle at the recorded crew (drop `JET_REACH_M`);
  - hand crews show no "0 L";
  - flame length in the HUD (`metrics.flame_length_max_m`);
  - live start hour in the UI;
  - the dev-server live-mode bug (StrictMode double start).
- Honest speed label ("1 s = N sim-min"), north arrow turning with the camera, tile name.
- **Check:** 3 episodes × 20 random frames: the drawn cell state matches the file in 100 % of cells; every unit is within
  1 cell of its record.

## V2: Lebanese terrain and map
- Height from the episode DEM, same grid and scale. Show the relief exaggeration.
- Ground from land cover, Lebanese look: pine and oak forest, cedar (Horsh Ehden), maquis/garrigue scrub, dry grass,
  farmland and terraces on slopes, limestone rock, coast.
- **Vegetation:** instanced trees by fuel type and density (pine, cedar, oak, shrubs), with LOD. **Before / during / after:**
  green → burning → charred trunks and ash; put-out = dark wet ground, no ash.
- **Villages:** houses from the built-up fraction. Mostly flat-roof white/beige concrete, some red-tile roofs, water tanks
  on roofs, a church or mosque in larger villages. Burned houses blackened.
- **Roads by OSM class** (width, colour, asphalt vs dirt track). Dip sites (lakes, sea), helibases, Civil Defence stations
  and water points at their recorded positions, with labels.
- **Check:** 50 sampled cells within 1 m of the DEM; screenshots of Bentael and Damour next to a real topo map at the same
  north and scale; engines on a drawn road in ≥ 99 % of frames.

## V3: units and motion (including drones)
- **Helicopters:** model, rotor, bank in turns, bucket on a long line that swings, dip at the real dip site, drop curtain
  at the exact cell.
- **Engines:** on the road path, heading along the road, pitch/roll with the terrain, park at the recorded spot.
- **Crews:** dismount, walk the recorded path, hose line truck → nozzle, LINE strip growing cell by cell, RETREAT and
  CAUGHT shown clearly.
- **Click a unit:** its order, status, target, reason code over time, its path, and a follow camera.
- **Drones (prepare now, drones still off in the sim):**
  - model, recorded path and target, a scan footprint on the ground, a drone **POV camera** (picture-in-picture);
  - a **sensor panel** (`dataviz`): wind, temperature, humidity, fire direction, fire seen, a heat map of the area seen;
  - it is fed **only** by recorded fields. Today most of them aren't recorded, so the panel shows "no data" and the
    needed fields go into `DATA_REQUESTS.md` (per drone per frame: position, heading, scan footprint, cells seen,
    sensor readings, target);
  - a test fixture episode (clearly marked as a fixture, never shown in the demo) to develop and test the panel.

## V4: fire, smoke, water
- Flames only on BURNING cells, height from flame length; embers; spotting embers in the air when recorded.
- Volumetric fire / GPU particles (WebGPU path, WebGL fallback). Smoke drifting with the recorded wind (direction and
  speed). Steam on put-out. Wet patches fading with the wet time left. Night lighting from the fire glow.
- Quality settings Low / Medium / High; fps table for each.

## V5: experience, demo, final check
- **HUD and panels:** wind (km/h first), time of day, burned area, value lost, units, events timeline, charts.
- **Live demo panel:** map picker, click to ignite, wind, start hour, policy, speed.
- Side-by-side (two episodes, same seed) if time allows.
- **Final visual-truth iteration** (the point of the whole phase). For the 4 demo fires and live mode:
  1. the truth overlay matches the 3D view at 10 fixed frames (screenshot pairs);
  2. a direction check: on a flat test map with wind from the W, the fire stretches E in both the data and the picture;
  3. every event in the timeline (drop, extinguish, line cut, caught, escape) is visible on screen at its minute;
  4. a short written walkthrough of what each unit did and why (from the reason codes), checked against the episode file.
- Record the demo clips (true north), update the site's hero video.

## Order and time
V1 → V2 → V3 → V4 → V5. V1 is a must and comes first. V2 and V3 can run in parallel (Charbel / Antonios). V4 and V5 polish.
Stop and report after each batch.
