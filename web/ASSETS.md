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

## Models (`web/public/models/`, V2 and V2c)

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
| `rooftop-helipad-deck-24e53c.glb` | "Rooftop Helipad Deck" by Polyfork, https://polyfork.dev/asset/rooftop-helipad-deck-24e53c | spare landing deck at the helibase (flattened to a 0.5 m slab) | yes: it is a rooftop deck, squashed |

Not used and not in the repository: the New York-style buildings (team decision 2026-11-15), and the fire engine,
helicopter, survey drone and firefighter models (kept for V3).

## Not in the repository

- OpenTopoMap tiles (CC BY-SA; map data (c) OpenStreetMap contributors, SRTM): downloaded to `data/raw/topo_tiles/`
  (gitignored) by `scripts/viewer_topo_compare.py` for the topo comparison picture only.
- Reference pictures of other people's terrain (three.js examples, games): looked at, linked in the batch reports,
  never committed.
