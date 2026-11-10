"""Baselines 1–3 (PROJECT.md §7): do nothing · random · nearest flames; baseline 4 `line_ahead` is registered here too.

Same interface as the agent: they see only the observation and the action mask, and return a
MultiDiscrete action. (Baselines 4–6 belong to Person B and follow the same signature.)

    policy(obs, mask, fleet, rng) -> np.ndarray[int64] of length 2 × len(fleet)
"""

from __future__ import annotations

import numpy as np

from src.contract import (
    MODES,
    N_SECTORS,
    NO_OP_MODE,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    Channel,
    CrewMode,
    DroneMode,
    HandCrewMode,
    HeliMode,
    UnitType,
    sector_of_cell,
)

STAND_DOWN = NO_OP_MODE  # heli HOLD · engine RETREAT · hand crew RETREAT · drone RETURN
WORK = {
    UnitType.HELI: HeliMode.DROP,
    UnitType.ENGINE: CrewMode.ATTACK,
    UnitType.HANDCREW: HandCrewMode.LINE,
    UnitType.DRONE: DroneMode.SCAN,
}


def _mode_mask(mask: np.ndarray, fleet: list[UnitType], slot: int) -> np.ndarray:
    """Slice of the flat mask holding the allowed modes of one slot."""
    start = sum(N_SECTORS + len(MODES[t]) for t in fleet[:slot]) + N_SECTORS
    return mask[start : start + len(MODES[fleet[slot]])]


def _pick(mode: int, allowed: np.ndarray, fallback: int) -> int:
    return int(mode) if allowed[mode] else int(fallback if allowed[fallback] else np.flatnonzero(allowed)[0])


def do_nothing(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Baseline 1: every unit stands down (the fire burns freely)."""
    action = []
    for slot, unit_type in enumerate(fleet):
        allowed = _mode_mask(mask, fleet, slot)
        action += [0, _pick(STAND_DOWN[unit_type], allowed, STAND_DOWN[unit_type])]
    return np.array(action, dtype=np.int64)


def random_policy(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Baseline 2: a random sector and a random allowed mode for every unit."""
    action = []
    for slot, _ in enumerate(fleet):
        allowed = np.flatnonzero(_mode_mask(mask, fleet, slot))
        action += [int(rng.integers(N_SECTORS)), int(rng.choice(allowed))]
    return np.array(action, dtype=np.int64)


def nearest_flames(
    obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator
) -> np.ndarray:
    """Baseline 3: every unit works on the burning cell nearest to it.

    Helicopters DROP, crews ATTACK, drones SCAN the sector with the most burning cells.
    Unit positions come from the status vector (x, y as fractions of the map). Everything is done on the agent's
    grid (contract v2: 96 × 96 pooled blocks, 12 × 12 blocks per sector), like a learned policy would see it.
    """
    n = obs["grid"].shape[-1]  # side of the agent's grid
    burning = obs["grid"][Channel.BURNING] > 0.5
    rows, cols = np.nonzero(burning)
    if rows.size == 0:
        return do_nothing(obs, mask, fleet, rng)
    counts = np.bincount(
        [sector_of_cell(r, c, n) for r, c in zip(rows, cols, strict=True)], minlength=N_SECTORS
    )
    busiest = int(np.argmax(counts))
    vec = obs["vec"]
    action = []
    for slot, unit_type in enumerate(fleet):
        base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
        ux = np.clip(vec[base + 1], 0, 0.999) * n  # column
        uy = np.clip(vec[base + 2], 0, 0.999) * n  # row
        i = int(np.argmin((rows - uy) ** 2 + (cols - ux) ** 2))
        sector = busiest if unit_type == UnitType.DRONE else sector_of_cell(int(rows[i]), int(cols[i]), n)
        allowed = _mode_mask(mask, fleet, slot)
        action += [sector, _pick(WORK[unit_type], allowed, STAND_DOWN[unit_type])]
    return np.array(action, dtype=np.int64)


def line_ahead(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Baseline 4 (src/baselines/line_ahead.py, D146). Imported here on first use: that module builds on the helpers
    above, so a top-level import would be circular."""
    from src.baselines.line_ahead import line_ahead as policy

    return policy(obs, mask, fleet, rng)


POLICIES = {
    "do_nothing": do_nothing,
    "random": random_policy,
    "nearest": nearest_flames,
    "line_ahead": line_ahead,
}


def run_episode(env, policy, seed: int, rng_seed: int | None = None) -> dict:
    """Play one episode; returns the final info dict plus the summed reward."""
    rng = np.random.default_rng(seed if rng_seed is None else rng_seed)
    obs, info = env.reset(seed=seed)
    total, done = 0.0, False
    while not done:
        action = policy(obs, env.action_masks(), env.fleet, rng)
        obs, reward, terminated, truncated, info = env.step(action)
        total += reward
        done = terminated or truncated
    return dict(info, episode_return=total)
