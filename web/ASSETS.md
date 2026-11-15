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

## Tree models (`web/public/models/`, V2)

Polyfork (https://polyfork.dev), licence **CC BY 4.0** (credit required). Vertex-coloured, no textures; split into
crown and trunk in code (`web/src/lib/treeModels.ts`).

| File | Used for | Author credit | Blender pass needed for close-ups? |
|---|---|---|---|
| `sculpted-pine-e45d4f.glb` | pines near the camera | **not recorded yet** | yes: low-poly crown, no bark or needle detail |
| `oak-tree-50ee7c.glb` | oaks near the camera | **not recorded yet** | yes |
| `bush-8bb596.glb` | maquis shrubs near the camera | **not recorded yet** | yes |
| `dead-tree-6795fa.glb` | burned trees near the camera | **not recorded yet** | yes |

The authors' names were not written down when the models were downloaded (V2). CC BY 4.0 needs them: fill this table
from each model's Polyfork page before the viewer is published anywhere.

## Not in the repository

- OpenTopoMap tiles (CC BY-SA; map data (c) OpenStreetMap contributors, SRTM): downloaded to `data/raw/topo_tiles/`
  (gitignored) by `scripts/viewer_topo_compare.py` for the topo comparison picture only.
- Reference pictures of other people's terrain (three.js examples, games): looked at, linked in the batch reports,
  never committed.
