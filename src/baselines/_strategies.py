"""Rule STRATEGIES for the abstract MDP (D224, src/agents/_mdp.py): the nearest-flames rule for one side of the fleet.

The other side stands down (kept in reserve). Registered like any baseline, after baselines 1-4 so their numbering
stays; private names, so DOCTRINE's interface does not change.
"""

from __future__ import annotations

import numpy as np

from src.baselines.simple import do_nothing, nearest_flames
from src.contract import UnitType
from src.policies import register

_AIR = (UnitType.HELI,)
_GROUND = (UnitType.ENGINE, UnitType.HANDCREW)


def _nearest_only(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng, working: tuple) -> np.ndarray:
    """nearest_flames for the unit types in `working` (and the drones, which only scout), stand-down for the rest."""
    near, rest = nearest_flames(obs, mask, fleet, rng), do_nothing(obs, mask, fleet, rng)
    keep = np.array([t in working or t == UnitType.DRONE for t in fleet for _ in range(2)])
    return np.where(keep, near, rest).astype(np.int64)


@register("nearest_air")
def _nearest_air(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Helicopters on the nearest flames; engines and hand crews stand down (strategy "air attack only")."""
    return _nearest_only(obs, mask, fleet, rng, _AIR)


@register("nearest_ground")
def _nearest_ground(
    obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator
) -> np.ndarray:
    """Engines and hand crews on the nearest flames; helicopters hold (strategy "ground attack only")."""
    return _nearest_only(obs, mask, fleet, rng, _GROUND)
