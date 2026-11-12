"""Baseline 4 `line_ahead` (Batch 1 Step 3, D146): cut line ahead of the head, hold the flanks, water on the head.

A rule policy that uses only the existing orders (no new action), with the same interface as the other baselines and the
agent: it sees the observation and the mask and returns one (sector, mode) per slot. It is also the teacher for the
behaviour-cloning warm start.

What it does every decision (5 sim-minutes), on the agent's pooled grid:
1. **Where the head goes.** The threat map (channel 9) is the fire's arrival time per block: arrival = (1 − threat) × 360
   min. The unburned blocks reached within `head_horizon_min` are where the fire is about to go; their mean offset from the
   fire's centre points to the head (it already contains wind and slope). With no such blocks: downwind.
2. **Hand crews: LINE across the head.** The line sector is a sector ahead of the head (within ±60°) that the fire
   reaches no sooner than `travel + first cut + safety margin` minutes, so the crews get there, cut, and are clear in
   time: the one nearest the head's axis, and of those the one the fire reaches soonest ("as close as is safe"). The three hand crews take that sector and its two neighbours across the head,
   so the line runs across the fire's path; its ends reach towards the flanks. In LINE mode a crew cuts the sector edge
   that faces the fire (units script), starting from the end nearest its road; walking and safety stay the script's.
   A crew keeps its line while the fire is still `keep_min` away from it (repeating an order means "keep doing it").
3. **Engines: ATTACK on the flanks.** Burning sectors to the side of the head (smallest |cos| to the head direction),
   alternating left and right. The engine script only sprays flames under the hauling-chart limit (D139) and wets ahead
   otherwise, so the policy does not need flame lengths.
4. **Helicopters: DROP on the head and the hot spot.** `heli_on_head` on the burning sector farthest along the head
   direction, the others on the burning sector nearest the line sector (the fire that threatens the line first).
5. **Drones: SCAN** the sector with the most burning blocks (as nearest-flames).
With no fire burning, everyone stands down (do-nothing).
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from src.baselines.simple import STAND_DOWN, WORK, _mode_mask, _pick, do_nothing
from src.config import read_config_file
from src.contract import (
    MODES,
    N_SECTORS,
    SECTORS_PER_SIDE,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    Channel,
    CrewMode,
    HandCrewMode,
    UnitType,
)
from src.env.threat import THREAT_HORIZON_MIN
from src.policies import register

S = SECTORS_PER_SIDE


@lru_cache(maxsize=1)
def line_ahead_config() -> dict:
    """configs/baselines.yaml `line_ahead` (read once)."""
    return read_config_file("baselines")["line_ahead"]  # through ALMANAC (D162)


def _sector_view(grid: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
    """Burning mask, arrival minutes per block, burning blocks per sector, soonest arrival per sector, sector side."""
    n = grid.shape[-1]
    side = n // S
    burning = grid[Channel.BURNING] > 0.5
    threat = grid[Channel.THREAT]
    arrival = np.where(threat > 0.0, (1.0 - threat) * THREAT_HORIZON_MIN, np.inf)
    not_yet = np.where(burning, np.inf, arrival)  # a burning block is not a place to cut line
    sec_burning = burning.reshape(S, side, S, side).sum(axis=(1, 3)).ravel()
    sec_arrival = not_yet.reshape(S, side, S, side).min(axis=(1, 3)).ravel()
    return burning, arrival, sec_burning, sec_arrival, side


def _head_direction(
    burning: np.ndarray, arrival: np.ndarray, centre: np.ndarray, vec: np.ndarray
) -> np.ndarray:
    """Unit vector (row, col) from the fire's centre towards where it is about to go."""
    cfg = line_ahead_config()
    soon = (~burning) & (arrival <= cfg["head_horizon_min"])
    rows, cols = np.nonzero(soon)
    if rows.size:
        offset = np.array([rows.mean(), cols.mean()]) - centre
        if np.hypot(*offset) > 0.5:  # half a block: a ring around a still fire has no direction
            return offset / np.hypot(*offset)
    # Downwind. The vector holds where the wind comes FROM (bearing φ); it blows towards φ + 180°.
    # Row 0 is north: towards bearing β the step is (row −cos β, col sin β), so with β = φ + 180°: (cos φ, −sin φ).
    i = VEC_GLOBAL_FIELDS.index("wind_dir_sin")
    sin_from, cos_from = float(vec[i]), float(vec[i + 1])
    wind = np.array([cos_from, -sin_from])
    return wind / max(np.hypot(*wind), 1e-9)


def _sector_centres(side: int) -> np.ndarray:
    """(row, col) of every sector's centre on the pooled grid, [64, 2]."""
    s = np.arange(N_SECTORS)
    return np.stack([(s // S + 0.5) * side, (s % S + 0.5) * side], axis=1)


def _current_order(vec: np.ndarray, slot: int, unit_type: UnitType) -> tuple[int, int]:
    """The order a slot is working on now (the status vector holds it as fractions)."""
    base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
    sector = int(round(float(vec[base + VEC_UNIT_FIELDS.index("sector")]) * (N_SECTORS - 1)))
    mode = int(round(float(vec[base + VEC_UNIT_FIELDS.index("mode")]) * (len(MODES[unit_type]) - 1)))
    return sector, mode


def _absent(mask: np.ndarray, fleet: list[UnitType], slot: int) -> bool:
    """True for a slot this episode's fleet leaves empty: its mask allows sector 0 only (`WildfireEnv.action_masks`)."""
    start = sum(N_SECTORS + len(MODES[t]) for t in fleet[:slot])
    sectors = mask[start : start + N_SECTORS]
    return bool(sectors[0]) and not sectors[1:].any()


def _line_sectors(sec_burning, sec_arrival, cos_head, off_axis, centres, head, side) -> list[int]:
    """The line sector ahead of the head and its two neighbours across the head (fewer if they are not usable)."""
    cfg = line_ahead_config()
    lead = cfg["travel_min"] + cfg["first_cut_min"] + cfg["safety_margin_min"]
    usable = (sec_burning == 0) & (sec_arrival >= lead) & (sec_arrival <= cfg["max_lead_min"])
    ahead = usable & (cos_head >= cfg["head_cone_cos"])
    pool = ahead if ahead.any() else usable  # nothing ahead in time: a flank line is still better than none
    if not pool.any():
        return []
    candidates = np.flatnonzero(pool)
    # Straight ahead first: the fewest sectors off the head's axis, then the soonest the fire gets there (as close as
    # is safe). Sorting by arrival alone picks diagonal sectors that the fire's flank reaches first.
    lanes = np.round(off_axis[candidates] / side)
    first = int(candidates[np.lexsort((sec_arrival[candidates], lanes))[0]])
    across = np.array([-head[1], head[0]])  # perpendicular to the head direction
    line = [first]
    for sign in (1.0, -1.0):
        spot = centres[first] + sign * across * side
        r, c = int(np.floor(spot[0] / side)), int(np.floor(spot[1] / side))
        if 0 <= r < S and 0 <= c < S:
            s = r * S + c
            if s not in line and sec_burning[s] == 0 and sec_arrival[s] >= cfg["keep_min"]:
                line.append(s)
    return line


@register("line_ahead")
def line_ahead(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Baseline 4: line across the head (hand crews), flanks (engines), water on the head and hot spot (helicopters)."""
    cfg = line_ahead_config()
    grid, vec = obs["grid"], obs["vec"]
    burning, arrival, sec_burning, sec_arrival, side = _sector_view(grid)
    if not burning.any():
        return do_nothing(obs, mask, fleet, rng)
    rows, cols = np.nonzero(burning)
    centre = np.array([rows.mean(), cols.mean()])
    head = _head_direction(burning, arrival, centre, vec)
    centres = _sector_centres(side)
    offsets = centres - centre
    dist = np.maximum(np.hypot(offsets[:, 0], offsets[:, 1]), 1e-9)
    cos_head = (offsets @ head) / dist
    along = offsets @ head  # how far along the head direction (blocks)
    side_of = offsets[:, 0] * head[1] - offsets[:, 1] * head[0]  # > 0 one flank, < 0 the other

    burning_secs = np.flatnonzero(sec_burning > 0)
    head_sector = int(burning_secs[np.argmax(along[burning_secs])])
    line = _line_sectors(sec_burning, sec_arrival, cos_head, np.abs(side_of), centres, head, side)
    hot = head_sector
    if line:
        others = burning_secs[burning_secs != head_sector]
        if others.size:
            gap = np.hypot(*(centres[others] - centres[line[0]]).T)
            hot = int(others[np.argmin(gap)])
    # Flanks: burning sectors ordered by how much to the side of the head they are, split into the two sides.
    flank_order = burning_secs[np.argsort(np.abs(cos_head[burning_secs]))]
    left = [int(s) for s in flank_order if side_of[s] >= 0]
    right = [int(s) for s in flank_order if side_of[s] < 0]
    flanks = (
        [s for pair in zip(left, right, strict=False) for s in pair] + left[len(right) :] + right[len(left) :]
    )
    flanks = flanks or [head_sector]
    busiest = int(np.argmax(sec_burning))

    action: list[int] = []
    n_crews = n_engines = n_helis = 0
    for slot, unit_type in enumerate(fleet):
        allowed = _mode_mask(mask, fleet, slot)
        # An empty slot of this episode's fleet: sector 0 + no-op, as the mask says.
        if _absent(mask, fleet, slot):
            action += [0, _pick(STAND_DOWN[unit_type], allowed, STAND_DOWN[unit_type])]
            continue
        if unit_type == UnitType.HANDCREW:
            now_sector, now_mode = _current_order(vec, slot, unit_type)
            keep = (
                now_mode == HandCrewMode.LINE
                and sec_burning[now_sector] == 0
                and sec_arrival[now_sector] >= cfg["keep_min"]
                and np.isfinite(sec_arrival[now_sector])
            )
            if keep:
                sector, mode = now_sector, int(HandCrewMode.LINE)
            elif line:
                sector, mode = line[n_crews % len(line)], int(HandCrewMode.LINE)
            else:
                sector, mode = 0, int(STAND_DOWN[unit_type])
            n_crews += 1
        elif unit_type == UnitType.ENGINE:
            now_sector, now_mode = _current_order(vec, slot, unit_type)
            if now_mode == CrewMode.ATTACK and sec_burning[now_sector] > 0 and now_sector in flanks:
                sector = now_sector  # keep the hose where it is: a new nozzle position costs its set-up time
            else:
                sector = flanks[n_engines % len(flanks)]
            mode = int(WORK[unit_type])
            n_engines += 1
        elif unit_type == UnitType.HELI:
            sector = head_sector if n_helis < cfg["heli_on_head"] else hot
            mode = int(WORK[unit_type])
            n_helis += 1
        else:  # drone
            sector, mode = busiest, int(WORK[unit_type])
        action += [int(sector), _pick(mode, allowed, STAND_DOWN[unit_type])]
    return np.array(action, dtype=np.int64)
