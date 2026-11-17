# Third-party assets in the viewer

Every file in `web/public/` that we did not make ourselves, with its source and licence. Add a row in the same commit
as the file. Visual only: the simulator reads none of these.

## Ground textures (`web/public/textures/ground/`, V2c)

Poly Haven (https://polyhaven.com), licence **CC0** (public domain; no credit required, credited here anyway). Taken
at 1k, stored at 512 px by `scripts/add_viewer_ground_textures.py`. Each layer = `<layer>_color.jpg` +
`<layer>_normal.jpg` (OpenGL normal map).

| Layer | Poly Haven asset | Used for |
|---|---|---|
| `grass` | `withered_grass` | dry summer grass |
| `litter` | `forrest_sand_01` | pine litter on the forest floor |
| `soil` | `red_dirt_mud_01` | terra rossa: terraces and fields |
| `stony` | `dry_ground_rocks` | stony ground under maquis, village ground |
| `rock` | `rocks_ground_05` | limestone: outcrops, bare rock, steep slopes, terrace walls |

## Models (`web/public/models/`, V2, V2c and V3b)

Polyfork (https://polyfork.dev). Each model page credits the model to **Polyfork** and offers the mesh file under
**CC BY 4.0** (credit required, changes noted) or the Polyfork licence (no credit, but no redistribution of the file).
We use them under **CC BY 4.0**, because the files are in this repository. Checked on the model pages 2026-11-15.
All are vertex-coloured, without textures. Changes we make, in code only: merged into one mesh, rescaled to real
sizes, tree crowns split from trunks by vertex colour, colours tinted, new roughness / metalness.

| File | Credit line (CC BY 4.0) | Used for | Blender pass needed for close-ups? |
|---|---|---|---|
| `sculpted-pine-e45d4f.glb` | "Sculpted Pine" by Polyfork, https://polyfork.dev/asset/sculpted-pine-e45d4f | stone and Aleppo pines near the camera | yes: one shape for two species, no bark or needle detail |
| `oak-tree-50ee7c.glb` | "Oak Tree" by Polyfork, https://polyfork.dev/asset/oak-tree-50ee7c | oaks and garden olive trees near the camera | yes: an olive needs its own shape |
| `bush-8bb596.glb` | "Bush" by Polyfork, https://polyfork.dev/asset/bush-8bb596 | maquis shrubs near the camera | yes |
| `dead-tree-6795fa.glb` | "Dead Tree" by Polyfork, https://polyfork.dev/asset/dead-tree-6795fa | burned trees near the camera | yes |
| `fire-station-e2b756.glb` | "Fire Station" by Polyfork, https://polyfork.dev/asset/fire-station-e2b756 | Civil Defence station building | yes: not a Lebanese Civil Defence building (shape, colours, no signs) |
| `fire-hydrant-b68b17.glb` | "Fire Hydrant" by Polyfork, https://polyfork.dev/asset/fire-hydrant-b68b17 | hydrant at each drawn water point | no (0.9 m tall, never seen closer than 30 m) |
| `water-tower-on-a-dbc730.glb` | "Water Tower on a Trestle" by Polyfork, https://polyfork.dev/asset/water-tower-on-a-dbc730 | water tower beside the station | maybe |
| `weather-mast-7d088f.glb` | "Weather Mast" by Polyfork, https://polyfork.dev/asset/weather-mast-7d088f | weather mast at the helibase | no |
| `rooftop-helipad-deck-24e53c.glb` | "Rooftop Helipad Deck" by Polyfork, https://polyfork.dev/asset/rooftop-helipad-deck-24e53c | the helibase's three landing decks (V3b: 15 m square, flattened to a 0.3 m slab; stairs squashed) | yes: it is a rooftop deck, squashed |

### Units and helibase (V3b, D192; loaded by `web/src/lib/unitAssets.ts`)

Same source and licence (CC BY 4.0, checked on each model page 2026-11-15: "Free", mesh files CC BY 4.0). Changes, in
code only: turned to face −Z, moving parts kept on their own pivots, the rest merged into one mesh, colours tinted.

| File | Credit line (CC BY 4.0) | Used for | Changes |
|---|---|---|---|
| `helicopter-9d1986.glb` | "Helicopter" by Polyfork, https://polyfork.dev/asset/helicopter-9d1986 | every helicopter | airframe ×1.13 (Bell 212 / Huey II size: 12.9 m long, 4.4 m tall); main rotor scaled alone to 14.6 m, tail rotor to 2.6 m; blue-and-white civil paint → Lebanese Air Force olive / sand; doors merged into the airframe |
| `firefighter-b13b36.glb` | "Firefighter" by Polyfork, https://polyfork.dev/asset/firefighter-b13b36 | every firefighter (engine crews, hand crews) | nine skinned parts merged into one skinned mesh; Walk clip driven by metres walked, Idle clip, work poses added in code; hand crews: coat, trousers and helmet repainted olive (army); the hips' forward motion removed from the clips |
| `military-cargo-truck-652f66.glb` | "Military Cargo Truck" by Polyfork, https://polyfork.dev/asset/military-cargo-truck-652f66 | the hand crew's truck (army 2½-ton) | ×1.08 (6.6 m); six wheels turning, front pair steering |
| `helipad-marking-decal-e697dd.glb` | "Helipad Marking Decal" by Polyfork, https://polyfork.dev/asset/helipad-marking-decal-e697dd | the marking on each landing deck | one quarter in the file: four mirrored copies make the full marking, 12 m across |
| `windsock-d5df79.glb` | "Windsock" by Polyfork, https://polyfork.dev/asset/windsock-d5df79 | helibase windsock | the sock turns on its swivel to the recorded wind (its own `tick` clip unused) |
| `vehicle-depot-hangar-6adb80.glb` | "Vehicle Depot Hangar" by Polyfork, https://polyfork.dev/asset/vehicle-depot-hangar-6adb80 | helibase maintenance hangar | ×1.6 wide, ×0.95 tall (26 × 26 × 10.6 m) |
| `water-bowser-f6768c.glb` | "Water Bowser" by Polyfork, https://polyfork.dev/asset/water-bowser-f6768c | helibase fuel bowser (Polyfork has no fuel tanker) | ×1.4 (≈ 2,700 L); yellow tank → white |
| `floodlight-mast-4482be.glb` | "Floodlight Mast" by Polyfork, https://polyfork.dev/asset/floodlight-mast-4482be | helibase floodlights (2) | a lamp panel that glows at night added in code |

Not used and not in the repository: the New York-style buildings (team decision 2026-11-15), the fire engine (a city
pumper; our 4×4 wildland engine stays), the survey drone and the "Companion Drone" (sci-fi), the pickup trucks (a 5-seat
cab cannot carry a hand crew).

## Not in the repository

- OpenTopoMap tiles (CC BY-SA; map data (c) OpenStreetMap contributors, SRTM): downloaded to `data/raw/topo_tiles/`
  (gitignored) by `scripts/viewer_topo_compare.py` for the topo comparison picture only.
- Reference pictures of other people's terrain (three.js examples, games): looked at, linked in the batch reports,
  never committed.
