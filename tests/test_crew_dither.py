"""D154: crews on foot do not walk back and forth (the bank_28 demo fire, nearest-flames baseline).

Before D154 the crews of this fire spent ~100 minutes dithering: the retreat flag flipped every minute (the walk back
to the truck is part of "soon", and it shrinks as the crew walks back), routes were re-planned between a black-only
and a normal way, and a crew far from its truck walked back along the fire's edge. Three crews were caught.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.baselines.simple import POLICIES
from src.config import load_config
from src.env.fleet import parse_fleet
from src.env.scenario import MAPS_DIR, tile_split
from src.env.wildfire_env import WildfireEnv
from src.mapprep.tilemap import TileMap
from src.units.engine import Engine

STEP_M = 10.0  # a crew that moved less than this in a minute is standing (cutting, on the hose), not walking
BACK_M = 15.0  # "back where it was" two minutes earlier: within half a cell


def oscillation_minutes(trail: list[tuple[float, float] | None]) -> int:
    """Minutes ending an A-B-A-B pattern: three walking steps (> STEP_M) and twice back within BACK_M of the
    position two minutes before. One reversal is a decision (a new nozzle, a retreat called); two in a row is
    dithering. None = the crew was aboard that minute."""
    count = 0
    for i in range(3, len(trail)):
        window = trail[i - 3 : i + 1]
        if any(p is None for p in window):
            continue
        p0, p1, p2, p3 = (np.array(p) for p in window)
        steps = (np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1), np.linalg.norm(p3 - p2))
        if min(steps) > STEP_M and np.linalg.norm(p2 - p0) < BACK_M and np.linalg.norm(p3 - p1) < BACK_M:
            count += 1
    return count


def test_oscillation_counter():
    a, b = (0.0, 0.0), (30.0, 0.0)
    assert oscillation_minutes([a, b, a, b]) == 1
    assert oscillation_minutes([a, b, (60.0, 0.0), (90.0, 0.0)]) == 0  # walking on
    assert oscillation_minutes([a, b, a, (0.0, 30.0)]) == 0  # one reversal only
    assert oscillation_minutes([a, None, a, b]) == 0


@pytest.mark.slow
def test_bank_28_crews_do_not_dither_and_are_not_caught():
    """The demo fire bank_28 (seed 13, 09:00) with the nearest-flames baseline: 0 dithering minutes, 0 crews caught."""
    overrides = {"units": {"fleet": parse_fleet("3,4,3,3"), "fleet_override": "3,4,3,3"}}
    cfg = load_config(overrides)
    env = WildfireEnv(split=tile_split(TileMap.load(MAPS_DIR / "bank_28"), cfg), config_overrides=overrides)
    obs, _ = env.reset(seed=13, options={"tile_id": "bank_28", "start_hour": 9.0})
    trails: dict[str, list] = {}
    physics_minute = env._physics_minute

    def minute() -> bool:
        done = physics_minute()
        for u in env.units:
            if isinstance(u, Engine):
                trails.setdefault(u.uid, []).append(u.crew_xy() if u.crew_on_foot else None)
        return done

    env._physics_minute = minute
    rng = np.random.default_rng(13)
    while True:
        obs, _, terminated, truncated, _ = env.step(
            POLICIES["nearest"](obs, env.action_masks(), env.fleet, rng)
        )
        if terminated or truncated:
            break
    dither = {uid: oscillation_minutes(t) for uid, t in trails.items()}
    caught = [u.uid for u in env.units if isinstance(u, Engine) and u.caught]
    assert sum(dither.values()) == 0, dither
    assert caught == [], caught
