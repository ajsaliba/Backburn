"""Build a real terrain tile from public data (PROJECT.md §5.2, roadmap W1 "map pipeline").

    Copernicus DEM GLO-30 (AWS open data, Cloud-Optimised GeoTIFF)  → elevation
    ESA WorldCover 2021 10 m (AWS open data, COG)                   → land cover → fuel, value, canopy
    configs/tiles.yaml cedar boxes                                  → cedar value
    WorldCover water bodies + village centroids                      → crew water points, helicopter dip sites

Both sources are COGs, so we read only the small window around the tile over HTTP (a few MB),
then reproject to a square grid of 30 m cells in UTM zone 36N. Output: data/maps/<tile_id>/
static.npz + meta.json (small, committed) — see src/mapprep/tilemap.py for the layers.

Usage:
    uv sync --extra gis
    uv run python -m src.mapprep.build_tile --tile chouf_01
    uv run python -m src.mapprep.build_tile --all
"""

from __future__ import annotations

import argparse
import datetime as dt
import math

import numpy as np
from scipy import ndimage

from src.config import ROOT, load_config
from src.mapprep.synthetic import BUILT, TREE, WATER, landcover_to_layers
from src.mapprep.tilemap import TileMap

MAPS_DIR = ROOT / "data" / "maps"


def _target_grid(center_lat: float, center_lon: float, cells: int, cell_m: float, crs: str):
    """Affine transform of a cells×cells grid of cell_m metres centred on (lat, lon) in `crs`."""
    from rasterio.transform import from_origin
    from rasterio.warp import transform as warp_transform

    xs, ys = warp_transform("EPSG:4326", crs, [center_lon], [center_lat])
    half = cells * cell_m / 2.0
    return from_origin(xs[0] - half, ys[0] + half, cell_m, cell_m)


def _read_reprojected(url: str, dst_transform, dst_crs: str, cells: int, resampling, dtype) -> np.ndarray:
    """Read only the needed window of a remote COG and reproject it onto the target grid."""
    import rasterio
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import from_bounds

    left, top = dst_transform.c, dst_transform.f
    right, bottom = left + cells * dst_transform.a, top + cells * dst_transform.e
    out = np.zeros((cells, cells), dtype=dtype)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4"):
        with rasterio.open(url) as src:
            bounds = transform_bounds(dst_crs, src.crs, left, bottom, right, top, densify_pts=21)
            pad = 4 * max(abs(src.res[0]), abs(src.res[1]))  # small margin for resampling
            window = from_bounds(
                bounds[0] - pad, bounds[1] - pad, bounds[2] + pad, bounds[3] + pad, src.transform
            )
            window = window.round_offsets().round_lengths()
            data = src.read(1, window=window, boundless=True, fill_value=0)
            reproject(
                source=data,
                destination=out,
                src_transform=src.window_transform(window),
                src_crs=src.crs,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                resampling=resampling,
            )
    return out


def _source_urls(lat: float, lon: float, sources: dict) -> dict[str, str]:
    """URLs of the 1° DEM tile and 3° WorldCover tile containing (lat, lon)."""
    lat1, lon1 = math.floor(lat), math.floor(lon)
    lat3, lon3 = 3 * math.floor(lat / 3), 3 * math.floor(lon / 3)
    return {
        "dem": sources["dem"].format(lat=lat1, lon=lon1),
        "worldcover": sources["worldcover"].format(lat3=lat3, lon3=lon3),
    }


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


def build_tile(tile_id: str, cfg: dict) -> TileMap:
    """Download (windowed), reproject and assemble one tile; returns the TileMap."""
    from rasterio.enums import Resampling

    tiles_cfg = cfg["tiles"]
    spec = tiles_cfg["tiles"][tile_id]
    lat, lon = spec["center"]
    cells, crs = tiles_cfg["tile_cells"], tiles_cfg["crs"]
    dst_transform = _target_grid(lat, lon, cells, 30.0, crs)
    urls = _source_urls(lat, lon, tiles_cfg["sources"])

    print(f"[{tile_id}] DEM  ← {urls['dem']}")
    elevation = _read_reprojected(urls["dem"], dst_transform, crs, cells, Resampling.bilinear, np.float32)
    print(f"[{tile_id}] land ← {urls['worldcover']}")
    landcover = _read_reprojected(urls["worldcover"], dst_transform, crs, cells, Resampling.mode, np.uint8)
    landcover[landcover == 0] = WATER  # WorldCover "no data" here is open sea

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
