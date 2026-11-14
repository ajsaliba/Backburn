"""Per-episode map variation (PROJECT.md §5.7, decision 2026-10-13).

Applied to the cropped window of a TRAINING tile only:
  rotate/flip  — the agent can't memorise "north is uphill here"; wind is rotated to match
  fuel-load noise — smooth log-normal multiplier on fuel load (changes ROS through Rothermel)
  canopy noise — small, smooth; affects drawing and nothing else in v1
  terrain warp — vertical exaggeration + smooth low-amplitude bumps
All randomness comes from the episode's Generator, so (seed, parameters) reproduces the map.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter

from src.mapprep.tilemap import TileMap


def _smooth_noise(rng: np.random.Generator, shape: tuple[int, int], sigma_cells: float) -> np.ndarray:
    """Zero-mean, unit-std noise smoothed over ~sigma_cells."""
    field = gaussian_filter(rng.normal(size=shape), sigma_cells)
    return field / (field.std() + 1e-9)


def rotate_bearing(bearing_deg: float, k_rot90: int, flip: bool) -> float:
    """Where a compass bearing points after the same rot90 (counter-clockwise) + left-right flip."""
    out = (bearing_deg - 90.0 * k_rot90) % 360.0  # np.rot90 turns the map counter-clockwise
    if flip:
        out = (360.0 - out) % 360.0  # mirror east ↔ west
    return out


def transform_point(x: float, y: float, k_rot90: int, flip: bool, size_m: float) -> tuple[float, float]:
    """Where a point (metres from the window's top-left, may lie outside it) goes under the same
    rot90 (counter-clockwise) + left-right flip as the map.

    One counter-clockwise quarter turn of a square of side S maps (x, y) → (y, S − x): the east edge
    becomes the north edge. A left-right flip maps x → S − x.
    """
    for _ in range(k_rot90 % 4):
        x, y = y, size_m - x
    if flip:
        x = size_m - x
    return x, y


def vary(
    tile: TileMap, var_cfg: dict, rng: np.random.Generator
) -> tuple[TileMap, int, bool]:
    """Return (varied tile, k_rot90, flip). The caller rotates the wind with rotate_bearing().

    var_cfg["true_north"] (D171, demo episodes; absent = false): the rotation and mirror are still DRAWN, then dropped, so the fuel / canopy /
    terrain noise that follows is the same draw; only the map's orientation changes (north stays up)."""
    k_rot90, flip = 0, False
    if var_cfg["rotate_flip"]:
        k_rot90, flip = int(rng.integers(0, 4)), bool(rng.integers(0, 2))
        if var_cfg.get("true_north", False):
            k_rot90, flip = 0, False
    out = tile.transformed(k_rot90, flip)
    shape = out.shape
    smooth = var_cfg["noise_smooth_cells"]

    out.load_mult = (
        out.load_mult * np.exp(var_cfg["fuel_load_sigma"] * _smooth_noise(rng, shape, smooth))
    ).astype(np.float32)
    out.canopy = np.clip(
        out.canopy + var_cfg["canopy_sigma"] * _smooth_noise(rng, shape, smooth), 0, 1
    ).astype(np.float32)
    lo, hi = var_cfg["terrain_exaggeration"]
    mean_elev = float(out.elevation.mean())
    warped = mean_elev + (out.elevation - mean_elev) * rng.uniform(lo, hi)
    warped += var_cfg["terrain_noise_m"] * _smooth_noise(rng, shape, shape[0] / 8)
    out.elevation = warped.astype(np.float32)
    out.meta = dict(out.meta, varied=True)
    return out, k_rot90, flip
