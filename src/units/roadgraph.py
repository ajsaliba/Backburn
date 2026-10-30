"""The drivable road network of one window as a graph of 30 m cells (SIM-V2 Phase 4b, D101).

From Phase 4d the engines drive only on this graph (PHASE4_GUIDE §3.3); in 4b it measures how much of a
window an engine can reach (the per-tile table in docs/audit/simv2/phase4b.md).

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
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from src.contract import CELL_SIZE_M
from src.mapprep.roads import MAJOR, MINOR, TRACK

CLASS_KEYS = {MAJOR: "major", MINOR: "minor", TRACK: "track"}
STEPS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)] + [
    (dr, dc, math.sqrt(2.0)) for dr in (-1, 1) for dc in (-1, 1)
]


class RoadGraph:
    """Quickest drives over the window's road cells (graph built once per window)."""

    def __init__(self, road_class: np.ndarray, speed_kmh: dict):
        self.rows, self.cols = road_class.shape
        self.speed = np.zeros(road_class.shape, dtype=np.float64)  # m/min, 0 = not drivable
        for code, key in CLASS_KEYS.items():
            self.speed[road_class == code] = float(speed_kmh[key]) * 1000.0 / 60.0
        self._road_rc = np.argwhere(self.speed > 0)
        self._build()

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

    @property
    def n_road_cells(self) -> int:
        return len(self._road_rc)

    def nearest_road_cell(self, r: int, c: int) -> tuple[int, int] | None:
        """The drivable cell nearest to (r, c) (straight-line), or None if the window has no road."""
        if not len(self._road_rc):
            return None
        i = int(np.argmin(np.hypot(self._road_rc[:, 0] - r, self._road_rc[:, 1] - c)))
        return int(self._road_rc[i, 0]), int(self._road_rc[i, 1])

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
