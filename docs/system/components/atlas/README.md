# ATLAS — the terrain forge

> The cartographer: it turns satellite pictures of Lebanon into game boards the fire can burn on.

## In one sentence
ATLAS takes public satellite data about the ground's height and what covers it (forest, shrubs, villages, water),
plus real roads from OpenStreetMap, and turns each 11.5 km square of Lebanon into a ready-to-use map tile.

## What it does
- Cuts 65 map tiles out of Lebanon: 5 hand-picked ones and 60 chosen automatically where there is enough to burn.
- For every 30 m × 30 m square of ground it stores the height, the vegetation type, how valuable it is (a village is
  worth 100 times a patch of forest) and whether helicopters or trucks can take water there.
- Adds the real roads and tracks, so fire trucks drive where trucks really can.
- Finds the real places that matter: the nearest Air Force helicopter base, lakes and the sea for water.
- Makes every training episode look a little different (turns, flips, slightly different vegetation), so the
  learner cannot memorise one map.
- Keeps some areas of Lebanon apart for the final exam (the frozen test set): the learner never sees them.

## Who it talks to
```mermaid
flowchart LR
  SAT["Satellite data<br/>(height + land cover)"] -->|downloaded once| ATLAS
  OSM["OpenStreetMap"] -->|roads, once| ATLAS
  ATLAS(("ATLAS"))
  ATLAS -->|"a map tile per episode"| ARENA["ARENA<br/>training ground"]
  ATLAS -->|"map file for drawing"| PANORAMA["PANORAMA<br/>3D viewer"]
```
ATLAS works once, ahead of time; after that the tiles sit in the repository and anyone can run the simulator offline.

## Why it matters
The project's promise is a commander that works on **real Lebanese terrain** and on places it never trained on.
Without ATLAS there would only be invented maps, and the claim "it generalises to new places" would mean nothing.

## A day in its life
A new episode starts. ATLAS opens the tile `chouf_01` (already on disk), cuts a 5.76 km square centred on the new
fire, rotates it by 90°, makes the shrubs 10 % denser in one corner, and hands it to ARENA. The roads, the lake
and the helicopter base turn with the map, so everything still lines up.

## Words you may hear
| Word | Meaning |
|---|---|
| Tile | One 384 × 384-cell square of Lebanon (11.5 km), stored on disk |
| Window | The part of a tile one episode uses (192 × 192 cells = 5.76 km) |
| DEM | Digital Elevation Model: the height of the ground |
| WorldCover | The European Space Agency's map of what covers the ground |
| Split | Whether a tile is for training, validation or the final test |
| Map variation | The small random changes that make every episode's map different |

## Limits
- 30 m squares: a single house or a narrow ravine is averaged away.
- Land cover is from 2021; recent fires or new buildings are not in it.
- Roads come from volunteers (OpenStreetMap); small tracks may be missing.

For engineers: [TECHNICAL.md](TECHNICAL.md).
