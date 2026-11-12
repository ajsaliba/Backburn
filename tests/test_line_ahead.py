"""Baseline 4 `line_ahead` (Batch 1 Step 3, D146): it puts the line ahead of the head, keeps a line it is cutting,
respects the mask, and stands down with no fire. Synthetic observations, so the right answer is known."""

import numpy as np
import pytest

from src.baselines.line_ahead import _absent, line_ahead, line_ahead_config
from src.contract import (
    FLEET_LAYOUT,
    MODES,
    N_SECTORS,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    Channel,
    CrewMode,
    HandCrewMode,
    HeliMode,
    UnitType,
)
from src.env.threat import THREAT_HORIZON_MIN
from src.policies import policy_names

N = 96  # agent grid at W 192: 12 × 12 blocks per sector


def _obs(fast_rows_north: bool = True, burning: bool = True) -> dict:
    """A fire on blocks 40–43 (sector 27 = row 3, col 3); it spreads 4× faster towards the north (row 0)."""
    grid = np.zeros((14, N, N), dtype=np.float32)
    if burning:
        grid[Channel.BURNING, 40:44, 40:44] = 1.0
        r, c = np.mgrid[0:N, 0:N]
        dist = np.hypot(r - 41.5, c - 41.5)
        per_block = np.where(r < 40, 10.0, 40.0) if fast_rows_north else 20.0
        arrival = dist * per_block
        grid[Channel.THREAT] = np.clip(1.0 - arrival / THREAT_HORIZON_MIN, 0.0, 1.0)
        grid[Channel.THREAT, 40:44, 40:44] = 1.0
    vec = np.zeros(len(VEC_GLOBAL_FIELDS) + len(FLEET_LAYOUT) * len(VEC_UNIT_FIELDS), dtype=np.float32)
    vec[VEC_GLOBAL_FIELDS.index("wind_dir_cos")] = 1.0  # wind from the north (only used as the fallback)
    return {"grid": grid, "vec": vec}


def _mask(absent: tuple[int, ...] = ()) -> np.ndarray:
    parts = []
    for slot, t in enumerate(FLEET_LAYOUT):
        sectors = np.ones(N_SECTORS, dtype=bool)
        if slot in absent:
            sectors[1:] = False
        parts += [sectors, np.ones(len(MODES[t]), dtype=bool)]
    return np.concatenate(parts)


def _orders(action: np.ndarray, unit_type: UnitType) -> list[tuple[int, int]]:
    pairs = list(zip(action[0::2], action[1::2], strict=True))
    return [(int(s), int(m)) for (s, m), t in zip(pairs, FLEET_LAYOUT, strict=True) if t == unit_type]


def test_registered_with_the_other_baselines():
    assert "line_ahead" in policy_names()


def test_hand_crews_cut_line_ahead_of_the_head_not_behind_it():
    action = line_ahead(_obs(), _mask(), FLEET_LAYOUT, np.random.default_rng(0))
    crews = _orders(action, UnitType.HANDCREW)
    assert all(m == HandCrewMode.LINE for _, m in crews), crews
    # Sector 19 (just north) is reached in < travel + first cut + margin (80 min): too late. Sector 11 is the first
    # one far enough, and the line runs across the head: 10 · 11 · 12.
    lead = sum(line_ahead_config()[k] for k in ("travel_min", "first_cut_min", "safety_margin_min"))
    assert lead == 80, "the sectors below assume the config of 2026-11-10"
    assert crews[0][0] == 11, crews
    assert {s for s, _ in crews} == {10, 11, 12}, crews


def test_engines_attack_burning_sectors_and_helicopters_drop_on_the_head():
    action = line_ahead(_obs(), _mask(), FLEET_LAYOUT, np.random.default_rng(0))
    engines = _orders(action, UnitType.ENGINE)
    helis = _orders(action, UnitType.HELI)
    assert all(m == CrewMode.ATTACK and s == 27 for s, m in engines), engines  # the only burning sector
    assert all(m == HeliMode.DROP and s == 27 for s, m in helis), helis


def test_a_crew_keeps_the_line_it_is_cutting():
    obs = _obs()
    slot = FLEET_LAYOUT.index(UnitType.HANDCREW)
    base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
    obs["vec"][base + VEC_UNIT_FIELDS.index("sector")] = 3 / (
        N_SECTORS - 1
    )  # sector 3: far north, not burning
    obs["vec"][base + VEC_UNIT_FIELDS.index("mode")] = HandCrewMode.LINE / (len(HandCrewMode) - 1)
    action = line_ahead(obs, _mask(), FLEET_LAYOUT, np.random.default_rng(0))
    assert _orders(action, UnitType.HANDCREW)[0] == (3, HandCrewMode.LINE)


def test_empty_slots_get_sector_zero_and_no_op():
    absent = tuple(i for i, t in enumerate(FLEET_LAYOUT) if t == UnitType.HANDCREW)
    mask = _mask(absent)
    assert all(_absent(mask, FLEET_LAYOUT, s) for s in absent)
    action = line_ahead(_obs(), mask, FLEET_LAYOUT, np.random.default_rng(0))
    assert all(o == (0, HandCrewMode.RETREAT) for o in _orders(action, UnitType.HANDCREW))


def test_no_fire_means_stand_down():
    action = line_ahead(_obs(burning=False), _mask(), FLEET_LAYOUT, np.random.default_rng(0))
    assert all(o == (0, HandCrewMode.RETREAT) for o in _orders(action, UnitType.HANDCREW))
    assert all(o == (0, CrewMode.RETREAT) for o in _orders(action, UnitType.ENGINE))


@pytest.mark.slow
def test_plays_a_real_episode_with_allowed_actions_only():
    """Every choice it makes on a real val scenario is allowed by the mask."""
    from src.config import load_config
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    spec = load_set("val")[0]
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    env = WildfireEnv(split=split, map_source="tiles")
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    rng = np.random.default_rng(0)
    for _ in range(24):
        mask = env.action_masks()
        action = line_ahead(obs, mask, env.fleet, rng)
        offset = 0
        for i, n in enumerate(env.action_space.nvec):
            assert mask[offset + action[i]], f"choice {i} = {action[i]} is masked"
            offset += n
        obs, _, term, trunc, _ = env.step(action)
        if term or trunc:
            break
