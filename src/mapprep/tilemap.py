"""TileMap: the static layers of one map (PROJECT.md §5.2), plus save/load and cropping.

A tile is bigger than the 128-cell window; each episode crops a window centred on the fire.
Layers (all [H, W]):
    elevation  float32  metres
    fuel       int8     index into `fuel_keys` (configs/fire.yaml), −1 = non-fuel
    landcover  uint8    ESA WorldCover class code (10 tree, 20 shrub, ..., 50 built-up)
    canopy     float32  canopy cover fraction 0–1 (tree drawing in the viewer, map variation)
    value      float32  value weight (village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3)
    load_mult  float32  fuel-load multiplier (1.0 = standard fuel model; map variation changes it)
    water_point bool    crews can refill here
    dip_site   bool     helicopters can fill here (sea / large reservoir)
    fire_history float32 relative ignition density (NASA FIRMS); all ones if unknown
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

LAYERS = [
    "elevation",
    "fuel",
    "landcover",
    "canopy",
    "value",
    "load_mult",
    "water_point",
    "dip_site",
    "fire_history",
]


@dataclass
class TileMap:
    tile_id: str
    fuel_keys: list[str]
    elevation: np.ndarray
    fuel: np.ndarray
    landcover: np.ndarray
    canopy: np.ndarray
    value: np.ndarray
    load_mult: np.ndarray
    water_point: np.ndarray
    dip_site: np.ndarray
    fire_history: np.ndarray
    meta: dict = field(default_factory=dict)  # name, centre lat/lon, crs, bbox, split, source...
    # OSM road class per cell (0 none, 1 major, 2 minor, 3 track, 4 path; src/mapprep/roads.py, D101). Not in
    # static.npz: attached from data/roads/ when the tiles are loaded for the env; None = no road data.
    road_class: np.ndarray | None = None
    # The same roads as polylines in tile metres ({"ways": [{"c": class, "p": [x0, y0, ...]}], ...}, the frame-checked
    # cache): the line the trucks drive on (D123). Kept as is by crop / transformed; the env cuts it to the window.
    road_ways: dict | None = None

    @property
    def shape(self) -> tuple[int, int]:
        return self.elevation.shape

    @property
    def burnable(self) -> np.ndarray:
        return self.fuel >= 0

    def crop(self, row0: int, col0: int, size: int, suffix: str = "") -> TileMap:
        """A size×size window with top-left (row0, col0). Must lie inside the tile."""
        h, w = self.shape
        if not (0 <= row0 and 0 <= col0 and row0 + size <= h and col0 + size <= w):
            raise ValueError(f"window {row0},{col0}+{size} outside tile {h}x{w}")
        layers = {name: getattr(self, name)[row0 : row0 + size, col0 : col0 + size].copy() for name in LAYERS}
        meta = dict(self.meta, window_origin=[row0, col0], parent_tile=self.tile_id)
        if self.road_class is not None:
            layers["road_class"] = self.road_class[row0 : row0 + size, col0 : col0 + size].copy()
        return replace(self, tile_id=self.tile_id + suffix, meta=meta, **layers)

    def transformed(self, k_rot90: int, flip: bool) -> TileMap:
        """Rotate counter-clockwise by k×90° then optionally flip left-right (map variation)."""

        def tf(a: np.ndarray) -> np.ndarray:
            out = np.rot90(a, k_rot90)
            return np.ascontiguousarray(np.fliplr(out) if flip else out)

        layers = {name: tf(getattr(self, name)) for name in LAYERS}
        if self.road_class is not None:
            layers["road_class"] = tf(self.road_class)
        return replace(self, meta=dict(self.meta, rot90=k_rot90, flip=flip), **layers)

    # ------------------------------------------------------------ files
    def save(self, directory: Path) -> None:
        """Write static.npz (layers) + meta.json (ids, fuel keys, provenance)."""
        directory.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(directory / "static.npz", **{name: getattr(self, name) for name in LAYERS})
        meta = dict(self.meta, tile_id=self.tile_id, fuel_keys=self.fuel_keys, shape=list(self.shape))
        (directory / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> TileMap:
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
        with np.load(directory / "static.npz") as data:
            layers = {name: data[name] for name in LAYERS}
        return cls(tile_id=meta["tile_id"], fuel_keys=meta["fuel_keys"], meta=meta, **layers)
