"""Anchored line (G2, D149): where a crew ordered to LINE a sector cuts its line.

The v1 rule cut one straight sector edge. Real hand line is anchored (it starts at something the fire cannot cross:
a road, burned ground, rock, an earlier line), follows the fire's edge at a safe distance, and ties into burned ground
at its end, so the fire cannot get round it (NWCG Fireline Handbook, "anchor, flank and pinch").

How the line is found, in the ordered sector (all inputs are what the units already have: the cell states, the
arrival map read back from the threat map, and the crew's line rate):
1. Isochrone. For a time T, the region the fire reaches before T (arrival < T, plus burning and burned cells) has an
   outer border; its cuttable cells inside the sector are a line that follows the fire's edge "T minutes ahead".
2. Choose T. Walk T up in steps; take the first T for which the crew can get there, cut every cell in order and still
   be `margin_min` ahead of the fire at each cell (cut time = 30 m / line rate). If no T is enough, take the T that
   lets the most cells be finished in time (the crew skips the others while working: `Engine._too_late`).
3. Anchor + tie-in. Order the cells into a path that starts at the end nearest an anchor cell, and add straight
   connectors (at most `tie_in_max_cells`) from that anchor to the start and from the far end to its nearest anchor.
   Anchors are cells the FIRE cannot burn: burned, firebreak, non-fuel. OSM roads are not anchors: the fire grid does
   not know them (a road cell burns like its land cover), so a line tied to one would leak.

Pure NumPy on small arrays (one sector, ≤ 24 × 24 cells at W 192); called once per new LINE order.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from src.contract import CELL_SIZE_M, CellState

CUTTABLE = (int(CellState.UNBURNED), int(CellState.WET))
ANCHOR_STATES = (int(CellState.BURNED), int(CellState.FIREBREAK), int(CellState.NONFUEL))
REACHED_STATES = (int(CellState.BURNING), int(CellState.BURNED))


def isochrone_cells(
    state: np.ndarray, arrival: np.ndarray, box: tuple[int, int, int, int], t_min: float
) -> np.ndarray:
    """Cuttable cells of the box on the outer border of the region the fire reaches before `t_min` (row, col array).

    Border = not reached, but one of its 8 neighbours is: an 8-neighbour border is 4-connected, so a line along it
    leaves no diagonal gap."""
    r0, r1, c0, c1 = box
    h, w = state.shape
    a0, a1, b0, b1 = max(r0 - 1, 0), min(r1 + 1, h), max(c0 - 1, 0), min(c1 + 1, w)  # one cell around the box
    sub_state = state[a0:a1, b0:b1]
    reached = (arrival[a0:a1, b0:b1] < t_min) | np.isin(sub_state, REACHED_STATES)
    padded = np.pad(reached, 1)
    near = np.zeros_like(reached)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr or dc:
                near |= padded[1 + dr : 1 + dr + reached.shape[0], 1 + dc : 1 + dc + reached.shape[1]]
    border = near & ~reached & np.isin(sub_state, CUTTABLE)
    inside = np.zeros_like(border)
    inside[r0 - a0 : r1 - a0, c0 - b0 : c1 - b0] = True
    rows, cols = np.nonzero(border & inside)
    return np.stack([rows + a0, cols + b0], axis=1)


def order_path(cells: np.ndarray, start: int) -> list[tuple[int, int]]:
    """Order cells into a walking path: from `cells[start]`, always the nearest cell not yet in the path."""
    left = [tuple(int(v) for v in c) for c in cells]
    path = [left.pop(start)]
    while left:
        last = np.array(path[-1])
        d = np.hypot(*(np.array(left) - last).T)
        path.append(left.pop(int(np.argmin(d))))
    return path


def straight_cells(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[int, int]]:
    """Cells on the straight segment from a to b, both ends excluded, in order from a (4-connected steps)."""
    out: list[tuple[int, int]] = []
    r, c = a
    while (r, c) != b:
        dr, dc = b[0] - r, b[1] - c
        if abs(dr) >= abs(dc):  # one step at a time on the longer axis first: 4-connected, no diagonal gaps
            r += int(np.sign(dr))
        else:
            c += int(np.sign(dc))
        if (r, c) != b:
            out.append((r, c))
    return out


def _nearest_anchor(cell: tuple[int, int], anchors: np.ndarray) -> tuple[tuple[int, int], int] | None:
    """The anchor cell nearest to `cell` (Chebyshev) and that distance, or None if there are no anchors."""
    if anchors.size == 0:
        return None
    d = np.max(np.abs(anchors - np.array(cell)), axis=1)
    i = int(np.argmin(d))
    return (int(anchors[i, 0]), int(anchors[i, 1])), int(d[i])


def anchor_cells(state: np.ndarray, box: tuple[int, int, int, int], reach: int) -> np.ndarray:
    """Anchor cells within `reach` cells of the box: burned, firebreak or non-fuel (cells the fire cannot burn)."""
    r0, r1, c0, c1 = box
    h, w = state.shape
    a0, a1, b0, b1 = max(r0 - reach, 0), min(r1 + reach, h), max(c0 - reach, 0), min(c1 + reach, w)
    ok = np.isin(state[a0:a1, b0:b1], ANCHOR_STATES)
    rows, cols = np.nonzero(ok)
    return np.stack([rows + a0, cols + b0], axis=1)


def _connect(path: list[tuple[int, int]], state: np.ndarray, anchors: np.ndarray, max_cells: int) -> list:
    """Add a straight connector from the nearest anchor to the start, and from the end to its nearest anchor."""
    out = list(path)
    for end in (0, -1):
        found = _nearest_anchor(out[end], anchors)
        if found is None or found[1] <= 1 or found[1] > max_cells:
            continue  # already touching an anchor, or none close enough: that end stays as it is
        link = [c for c in straight_cells(found[0], out[end]) if int(state[c]) in CUTTABLE]
        out = link + out if end == 0 else out + link[::-1]
    return out


def cells_in_time(
    path: list[tuple[int, int]], arrival: np.ndarray, eta_min: float, cut_min: Callable, margin: float
) -> int:
    """How many cells of the path the crew finishes at least `margin` minutes before the fire reaches them."""
    t, ok = eta_min, 0
    for cell in path:
        t += cut_min(cell)
        ok += int(t + margin <= float(arrival[cell]))
    return ok


def plan_anchored_line(
    state: np.ndarray,
    arrival: np.ndarray,
    box: tuple[int, int, int, int],
    crew_cell: tuple[int, int],
    eta_min: Callable[[tuple[int, int]], float],
    rate_m_per_min: Callable[[tuple[int, int]], float],
    cfg: dict,
) -> list[tuple[int, int]]:
    """The cells to cut, in order, for a LINE order on `box` (empty if the fire reaches no cell of the box within
    `max_min`: the caller then falls back to the sector-edge rule)."""
    anchors = anchor_cells(state, box, int(cfg["tie_in_max_cells"]))

    def cut_min(cell: tuple[int, int]) -> float:
        return CELL_SIZE_M / rate_m_per_min(cell)

    best: tuple[int, list] = (-1, [])
    for t in np.arange(cfg["step_min"], cfg["max_min"] + 1e-9, cfg["step_min"]):
        cells = isochrone_cells(state, arrival, box, float(t))
        if cells.shape[0] == 0:
            continue
        if anchors.size:  # start at the cell nearest an anchor
            d = np.max(np.abs(cells[:, None, :] - anchors[None, :, :]), axis=2).min(axis=1)
            start = int(np.argmin(d))
        else:  # no anchor near: start nearest the crew
            start = int(np.argmin(np.hypot(*(cells - np.array(crew_cell)).T)))
        path = _connect(order_path(cells, start), state, anchors, int(cfg["tie_in_max_cells"]))
        done = cells_in_time(path, arrival, eta_min(path[0]), cut_min, float(cfg["margin_min"]))
        if done == len(path):
            return path  # the first T the crew can cut in full, with the margin
        if done > best[0]:
            best = (done, path)
    return best[1]
