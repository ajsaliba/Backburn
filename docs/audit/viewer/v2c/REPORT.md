# Viewer V2c — terrain prototype, step 1: ground materials

Date: 2026-11-15 · Branch: `viewer/v2c-terrain` (from the V2 commit `1fc8fc2`) · Viewer only: no `src/`, `configs/`
or contract change.

**Status: step 1 of 3 (ground materials) is ready for review. Steps 2 (trees with ground contact) and 3 (houses and
sites) are NOT started; they wait for the OK on this screenshot.** Nothing is rolled out as "final": if the look is not
convincing, `viewer/v2-terrain` is untouched and we keep the V2 look.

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
