"""S9 (SIM-V2, 2026-10-18): the wind wanders slowly around the sampled wind (src/env/scenario.py WindWalk)."""

import numpy as np
import pytest

from src.baselines.simple import do_nothing
from src.config import load_config
from src.env.scenario import WindWalk
from src.env.wildfire_env import WildfireEnv

WALK = load_config()["scenario"]["wind"]["walk"]


def offsets(seed: int, steps: int) -> np.ndarray:
    """[steps, 2] (direction offset °, speed offset fraction) after each update."""
    walk = WindWalk(WALK, seed)
    out = []
    for _ in range(steps):
        walk.advance()
        out.append((walk.dir_offset_deg, walk.speed_offset))
    return np.array(out)


def test_same_seed_gives_the_same_wind():
    assert np.array_equal(offsets(7, 50), offsets(7, 50))
    assert not np.array_equal(offsets(7, 50), offsets(8, 50))


def test_the_wind_stays_centred_on_the_sampled_wind():
    """Over many updates the offsets average to 0 (the mean wind stays the sampled one) and their spread is σ.
    Tolerances: 20,000 AR(1) steps with ρ = e^(−15/60) have ~2,500 effective samples → standard error ≈ σ/50."""
    x = offsets(0, 20_000)
    assert abs(x[:, 0].mean()) < 0.1 * WALK["dir_sigma_deg"]
    assert abs(x[:, 1].mean()) < 0.1 * WALK["speed_sigma_frac"]
    assert x[:, 0].std() == pytest.approx(WALK["dir_sigma_deg"], rel=0.1)
    assert x[:, 1].std() == pytest.approx(WALK["speed_sigma_frac"], rel=0.1)


def test_env_wind_changes_only_every_update_and_the_forecast_expects_the_drift_back():
    """In the env the wind starts at the sampled value, changes only every `update_min` minutes, and the 1-h
    forecast (noise off) is the mean wind plus the current offset decayed by exp(−60/τ)."""
    quiet = {"scenario": {"wind": {"forecast_noise": {"speed_sigma_mps": 0.0, "dir_sigma_deg": 0.0}}}}
    env = WildfireEnv(map_source="synthetic", config_overrides=quiet)
    obs, _ = env.reset(seed=3)
    start = (env.wind_speed, env.wind_from)
    assert start == (env.scenario.wind_speed_mps, env.scenario.wind_from_deg)
    seen = {}
    for _ in range(12):  # 60 minutes
        obs, *_ = env.step(do_nothing(obs, env.action_masks(), env.fleet, None))
        seen[env.t] = (env.wind_speed, env.wind_from)
    every = WALK["update_min"]
    assert seen[5] == start and seen[10] == start  # first update is applied at minute `every`
    assert seen[every + 5] != start
    w = env.wind_walk
    # D217: the offset decays by exp(−60/τ), then the smooth ±limit applies (WindWalk.apply with ahead_min = 60)
    expected_from = w.apply(env.mean_wind_speed, env.mean_wind_from, ahead_min=60.0)[1]
    assert env.forecast[1] == pytest.approx(expected_from)


def test_walk_off_keeps_the_wind_constant():
    env = WildfireEnv(
        map_source="synthetic", config_overrides={"scenario": {"wind": {"walk": {"enabled": False}}}}
    )
    obs, _ = env.reset(seed=3)
    start = (env.wind_speed, env.wind_from)
    for _ in range(12):
        obs, *_ = env.step(do_nothing(obs, env.action_masks(), env.fleet, None))
    assert (env.wind_speed, env.wind_from) == start
