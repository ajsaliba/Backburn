"""Trucks drive ON the real road line (D123): anchors inside their cell on the polyline, bends followed, paths on it."""

import numpy as np

from src.contract import CELL_SIZE_M
from src.mapprep.roads import MINOR
from src.policies import get_policy
from src.units.roadgraph import RoadGraph

SPEED = {"major": 40, "minor": 25, "track": 15}


def _bent_road() -> tuple[RoadGraph, list[dict]]:
    """A 10 × 10 window with one road: east along y = 40 m, a bend at x = 150 m, then south-east."""
    pts = [5.0, 40.0, 150.0, 40.0, 250.0, 140.0]
    cls = np.zeros((10, 10), dtype=np.uint8)
    p = np.asarray(pts).reshape(-1, 2)
    for a, b in zip(p[:-1], p[1:], strict=True):
        for t in np.linspace(0, 1, 200):
            x, y = a + t * (b - a)
            cls[int(y // CELL_SIZE_M), int(x // CELL_SIZE_M)] = MINOR
    graph = RoadGraph(cls, SPEED)
    pieces = [{"c": MINOR, "p": pts}]
    graph.set_geometry(pieces)
    return graph, pieces


def _on_line(x: float, y: float, pts: list[float]) -> float:
    p = np.asarray(pts).reshape(-1, 2)
    best = np.inf
    for a, b in zip(p[:-1], p[1:], strict=True):
        d = b - a
        u = np.clip(((np.array([x, y]) - a) @ d) / (d @ d), 0, 1)
        best = min(best, float(np.hypot(*(a + u * d - (x, y)))))
    return best


def test_anchors_lie_on_the_line_inside_their_cell():
    graph, pieces = _bent_road()
    for r, c in np.argwhere(graph.speed > 0):
        x, y = graph.anchor((int(r), int(c)))
        assert int(y // CELL_SIZE_M) == r and int(x // CELL_SIZE_M) == c
        assert _on_line(x, y, pieces[0]["p"]) < 1e-6


def test_a_step_across_the_bend_goes_through_the_bend_vertex():
    graph, _ = _bent_road()
    a, b = (1, 4), (1, 5)  # the bend at (150, 40) lies on the border of these two cells
    route, _ = graph.route(a, (4, 8))
    pts = [graph.anchor(a)]
    cell = a
    for nxt in route:
        pts += graph.between(cell, nxt)
        cell = nxt
    assert any(abs(x - 150.0) < 1e-6 and abs(y - 40.0) < 1e-6 for x, y in pts)
    assert graph.between(a, b)[-1] == graph.anchor(b)


EDGE_M = 1.5  # 5 % of a cell: rounding of polyline points that lie on a cell boundary


def test_trucks_stay_on_the_road_line_in_a_real_episode():
    """Every recorded engine point on the map is on the drivable road line, except the cells the 4d rule joins across
    small gaps (no line there: the cell centre). Measured on a real tile with the random policy (all modes)."""
    from src.env.wildfire_env import WildfireEnv

    env = WildfireEnv(record=True, policy_name="random")
    obs, _ = env.reset(seed=13, options={"tile_id": "bank_28"})
    rng = np.random.default_rng(13)
    for _ in range(30):
        obs, _, term, trunc, _ = env.step(get_policy("random")(obs, env.action_masks(), env.fleet, rng))
        if term or trunc:
            break
    segs = []
    for road in env.road_pieces:
        if road["c"] in (1, 2, 3):
            p = np.asarray(road["p"], float).reshape(-1, 2)
            segs.append(np.stack([p[:-1], p[1:]], 1))
    s = np.concatenate(segs)
    a, d = s[:, 0], s[:, 1] - s[:, 0]
    length2 = np.where((d**2).sum(1) > 0, (d**2).sum(1), 1)
    dist, off_network = [], 0
    for frame in env.recorder.frames:
        for unit in frame["units"]:
            if unit["type"] != "engine":
                continue
            for x, y in unit["path"]:
                if not (0 <= x < env.size_m and 0 <= y < env.size_m):
                    continue
                # On a cell boundary where two diagonal road cells touch (corner), the point belongs to either side:
                # a road cell within EDGE_M of the point counts (G4, D151: found when the fires of this seed changed).
                rows = {int((y + e) // CELL_SIZE_M) for e in (-EDGE_M, EDGE_M)}
                cols = {int((x + e) // CELL_SIZE_M) for e in (-EDGE_M, EDGE_M)}
                n = env.n_cells
                off_network += not any(
                    env.roads.speed[r, c] > 0 for r in rows for c in cols if 0 <= r < n and 0 <= c < n
                )
                u = np.clip(((np.array([x, y]) - a) * d).sum(1) / length2, 0, 1)
                dist.append(float(np.hypot(*(a + u[:, None] * d - (x, y)).T).min()))
    dist = np.array(dist)
    assert dist.size > 100 and off_network == 0
    assert np.median(dist) < 0.1 and (dist > 1.0).mean() < 0.02
