"""Synthetic maps: controlled test cases (flat, slope) and a procedural "Lebanese-like" tile.

Used by the sanity tests (PROJECT.md §15) and as an offline fallback when no real tile has
been built yet. A generated map is fully defined by (seed, parameters) — decision log
2026-10-11 "generated maps stored as seed + parameters, not data".
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter

from src.mapprep.tilemap import TileMap

# WorldCover codes used by the procedural map
TREE, SHRUB, GRASS, CROP, BUILT, BARE, WATER = 10, 20, 30, 40, 50, 60, 80


def landcover_to_layers(
    landcover: np.ndarray, tiles_cfg: dict, fuel_keys: list[str]
) -> dict[str, np.ndarray]:
    """WorldCover classes → fuel index, value weight and default canopy (configs/tiles.yaml)."""
    fuel = np.full(landcover.shape, -1, dtype=np.int8)
    value = np.zeros(landcover.shape, dtype=np.float32)
    canopy = np.zeros(landcover.shape, dtype=np.float32)
    weights = tiles_cfg["value_weights"]
    for code, spec in tiles_cfg["landcover"].items():
        mask = landcover == int(code)
        if spec["fuel"] is not None:
            fuel[mask] = fuel_keys.index(spec["fuel"])
        if spec["value_class"] is not None:
            value[mask] = weights[spec["value_class"]]
        canopy[mask] = spec["canopy"]
    return {"fuel": fuel, "value": value, "canopy": canopy}


def uniform_map(
    size: int,
    landcover_code: int,
    cfg: dict,
    fuel_keys: list[str],
    slope_deg: float = 0.0,
    upslope_bearing_deg: float = 0.0,
) -> TileMap:
    """One land-cover class everywhere on a plane (optionally tilted). For sanity tests."""
    rows, cols = np.mgrid[0:size, 0:size].astype(np.float32)
    rise = np.tan(np.radians(slope_deg)) * 30.0  # metres per cell along the upslope direction
    east, north = np.sin(np.radians(upslope_bearing_deg)), np.cos(np.radians(upslope_bearing_deg))
    elevation = 500.0 + rise * (cols * east - rows * north)
    landcover = np.full((size, size), landcover_code, dtype=np.uint8)
    return _assemble("uniform", elevation, landcover, cfg, fuel_keys)


def procedural_map(size: int, seed: int, cfg: dict, fuel_keys: list[str]) -> TileMap:
    """A mountain-valley tile: ridges, forest on slopes, maquis, grass/crops low, villages, a lake."""
    rng = np.random.default_rng(seed)

    def noise(sigma: float) -> np.ndarray:
        field = gaussian_filter(rng.normal(size=(size, size)), sigma)
        return (field - field.mean()) / (field.std() + 1e-9)

    elevation = 900 + 250 * noise(size / 6) + 60 * noise(size / 20) + 8 * noise(2)
    wetness = noise(size / 10)
    elev_n = (elevation - elevation.min()) / (np.ptp(elevation) + 1e-9)

    landcover = np.full((size, size), SHRUB, dtype=np.uint8)
    landcover[(elev_n > 0.45) & (wetness > -0.3)] = TREE
    landcover[(elev_n < 0.35) & (wetness < 0.0)] = GRASS
    landcover[(elev_n < 0.30) & (wetness > 0.4)] = CROP
    landcover[elev_n > 0.92] = BARE
    # Villages: a few blobs on gentle mid-slopes.
    for _ in range(max(2, size // 48)):
        r, c = rng.integers(size // 8, size - size // 8, size=2)
        radius = rng.integers(3, 7)
        rr, cc = np.ogrid[:size, :size]
        landcover[(rr - r) ** 2 + (cc - c) ** 2 <= radius**2] = BUILT
    # One reservoir in the lowest area.
    low = np.unravel_index(np.argmin(gaussian_filter(elevation, 4)), elevation.shape)
    rr, cc = np.ogrid[:size, :size]
    lake = (rr - low[0]) ** 2 + (cc - low[1]) ** 2 <= (size // 20) ** 2
    landcover[lake] = WATER
    elevation[lake] = elevation[lake].min()

    tile = _assemble(f"synthetic_{seed}", elevation.astype(np.float32), landcover, cfg, fuel_keys)
    tile.water_point[lake] = True
    tile.dip_site[lake] = lake.sum() >= cfg["tiles"]["dip_site_min_cells"]
    tile.meta.update(source="procedural", seed=seed)
    return tile


def _assemble(
    tile_id: str, elevation: np.ndarray, landcover: np.ndarray, cfg: dict, fuel_keys: list[str]
) -> TileMap:
    layers = landcover_to_layers(landcover, cfg["tiles"], fuel_keys)
    shape = landcover.shape
    return TileMap(
        tile_id=tile_id,
        fuel_keys=fuel_keys,
        elevation=elevation.astype(np.float32),
        landcover=landcover,
        load_mult=np.ones(shape, dtype=np.float32),
        water_point=np.zeros(shape, dtype=bool),
        dip_site=np.zeros(shape, dtype=bool),
        fire_history=np.ones(shape, dtype=np.float32),
        meta={"name": tile_id, "source": "synthetic", "split": "train"},
        **layers,
    )
