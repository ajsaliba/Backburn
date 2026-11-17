# Viewer V2c — terrain prototype, step 1: ground materials

Date: 2026-11-15 · Branch: `viewer/v2c-terrain` (from the V2 commit `1fc8fc2`) · Viewer only: no `src/`, `configs/`
or contract change.

**Status (2026-11-15, later the same day): step 1 (ground) was accepted (D180 ✅). Steps 2 + 3 (trees, houses, sites)
are done on Chouf and Qaraoun and wait for review: see §9. Sections 1–8 are the step 1 report as it was written.**

## 1. What was asked and what was done

| Asked | Done |
|---|---|
| Roll back: new branch from the last good V2 commit, drape kept unmerged, no rebase, no force | `viewer/v2c-terrain` starts at `1fc8fc2`. The satellite drape is one commit on `viewer/v2b-realism` (`10e80c1`, marked REJECTED in its message), not merged. Nothing pushed. |
| Bug: camera clips into the terrain | The camera's lowest height now uses the highest ground under it AND on a ring of 8 points 24 m around it, plus 12 m (`CameraRig.tsx` `cameraFloor`). Picture `ground-lowest-camera.jpg` is the closest and flattest the camera can go (30 m, on a 30° slope): no cut. |
| Bug: black walls / slabs at tile and chunk edges | The window's edge wall and the chunks' edge strips are now drawn like the ground beside them (same texture point, upward normal, not darkened); ground materials are two-sided. Picture `ground-edge.jpg` looks along the window's east edge: no wall, no gap. |
| Bug: label clutter | Labels (units, places, ignition, peaks) are shown only when zoomed in (closer than 1,200 m to the point looked at 🔴, or while a unit is followed) or when the pointer is within 56 px of them 🔴. Units keep their constant-size icons, places their models. |
| Relief | Default ×1 (true scale), slider and `?relief=` limited to 1–1.5. |
| Material terrain on ONE tile, ONE fixed view | Chouf, `?look=1500,3700,1300,45,0`, 11:00 (`t=60`), Medium. See §3. |
| Denser mesh, smooth interpolation, no invented heights | Unchanged from V2 and already what was asked: 3 mesh points per 30 m cell (10 m), Catmull-Rom between DEM cell centres. New: normal maps tilt the *light* on the surface, they add no height. Check: drawn ground within 0.57 m of the DEM on 50 cells. |
| Clean up the drape | See §5. |

## 2. Skills used

| Skill | Used for |
|---|---|
| `frontend-design` | The look plan before coding: one palette for the whole ground (straw, pine litter, terra rossa, stony olive-grey, limestone), one "bold" thing (pale limestone against dark litter and red soil), everything else quiet. Self-critique on a screenshot after each round. |
| `realism-audit` | Its rule "measure, never change physics while doing it": the look was changed, then the measured checks were re-run (truth check, DEM check). Only the viewer changed. |
| `webapp-testing` | Playwright on the production build in Chrome on the RTX 4050: the screenshots of every round, the truth check, the terrain check, the fps table, console errors. |
| `viewer-dev` | The viewer's own rules (true size, per-frame data in refs, checks to run). |

Not used: `impeccable` (no HUD design in this step), `modern-web-guidance` (its search command was refused by the
permission system in V1.5; not retried, by the "never work around a guard" rule).

## 3. The ground material

Files: `web/src/lib/groundMaterial.ts` (new), `web/src/lib/patch.ts` (recipe), `Terrain.tsx`, `World.tsx`.

- **Five real ground textures** from Poly Haven (CC0), each a colour map and a normal map, 512 px: dry grass, pine
  litter, red soil, stony ground, limestone. Downloaded by `scripts/add_viewer_ground_textures.py`.
- **Which material is where** comes from the map's land cover plus slope: forest → litter; grass → dry grass with
  stony stretches and grey-olive scrub patches; farmland → red soil, terraces with dry-stone walls on slopes, parcels on
  flat ground; maquis → stony ground; bare → limestone; limestone outcrops on sloping open ground; bare rock where it
  is steep.
- **No square cells**: the cover is looked up at a point shifted by two noises and blended between the four nearest
  cell centres, then sharpened; where two materials meet, the one with the brighter grain wins (a "height blend"), so
  the border is a ragged line of stones and straw, not a fade.
- **No visible tiling**: every texture is sampled at three sizes (6.5 m, 31 m / 43 m, 170 m 🔴), the two mid sizes are
  turned differently and mixed by the far one. Round 2 showed a grid on open ground; round 3 removed it.
- **One look near and far**: colour = macro colour × (texture ÷ its average colour). Far away the texture averages
  out to exactly the macro colour, so the detailed ground, the chunks around the window and the far land share one
  palette (`GROUND_TONE`).
- **Rock on steep faces** also uses the texture from the side (triplanar).
- **Lighting**: unchanged machinery, already in place and kept: sun from the episode hour, soft shadows (PCF soft),
  relief light baked from the DEM (hollows darker = the ambient-occlusion part), distance haze, ACES tone mapping.
  New here: the normal maps and per-material roughness. Not done in this step: an HDRI / image-based light and a
  screen-space AO pass (see §6).

### Honest limits

- **The land cover in the map file is 30 m, not 10 m.** The brief says "by 10 m land cover"; the map files carry one
  WorldCover class per 30 m cell. The soft borders hide the 30 m grid, but they are invented shapes, not data.
- The ground colours are **chosen by eye** (🔴), not measured from imagery (the imagery route was rejected).
- Fields, terraces, outcrops, stony stretches and scrub patches are **procedural**: plausible for the cover class and
  slope, not the real parcels.
- At 11:00 the sun is almost overhead, so slopes have little shading. This is the fixed view that was asked for; a
  morning or evening hour looks more three-dimensional.

## 4. Rounds (max 4) and references

| Round | Change | What the screenshot showed |
|---|---|---|
| 0 (V2) | none | `before-v2-mid.jpg`: 30 m stair-step borders, flat colour with speckles, relief ×1.5 |
| 1 | soft borders, 5 materials, 2 texture sizes | borders organic; grain too faint at mid distance; palette too yellow |
| 2 | 3 texture sizes, calmer palette, stony stretches | close-up convincing; a tiling grid on open ground |
| 3 | two mixed mid sizes, lighter forest floor, less white rock, scrub patches | grid gone |
| 4 | less of the enlarged texture very close up, less red soil | final: `ground-mid.jpg`, `ground-close.jpg`, `ground-edge.jpg` |

References (links; other people's pictures are not committed):

1. three.js "Procedural Terrain" example, https://threejs.org/examples/webgpu_tsl_procedural_terrain.html — captured
   and compared. It is flat colour by height and slope: our ground is already past it, so it is a low bar.
2. three-landscape (React Three Fiber terrain with splat maps, triplanar, anti-tiling),
   https://github.com/nwpointer/three-landscape, demo https://three-landscape.vercel.app — the right technical
   reference for what was built here. **Its demo never finished loading in two automated tries (20 s and 75 s), so
   there is no side-by-side picture with it.**
3. Arma Reforger terrain surfaces built from Poly Haven textures,
   https://reforger.armaplatform.com/workshop/69DB7106FC452E1D-SurfaceMatPackCore — a game reference using the same
   texture source. **The page is behind an age check; I did not go past it, so no picture.**

So the "screenshot next to a reference" rule was only met with reference 1, which is weaker than our result. A good
game reference picture has to be picked by a person; see the question in §7.

## 5. Clean-up

On `viewer/v2c-terrain` the satellite drape never existed (the branch starts before it), so there was nothing to
delete here: no `lib/imagery.ts`, no `scripts/add_viewer_imagery.py`, no `web/public/data/imagery/`, no Qaraoun demo
episode, no imagery licence entry. They exist only in commit `10e80c1` on `viewer/v2b-realism`.

Deleted on this branch: the dark "bush dots" and the per-texel random grain of the old ground recipe (`DOT_M`,
`DOT_SHARE`), the soil-coloured edge wall material. Checked and kept: the four tree models in `web/public/models/`
are all loaded by `lib/treeModels.ts`. The local download caches (`data/raw/imagery/`, `data/raw/topo_tiles/`,
`data/raw/polyhaven/`) are gitignored and were not touched.

## 6. Checks (production build, Chrome, RTX 4050 Laptop GPU, 2026-11-15)

| Check | Result |
|---|---|
| V1 truth check (3 episodes × 20 frames) | PASS: 100 % of 2,211,840 cells in the truth, 3D and 2D views; units within 1 cell; 0 console errors (`truth-check.md`) |
| DEM, Chouf, 50 cells | within 0.57 m (limit 1 m) |
| Engines on a drawn road, Chouf | 98.61 %, below the 99 % target: unchanged from V2, the simulator records one truck 22 m off the road for 18 minutes; the viewer draws what is recorded |
| fps 3D Medium | 107 (target ≥ 45); High 61; Low 120 (`fps.md`) |
| Console errors | 0 in every run |
| Typecheck, build | pass |

Not run in this step: the Playwright test suite, the topo comparison, the other three maps (one tile was asked).

## 7. Open issues and questions

1. **Trees look wrong on the new ground** (pale green dots on a dark forest floor, too sparse to read as forest).
   That is step 2 and is not started. The forest floor colour should be judged again once the canopy is there.
2. **Outside the window** the land is procedural (not real data) and only the nearest ~2 km is drawn with the new
   materials; beyond that it is plain colour from the same palette. Far farmland shows as red stripes.
3. No HDRI / image-based lighting and no screen-space AO yet. I would add them with step 2, where trees and houses
   benefit most; say if you want them judged on the ground first.
4. One of about 25 screenshots came out at twice the zoom for the same link; the others were identical. Not explained.
5. `impeccable` and a good game reference picture are missing (see §2 and §4).
6. `web/ASSETS.md` lists the four Polyfork tree models without their authors' names: the V2 work did not record them.
   CC BY 4.0 needs the credit, so this must be filled before anything is published.

## 8. Tracker line

2026-11-15 · Charbel + Claude · Work · Viewer V2c step 1 (ground materials) on `viewer/v2c-terrain` (from V2 `1fc8fc2`;
satellite drape rejected, kept unmerged on `viewer/v2b-realism`): 5 Poly Haven CC0 ground textures blended by land
cover with soft borders, 3 texture sizes, normal maps, triplanar rock; camera clearance, edge walls and label clutter
fixed; relief ×1 by default. Truth check PASS, DEM within 0.57 m, 107 fps Medium, 0 console errors. Waiting for the OK
before trees (step 2). D180 proposed.

## 9. Steps 2 + 3: trees, houses, sites (2026-11-15)

Screenshots (Medium, light as at 09:00): `forest-mid.jpg` (Chouf forest, mid distance), `village-close.jpg`,
`burned-area.jpg`, `qaraoun.jpg`.

### What was done

| Asked | Done |
|---|---|
| Species by land cover | Stone pine, Aleppo pine, kermes oak, cedar (cedar reserves and above 1,500 m), maquis bushes. The split of pines and oaks comes from the cell's fuel model; stone pine is 30 % of the pines 🔴. Not from a species map: there is none. |
| Density from canopy cover, forest reads as forest | 24 trees per full-canopy cell; budgets raised to 40,000 / 130,000 / 200,000 trees (Low / Medium / High). |
| Size and tilt ≤ 5° | Size 0.7–1.3, a lean of up to 5° in a random direction. |
| Base sunk in, contact shadow / AO | Trunk base 0.35 m under the ground; a soft dark disc on the slope under every tree; crowns, bushes and trunks are darker towards their base. |
| Impostors far away, nothing vanishes | **Different from what was asked:** far trees are low-poly 3D shapes (about 110 triangles), drawn over the whole window at every distance, not camera-facing picture cards. Nothing vanishes. Polyfork models replace them within 380 m (Medium) / 600 m (High). |
| Burned state in code; every BURNED cell shows it | The trunk mesh has three bare branches inside the living crown. Burned = crown hidden, trunk and branches charred (the same trunk). The check reads it back from the meshes (below). |
| Houses: 4–6 variants, 1–3 floors, balconies, tanks, red tiles | Five kinds: old farmhouse and stone house with red-tile hip roofs; 2- and 3-storey concrete houses with flat roofs, tanks, solar heaters, balconies; a one-storey house with columns left for the next floor. |
| Plinth down to the terrain | The floor is level with the highest ground under the house; a stone plinth goes down to the lowest. |
| Along roads / contours | Along the nearest street within 25 m; elsewhere along the contour of the slope. |
| No overlaps | Each house stays inside its own 30 m cell and keeps 1.5 m from the cell's other houses. |
| Garden walls, olive trees | A walled garden with 1–3 olive trees on 60 % of the houses that stand alone in their cell (where the wall fits and crosses no road). |
| Burned = blackened and roofless | Roof, tanks and heaters are removed; walls, plinth, balconies turn black. |
| Stations, helipad, hydrants, water tanks, weather mast | Polyfork models: station building, water tower beside it, a hydrant at each drawn water point (next to the existing tank), weather mast and a spare landing deck at the helibase. Materials set in code. |
| Water bodies, Qaraoun dam | The Qaraoun reservoir is drawn from the map's water cells, with a soft shore. **The dam wall and rivers are NOT drawn:** the map file has no dam or river lines (request added to `DATA_REQUESTS.md`). |
| ASSETS.md author names | Done: all nine models are credited to Polyfork with their page link, CC BY 4.0 (checked on the pages). |

### A bug found and fixed on the way

The new Qaraoun tile froze the page (nothing clickable, no refresh). Cause: its map file records 8,946 water points,
one per lake cell, mostly the same shore points repeated; the viewer built a label and a hydrant for each. Now each
distinct point is kept once, and a point in or next to water draws nothing (the lake is the water point).

### Checks (production build, Chrome, RTX 4050 Laptop GPU, 2026-11-15)

| Check | Result |
|---|---|
| Truth check (3 episodes × 20 frames) | PASS, 0 console errors (`truth-check.md`) |
| Scene check, houses (`scene-check.md`) | Chouf 1,482 houses, Qaraoun 338: **0 overlapping pairs** |
| Scene check, burned cells, 6 frames each | Chouf 8,332 burned cells (1,618 with trees), Qaraoun 1,797 (81): **0 leaves drawn, 0 trunks not charred, 0 roofs drawn**; 9,813 + 1,185 charred trunks |
| fps 3D | Medium 88 (target ≥ 45), Low 169, **High 33** (`fps.md`) |
| Console errors | 0 |

The burned-tree check is a new script (`web/scripts/scene-check.mjs`), run beside the truth check; it is not inside
`truth-check.mjs`. Not run: the Playwright test suite, the DEM / road check, the other two maps.

### Honest limits and open issues

1. **High preset is 33 fps** (200,000 trees with shadows): below the 45 target, which was asked for Medium. Needs a
   lower budget or cheaper shadows.
2. **No dam wall, no rivers** (no data). The lake water is a flat blue plane: no waves, no reflection.
3. **09:00:** the Chouf demo episode starts at 10:00, so the screenshots use `?sun=9`, which changes only the light and
   shows a "light as at 09:00" note. The clock still shows the recorded time. Changing the demo episodes to start at
   09:00 means regenerating them and the truth reference: a team decision.
4. The station model is a generic fire station, not a Lebanese Civil Defence building. The landing deck is a rooftop
   deck squashed flat. Both need a Blender pass (`web/ASSETS.md`).
5. Garden walls are rare (only houses alone in their cell) and follow one level, so on a slope one side is buried.
6. Houses and trees are placed by rule from 30 m cells: plausible villages, not the real buildings.
7. Where far shapes meet near models (380 m on Medium) the crowns change shape and a little in colour.
8. Outside the window the land and its villages are procedural; they use the same rules.
9. No HDRI light and no screen-space AO yet (as in step 1).

### Tracker line

2026-11-15 · Charbel + Claude · Work · Viewer V2c steps 2 + 3 on `viewer/v2c-terrain`: trees by species and canopy
(130,000 on Medium), burned = charred trunks; five house kinds, no overlaps, plinths, gardens; Polyfork site models
with credits; Qaraoun episode; fix for the lake's 8,946 water points freezing the page. Scene check and truth check
PASS, 88 fps Medium, 33 fps High, 0 console errors. Not done: dam wall, rivers. D180 ✅, D181 proposed.

