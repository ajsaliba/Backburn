"""Fine-tune Phase 3 pieces (D233, D235): the doctrine baseline's two rules, the supervisor's give-up rule, the atomic
write, and the constant-β anchor. Synthetic observations / tiny models, so the right answer is known."""

import numpy as np
import pytest

from src.agents._finetune import (
    _atomic_write_text,
    _attempt_device,
    _checkpoints_newest_first,
    _continue_log,
    _finished_by,
    _give_up,
    _TimeLimit,
)
from src.contract import FLEET_LAYOUT, MODES, N_SECTORS, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS, Channel, UnitType
from src.env.threat import THREAT_HORIZON_MIN
from src.policies import get_policy

N = 96  # agent grid at W 192: 12 × 12 blocks per sector
U = len(VEC_UNIT_FIELDS)
G = len(VEC_GLOBAL_FIELDS)


def _obs_and_mask(units: dict[int, tuple[float, float]]) -> tuple[dict, np.ndarray]:
    """Main fire at blocks 40–49 (sector 27/28...), every slot present at (row, col) blocks given in `units`."""
    grid = np.zeros((14, N, N), dtype=np.float32)
    grid[Channel.BURNING, 40:50, 40:50] = 1.0
    vec = np.zeros(G + len(FLEET_LAYOUT) * U, dtype=np.float32)
    for slot in range(len(FLEET_LAYOUT)):
        row, col = units.get(slot, (45.0, 45.0))
        vec[G + slot * U + VEC_UNIT_FIELDS.index("available")] = 1.0
        vec[G + slot * U + 1] = col / N  # x
        vec[G + slot * U + 2] = row / N  # y
    mask = np.ones(sum(N_SECTORS + len(MODES[t]) for t in FLEET_LAYOUT), dtype=bool)
    return {"grid": grid, "vec": vec}, mask


def _slots(unit_type: UnitType) -> list[int]:
    return [s for s, t in enumerate(FLEET_LAYOUT) if t == unit_type]


def test_doctrine_equals_nearest_with_one_fire_and_no_village():
    obs, mask = _obs_and_mask({})
    fleet, rng = list(FLEET_LAYOUT), np.random.default_rng(0)
    assert np.array_equal(
        get_policy("doctrine")(obs, mask, fleet, rng), get_policy("nearest")(obs, mask, fleet, rng)
    )


def test_doctrine_sends_the_closest_engine_to_a_new_fire():
    engines = _slots(UnitType.ENGINE)
    near_spot = engines[1]
    obs, mask = _obs_and_mask(
        {near_spot: (8.0, 20.0)}
    )  # this engine is closer to the main fire than to the spot...
    obs["grid"][Channel.BURNING, 5:7, 5:7] = 1.0  # ...but the spot fire (sector 0) gets the closest engine
    for s in engines:
        if s != near_spot:
            obs["vec"][G + s * U + 1], obs["vec"][G + s * U + 2] = (
                60 / N,
                60 / N,
            )  # the others far from the spot
    action = get_policy("doctrine")(obs, mask, list(FLEET_LAYOUT), np.random.default_rng(0))
    assert action[2 * near_spot] == 0  # sector of blocks 5–6
    assert sum(action[2 * s] == 0 for s in engines) == 1  # one engine only


def test_doctrine_guards_a_village_the_fire_reaches_within_30_min():
    obs, mask = _obs_and_mask({})
    grid = obs["grid"]
    grid[Channel.VALUE, 52:54, 44:46] = 0.83  # village just south of the fire
    grid[Channel.THREAT, 52:54, 44:46] = 1.0 - 20.0 / THREAT_HORIZON_MIN  # fire there in 20 min
    action = get_policy("doctrine")(obs, mask, list(FLEET_LAYOUT), np.random.default_rng(0))
    side = (49 // 12) * 8 + 44 // 12  # sector of the burning block nearest the village (row 49, col 44/45)
    assert any(action[2 * s] == side for s in _slots(UnitType.ENGINE))
    assert any(action[2 * s] == side for s in _slots(UnitType.HELI))
    grid[Channel.THREAT, 52:54, 44:46] = 1.0 - 90.0 / THREAT_HORIZON_MIN  # 90 min away: no guard
    nearest = get_policy("nearest")(obs, mask, list(FLEET_LAYOUT), np.random.default_rng(0))
    assert np.array_equal(
        get_policy("doctrine")(obs, mask, list(FLEET_LAYOUT), np.random.default_rng(0)), nearest
    )


def test_supervisor_gives_up_after_max_restarts_or_two_crashes_close_together():
    sup = {"max_restarts": 5, "crash_window_min": 10}
    assert _give_up([0.0], 0, sup) is None
    assert _give_up([0.0, 700.0], 1, sup) is None  # 11.7 min apart: bad luck, restart
    assert "two crashes" in _give_up([0.0, 500.0], 1, sup)  # 8.3 min apart: a crash loop
    assert "restarts" in _give_up([0.0, 7000.0], 5, sup)


def test_learner_device_falls_back_to_cpu_after_a_cuda_attempt_that_did_not_finish():
    """D240: CUDA while every CUDA attempt finished; after a crash or a cut-off (reboot, bluescreen) the CPU."""
    assert _attempt_device([], "cuda") == "cuda"
    assert _attempt_device([], "cpu") == "cpu"
    assert _attempt_device([{"device": "cuda", "outcome": "finished"}], "cuda") == "cuda"
    assert _attempt_device([{"device": "cuda", "outcome": "crashed"}], "cuda") == "cpu"
    cut = {"device": "cuda", "outcome": "interrupted (no end recorded: machine stopped, rebooted or ...)"}
    assert _attempt_device([cut], "cuda") == "cpu"
    assert _attempt_device([{"device": "cpu", "outcome": "crashed"}], "cuda") == "cuda"  # a CPU crash is not the GPU


def test_atomic_write_leaves_no_temporary_file(tmp_path):
    target = tmp_path / "resume.json"
    _atomic_write_text(target, "{}")
    _atomic_write_text(target, '{"n": 1}')
    assert target.read_text(encoding="utf-8") == '{"n": 1}'
    assert [p.name for p in tmp_path.iterdir()] == ["resume.json"]


def test_attempt_that_wrote_done_json_counts_as_finished_even_if_it_then_crashed(tmp_path):
    # crash test 2026-12-05: the child wrote done.json, then died at shutdown (0xC0000005); no restart is needed
    assert not _finished_by(tmp_path, 1)
    (tmp_path / "done.json").write_text('{"attempt": 2}', encoding="utf-8")
    assert _finished_by(tmp_path, 2)
    assert not _finished_by(tmp_path, 3)  # a done.json left by an earlier attempt does not finish a later one


def test_resume_tries_the_named_checkpoint_first_then_older_ones(tmp_path):
    ck = tmp_path / "checkpoints"
    ck.mkdir()
    for n in (2560, 12800, 7680):
        (ck / f"ft_{n}.zip").write_bytes(b"x")
    (ck / "ft_15360.tmp.zip").write_bytes(b"x")  # a save cut off before its rename is never used
    order = [p.name for p in _checkpoints_newest_first(tmp_path, "checkpoints/ft_7680.zip")]
    assert order == ["ft_7680.zip", "ft_12800.zip", "ft_2560.zip"]


def test_supervisor_after_a_reboot_keeps_old_attempts_and_marks_the_cut_one(tmp_path):
    assert _continue_log(tmp_path) == {"run": tmp_path.name, "attempts": [], "gave_up": None}
    (tmp_path / "restarts.json").write_text(
        '{"run": "r", "attempts": [{"attempt": 1, "outcome": "crashed"}, {"attempt": 2}], "gave_up": null}',
        encoding="utf-8",
    )
    log = _continue_log(tmp_path)
    assert [a["attempt"] for a in log["attempts"]] == [1, 2]
    assert log["attempts"][0]["outcome"] == "crashed"
    assert log["attempts"][1]["outcome"].startswith("interrupted")


def test_time_limit_counts_the_active_time_of_earlier_attempts():
    pytest.importorskip("stable_baselines3")

    class Clock:
        t = 0.0

        def active_s(self):
            return self.t

    clock = Clock()
    limit = _TimeLimit(3600.0, clock, offset_s=3000.0)  # 50 min already done before the restart
    clock.t = 500.0
    assert limit._on_step() and not limit.hit
    clock.t = 600.0
    assert not limit._on_step() and limit.hit
    assert _TimeLimit(None, clock, 0.0)._on_step()  # no limit


def test_finetune_anchor_keeps_beta_constant_and_can_use_another_policy(tmp_path):
    torch = pytest.importorskip("torch")
    from src.agents import train as train_module
    from src.config import read_config_file

    tcfg = train_module._apply_smoke(read_config_file("training"))
    tcfg["env"].update(n_envs=1, map_source="synthetic", device="cpu")
    venv = train_module._make_venv(tcfg["curriculum"][0]["env_overrides"], 1, "synthetic", seed=0)
    model = train_module._build_model(venv, tcfg, seed=0, run_dir=tmp_path)
    other = train_module._build_model(venv, tcfg, seed=1, run_dir=tmp_path)
    model._set_bc_anchor(0.1, -1, reference=other.policy)
    for n in (0, 10**6, 10**9):
        model.num_timesteps = n
        assert model._bc_kl_coef() == pytest.approx(0.1)
    obs_t, _ = model.policy.obs_to_tensor(venv.reset())
    masks = torch.as_tensor(np.stack(venv.env_method("action_masks")))
    dist = model.policy.get_distribution(obs_t, action_masks=masks)
    assert float(model._bc_kl(dist, obs_t, masks).detach()) > 0.0  # another policy: KL is not zero
    venv.close()
