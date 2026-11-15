"""Small builders for fire-only tests: uniform fuel on a (tilted) plane, no maps needed."""

from __future__ import annotations

import numpy as np

from src.config import load_config
from src.fire.ros_field import RosTable, directional_ros
from src.fire.spread import FireGrid
from src.fire.terrain import slope_and_upslope


def make_fire(
    size: int = 64,
    fuel_key: str = "FM1",
    moisture_class: int = 2,
    wind_mps: float = 0.0,
    wind_from_deg: float = 270.0,
    slope_deg: float = 0.0,
    upslope_deg: float = 0.0,
    seed: int = 0,
    overrides: dict | None = None,
    wet_smoulder_by_fuel: bool = True,
) -> tuple[FireGrid, dict]:
    """A FireGrid with one fuel model everywhere; returns (grid, cfg). `wet_smoulder_by_fuel=False`: the flat
    `max_front_wait_min` next to WET cells (the rule before D183), as a FireGrid built without `smoulder_min`."""
    cfg = load_config(overrides)
    fire_cfg = cfg["fire"]
    table = RosTable(fire_cfg)
    f = table.fuel_index(fuel_key)
    fuel = np.full((size, size), f, dtype=np.int8)
    rows, cols = np.mgrid[0:size, 0:size].astype(np.float32)
    rise = np.tan(np.radians(slope_deg)) * 30.0
    east, north = np.sin(np.radians(upslope_deg)), np.cos(np.radians(upslope_deg))
    elevation = 500.0 + rise * (cols * east - rows * north)
    tan_slope, upslope = slope_and_upslope(elevation, 30.0)
    ros = directional_ros(
        table, fuel, np.ones((size, size)), moisture_class, wind_mps, wind_from_deg, tan_slope, upslope
    )
    burn_minutes = table.burn_minutes[fuel]
    category = np.array(table.categories)[fuel]
    spot_source = np.isin(category, fire_cfg["spotting"]["source_categories"])
    # D183: the smoulder allowance next to WET cells by fuel, built as the env builds it
    smoulder = np.vectorize(fire_cfg["wet"]["smoulder_allowance_min"].get)(category).astype(np.float32)
    grid = FireGrid(
        fuel >= 0, burn_minutes, spot_source, fire_cfg, np.random.default_rng(seed),
        edge_burn_cap=table.max_edge_burn[fuel], smoulder_min=smoulder if wet_smoulder_by_fuel else None,
    )  # fmt: skip
    grid.set_conditions(ros, wind_mps, wind_from_deg)
    return grid, cfg


def extents(grid: FireGrid, center: tuple[int, int]) -> dict[str, int]:
    """How far (cells) the fire reached from `center` towards N, S, E, W."""
    rows, cols = np.nonzero(np.isin(grid.state, [1, 2]))  # BURNING or BURNED
    dr, dc = rows - center[0], cols - center[1]
    return {
        "N": int(max(-dr.min(), 0)),
        "S": int(max(dr.max(), 0)),
        "E": int(max(dc.max(), 0)),
        "W": int(max(-dc.min(), 0)),
    }


def run(grid: FireGrid, minutes: int) -> None:
    for _ in range(minutes):
        grid.step(1.0)
