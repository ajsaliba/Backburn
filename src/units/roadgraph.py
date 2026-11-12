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
- The real road line (D123, 2026-11-03): the graph decides WHICH cells a truck drives through; `set_geometry` lays each
  road cell onto the OpenStreetMap polyline that crosses it. Its **anchor** is the point of that line nearest the
  cell centre, inside the cell (on the cell's own road class when several roads cross it). `between(a, b)` is the line
  from one anchor to the next: the polyline's own vertices when both anchors lie on the same road piece, a straight
  step at a junction. So a truck drives on the road the viewer draws, bend by bend, instead of from cell centre to
  cell centre (a staircase across the grid). Cells without a line (gaps joined by `bridge_gap_cells`) keep their centre.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

from src.contract import CELL_SIZE_M
from src.mapprep.roads import MAJOR, MINOR, TRACK
from src.units import route_memo
from src.units.route_memo import RouteMemo

CLASS_KEYS = {MAJOR: "major", MINOR: "minor", TRACK: "track"}
STEPS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)] + [
    (dr, dc, math.sqrt(2.0)) for dr in (-1, 1) for dc in (-1, 1)
]


class RoadGraph:
    """Quickest drives over the window's road cells (graph built once per window)."""

    def __init__(self, road_class: np.ndarray, speed_kmh: dict, bridge_gap_cells: int = 0):
        self.rows, self.cols = road_class.shape
        self.road_class = road_class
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
        # Anchors (D123): the cell centres until set_geometry puts them on the real line.
        rows, cols = np.mgrid[0 : self.rows, 0 : self.cols]
        self.anchor_xy = np.stack([(cols + 0.5) * CELL_SIZE_M, (rows + 0.5) * CELL_SIZE_M], axis=-1)
        self.anchor_piece = np.full(
            road_class.shape, -1, dtype=np.int64
        )  # road piece of the anchor (−1: none)
        self.anchor_s = np.zeros(road_class.shape)  # metres along that piece
        self.lines: list[np.ndarray] = []  # drivable road pieces of the window, (n, 2) points each
        self.line_cum: list[np.ndarray] = []  # arc length at each point of a piece
        self._vertex_at: dict[
            tuple[int, int], list[tuple[int, int]]
        ] = {}  # point (0.1 m) → (piece, index): junctions
        self.memo = RouteMemo()  # D158: exact answers of earlier route searches on this (fixed) graph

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

    # ------------------------------------------------------------ the real road line (D123)
    def set_geometry(self, pieces: list[dict], margin_m: float = 0.01) -> None:
        """Put every road cell's anchor on the real road line (module docstring).

        `pieces`: the window's road polylines in window metres (`src/mapprep/roads.window_roads`, the same lines the
        viewer draws). Each segment is sampled every quarter cell (like the rasterisation) to find the cells it
        crosses; for every (segment, cell) pair the segment is clipped to the cell (shrunk by `margin_m`, so the anchor
        is strictly inside it) and the clipped point nearest the cell centre is a candidate. A cell takes the candidate
        on its own road class (the best class crossing it) nearest to its centre. All in NumPy (it runs every reset)."""
        a_list, b_list, cls, piece, start = [], [], [], [], []
        for road in pieces:
            if road["c"] not in CLASS_KEYS:
                continue  # footpaths: walk-only
            pts = np.asarray(road["p"], dtype=float).reshape(-1, 2)
            if len(pts) < 2:
                continue
            cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
            k = len(self.lines)
            self.lines.append(pts)
            self.line_cum.append(cum)
            for i, (x, y) in enumerate(pts):  # OSM ways meet at a shared vertex: that is the junction
                self._vertex_at.setdefault((round(x * 10), round(y * 10)), []).append((k, i))
            a_list.append(pts[:-1])
            b_list.append(pts[1:])
            cls.append(np.full(len(pts) - 1, road["c"]))
            piece.append(np.full(len(pts) - 1, k))
            start.append(cum[:-1])
        if not a_list:
            return
        a, b = np.concatenate(a_list), np.concatenate(b_list)
        cls, piece, start = np.concatenate(cls), np.concatenate(piece), np.concatenate(start)
        length = np.hypot(*(b - a).T)
        # 1) the cells each segment crosses: (segment, cell) pairs
        n = (length // (CELL_SIZE_M / 4)).astype(np.int64) + 2
        seg = np.repeat(np.arange(len(a)), n)
        first = np.repeat(np.cumsum(n) - n, n)
        t = ((np.arange(seg.size) - first) / (n[seg] - 1))[:, None]
        xy = a[seg] + t * (b[seg] - a[seg])
        r, c = (xy[:, 1] // CELL_SIZE_M).astype(np.int64), (xy[:, 0] // CELL_SIZE_M).astype(np.int64)
        inside = (r >= 0) & (r < self.rows) & (c >= 0) & (c < self.cols)
        seg, r, c = seg[inside], r[inside], c[inside]
        keep = self.speed[r, c] > 0
        pair = np.unique(np.stack([seg[keep], r[keep], c[keep]], axis=1), axis=0)
        seg, r, c = pair[:, 0], pair[:, 1], pair[:, 2]
        # 2) clip each segment to its cell (Liang-Barsky in the cell's own frame [m, 30 - m]²)
        p = a[seg] - np.stack([c * CELL_SIZE_M, r * CELL_SIZE_M], axis=1)
        d = b[seg] - a[seg]
        t0, t1 = np.zeros(len(seg)), np.ones(len(seg))
        ok = np.ones(len(seg), dtype=bool)
        lo, hi = margin_m, CELL_SIZE_M - margin_m
        for axis in (0, 1):
            for den, num in ((-d[:, axis], p[:, axis] - lo), (d[:, axis], hi - p[:, axis])):
                flat = den == 0
                ok &= ~(flat & (num < 0))
                with np.errstate(divide="ignore", invalid="ignore"):
                    ratio = np.where(flat, 0.0, num / np.where(flat, 1.0, den))
                t0 = np.where(den < 0, np.maximum(t0, ratio), t0)
                t1 = np.where(den > 0, np.minimum(t1, ratio), t1)
        ok &= t0 <= t1
        seg, r, c, p, d, t0, t1 = seg[ok], r[ok], c[ok], p[ok], d[ok], t0[ok], t1[ok]
        # 3) the clipped point nearest the cell centre, and how far along its piece it lies
        ca, cb = p + t0[:, None] * d, p + t1[:, None] * d
        span = cb - ca
        centre = np.full(2, CELL_SIZE_M / 2)
        den = (span**2).sum(axis=1)
        u = np.clip(((centre - ca) * span).sum(axis=1) / np.where(den > 0, den, 1.0), 0.0, 1.0)
        q = ca + u[:, None] * span
        dist = np.hypot(*(q - centre).T)
        t_seg = t0 + u * (t1 - t0)
        # the cell's own class first (the raster keeps the best class crossing a cell), then the nearest
        score = np.where(cls[seg] == self.road_class[r, c], 0.0, 1e4) + dist
        order = np.lexsort((score, r * self.cols + c))
        cell_id = (r * self.cols + c)[order]
        best = order[np.r_[True, cell_id[1:] != cell_id[:-1]]]
        br, bc = r[best], c[best]
        self.anchor_xy[br, bc] = q[best] + np.stack([bc * CELL_SIZE_M, br * CELL_SIZE_M], axis=1)
        self.anchor_piece[br, bc] = piece[seg[best]]
        self.anchor_s[br, bc] = start[seg[best]] + t_seg[best] * length[seg[best]]

    def anchor(self, cell: tuple[int, int]) -> tuple[float, float]:
        """Where a truck stands in road cell `cell`: on the real road line (D123), else the cell centre."""
        x, y = self.anchor_xy[cell]
        return float(x), float(y)

    def between(self, a: tuple[int, int], b: tuple[int, int]) -> list[tuple[float, float]]:
        """The road line from cell a's anchor to cell b's (b next on a route): the points to drive through, ending at
        b's anchor. Same road piece: its own vertices in between (the bends of the road). Two pieces meeting at a
        junction (a vertex they share, within 3 cells of both anchors): along the first piece to the junction, then
        along the second. Anything else (a cell without a line, two roads that do not meet nearby): one straight step.
        A piece that comes back on itself (anchors more than 3 cells apart along it, e.g. two legs of a hairpin in
        neighbouring cells) is a straight step too: the graph never planned the loop."""
        end = self.anchor(b)
        ka, kb = int(self.anchor_piece[a]), int(self.anchor_piece[b])
        if ka < 0 or kb < 0:
            return [end]
        sa, sb = float(self.anchor_s[a]), float(self.anchor_s[b])
        reach = 3 * CELL_SIZE_M
        if ka == kb:
            return self._along(ka, sa, sb) + [end] if abs(sb - sa) <= reach else [end]
        best = None  # (length, junction position on piece a, on piece b)
        near = np.flatnonzero(np.abs(self.line_cum[ka] - sa) <= reach)
        for i in near:
            x, y = self.lines[ka][i]
            for k2, j in self._vertex_at.get((round(x * 10), round(y * 10)), []):
                if k2 == kb and abs(self.line_cum[kb][j] - sb) <= reach:
                    total = abs(self.line_cum[ka][i] - sa) + abs(self.line_cum[kb][j] - sb)
                    if best is None or total < best[0]:
                        best = (total, float(self.line_cum[ka][i]), float(self.line_cum[kb][j]))
        if best is None:
            return [end]
        _, ja, jb = best
        junction = self.lines[ka][int(np.argmin(np.abs(self.line_cum[ka] - ja)))]
        return (
            self._along(ka, sa, ja)
            + [(float(junction[0]), float(junction[1]))]
            + self._along(kb, jb, sb)
            + [end]
        )

    def _along(self, k: int, s0: float, s1: float) -> list[tuple[float, float]]:
        """The vertices of piece k strictly between arc lengths s0 and s1, in driving order."""
        cum, pts = self.line_cum[k], self.lines[k]
        inner = np.flatnonzero((cum > min(s0, s1) + 1e-6) & (cum < max(s0, s1) - 1e-6))
        if s1 < s0:
            inner = inner[::-1]
        return [(float(pts[i, 0]), float(pts[i, 1])) for i in inner]

    def step_speed(self, a: tuple[int, int], b: tuple[int, int]) -> float:
        """Speed (m/min) for the step a → b: half the way at each cell's class speed, the same rule as the graph's
        cost (harmonic mean), applied to the real length of the road line."""
        speed_b = self.speed[b]
        speed_a = self.speed[a] if self.speed[a] > 0 else speed_b
        return 2.0 / (1.0 / speed_a + 1.0 / speed_b)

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

    def open_pieces(self, closed: np.ndarray) -> np.ndarray:
        """Which piece of the road network each cell belongs to once `closed` cells are taken out [rows, cols] (D139).
        Two cells have the same number if a road joins them without entering a closed cell. Much cheaper than a route
        search, for "is there still a way out?"."""
        flat = closed.ravel()
        keep = ~(flat[self.e_src] | flat[self.e_dst])
        n = self.rows * self.cols
        graph = coo_matrix(
            (np.ones(int(keep.sum()), dtype=bool), (self.e_src[keep], self.e_dst[keep])), shape=(n, n)
        )
        return connected_components(graph, directed=False)[1].reshape(self.rows, self.cols)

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
        g = goal[0] * self.cols + goal[1]
        # D158: SciPy explores every reachable road cell, so one search from `start` (per closed mask) answers every goal.
        use_memo = route_memo.enabled()
        key = route_memo.mask_key(blocked) if use_memo else b""
        if use_memo:
            found = self.memo.answer(key, s, g)
            if found is not None:
                return list(found[0]), found[1]
        searched = self.memo.complete_distances(key, s) if use_memo else None
        if searched is None:
            searched = dijkstra(
                self._blocked_graph(blocked), directed=True, indices=s, return_predecessors=True
            )
            if use_memo:
                self.memo.store_complete(key, s, searched)
        dist, pred = searched
        reach = np.flatnonzero(np.isfinite(dist))
        if not np.isfinite(dist[g]):
            d2 = (reach // self.cols - goal[0]) ** 2 + (reach % self.cols - goal[1]) ** 2
            g = int(reach[np.argmin(d2)])
        cells, v = [], g
        while v != s:
            cells.append((v // self.cols, v % self.cols))
            v = int(pred[v])
        cells.reverse()
        park = (g // self.cols, g % self.cols)
        if use_memo:
            self.memo.store_answer(key, s, goal[0] * self.cols + goal[1], (tuple(cells), park))
        return cells, park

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
