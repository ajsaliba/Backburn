"""Batch 1 Step 2 final (D136): the engine's hose runs from the parked truck, reaches at most `hose_reach_m` (120 m
since D139, straight line between cell centres), a new nozzle position costs `hose_setup_min` before the first spray, and the
episode records the crew at the nozzle (`crew`, reason `hose_setup` / `hose`), so the viewer can draw the hose
truck → crew instead of a 90–127 m jet from the truck.
"""

from __future__ import annotations

import numpy as np

from src.config import load_config
from src.contract import CELL_SIZE_M, CrewMode, sector_of_cell
from src.mapprep.roads import MINOR
from src.units.base import cell_center
from src.units.engine import Engine
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph
from tests.fire_helpers import make_fire
from tests.test_engine_roads import _cell, _episode
from tests.test_units import make_ctx, run_minutes

UNITS = load_config()["units"]
CREW = UNITS["crew"]
LONG_BURN = {"fire": {"burn_minutes": {"grass": 600}, "spotting": {"enabled": False}}}
ROAD_ROW, COL = 20, 60


def _parked_engine(burning: list[tuple[int, int]]):
    """A 128² flat grass map (FM1, no wind: slow edges) with a road along row 20, an engine parked on (20, 60) with
    an ATTACK order on the sector of the first burning cell, and the burning cells held alight (long burn)."""
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    rows, cols = zip(*burning, strict=True)
    grid.ignite(np.array(rows), np.array(cols))
    ctx = make_ctx(grid)
    road = np.zeros((128, 128), dtype=np.int8)
    road[ROAD_ROW, :] = MINOR
    ctx.roads = RoadGraph(road, UNITS["roads"]["speed_kmh"])
    ctx.walk_router = GroundRouter(np.zeros((128, 128)), np.full((128, 128), 30), CREW["walking"])
    ctx.engine_water_points_xy = np.array([cell_center(ROAD_ROW, 5)])
    engine = Engine(3, 1, CREW, 0.0, cell_center(ROAD_ROW, COL), UNITS["roads"]["offmap_speed_kmh"])
    engine.set_order(sector_of_cell(*burning[0], 128), CrewMode.ATTACK)
    return engine, ctx


def test_hose_reach_is_a_120_m_circle_not_a_square():
    """4 cells straight (120 m) is in reach; 4 + 1 cells (123.7 m) and 4 + 4 (170 m) are not."""
    assert CREW["hose_reach_m"] == 120
    engine, ctx = _parked_engine([(ROAD_ROW + 4, COL + 1), (ROAD_ROW + 4, COL + 4)])
    assert engine._hose_pick(ctx, (ROAD_ROW + 4, COL + 1)) == (None, None)
    engine, ctx = _parked_engine([(ROAD_ROW + 4, COL)])
    cell, nozzle = engine._hose_pick(ctx, (ROAD_ROW + 4, COL))
    assert cell == (ROAD_ROW + 4, COL)
    assert nozzle == (ROAD_ROW + 3, COL)  # next to the sprayed cell, on the truck's side (shortest hose)


def test_new_nozzle_costs_the_setup_time_then_the_crew_sprays_from_it():
    """The first spray comes `hose_setup_min` minutes after the crew gets off (walking the hose out included); the
    crew is recorded on foot at the nozzle with reason hose_setup, then hose, and the hose (truck → crew) is in reach."""
    # a burning cell 3 cells straight south (90 m)
    engine, ctx = _parked_engine([(ROAD_ROW + 3, COL)])
    setup = int(CREW["hose_setup_min"])
    first_spray, reasons = None, []
    for minute in range(setup + 2):
        engine.start_minute()
        run_minutes([engine], ctx, 1)
        reasons.append(engine._reason())
        if first_spray is None and any(e["type"] == "spray" for e in ctx.events):
            first_spray = minute
            frame = engine.to_frame(["LINE", "ATTACK", "REFILL", "RETREAT"])
    assert first_spray == setup, (first_spray, reasons)
    assert reasons[:setup] == ["hose_setup"] * setup and reasons[setup] == "hose", reasons
    crew = frame["crew"]
    assert crew is not None and crew["on_foot"]
    assert _cell(crew["x"], crew["y"]) == (ROAD_ROW + 2, COL)  # at the nozzle, not at the truck
    assert np.hypot(crew["x"] - frame["x"], crew["y"] - frame["y"]) <= CREW["hose_reach_m"]
    # The helper grid puts a cell out with one spray (D135: for good); nothing else in reach, so the hose comes back.
    assert reasons[setup + 1] == "to_attack" and not engine.crew_on_foot, reasons


def test_a_qualifying_nozzle_is_kept_no_new_setup():
    """The current nozzle is kept while it still qualifies, even if another cell next to the target is nearer the truck
    (no hopping, no second set-up); a burning cell cannot be a nozzle."""
    engine, ctx = _parked_engine([(ROAD_ROW + 3, COL)])
    truck, target = (ROAD_ROW, COL), (ROAD_ROW + 3, COL)
    assert engine._nozzle_for(ctx, truck, target) == (ROAD_ROW + 2, COL)  # the shortest hose
    engine.nozzle = (ROAD_ROW + 2, COL + 1)
    assert engine._nozzle_for(ctx, truck, target) == (ROAD_ROW + 2, COL + 1)  # kept
    ctx.fire.ignite(np.array([ROAD_ROW + 2]), np.array([COL + 1]))
    assert engine._nozzle_for(ctx, truck, target) == (ROAD_ROW + 2, COL)  # it burns now: not a nozzle


def test_recorded_sprays_stay_within_the_hose_and_the_crew_does_not_jump():
    """A recorded val fire (ATTACK all along): every spray hits a cell within hose reach of the truck's road cell, from a crew
    on foot at a nozzle next to that cell (or at the truck), and the crew never moves faster than it walks between two
    minutes (the 'board, drive, get off in one minute' jump found on the WIP branch is gone: a crew that boarded
    rides at least until the next minute, so its recorded walk never contains a drive)."""
    env = _episode(int(CrewMode.ATTACK), decisions=36)
    walk_cap = CREW["walk_speed_kmh"] / 0.06 * 1.2  # m/min; Tobler peaks ~1.19 × flat
    sprays, prev = 0, {}
    for frame in env.recorder.frames:
        units = {u["id"]: u for u in frame["units"]}
        for e in frame["events"]:
            if e["type"] != "spray":
                continue
            u = units[e["unit"]]
            truck, hit = _cell(u["x"], u["y"]), _cell(e["x"], e["y"])
            assert np.hypot(hit[0] - truck[0], hit[1] - truck[1]) * CELL_SIZE_M <= CREW["hose_reach_m"] + 1e-6
            crew = u.get("crew")
            assert crew is not None and crew["on_foot"] and u["reason"] == "hose", (frame["t"], u)
            at = _cell(crew["x"], crew["y"])
            assert max(abs(at[0] - hit[0]), abs(at[1] - hit[1])) <= 1 or at == truck, (frame["t"], e, crew)
            sprays += 1
        for u in frame["units"]:
            crew = u.get("crew") if u["type"] == "engine" else None
            if crew is None:
                prev.pop(u["id"], None)
                continue
            if prev.get(u["id"]) is not None:  # on foot the minute before: it starts where it stood
                step = np.hypot(crew["path"][0][0] - prev[u["id"]][0], crew["path"][0][1] - prev[u["id"]][1])
                assert step < 1.0, (frame["t"], u["id"])  # this minute's walk starts where the last one ended
            if crew["on_foot"]:  # a boarding minute may end with a ride in the truck (on_foot false)
                walked = sum(
                    np.hypot(*np.subtract(b, a)) for a, b in zip(crew["path"], crew["path"][1:], strict=False)
                )
                assert walked <= walk_cap * 1.001, (frame["t"], u["id"], walked)  # no ride recorded as a walk
            prev[u["id"]] = (crew["x"], crew["y"]) if crew["on_foot"] else None
    assert sprays > 0, "no hose spray in 3 h of ATTACK"
