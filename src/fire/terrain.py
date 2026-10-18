"""Slope and aspect from an elevation grid.

Grid convention used everywhere in the project: row 0 is the NORTH edge, column 0 the WEST
edge; x grows east (columns), y grows south (rows). Bearings are compass degrees
(0 = north, 90 = east), measured clockwise.
"""

from __future__ import annotations

import numpy as np

# Spread directions as (d_row, d_col). Indices 0–7 are the 8 grid neighbours (N, NE, E, SE, S, SW, W, NW);
# indices 8–15 are the 8 "knight" neighbours (two cells along one axis, one along the other: bearings 26.6°,
# 63.4°, … from north), added for SIM-V2 decision S2 (2026-10-18). A fire grid with only 8 directions has to
# zig-zag towards every other bearing, which makes wind-driven fires up to ~3× too narrow (Phase 1 diagnosis);
# the knight moves give it 16 straight directions. `configs/fire.yaml spread.neighbours` picks 8 or 16, and the
# engine uses the first n of these lists.
NEIGHBORS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1),
             (-2, 1), (-1, 2), (1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1)]  # fmt: skip
NEIGHBOR_BEARINGS = np.array([np.degrees(np.arctan2(dc, -dr)) % 360.0 for dr, dc in NEIGHBORS])
NEIGHBOR_DIST_CELLS = np.array([np.hypot(dr, dc) for dr, dc in NEIGHBORS])  # 1, √2 or √5


def knight_via(dr: int, dc: int) -> tuple[tuple[int, int], tuple[int, int]]:
    """The two cells a knight move from (0, 0) to (dr, dc) passes between, as offsets from the source.

    The straight line from the source centre to the target centre crosses the corner of exactly these two cells
    (e.g. a move 2 north, 1 east passes the cells 1 north and 1 north-east). The engine and the threat map only
    allow the move when both of them still carry fuel (UNBURNED or BURNING), so a knight move can never jump a
    1-cell firebreak line, road, river or wet strip that the 8 grid moves could not cross either.
    """
    if abs(dr) == 2:
        return (dr // 2, 0), (dr // 2, dc)
    return (0, dc // 2), (dr, dc // 2)


def neighbourhood(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The first `n` spread directions (8 or 16): offsets [n, 2], bearings [n], distances in cells [n], and the two
    "via" cells of each knight move as offsets [n, 2, 2] from the source (zeros for grid moves, which have none)."""
    if n not in (8, 16):
        raise ValueError(f"spread.neighbours must be 8 or 16, got {n}")
    offsets = np.array(NEIGHBORS[:n], dtype=np.int64)
    via = np.zeros((n, 2, 2), dtype=np.int64)
    for k in range(8, n):
        via[k] = knight_via(*NEIGHBORS[k])
    return offsets, NEIGHBOR_BEARINGS[:n].copy(), NEIGHBOR_DIST_CELLS[:n].copy(), via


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
