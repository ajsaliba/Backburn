"""G2 (D149): the anchored line follows a fire isochrone, starts at an anchor and ties in (src/units/anchored_line.py).
Synthetic arrays only: a fire front coming from the west, arrival = 10 min per column."""

import numpy as np

from src.contract import CellState
from src.units.anchored_line import isochrone_cells, plan_anchored_line, straight_cells

CFG = {"margin_min": 20, "step_min": 10, "max_min": 300, "tie_in_max_cells": 8}
BOX = (0, 24, 0, 24)  # one 24 × 24 sector


def _front(size: int = 24) -> tuple[np.ndarray, np.ndarray]:
    """All unburned; the fire reaches column c after 10·c minutes (a straight front moving east)."""
    state = np.full((size, size), int(CellState.UNBURNED), dtype=np.int8)
    arrival = np.tile(np.arange(size, dtype=float) * 10.0, (size, 1))
    return state, arrival


def test_the_isochrone_is_the_column_the_fire_reaches_at_t():
    state, arrival = _front()
    cells = isochrone_cells(state, arrival, BOX, 50.0)
    assert set(cells[:, 1].tolist()) == {5}  # first column with arrival ≥ 50 next to one below it
    assert len(cells) == 24


def test_burning_and_burned_cells_count_as_reached():
    state, arrival = _front()
    state[:, :3] = int(CellState.BURNED)
    arrival[:, :3] = np.inf  # the arrival map has no time for cells already burned
    cells = isochrone_cells(state, arrival, BOX, 10.0)
    assert set(cells[:, 1].tolist()) == {3}


def _touches(cell, state, kinds) -> bool:
    r, c = cell
    near = state[max(r - 1, 0) : r + 2, max(c - 1, 0) : c + 2]
    return bool(np.isin(near, [int(k) for k in kinds]).any())


def test_line_starts_at_an_anchor_and_ties_into_one():
    """Rock (non-fuel) north of the box, burned ground in its south-west corner: the line starts next to the rock,
    runs down the isochrone, bends along the black and ends touching it; every step is 4-connected (no gap)."""
    state, arrival = _front()
    state[:6, :] = int(CellState.NONFUEL)  # anchor at the north end
    state[18:, :8] = int(CellState.BURNED)  # the black at the south end
    arrival[18:, :8] = np.inf
    box = (6, 18, 0, 24)
    path = plan_anchored_line(
        state, arrival, box, (12, 23), lambda c: 0.0, lambda c: 30.0, CFG
    )  # 1 min per cell
    assert _touches(path[0], state, [CellState.NONFUEL]), path[0]
    assert _touches(path[-1], state, [CellState.BURNED]), path[-1]
    steps = [abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(path, path[1:], strict=False)]
    assert all(step == 1 for step in steps), path


def test_picks_the_nearest_isochrone_the_crew_can_finish_with_the_margin():
    """12 cells at 10 min each (= 120 min) + 20 min margin: the line must lie where the fire arrives at ≥ 140 min."""
    state, arrival = _front()
    box = (0, 12, 0, 24)
    path = plan_anchored_line(
        state, arrival, box, (6, 23), lambda c: 0.0, lambda c: 3.0, CFG
    )  # 30 m / 3 = 10 min
    cols = {c for _, c in path}
    assert cols == {14}, (
        cols
    )  # arrival 140 min: the first column that leaves the margin for every cell in turn


def test_impossible_line_takes_the_isochrone_with_most_cells_in_time():
    """Cutting is so slow that no full line fits: take the T where the most cells are finished before the fire."""
    state, arrival = _front()
    path = plan_anchored_line(
        state, arrival, BOX, (12, 23), lambda c: 0.0, lambda c: 0.3, CFG
    )  # 100 min a cell
    assert path
    assert max(arrival[c] for c in path) <= 300


def test_straight_connector_is_4_connected():
    cells = straight_cells((0, 0), (3, 5))
    steps = [(a[0] - b[0], a[1] - b[1]) for a, b in zip([(0, 0)] + cells, cells + [(3, 5)], strict=True)]
    assert all(abs(dr) + abs(dc) == 1 for dr, dc in steps)
