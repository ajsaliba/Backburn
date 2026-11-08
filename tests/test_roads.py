"""OpenStreetMap roads for the viewer (D93): projection, window cutting, map-file check."""

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.check_episode import check_map
from src.mapprep.roads import utm_forward, utm_inverse, utm_zone, window_roads
from src.mapprep.variation import transform_point

MAPS = Path(__file__).resolve().parents[1] / "data" / "maps"


def test_utm_central_meridian_on_the_equator_is_the_false_origin():
    e, n = utm_forward(0.0, 33.0, 36)  # zone 36's central meridian is 33° E
    assert float(e) == pytest.approx(500000.0, abs=1e-6)
    assert float(n) == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("tile", sorted(p.name for p in MAPS.iterdir() if (p / "meta.json").exists()))
def test_tile_centre_projects_onto_the_tile_builders_grid(tile):
    """The tile builder (pyproj) centred each tile on its center_latlon: our projection must land there too."""
    meta = json.loads((MAPS / tile / "meta.json").read_text(encoding="utf-8"))
    rows, cols = meta["shape"]
    cell, e0, n0 = meta["transform"][0], meta["transform"][2], meta["transform"][5]
    e, n = utm_forward(*meta["center_latlon"], utm_zone(meta["crs"]))
    assert float(e) == pytest.approx(e0 + cols / 2 * cell, abs=1.0)
    assert float(n) == pytest.approx(n0 - rows / 2 * cell, abs=1.0)


def test_utm_inverse_round_trips():
    e, n = utm_forward(33.7, 35.6, 36)
    lat, lon = utm_inverse(float(e), float(n), 36, guess=(33.8, 35.5))
    assert (lat, lon) == pytest.approx((33.7, 35.6), abs=1e-8)


def _roads(*ways):
    return {"ways": [{"c": c, "p": list(p)} for c, p in ways]}


def test_window_roads_clips_to_the_window_and_shifts_to_its_origin():
    # Window of 4 cells (120 m) at tile row 1, col 2 → tile metres x 60–180, y 30–150.
    roads = _roads((2, [0.0, 90.0, 300.0, 90.0]))
    [piece] = window_roads(roads, window_origin=(1, 2), size_cells=4, k_rot90=0, flip=False)
    assert piece["c"] == 2
    assert piece["p"] == [0.0, 60.0, 120.0, 60.0]


def test_window_roads_splits_a_road_that_leaves_and_comes_back():
    roads = _roads((3, [10.0, 10.0, 10.0, 500.0, 50.0, 500.0, 50.0, 10.0]))  # down, out, across, back up
    pieces = window_roads(roads, window_origin=(0, 0), size_cells=4, k_rot90=0, flip=False)
    assert len(pieces) == 2
    assert pieces[0]["p"] == [10.0, 10.0, 10.0, 120.0]
    assert pieces[1]["p"] == [50.0, 120.0, 50.0, 10.0]


def test_window_roads_drops_roads_outside_the_window():
    assert window_roads(_roads((1, [500.0, 0.0, 600.0, 0.0])), (0, 0), 4, 0, False) == []


@pytest.mark.parametrize(("k", "flip"), [(1, False), (2, True), (3, False)])
def test_window_roads_turn_like_the_map(k, flip):
    roads = _roads((1, [10.0, 20.0, 30.0, 20.0]))
    [piece] = window_roads(roads, (0, 0), 4, k, flip)
    expected = [*transform_point(10.0, 20.0, k, flip, 120.0), *transform_point(30.0, 20.0, k, flip, 120.0)]
    assert piece["p"] == pytest.approx(expected)


def test_check_map_accepts_roads_and_flags_bad_ones():
    base = {"size": [2, 2], "layers": {"fuel": [0, 0, 0, 0]}}
    assert check_map({**base, "roads": [{"c": 4, "p": [0, 0, 1, 1]}]}) == []
    problems = check_map({**base, "roads": [{"c": 7, "p": [0, 0, 1]}]})
    assert len(problems) == 1 and "road 0" in problems[0]


def test_projection_is_vectorised():
    e, n = utm_forward(np.array([33.7, 33.8]), np.array([35.6, 35.7]), 36)
    assert e.shape == n.shape == (2,)


def test_vectorised_clip_matches_the_scalar_clip_exactly():
    """Batch 1 Step 0: window_roads clips all segments at once; the result is bit-identical to `_clip_segment`
    (random segments around a 0-100 window, plus axis-parallel and fully outside ones)."""
    from src.mapprep.roads import _clip_segment, _clip_segments

    rng = np.random.default_rng(0)
    p = rng.uniform(-50.0, 150.0, (2000, 2))
    q = rng.uniform(-50.0, 150.0, (2000, 2))
    q[:100, 0] = p[:100, 0]  # vertical
    q[100:200, 1] = p[100:200, 1]  # horizontal
    p[200:210], q[200:210] = (-10.0, -10.0), (-5.0, -20.0)  # outside
    ok, ca, cb = _clip_segments(p, q, 0.0, 100.0)
    for i in range(len(p)):
        ref = _clip_segment(p[i], q[i], 0.0, 100.0)
        assert ok[i] == (ref is not None), i
        if ref is not None:
            assert np.array_equal(ca[i], ref[0]) and np.array_equal(cb[i], ref[1]), i
