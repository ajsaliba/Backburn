"""Threat map: estimated time until the fire reaches each cell (PROJECT.md §5.5 channel 9).

The fire spreads from cell i to neighbour j in about d_ij / ROS_ij minutes (the mean waiting
time of the spread rule). The earliest arrival time at every cell is therefore a shortest-path
problem on the grid graph with the engine's spread directions (16 = 8 grid + 8 knight neighbours, S2) —
solved with Dijkstra's algorithm from all burning cells at once (scipy.sparse.csgraph, compiled).

    threat = clip(1 − arrival_minutes / horizon, 0, 1)      (1 = burning now, 0 = not within horizon)

Firebreaks, burned and non-fuel cells block the paths; WET cells add their remaining wet time. A knight
edge also needs fuel in the two cells it passes between (UNBURNED or BURNING), exactly as in the engine.
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import neighbourhood

_GRAPHS: dict[tuple[int, int, int], tuple] = {}  # (h, w, n_dirs) → cached graph structure (see _grid_graph)


def _shift(sl: tuple[slice, slice], dr: int, dc: int) -> tuple[slice, slice]:
    """The same block of cells moved by (dr, dc)."""
    rows, cols = sl
    return slice(rows.start + dr, rows.stop + dr), slice(cols.start + dc, cols.stop + dc)


def _grid_graph(h: int, w: int, n_dirs: int) -> tuple:
    """Every edge of an h×w grid with `n_dirs` spread directions, built once per shape.

    Edges are listed direction by direction: for direction k, every source cell in the block `src` of the grid
    sends an edge to the cell (dr, dc) away, i.e. to the block `dst` (a knight edge also has the two blocks it
    passes between). Working on these 2-D blocks (array views) is much faster than gathering 262,000 edge
    endpoints one by one. Returns (per-direction blocks, perm, indices, indptr): `perm` puts the direction-major
    edge list into CSR order, so only the weights change between calls (no re-sorting of the sparse matrix).
    """
    if (h, w, n_dirs) not in _GRAPHS:
        offsets, _, dist_cells, via = neighbourhood(n_dirs)
        idx = np.arange(h * w).reshape(h, w)
        blocks, srcs, dsts = [], [], []
        for k, (dr, dc) in enumerate(offsets):
            # source cells (r, c) whose neighbour (r + dr, c + dc) is inside the grid
            src = slice(max(0, -dr), h - max(0, dr)), slice(max(0, -dc), w - max(0, dc))
            dst = _shift(src, dr, dc)
            vias = [_shift(src, *via[k, i]) for i in range(2)] if k >= 8 else []  # always inside when dst is
            blocks.append((k, float(dist_cells[k] * CELL_SIZE_M), src, dst, vias))
            srcs.append(idx[src].ravel())
            dsts.append(idx[dst].ravel())
        src_all, dst_all = np.concatenate(srcs), np.concatenate(dsts)
        order = csr_matrix(
            (np.arange(1, src_all.size + 1, dtype=np.float64), (src_all, dst_all)), shape=(h * w, h * w)
        )
        perm = order.data.astype(np.int64) - 1  # which edge (in direction-major order) sits at each CSR slot
        _GRAPHS[(h, w, n_dirs)] = (blocks, perm, order.indices, order.indptr)
    return _GRAPHS[(h, w, n_dirs)]


def arrival_minutes(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float
) -> np.ndarray:
    """Earliest fire arrival time (minutes) per cell; inf where the fire can't arrive within the horizon."""
    h, w = state.shape
    burning = state == CellState.BURNING
    if not burning.any():
        return np.full((h, w), np.inf)
    can_receive = (state == CellState.UNBURNED) | (state == CellState.WET)
    can_pass = can_receive | burning
    # A knight edge needs fuel in both cells it passes between. A WET in-between cell blocks the edge for the whole
    # horizon here, while the engine reopens it once the water dries; the grid paths (with the wet delay) cover most of
    # that, so the estimate errs slightly late (physics review 2026-10-18: accepted, small).
    fuel_left = (state == CellState.UNBURNED) | burning
    blocks, perm, indices, indptr = _grid_graph(h, w, ros.shape[0])
    parts = []
    for k, dist_m, src, dst, vias in blocks:
        rate = ros[k][dst].astype(np.float64)  # float64 maths like the rest of the module
        ok = can_pass[src] & can_receive[dst] & (rate > 1e-6)
        for via in vias:
            ok &= fuel_left[via]
        # Time to cross the edge = distance / ROS (+ the target's remaining wet time); ∞ = no edge.
        minutes = dist_m / np.where(ok, rate, 1.0) + wet_left[dst]
        parts.append(np.where(ok, minutes, np.inf).ravel())
    weights = np.concatenate(parts)[perm]
    graph = csr_matrix((weights, indices, indptr), shape=(h * w, h * w))
    dist = dijkstra(graph, directed=True, indices=np.flatnonzero(burning), min_only=True, limit=horizon_min)
    return dist.reshape(h, w)


def threat_map(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float = 360.0
) -> np.ndarray:
    """Channel 9 of the observation: 0–1, higher = the fire arrives sooner."""
    minutes = arrival_minutes(state, ros, wet_left, horizon_min)
    return np.clip(1.0 - minutes / horizon_min, 0.0, 1.0).astype(np.float32)
