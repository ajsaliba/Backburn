# Web viewer v1.1.0: real roads, a detailed world, realistic water, on the website · current version

**Tag:** `web-viewer-v1.1.0` · **Date:** 2026-10-27 · **Commit:** `3389bbd` (merge of `feat/viewer-roads`) · **Track:** web viewer

**This is the current version of the web viewer.** Everything here is visual: the physics, the observation, the reward
and the episode format are unchanged, and the viewer still reads contract v1 episodes. Decisions D93–D97
(`PROJECT.md` §16, all proposed).

## Changes since v1.0.1
- **Real roads, tracks and footpaths (D93).** OpenStreetMap roads of every real tile (cached in `data/roads/`,
  `scripts/add_viewer_roads.py`) are drawn at true width on the terrain. Trees and houses stay off them and houses face
  their street. Fire engines follow the roads between the simulator's minute positions instead of crossing forest and
  house blocks (off-road costs 2.5× more; if a road route would need more than 70 km/h, the sim truck went
  cross-country and that is what is drawn).
- **The land around the episode window looks like the window (D94).** Terrain chunks near the point the camera looks at
  are drawn with the window's own pipeline: 10 m mesh, the same ground texture, individual trees, shrubs and houses.
  They are built a slice per frame while a cheaper version stands in. Before, everything outside the 3.84 km window was
  a 40 m mesh with blurry colours.
- **Water points at the roadside (D95).** Each crew water tank stands beside the nearest drivable road of its cell,
  clear of roads, trees and houses, and an engine refilling there parks next to it. Before, tanks stood on the bare cell
  point, inside houses and trees.
- **Realistic water (D96).**
  - Reservoir: wind-driven waves, sky reflection with Fresnel, the real sun's glint, and depth colour (clear shallows
    fading into the bank, dark teal in the middle).
  - Helicopter drops: ~3,000 particles leave the Bambi bucket over 1.6 s. The core falls almost freely (about 2.7 s from
    35 m), mist drifts with the wind, and it splashes on the ground. The release point is aimed upwind so the water lands
    on the cell the simulator wetted.
  - Engine sprays: a hose from the truck and a water jet arcing onto the burning cell, for as long as the sim reports
    spraying.
- **Fix: helicopters are over the water they drop.** A frame's drop happened during the minute before that frame. The
  track used to dive a minute late, 200–700 m from the drop point, and stay about 340 m up. It now passes over the drop
  point at drop height (checked: 0.6–6 m from the point, ~35 m above the ground).
- **Episode picker and words instead of ids.** A grouped list (real terrain / direction checks, one heading per map) with
  policies in words ("Nearest flames", "Do nothing"), the area burned by the end, and keyboard control. Map ids, unit
  modes, unit names, moisture class and the cursor readout are shown as words (`lib/labels.ts`).
- **On the project website (D97).** `vite build --mode site` builds the copy that the website serves at `/simulator/`:
  no external fonts (the site allows only its own files), no course name, and a link back to the site.

## Numbers before → after
| What | v1.0.1 | v1.1.0 |
|---|---|---|
| Frame rate, quality High, RTX 3050 6 GB laptop, 1339 × 950 @ 1.5 (2026-10-27) | 85–99 FPS | 47–84 FPS |
| Triangles per frame, same views | ~24 M | 33–57 M |
| Helicopter height above ground at the drop moment (Chouf, nearest flames, seed 3) | ~340 m | ~35 m |
| Real tiles with roads in the demo data | 0 of 4 | 4 of 4 (191–659 road pieces per window) |

## Known limits
- The land outside the window is procedural, not the real tile, and the real roads stop at the window edge.
- Water effects run in real seconds, so at fast playback the helicopter has flown on while its water still falls.
- A hose can look long (up to ~70 m): the simulator lets an engine spray from 3 cells away, while the jet reaches ~22 m.
- The simulator itself has no roads; only the drawn paths between its minute positions use them.

**Compare:** [`web-viewer-v1.0.1...web-viewer-v1.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v1.0.1...web-viewer-v1.1.0)
