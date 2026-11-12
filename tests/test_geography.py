"""Real geography in the simulator (SIM-V2 Phase 4b, D101): road-cache frame check, road layer, road graph,
real helibases and dip sites, roadside water points."""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.config import load_config
from src.contract import CELL_SIZE_M
from src.mapprep.catalog import MAPS_DIR
from src.mapprep.places import (
    dippable_cells,
    georeferenced,
    latlon_to_window,
    nearest_place,
    offmap_dip_sites,
    roadside_cell,
)
from src.mapprep.roads import _cache_path, fit_roads_to_tile, load_tile_roads, road_class_grid
from src.mapprep.tilemap import TileMap
from src.units.roadgraph import RoadGraph

META = {"crs": "EPSG:32636", "transform": [30.0, 0.0, 700000.0, 0.0, -30.0, 3800000.0], "shape": [384, 384]}


def _cache(origin_e: float, origin_n: float, covers, ways) -> dict:
    out = {"crs": "EPSG:32636", "origin_e": origin_e, "origin_n": origin_n, "ways": ways,
           "frame": f"origin E {origin_e:.3f} N {origin_n:.3f} in EPSG:32636"}  # fmt: skip
    if covers is not None:
        out["covers_m"] = covers
    return out


# ---------------------------------------------------------------- frame check (the main 4b test)


def test_cache_in_the_old_256_frame_is_translated_exactly():
    """A cache whose origin is 64 cells (1,920 m) inside the tile corner, covering the whole tile, is shifted."""
    cache = _cache(
        701920.0, 3798080.0, [-2300.0, -2300.0, 9900.0, 9900.0], [{"c": 1, "p": [0.0, 0.0, 30.0, 0.0]}]
    )
    fitted = fit_roads_to_tile(cache, META)
    assert fitted is not None
    assert fitted["ways"][0]["p"] == [1920.0, 1920.0, 1950.0, 1920.0]
    assert fitted["origin_e"] == 700000.0 and fitted["origin_n"] == 3800000.0


def test_cache_that_does_not_cover_the_tile_is_rejected():
    """The bug found 2026-10-29: the 256² caches did not reach the 384² ring."""
    cache = _cache(701920.0, 3798080.0, [-300.0, -300.0, 7980.0, 7980.0], [])
    assert fit_roads_to_tile(cache, META) is None


def test_cache_with_unknown_coverage_only_serves_its_own_origin():
    old = _cache(701920.0, 3798080.0, None, [])
    assert fit_roads_to_tile(old, META) is None
    assert fit_roads_to_tile(_cache(700000.0, 3800000.0, None, []), META) is not None


def test_cache_in_another_crs_is_rejected():
    cache = dict(_cache(700000.0, 3800000.0, [-300, -300, 12000, 12000], []), crs="EPSG:32637")
    assert fit_roads_to_tile(cache, META) is None


@pytest.mark.parametrize("tile_id", ["bentael_01", "chouf_01", "akkar_01", "damour_test", "horsh_ehden_test"])
def test_committed_road_caches_pass_the_frame_check(tile_id):
    if _cache_path(tile_id) is None or not str(_cache_path(tile_id)).endswith(".gz"):
        pytest.skip(f"no frame-checked road cache for {tile_id} (scripts/fetch_tile_roads.py)")
    meta = json.loads((MAPS_DIR / tile_id / "meta.json").read_text(encoding="utf-8"))
    roads = load_tile_roads(tile_id, meta)
    assert roads is not None and roads["ways"]
    x0, y0, x1, y1 = roads["covers_m"]
    assert x0 <= 0 and y0 <= 0 and x1 >= meta["shape"][1] * 30.0 and y1 >= meta["shape"][0] * 30.0


# ---------------------------------------------------------------- road layer and graph


def test_road_class_grid_marks_crossed_cells_with_the_best_class():
    roads = {"ways": [{"c": 3, "p": [0.0, 45.0, 299.0, 45.0]}, {"c": 1, "p": [75.0, 0.0, 75.0, 299.0]}]}
    grid = road_class_grid(roads, (10, 10))
    assert (grid[1, :] > 0).all()  # the track along row 1 (y = 45 m)
    assert grid[1, 2] == 1  # where the major road crosses it, the major class wins
    assert (grid[:, 2] == 1).all() and grid[5, 5] == 0


def test_road_graph_drive_time_and_blocked_cells():
    road = np.zeros((5, 12), dtype=np.uint8)
    road[2, 1:11] = 1  # 10 cells of major road at 40 km/h
    graph = RoadGraph(road, {"major": 40.0, "minor": 25.0, "track": 15.0})
    minutes = graph.minutes_from([(2, 1)])
    assert minutes[2, 10] == pytest.approx(9 * 30.0 / (40_000 / 60))
    assert np.isinf(minutes[0, 0])  # off-road cells are not reachable by road
    blocked = np.zeros_like(road, dtype=bool)
    blocked[2, 5] = True  # a burning road cell cuts the road
    assert np.isinf(graph.minutes_from([(2, 1)], blocked)[2, 10])
    assert graph.nearest_road_cell(0, 0) == (2, 1)


def test_roadside_cell_within_reach_only():
    road = np.zeros((10, 10), dtype=np.uint8)
    road[5, :] = 2
    road[0, 0] = 4  # a footpath is not drivable
    assert roadside_cell(road, 4, 3, 30.0) == (5, 3)
    assert roadside_cell(road, 1, 0, 30.0) is None
    assert roadside_cell(None, 4, 3, 30.0) is None


# ---------------------------------------------------------------- dip sites


def test_dippable_cells_need_room_for_a_bucket():
    dip = np.zeros((20, 20), dtype=bool)
    dip[2:4, 2:4] = True  # 2 × 2 pond: too narrow
    dip[8:13, 8:13] = True  # 5 × 5 reservoir
    dip[15:20, 0:2] = True  # a 2-wide strip cut by the window edge: room continues outside, kept
    window = TileMap("t", [], *(np.zeros((20, 20)) for _ in range(7)), dip, np.zeros((20, 20)))
    ok = dippable_cells(window, 3)
    assert not ok[2:4, 2:4].any() and ok[8:13, 8:13].all() and ok[15:20, 0:2].all()


# ---------------------------------------------------------------- real places on real tiles


def _window(tile_id: str, k: int = 0, flip: bool = False) -> TileMap:
    tile = TileMap.load(MAPS_DIR / tile_id)
    n = 192
    r0 = (tile.shape[0] - n) // 2
    return tile.crop(r0, r0, n).transformed(k, flip)


@pytest.mark.parametrize(
    ("tile_id", "base"), [("bentael_01", "Hamat Air Base"), ("chouf_01", "Beirut Air Base")]
)
def test_nearest_real_helibase(tile_id, base):
    cfg = load_config()
    window = _window(tile_id)
    assert georeferenced(window)
    place = nearest_place(cfg["units"]["helicopter"]["bases"], window)
    assert place["name"] == base and 5 < place["dist_km"] < 40


def test_offmap_places_turn_with_the_map():
    """rot90/flip move a point but keep its distance to the window centre."""
    plain, turned = _window("chouf_01"), _window("chouf_01", k=1, flip=True)
    c = 192 * CELL_SIZE_M / 2
    (x0,), (y0,) = latlon_to_window([33.8211], [35.4883], plain)
    (x1,), (y1,) = latlon_to_window([33.8211], [35.4883], turned)
    assert (x0, y0) != pytest.approx((x1, y1))
    assert np.hypot(x0 - c, y0 - c) == pytest.approx(np.hypot(x1 - c, y1 - c))


def test_chouf_dips_at_qaraoun_near_shore():
    cfg = load_config()
    sites = offmap_dip_sites(_window("chouf_01"), cfg["scenario"]["real_geography"]["dip_sites"])
    lake = next(s for s in sites if s["name"] == "Lake Qaraoun")
    assert sites[0]["name"] == "Lake Qaraoun"  # the nearest real dip site for the Chouf window
    assert 5 < lake["dist_km"] < 15  # shore point, ~2 km nearer than the lake centre


def test_env_uses_real_places_and_can_switch_them_off():
    from src.env.wildfire_env import WildfireEnv

    spec = next(s for s in _val_specs() if s["tile"] == "bentael_01")
    env = WildfireEnv(split="val")
    env.reset(seed=spec["sim_seed"], options={"spec": spec})
    assert env.places["helibase"]["name"] == "Hamat Air Base"
    assert tuple(env.heli_base) == pytest.approx((env.places["helibase"]["x"], env.places["helibase"]["y"]))
    assert {d["name"] for d in env.places["dip_sites"]} >= {"Lake Qaraoun", "Chabrouh reservoir"}
    off = WildfireEnv(split="val", config_overrides={"scenario": {"real_geography": {"enabled": False}}})
    off.reset(seed=spec["sim_seed"], options={"spec": spec})
    assert off.places == {}


def _val_specs() -> list[dict]:
    import yaml

    return yaml.safe_load((MAPS_DIR.parents[1] / "configs" / "val_set.yaml").read_text(encoding="utf-8"))[
        "scenarios"
    ]
