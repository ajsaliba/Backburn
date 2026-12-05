"""Baseline `doctrine` (Phase 3 of the fine-tune plan, D233): nearest flames + two initial-attack rules of thumb.

Starts from nearest flames (baseline 3) and changes at most a few orders:
1. **A new fire gets an engine at once.** The fire's footprint (burning + burned blocks) is split into separate fires
   (8-connected groups). Every fire other than the largest that still burns (a spot fire across a gap, or the second
   ignition of a two-fire scenario) gets the closest present engine that is not already on it: ATTACK on the burning
   block of that fire nearest to the engine. One engine per such fire, closest pairs first.
2. **A threatened village gets a guard.** Village blocks (VALUE channel above `village_value_min`) that are not burning
   or burned yet and that the fire reaches within `village_reach_min` minutes (threat map, channel 9: arrival =
   (1 − threat) × 360 min) put one engine and one helicopter on the village side: the burning block nearest to those
   village blocks (engine ATTACK, helicopter DROP there). The closest engine not already used by rule 1 and the closest
   helicopter.
Everything else is nearest flames, so this is the nearest teacher with fewer missed spot fires and villages.

Stateless like every policy (it sees only the observation and the mask). Private names, registered after the other
baselines (DOCTRINE's interface does not change). Numbers in configs/baselines.yaml `doctrine` (🔴).
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy import ndimage

from src.baselines.simple import WORK, _mode_mask, _pick, nearest_flames
from src.config import read_config_file
from src.contract import (
    MODES,
    N_SECTORS,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    Channel,
    UnitType,
    sector_of_cell,
)
from src.env.threat import THREAT_HORIZON_MIN
from src.policies import register

_EIGHT = np.ones((3, 3), dtype=bool)  # 8-connected fire footprints


@lru_cache(maxsize=1)
def _cfg() -> dict:
    """configs/baselines.yaml `doctrine` (read once)."""
    return read_config_file("baselines")["doctrine"]


def _present(mask: np.ndarray, fleet: list[UnitType], slot: int, vec: np.ndarray) -> bool:
    """A slot with a unit that can take orders: not an empty slot of this fleet (mask allows more than sector 0) and
    available in the status vector."""
    start = sum(N_SECTORS + len(MODES[t]) for t in fleet[:slot])
    if not mask[start + 1 : start + N_SECTORS].any():
        return False
    base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
    return bool(vec[base + VEC_UNIT_FIELDS.index("available")] > 0.5)


def _position(vec: np.ndarray, slot: int, n: int) -> np.ndarray:
    """(row, col) of a unit on the agent's grid (the status vector holds x, y as fractions of the map)."""
    base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
    return np.clip(np.array([vec[base + 2], vec[base + 1]]), 0, 0.999) * n


def _order(action: list[int], slot: int, sector: int, mode: int, mask, fleet) -> None:
    """Overwrite one slot's (sector, mode), keeping the mode legal."""
    action[2 * slot] = int(sector)
    action[2 * slot + 1] = _pick(mode, _mode_mask(mask, fleet, slot), action[2 * slot + 1])


def _nearest_block(blocks: np.ndarray, point: np.ndarray) -> np.ndarray:
    """The (row, col) of `blocks` [k, 2] nearest to `point`."""
    return blocks[int(np.argmin(((blocks - point) ** 2).sum(axis=1)))]


def _new_fires(grid: np.ndarray) -> list[np.ndarray]:
    """Burning blocks [k, 2] of every fire other than the largest footprint (largest first, ties by label)."""
    burning = grid[Channel.BURNING] > 0.5
    footprint = burning | (grid[Channel.BURNED] > 0.5)
    labels, n = ndimage.label(footprint, structure=_EIGHT)
    if n < 2:
        return []
    sizes = np.bincount(labels.ravel())[1:]
    main = int(np.argmax(sizes)) + 1
    out = []
    for label in np.argsort(-sizes) + 1:
        if label != main:
            cells = np.argwhere(burning & (labels == label))
            if len(cells):
                out.append(cells)
    return out


def _threatened_village(grid: np.ndarray) -> np.ndarray | None:
    """Village blocks [k, 2] the fire reaches within `village_reach_min` (not burning or burned yet), or None."""
    cfg = _cfg()
    unburned = (grid[Channel.BURNING] <= 0.5) & (grid[Channel.BURNED] <= 0.5)
    arrival = (1.0 - grid[Channel.THREAT]) * THREAT_HORIZON_MIN
    soon = (grid[Channel.VALUE] > cfg["village_value_min"]) & unburned & (arrival <= cfg["village_reach_min"])
    cells = np.argwhere(soon)
    return cells if len(cells) else None


@register("doctrine")
def _doctrine(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """nearest flames + an engine on every new fire + an engine and a helicopter on a threatened village's side."""
    action = [int(a) for a in nearest_flames(obs, mask, fleet, rng)]
    grid, vec = obs["grid"], obs["vec"]
    burning = np.argwhere(grid[Channel.BURNING] > 0.5)
    if not len(burning):
        return np.array(action, dtype=np.int64)
    n = grid.shape[-1]
    pos = {s: _position(vec, s, n) for s in range(len(fleet)) if _present(mask, fleet, s, vec)}
    engines = [s for s in pos if fleet[s] == UnitType.ENGINE]
    helis = [s for s in pos if fleet[s] == UnitType.HELI]
    used: set[int] = set()
    # Rule 1: one engine per new fire, closest (engine, fire) pairs first.
    pairs = []
    for f, cells in enumerate(_new_fires(grid)):
        sectors = {sector_of_cell(int(r), int(c), n) for r, c in cells}
        if any(action[2 * s] in sectors and fleet[s] == UnitType.ENGINE for s in engines):
            continue  # nearest flames already sends an engine there
        for s in engines:
            target = _nearest_block(cells, pos[s])
            pairs.append((float(np.hypot(*(target - pos[s]))), f, s, target))
    done_fires: set[int] = set()
    for _, f, s, target in sorted(pairs, key=lambda p: (p[0], p[1], p[2])):
        if f in done_fires or s in used:
            continue
        _order(
            action, s, sector_of_cell(int(target[0]), int(target[1]), n), WORK[UnitType.ENGINE], mask, fleet
        )
        used.add(s)
        done_fires.add(f)
    # Rule 2: one engine + one helicopter on the village side of the fire.
    village = _threatened_village(grid)
    if village is not None:
        side = _nearest_block(burning, village.mean(axis=0))
        sector = sector_of_cell(int(side[0]), int(side[1]), n)
        for group, unit_type in ((engines, UnitType.ENGINE), (helis, UnitType.HELI)):
            free = [s for s in group if s not in used]
            if free:
                s = min(free, key=lambda k: (float(np.hypot(*(side - pos[k]))), k))
                _order(action, s, sector, WORK[unit_type], mask, fleet)
                used.add(s)
    return np.array(action, dtype=np.int64)
