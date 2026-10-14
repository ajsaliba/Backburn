"""Rothermel implementation vs published values (PROJECT.md §15: "spread rates in range of reference values").

Reference: Anderson (1982) GTR-INT-122, rate of spread for each fuel model at 8 % dead fuel
moisture, 100 % live moisture, 5 mi/h midflame wind, flat ground (chains per hour).
"""

import numpy as np
import pytest

from src.config import load_config
from src.fire.moisture import class_at, class_index, moisture_fractions
from src.fire.ros_field import RosTable
from src.fire.rothermel import fuel_model_from_config, ros_m_per_min, rothermel

ANDERSON_1982_CH_PER_H = {"FM1": 78, "FM2": 35, "FM4": 75, "FM6": 32, "FM8": 1.6, "FM9": 7.5, "FM10": 7.9}
CHAIN_M = 20.1168


@pytest.mark.parametrize("key", ANDERSON_1982_CH_PER_H)
def test_ros_matches_anderson_1982_table(key):
    fire_cfg = load_config()["fire"]
    fuel = fuel_model_from_config(key, fire_cfg["fuel_models"][key], fire_cfg["rothermel"])
    result = rothermel(fuel, (0.08, 0.08, 0.08, 1.0), fire_cfg["rothermel"])
    ch_per_h = ros_m_per_min(result, midflame_mps=5 * 0.44704) / CHAIN_M * 60
    assert ch_per_h == pytest.approx(ANDERSON_1982_CH_PER_H[key], rel=0.15)


def test_wetter_fuel_spreads_slower_and_stops_at_extinction():
    fire_cfg = load_config()["fire"]
    fuel = fuel_model_from_config("FM1", fire_cfg["fuel_models"]["FM1"], fire_cfg["rothermel"])
    r = [rothermel(fuel, (m, m, m, 1.0), fire_cfg["rothermel"]).r0_ft_min for m in (0.03, 0.06, 0.09, 0.12)]
    assert r[0] > r[1] > r[2] > 0
    assert r[3] == pytest.approx(0.0, abs=1e-9)  # FM1 moisture of extinction is 12 %


def test_ros_table_shape_and_monotonic_in_moisture():
    fire_cfg = load_config()["fire"]
    table = RosTable(fire_cfg)
    assert table.r0.shape == (len(fire_cfg["fuel_models"]), len(fire_cfg["moisture_classes"]), 5)
    # dry → wet classes: R0 never increases
    assert np.all(np.diff(table.r0, axis=1) <= 1e-9)


def test_daily_cycle_shifts_moisture_class():
    fire_cfg = load_config()["fire"]
    dry = class_index("dry", fire_cfg)
    assert class_at(dry, 15.0, fire_cfg) == dry - 1  # afternoon: one class drier
    assert class_at(dry, 2.0, fire_cfg) == dry + 1  # night: one class wetter
    assert class_at(dry, 9.0, fire_cfg) == dry
    assert moisture_fractions(dry, fire_cfg)[0] == pytest.approx(0.06)
