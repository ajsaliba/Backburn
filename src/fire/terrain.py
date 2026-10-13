"""Slope and aspect from an elevation grid.

Grid convention used everywhere in the project: row 0 is the NORTH edge, column 0 the WEST
edge; x grows east (columns), y grows south (rows). Bearings are compass degrees
(0 = north, 90 = east), measured clockwise.
"""

from __future__ import annotations

import numpy as np

# The 8 neighbour directions: (d_row, d_col) and their compass bearing.
NEIGHBORS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
NEIGHBOR_BEARINGS = np.array([0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0])
NEIGHBOR_DIST_CELLS = np.array([1.0, np.sqrt(2), 1.0, np.sqrt(2), 1.0, np.sqrt(2), 1.0, np.sqrt(2)])


def slope_and_upslope(elevation: np.ndarray, cell_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Return (tan of the steepest slope, compass bearing pointing UPHILL) per cell.

    np.gradient gives dz/drow and dz/dcol. Rows grow southward, so dz/dnorth = -dz/drow.
    """
    dz_drow, dz_dcol = np.gradient(elevation.astype(np.float64), cell_m)
    dz_east = dz_dcol
    dz_north = -dz_drow
    tan_slope = np.hypot(dz_east, dz_north)
    upslope_bearing = np.degrees(np.arctan2(dz_east, dz_north)) % 360.0
    return tan_slope.astype(np.float32), upslope_bearing.astype(np.float32)


def bearing_to_vector(bearing_deg: np.ndarray | float) -> tuple[np.ndarray, np.ndarray]:
    """Unit vector (east, north) of a compass bearing."""
    rad = np.radians(bearing_deg)
    return np.sin(rad), np.cos(rad)
