"""Build the commander's observation (PROJECT.md §5.5) — channel order comes from src/contract.py.

grid float32[14, W/2, W/2] (contract v2: window 128 → 64 × 64, 192 → 96 × 96) — every channel scaled to ~0..1:
  0 burning · 1 burned · 2 wet (remaining fraction) · 3 firebreak · 4 non-fuel ·
  5 spread potential (max ROS / 30 m/min) · 6 elevation (min-max in the window) · 7 slope (tan, clip 1) ·
  8 value (log1p / log1p 100) · 9 threat · 10–12 heli / crew / drone positions · 13 seen mask
vec float32[13 + 12 × slots] — see contract.VEC_GLOBAL_FIELDS / VEC_UNIT_FIELDS.

Pooling (contract v2, SIM-V2 Phase 2): the fire and the units run on a W × W window of 30 m cells; the agent sees
it in 2 × 2 blocks (60 m pixels). Burning, wet, threat and the unit positions take the block MAX (one burning cell
stays visible), every other channel the block MEAN. W is a multiple of 16, so a block never straddles two sectors.
"""

from __future__ import annotations

import numpy as np

from src.contract import (
    CELL_SIZE_M,
    MAX_POOLED_CHANNELS,
    MOISTURE_SCENARIOS,
    N_CHANNELS,
    N_SECTORS,
    POOL,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    CellState,
    Channel,
    UnitStatus,
    UnitType,
)
from src.units.base import Unit, cell_of, on_map

POS_CHANNEL = {
    UnitType.HELI: Channel.HELI_POS,
    UnitType.ENGINE: Channel.CREW_POS,  # channel 11 = ground crews: engines and hand crews
    UnitType.HANDCREW: Channel.CREW_POS,
    UnitType.DRONE: Channel.DRONE_POS,
}

# `scenario.obs_mode` (Step 6, D157): what the commander sees of the fire. The observation SHAPE is the same in both.
OBS_MODES = ("full", "drone")


def obs_mode_is_drone(mode: str) -> bool:
    """True for "drone" (fire known only where drones and crews see it), False for "full"; anything else is an error."""
    if mode not in OBS_MODES:
        raise ValueError(f"scenario.obs_mode must be one of {OBS_MODES}, got {mode!r}")
    return mode == "drone"


class Pooler:
    """Pools an n × n window layer in POOL × POOL blocks (contract v2: 2 × 2) → (n/2) × (n/2)."""

    def __init__(self, n_in: int):
        if n_in % POOL:
            raise ValueError(f"window {n_in} is not a multiple of {POOL}")
        self.n_in, self.n_out = n_in, n_in // POOL

    def _blocks(self, layer: np.ndarray) -> np.ndarray:
        """View [n, n] as [n/2, 2, n/2, 2]: axes 1 and 3 run over the cells of one block."""
        return layer.astype(np.float32, copy=False).reshape(self.n_out, POOL, self.n_out, POOL)

    def mean(self, layer: np.ndarray) -> np.ndarray:
        return self._blocks(layer).mean(axis=(1, 3))

    def max(self, layer: np.ndarray) -> np.ndarray:
        return self._blocks(layer).max(axis=(1, 3))

    def block_of(self, row: int, col: int) -> tuple[int, int]:
        """Agent-grid block that contains window cell (row, col)."""
        return row // POOL, col // POOL

    def pool(self, channel: Channel, layer: np.ndarray) -> np.ndarray:
        """The contract's pooling rule for one channel: MAX for MAX_POOLED_CHANNELS, MEAN otherwise."""
        return self.max(layer) if channel in MAX_POOLED_CHANNELS else self.mean(layer)


def static_channels(
    elevation: np.ndarray, tan_slope: np.ndarray, value: np.ndarray, nonfuel: np.ndarray, pooler: Pooler
) -> dict:
    """Channels that never change during an episode (computed and pooled once at reset)."""
    elev = (elevation - elevation.min()) / max(float(np.ptp(elevation)), 1.0)
    layers = {
        Channel.NONFUEL: nonfuel.astype(np.float32),
        Channel.ELEVATION: elev.astype(np.float32),
        Channel.SLOPE: np.clip(tan_slope, 0.0, 1.0).astype(np.float32),
        Channel.VALUE: (np.log1p(value) / np.log1p(100.0)).astype(np.float32),
    }
    return {channel: pooler.pool(channel, layer) for channel, layer in layers.items()}


def build_grid(
    state: np.ndarray,
    wet_left: np.ndarray,
    wet_duration: float,
    ros: np.ndarray,
    ros_norm: float,
    threat: np.ndarray,
    static: dict,
    units: list[Unit],
    seen: np.ndarray,
    pooler: Pooler,
) -> np.ndarray:
    """The agent's grid: each dynamic channel is built on the W × W window, then pooled (static ones already are)."""
    n = state.shape[0]
    grid = np.zeros((N_CHANNELS, pooler.n_out, pooler.n_out), dtype=np.float32)
    burnable_now = (state == CellState.UNBURNED) | (state == CellState.WET)
    window_layers = {
        Channel.BURNING: state == CellState.BURNING,
        Channel.BURNED: state == CellState.BURNED,
        Channel.WET: np.where(state == CellState.WET, np.clip(wet_left / wet_duration, 0, 1), 0.0),
        Channel.FIREBREAK: state == CellState.FIREBREAK,
        Channel.SPREAD_POTENTIAL: np.where(burnable_now, np.clip(ros.max(axis=0) / ros_norm, 0, 1), 0.0),
        Channel.THREAT: threat,
        Channel.SEEN: seen,
    }
    for channel, layer in window_layers.items():
        grid[channel] = pooler.pool(channel, layer)
    for channel, layer in static.items():
        grid[channel] = layer
    for unit in units:
        if unit.unit_type == UnitType.DRONE and not unit.cfg.get("enabled", True):
            continue  # disabled drones (v1) are masked and never drawn: channel 12 stays 0
        if on_map(unit.x, unit.y, n) and not unit.injured:
            grid[POS_CHANNEL[unit.unit_type]][pooler.block_of(*cell_of(unit.x, unit.y, n))] = 1.0
    return grid


def build_vec(
    hour: float,
    night_hours: list[float],
    wind_speed: float,
    wind_from: float,
    forecast_speed: float,
    forecast_from: float,
    moisture: str,
    units: list[Unit | None],
    t_min: int,
    is_night: bool,
    window_cells: int,
) -> np.ndarray:
    """Status vector; unit x / y are fractions of the window side (0–1 on the map).

    `units` has one entry per slot (13, contract v2 / D100); an absent slot (None) gets an all-zero block,
    so `available` = 0 tells the policy the slot is empty."""
    window_m = window_cells * CELL_SIZE_M
    vec: list[float] = []
    angle = 2 * np.pi * hour / 24.0
    dark_start = night_hours[0]
    min_to_dark = 0.0 if is_night else ((dark_start - hour) % 24.0) * 60.0
    vec += [np.sin(angle), np.cos(angle), float(is_night), min(min_to_dark / 720.0, 1.0)]
    vec += [wind_speed / 15.0, np.sin(np.radians(wind_from)), np.cos(np.radians(wind_from))]
    vec += [forecast_speed / 15.0, np.sin(np.radians(forecast_from)), np.cos(np.radians(forecast_from))]
    vec += [float(moisture == m) for m in MOISTURE_SCENARIOS]
    assert len(vec) == len(VEC_GLOBAL_FIELDS)
    for unit in units:
        if unit is None:
            vec += [0.0] * len(VEC_UNIT_FIELDS)
            continue
        status = [0.0] * len(UnitStatus)
        status[int(unit.status)] = 1.0
        block = [
            float(unit.available(t_min)),
            float(np.clip(unit.x / window_m, -2.0, 3.0)),
            float(np.clip(unit.y / window_m, -2.0, 3.0)),
            *status,
            unit.water_fraction(),
            unit.fuel_fraction(),
            unit.order_sector / (N_SECTORS - 1),
            unit.order_mode / (unit.n_modes - 1),
        ]
        assert len(block) == len(VEC_UNIT_FIELDS)
        vec += block
    return np.asarray(vec, dtype=np.float32)
