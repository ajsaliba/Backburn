"""WildfireEnv: Gymnasium API, contract shapes, masks, determinism, reward accounting, data split."""

import gzip
import json

import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from src.baselines.simple import POLICIES, nearest_flames, run_episode
from src.contract import (
    ACTION_NVEC_V1,
    CELL_STATE_NAMES,
    CONTRACT_VERSION,
    EPISODE_MAX_DECISIONS,
    N_CHANNELS,
    Channel,
    HeliMode,
    vec_size,
)
from src.env.mock_env import MockWildfireEnv
from src.env.wildfire_env import WildfireEnv


@pytest.fixture(scope="module")
def env():
    return WildfireEnv(map_source="synthetic")


def test_gymnasium_checker(env):
    check_env(env, skip_render_check=True)


def test_mock_env_has_the_same_spaces(env):
    mock = MockWildfireEnv()
    check_env(mock, skip_render_check=True)
    assert mock.observation_space == env.observation_space
    assert mock.action_space == env.action_space


def test_contract_shapes(env):
    obs, info = env.reset(seed=0)
    assert obs["grid"].shape == (N_CHANNELS, 128, 128) and obs["grid"].dtype == np.float32
    assert obs["vec"].shape == (vec_size(6),)
    assert list(env.action_space.nvec) == ACTION_NVEC_V1
    assert env.action_masks().shape == (sum(ACTION_NVEC_V1),)
    for key in ("burned_ha", "value_lost", "water_used_L", "flight_min", "crew_min", "fire_out", "units"):
        assert key in info
    assert obs["grid"][Channel.BURNING].sum() >= 1  # the ignition is visible
    assert np.all(obs["grid"][Channel.SEEN] == 1.0)  # v1: fully observable


def test_drop_is_masked_at_night():
    env = WildfireEnv(map_source="synthetic")
    env.reset(seed=0)
    env.scenario.start_hour, env.t = 22.0, 0
    mask = env.action_masks()
    heli_modes = mask[64 : 64 + 3]
    assert not heli_modes[HeliMode.DROP] and not heli_modes[HeliMode.REFILL] and heli_modes[HeliMode.HOLD]


def _play(seed: int, steps: int = 20):
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    rewards = []
    for _ in range(steps):
        obs, r, term, trunc, info = env.step(nearest_flames(obs, env.action_masks(), env.fleet, rng))
        rewards.append(r)
        if term or trunc:
            break
    return env.fire.state.copy(), rewards, info


def test_same_seed_gives_identical_episode():
    """Same seed → identical episode (PROJECT.md §15)."""
    s1, r1, i1 = _play(7)
    s2, r2, i2 = _play(7)
    assert np.array_equal(s1, s2) and r1 == r2 and i1["units"] == i2["units"]


def test_reward_value_term_adds_up_to_value_lost():
    env = WildfireEnv(map_source="synthetic")
    info = run_episode(env, POLICIES["do_nothing"], seed=3)
    # do-nothing: no flights, no crews caught; reward = −(value_lost − B_out·[fire out]) / V_norm
    rcfg = env.cfg["reward"]
    bonus = rcfg["fire_out_bonus"] if info["fire_out"] else 0.0
    assert info["episode_return"] == pytest.approx(-(info["value_lost"] - bonus) / rcfg["value_norm"])
    assert info["flight_min"] == 0.0


def test_reward_single_divisor_matches_project_examples():
    """§5.6 worked examples: one village cell −0.1, one trapped crew −5, fire out +0.5, 10 flight-min −0.01."""
    from src.config import load_config
    from src.env.reward import decision_reward

    rcfg = load_config()["reward"]
    assert decision_reward(100.0, 0.0, 0, False, rcfg)[0] == pytest.approx(-0.1)
    assert decision_reward(0.0, 0.0, 1, False, rcfg)[0] == pytest.approx(-5.0)
    assert decision_reward(0.0, 0.0, 0, True, rcfg)[0] == pytest.approx(0.5)
    assert decision_reward(0.0, 10.0, 0, False, rcfg)[0] == pytest.approx(-0.01)


def test_episode_ends_by_truncation_or_fire_out():
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=5)
    for _ in range(EPISODE_MAX_DECISIONS):
        obs, r, term, trunc, info = env.step(POLICIES["do_nothing"](obs, env.action_masks(), env.fleet, None))
        if term or trunc:
            break
    assert term or trunc
    assert term == info["fire_out"]
    assert trunc == (env.t >= 360 and not term)


def test_test_tiles_are_never_used_for_training():
    train = WildfireEnv(map_source="auto", split="train")
    test = WildfireEnv(map_source="auto", split="test")
    train_ids = {t.tile_id for t in train.tiles}
    test_ids = {t.tile_id for t in test.tiles}
    assert train_ids.isdisjoint(test_ids)
    if "damour_test" in test_ids:
        assert "damour_test" not in train_ids


def test_partial_observability_hides_unseen_cells():
    env = WildfireEnv(map_source="synthetic", config_overrides={"scenario": {"partial_observability": True}})
    obs, _ = env.reset(seed=1)
    obs, *_ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, np.random.default_rng(0)))
    assert obs["grid"][Channel.SEEN].mean() < 1.0


def test_wind_shift_changes_the_wind_and_is_recorded():
    """Wind shift enabled: the wind turns at the scheduled minute and a wind_shift event is recorded."""
    overrides = {
        "scenario": {"wind": {"shift": {"enabled": True, "time_min": [7, 8], "delta_deg": [90, 91]}}}
    }
    env = WildfireEnv(map_source="synthetic", config_overrides=overrides, record=True)
    obs, _ = env.reset(seed=4)
    shift = env.scenario.wind_shift
    assert shift is not None and shift["t_min"] == 7
    before = env.wind_from
    for _ in range(2):  # 10 minutes
        obs, *_ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, np.random.default_rng(0)))
    assert env.wind_from == pytest.approx(shift["new_from_deg"]) and env.wind_from != pytest.approx(before)
    events = [e for f in env.recorder.frames for e in f["events"] if e["type"] == "wind_shift"]
    assert len(events) == 1


def test_two_simultaneous_fires_start_apart():
    """n_fires = 2: two ignitions, both burning at reset, at least min_separation_cells apart."""
    env = WildfireEnv(map_source="synthetic", config_overrides={"scenario": {"ignition": {"n_fires": 2}}})
    env.reset(seed=6)
    (r1, c1), (r2, c2) = env.scenario.ignitions
    assert max(abs(r1 - r2), abs(c1 - c2)) >= env.cfg["scenario"]["ignition"]["min_separation_cells"]
    assert env.fire.state[r1, c1] == 1 and env.fire.state[r2, c2] == 1


def test_drones_are_masked_to_a_single_option_in_v1():
    """Drones enabled: false → every drone sub-action has exactly one valid mode, channel 12 stays 0."""
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=2)
    masks = env._mode_masks()
    for unit, m in zip(env.units, masks, strict=True):
        if unit.unit_type.name == "DRONE":
            assert m.sum() == 1
    for _ in range(6):
        obs, *_ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, np.random.default_rng(0)))
        assert obs["grid"][Channel.DRONE_POS].sum() == 0


def test_units_start_at_their_bases_and_wait_for_the_alarm():
    """Bases, no patrol: helicopters off-map 8–25 km away, crews at the station; nobody is available
    before alarm + turnout."""
    env = WildfireEnv(map_source="synthetic")
    env.reset(seed=11)
    sc, cfg = env.scenario, env.cfg
    assert (
        cfg["scenario"]["alarm_delay_min"][0] <= sc.alarm_delay_min <= cfg["scenario"]["alarm_delay_min"][1]
    )
    lo, hi = cfg["units"]["helicopter"]["base_distance_km"]
    assert lo <= sc.helibase["dist_km"] <= hi
    for unit in env.units:
        assert unit.arrive_min == sc.alarm_delay_min + sc.turnout_min[unit.slot]
        assert not unit.available(0)
        if unit.unit_type.name == "CREW":
            assert (unit.x, unit.y) == pytest.approx(env.station)
        if unit.unit_type.name == "HELI":
            assert (unit.x, unit.y) == pytest.approx(env.heli_base)
            assert np.hypot(unit.x - 1920.0, unit.y - 1920.0) == pytest.approx(
                sc.helibase["dist_km"] * 1000, rel=1e-6
            )


def test_cutoff_metrics_are_reported_but_not_in_the_reward():
    """D10 (Q7): at truncation info reports burning_at_cutoff_ha / value_at_risk_at_cutoff; reward excludes it."""
    env = WildfireEnv(map_source="synthetic")
    info = run_episode(env, POLICIES["do_nothing"], seed=3)
    assert "burning_at_cutoff_ha" in info and "value_at_risk_at_cutoff" in info
    if not info["fire_out"]:
        assert info["burning_at_cutoff_ha"] > 0
    assert env.cfg["reward"]["count_burning_at_truncation"] is False


def test_recorder_frames_rebuild_the_final_state(tmp_path):
    env = WildfireEnv(map_source="synthetic", record=True, policy_name="nearest")
    run_episode(env, nearest_flames, seed=2)
    map_path, run_path = env.save_recording(tmp_path, "test_run")
    with gzip.open(run_path, "rt", encoding="utf-8") as fh:
        episode = json.load(fh)
    assert episode["contract_version"] == CONTRACT_VERSION
    assert set(episode["header"]) >= {"map_id", "policy", "seed", "config", "start_hour"}
    assert len(episode["frames"]) == env.t + 1
    frame = episode["frames"][3]
    assert set(frame) == {"t", "fire", "units", "events", "wind", "metrics"}
    assert {"id", "type", "x", "y", "status", "water", "order"} <= set(frame["units"][0])
    # Replaying the sparse diffs on top of the static map gives the final fire state.
    static = json.loads(map_path.read_text(encoding="utf-8"))
    state = np.where(np.array(static["layers"]["fuel"]) < 0, CELL_STATE_NAMES.index("NONFUEL"), 0)
    for f in episode["frames"]:
        for idx, name in f["fire"]:
            state[idx] = CELL_STATE_NAMES.index(name)
    assert np.array_equal(state, env.fire.state.ravel())
