"""COMMANDER (src/agents, D207): network shapes, behaviour cloning, PPO plumbing and the trained-model loader.

Skipped when the `rl` extra (PyTorch, Stable-Baselines3, sb3-contrib) is not installed: `uv sync --extra rl`.
The pipeline test uses the small synthetic map and one in-process env, so it runs in well under a minute.
"""

from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("sb3_contrib")

from src.agents import bc as bc_module  # noqa: E402
from src.agents import train as train_module  # noqa: E402
from src.agents.bc import _allowed, _discounted_returns, _fit, _split_holdout, clone, collect_demonstrations  # noqa: E402
from src.agents.loader import load_policy  # noqa: E402
from src.agents.network import SectorCNN  # noqa: E402
from src.config import load_config, read_config_file  # noqa: E402
from src.contract import ACTION_NVEC, GAMMA, N_SECTORS  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.policies import get_policy  # noqa: E402


def _tiny_config() -> dict:
    """configs/training.yaml shrunk by its own `smoke` block, on one synthetic in-process env."""
    tcfg = train_module._apply_smoke(read_config_file("training"))
    tcfg["env"].update(n_envs=1, map_source="synthetic", device="cpu")
    return tcfg


def test_sector_cnn_gives_one_feature_cell_per_action_sector():
    space = WildfireEnv(map_source="synthetic").observation_space
    net = SectorCNN(space, conv_channels=4, sector_channels=6, grid_features=32, vec_features=8)
    sector_conv = net.grid_net[2]
    side = space["grid"].shape[1]
    assert sector_conv.kernel_size == sector_conv.stride == (side // 8, side // 8)
    grid = torch.zeros((2, *space["grid"].shape))
    assert net.grid_net[:4](grid).shape == (2, 6, 8, 8)  # 8 × 8 = the 64 sectors of the action
    assert 8 * 8 == N_SECTORS
    out = net({"grid": grid, "vec": torch.zeros((2, space["vec"].shape[0]))})
    assert out.shape == (2, net.features_dim) == (2, 40)


def test_order_map_marks_each_present_units_current_sector_and_nothing_for_absent_slots():
    """D209: slot k's channel has a single 1 at the sector its unit is ordered to (read back from the env's units)."""
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=2)
    rng = np.random.default_rng(0)
    obs = env.step(get_policy("nearest")(obs, env.action_masks(), env.fleet, rng))[0]  # real, varied orders
    net = SectorCNN(
        env.observation_space, conv_channels=4, sector_channels=6, grid_features=32, vec_features=8
    )
    order_map = net._order_map(torch.as_tensor(obs["vec"])[None])[0]  # [13, 8, 8]
    assert order_map.shape == (len(env.slot_units), 8, 8)
    for slot, unit in enumerate(env.slot_units):
        flat = order_map[slot].flatten()
        if unit is None:
            assert flat.sum() == 0  # absent slot: empty channel
        else:
            assert (
                flat.sum() == 1 and int(flat.argmax()) == unit.order_sector
            )  # sector id is row-major, like the map
    out = net({"grid": torch.as_tensor(obs["grid"])[None], "vec": torch.as_tensor(obs["vec"])[None]})
    assert out.shape == (1, net.features_dim)


def test_keep_bonus_adds_the_slot_weight_only_at_each_present_units_current_sector(tmp_path):
    """D209: logit bonus = w_slot at (slot's sector logits start + current sector), zero everywhere else."""
    tcfg = _tiny_config()
    venv = train_module._make_venv(tcfg["curriculum"][0]["env_overrides"], 1, "synthetic", seed=4)
    model = train_module._build_model(venv, tcfg, seed=0, run_dir=tmp_path)
    policy = model.policy
    assert torch.allclose(policy._keep_weight, torch.full((13,), tcfg["network"]["keep_bonus_init"]))
    assert any(p is policy._keep_weight for p in policy.optimizer.param_groups[0]["params"])  # it is trained
    obs = venv.reset()
    vec = torch.as_tensor(obs["vec"])
    bonus = policy._keep_bonus({"vec": vec})[0]
    starts = np.concatenate([[0], np.cumsum(ACTION_NVEC)[:-1]])[
        0::2
    ]  # first logit of every slot's sector dim
    expected = torch.zeros(sum(ACTION_NVEC))
    for slot, unit in enumerate(venv.get_attr("slot_units")[0]):
        if unit is not None:
            expected[starts[slot] + unit.order_sector] = policy._keep_weight[slot]
    assert torch.allclose(bonus, expected)
    venv.close()


def test_discounted_returns_use_the_contract_gamma():
    assert _discounted_returns([1.0, 0.0, -2.0]) == pytest.approx([1.0 - 2.0 * GAMMA**2, -2.0 * GAMMA, -2.0])


def test_a_masked_teacher_action_is_recognised():
    nvec = np.array([3, 2])
    mask = np.array([True, False, True, True, False])  # dim 0: {0, 2} allowed; dim 1: {0} allowed
    assert _allowed(np.array([2, 0]), mask, nvec)
    assert not _allowed(np.array([1, 0]), mask, nvec)
    assert not _allowed(np.array([0, 1]), mask, nvec)


def test_clone_collect_learn_save_and_reload_as_a_policy(tmp_path):
    """The whole recipe at toy size: demonstrations → BC (losses fall) → PPO steps → model.zip → get_policy-style use."""
    tcfg = _tiny_config()
    stage = tcfg["curriculum"][0]
    venv = train_module._make_venv(stage["env_overrides"], 1, "synthetic", seed=0)
    model = train_module._build_model(venv, tcfg, seed=0, run_dir=tmp_path)

    demos = collect_demonstrations(venv, get_policy("nearest"), n_samples=24, seed=0)
    assert demos["grid"].dtype == np.uint8 and demos["action"].shape == (24, len(ACTION_NVEC))
    assert demos["teacher_invalid"] == 0  # the rule respects the masks
    history = clone(model, demos, epochs=6, batch_size=8, learning_rate=1e-3, value_coef=0.5, seed=0)
    assert np.isfinite([h["actor_loss"] for h in history]).all()
    assert history[-1]["actor_loss"] < history[0]["actor_loss"]  # it learns to copy the teacher

    audit = train_module._MaskAudit()
    model.learn(32, callback=audit)
    assert audit.checked >= 32 and audit.violations == 0  # MaskablePPO never picks a masked order
    model.lr_schedule = train_module._RunLinearSchedule(1e-4, 0.1, call_total=64, run_total=64)
    model.learn(
        32, callback=train_module._EpisodeStats(), reset_num_timesteps=False
    )  # schedule + outcome logging
    model.save(tmp_path / "model")  # the schedule object must pickle into model.zip
    with pytest.raises(ValueError, match="model_meta.json"):
        load_policy(str(tmp_path / "model"))  # D223: no metadata = trained before contract v3 → refused
    train_module._write_model_meta(tmp_path, load_config(), venv)
    venv.close()

    check = train_module._reload_check(
        model, tmp_path / "model.zip", stage["env_overrides"], "synthetic", seed=1, n_decisions=3
    )
    assert check["same_weights"] and check["same_actions"]

    policy = load_policy(str(tmp_path / "model"))
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=3)
    mask = env.action_masks()
    action = policy(obs, mask, env.fleet, np.random.default_rng(0))
    assert action.dtype == np.int64 and action.shape == (len(ACTION_NVEC),)
    assert _allowed(action, mask, np.asarray(ACTION_NVEC))


def test_learner_scales_rewards_and_gives_actor_and_critic_their_own_relu_networks(tmp_path):
    """D208: rewards × reward_scale (a positive constant), separate CNNs, ReLU heads (tanh saturated on the CNN)."""
    tcfg = _tiny_config()
    overrides = tcfg["curriculum"][0]["env_overrides"]
    plain = train_module._make_venv(overrides, 1, "synthetic", seed=5)
    scaled = train_module._make_venv(overrides, 1, "synthetic", seed=5, reward_scale=0.05)
    plain.reset(), scaled.reset()
    action = np.zeros((1, len(ACTION_NVEC)), dtype=np.int64)  # sector 0, first mode for every slot
    for _ in range(3):
        r_plain, r_scaled = plain.step(action)[1], scaled.step(action)[1]
        assert r_scaled == pytest.approx(0.05 * r_plain)  # same episode, same reward × 0.05
    plain.close()
    with pytest.raises(ValueError, match="reward_scale"):
        train_module._ScaleReward(scaled, 0.0)  # zero or negative would change (or erase) what is optimised

    assert read_config_file("training")["ppo"]["reward_scale"] == "auto"  # D223: measured from rollouts
    model = train_module._build_model(scaled, tcfg, seed=0, run_dir=tmp_path)
    policy = model.policy
    assert not policy.share_features_extractor
    assert policy.pi_features_extractor is not policy.vf_features_extractor
    assert any(isinstance(m, torch.nn.ReLU) for m in policy.mlp_extractor.policy_net.modules())
    assert not any(isinstance(m, torch.nn.Tanh) for m in policy.mlp_extractor.modules())
    scaled.close()


def test_bc_early_stopping_keeps_the_best_epoch_on_held_out_episodes(tmp_path):
    """D208: the tail (last episodes) is held out; BC ends with the weights of the lowest held-out actor loss."""
    tcfg = _tiny_config()
    venv = train_module._make_venv(tcfg["curriculum"][0]["env_overrides"], 1, "synthetic", seed=0)
    model = train_module._build_model(venv, tcfg, seed=0, run_dir=tmp_path)
    demos = collect_demonstrations(venv, get_policy("nearest"), n_samples=30, seed=0)
    venv.close()
    fit_on, held = _split_holdout(demos, 0.2)
    assert len(fit_on["ret"]) == 24 and len(held["ret"]) == 6
    assert np.array_equal(held["action"], demos["action"][24:])  # the LAST samples = the last episodes

    history = _fit(
        model, fit_on, held, 5, 8, 1e-2, 0.5, 0
    )  # high lr: the held-out loss is unlikely to fall steadily
    best = [row for row in history if row.get("best")]
    assert len(best) == 1 and best[0]["held_out_actor_loss"] == min(r["held_out_actor_loss"] for r in history)
    assert all(0.0 <= row["agree_dim"] <= 1.0 for row in history)
    loss_now = bc_module._held_out_actor_loss(model.policy, held, 8, model.device)
    assert loss_now == pytest.approx(
        best[0]["held_out_actor_loss"], rel=1e-5
    )  # the best weights were restored


def test_learning_rate_decays_once_over_the_whole_run_not_per_stage():
    # Stage 1: 100 decisions, stage 2: 300 decisions, run 400. SB3 restarts `progress` at 1 in every learn() call.
    stage1 = train_module._RunLinearSchedule(1.0, 0.1, call_total=100, run_total=400)
    stage2 = train_module._RunLinearSchedule(1.0, 0.1, call_total=400, run_total=400)
    assert stage1(1.0) == pytest.approx(1.0)
    assert stage1(0.0) == pytest.approx(stage2(0.75))  # end of stage 1 = start of stage 2 (100 of 400 done)
    assert stage2(0.0) == pytest.approx(0.1)  # end of the run: lr_final_fraction of the start value
    assert stage2(-0.1) == pytest.approx(0.1)  # a last rollout past the budget never goes below the floor


def test_the_committed_budget_plans_three_days_of_decisions_split_by_stage_share():
    """D210: 72 h × 3600 × decisions_per_s, split by `share`; the smoke run keeps its own tiny stages."""
    tcfg = read_config_file("training")
    plan = train_module._plan_stages(tcfg)
    budget = tcfg["budget"]
    total = budget["hours"] * 3600 * budget["decisions_per_s"]
    assert budget["hours"] == 72
    assert sum(stage["decisions"] for stage in plan) == pytest.approx(total, abs=len(plan))
    assert [stage["name"] for stage in plan][-1] == "full" and plan[-1][
        "decisions"
    ] > total / 2  # mostly the real mix
    assert "decisions" not in tcfg["curriculum"][0]  # planning does not edit the loaded config in place
    smoke = train_module._plan_stages(train_module._apply_smoke(tcfg))
    assert {stage["decisions"] for stage in smoke} == {tcfg["smoke"]["decisions_per_stage"]}
    bad = {**tcfg, "curriculum": [{**s, "share": 0.5} for s in tcfg["curriculum"]]}
    with pytest.raises(ValueError, match="sum to 1"):
        train_module._plan_stages(bad)


def test_the_wall_clock_deadline_stops_learning_and_is_reported():
    late, early = train_module._Deadline(deadline=0.0), train_module._Deadline(deadline=float("inf"))
    assert late._on_step() is False and late.hit  # past the budget: SB3 ends learn()
    assert early._on_step() is True and not early.hit


def test_a_misspelt_curriculum_override_stops_the_run_before_it_starts():
    base = {"scenario": {"wind": {"speed_mps": [2.0, 12.0]}}}
    train_module._check_overrides(base, {"scenario": {"wind": {"speed_mps": [2.0, 6.0]}}})
    with pytest.raises(KeyError, match="scenario.wind.sped_mps"):
        train_module._check_overrides(base, {"scenario": {"wind": {"sped_mps": [2.0, 6.0]}}})
    for stage in read_config_file("training")["curriculum"]:  # the committed curriculum only names real keys
        train_module._check_overrides(train_module.load_config(), stage["env_overrides"])


def test_n_envs_auto_leaves_cpus_for_the_learner(monkeypatch):
    monkeypatch.setattr(train_module.os, "cpu_count", lambda: 12)
    auto = {"n_envs": "auto", "reserve_cpus": 2, "max_envs": 12}
    assert train_module._resolve_n_envs(auto) == 10
    assert train_module._resolve_n_envs({**auto, "reserve_cpus": 20}) == 1
    monkeypatch.setattr(train_module.os, "cpu_count", lambda: 20)
    assert train_module._resolve_n_envs(auto) == 12  # memory cap on a 20-thread laptop
    assert train_module._resolve_n_envs({**auto, "n_envs": 4}) == 4


def test_reward_scale_is_measured_so_returns_to_go_have_the_target_std(tmp_path):
    """D223: scale = target std / std of the teacher's return-to-go; applied to the wrapper and the BC targets."""
    venv = train_module._make_venv({}, 1, "synthetic", seed=0)
    demos = collect_demonstrations(venv, get_policy("nearest"), n_samples=40, seed=0)
    std = float(np.std(demos["ret"]))
    scale = train_module._measured_scale(demos["ret"], 1.0)
    train_module._apply_scale(venv, demos, scale, tmp_path, "test", std)
    assert np.std(demos["ret"]) == pytest.approx(1.0, rel=1e-4)
    assert venv._scale == pytest.approx(scale) and (tmp_path / "reward_scale.json").exists()
    assert train_module._measured_scale(np.zeros(5), 1.0) == 1.0  # degenerate: keep the env units
    venv.close()


def test_loader_refuses_another_contract_version(tmp_path):
    """D223: model_meta.json with another contract version → refused with a clear message."""
    import json

    from src.agents.loader import _check_contract

    (tmp_path / "model_meta.json").write_text(json.dumps({"contract_version": 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="contract v2"):
        _check_contract(tmp_path / "model.zip", None)


def test_eval_specs_never_use_a_test_set_and_spread_over_the_set():
    """D223: evaluation during training reads the frozen val-v2 set only."""
    specs = train_module._eval_specs({"set": "val_v2", "scenarios": 12})
    assert len(specs) == 12 and len({s["id"] for s in specs}) == 12
    with pytest.raises(ValueError, match="test"):
        train_module._eval_specs({"set": "test_v2", "scenarios": 3})


def test_abstract_mdp_bands_value_iteration_and_table_policy(tmp_path):
    """D224: bands read from the observation; VI on a two-state counted model; a saved table plays like a rule."""
    from src.agents import _mdp

    m = read_config_file("training")["mdp"]
    env = WildfireEnv(map_source="synthetic")
    obs, _ = env.reset(seed=1)
    s = _mdp._state(obs, m)
    assert 0 <= s < _mdp._n_states(m) == 405
    # model: state 0, action 0 → terminal, reward −1; action 1 → back to state 0, reward −0.1: Q(0,1) = −0.1 + 0.99·V(0)
    counts, rsum = np.zeros((1, 2, 2)), np.zeros((1, 2))
    counts[0, 0, 1], rsum[0, 0] = 1, -1.0
    counts[0, 1, 0], rsum[0, 1] = 1, -0.1
    v, q, _ = _mdp._value_iteration(counts, rsum, 0.99, 1e-10)
    assert (
        q[0, 0] == pytest.approx(-1.0)
        and q[0, 1] == pytest.approx(-0.1 + 0.99 * -1.0)
        and _mdp._greedy(q) == [0]
    )
    q_all = np.zeros((_mdp._n_states(m), len(m["strategies"])))
    q_all[:, 4] = 1.0  # do_nothing everywhere
    _mdp._save_table(tmp_path / "t.json", "test", m, q_all, {})
    policy = load_policy(str(tmp_path / "t.json"))
    mask, rng = env.action_masks(), np.random.default_rng(0)
    assert np.array_equal(
        policy(obs, mask, env.fleet, rng), get_policy("do_nothing")(obs, mask, env.fleet, rng)
    )


def test_bc_kl_penalty_is_zero_at_the_clone_anneals_to_zero_and_is_not_saved(tmp_path):
    """D226: β · KL(π_θ ‖ π_BC); KL = 0 for the policy's own copy, β falls linearly to 0, model.zip stays plain."""
    tcfg = _tiny_config()
    stage = tcfg["curriculum"][0]
    venv = train_module._make_venv(stage["env_overrides"], 1, "synthetic", seed=0)
    model = train_module._build_model(venv, tcfg, seed=0, run_dir=tmp_path)
    model._set_bc_anchor(0.5, until_decisions=100)
    assert all(not p.requires_grad for p in model._bc_ref.parameters())  # π_BC is frozen
    obs = venv.reset()
    obs_t, _ = model.policy.obs_to_tensor(obs)
    masks = torch.as_tensor(np.stack(venv.env_method("action_masks")))
    dist = model.policy.get_distribution(obs_t, action_masks=masks)
    assert float(model._bc_kl(dist, obs_t, masks).detach()) == pytest.approx(0.0, abs=1e-6)
    assert model._bc_kl_coef() == pytest.approx(0.5)
    model.num_timesteps = 50
    assert model._bc_kl_coef() == pytest.approx(0.25)
    model.num_timesteps = 150
    assert model._bc_kl_coef() == 0.0
    model.num_timesteps = 0
    model.learn(16)  # an update with the KL term in the loss runs
    model.save(tmp_path / "model")
    venv.close()
    from sb3_contrib import MaskablePPO

    reloaded = MaskablePPO.load(tmp_path / "model.zip", device="cpu")
    assert getattr(reloaded, "_bc_ref", None) is None  # the frozen reference never goes into model.zip
