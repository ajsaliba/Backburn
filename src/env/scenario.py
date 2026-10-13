"""Per-episode scenario sampling (PROJECT.md §5.7).

An episode = one tile (training split only, unless evaluating), one window of 128×128 cells
centred on the (first) ignition, map variation, wind, moisture, start hour, dispatch delay and
dip-site distance. Everything comes from the episode's Generator, so a seed reproduces it.
The test set (frozen at end of W2) is a list of saved Scenario parameters for `split: test` tiles.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from src.contract import MAP_CELLS
from src.mapprep.synthetic import procedural_map
from src.mapprep.tilemap import TileMap
from src.mapprep.variation import rotate_bearing, vary

MAPS_DIR = Path(__file__).resolve().parents[2] / "data" / "maps"


@dataclass
class Scenario:
    tile_id: str
    window_origin: tuple[int, int]  # top-left (row, col) of the window in the tile
    ignitions: list[tuple[int, int]]  # (row, col) in the final (varied) window
    wind_speed_mps: float
    wind_from_deg: float  # meteorological "from" direction, already rotated with the map
    moisture: str  # very_dry | dry | moderate
    start_hour: float
    dispatch_delay_min: float
    dip_distance_km: float
    k_rot90: int = 0
    flip: bool = False
    variation_seed: int = 0
    hot_dry_wind: bool = False
    wind_shift: dict | None = None  # {"t_min": int, "new_from_deg": float}
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def load_tiles(split: str, cfg: dict, source: str = "auto") -> list[TileMap]:
    """Tiles of one split from data/maps/. `source="synthetic"` (or no built tiles) → procedural tiles."""
    tiles: list[TileMap] = []
    if source in ("auto", "tiles") and MAPS_DIR.exists():
        for directory in sorted(MAPS_DIR.iterdir()):
            if (directory / "meta.json").exists():
                tile = TileMap.load(directory)
                if tile.meta.get("split") == split:
                    tiles.append(tile)
    if source == "tiles" and not tiles:
        raise FileNotFoundError(f"no built '{split}' tiles in {MAPS_DIR}; run src.mapprep.build_tile")
    if not tiles:
        fuel_keys = list(cfg["fire"]["fuel_models"])
        offset = 0 if split == "train" else 10_000  # different procedural worlds for test
        tiles = [procedural_map(cfg["tiles"]["tile_cells"], offset + s, cfg, fuel_keys) for s in range(4)]
        for tile in tiles:
            tile.meta["split"] = split
    return tiles


def _ignition_weights(tile: TileMap, scen_cfg: dict) -> np.ndarray:
    """Where fires start: burnable cells, weighted by fire history and boosted near villages/farms."""
    ign = scen_cfg["ignition"]
    weights = tile.burnable.astype(np.float64)
    if ign["use_fire_history"]:
        weights *= tile.fire_history
    high_value = tile.value >= 20.0  # villages, cedars, farms
    if high_value.any():
        dist_m = distance_transform_edt(~high_value) * 30.0
        weights *= np.where(dist_m <= ign["near_value_radius_m"], ign["near_value_boost"], 1.0)
    weights[tile.value >= 20.0] *= 0.25  # start next to, not inside, the asset
    return weights


def _sample_wind(rng: np.random.Generator, wind_cfg: dict) -> tuple[float, float, bool]:
    """(speed m/s, from-direction degrees, hot-dry flag) from the climatology mixture."""
    hot = wind_cfg["hot_dry_wind"]
    if rng.random() < hot["prob"]:
        return (
            float(rng.uniform(*hot["speed_mps"])),
            float(rng.normal(hot["mean_deg"], hot["std_deg"]) % 360),
            True,
        )
    comps = wind_cfg["directions"]
    probs = np.array([c["weight"] for c in comps], dtype=float)
    comp = comps[rng.choice(len(comps), p=probs / probs.sum())]
    return (
        float(rng.uniform(*wind_cfg["speed_mps"])),
        float(rng.normal(comp["mean_deg"], comp["std_deg"]) % 360),
        False,
    )


def sample_scenario(rng: np.random.Generator, cfg: dict, tiles: list[TileMap]) -> tuple[Scenario, TileMap]:
    """Draw a scenario and build its 128×128 window (varied if enabled). Returns (scenario, window)."""
    scen_cfg = cfg["scenario"]
    tile = tiles[int(rng.integers(len(tiles)))]
    h, w = tile.shape
    half = MAP_CELLS // 2

    # 1) First ignition, far enough from the tile edge for a centred window.
    weights = _ignition_weights(tile, scen_cfg)
    inner = np.zeros_like(weights)
    inner[half : h - half + 1, half : w - half + 1] = weights[half : h - half + 1, half : w - half + 1]
    flat = inner.ravel() / inner.sum()
    r, c = np.unravel_index(int(rng.choice(flat.size, p=flat)), inner.shape)
    origin = (int(r) - half, int(c) - half)
    window = tile.crop(origin[0], origin[1], MAP_CELLS, suffix="")

    # 2) Map variation (training only). Track the ignition through rot90/flip with a marker array.
    marker = np.zeros((MAP_CELLS, MAP_CELLS), dtype=bool)
    marker[half, half] = True
    k_rot90, flip, var_seed = 0, False, int(rng.integers(2**31))
    if scen_cfg["variation"]["enabled"] and tile.meta.get("split") != "test":
        window, k_rot90, flip = vary(window, scen_cfg["variation"], np.random.default_rng(var_seed))
        marker = np.rot90(marker, k_rot90)
        marker = np.fliplr(marker) if flip else marker
    ignitions = [tuple(int(v) for v in np.argwhere(marker)[0])]

    # 3) Extra simultaneous fires (W4: 2, W5: up to 3), far enough apart.
    ign_cfg = scen_cfg["ignition"]
    extra_w = _ignition_weights(window, scen_cfg)
    for _ in range(ign_cfg["n_fires"] - 1):
        rows, cols = np.mgrid[0:MAP_CELLS, 0:MAP_CELLS]
        for ir, ic in ignitions:
            extra_w[np.maximum(abs(rows - ir), abs(cols - ic)) < ign_cfg["min_separation_cells"]] = 0.0
        if extra_w.sum() <= 0:
            break
        p = extra_w.ravel() / extra_w.sum()
        ignitions.append(tuple(int(v) for v in np.unravel_index(int(rng.choice(p.size, p=p)), extra_w.shape)))

    # 4) Weather, time, logistics.
    wind_speed, wind_from, hot = _sample_wind(rng, scen_cfg["wind"])
    wind_from = rotate_bearing(wind_from, k_rot90, flip)  # the wind turns with the map
    if hot:
        moisture = scen_cfg["wind"]["hot_dry_wind"]["moisture"]
    else:
        names = list(scen_cfg["moisture"]["probs"])
        probs = np.array([scen_cfg["moisture"]["probs"][n] for n in names], dtype=float)
        moisture = names[int(rng.choice(len(names), p=probs / probs.sum()))]
    shift_cfg = scen_cfg["wind"]["shift"]
    wind_shift = None
    if shift_cfg["enabled"]:
        delta = rng.uniform(*shift_cfg["delta_deg"]) * rng.choice([-1, 1])
        wind_shift = {
            "t_min": int(rng.integers(*shift_cfg["time_min"])),
            "new_from_deg": float((wind_from + delta) % 360),
        }

    scenario = Scenario(
        tile_id=tile.tile_id,
        window_origin=origin,
        ignitions=ignitions,
        wind_speed_mps=round(wind_speed, 2),
        wind_from_deg=round(wind_from, 1),
        moisture=moisture,
        start_hour=round(float(rng.uniform(*scen_cfg["start_hour"])), 2),
        dispatch_delay_min=float(
            rng.integers(scen_cfg["dispatch_delay_min"][0], scen_cfg["dispatch_delay_min"][1] + 1)
        ),
        dip_distance_km=round(float(rng.uniform(*scen_cfg["dip_site_distance_km"])), 2),
        k_rot90=k_rot90,
        flip=flip,
        variation_seed=var_seed,
        hot_dry_wind=hot,
        wind_shift=wind_shift,
    )
    window.tile_id = f"{tile.tile_id}_r{origin[0]}c{origin[1]}k{k_rot90}{'f' if flip else ''}"
    return scenario, window
