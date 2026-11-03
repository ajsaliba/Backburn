"""The drivable road network of one window as a graph of 30 m cells (SIM-V2 Phase 4b, D101).

From Phase 4d the engines drive only on this graph (PHASE4_GUIDE §3.3, `src/units/roaddrive.py`); in 4b it measures
how much of a window an engine can reach (the per-tile table in docs/audit/simv2/phase4b.md).

- Nodes: cells whose OSM road class (`TileMap.road_class`, src/mapprep/roads.py) is drivable: major,
  minor or track. Footpaths are walk-only.
- Edges: steps to the 8 neighbours that are also road cells (a rasterised diagonal road is a chain of
  diagonal steps, so no corner rule here, unlike src/units/pathing.py).
- Cost in minutes: half the step at each cell's class speed (`configs/units.yaml` roads.speed_kmh, 🔴).
  No slope factor: roads are engineered grades and the class speeds are already low.
- Burning cells can be passed as `blocked` (edges into them cut), the re-route rule of 4d.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import ndimage
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

from src.contract import CELL_SIZE_M
from src.mapprep.roads import MAJOR, MINOR, TRACK

CLASS_KEYS = {MAJOR: "major", MINOR: "minor", TRACK: "track"}
STEPS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)] + [
    (dr, dc, math.sqrt(2.0)) for dr in (-1, 1) for dc in (-1, 1)
]


class RoadGraph:
    """Quickest drives over the window's road cells (graph built once per window)."""

    def __init__(self, road_class: np.ndarray, speed_kmh: dict, bridge_gap_cells: int = 0):
        self.rows, self.cols = road_class.shape
        self.speed = np.zeros(road_class.shape, dtype=np.float64)  # m/min, 0 = not drivable
        for code, key in CLASS_KEYS.items():
            self.speed[road_class == code] = float(speed_kmh[key]) * 1000.0 / 60.0
        self._road_rc = np.argwhere(self.speed > 0)
        self._nearest: dict = {}  # nearest-road-cell lookup tables (see nearest_road_cell)
        self._build()
        self._bridge_gaps(bridge_gap_cells)
        # Connected pieces of the network (label per cell, −1 off-road): a park cell must be in the truck's piece.
        _, labels = connected_components(self.graph, directed=False)
        self.component = np.where(self.speed > 0, labels.reshape(self.rows, self.cols), -1)
        sizes = np.bincount(self.component[self.component >= 0])
        self.main_component = int(np.argmax(sizes)) if sizes.size else -1
        border = np.zeros(self.speed.shape, dtype=bool)
        border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
        self._edge_rc = np.argwhere(border & (self.speed > 0))  # where a road enters the window

    def _build(self) -> None:
        rows, cols = np.mgrid[0 : self.rows, 0 : self.cols]
        src, dst, cost = [], [], []
        for dr, dc, steps in STEPS:
            r2, c2 = rows + dr, cols + dc
            inside = (r2 >= 0) & (r2 < self.rows) & (c2 >= 0) & (c2 < self.cols)
            r1, c1, r2, c2 = rows[inside], cols[inside], r2[inside], c2[inside]
            s1, s2 = self.speed[r1, c1], self.speed[r2, c2]
            ok = (s1 > 0) & (s2 > 0)
            half = steps * CELL_SIZE_M / 2.0
            src.append((r1 * self.cols + c1)[ok])
            dst.append((r2 * self.cols + c2)[ok])
            cost.append(half / s1[ok] + half / s2[ok])
        n = self.rows * self.cols
        self.e_src, self.e_dst, self.e_cost = np.concatenate(src), np.concatenate(dst), np.concatenate(cost)
        self.graph = csr_matrix((self.e_cost, (self.e_src, self.e_dst)), shape=(n, n))

    def _bridge_gaps(self, max_gap: int) -> None:
        """Join road cells of different pieces of the network that are at most `max_gap` empty cells apart.

        Why: rasterising OSM lines onto 30 m cells leaves short breaks where two roads meet or a line bends
        (seen 2026-11-03 on chouf_01: 13 pieces, the two largest 3,716 and 2,539 cells), so a truck could not cross
        a junction it can drive in reality. Gaps up to `roads.bridge_gap_cells` count as road (🔴); larger gaps stay
        gaps (roads that only meet outside the window are not modelled).
        """
        _, labels = connected_components(self.graph, directed=False)
        labels = labels.reshape(self.rows, self.cols)
        road = self.speed > 0
        src, dst, cost = [self.e_src], [self.e_dst], [self.e_cost]
        k = max_gap + 1
        for dr in range(-k, k + 1):
            for dc in range(-k, k + 1):
                if max(abs(dr), abs(dc)) < 2:
                    continue  # direct neighbours are ordinary edges
                r1 = slice(max(0, -dr), self.rows - max(0, dr))
                c1 = slice(max(0, -dc), self.cols - max(0, dc))
                r2 = slice(r1.start + dr, r1.stop + dr)
                c2 = slice(c1.start + dc, c1.stop + dc)
                ok = road[r1, c1] & road[r2, c2] & (labels[r1, c1] != labels[r2, c2])
                rows, cols = np.nonzero(ok)
                if rows.size == 0:
                    continue
                a = (rows + r1.start) * self.cols + cols + c1.start
                b = (rows + r2.start) * self.cols + cols + c2.start
                length = float(np.hypot(dr, dc)) * CELL_SIZE_M
                sa, sb = self.speed.ravel()[a], self.speed.ravel()[b]
                src.append(a)
                dst.append(b)
                cost.append(length / 2.0 / sa + length / 2.0 / sb)
        self.e_src, self.e_dst, self.e_cost = np.concatenate(src), np.concatenate(dst), np.concatenate(cost)
        n = self.rows * self.cols
        self.graph = csr_matrix((self.e_cost, (self.e_src, self.e_dst)), shape=(n, n))

    @property
    def n_road_cells(self) -> int:
        return len(self._road_rc)

    def nearest_road_cell(self, r: int, c: int, main_only: bool = False) -> tuple[int, int] | None:
        """The drivable cell nearest to (r, c) (straight-line), or None if the window has no road.
        `main_only`: only cells of the largest piece of the network (where the station and staging go).
        A lookup table per kind (one Euclidean distance transform, built on first use) makes each call O(1): the env
        snaps ~1,000 water points per reset."""
        key = "main" if main_only else "all"
        if key not in self._nearest:
            mask = self.component == self.main_component if main_only else self.speed > 0
            if not mask.any():
                self._nearest[key] = None
            else:
                _, idx = ndimage.distance_transform_edt(~mask, return_indices=True)
                self._nearest[key] = idx
        idx = self._nearest[key]
        if idx is None:
            return None
        r = int(np.clip(r, 0, self.rows - 1))
        c = int(np.clip(c, 0, self.cols - 1))
        return int(idx[0, r, c]), int(idx[1, r, c])

    def minutes_from(self, sources: list[tuple[int, int]], blocked: np.ndarray | None = None) -> np.ndarray:
        """Drive minutes from the nearest of `sources` (road cells) to every cell; inf = not reachable by road."""
        graph = self.graph
        if blocked is not None and blocked.any():
            weights = self.e_cost.copy()
            weights[blocked.ravel()[self.e_dst]] = np.inf
            keep = np.isfinite(weights)
            n = self.rows * self.cols
            graph = csr_matrix((weights[keep], (self.e_src[keep], self.e_dst[keep])), shape=(n, n))
        idx = [r * self.cols + c for r, c in sources if self.speed[r, c] > 0]
        if not idx:
            return np.full((self.rows, self.cols), np.inf)
        dist = dijkstra(graph, directed=True, indices=idx, min_only=True)
        return dist.reshape(self.rows, self.cols)

    def _blocked_graph(self, blocked: np.ndarray | None) -> csr_matrix:
        """The graph with every edge INTO a blocked (burning) cell cut."""
        if blocked is None or not blocked.any():
            return self.graph
        keep = ~blocked.ravel()[self.e_dst]
        n = self.rows * self.cols
        return csr_matrix((self.e_cost[keep], (self.e_src[keep], self.e_dst[keep])), shape=(n, n))

    def route(
        self, start: tuple[int, int], goal: tuple[int, int], blocked: np.ndarray | None = None
    ) -> tuple[list[tuple[int, int]], tuple[int, int]]:
        """Quickest road route from road cell `start` to `goal`. Returns (cells after the start, park cell).

        The park cell is `goal` if it is a road cell the truck can reach; otherwise the reachable road cell nearest
        (straight line) to it, so the truck stops as close as the network allows (D100: park at the nearest
        reachable road cell). Burning cells (`blocked`) cannot be entered: the re-route rule of 4d.
        """
        s = start[0] * self.cols + start[1]
        dist, pred = dijkstra(
            self._blocked_graph(blocked), directed=True, indices=s, return_predecessors=True
        )
        reach = np.flatnonzero(np.isfinite(dist))
        g = goal[0] * self.cols + goal[1]
        if not np.isfinite(dist[g]):
            d2 = (reach // self.cols - goal[0]) ** 2 + (reach % self.cols - goal[1]) ** 2
            g = int(reach[np.argmin(d2)])
        cells, v = [], g
        while v != s:
            cells.append((v // self.cols, v % self.cols))
            v = int(pred[v])
        cells.reverse()
        return cells, (g // self.cols, g % self.cols)

    def step_minutes(self, a: tuple[int, int], b: tuple[int, int]) -> float:
        """Minutes to drive from road cell a to its neighbour b: half the step at each cell's speed."""
        length = float(np.hypot(b[0] - a[0], b[1] - a[1])) * CELL_SIZE_M
        if length == 0.0:
            return 0.0
        speed_a = self.speed[a] if self.speed[a] > 0 else self.speed[b]
        return length / 2.0 / speed_a + length / 2.0 / self.speed[b]

    def nearest_edge_cell(self, x: float, y: float) -> tuple[int, int] | None:
        """The road cell on the window border nearest to (x, y) (metres), where an off-map trip enters or leaves.
        A window whose roads never reach the border uses its nearest road cell (the truck comes in on an unmapped
        lane, 🔴); None only if the window has no road at all."""
        cells = self._edge_rc if len(self._edge_rc) else self._road_rc
        main = cells[self.component[cells[:, 0], cells[:, 1]] == self.main_component] if len(cells) else cells
        cells = main if len(main) else cells  # enter on the main network when it reaches the border
        if not len(cells):
            return None
        r, c = y / CELL_SIZE_M - 0.5, x / CELL_SIZE_M - 0.5
        i = int(np.argmin(np.hypot(cells[:, 0] - r, cells[:, 1] - c)))
        return int(cells[i, 0]), int(cells[i, 1])
