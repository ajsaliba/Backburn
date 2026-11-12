"""Ground routing for the engine crews: the truck follows passable terrain, not a straight line.

A fire engine cannot drive through a lake, up a cliff or down the narrow lanes of an old village
core, and it is slow in forest and maquis. This module turns the map into a grid of "how fast can a
truck cross this 30 m cell" and finds the quickest route with Dijkstra's shortest-path algorithm
(SciPy's compiled version; a pure-Python search was ~40× too slow for training).

Rules (numbers in configs/units.yaml → crew.routing, all 🔴 assumptions):
- Land cover sets a speed factor (grass 1.0 … forest 0.35); 0 means impassable (water, wetland).
- A step whose grade |Δh / distance| is above `max_grade` is impassable (too steep for a truck).
- A built-up cell surrounded by `village_core_neighbours` built-up cells is a village core: lanes
  between the houses are too narrow for the engine (it can still use the streets at the village edge).
- Burning cells are passed in as `blocked` (no driving through the flames).
- A diagonal step is only allowed if both cells beside it are passable, so the truck never squeezes
  through the corner between two blocked cells.
- Speed on a step = drive speed × land-cover factor × Tobler's slope factor of that step's grade,
  the same slope rule the crews already use (src/units/base.py).

How: every possible step between neighbouring cells becomes an edge of a graph, weighted by its
travel cost in "flat open-ground metres" = metres / (factor × Tobler); divide by the drive speed
(m/min) to get minutes. The graph is built once per map; per route we only cut (weight = ∞) the edges that
touch burning cells and run Dijkstra from the truck's cell. The viewer (web/src/lib/tracks.ts) mirrors these rules to draw the
truck between the 1-minute samples of the episode file.

Which of several equally quick routes (D87, 2026-10-24): on flat ground many routes have exactly the same cost, and
"the predecessor Dijkstra happened to record" depends on the order of its heap. So the route is read back from the goal
by a fixed rule instead: from each cell, step to the neighbour u with dist[u] + cost(u → cell) == dist[cell] (exactly),
the lowest cell index if several qualify. SciPy (default) and the optional Numba search (src/accel.py, stops at the goal)
compute the same distances, so they return the same route.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from src import accel
from src.contract import CELL_SIZE_M
from src.units import route_memo
from src.units.grid import cell_index
from src.units.route_memo import RouteMemo

# ESA WorldCover class codes → names used as keys of crew.routing.speed_factor.
WORLDCOVER_NAMES = {
    10: "tree",
    20: "shrub",
    30: "grass",
    40: "crop",
    50: "built",
    60: "bare",
    70: "snow",
    80: "water",
    90: "wetland",
    95: "wetland",  # mangroves
    100: "grass",  # moss & lichen
}
BUILT = 50

# 8-connected neighbours: (d_row, d_col, length in cells).
STEPS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)] + [
    (dr, dc, math.sqrt(2.0)) for dr in (-1, 1) for dc in (-1, 1)
]


def tobler_grade(grade: float) -> float:
    """Tobler's hiking function for a signed grade (rise/run), normalised to 1 on flat ground."""
    return math.exp(-3.5 * abs(grade + 0.05)) / math.exp(-3.5 * 0.05)


def speed_factor_grid(landcover: np.ndarray, routing_cfg: dict) -> np.ndarray:
    """Truck speed factor per cell (0 = impassable), from land cover and the village-core rule."""
    factors = routing_cfg["speed_factor"]
    grid = np.zeros(landcover.shape, dtype=np.float32)
    for code, name in WORLDCOVER_NAMES.items():
        grid[landcover == code] = factors.get(name, 0.0)
    # Village cores: count built-up neighbours (cells outside the map count as not built).
    built = np.pad(landcover == BUILT, 1)
    neighbours = sum(
        built[1 + dr : built.shape[0] - 1 + dr, 1 + dc : built.shape[1] - 1 + dc]
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
        if (dr, dc) != (0, 0)
    )
    grid[(landcover == BUILT) & (neighbours >= routing_cfg["village_core_neighbours"])] = 0.0
    return grid


class GroundRouter:
    """Quickest truck routes over one map window (graph built once per episode)."""

    def __init__(self, elevation: np.ndarray, landcover: np.ndarray, routing_cfg: dict):
        self.h = np.asarray(elevation, dtype=np.float64)
        self.factor = speed_factor_grid(landcover, routing_cfg)
        self.max_grade = float(routing_cfg["max_grade"])
        self.rows, self.cols = self.factor.shape
        self._passable = np.nonzero(
            self.factor > 0
        )  # parking cells for nearest_passable (the map never changes)
        self._build_edges()
        self.memo = RouteMemo()  # D158: exact answers of earlier searches on this (fixed) graph

    def _build_edges(self) -> None:
        """All drivable steps: source/target cell index, the two side cells, and the cost in metres."""
        rows, cols = np.mgrid[0 : self.rows, 0 : self.cols]
        src, dst, side_a, side_b, cost = [], [], [], [], []
        for dr, dc, steps in STEPS:
            r2, c2 = rows + dr, cols + dc
            inside = (r2 >= 0) & (r2 < self.rows) & (c2 >= 0) & (c2 < self.cols)
            r1, c1, r2, c2 = rows[inside], cols[inside], r2[inside], c2[inside]
            length = steps * CELL_SIZE_M
            grade = (self.h[r2, c2] - self.h[r1, c1]) / length
            # The start cell may be impassable (e.g. the truck escaped into it): then use the target's factor.
            f1, f2 = self.factor[r1, c1], self.factor[r2, c2]
            f = np.where(f1 > 0, 0.5 * (f1 + f2), f2)
            ok = (f2 > 0) & (np.abs(grade) <= self.max_grade)
            # Diagonal: both cells beside the step must be passable (no squeezing past a corner).
            sa, sb = r1 * self.cols + c2, r2 * self.cols + c1
            if dr and dc:
                ok &= (self.factor.ravel()[sa] > 0) & (self.factor.ravel()[sb] > 0)
            tobler = np.exp(-3.5 * np.abs(grade + 0.05)) / math.exp(-3.5 * 0.05)
            src.append((r1 * self.cols + c1)[ok])
            dst.append((r2 * self.cols + c2)[ok])
            side_a.append(sa[ok])
            side_b.append(sb[ok])
            cost.append(length / (f[ok] * tobler[ok]))
        self.e_src, self.e_dst = np.concatenate(src), np.concatenate(dst)
        self.e_side_a, self.e_side_b = np.concatenate(side_a), np.concatenate(side_b)
        self.e_cost = np.concatenate(cost)
        # Build the sparse graph ONCE in CSR order (rebuilding it per route was ~15 % of an env step).
        # `self._csr_edge[i]` = which edge sits at CSR slot i, so per route we only copy the weights and
        # set the blocked edges to infinity (Dijkstra never relaxes an infinite edge = edge removed).
        n = self.rows * self.cols
        order = csr_matrix(
            (np.arange(1, self.e_cost.size + 1, dtype=np.float64), (self.e_src, self.e_dst)), shape=(n, n)
        )
        self._csr_edge = order.data.astype(np.int64) - 1
        self._csr_indices, self._csr_indptr = order.indices, order.indptr
        # The same edges in CSR order (for the Numba search) and grouped by TARGET cell (for reading a route back).
        self._csr_cost = self.e_cost[self._csr_edge]
        self._csr_a, self._csr_b = self.e_side_a[self._csr_edge], self.e_side_b[self._csr_edge]
        by_dst = np.argsort(self.e_dst, kind="stable")
        self._in_ptr = np.concatenate([[0], np.cumsum(np.bincount(self.e_dst, minlength=n))]).astype(np.int64)
        self._in_src, self._in_cost = self.e_src[by_dst], self.e_cost[by_dst]
        self._in_a, self._in_b = self.e_side_a[by_dst], self.e_side_b[by_dst]

    # ------------------------------------------------------------ cells
    def cell_of(self, x: float, y: float) -> tuple[int, int]:
        return cell_index(y, self.rows), cell_index(x, self.cols)  # D158: no np.clip on single numbers

    @staticmethod
    def center(row: int, col: int) -> tuple[float, float]:
        return (col + 0.5) * CELL_SIZE_M, (row + 0.5) * CELL_SIZE_M

    def step_speed(self, a: tuple[int, int], b: tuple[int, int], length_m: float) -> float:
        """Speed factor (× drive speed) for driving from cell a to cell b; 0 = cannot drive it."""
        if self.factor[b] <= 0:
            return 0.0
        grade = (self.h[b] - self.h[a]) / length_m
        if abs(grade) > self.max_grade:
            return 0.0
        f = 0.5 * (self.factor[a] + self.factor[b]) if self.factor[a] > 0 else self.factor[b]
        return float(f * tobler_grade(grade))

    def nearest_passable(self, x: float, y: float) -> tuple[float, float]:
        """Centre of the passable cell closest to (x, y) — where a truck can actually park."""
        r, c = self.cell_of(x, y)
        if self.factor[r, c] > 0:
            return float(x), float(y)
        rows, cols = self._passable
        if rows.size == 0:
            return float(x), float(y)
        i = int(np.argmin((rows - r) ** 2 + (cols - c) ** 2))
        return self.center(int(rows[i]), int(cols[i]))

    # ------------------------------------------------------------ routing
    def route(
        self, start: tuple[float, float], goal: tuple[float, float], blocked: np.ndarray | None = None
    ) -> tuple[list[tuple[float, float]], bool]:
        """Quickest route from `start` to `goal` (metres). Returns (waypoints, reaches_goal).

        Waypoints are cell centres after the start cell; if the goal cell is reachable the last
        waypoint is the exact goal point. If it is not (cut off by cliffs, water or fire), the route
        ends at the reachable cell closest to the goal and `reaches_goal` is False.
        """
        sr, sc = self.cell_of(*start)
        gr, gc = self.cell_of(*goal)
        s, g = sr * self.cols + sc, gr * self.cols + gc
        if s == g:
            return [goal], True
        # D158: the same question (start cell, exact goal point, closed cells) is answered from the memo.
        use_memo = route_memo.enabled()
        key = route_memo.mask_key(blocked) if use_memo else b""
        answer_key = (float(goal[0]), float(goal[1]))
        if use_memo:
            found = self.memo.answer(key, s, answer_key)
            if found is not None:
                return list(found[0]), found[1]
        n = self.rows * self.cols
        b = np.zeros(n, dtype=bool) if blocked is None else np.ascontiguousarray(blocked, dtype=bool).ravel()
        dist = self.memo.complete_distances(key, s) if use_memo else None
        if dist is None:
            dist, complete = self._distances(b, s, g)
            if use_memo and complete:
                self.memo.store_complete(key, s, dist)
        end = g
        if not np.isfinite(dist[g]):
            # Unreachable: stop at the reachable cell closest (straight line) to the goal.
            reach = np.flatnonzero(np.isfinite(dist))
            d2 = (reach // self.cols - gr) ** 2 + (reach % self.cols - gc) ** 2
            end = int(reach[np.argmin(d2)])
        cells = self._path_back(dist, b, s, end)
        waypoints = [self.center(i // self.cols, i % self.cols) for i in cells]
        reached = bool(cells) and cells[-1] == g
        if reached:
            waypoints[-1] = goal
        if use_memo:
            self.memo.store_answer(key, s, answer_key, (tuple(waypoints), reached))
        return waypoints, reached

    def _distances(self, b: np.ndarray, s: int, g: int) -> tuple[np.ndarray, bool]:
        """Dijkstra distances from cell s with the closed cells `b`; and whether they are exact EVERYWHERE.

        The Numba search stops once the goal is settled (exact only up to the goal), unless the goal is unreachable:
        then it has explored every reachable cell. SciPy always explores every reachable cell."""
        if accel.enabled():
            dist = accel.route_distances(self._csr_indptr, self._csr_indices, self._csr_cost, self._csr_a,
                                         self._csr_b, b, s, g)  # fmt: skip
            return dist, not np.isfinite(dist[g])
        n = self.rows * self.cols
        weights = self._csr_cost.copy()
        if b.any():
            cut = b[self._csr_indices] | b[self._csr_a] | b[self._csr_b]
            weights[cut] = np.inf
        graph = csr_matrix((weights, self._csr_indices, self._csr_indptr), shape=(n, n))
        return dijkstra(graph, indices=s), True

    def _path_back(self, dist: np.ndarray, b: np.ndarray, s: int, end: int) -> list[int]:
        """Cells of the route from s (exclusive) to `end`, read back by the canonical rule (module docstring, D87).

        From each cell v, step to the lowest-index neighbour u whose edge u → v is not cut and satisfies
        dist[u] + cost == dist[v] exactly. Every step lowers dist, so it always ends at s.
        """
        if accel.enabled():
            return [int(c) for c in accel.route_path(self._in_ptr, self._in_src, self._in_cost, self._in_a,
                                                     self._in_b, b, dist, s, end)]  # fmt: skip
        cells, v = [], end
        while v != s:
            cells.append(v)
            lo, hi = self._in_ptr[v], self._in_ptr[v + 1]
            u = self._in_src[lo:hi]
            ok = ~(b[self._in_a[lo:hi]] | b[self._in_b[lo:hi]]) & (dist[u] + self._in_cost[lo:hi] == dist[v])
            v = int(u[ok].min())
        cells.reverse()
        return cells
