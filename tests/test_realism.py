"""Realism audit helpers + the end-to-end direction checks (REALISM_BRIEF A1, docs/audit/2026-10-16-realism.md)."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from scripts.realism_audit import direction_episode
from src.config import load_config
from src.contract import CellState
from src.eval.realism import angle_diff, island_reasons, lean, main_component, replay_states
from src.fire.terrain import slope_and_upslope
from src.mapprep.synthetic import SHRUB, uniform_map
from src.mapprep.variation import rotate_bearing

B, U, N = int(CellState.BURNED), int(CellState.UNBURNED), int(CellState.NONFUEL)


def test_angle_diff_folds_to_plus_minus_180():
    assert angle_diff(10, 350) == pytest.approx(20)
    assert angle_diff(350, 10) == pytest.approx(-20)
    assert angle_diff(90, 270) == pytest.approx(-180)


def test_lean_of_an_eastward_blob_is_east():
    state = np.full((128, 128), U, dtype=np.uint8)
    state[64, 64:80] = B
    bearing, dist = lean(main_component(state, (64, 64)), (64, 64))
    assert bearing == pytest.approx(90.0)
    assert dist == pytest.approx(7.5 * 30)


def test_main_component_ignores_a_separate_fire():
    state = np.full((128, 128), U, dtype=np.uint8)
    state[64, 64:70] = B
    state[10, 10:40] = B  # a second fire far away must not pull the centroid
    bearing, _ = lean(main_component(state, (64, 64)), (64, 64))
    assert bearing == pytest.approx(90.0)


@pytest.mark.parametrize(("k", "flip"), list(itertools.product(range(4), [False, True])))
def test_variation_keeps_wind_relative_to_terrain(k, flip):
    """The sampler turns the map and the wind together: the angle between "blows to" and "uphill" is kept
    (mirrored by a flip). A sign error here would make rotated training maps physically different."""
    cfg = load_config()
    tile = uniform_map(
        64, SHRUB, cfg, list(cfg["fire"]["fuel_models"]), slope_deg=10.0, upslope_bearing_deg=30.0
    )
    wind_from = 250.0
    _, up0 = slope_and_upslope(tile.elevation, 30.0)
    out = tile.transformed(k, flip)
    _, up1 = slope_and_upslope(out.elevation, 30.0)
    before = angle_diff(wind_from + 180.0, float(up0[32, 32]))
    after = angle_diff(rotate_bearing(wind_from, k, flip) + 180.0, float(up1[32, 32]))
    assert after == pytest.approx(-before if flip else before, abs=0.5)


def test_island_reasons_classify_a_village_hole():
    state = np.full((128, 128), U, dtype=np.uint8)
    state[50:70, 50:70] = B
    state[58:62, 58:62] = U  # an unburned hole
    state[55, 55] = N
    category = np.full((128, 128), "shrub", dtype=object)
    category[58:60, 58:62] = "village"
    ignite = np.zeros((128, 128), dtype=np.int32)
    codes, perimeter = island_reasons(state, ignite, 100, category.astype(str), {"shrub": 8, "village": 30})
    assert perimeter[60, 60]
    assert (codes[58:60, 58:62] == 4).all()  # village
    assert (codes[60:62, 58:62] == 5).all()  # other fuel, not reached
    assert codes[55, 55] == 8
    assert codes[0, 0] == 0


def test_replay_states_rebuilds_state_and_ignition_minute():
    nonfuel = np.zeros((128, 128), dtype=bool)
    frames = [
        {"t": 0, "fire": [[5, "BURNING"]]},
        {"t": 1, "fire": [[6, "BURNING"]]},
        {"t": 9, "fire": [[5, "BURNED"]]},
    ]
    state, ignite = replay_states(frames, nonfuel, 5)
    assert state.flat[5] == int(CellState.BURNING) and ignite.flat[6] == 1 and ignite.flat[7] == -1


@pytest.mark.parametrize("case", ["synthetic_wind_from_w", "synthetic_slope_ne"])
def test_direction_end_to_end_in_the_recorded_data(case):
    """A1 (a)/(b): through the real env + recorder, wind from W → east, slope up to NE → north-east."""
    result = direction_episode(case, record_dir=None)
    assert abs(result["error_60m_deg"]) < 15
    assert result["lean_60m_m"] > 30
