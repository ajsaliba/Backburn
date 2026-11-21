"""The code follows the declared architecture (D163–D165): dependency rule, unit registry, policy registry."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_architecture  # noqa: E402

import src.policies  # noqa: E402
from src.contract import ACTION_NVEC, FLEET_LAYOUT, MODES, N_CHANNELS, N_SLOTS, UnitType, vec_size  # noqa: E402
from src.policies import POLICIES, get_policy, policy_names, register  # noqa: E402
from src.units.registry import UNIT_CLASSES, build_unit, check_registry  # noqa: E402


# ------------------------------------------------------------------ dependency rule (D165)
def test_imports_follow_the_declared_dependencies():
    assert check_architecture.problems() == []


def test_a_planned_component_must_drop_the_flag_once_it_holds_code(tmp_path, monkeypatch):
    """The training slot (D168) holds only a docstring `__init__.py`; the first real module ends the "planned" state."""
    slot = tmp_path / "slot"
    slot.mkdir()
    (slot / "__init__.py").write_text('"""docstring only"""\n', encoding="utf-8")
    monkeypatch.setattr(check_architecture, "ROOT", tmp_path)
    assert not check_architecture.has_code({"paths": ["slot"]})
    (slot / "train.py").write_text("x = 1\n", encoding="utf-8")
    assert check_architecture.has_code({"paths": ["slot"]})


def test_the_training_component_is_built_inside_its_declared_imports():
    """COMMANDER holds the training code (D207; was the empty planned slot of D168), still imports only what the slot
    declared (never units, fire, maps or the baselines), and a trained model re-enters through LOADERS["ppo"]."""
    commander = next(c for c in check_architecture.load() if c["id"] == "commander")
    assert not commander.get("planned") and check_architecture.has_code(commander)
    assert set(commander["depends_on"]) == {"afterburner", "almanac", "arena", "logbook", "pact"}
    assert src.policies.LOADERS["ppo"] == "src.agents.loader:load_policy"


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


LOADED_PATHS: list[str] = []


def load_fake_model(path: str):
    """Stands in for the training component's loader (D168): remembers the path, returns a policy."""
    LOADED_PATHS.append(path)

    def policy(obs, mask, fleet, rng):
        assert mask.dtype == bool and set(obs) == {"grid", "vec"}  # a model sees only what a baseline sees
        return np.zeros(len(ACTION_NVEC), dtype=np.int64)

    return policy


def test_a_trained_model_plugs_in_with_one_loader_line(monkeypatch):
    """The seam the training component uses: one LOADERS entry, then "<prefix>:<path>" works everywhere."""
    monkeypatch.setattr(src.policies, "LOADERS", {"fake": "tests.test_architecture:load_fake_model"})
    monkeypatch.setattr(src.policies, "_loaded", {})
    LOADED_PATHS.clear()
    policy = get_policy("fake:experiments/run/model")
    assert get_policy("fake:experiments/run/model") is policy  # loaded once per process
    assert LOADED_PATHS == ["experiments/run/model"]
    obs = {
        "grid": np.zeros((N_CHANNELS, 8, 8), dtype=np.float32),
        "vec": np.zeros(vec_size(N_SLOTS), dtype=np.float32),
    }
    mask = np.ones(int(np.sum(ACTION_NVEC)), dtype=bool)
    action = policy(obs, mask, FLEET_LAYOUT, np.random.default_rng(0))
    assert action.shape == (len(ACTION_NVEC),) and action.dtype == np.int64
