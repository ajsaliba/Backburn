"""WildfireEnv: Gymnasium API, contract shapes, masks, determinism, reward accounting, data split."""

import dataclasses
import gzip
import json

import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from scripts.check_episode import check_episode
from src.baselines.simple import nearest_flames, run_episode
from src.contract import (
    ACTION_NVEC,
    CELL_STATE_NAMES,
    CONTRACT_VERSION,
    EPISODE_MAX_DECISIONS,
    N_CHANNELS,
    N_SLOTS,
    REWARD_TERMS,
    CellState,
    Channel,
    HeliMode,
    obs_cells,
    vec_size,
)
from src.env.recorder import save_recording
from src.env.wildfire_env import WildfireEnv
from src.policies import get_policy


@pytest.fixture(scope="module")
def env():
    return WildfireEnv(map_source="synthetic")


def test_gymnasium_checker(env):
    check_env(env, skip_render_check=True)


def test_contract_shapes(env):
    obs, info = env.reset(seed=0)
    n = obs_cells(env.n_cells)
    assert obs["grid"].shape == (N_CHANNELS, n, n) and obs["grid"].dtype == np.float32
    assert obs["vec"].shape == (vec_size(N_SLOTS),)  # 13 slots (D100)
    assert list(env.action_space.nvec) == ACTION_NVEC
    assert env.action_masks().shape == (sum(ACTION_NVEC),)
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
    """Phase 5 reward (D216), do-nothing: the step rewards are the sum of their terms, no flights, and the value terms
    charge at least the value of every burned-out cell (villages also lose value to exposure before they burn)."""
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=3)
    v_norm = env.cfg["reward"]["value_norm"]
    charged, done, info = 0.0, False, {}
    while not done:
        obs, r, te, tr, info = env.step(get_policy("do_nothing")(obs, env.action_masks(), env.fleet, None))
        terms = info["reward_terms"]
        assert list(terms) == list(REWARD_TERMS)  # contract v3 (D221): exactly the contract's terms
        assert r == pytest.approx(sum(terms.values()))
        assert terms["heli_flight_min"] == 0.0 and terms["crew_caught"] == 0.0
        charged += -(terms["value_lost"] + terms["village_exposure"]) * v_norm
        done = te or tr
    assert charged >= info["value_lost"] - 1e-6
    assert info["flight_min"] == 0.0


def test_reward_single_divisor_matches_project_examples():
    """contract_v2 scheme (kept for comparison, D216): §5.6 worked examples: one village cell −0.1, one trapped crew −5, fire out +0.5, 10 flight-min −0.01."""
    from src.config import load_config
    from src.env.reward import decision_reward

    rcfg = load_config()["reward"]
    assert decision_reward(100.0, 0.0, 0, False, rcfg)[0] == pytest.approx(-0.1)
    assert decision_reward(0.0, 0.0, 1, False, rcfg)[0] == pytest.approx(-5.0)
    assert decision_reward(0.0, 0.0, 0, True, rcfg)[0] == pytest.approx(0.5)
    assert decision_reward(0.0, 10.0, 0, False, rcfg)[0] == pytest.approx(-0.01)
    assert decision_reward(0.0, 0.0, 0, False, rcfg, escaped=True)[0] == pytest.approx(-10.0)


def test_episode_ends_by_truncation_fire_out_or_escape():
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=5)
    for _ in range(EPISODE_MAX_DECISIONS):
        obs, r, term, trunc, info = env.step(
            get_policy("do_nothing")(obs, env.action_masks(), env.fleet, None)
        )
        if term or trunc:
            break
    assert term or trunc
    assert term == (info["fire_out"] or info["escaped"])
    assert trunc == (env.t >= 360 and not term)


def test_fire_holding_the_window_border_escapes():
    """Contract v2 + G5 (D152): >= `escape.border_cells` border cells burned, the first >= `escape.hold_min` min ago, and
    the border still burning = initial attack failed → terminated, info["escaped"], escape penalty, an 'escape' event,
    no fire-out bonus. Ends in the minute the rule is met, not at the end of the decision."""
    env = WildfireEnv(map_source="synthetic", record=True, config_overrides={"fire": {"burn_minutes": {
        "grass": 600, "shrub": 600, "forest": 600, "village": 600}}})  # fmt: skip
    obs, _ = env.reset(seed=5)
    rule = env.cfg["scenario"]["escape"]
    _, cols = np.nonzero(env.window.burnable[0:1, :])
    env.fire.ignite(
        np.zeros(rule["border_cells"], dtype=int), cols[: rule["border_cells"]]
    )  # on the top border
    term = trunc = False
    while not (term or trunc):
        obs, r, term, trunc, info = env.step(
            get_policy("do_nothing")(obs, env.action_masks(), env.fleet, None)
        )
    assert term and not trunc and info["escaped"]
    # Phase 5 (D216): the escape penalty is at least 2 × the value lost so far (and the projected path's value)
    factor = env.cfg["reward"]["phase5"]["escape_burned_factor"]
    assert info["reward_terms"]["escape"] <= -factor * env._p5_lost / env.cfg["reward"]["value_norm"] + 1e-12
    # D225: and at least 3 × the burn-on estimate (value the fire still reaches before the 6 h limit)
    ahead = np.isin(env.fire.state, [CellState.UNBURNED, CellState.WET])
    burn_on = env.cfg["reward"]["phase5"]["escape_burn_on_factor"] * env._burn_on_value(ahead)
    assert info["reward_terms"]["escape"] <= -burn_on / env.cfg["reward"]["value_norm"] + 1e-12
    assert info["reward_terms"]["escape"] < 0.0
    assert info["reward_terms"]["fire_out_bonus"] == 0.0
    assert rule["hold_min"] <= env.t < rule["hold_min"] + 5
    assert any(e["type"] == "escape" for f in env.recorder.frames for e in f["events"])


def _border_env():
    env = WildfireEnv(map_source="synthetic")
    env.reset(seed=5)
    env.fire.state[:] = CellState.UNBURNED
    return env, env.cfg["scenario"]["escape"]


def test_one_border_cell_is_not_an_escape():
    """G5: one burning border cell, even for 20 min, is not an escape (it used to end the episode at once)."""
    env, rule = _border_env()
    env.fire.state[0, 50] = CellState.BURNING
    for t in range(21):
        env.t = t
        assert not env._border_burning([])


def test_border_cells_put_out_do_not_count_and_the_hold_time_counts():
    """G5: 3 burning border cells escape only after `hold_min`; put-out border cells (BURNED + extinguished) with no
    border cell burning are no escape."""
    env, rule = _border_env()
    env.fire.state[0, 50 : 50 + rule["border_cells"]] = CellState.BURNING
    env.t = 0
    assert not env._border_burning([])
    env.t = rule["hold_min"]
    assert env._border_burning([])
    env, rule = _border_env()
    env.fire.state[0, 50 : 50 + rule["border_cells"]] = CellState.BURNED
    env.fire.extinguished[0, 50 : 50 + rule["border_cells"]] = True
    env.t = 0
    env._border_burning([])
    env.t = 30
    assert not env._border_burning([])


def test_test_tiles_are_never_used_for_training():
    train = WildfireEnv(map_source="auto", split="train")
    test = WildfireEnv(map_source="auto", split="test")
    train_ids = {t.tile_id for t in train.tiles}
    test_ids = {t.tile_id for t in test.tiles}
    assert train_ids.isdisjoint(test_ids)
    if "damour_test" in test_ids:
        assert "damour_test" not in train_ids


def test_partial_observability_hides_unseen_cells():
    env = WildfireEnv(map_source="synthetic", config_overrides={"scenario": {"obs_mode": "drone"}})
    obs, _ = env.reset(seed=1)
    obs, *_ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, np.random.default_rng(0)))
    assert obs["grid"][Channel.SEEN].mean() < 1.0


def test_wind_shift_changes_the_wind_and_is_recorded():
    """Wind shift enabled: the wind turns at the scheduled minute and a wind_shift event is recorded."""
    overrides = {
        "scenario": {
            "wind": {"shift": {"enabled": True, "prob": 1.0, "time_min": [7, 8], "delta_deg": [90, 91]}}
        }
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


def test_every_sampled_map_has_exactly_one_fire():
    """D121 (2026-11-03): one ignition per sampled episode, at the window centre, burning at reset."""
    env = WildfireEnv(map_source="synthetic")
    for seed in range(12):
        env.reset(seed=seed)
        assert len(env.scenario.ignitions) == 1 and env.ignition_times == [0]
        ((r, c),) = env.scenario.ignitions
        assert env.fire.state[r, c] == 1


def test_drones_are_masked_to_a_single_option_in_v1():
    """Drones enabled: false → every drone sub-action has exactly one valid mode, channel 12 stays 0."""
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=2)
    masks = env._mode_masks()
    for unit, m in zip(env.slot_units, masks, strict=True):  # 13 slots (D102); absent slots are None
        if unit is not None and unit.unit_type.name == "DRONE":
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
    for i, unit in enumerate(env.units):  # turnout_min: one per present unit, in slot order (D102)
        assert unit.arrive_min == sc.alarm_delay_min + sc.turnout_min[i]
        assert not unit.available(0)
        if unit.unit_type.name == "ENGINE":
            assert (unit.x, unit.y) == pytest.approx(env.station)
        if unit.unit_type.name == "HELI":
            assert (unit.x, unit.y) == pytest.approx(env.heli_base)
            centre = env.size_m / 2  # the window centre (the fire), metres
            assert np.hypot(unit.x - centre, unit.y - centre) == pytest.approx(
                sc.helibase["dist_km"] * 1000, rel=1e-6
            )


def test_cutoff_metrics_are_reported_but_not_in_the_reward():
    """D10 (Q7): at truncation info reports burning_at_cutoff_ha / value_at_risk_at_cutoff; reward excludes it."""
    env = WildfireEnv(map_source="synthetic")
    info = run_episode(env, get_policy("do_nothing"), seed=3)
    assert "burning_at_cutoff_ha" in info and "value_at_risk_at_cutoff" in info
    if not info["fire_out"]:
        assert info["burning_at_cutoff_ha"] > 0
    assert env.cfg["reward"]["count_burning_at_truncation"] is False


def test_recorder_frames_rebuild_the_final_state(tmp_path):
    env = WildfireEnv(map_source="synthetic", record=True, policy_name="nearest")
    run_episode(env, nearest_flames, seed=2)
    map_path, run_path = save_recording(env, tmp_path, "test_run")
    with gzip.open(run_path, "rt", encoding="utf-8") as fh:
        episode = json.load(fh)
    assert episode["contract_version"] == CONTRACT_VERSION
    assert set(episode["header"]) >= {"map_id", "policy", "seed", "config", "start_hour"}
    assert len(episode["frames"]) == env.t + 1
    frame = episode["frames"][3]
    assert set(frame) == {"t", "fire", "units", "events", "wind", "metrics"}  # minute 3: no decision
    assert {"id", "type", "x", "y", "status", "water_L", "order", "path", "reason"} <= set(frame["units"][0])
    # Format v2 (Phase 4g): the whole file passes the schema check the integration CI runs.
    static_size = json.loads(map_path.read_text(encoding="utf-8"))["size"]
    assert check_episode(episode, *static_size) == []
    assert episode["header"]["run_id"] == "test_run" and episode["ending"]["t"] == env.t
    # Replaying the sparse diffs on top of the static map gives the final fire state.
    static = json.loads(map_path.read_text(encoding="utf-8"))
    state = np.where(np.array(static["layers"]["fuel"]) < 0, CELL_STATE_NAMES.index("NONFUEL"), 0)
    for f in episode["frames"]:
        for idx, name in f["fire"]:
            state[idx] = CELL_STATE_NAMES.index(name)
    assert np.array_equal(state, env.fire.state.ravel())


def test_start_hour_option_changes_only_the_clock():
    """reset(options={"start_hour": h}) (D126, daytime demo episodes): same seed → same tile, fire and wind; only
    the start hour differs. A frozen test/val spec keeps its own hour."""
    env = WildfireEnv(map_source="synthetic")
    env.reset(seed=3)
    sampled = env.scenario
    env.reset(seed=3, options={"start_hour": 10.0})
    fixed = env.scenario
    assert fixed.start_hour == 10.0
    assert dataclasses.replace(fixed, start_hour=sampled.start_hour) == sampled
    with pytest.raises(ValueError):
        env.reset(seed=3, options={"start_hour": 24.0})
    with pytest.raises(ValueError):
        WildfireEnv._with_start_hour(sampled, {"spec": {}, "start_hour": 10.0})


# ---------------------------------------------------------------- time limit = truncation (review 2026-10-15, claim 6)
def test_observation_has_no_episode_clock():
    """The 6 h limit may be a truncation (PPO bootstraps) only if the agent cannot see how much episode time is
    left (Pardo et al. 2018, "Time Limits in RL"). Same clock time, weather and units but 3 h more elapsed
    episode time must give the same observation. Time of day and minutes to dark are real-world quantities."""
    env = WildfireEnv(map_source="synthetic")
    env.reset(seed=0)
    for unit in env.units:
        unit.arrive_min = 0.0  # all available in both moments
    env.scenario.start_hour, env.t = 10.0, 0
    early = env._observation()
    env.scenario.start_hour, env.t = 7.0, 180  # also 10:00, but 3 h into the episode
    late = env._observation()
    assert np.array_equal(early["vec"], late["vec"])
    assert np.array_equal(early["grid"], late["grid"])


def test_six_hour_limit_is_a_truncation_not_a_termination():
    """PROJECT.md §5.6: the 6 h step returns truncated=True, terminated=False, so any learner bootstraps the losses
    still to come instead of treating an unfinished fire as free (no learning library needed for this check)."""
    long_burn = {"fire": {"burn_minutes": {"grass": 600, "shrub": 600, "forest": 600, "village": 600}}}
    env = WildfireEnv(config_overrides=long_burn, map_source="synthetic")
    obs, _ = env.reset(seed=0)
    # Contract v2: a fire reaching the border escapes (terminated). Isolate the ignition cell(s) so the fire can
    # neither spread to the border nor go out (cells burn 10 h): only the 6 h limit can end this episode.
    env.fire.state[env.fire.state != CellState.BURNING] = CellState.NONFUEL
    rng = np.random.default_rng(0)
    steps = 0
    while True:
        obs, _, terminated, truncated, _ = env.step(
            get_policy("do_nothing")(obs, env.action_masks(), env.fleet, rng)
        )
        steps += 1
        if terminated or truncated:
            break
    assert steps == EPISODE_MAX_DECISIONS  # the fire never goes out on its own here (cells burn 10 h)
    assert truncated is True and terminated is False


# ---------------------------------------------------------------- no NaN graph weights (review 2026-10-15, claim 7)
def test_graph_weights_are_never_nan(monkeypatch):
    """Threat map and crew routing cut edges with weight ∞; a NaN (e.g. 0 × ∞) would silently corrupt Dijkstra.
    Record every weight array built during a real episode (fire, crews driving, threat map) and check them."""
    import src.env.threat as threat
    import src.units.pathing as pathing

    seen = []
    real = threat.csr_matrix

    def spy(arg, *args, **kwargs):
        if isinstance(arg, tuple):
            seen.append(np.asarray(arg[0], dtype=float))
        return real(arg, *args, **kwargs)

    monkeypatch.setattr(threat, "csr_matrix", spy)
    monkeypatch.setattr(pathing, "csr_matrix", spy)
    # D217: the default winds are gentle now; the strongest training wind keeps the fire (and the graphs) going
    env = WildfireEnv(
        map_source="synthetic", config_overrides={"scenario": {"wind": {"speed_mps": [4.0, 4.44]}}}
    )
    obs, _ = env.reset(seed=1)
    rng = np.random.default_rng(1)
    for _ in range(30):
        obs, _, terminated, truncated, _ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, rng))
        if terminated or truncated:
            break
    assert len(seen) > 10
    assert not any(np.isnan(w).any() for w in seen)


def test_true_north_keeps_the_draws_and_drops_the_rotation():
    """reset(options={"true_north": True}) (D171): same tile, window, wind speed, moisture and hour; no rot90 / mirror."""
    env = WildfireEnv(map_source="synthetic")
    rotated = 0
    for seed in range(8):
        env.reset(seed=seed)
        sc = env.scenario
        env.reset(seed=seed, options={"true_north": True})
        tn = env.scenario
        rotated += bool(sc.k_rot90 or sc.flip)
        assert tn.k_rot90 == 0 and not tn.flip
        assert (tn.tile_id, tn.window_origin, tn.wind_speed_mps, tn.moisture, tn.start_hour) == (
            sc.tile_id, sc.window_origin, sc.wind_speed_mps, sc.moisture, sc.start_hour
        )  # fmt: skip
    assert rotated > 0  # the default really rotates some of them


def test_obs_mode_switch():
    """scenario.obs_mode (D170): full and drone give the same observation shape; anything else is refused."""
    full = WildfireEnv(map_source="synthetic")
    drone = WildfireEnv(map_source="synthetic", config_overrides={"scenario": {"obs_mode": "drone"}})
    assert full.reset(seed=2)[0]["grid"].shape == drone.reset(seed=2)[0]["grid"].shape
    with pytest.raises(ValueError, match="obs_mode"):
        WildfireEnv(map_source="synthetic", config_overrides={"scenario": {"obs_mode": "sensed"}}).reset(
            seed=0
        )
