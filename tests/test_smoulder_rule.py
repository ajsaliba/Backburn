"""Target-fuel smoulder rule (SIM-V2 Phase 1b): `fire.spread.max_front_wait_min` = X.

A front keeps its source burning only if it will reach its target within X minutes. These tests check the three
things the rule must not break or must guarantee, for each candidate X:
  - a wind-driven fire still enters forest (wind ≥ 5 m/s);
  - a village still burns under strong wind;
  - a cell is never BURNING longer than its flaming time + X (here: grass and every other fuel).
"""

from __future__ import annotations

import numpy as np
import pytest

from src.config import load_config
from src.contract import CellState
from src.fire.ros_field import RosTable, directional_ros
from src.fire.spread import FireGrid

WAITS = [60.0, 120.0, 240.0]
BURNT = [CellState.BURNING, CellState.BURNED]


def two_fuel_grid(west: str, east: str, wait: float, wind_mps: float, moisture: int, size=(20, 40)):
    """Fuel `west` in columns < 20 and `east` from column 20, flat ground, wind blowing east (from 270°).
    Spotting and ROS noise off, so the result depends only on the spread rule."""
    cfg = load_config({"fire": {"spotting": {"enabled": False},
                                "spread": {"ros_noise_sigma": 0.0, "max_front_wait_min": wait}}})  # fmt: skip
    table = RosTable(cfg["fire"])
    fuel = np.full(size, table.fuel_index(west), dtype=np.int8)
    fuel[:, size[1] // 2 :] = table.fuel_index(east)
    flat = np.zeros(size, dtype=np.float32)
    ros = directional_ros(table, fuel, np.ones(size), moisture, wind_mps, 270.0, flat, flat)
    grid = FireGrid(
        fuel >= 0, table.burn_minutes[fuel], np.zeros(size, bool), cfg["fire"], np.random.default_rng(0),
        edge_burn_cap=table.max_edge_burn[fuel],
    )  # fmt: skip
    grid.set_conditions(ros, wind_mps, 270.0)
    grid.ignite(np.arange(size[0]), np.full(size[0], 2))  # a line fire near the west edge
    return grid, ros


@pytest.mark.parametrize("wait", WAITS)
def test_forest_is_still_entered_under_wind(wait):
    """Grass → forest with a 5 m/s wind pushing the head into the forest: the forest must still light (4 cells deep)."""
    grid, ros = two_fuel_grid("FM1", "FM10", wait, wind_mps=5.0, moisture=2)
    forest_head = float(ros[:, 10, 30].max())  # fastest direction into a forest cell = the head (east)
    minutes = int(18 * 30 / float(ros[:, 10, 5].max()) + 4 * 30 / forest_head * 1.5) + 10
    for _ in range(minutes):
        grid.step(1.0)
    assert np.isin(grid.state[:, 23], BURNT).all()


@pytest.mark.parametrize("wait", WAITS)
def test_village_still_burns_under_strong_wind(wait):
    """Grass → village (FM8, low-spread) with a 10 m/s wind, very dry: the village must burn (4 cells deep)."""
    grid, ros = two_fuel_grid("FM1", "FM8", wait, wind_mps=10.0, moisture=1)
    village_head = float(ros[:, 10, 30].max())
    minutes = int(18 * 30 / float(ros[:, 10, 5].max()) + 4 * 30 / village_head * 1.5) + 10
    for _ in range(minutes):
        grid.step(1.0)
    assert np.isin(grid.state[:, 23], BURNT).all()


@pytest.mark.parametrize("wait", WAITS)
def test_no_cell_burns_longer_than_flaming_time_plus_wait(wait):
    """A patchwork of grass, shrub, forest and village with a light wind (slow backing and village fronts
    everywhere): at every minute of 6 h, no BURNING cell is more than X minutes past its flaming time
    (+1 min for the sub-step in which it goes out)."""
    size = (48, 48)
    cfg = load_config({"fire": {"spotting": {"enabled": False}, "spread": {"max_front_wait_min": wait}}})
    table = RosTable(cfg["fire"])
    rng = np.random.default_rng(3)
    keys = ["FM1", "FM4", "FM10", "FM8"]
    blocks = rng.integers(0, len(keys), size=(size[0] // 4, size[1] // 4))
    fuel = np.array([table.fuel_index(k) for k in keys], dtype=np.int8)[np.kron(blocks, np.ones((4, 4), int))]
    flat = np.zeros(size, dtype=np.float32)
    # D215: 2.0 × 1.15 m/s 10-m wind = the same midflame wind as the 2.0 m/s of this test before the 20-ft conversion
    ros = directional_ros(table, fuel, np.ones(size), 3, 2.0 * 1.15, 270.0, flat, flat)
    grid = FireGrid(
        fuel >= 0, table.burn_minutes[fuel], np.zeros(size, bool), cfg["fire"], rng,
        edge_burn_cap=table.max_edge_burn[fuel],
    )  # fmt: skip
    grid.set_conditions(ros, 2.0, 270.0)
    grid.ignite(np.array([24]), np.array([24]))
    worst = 0.0
    for _ in range(360):
        grid.step(1.0)
        burning = grid.state == CellState.BURNING
        if burning.any():
            worst = max(worst, float((grid.burn_age - grid.burn_minutes)[burning].max()))
    assert np.isin(grid.state, BURNT).sum() > 50  # the fire did spread
    assert worst <= wait + 1.0


def test_off_keeps_the_phase1_rule():
    """null = off: a cell next to a hopelessly slow front keeps burning (until the per-fuel cap), as in Phase 1;
    with X set it goes out right after its flaming time."""
    for wait, expect in ((None, CellState.BURNING), (60.0, CellState.BURNED)):
        grid, _ = two_fuel_grid("FM1", "FM1", wait, wind_mps=0.0, moisture=2, size=(9, 9))
        grid.state[:] = CellState.UNBURNED
        grid.edge_progress[:] = 0.0
        grid.ros[:] = 0.001  # ~30,000 min per cell
        grid.max_ros[:] = 0.001
        grid.ignite(np.array([4]), np.array([4]))
        for _ in range(10):
            grid.step(1.0)
        assert grid.state[4, 4] == expect


def test_default_x_abandons_timber_backing_against_wind_but_not_grass():
    """D67 consequence, measured 2026-10-21 and accepted by the team: with the default X = 120, a backing front in
    dry timber (FM10) against a 4 m/s wind (~197 min per 30 m > 20 + 120) is abandoned, while dry grass backing
    (~32 min per 30 m) still burns upwind."""
    cfg = load_config()
    assert cfg["fire"]["spread"]["max_front_wait_min"] == 120
    for fuel, expect_spread in (("FM10", False), ("FM1", True)):
        grid, _ = two_fuel_grid(fuel, fuel, 120.0, wind_mps=4.0, moisture=2, size=(12, 40))
        grid.state[:] = (
            CellState.UNBURNED
        )  # remove the helper's west line: only backing from column 30 may reach 27
        grid.edge_progress[:] = 0.0
        grid.ignite(np.arange(12), np.full(12, 30))  # wind blows east, so westward = backing
        for _ in range(400):
            grid.step(1.0)
        assert bool(np.isin(grid.state[:, 27], BURNT).all()) == expect_spread
