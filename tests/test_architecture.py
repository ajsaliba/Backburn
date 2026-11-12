"""The code follows the declared architecture (D163–D165): dependency rule, unit registry, policy registry."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from gymnasium import spaces

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_architecture  # noqa: E402

from src.agents.policy import model_policy  # noqa: E402
from src.contract import ACTION_NVEC, FLEET_LAYOUT, MODES, N_CHANNELS, N_SLOTS, UnitType, vec_size  # noqa: E402
from src.policies import POLICIES, get_policy, policy_names, register  # noqa: E402
from src.units.registry import UNIT_CLASSES, build_unit, check_registry  # noqa: E402


# ------------------------------------------------------------------ dependency rule (D165)
def test_imports_follow_the_declared_dependencies():
    assert check_architecture.problems() == []


def test_a_dependency_cycle_is_reported():
    assert check_architecture.cycle({"a": ["b"], "b": ["c"], "c": ["a"]}) == ["a", "b", "c", "a"]
    assert check_architecture.cycle({"a": ["b", "c"], "b": ["c"], "c": []}) is None


def test_imports_inside_functions_are_seen(tmp_path):
    file = tmp_path / "m.py"
    file.write_text("def f():\n    from src.env import fleet\n    import src.config\n", encoding="utf-8")
    assert check_architecture.imported_modules(file) == {"src.env", "src.env.fleet", "src.config"}


# ------------------------------------------------------------------ unit registry (D163)
def test_every_contract_unit_type_has_a_registered_script():
    assert check_registry() == []
    assert set(UNIT_CLASSES) == set(MODES)


def test_no_unit_class_is_named_outside_the_unit_scripts():
    """The env, observation, recorder and evaluation harness ask the unit; they never import a unit class."""
    root = Path(__file__).resolve().parents[1] / "src"
    classes = {f"src.units.{m}" for m in ("crew", "drone", "engine", "handcrew", "helicopter")}
    for name in (
        "env/wildfire_env.py",
        "env/observation.py",
        "env/recorder.py",
        "eval/run_set.py",
        "server/live.py",
    ):
        assert not check_architecture.imported_modules(root / name) & classes, name


def test_build_unit_gives_each_type_its_class_config_and_home():
    from src.config import load_config

    units_cfg = load_config()["units"]
    homes = {"station": (10.0, 20.0), "heli_base": (-500.0, 900.0)}
    for unit_type, cls in UNIT_CLASSES.items():
        unit = build_unit(unit_type, 0, 1, units_cfg, 5.0, homes)
        assert type(unit) is cls and unit.cfg is units_cfg[cls.config_key]
        assert (unit.x, unit.y) == homes[cls.home]
        assert unit.allowed_modes(night=False).shape == (len(MODES[unit_type]),)


def test_stand_down_masks_come_from_the_unit():
    from src.config import load_config

    units_cfg = load_config()["units"]
    homes = {"station": (10.0, 20.0), "heli_base": (10.0, 20.0)}
    heli = build_unit(UnitType.HELI, 0, 1, units_cfg, 0.0, homes)
    assert heli.allowed_modes(night=False).all()
    assert heli.allowed_modes(night=True).tolist() == [False, False, True]  # HOLD only after dark
    engine = build_unit(UnitType.ENGINE, 3, 1, units_cfg, 0.0, homes)
    assert engine.allowed_modes(night=True).all()  # ground crews work at night
    engine.injured = True
    assert engine.allowed_modes(night=False).tolist() == [
        False,
        False,
        False,
        True,
    ]  # RETREAT only once caught


# ------------------------------------------------------------------ policy registry (D164)
def test_baselines_are_registered_in_order_and_found_by_name():
    assert policy_names()[:4] == ["do_nothing", "random", "nearest", "line_ahead"]
    assert get_policy("nearest") is POLICIES["nearest"]


def test_unknown_policy_and_double_registration_are_errors():
    with pytest.raises(ValueError, match="unknown policy"):
        get_policy("no_such_policy")
    with pytest.raises(ValueError, match="unknown policy"):
        get_policy("nope:some/path")  # an unknown loader is not silently accepted
    with pytest.raises(ValueError, match="already registered"):
        register("nearest")(lambda obs, mask, fleet, rng: None)


class _FakeModel:
    """Stands in for a trained SB3 model: remembers what it was given and returns one fixed action."""

    def __init__(self, compact: bool):
        keys = ["grid_bin", "grid_frac", "vec"] if compact else ["grid", "vec"]
        self.observation_space = spaces.Dict({k: spaces.Box(0, 1, (1,)) for k in keys})
        self.seen: dict = {}

    def predict(self, obs, action_masks=None, deterministic=False):
        self.seen = {"keys": sorted(obs), "mask": action_masks, "deterministic": deterministic}
        return np.zeros((1, len(ACTION_NVEC)), dtype=np.int32), None


@pytest.mark.parametrize("compact", [False, True])
def test_a_trained_model_plays_through_the_policy_interface(compact):
    model = _FakeModel(compact)
    obs = {
        "grid": np.zeros((N_CHANNELS, 8, 8), dtype=np.float32),
        "vec": np.zeros(vec_size(N_SLOTS), dtype=np.float32),
    }
    mask = np.ones(int(np.sum(ACTION_NVEC)), dtype=bool)
    action = model_policy(model)(obs, mask, FLEET_LAYOUT, np.random.default_rng(0))
    assert action.shape == (len(ACTION_NVEC),) and action.dtype == np.int64
    assert model.seen["keys"] == (["grid_bin", "grid_frac", "vec"] if compact else ["grid", "vec"])
    assert model.seen["mask"] is mask and model.seen["deterministic"] is True
