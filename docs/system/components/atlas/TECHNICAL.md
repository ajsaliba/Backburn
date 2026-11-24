# ATLAS — technical reference

`src/mapprep/` · `scripts/build_tile_bank.py` · `scripts/fetch_tile_sources.py` · `data/maps/` · `data/roads/` ·
`configs/tiles.yaml` · owner **A** · decisions D90, D91, D93, D101, D107, D171 (true north), D189 (tile names) · D162 (one responsibility per component) · checked against `feat/viewer-v1-v6b` on 2026-11-17.
Deep dive: [`docs/how-maps-work.md`](../../../how-maps-work.md).

## Responsibilities
**Does:** build tiles from rasters (offline, `--extra gis`); keep the tile catalogue (`MAPS_DIR`, the split of each
tile) and load tiles, once per process (`catalog.py`, D162); crop the episode window;
apply map variation (training only); provide roads (`road_class` raster + polylines) and real places (helibase, dip
sites, roadside water points); enforce the geographic split (train / val / test).
**Does not:** know about fire, units or RL; sample scenarios (ARENA's `scenario.py` does, from the tiles ATLAS gives);
own the parameter files (ALMANAC; ATLAS owns only the generated `configs/tile_bank.yaml`); draw anything.

## Code map
| File | Role |
|---|---|
| `src/mapprep/build_tile.py` | Copernicus DEM + ESA WorldCover (COGs over HTTP) → 384² tile, central 256² read on its own grid (D90) |
| `scripts/build_tile_bank.py` | screens Lebanon, picks 60 bank tiles ≥ 6 km apart and ≥ 3 km from test/val (D91) |
| `scripts/fetch_tile_sources.py` | local copies of the source rasters (`data/raw/sources/`) |
| `src/mapprep/catalog.py` | `MAPS_DIR`, `load_tiles(split, cfg, source)` (per-process cache, D159; skips `tile_bank.excluded`, D217), `load_tile(tile_id, cfg)`, `tile_split`, `refresh_fuel` (moved from ARENA, D162; re-derives fuel and, since D216, the value layer, with cedar cells found by their build-time value) |
| `src/mapprep/tilemap.py` | `TileMap`: the static layers, save/load (`static.npz` + `meta.json`), crop |
| `src/mapprep/variation.py` | rotate/flip (wind rotated too), fuel-load noise, canopy noise, terrain warp; `variation.true_north` keeps north up (D171) |
| `scripts/tile_profiles.py` → `data/maps/tile_profiles.json` | tile names and profiles from OpenStreetMap (nearest place, caza, governorate, land-cover shares, elevation range, type; D189). Metadata only: the simulator never reads it. Also writes the viewer's `web/public/data/tiles.json` (train + val only) |
| `src/mapprep/roads.py` | OSM roads: fetch + cache (`data/roads/<tile>.json.gz`), frame check, rasterise, `window_roads` |
| `src/mapprep/places.py` | nearest Air Force base, dip sites (window water + sea/Qaraoun/Chabrouh), roadside water points |
| `src/mapprep/synthetic.py` | procedural maps for unit tests |
| `src/mapprep/preview.py` | PNG previews of tiles |

## Interfaces
| Interface | Shape / format | Used by |
|---|---|---|
| `load_tiles(split, cfg)` · `load_tile(tile_id, cfg)` · `tile_split(tile, cfg)` | shared `TileMap`s of a split · one tile for a frozen spec · train / val / test | ARENA, VERDICT, BEACON, scripts |
| `TileMap` layers | `elevation f32`, `fuel i8` (−1 non-fuel), `landcover u8`, `canopy f32`, `value f32`, `load_mult f32`, `water_point bool`, `dip_site bool`, `fire_history f32`, optional `road_class`, `road_ways` | ARENA `_setup_world`, WAYFINDER (routers), VANGUARD via `WorldContext` |
| `meta.json` | bbox, CRS (UTM 36N), split, `window_origin`, `rot90`, `flip` | ARENA (split check), CHRONICLE (header) |
| `window_roads(ways, origin, n, rot90, flip)` | polylines in window metres | WAYFINDER `RoadGraph.set_geometry`, CHRONICLE map file |
| `dippable_cells`, `nearest_place`, `offmap_dip_sites`, `roadside_cell` | cells / metres in window frame | ARENA |
| `vary(tile, var_cfg, rng)` with `var_cfg["true_north"]` | the rotation and mirror are still drawn (same random stream), then dropped: only the orientation changes. Never set in `configs/*.yaml`; ARENA sets it on a config copy when `reset(options={"true_north": True})` (demo and live episodes) | ARENA |
| `data/maps/tile_profiles.json` | `{tile_id: {name, caza, governorate, split, type, landcover shares, elevation}}` | PANORAMA (through `tiles.json`), never the simulator |

## Diagrams
```mermaid
flowchart LR
  DEM["Copernicus DEM GLO-30"] --> BT["build_tile.py"]
  WC["ESA WorldCover 10 m"] --> BT
  CFG["configs/tiles.yaml<br/>cedar boxes, split"] --> BT
  BT --> NPZ["data/maps/&lt;tile&gt;/static.npz + meta.json"]
  OSMAPI["Overpass API"] --> RD["roads.py fetch"] --> RC["data/roads/&lt;tile&gt;.json.gz"]
  NPZ --> TM["TileMap.load"]
  RC --> TM
  TM --> CROP["crop W × W around ignition"] --> VAR["variation.py<br/>(train split only)"] --> WIN["episode window"]
```
Offline build (left) happens once per tile; the right half runs at every ARENA reset.

```mermaid
classDiagram
  class TileMap {
    +elevation: f32[H,W]
    +fuel: i8[H,W]
    +landcover: u8[H,W]
    +value: f32[H,W]
    +road_class: u8[H,W]?
    +road_ways: list?
    +meta: dict
    +load(tile_id) TileMap
    +crop(r0, c0, n) TileMap
  }
  class Variation {
    +apply(window, rng) TileMap
  }
  TileMap <.. Variation : transforms
```
A window is just a smaller `TileMap` with `window_origin`, `rot90`, `flip` in its `meta`.

## Data and state
Tiles are immutable on disk. `catalog.py` keeps the loaded tiles per process and config (last 2 configs, D159); `roads.py`
caches decoded road polylines per process (D137). A loaded tile is never modified (`crop` copies). A window lives for one episode.

## Performance
Reset share (2026-11-11, i7-13650HX, W 192, cProfile, 7 resets): `_setup_world` ≈ 0.62 s per reset, of which road
geometry (`RoadGraph.set_geometry`) ≈ 0.28 s and `window_roads` ≈ 0.05 s. Building a tile: minutes, offline.

## Configuration
Owns `configs/tile_bank.yaml` (written by `build_tile_bank.py`). Reads through ALMANAC: `configs/tiles.yaml` (tile list +
split, value weights), `configs/scenario.yaml`
(`window.cells`, `variation.*`, `real_geography.*`), `configs/units.yaml` (`helicopter.bases`).

## Tests
`tests/test_maps.py`, `tests/test_roads.py`, `tests/test_road_line.py`, `tests/test_geography.py` (`uv run pytest tests/test_maps.py tests/test_roads.py tests/test_road_line.py tests/test_geography.py -q`);
the test-tile refusal is in `tests/test_env.py::test_test_tiles_are_never_used_for_training`.

## Change recipe
- New layer → `TileMap`, `build_tile.py`, map file in CHRONICLE (`map_to_json`), viewer loader; rebuild tiles.
- Changed split or tile list → never touch test/val tiles (frozen, `test-set-v1`); §16 row.
- Changed variation numbers → `configs/scenario.yaml`, `assumptions.md`, `sim_version + 1`.
- New or rebuilt tiles → rerun `uv run python scripts/tile_profiles.py` so the viewer's tile list and names follow (D189).

## Known limits and next steps
30 m resolution; WorldCover 2021; OSM completeness varies per tile (`docs/audit/simv2/phase4b.md`).
