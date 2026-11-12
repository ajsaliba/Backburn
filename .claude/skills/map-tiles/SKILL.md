---
name: map-tiles
description: Build, inspect and vary terrain tiles — Copernicus DEM GLO-30 + ESA WorldCover → fuel/value/canopy/flags in data/maps/<tile_id>/, synthetic test maps, per-episode map variation, train/test tile split and freezing the test set. Use when adding a tile, changing the land-cover→fuel mapping or value weights, or debugging map data.
---

# Map tiles

Pipeline (`docs/how-maps-work.md` for details):
```
configs/tiles.yaml (bbox, split=train|test) ──► src/mapprep/build_tile.py
   DEM COG (AWS open data, windowed HTTP read)      → elevation (reprojected to 30 m UTM 36N)
   WorldCover COG (AWS open data, windowed read)    → class → fuel id, value, nonfuel, canopy
   configs/tiles.yaml cedar polygons / water points → value 50 / flags
 ──► data/maps/<tile_id>/static.npz + meta.json   (small, committed)  + web/public/data/maps/<id>.json
```
Commands
- Build one tile: `uv run python -m src.mapprep.build_tile --tile chouf_01`
- Build all: `uv run python -m src.mapprep.build_tile --all`
- Look at it: `uv run python -m src.mapprep.preview --tile chouf_01` (PNG in `docs/figures/`)
- Summaries (never Read .npz directly — the guard hook blocks it): `uv run python scripts/inspect_artifact.py data/maps/chouf_01/static.npz`

Rules
- Test tiles (`split: test`, e.g. Damour/Mechref 2019) are **never** used in training. Map variation
  (`src/mapprep/variation.py`) only ever receives training tiles.
- The test and validation sets are frozen (`configs/test_set.yaml`, `configs/val_set.yaml`, tag `test-set-v1`): the
  guard hook blocks edits; never regenerate them.
- Land-cover→fuel mapping and value weights live in `configs/fire.yaml` / `configs/tiles.yaml`, not code.
- Raw downloads go to `data/raw/` (gitignored). Needs the `gis` extra: `uv sync --extra gis`.
