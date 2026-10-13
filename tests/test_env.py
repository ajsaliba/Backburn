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
    # do-nothing: no flights, no crews caught; reward = −value_lost / V_norm (+ bonus if the fire died)
    bonus = env.cfg["reward"]["fire_out_bonus"] if info["fire_out"] else 0.0
    assert info["episode_return"] == pytest.approx(
        -info["value_lost"] / env.cfg["reward"]["value_norm"] + bonus
    )
    assert info["flight_min"] == 0.0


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
