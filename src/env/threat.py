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


def arrival_minutes(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float
) -> np.ndarray:
    """Earliest fire arrival time (minutes) per cell; inf where the fire can't arrive within the horizon."""
    h, w = state.shape
    idx = np.arange(h * w).reshape(h, w)
    burning = state == CellState.BURNING
    can_receive = (state == CellState.UNBURNED) | (state == CellState.WET)
    can_pass = can_receive | burning
    srcs, dsts, weights = [], [], []
    for k, (dr, dc) in enumerate(NEIGHBORS):
        # source cells (r, c) whose neighbour (r + dr, c + dc) is inside the grid
        rs = slice(max(0, -dr), h - max(0, dr))
        cs = slice(max(0, -dc), w - max(0, dc))
        rt = slice(max(0, dr), h - max(0, -dr))
        ct = slice(max(0, dc), w - max(0, -dc))
        rate = ros[k][rt, ct]
        ok = can_pass[rs, cs] & can_receive[rt, ct] & (rate > 1e-6)
        srcs.append(idx[rs, cs][ok])
        dsts.append(idx[rt, ct][ok])
        weights.append(NEIGHBOR_DIST_CELLS[k] * CELL_SIZE_M / rate[ok] + wet_left[rt, ct][ok])
    graph = csr_matrix(
        (np.concatenate(weights), (np.concatenate(srcs), np.concatenate(dsts))), shape=(h * w, h * w)
    )
    sources = idx[burning]
    if sources.size == 0:
        return np.full((h, w), np.inf)
    dist = dijkstra(graph, directed=True, indices=sources, min_only=True, limit=horizon_min)
    return dist.reshape(h, w)


def threat_map(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float = 360.0
) -> np.ndarray:
    """Channel 9 of the observation: 0–1, higher = the fire arrives sooner."""
    minutes = arrival_minutes(state, ros, wet_left, horizon_min)
    return np.clip(1.0 - minutes / horizon_min, 0.0, 1.0).astype(np.float32)
