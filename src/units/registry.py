"""Unit registry: the ONE place that says which script flies or drives each unit type (D163).

Before, the env built units with an `if / elif` chain on the type and tested classes (`isinstance`) in six files, so
adding or changing a unit type meant editing the env, the observation, the recorder and the evaluation. Now:

    contract.UnitType  ──►  UNIT_CLASSES[type]  ──►  cls.create(slot, n, units_cfg, leave_min, home_xy)

and everything else asks the unit itself (`Unit` in base.py: `allowed_modes`, `check_caught`, `revealed`, ...).

To add a unit type: 1) contract (type, modes, slots: `/contract-change`), 2) one script file with a `Unit` subclass,
3) one line in `UNIT_CLASSES` below, 4) its section in configs/units.yaml. `check_registry` (run by
tests/test_unit_registry.py) fails if the contract and the scripts disagree.
"""

from __future__ import annotations

from src.contract import MODES, NO_OP_MODE, UNIT_TYPE_NAMES, UnitType
from src.units.base import Unit
from src.units.drone import Drone
from src.units.engine import Engine
from src.units.handcrew import HandCrew
from src.units.helicopter import Helicopter

UNIT_CLASSES: dict[UnitType, type[Unit]] = {
    cls.unit_type: cls for cls in (Helicopter, Engine, HandCrew, Drone)
}

HOMES = (
    "station",
    "heli_base",
)  # logistics points a unit can wait at before dispatch (keys of `homes` below)


def build_unit(
    unit_type: UnitType,
    slot: int,
    index_of_type: int,
    units_cfg: dict,
    arrive_min: float,
    homes: dict[str, tuple[float, float]],
) -> Unit:
    """The unit of `unit_type` for slot `slot`, waiting at its home point until `arrive_min`.

    `units_cfg` is the whole `units` config (each class reads its own section); `homes` maps "station" and
    "heli_base" to their (x, y) in metres."""
    cls = UNIT_CLASSES[unit_type]
    return cls.create(slot, index_of_type, units_cfg, arrive_min, homes[cls.home])


def check_registry() -> list[str]:
    """Every disagreement between the contract's unit types and the registered scripts (empty = consistent)."""
    out = []
    for unit_type, modes in MODES.items():
        name = UNIT_TYPE_NAMES[unit_type]
        cls = UNIT_CLASSES.get(unit_type)
        if cls is None:
            out.append(f"{name}: no script registered in UNIT_CLASSES")
            continue
        if cls.n_modes != len(modes):
            out.append(f"{name}: {cls.__name__}.n_modes = {cls.n_modes}, the contract has {len(modes)} modes")
        if not cls.config_key:
            out.append(f"{name}: {cls.__name__} has no config_key")
        if cls.home not in HOMES:
            out.append(f"{name}: {cls.__name__}.home = {cls.home!r}, not one of {HOMES}")
        stand_down = cls.default_mode(None)  # default_mode reads no state, so no instance is needed
        if stand_down != int(NO_OP_MODE[unit_type]):
            out.append(f"{name}: default_mode {stand_down} is not the contract's NO_OP_MODE")
    return out
