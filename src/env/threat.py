"""Threat map: estimated time until the fire reaches each cell (PROJECT.md §5.5 channel 9).

The fire spreads from cell i to neighbour j in about d_ij / ROS_ij minutes (the mean waiting
time of the spread rule). The earliest arrival time at every cell is therefore a shortest-path
problem on the 8-neighbour grid graph — solved with Dijkstra's algorithm from all burning cells
at once (scipy.sparse.csgraph, compiled, ~10 ms for 128×128).

    threat = clip(1 − arrival_minutes / horizon, 0, 1)      (1 = burning now, 0 = not within horizon)

Firebreaks, burned and non-fuel cells block the paths; WET cells add their remaining wet time.
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import NEIGHBOR_DIST_CELLS, NEIGHBORS

_DIST_M = NEIGHBOR_DIST_CELLS * CELL_SIZE_M  # metres to each of the 8 neighbours


_GRAPHS: dict[tuple[int, int], tuple] = {}  # grid shape → cached graph structure (see _grid_graph)


def _grid_graph(h: int, w: int) -> tuple:
    """Every 8-neighbour edge of an h×w grid, built once per shape and stored in CSR order.

    Returns (k, dst, src, indices, indptr): direction, target and source cell of the edge at each CSR
    slot, plus the CSR structure. Only the weights change between calls, so rebuilding and re-sorting
    the sparse matrix every decision (the old way) was wasted work.
    """
    if (h, w) not in _GRAPHS:
        idx = np.arange(h * w).reshape(h, w)
        srcs, dsts, ks = [], [], []
        for k, (dr, dc) in enumerate(NEIGHBORS):
            # source cells (r, c) whose neighbour (r + dr, c + dc) is inside the grid
            rs, cs = slice(max(0, -dr), h - max(0, dr)), slice(max(0, -dc), w - max(0, dc))
            rt, ct = slice(max(0, dr), h - max(0, -dr)), slice(max(0, dc), w - max(0, -dc))
            srcs.append(idx[rs, cs].ravel())
            dsts.append(idx[rt, ct].ravel())
            ks.append(np.full(dsts[-1].size, k))
        src, dst, k = np.concatenate(srcs), np.concatenate(dsts), np.concatenate(ks)
        order = csr_matrix((np.arange(1, src.size + 1, dtype=np.float64), (src, dst)), shape=(h * w, h * w))
        slot = order.data.astype(np.int64) - 1  # which edge sits at each CSR slot
        _GRAPHS[(h, w)] = (k[slot], dst[slot], src[slot], order.indices, order.indptr)
    return _GRAPHS[(h, w)]


def arrival_minutes(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float
) -> np.ndarray:
    """Earliest fire arrival time (minutes) per cell; inf where the fire can't arrive within the horizon."""
    h, w = state.shape
    burning = (state == CellState.BURNING).ravel()
    if not burning.any():
        return np.full((h, w), np.inf)
    can_receive = ((state == CellState.UNBURNED) | (state == CellState.WET)).ravel()
    can_pass = can_receive | burning
    k, dst, src, indices, indptr = _grid_graph(h, w)
    rate = ros.reshape(len(NEIGHBORS), -1)[k, dst]
    ok = can_pass[src] & can_receive[dst] & (rate > 1e-6)
    # Time to cross the edge = distance / ROS (+ the target's remaining wet time); ∞ = no edge.
    weights = np.full(k.size, np.inf)
    weights[ok] = _DIST_M[k[ok]] / rate[ok] + wet_left.ravel()[dst[ok]]
    graph = csr_matrix((weights, indices, indptr), shape=(h * w, h * w))
    dist = dijkstra(graph, directed=True, indices=np.flatnonzero(burning), min_only=True, limit=horizon_min)
    return dist.reshape(h, w)


def threat_map(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float = 360.0
) -> np.ndarray:
    """Channel 9 of the observation: 0–1, higher = the fire arrives sooner."""
    minutes = arrival_minutes(state, ros, wet_left, horizon_min)
    return np.clip(1.0 - minutes / horizon_min, 0.0, 1.0).astype(np.float32)
