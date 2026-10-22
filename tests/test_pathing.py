"""Truck routing (src/units/pathing.py): water, cliffs, village cores and fire are not driven through."""

import numpy as np
import pytest

from src.config import load_config
from src.contract import CrewMode, sector_of_cell
from src.units.base import cell_center
from src.units.crew import Crew
from src.units.pathing import GroundRouter, speed_factor_grid
from tests.fire_helpers import make_fire
from tests.test_units import make_ctx

GRASS, BUILT, WATER = 30, 50, 80


@pytest.fixture
def crew_cfg():
    return load_config()["units"]["crew"]


def cells_of(waypoints):
    return [(int(y // 30), int(x // 30)) for x, y in waypoints]


def test_route_goes_through_the_gap_in_a_lake(crew_cfg):
    lc = np.full((40, 40), GRASS, dtype=np.uint8)
    lc[:, 20] = WATER  # a river across the whole map …
    lc[30, 20] = GRASS  # … with one ford at row 30
    router = GroundRouter(np.zeros((40, 40)), lc, crew_cfg["routing"])
    waypoints, reached = router.route(cell_center(10, 10), cell_center(10, 30))
    assert reached
    path = cells_of(waypoints)
    assert all(lc[r, c] != WATER for r, c in path)
    assert (30, 20) in path


def test_village_core_is_impassable_but_its_edge_is_not(crew_cfg):
    lc = np.full((20, 20), GRASS, dtype=np.uint8)
    lc[5:10, 5:10] = BUILT  # 5×5 village → the inner 3×3 has 8 built neighbours
    factor = speed_factor_grid(lc, crew_cfg["routing"])
    assert np.all(factor[6:9, 6:9] == 0)
    assert factor[5, 5] > 0 and factor[7, 5] > 0  # streets along the village edge
    router = GroundRouter(np.zeros((20, 20)), lc, crew_cfg["routing"])
    waypoints, reached = router.route(cell_center(7, 2), cell_center(7, 12))
    assert reached
    assert all(factor[r, c] > 0 for r, c in cells_of(waypoints))


def test_truck_does_not_drive_up_a_cliff(crew_cfg):
    lc = np.full((20, 20), GRASS, dtype=np.uint8)
    elev = np.zeros((20, 20))
    elev[:, 10:] = 100.0  # 100 m step between two 30 m cells = 333 % grade
    elev[15:, :] = np.linspace(0, 100, 20)  # …but a gentle ramp (≈17 %) in the south
    router = GroundRouter(elev, lc, crew_cfg["routing"])
    waypoints, reached = router.route(cell_center(2, 5), cell_center(2, 15))
    assert reached
    assert max(r for r, _ in cells_of(waypoints)) >= 15  # it took the ramp


def test_unreachable_goal_ends_at_the_closest_reachable_cell(crew_cfg):
    lc = np.full((20, 20), GRASS, dtype=np.uint8)
    lc[:, 10] = WATER  # river with no crossing
    router = GroundRouter(np.zeros((20, 20)), lc, crew_cfg["routing"])
    waypoints, reached = router.route(cell_center(5, 2), cell_center(5, 15))
    assert not reached
    assert cells_of(waypoints)[-1][1] == 9  # parked on the near bank


def test_crew_drives_around_a_lake_instead_of_through_it(crew_cfg):
    grid, _ = make_fire(size=64, overrides={"fire": {"spotting": {"enabled": False}}})
    lc = np.full((64, 64), GRASS, dtype=np.uint8)
    lc[10:54, 30:34] = WATER
    ctx = make_ctx(grid, staging=cell_center(32, 20))
    ctx.router = GroundRouter(np.zeros((64, 64)), lc, crew_cfg["routing"])
    crew = Crew(2, 1, crew_cfg, 0.0, ctx.staging_xy)
    crew.set_order(sector_of_cell(32, 44, 64), CrewMode.ATTACK)  # no fire → drive to the sector centre
    visited = []
    for _ in range(30):
        crew.tick(ctx, 1.0)
        visited.append((int(crew.y // 30), int(crew.x // 30)))
    assert all(lc[r, c] != WATER for r, c in visited)
    assert crew.x > 34 * 30  # made it to the far side
