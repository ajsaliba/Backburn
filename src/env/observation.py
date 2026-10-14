"""Build the commander's observation (PROJECT.md §5.5) — channel order comes from src/contract.py.

grid float32[14, 128, 128] — every channel scaled to roughly 0..1:
  0 burning · 1 burned · 2 wet (remaining fraction) · 3 firebreak · 4 non-fuel ·
  5 spread potential (max ROS / 30 m/min) · 6 elevation (min-max in the window) · 7 slope (tan, clip 1) ·
  8 value (log1p / log1p 100) · 9 threat · 10–12 heli / crew / drone positions · 13 seen mask
vec float32[13 + 12 × slots] — see contract.VEC_GLOBAL_FIELDS / VEC_UNIT_FIELDS.
"""

from __future__ import annotations

import numpy as np

from src.contract import (
    CELL_SIZE_M,
    MAP_CELLS,
    MOISTURE_SCENARIOS,
    N_CHANNELS,
    N_SECTORS,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    CellState,
    Channel,
    UnitStatus,
    UnitType,
)
from src.units.base import Unit, cell_of, on_map

MAP_SIZE_M = MAP_CELLS * CELL_SIZE_M
POS_CHANNEL = {
    UnitType.HELI: Channel.HELI_POS,
    UnitType.CREW: Channel.CREW_POS,
    UnitType.DRONE: Channel.DRONE_POS,
}


def static_channels(
    elevation: np.ndarray, tan_slope: np.ndarray, value: np.ndarray, nonfuel: np.ndarray
) -> dict:
    """Channels that never change during an episode (computed once at reset)."""
    elev = (elevation - elevation.min()) / max(float(np.ptp(elevation)), 1.0)
    return {
        Channel.NONFUEL: nonfuel.astype(np.float32),
        Channel.ELEVATION: elev.astype(np.float32),
        Channel.SLOPE: np.clip(tan_slope, 0.0, 1.0).astype(np.float32),
        Channel.VALUE: (np.log1p(value) / np.log1p(100.0)).astype(np.float32),
    }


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
) -> np.ndarray:
    grid = np.zeros((N_CHANNELS, MAP_CELLS, MAP_CELLS), dtype=np.float32)
    grid[Channel.BURNING] = state == CellState.BURNING
    grid[Channel.BURNED] = state == CellState.BURNED
    grid[Channel.WET] = np.where(state == CellState.WET, np.clip(wet_left / wet_duration, 0, 1), 0.0)
    grid[Channel.FIREBREAK] = state == CellState.FIREBREAK
    burnable_now = (state == CellState.UNBURNED) | (state == CellState.WET)
    grid[Channel.SPREAD_POTENTIAL] = np.where(burnable_now, np.clip(ros.max(axis=0) / ros_norm, 0, 1), 0.0)
    for channel, layer in static.items():
        grid[channel] = layer
    grid[Channel.THREAT] = threat
    for unit in units:
        if unit.unit_type == UnitType.DRONE and not unit.cfg.get("enabled", True):
            continue  # disabled drones (v1) are masked and never drawn: channel 12 stays 0
        if on_map(unit.x, unit.y) and not unit.injured:
            grid[POS_CHANNEL[unit.unit_type]][cell_of(unit.x, unit.y)] = 1.0
    grid[Channel.SEEN] = seen
    return grid


def build_vec(
    hour: float,
    night_hours: list[float],
    wind_speed: float,
    wind_from: float,
    forecast_speed: float,
    forecast_from: float,
    moisture: str,
    units: list[Unit],
    t_min: int,
    is_night: bool,
) -> np.ndarray:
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
        status = [0.0] * len(UnitStatus)
        status[int(unit.status)] = 1.0
        block = [
            float(unit.available(t_min)),
            float(np.clip(unit.x / MAP_SIZE_M, -2.0, 3.0)),
            float(np.clip(unit.y / MAP_SIZE_M, -2.0, 3.0)),
            *status,
            unit.water_fraction(),
            unit.fuel_fraction(),
            unit.order_sector / (N_SECTORS - 1),
            unit.order_mode / (unit.n_modes - 1),
        ]
        assert len(block) == len(VEC_UNIT_FIELDS)
        vec += block
    return np.asarray(vec, dtype=np.float32)
