"""Simulator sanity tests for the fire engine (PROJECT.md §15). Each docstring quotes its §15 bullet."""

import numpy as np
import pytest

from src.contract import CellState
from src.fire.moisture import class_at, class_index
from tests.fire_helpers import extents, make_fire, run

NO_SPOT = {"fire": {"spotting": {"enabled": False}}}


def test_no_wind_flat_uniform_is_roughly_symmetric():
    """No wind, flat, uniform fuel → roughly symmetric spread."""
    totals = {"N": 0, "S": 0, "E": 0, "W": 0}
    for seed in range(4):
        grid, _ = make_fire(size=81, wind_mps=0.0, seed=seed, overrides=NO_SPOT)
        grid.ignite(np.array([40]), np.array([40]))
        run(grid, 25)
        for k, v in extents(grid, (40, 40)).items():
            totals[k] += v
    assert min(totals.values()) > 0
    assert max(totals.values()) / min(totals.values()) < 1.35


def test_wind_elongates_fire_downwind():
    """Wind → fire elongates downwind."""
    grid, _ = make_fire(size=101, wind_mps=8.0, wind_from_deg=270.0, overrides=NO_SPOT)  # from the west
    grid.ignite(np.array([50]), np.array([20]))
    run(grid, 6)
    ext = extents(grid, (50, 20))
    assert ext["E"] >= 3 * max(ext["W"], 1)
    assert ext["E"] > ext["N"] and ext["E"] > ext["S"]


def test_upslope_faster_than_downslope():
    """Upslope faster than downslope."""
    grid, _ = make_fire(size=81, slope_deg=25.0, upslope_deg=0.0, overrides=NO_SPOT)  # uphill = north
    grid.ignite(np.array([40]), np.array([40]))
    run(grid, 20)
    ext = extents(grid, (40, 40))
    assert ext["N"] > 1.5 * max(ext["S"], 1)


def test_firebreak_stops_spread_at_low_wind_without_spotting():
    """Firebreak stops spread at low wind (spotting off)."""
    grid, _ = make_fire(size=40, wind_mps=3.0, wind_from_deg=270.0, overrides=NO_SPOT)
    for r in range(40):
        grid.make_firebreak(r, 20)
    grid.ignite(np.array([20]), np.array([10]))
    run(grid, 120)
    assert not np.isin(grid.state[:, 21:], [CellState.BURNING, CellState.BURNED]).any()
    assert np.isin(grid.state[:, :20], [CellState.BURNED]).sum() > 50


def test_spotting_can_jump_a_firebreak_in_strong_wind():
    """Spotting (surprise) can jump a firebreak under strong wind (§5.2 FIREBREAK row)."""
    overrides = {"fire": {"spotting": {"prob_per_min_at_max": 0.2, "source_categories": ["grass"]}}}
    grid, _ = make_fire(size=60, wind_mps=12.0, wind_from_deg=270.0, overrides=overrides)
    for r in range(60):
        grid.make_firebreak(r, 20)
    grid.ignite(np.arange(25, 35), np.full(10, 18))
    run(grid, 10)
    assert np.isin(grid.state[:, 21:], [CellState.BURNING, CellState.BURNED]).any()


def test_wet_cells_do_not_ignite_while_fully_wet_then_can():
    """WET cells don't ignite while fully wet (the first 2/3 of k, D135), then spread fades in and they can burn."""
    overrides = {
        "fire": {
            "burn_minutes": {"grass": 60},
            "wet": {"duration_min": 30, "fade_fraction": 1 / 3},
            **NO_SPOT["fire"],
        }
    }
    grid, _ = make_fire(size=9, wind_mps=6.0, wind_from_deg=270.0, overrides=overrides)
    grid.ignite(np.array([4]), np.array([4]))
    grid.apply_water(4, 5)  # east neighbour, downwind
    for _ in range(20):  # 30 − 30/3 = 20 min fully wet: nothing can enter
        grid.step(1.0)
        assert grid.state[4, 5] == CellState.WET
    run(grid, 15)
    assert grid.state[4, 5] in (CellState.BURNING, CellState.BURNED)


def test_wet_time_follows_the_litres_and_adds_up_to_the_full_time():
    """D184: wet minutes = duration × min(1, effective L / full_wet_L). With 90 min and 350 L: a 350 L drop wets for
    90 min, a 200 L hose minute for 90 × 200/350 ≈ 51.4 min, 100 L for ≈ 25.7 min; water on a wet cell adds its minutes,
    capped at 90 (two hose minutes = 90, not 103)."""
    grid, cfg = make_fire(size=9, overrides=NO_SPOT)
    wet = cfg["fire"]["wet"]
    k, full = wet["duration_min"], wet["full_wet_L"]
    for litres, row in ((350.0, 1), (200.0, 3), (100.0, 5), (1000.0, 7)):
        assert grid.apply_water(row, 1, litres=litres)
        expected = k * min(1.0, litres / full)
        assert grid.state[row, 1] == CellState.WET
        assert grid.wet_left[row, 1] == pytest.approx(expected, abs=1e-3), (
            f"{litres} L: {grid.wet_left[row, 1]} min"
        )
    grid.apply_water(3, 1, litres=200.0)  # a second hose minute on the same cell
    assert grid.wet_left[3, 1] == pytest.approx(k)
    for _ in range(26):  # the 100 L cell dries after ≈ 25.7 min
        grid.step(1.0)
    assert grid.state[5, 1] == CellState.UNBURNED and grid.state[1, 1] == CellState.WET


def test_water_on_burning_cell_puts_it_out_for_good():
    """D135: a BURNING cell that gets enough water becomes BURNED (fuel used up), is marked extinguished, and never
    ignites again, even when the fire around it keeps burning."""
    grid, _ = make_fire(size=9, wind_mps=4.0, wind_from_deg=270.0, overrides=NO_SPOT)
    grid.ignite(np.array([4]), np.array([4]))
    assert grid.apply_water(4, 4, by="heli_1")
    assert grid.state[4, 4] == CellState.BURNED and grid.is_out() and grid.extinguished[4, 4]
    assert grid.take_extinguished() == [(4, 4, "heli_1")] and grid.take_extinguished() == []
    grid.ignite(np.array([4, 3]), np.array([3, 4]))  # fire next to it again
    for _ in range(60):
        grid.step(1.0)
        assert grid.state[4, 4] == CellState.BURNED  # never BURNING again


def test_embers_do_not_light_burned_or_wet_cells():
    """D135 Step 1.3: spotting only lights UNBURNED cells (ignite() refuses BURNED and WET)."""
    grid, _ = make_fire(size=9, overrides=NO_SPOT)
    grid.state[2, 2] = CellState.BURNED
    grid.apply_water(6, 6)
    lit = grid.ignite(np.array([2, 6]), np.array([2, 6]))
    assert lit.size == 0 and grid.state[2, 2] == CellState.BURNED and grid.state[6, 6] == CellState.WET


def test_nonfuel_never_burns():
    """NONFUEL never burns."""
    grid, _ = make_fire(size=40, wind_mps=10.0, wind_from_deg=270.0)
    grid.state[:, 20:23] = CellState.NONFUEL  # a 90 m wide road/rock band
    grid.ignite(np.arange(10, 30), np.full(20, 5))
    run(grid, 60)
    assert np.all(grid.state[:, 20:23] == CellState.NONFUEL)


def test_dry_afternoon_spreads_faster_than_humid_night():
    """Dry afternoon spreads faster than humid night."""

    _, cfg = make_fire(size=3)
    dry = class_index("dry", cfg["fire"])
    burned = {}
    for label, hour in (("afternoon", 15.0), ("night", 2.0)):
        grid, _ = make_fire(
            size=81, fuel_key="FM4", moisture_class=class_at(dry, hour, cfg["fire"]), wind_mps=4.0
        )
        grid.ignite(np.array([40]), np.array([40]))
        run(grid, 30)
        burned[label] = int(np.isin(grid.state, [CellState.BURNING, CellState.BURNED]).sum())
    assert burned["afternoon"] > 2 * burned["night"]


def test_same_seed_gives_identical_fire():
    """Same seed → identical episode (fire part)."""
    states = []
    for _ in range(2):
        grid, _ = make_fire(size=64, wind_mps=10.0, seed=123)
        grid.ignite(np.array([32]), np.array([10]))
        run(grid, 40)
        states.append(grid.state.copy())
    assert np.array_equal(states[0], states[1])


def test_fast_grass_fire_is_not_capped_at_one_cell_per_minute():
    """Sub-stepping lets a wind-driven grass fire exceed 30 m/min (realistic head-fire speed)."""
    grid, _ = make_fire(size=128, moisture_class=1, wind_mps=12.0, wind_from_deg=270.0, overrides=NO_SPOT)
    grid.ignite(np.arange(60, 68), np.full(8, 5))
    run(grid, 20)
    head_m_per_min = extents(grid, (64, 5))["E"] * 30.0 / 20
    assert head_m_per_min > 35.0
