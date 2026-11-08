"""Phase 4e (D100 minimum, D106): statuses WAITING / REFUELING / CAUGHT, orders persist, interception.

Main test of 4e (phase4_design.md §5): a full helicopter cycle shows REFUELING at base; a caught crew shows CAUGHT; a
repeated LINE keeps its job; plus interception aims ahead of the front for helicopters and engines.
"""

from __future__ import annotations

import numpy as np

from src.config import load_config
from src.contract import CELL_SIZE_M, CrewMode, HeliMode, UnitStatus, sector_of_cell
from src.mapprep.roads import MINOR
from src.units.base import cell_center
from src.units.crew import Crew
from src.units.engine import Engine
from src.units.helicopter import Helicopter
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph
from tests.fire_helpers import make_fire
from tests.test_units import make_ctx, run_minutes

UNITS = load_config()["units"]
LONG_BURN = {"fire": {"burn_minutes": {"grass": 600}, "spotting": {"enabled": False}}}


def _front_east(ctx, col: int = 40) -> None:
    """A burning column at `col`; the fire will reach cell column c > col in 2·(c − col) minutes, nothing to the west."""
    ctx.fire.ignite(np.arange(16, 32), np.full(16, col))
    cols = np.arange(ctx.n_cells)
    row = np.where(cols > col, 2.0 * (cols - col), np.inf)
    row[col] = 0.0
    ctx.arrival_min = np.tile(row, (ctx.n_cells, 1))


def test_full_helicopter_cycle_shows_refueling_at_base():
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    x, y = cell_center(24, 44)
    ctx = make_ctx(grid, dip=(x, y - 4000.0), base=(x, y - 8000.0))
    _front_east(ctx)
    heli = Helicopter(0, 1, UNITS["helicopter"], 0.0, (x, y))
    heli.fuel_min = 25.0  # low: it must go home and refuel during the test
    heli.set_order(sector_of_cell(24, 44, 128), HeliMode.DROP)
    seen = []
    for _ in range(60):
        run_minutes([heli], ctx, 1)
        if not seen or seen[-1] != heli.status:
            seen.append(heli.status)
    assert UnitStatus.REFUELING in seen
    assert {UnitStatus.TRAVELING, UnitStatus.REFILLING} <= set(seen)
    assert any(e["type"] == "drop" for e in ctx.events)


def test_helicopter_with_nothing_to_drop_on_waits():
    grid, _ = make_fire(size=128)
    x, y = cell_center(100, 100)
    ctx = make_ctx(grid)
    heli = Helicopter(0, 1, UNITS["helicopter"], 0.0, (x, y))
    heli.set_order(sector_of_cell(100, 100, 128), HeliMode.DROP)  # no fire anywhere
    run_minutes([heli], ctx, 2)
    assert heli.status == UnitStatus.WAITING


def test_caught_crew_shows_caught():
    grid, _ = make_fire(size=128)
    ctx = make_ctx(grid)
    crew = Crew(2, 1, UNITS["crew"], 0.0, cell_center(64, 64))
    grid.ignite(np.array([64]), np.array([64]))  # its own cell burns
    assert crew.check_caught(ctx)
    assert crew.status == UnitStatus.CAUGHT
    run_minutes([crew], ctx, 1)
    assert crew.status == UnitStatus.CAUGHT  # stays out of the game, shown as caught (not "grounded")


def test_repeated_order_keeps_the_job_and_a_new_order_replans():
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    grid.ignite(np.arange(40, 56), np.full(16, 40))
    ctx = make_ctx(grid, staging=cell_center(48, 30))
    crew = Crew(2, 1, UNITS["crew"], 0.0, cell_center(48, 30))
    sector = sector_of_cell(48, 33, 128)
    crew.set_order(sector, CrewMode.LINE)
    run_minutes([crew], ctx, 5)
    assert crew.line_cells
    for _ in range(3):  # the commander repeats the order every decision: the line is not thrown away
        crew.set_order(sector, CrewMode.LINE)
        assert not crew.order_changed
        before = list(crew.line_cells)
        run_minutes([crew], ctx, 5)
        assert (
            crew.line_cells == before[len(before) - len(crew.line_cells) :]
        )  # only finished cells left the list
    crew.set_order(sector, CrewMode.RETREAT)
    assert crew.order_changed and crew.line_cells == []


def test_helicopter_intercepts_ahead_of_the_front():
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    ctx = make_ctx(grid)
    _front_east(ctx)
    hx, hy = cell_center(24, 44)
    heli = Helicopter(0, 1, UNITS["helicopter"], 0.0, (hx, hy - 6000.0))  # 6 km away: 3 min + drop
    heli.set_order(sector_of_cell(24, 44, 128), HeliMode.DROP)
    target = heli.choose_target(ctx)
    eta = heli._eta_min(ctx, np.array(cell_center(*target)[0]), np.array(cell_center(*target)[1]))
    assert grid.state[target] == 0 and target[1] > 40  # unburned, on the side the fire is going
    assert ctx.arrival_min[target] >= eta  # the fire is not there before the drop
    assert (
        ctx.arrival_min[target] <= eta + UNITS["helicopter"]["intercept_tie_min"] + 2.0
    )  # but soon after: ahead


def test_engine_intercepts_ahead_of_the_front():
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    ctx = make_ctx(grid)
    _front_east(ctx)
    road = np.zeros((128, 128), dtype=np.int8)
    road[20, :] = MINOR  # a road across the fire's path, 4 cells north of the burning column's top
    ctx.roads = RoadGraph(road, UNITS["roads"]["speed_kmh"])
    # D136: the crew walks the hose out to the nozzle, so it needs the walk router (flat land, all grass = 30)
    ctx.walk_router = GroundRouter(np.zeros((128, 128)), np.full((128, 128), 30), UNITS["crew"]["walking"])
    ctx.engine_water_points_xy = np.array([cell_center(20, 10)])
    engine = Engine(3, 1, UNITS["crew"], 0.0, cell_center(20, 90), UNITS["roads"]["offmap_speed_kmh"])
    engine.set_order(sector_of_cell(24, 44, 128), CrewMode.ATTACK)
    target = engine._attack_target(ctx)
    tx, ty = cell_center(*target)
    assert grid.state[target] == 0 and target[1] > 40
    assert ctx.arrival_min[target] >= engine._drive_eta_min(tx, ty)
    run_minutes([engine], ctx, 15)
    sprays = [e for e in ctx.events if e["type"] == "spray"]
    assert sprays  # it parked on the road, the crew laid the hose out and sprayed (D136)
    assert (
        ctx.roads.speed[int(engine.y // CELL_SIZE_M), int(engine.x // CELL_SIZE_M)] > 0
    )  # still on the road


# ---------------------------------------------------------------- Phase 4g: recorded paths (episode format v2)
def test_recorded_paths_are_continuous_and_end_at_each_unit():
    """Every unit's `path` starts where the unit was a minute earlier and ends at its recorded position, so the
    viewer can draw it without routing (D98); the decision log sits on decision minutes with one entry per unit."""
    import numpy as np

    from src.baselines.simple import POLICIES
    from src.env.wildfire_env import WildfireEnv

    env = WildfireEnv(map_source="synthetic", record=True, policy_name="random")
    obs, _ = env.reset(seed=3)
    rng = np.random.default_rng(3)
    for _ in range(12):
        obs, _, term, trunc, info = env.step(POLICIES["random"](obs, env.action_masks(), env.fleet, rng))
        if term or trunc:
            break
    frames = env.recorder.frames
    for before, after in zip(frames, frames[1:], strict=False):
        for a, b in zip(before["units"], after["units"], strict=True):
            assert b["path"][0] == [a["x"], a["y"]], (after["t"], b["id"])
            assert b["path"][-1] == [b["x"], b["y"]], (after["t"], b["id"])
    decided = [f for f in frames if "decision" in f]
    assert decided and all(f["t"] % 5 == 0 for f in decided)
    assert all(len(f["decision"]["units"]) == len(f["units"]) for f in decided)
    assert info["decision"]["units"][0]["reason"]
