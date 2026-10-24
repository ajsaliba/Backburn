"""The optional Numba kernels (src/accel.py, D86) must give exactly the NumPy/SciPy results.

Whole recorded episodes are compared by scripts/check_accel.py; these are the fast versions: fire-only runs with
wind, slope, water, firebreaks and spotting, and many truck routes with fire blocking the way.
"""

from __future__ import annotations

import numpy as np
import pytest

from src import accel
from src.units.pathing import GroundRouter
from tests.fire_helpers import make_fire

pytestmark = pytest.mark.skipif(not accel.HAVE_NUMBA, reason="optional speed extra (numba) not installed")

FIRE_ARRAYS = ("state", "edge_progress", "burn_age", "lead", "wet_left", "water_applied")


def run_fire(monkeypatch, numba_on: bool, minutes: int, **kwargs) -> dict:
    """A windy fire with a wet strip and a firebreak line in its way; returns the final arrays."""
    monkeypatch.setenv("WILDFIRE_NUMBA", "1" if numba_on else "0")
    grid, _ = make_fire(size=96, seed=7, **kwargs)
    grid.ignite(np.arange(40, 56), np.full(16, 12))
    for r in range(30, 66):
        grid.apply_water(r, 40, minutes=25.0)  # delays the head, then dries out
        grid.make_firebreak(r + 5, 60)
    for _ in range(minutes):
        grid.step(1.0)
    return {a: getattr(grid, a).copy() for a in FIRE_ARRAYS}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"fuel_key": "FM4", "wind_mps": 9.0, "wind_from_deg": 250.0},  # 4 sub-steps, spotting on
        {"fuel_key": "FM1", "wind_mps": 4.0, "slope_deg": 20.0, "upslope_deg": 120.0},
        {
            "fuel_key": "FM10",  # no smoulder rule (sim-v1 / Phase 1 behaviour)
            "wind_mps": 5.0,
            "overrides": {"fire": {"spread": {"max_front_wait_min": None}}},
        },
    ],
)
def test_fire_identical(monkeypatch, kwargs):
    ref = run_fire(monkeypatch, False, 90, **kwargs)
    fast = run_fire(monkeypatch, True, 90, **kwargs)
    assert (ref["state"] == 1).sum() + (ref["state"] == 2).sum() > 50  # the fire really spread
    for name in FIRE_ARRAYS:
        assert np.array_equal(ref[name], fast[name]), name


def test_fire_identical_8_neighbours(monkeypatch):
    kw = {"fuel_key": "FM4", "wind_mps": 6.0, "overrides": {"fire": {"spread": {"neighbours": 8}}}}
    ref, fast = run_fire(monkeypatch, False, 60, **kw), run_fire(monkeypatch, True, 60, **kw)
    for name in FIRE_ARRAYS:
        assert np.array_equal(ref[name], fast[name]), name


def rough_map(size: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Hilly terrain with flat patches (many equally quick routes) and some water, forest and village."""
    rng = np.random.default_rng(seed)
    rows, cols = np.mgrid[0:size, 0:size]
    elev = 300 + 40 * np.sin(rows / 9.0) * np.cos(cols / 13.0) + rng.normal(0, 2, (size, size))
    elev[: size // 3, : size // 3] = 350.0  # flat plateau: exact ties between routes
    lc = rng.choice([10, 20, 30, 40], size=(size, size), p=[0.3, 0.3, 0.3, 0.1])
    lc[size // 2 : size // 2 + 4, 10:50] = 80  # a lake
    lc[60:70, 60:70] = 50  # a village (core impassable)
    return elev, lc


@pytest.fixture(scope="module")
def router():
    from src.config import load_config

    elev, lc = rough_map(96, 3)
    return GroundRouter(elev, lc, load_config()["units"]["crew"]["routing"])


def test_routes_identical(monkeypatch, router):
    rng = np.random.default_rng(11)
    n = router.rows
    unreachable = 0
    for trial in range(60):
        blocked = np.zeros((n, n), dtype=bool)
        if trial % 3:
            r, c = rng.integers(10, n - 10, 2)
            blocked[r - 6 : r + 6, c - 2 : c + 2] = True  # a burning strip across the way
        start = tuple(rng.uniform(0, n * 30, 2))
        goal = tuple(rng.uniform(0, n * 30, 2))
        monkeypatch.setenv("WILDFIRE_NUMBA", "0")
        ref = router.route(start, goal, blocked)
        monkeypatch.setenv("WILDFIRE_NUMBA", "1")
        fast = router.route(start, goal, blocked)
        assert ref == fast, trial
        unreachable += not ref[1]
    assert unreachable > 0  # the "closest reachable cell" branch was exercised too


def test_route_distances_match_scipy(router):
    """The settled distances of the Numba search are SciPy's exactly (what the canonical path rule relies on)."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    n = router.rows * router.cols
    blocked = np.zeros(n, dtype=bool)
    blocked[40 * router.cols + 30 : 40 * router.cols + 40] = True
    graph = csr_matrix((router._csr_cost.copy(), router._csr_indices, router._csr_indptr), shape=(n, n))
    weights = graph.data
    weights[blocked[router._csr_indices] | blocked[router._csr_a] | blocked[router._csr_b]] = np.inf
    ref = dijkstra(graph, indices=5)
    fast = accel.route_distances(router._csr_indptr, router._csr_indices, router._csr_cost, router._csr_a,
                                 router._csr_b, blocked, 5, n - 1)  # fmt: skip
    settled = fast <= fast[n - 1]
    assert settled.sum() > 100
    assert np.array_equal(ref[settled], fast[settled])
