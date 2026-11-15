"""Threat map: estimated time until the fire reaches each cell (PROJECT.md §5.5 channel 9).

The fire spreads from cell i to neighbour j in about d_ij / ROS_ij minutes (the mean waiting
time of the spread rule). The earliest arrival time at every cell is therefore a shortest-path
problem on the grid graph with the engine's spread directions (16 = 8 grid + 8 knight neighbours, S2) —
solved with Dijkstra's algorithm from all burning cells at once (scipy.sparse.csgraph, compiled).

    threat = clip(1 − arrival_minutes / horizon, 0, 1)      (1 = burning now, 0 = not within horizon)

Firebreaks, burned and non-fuel cells block the paths; WET cells add the delay passed in `wet_left` (the env passes
the fade-corrected delay, `WildfireEnv._wet_delay_min`: fully wet part + the progress lost during the fade, not the
whole wet time, 2026-11-15). A knight
edge also needs fuel in the two cells it passes between (UNBURNED or BURNING), exactly as in the engine.

On the pooled grid (`scenario.threat.pool` = 2, D88, 2026-10-24): the agent only sees the threat at 60 m (the
observation max-pools it 2 × 2), so it is computed directly on 2 × 2 blocks — 4× fewer cells for Dijkstra. A block is
BURNING if any of its cells burns, can receive fire if any cell is UNBURNED or WET, has the smallest wet time left
among those (0 if one is dry), and its neighbours are 60 m away. Its ROS per direction is the mean over the block's cells
that spread in that direction at all (ROS > 0, so water/rock cells do not dilute it); it depends only on the ROS field,
so it is computed once per field (the field changes with the wind walk every 15 min) instead of at every decision.
The 60 m map is repeated back to 30 m for the helicopter script (most-threatened asset = value × threat).
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import neighbourhood

THREAT_HORIZON_MIN = 360.0  # threat = 1 − arrival / horizon; the units read arrival back from it (Phase 4e)
_GRAPHS: dict[tuple, tuple] = {}  # (h, w, n_dirs, cell_m) → cached graph structure (see _grid_graph)
_POOLED_ROS: list = [
    None,
    None,
]  # [ROS field object, its pooled version]: recomputed only when the field is replaced


def _shift(sl: tuple[slice, slice], dr: int, dc: int) -> tuple[slice, slice]:
    """The same block of cells moved by (dr, dc)."""
    rows, cols = sl
    return slice(rows.start + dr, rows.stop + dr), slice(cols.start + dc, cols.stop + dc)


def _grid_graph(h: int, w: int, n_dirs: int, cell_m: float = CELL_SIZE_M) -> tuple:
    """Every edge of an h×w grid with `n_dirs` spread directions, built once per shape.

    Edges are listed direction by direction: for direction k, every source cell in the block `src` of the grid
    sends an edge to the cell (dr, dc) away, i.e. to the block `dst` (a knight edge also has the two blocks it
    passes between). Working on these 2-D blocks (array views) is much faster than gathering 262,000 edge
    endpoints one by one. Returns (per-direction blocks, perm, indices, indptr): `perm` puts the direction-major
    edge list into CSR order, so only the weights change between calls (no re-sorting of the sparse matrix).
    """
    if (h, w, n_dirs, cell_m) not in _GRAPHS:
        offsets, _, dist_cells, via = neighbourhood(n_dirs)
        idx = np.arange(h * w).reshape(h, w)
        blocks, srcs, dsts = [], [], []
        for k, (dr, dc) in enumerate(offsets):
            # source cells (r, c) whose neighbour (r + dr, c + dc) is inside the grid
            src = slice(max(0, -dr), h - max(0, dr)), slice(max(0, -dc), w - max(0, dc))
            dst = _shift(src, dr, dc)
            vias = [_shift(src, *via[k, i]) for i in range(2)] if k >= 8 else []  # always inside when dst is
            blocks.append((k, float(dist_cells[k] * cell_m), src, dst, vias))
            srcs.append(idx[src].ravel())
            dsts.append(idx[dst].ravel())
        src_all, dst_all = np.concatenate(srcs), np.concatenate(dsts)
        order = csr_matrix(
            (np.arange(1, src_all.size + 1, dtype=np.float64), (src_all, dst_all)), shape=(h * w, h * w)
        )
        perm = order.data.astype(np.int64) - 1  # which edge (in direction-major order) sits at each CSR slot
        _GRAPHS[(h, w, n_dirs, cell_m)] = (blocks, perm, order.indices, order.indptr)
    return _GRAPHS[(h, w, n_dirs, cell_m)]


def arrival_minutes(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, horizon_min: float, cell_m: float = CELL_SIZE_M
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
    blocks, perm, indices, indptr = _grid_graph(h, w, ros.shape[0], cell_m)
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


def pooled_inputs(
    state: np.ndarray, ros: np.ndarray, wet_left: np.ndarray, pool: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The threat-map inputs on pool × pool blocks (module docstring): (state, ros [n_dirs], wet_left) per block."""
    h, w = state.shape
    blk = (h // pool, pool, w // pool, pool)

    def any_block(mask: np.ndarray) -> np.ndarray:
        return mask.reshape(blk).any(axis=(1, 3))

    out = np.full(
        (h // pool, w // pool), CellState.BURNED, dtype=np.uint8
    )  # nothing left to burn = blocks paths
    out[any_block(state == CellState.WET)] = CellState.WET
    out[any_block(state == CellState.UNBURNED)] = CellState.UNBURNED
    out[any_block(state == CellState.BURNING)] = CellState.BURNING
    wet = np.where(state == CellState.WET, wet_left, np.inf).reshape(blk).min(axis=(1, 3))
    wet = np.where(out == CellState.WET, wet, 0.0).astype(np.float32)  # a dry cell in the block: no wait
    return out, pooled_ros(ros, pool), wet


def pooled_ros(ros: np.ndarray, pool: int) -> np.ndarray:
    """Per direction, the mean ROS of each block's cells with ROS > 0 (cached while the field object is the same:
    FireGrid.set_conditions always installs a new array, and nothing changes one in place)."""
    if _POOLED_ROS[0] is not ros:
        # One strided slice per position in the block (ros[:, i::pool, j::pool]): several times faster than a reshaped
        # sum over the 16 × W × W field.
        parts = [ros[:, i::pool, j::pool] for i in range(pool) for j in range(pool)]
        total = sum(parts[1:], parts[0].copy())
        count = sum((part > 0).astype(np.float32) for part in parts)
        _POOLED_ROS[:] = [ros, (total / np.maximum(count, 1.0)).astype(np.float32)]
    return _POOLED_ROS[1]


def threat_map(
    state: np.ndarray,
    ros: np.ndarray,
    wet_left: np.ndarray,
    horizon_min: float = THREAT_HORIZON_MIN,
    pool: int = 1,
) -> np.ndarray:
    """Channel 9 of the observation: 0–1, higher = the fire arrives sooner. [H, W] at 30 m in both modes;
    with pool > 1 it is computed on pool × pool blocks and repeated back (D88)."""
    if pool > 1:
        coarse = arrival_minutes(*pooled_inputs(state, ros, wet_left, pool), horizon_min, CELL_SIZE_M * pool)
        minutes = coarse.repeat(pool, axis=0).repeat(pool, axis=1)
    else:
        minutes = arrival_minutes(state, ros, wet_left, horizon_min)
    return np.clip(1.0 - minutes / horizon_min, 0.0, 1.0).astype(np.float32)
