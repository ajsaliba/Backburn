"""Build a real terrain tile from public data (PROJECT.md §5.2, roadmap W1 "map pipeline").

    Copernicus DEM GLO-30 (AWS open data, Cloud-Optimised GeoTIFF)  → elevation
    ESA WorldCover 2021 10 m (AWS open data, COG)                   → land cover → fuel, value, canopy
    configs/tiles.yaml cedar boxes                                  → cedar value
    WorldCover water bodies + village centroids                      → crew water points, helicopter dip sites

Both sources are COGs, so we read only the small window around the tile over HTTP (a few MB),
then reproject to a square grid of 30 m cells in UTM zone 36N. Bigger tiles, same centre (SIM-V2, D90): tiles are
`tile_cells` (384) wide, but the central `centre_cells` (256) are read on their own 256-cell grid, exactly as the v1
tiles were. GDAL's reprojection interpolates the coordinate transform along each row, so the same cell read on a
wider grid can come out ~0.3 m (elevation) or one class (land cover) different; reading the centre on its own grid
keeps it identical, cell for cell, to the v1 tile. Output: data/maps/<tile_id>/
static.npz + meta.json (small, committed) — see src/mapprep/tilemap.py for the layers.

Usage:
    uv sync --extra gis
    uv run python -m src.mapprep.build_tile --tile chouf_01
    uv run python -m src.mapprep.build_tile --all
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import math
import os
from pathlib import Path

import numpy as np
from scipy import ndimage

from src.config import ROOT, load_config
from src.mapprep.catalog import MAPS_DIR
from src.mapprep.synthetic import BUILT, TREE, WATER, landcover_to_layers
from src.mapprep.tilemap import TileMap


def use_bundled_proj_data() -> None:
    """Point PROJ / GDAL at the data files shipped inside the rasterio wheel.

    Why: other programs (e.g. a PostgreSQL/PostGIS install) often set PROJ_LIB / GDAL_DATA globally to
    their own, older copies; rasterio then fails with "proj.db ... DATABASE.LAYOUT.VERSION.MINOR".
    Must run before rasterio opens anything. Changes only this Python process, never the system.
    """
    spec = importlib.util.find_spec("rasterio")
    if spec is None or spec.origin is None:
        return
    package = Path(spec.origin).parent
    if (package / "proj_data").is_dir():
        os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"] = str(package / "proj_data")
    if (package / "gdal_data").is_dir():
        os.environ["GDAL_DATA"] = str(package / "gdal_data")


use_bundled_proj_data()
# Whole source files downloaded once by scripts/fetch_tile_sources.py (gitignored). Reading a COG over HTTP fetches
# its blocks again for every tile (measured 2026-10-25: ~50 MB per 384² tile, ~3 GB for the bank), while the six files
# that cover Lebanon are 233 MB in total. Same files, same pixels: a tile built from them is identical.
LOCAL_SOURCES_DIR = ROOT / "data" / "raw" / "sources"


def source_path(url: str) -> str:
    """The local copy of a source file if scripts/fetch_tile_sources.py downloaded it, else the URL itself."""
    local = LOCAL_SOURCES_DIR / url.rsplit("/", 1)[-1]
    return str(local) if local.exists() else url


def _target_grid(center_lat: float, center_lon: float, cells: int, cell_m: float, crs: str):
    """Affine transform of a cells×cells grid of cell_m metres centred on (lat, lon) in `crs`."""
    from rasterio.transform import from_origin
    from rasterio.warp import transform as warp_transform

    xs, ys = warp_transform("EPSG:4326", crs, [center_lon], [center_lat])
    half = cells * cell_m / 2.0
    return from_origin(xs[0] - half, ys[0] + half, cell_m, cell_m)


def _read_reprojected(
    url: str, dst_transform, dst_crs: str, cells: int, resampling, dtype, nodata
) -> np.ndarray:
    """Read only the needed window of ONE remote COG and reproject it onto the target grid.

    Cells the source does not cover stay `nodata` (NaN for elevation, 0 for land cover), so several
    source tiles can be mosaicked without confusing "missing" with a real value (sea level = 0 m).
    """
    import rasterio
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import from_bounds

    left, top = dst_transform.c, dst_transform.f
    right, bottom = left + cells * dst_transform.a, top + cells * dst_transform.e
    out = np.full((cells, cells), nodata, dtype=dtype)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4"):
        with rasterio.open(source_path(url)) as src:
            bounds = transform_bounds(dst_crs, src.crs, left, bottom, right, top, densify_pts=21)
            pad = 4 * max(abs(src.res[0]), abs(src.res[1]))  # small margin for resampling
            window = from_bounds(
                bounds[0] - pad, bounds[1] - pad, bounds[2] + pad, bounds[3] + pad, src.transform
            )
            window = window.round_offsets().round_lengths()
            data = src.read(1, window=window, boundless=True, fill_value=nodata).astype(dtype)
            reproject(
                source=data,
                destination=out,
                src_transform=src.window_transform(window),
                src_crs=src.crs,
                src_nodata=nodata,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=nodata,
                init_dest_nodata=False,
                resampling=resampling,
            )
    return out


def _read_mosaic(urls: list[str], dst_transform, dst_crs: str, cells: int, resampling, dtype, nodata):
    """Mosaic every source tile overlapping the target grid (fixes windows that cross a 1° / 3° edge).

    A source tile that does not exist (e.g. open sea for the DEM) is skipped. Missing cells end as `nodata`.
    """
    from rasterio.errors import RasterioIOError

    out = np.full((cells, cells), nodata, dtype=dtype)
    for url in urls:
        try:
            part = _read_reprojected(url, dst_transform, dst_crs, cells, resampling, dtype, nodata)
        except RasterioIOError:
            continue  # no source tile there (open sea)
        missing = np.isnan(out) if np.isnan(nodata) else out == nodata
        out[missing] = part[missing]
    return out


def _grid_bounds_latlon(dst_transform, crs: str, cells: int) -> tuple[float, float, float, float]:
    """(min_lat, min_lon, max_lat, max_lon) of the target grid."""
    from rasterio.warp import transform_bounds

    left, top = dst_transform.c, dst_transform.f
    right, bottom = left + cells * dst_transform.a, top + cells * dst_transform.e
    w, s, e, n = transform_bounds(crs, "EPSG:4326", left, bottom, right, top, densify_pts=21)
    return s, w, n, e


def _source_urls(bounds: tuple[float, float, float, float], sources: dict) -> dict[str, list[str]]:
    """URLs of every 1° DEM tile and 3° WorldCover tile that overlaps (min_lat, min_lon, max_lat, max_lon)."""
    s, w, n, e = bounds
    dem = [
        sources["dem"].format(lat=lat, lon=lon)
        for lat in range(math.floor(s), math.floor(n) + 1)
        for lon in range(math.floor(w), math.floor(e) + 1)
    ]
    worldcover = [
        sources["worldcover"].format(lat3=lat3, lon3=lon3)
        for lat3 in range(3 * math.floor(s / 3), 3 * math.floor(n / 3) + 1, 3)
        for lon3 in range(3 * math.floor(w / 3), 3 * math.floor(e / 3) + 1, 3)
    ]
    return {"dem": dem, "worldcover": worldcover}


def _cedar_mask(
    tile_spec: dict, dst_transform, crs: str, cells: int, landcover: np.ndarray, elevation: np.ndarray
):
    """Tree cells inside the configured cedar boxes and above their minimum elevation."""
    from rasterio.warp import transform as warp_transform

    cols, rows = np.meshgrid(np.arange(cells) + 0.5, np.arange(cells) + 0.5)
    xs = dst_transform.c + cols * dst_transform.a
    ys = dst_transform.f + rows * dst_transform.e
    lons, lats = warp_transform(crs, "EPSG:4326", xs.ravel().tolist(), ys.ravel().tolist())
    lats, lons = np.array(lats).reshape(cells, cells), np.array(lons).reshape(cells, cells)
    mask = np.zeros((cells, cells), dtype=bool)
    for box in tile_spec.get("cedar_boxes", []):
        inside = (
            (lats >= box["lat"][0])
            & (lats <= box["lat"][1])
            & (lons >= box["lon"][0])
            & (lons <= box["lon"][1])
        )
        mask |= inside & (landcover == TREE) & (elevation >= box["min_elev_m"])
    return mask


def water_layers(landcover: np.ndarray, tiles_cfg: dict) -> tuple[np.ndarray, np.ndarray]:
    """(crew water points, helicopter dip sites) from land cover.

    Water points: every water body of ≥ water_point_min_cells cells, plus one tanker/hydrant
    meeting point at the centre of each village of ≥ village_min_cells cells
    (🔴 assumption: villages have hydrants).
    Dip sites: water bodies of ≥ dip_site_min_cells cells (sea, large reservoirs).
    """
    water_point = np.zeros(landcover.shape, dtype=bool)
    dip_site = np.zeros(landcover.shape, dtype=bool)
    labels, n = ndimage.label(landcover == WATER)
    for i in range(1, n + 1):
        body = labels == i
        size = int(body.sum())
        if size >= tiles_cfg["water_point_min_cells"]:
            water_point |= body
        if size >= tiles_cfg["dip_site_min_cells"]:
            dip_site |= body
    village_labels, n_villages = ndimage.label(landcover == BUILT)
    sizes = ndimage.sum(landcover == BUILT, village_labels, range(1, n_villages + 1))
    big = [i + 1 for i, size in enumerate(sizes) if size >= tiles_cfg["village_min_cells"]]
    for r, c in ndimage.center_of_mass(landcover == BUILT, village_labels, big):
        water_point[int(round(r)), int(round(c))] = True
    return water_point, dip_site


def _read_layer(
    urls: list[str], lat: float, lon: float, cells: int, centre: int, crs: str, resampling, dtype, nodata
) -> np.ndarray:
    """One layer on the cells × cells grid, its central centre × centre cells read on their own grid (D90).

    Both grids are centred on (lat, lon) with 30 m cells, so the centre lands at offset (cells − centre) / 2.
    """
    out = _read_mosaic(urls, _target_grid(lat, lon, cells, 30.0, crs), crs, cells, resampling, dtype, nodata)
    if centre < cells:
        off = (cells - centre) // 2
        out[off : off + centre, off : off + centre] = _read_mosaic(
            urls, _target_grid(lat, lon, centre, 30.0, crs), crs, centre, resampling, dtype, nodata
        )
    return out


def build_tile(tile_id: str, cfg: dict, cells: int | None = None) -> TileMap:
    """Download (windowed), reproject and assemble one tile; returns the TileMap.

    `cells` overrides `tiles.tile_cells` (bank tiles near a held-out tile are built smaller, see build_tile_bank.py).
    """
    from rasterio.enums import Resampling

    tiles_cfg = cfg["tiles"]
    spec = tiles_cfg["tiles"][tile_id]
    lat, lon = spec["center"]
    cells, crs = int(cells or tiles_cfg["tile_cells"]), tiles_cfg["crs"]
    centre = min(int(tiles_cfg["centre_cells"]), cells)
    if (cells - centre) % 2:
        raise ValueError(f"a {cells}-cell tile cannot hold a centred {centre}-cell centre")
    dst_transform = _target_grid(lat, lon, cells, 30.0, crs)
    urls = _source_urls(_grid_bounds_latlon(dst_transform, crs, cells), tiles_cfg["sources"])

    print(f"[{tile_id}] DEM  ← {len(urls['dem'])} tile(s): {urls['dem']}")
    elevation = _read_layer(
        urls["dem"], lat, lon, cells, centre, crs, Resampling.bilinear, np.float32, np.nan
    )
    dem_missing = np.isnan(elevation)
    print(f"[{tile_id}] land ← {len(urls['worldcover'])} tile(s): {urls['worldcover']}")
    landcover = _read_layer(urls["worldcover"], lat, lon, cells, centre, crs, Resampling.mode, np.uint8, 0)
    # "No DEM tile" means open sea, but a failed download looks the same to _read_mosaic. Land with no elevation at
    # all is a failed read, not sea (2026-10-22: a network error built Bentael as a flat 0 m tile).
    land = (landcover != 0) & (landcover != WATER)
    if land.any() and dem_missing[land].all():
        raise RuntimeError(
            f"[{tile_id}] no DEM value on any land cell: the DEM download failed, retry the build"
        )
    elevation = np.where(dem_missing, 0.0, elevation).astype(np.float32)  # no DEM tile = open sea
    landcover[landcover == 0] = WATER  # WorldCover "no data" after mosaicking every tile = open sea

    fuel_keys = list(cfg["fire"]["fuel_models"])
    layers = landcover_to_layers(landcover, tiles_cfg, fuel_keys)
    cedar = _cedar_mask(spec, dst_transform, crs, cells, landcover, elevation)
    layers["value"][cedar] = tiles_cfg["value_weights"]["cedar"]
    water_point, dip_site = water_layers(landcover, tiles_cfg)

    shape = (cells, cells)
    tile = TileMap(
        tile_id=tile_id,
        fuel_keys=fuel_keys,
        elevation=elevation,
        landcover=landcover,
        load_mult=np.ones(shape, dtype=np.float32),
        water_point=water_point,
        dip_site=dip_site,
        fire_history=np.ones(shape, dtype=np.float32),  # TODO(W1): NASA FIRMS density
        meta={
            "name": spec["name"],
            "split": spec["split"],
            "center_latlon": [lat, lon],
            "crs": crs,
            "transform": list(dst_transform)[:6],
            "cell_m": 30.0,
            "cells": cells,
            "centre_cells": centre,  # read on its own grid = identical to the v1 tile of that size (D90)
            "sources": urls,
            "canopy_source": "fixed fraction per WorldCover class (fallback, §5.2)",
            "cedar_cells": int(cedar.sum()),
            "built": dt.date.today().isoformat(),
        },
        **layers,
    )
    return tile


def summarize(tile: TileMap) -> str:
    """One-paragraph description of a tile (land-cover shares, elevation, water)."""
    total = tile.landcover.size
    names = {10: "tree", 20: "shrub", 30: "grass", 40: "crop", 50: "built", 60: "bare", 80: "water"}
    shares = ", ".join(
        f"{names.get(int(c), int(c))} {100 * n / total:.0f}%"
        for c, n in zip(*np.unique(tile.landcover, return_counts=True), strict=True)
    )
    return (
        f"{tile.tile_id}: elevation {tile.elevation.min():.0f}–{tile.elevation.max():.0f} m · {shares} · "
        f"cedar cells {tile.meta.get('cedar_cells', 0)} · water points {int(tile.water_point.sum())} · "
        f"dip-site cells {int(tile.dip_site.sum())}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tile", action="append", default=[], help="tile id from configs/tiles.yaml")
    parser.add_argument("--all", action="store_true", help="build every tile in configs/tiles.yaml")
    args = parser.parse_args()
    cfg = load_config()
    tile_ids = list(cfg["tiles"]["tiles"]) if args.all else args.tile
    if not tile_ids:
        parser.error("give --tile <id> or --all")
    for tile_id in tile_ids:
        tile = build_tile(tile_id, cfg)
        tile.save(MAPS_DIR / tile_id)
        print(summarize(tile))


if __name__ == "__main__":
    main()
