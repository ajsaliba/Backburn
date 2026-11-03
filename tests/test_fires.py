"""Several fires in one episode (D121): placement, delays, the per-fire label grid and info["fires"]."""

import numpy as np
import pytest

from src.contract import CellState
from src.env.fires import FireTracker
from src.env.wildfire_env import WildfireEnv


def _flat(rc: list[tuple[int, int]], w: int) -> np.ndarray:
    return np.array([r * w + c for r, c in rc])


def test_tracker_labels_spread_by_the_nearest_fire_and_spots_by_the_nearest_cell():
    tracker = FireTracker((20, 20), [(5, 5), (5, 15)], [0, 0])
    tracker.lit(0)
    tracker.lit(1)
    # A front running 3 cells in one minute from fire 1 (rule 2: chained), one cell next to fire 2.
    tracker.spread(_flat([(5, 6), (5, 7), (5, 8), (6, 15)], 20))
    assert [tracker.label[5, c] for c in (6, 7, 8)] == [1, 1, 1]
    assert tracker.label[6, 15] == 2
    # A spot fire far from everything joins the nearest labelled cell's fire (fire 2's (6, 15)).
    tracker.spread(_flat([(15, 16)], 20))
    assert tracker.label[15, 16] == 2


def test_tracker_summary_counts_each_fire_and_marks_unstarted_ones():
    tracker = FireTracker((10, 10), [(2, 2), (7, 7)], [0, 10])
    tracker.lit(0)
    tracker.spread(_flat([(2, 3)], 10))
    state = np.full((10, 10), CellState.UNBURNED, dtype=np.uint8)
    state[2, 2], state[2, 3] = CellState.BURNED, CellState.BURNING
    first, second = tracker.summary(state, t_min=5)
    assert first["burning_cells"] == 1 and first["burned_ha"] == pytest.approx(2 * 0.09)
    assert first["started"] and not first["out"]
    assert not second["started"] and not second["out"] and second["start_min"] == 10


def test_three_fires_on_request_and_per_fire_area_adds_up():
    env = WildfireEnv(map_source="synthetic", n_fires=3)
    _, info = env.reset(seed=4)
    assert len(env.scenario.ignitions) == 3 and env.ignition_times == [0, 0, 0]
    for _ in range(6):
        _, _, term, trunc, info = env.step(np.zeros(len(env.nvec), dtype=int))
        if term or trunc:
            break
    assert [f["id"] for f in info["fires"]] == [1, 2, 3]
    assert all(f["started"] for f in info["fires"])
    assert sum(f["burned_ha"] for f in info["fires"]) == pytest.approx(info["burned_ha"])


def test_fire_count_does_not_change_the_rest_of_the_scenario():
    """D121: extra fires use their own generator, so a seed keeps its weather, hour and turnout times."""
    one, three = WildfireEnv(map_source="synthetic"), WildfireEnv(map_source="synthetic")
    one.reset(seed=9, options={"n_fires": 1})
    three.reset(seed=9, options={"n_fires": 3})
    assert len(one.scenario.ignitions) == 1 and len(three.scenario.ignitions) == 3
    assert one.scenario.ignitions[0] == three.scenario.ignitions[0]
    for key in (
        "wind_speed_mps",
        "wind_from_deg",
        "moisture",
        "start_hour",
        "alarm_delay_min",
        "turnout_min",
    ):
        assert getattr(one.scenario, key) == getattr(three.scenario, key), key


def test_extra_fires_can_start_later():
    env = WildfireEnv(
        map_source="synthetic",
        n_fires=2,
        config_overrides={"scenario": {"ignition": {"extra_fire_delay_min": [10]}}},
    )
    _, info = env.reset(seed=2)
    assert env.ignition_times == [0, 10]
    assert [f["started"] for f in info["fires"]] == [True, False]
    for _ in range(2):  # 2 decisions = 10 minutes
        _, _, term, trunc, info = env.step(np.zeros(len(env.nvec), dtype=int))
    assert term or trunc or info["fires"][1]["started"]


def test_n_fires_below_one_is_refused():
    with pytest.raises(ValueError):
        WildfireEnv(map_source="synthetic", n_fires=0).reset(seed=0)
