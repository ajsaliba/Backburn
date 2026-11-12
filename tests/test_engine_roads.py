"""Phase 4d (D100, D103): engines drive only on the road graph, their crews walk out on foot over passable cells.

Main test of 4d (phase4_design.md §5): 0 engine minutes off the road graph, 0 impassable cells crossed on foot, no speed
above its cap; plus no two parked engines on one cell (the stacking fix).
"""

from __future__ import annotations

import numpy as np
import pytest
import yaml

from src.config import ROOT, load_config
from src.contract import CELL_SIZE_M, CrewMode, UnitType
from src.env.wildfire_env import WildfireEnv
from src.mapprep.roads import MAJOR, MINOR
from src.policies import get_policy
from src.units.roadgraph import RoadGraph

SPEEDS = {"major": 40.0, "minor": 25.0, "track": 15.0}


def _roads(rows: int = 10, cols: int = 10) -> np.ndarray:
    """An L of road cells: row 5 (minor) and column 2 above it (major)."""
    road = np.zeros((rows, cols), dtype=np.int8)
    road[5, :] = MINOR
    road[:6, 2] = MAJOR
    return road


def test_route_stays_on_roads_and_parks_at_nearest_reachable_cell():
    graph = RoadGraph(_roads(), SPEEDS)
    cells, park = graph.route((5, 9), (0, 2))
    assert park == (0, 2) and all(graph.speed[c] > 0 for c in cells)
    # A target off the road: the truck parks at the reachable road cell nearest to it.
    _, park = graph.route((5, 9), (8, 8))
    assert park == (5, 8)
    # Fire on the road (re-route rule): it cannot pass, so it parks just before the burning cell.
    blocked = np.zeros((10, 10), dtype=bool)
    blocked[5, 4] = True
    cells, park = graph.route((5, 9), (0, 2), blocked)
    assert park == (5, 5) and (5, 4) not in cells
    # Minutes per step: half a cell at each cell's class speed.
    assert graph.step_minutes((5, 8), (5, 9)) == pytest.approx(30.0 / (25.0 * 1000 / 60))


def test_short_rasterisation_gaps_are_bridged():
    road = np.zeros((5, 12), dtype=np.int8)
    road[2, :5] = MINOR
    road[2, 7:] = MINOR  # two empty cells between the pieces
    assert RoadGraph(road, SPEEDS).component[2, 0] != RoadGraph(road, SPEEDS).component[2, 11]
    bridged = RoadGraph(road, SPEEDS, bridge_gap_cells=2)
    assert bridged.component[2, 0] == bridged.component[2, 11]


def _episode(engine_mode: int | None, decisions: int = 24):
    """A recorded val fire with nearest-flames (engines' mode replaced by `engine_mode` if given)."""
    spec = next(
        s
        for s in yaml.safe_load((ROOT / "configs" / "val_set.yaml").read_text(encoding="utf-8"))["scenarios"]
        if s["id"] == "val_bentael_01_07"
    )
    env = WildfireEnv(split="val", map_source="tiles", record=True)
    rng = np.random.default_rng(spec["sim_seed"])
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    held: dict[
        int, int
    ] = {}  # engine slot → its first sector: a LINE order is held (repeated), not moved around
    for _ in range(decisions):
        action = np.array(get_policy("nearest")(obs, env.action_masks(), env.fleet, rng))
        if engine_mode is not None:
            for u in env.units:
                if u.unit_type == UnitType.ENGINE:
                    if env.t >= u.arrive_min:
                        action[2 * u.slot] = held.setdefault(u.slot, int(action[2 * u.slot]))
                    action[2 * u.slot + 1] = engine_mode
        obs, _, terminated, truncated, _ = env.step(action)
        if terminated or truncated:
            break
    return env


def _cell(x: float, y: float) -> tuple[int, int]:
    return int(y // CELL_SIZE_M), int(x // CELL_SIZE_M)


def _on_road(env, x: float, y: float) -> bool:
    """On a drivable cell, or on the road line between two of them (D123): between two diagonal road cells the
    OpenStreetMap line may cross the corner of a cell the raster left out, so a cell touching a road cell counts.
    Driving off the road would leave the road cells and their neighbours behind."""
    r, c = _cell(x, y)
    return bool((env.roads.speed[max(r - 1, 0) : r + 2, max(c - 1, 0) : c + 2] > 0).any())


def test_engines_drive_only_on_roads_and_do_not_stack():
    env = _episode(None)
    assert env.roads is not None
    cfg = load_config()["units"]
    cap = max(max(cfg["roads"]["speed_kmh"].values()), cfg["roads"]["offmap_speed_kmh"]) / 0.06  # m/min
    size = env.n_cells * CELL_SIZE_M
    prev: dict[str, tuple[float, float]] = {}
    for frame in env.recorder.frames:
        parked = []
        for u in frame["units"]:
            if u["type"] != "engine":
                continue
            if 0 <= u["x"] < size and 0 <= u["y"] < size:
                assert _on_road(env, u["x"], u["y"]), (frame["t"], u)
                if u["status"] not in ("traveling", "idle"):
                    parked.append(_cell(u["x"], u["y"]))
            if u["id"] in prev:
                assert np.hypot(u["x"] - prev[u["id"]][0], u["y"] - prev[u["id"]][1]) <= cap * 1.001
            prev[u["id"]] = (u["x"], u["y"])
        assert len(parked) == len(set(parked)), frame["t"]


def test_crews_walk_on_passable_cells_and_trucks_stay_on_roads():
    env = _episode(
        int(CrewMode.LINE), decisions=72
    )  # the full 6 h: cutting in maquis is slow (~20 min a cell)
    walk_cap = load_config()["units"]["crew"]["walk_speed_kmh"] / 0.06 * 1.2  # Tobler peaks ~1.19 × flat
    on_foot, prev = 0, {}
    for frame in env.recorder.frames:
        for u in frame["units"]:
            if u["type"] != "engine":
                continue
            assert _on_road(env, u["x"], u["y"])
            crew = u.get("crew")
            if crew is None:
                prev.pop(u["id"], None)
                continue
            on_foot += 1
            assert env.walk_router.factor[_cell(crew["x"], crew["y"])] > 0
            if (
                u["id"] in prev and crew["on_foot"]
            ):  # D136: a boarding minute ends with a ride (on_foot false)
                assert (
                    np.hypot(crew["x"] - prev[u["id"]][0], crew["y"] - prev[u["id"]][1]) <= walk_cap * 1.001
                )
            prev[u["id"]] = (crew["x"], crew["y"])
    assert on_foot > 0  # the crews did get off and walk
    assert any(e["type"] == "firebreak" for f in env.recorder.frames for e in f["events"])


def test_engine_refill_time_follows_d100():
    cfg = load_config()["units"]["crew"]
    assert cfg["tank_L"] == 3000
    assert cfg["fill_hookup_min"] + cfg["tank_L"] / cfg["fill_rate_L_per_min"] == pytest.approx(9.0)
