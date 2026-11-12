"""WAYFINDER route memo (D158) and the RELAY worker (D159): faster, never different.

The memo answers a repeated route question from memory and reuses complete distance maps for other goals from the same
start. Here every answer with the memo ON must equal a fresh search with the memo OFF, on terrain with exact ties,
water, a village core, fire masks that make goals unreachable, and repeated questions. Whole episodes with the memo on
and off are compared in tests/test_env.py-style by scripts (docs/system/components/wayfinder/TECHNICAL.md).
"""

from __future__ import annotations

import numpy as np
import pytest

from src.config import load_config
from src.units import route_memo
from src.units.grid import cell_index
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph
from src.units.route_memo import MAX_MASKS, RouteMemo, mask_key


def rough_map(size: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Hilly terrain with a flat plateau (exact ties between routes), a lake and a village."""
    rng = np.random.default_rng(seed)
    rows, cols = np.mgrid[0:size, 0:size]
    elev = 300 + 40 * np.sin(rows / 9.0) * np.cos(cols / 13.0) + rng.normal(0, 2, (size, size))
    elev[: size // 3, : size // 3] = 350.0
    lc = rng.choice([10, 20, 30, 40], size=(size, size), p=[0.3, 0.3, 0.3, 0.1])
    lc[size // 2 : size // 2 + 4, 10:50] = 80
    lc[60:70, 60:70] = 50
    return elev, lc


def fire_masks(size: int, rng: np.random.Generator) -> list[np.ndarray | None]:
    """No fire, a small fire, and a ring of fire that walls some goals off (unreachable → full search)."""
    small = np.zeros((size, size), dtype=bool)
    small[40:46, 40:46] = True
    ring = np.zeros((size, size), dtype=bool)
    ring[20:50, 20] = ring[20:50, 50] = ring[20, 20:51] = ring[50, 20:51] = True
    noisy = rng.random((size, size)) < 0.04
    return [None, small, ring, ring | noisy]


def questions(
    size: int, rng: np.random.Generator, n: int
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Random (start, goal) points in metres, each asked twice, plus extra goals from the same starts."""
    side = size * 30.0
    pts = [(tuple(rng.uniform(0, side, 2)), tuple(rng.uniform(0, side, 2))) for _ in range(n)]
    inside = (35 * 30.0, 35 * 30.0)  # inside the ring: unreachable from outside
    pts += [(s, inside) for s, _ in pts[:5]]
    pts += [(pts[0][0], g) for _, g in pts[1:8]]  # same start, other goals: reuses a complete distance map
    return pts + pts  # every question again: answered from the memo


@pytest.fixture(scope="module")
def routing_cfg() -> dict:
    return load_config()["units"]["crew"]["routing"]


def test_ground_routes_identical_with_and_without_memo(monkeypatch, routing_cfg):
    rng = np.random.default_rng(5)
    elev, lc = rough_map(96, 3)
    asks = questions(96, rng, 25)
    for blocked in fire_masks(96, rng):
        monkeypatch.setenv("WILDFIRE_ROUTE_CACHE", "0")
        fresh = GroundRouter(elev, lc, routing_cfg)
        ref = [fresh.route(s, g, blocked) for s, g in asks]
        monkeypatch.setenv("WILDFIRE_ROUTE_CACHE", "1")
        cached = GroundRouter(elev, lc, routing_cfg)
        got = [cached.route(s, g, blocked) for s, g in asks]
        assert got == ref
        assert cached.memo.hits >= len(asks) // 2  # the repeated half came from the memo


def test_memo_answers_are_copies(routing_cfg):
    """A caller that edits the returned waypoint list must not change what the memo returns next time."""
    elev, lc = rough_map(64, 1)
    router = GroundRouter(elev, lc, routing_cfg)
    first, _ = router.route((100.0, 100.0), (1500.0, 1200.0))
    first.clear()
    again, _ = router.route((100.0, 100.0), (1500.0, 1200.0))
    assert again and router.memo.hits == 1


def test_road_routes_identical_with_and_without_memo(monkeypatch):
    size = 80
    road = np.zeros((size, size), dtype=np.int64)
    road[40, :] = 1  # a main road across
    road[:, 20] = 2  # a minor road down
    road[10:70, 60] = 3  # a track, joined to the main road
    speeds = load_config()["units"]["roads"]["speed_kmh"]
    burning = np.zeros((size, size), dtype=bool)
    burning[38:43, 30:34] = True  # fire cuts the main road
    cells = [tuple(int(v) for v in rc) for rc in np.argwhere(road > 0)[::17]]
    asks = [(a, b) for a in cells[:6] for b in cells] + [(cells[0], (5, 5))]  # (5, 5): not a road cell
    asks += asks
    results = {}
    for flag in ("0", "1"):
        monkeypatch.setenv("WILDFIRE_ROUTE_CACHE", flag)
        graph = RoadGraph(road, speeds)
        results[flag] = [graph.route(a, b, blocked) for blocked in (None, burning) for a, b in asks]
    assert results["0"] == results["1"]


def test_memo_keeps_only_recent_masks():
    memo = RouteMemo()
    for k in range(MAX_MASKS + 5):
        mask = np.zeros(16, dtype=bool)
        mask[k] = True
        memo.store_answer(mask_key(mask), 0, 1, ("route", True))
    assert len(memo._masks) == MAX_MASKS


def test_mask_key_is_exact():
    a = np.zeros((8, 8), dtype=bool)
    b = a.copy()
    b[3, 4] = True
    assert mask_key(None) == mask_key(a) == b""
    assert mask_key(b) != mask_key(b.T)
    assert route_memo.enabled() in (True, False)


def test_cell_index_matches_numpy_clip():
    rng = np.random.default_rng(0)
    values = np.concatenate([rng.uniform(-500, 6500, 2000), [0.0, 29.999, 30.0, 5759.9, 5760.0, -0.1]])
    for v in values:
        assert cell_index(float(v), 192) == int(np.clip(v // 30.0, 0, 191))


def test_relay_worker_sends_compact_observations():
    from src.agents.relay import worker_factory

    env = worker_factory(0)()
    obs, _ = env.reset(seed=3)
    assert obs["grid_bin"].dtype == np.uint8 and obs["grid_frac"].dtype == np.float16
    mask = env.action_masks()
    obs, _, _, _, info = env.step(env.action_space.sample(mask=None))
    assert "masked_actions" in info and mask.dtype == bool
