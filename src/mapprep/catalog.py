"""ATLAS tile catalogue: which tiles exist, which split each belongs to, and loading them once per process (D162).

Before the system design pass these lived in ARENA's `src/env/scenario.py`, although they only concern maps: the tile
folder (`data/maps/`), the train / val / test split (the config is authoritative, not the stale `meta.json`), the fuel
layer re-derived from land cover with the current fuel models, the OSM road layer, and the per-process tile cache that
lets several envs of one worker share the ~300 MB of loaded tiles (D159). ARENA only *uses* the tiles to sample
scenarios; ATLAS owns getting them.

    from src.mapprep.catalog import MAPS_DIR, load_tiles, tile_split
    tiles = load_tiles("train", cfg)              # shared, never modified (crop copies)
"""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path

import numpy as np

from src.mapprep.roads import attach_roads
from src.mapprep.synthetic import landcover_to_layers, procedural_map
from src.mapprep.tilemap import TileMap

MAPS_DIR = Path(__file__).resolve().parents[2] / "data" / "maps"


_TILE_CACHE: OrderedDict[tuple, list[TileMap]] = OrderedDict()
TILE_CACHE_CONFIGS = 2  # tile sets kept per process: one per distinct config (training uses one)


def load_tiles(split: str, cfg: dict, source: str = "auto") -> list[TileMap]:
    """Tiles of one split, loaded once per process and config (D159), then shared by every env of that process.

    Why (measured 2026-11-11, W 192, Windows): each WildfireEnv loaded all ~60 training tiles itself, ~310 MB per env,
    so a worker process hosting several envs (RELAY `envs_per_worker`) would multiply that. Sharing is safe because an
    episode never changes a loaded tile: `TileMap.crop` copies the window's layers before variation touches them.
    The key is the whole config, so envs with different overrides (tests, sensitivity runs) never share tiles; only the
    last TILE_CACHE_CONFIGS configs are kept, so a test process does not pile up tile sets."""
    key = (split, source, str(MAPS_DIR), json.dumps(cfg, sort_keys=True, default=str))
    if key in _TILE_CACHE:
        _TILE_CACHE.move_to_end(key)
        return list(_TILE_CACHE[key])
    tiles = _load_tiles(split, cfg, source)
    _TILE_CACHE[key] = tiles
    while len(_TILE_CACHE) > TILE_CACHE_CONFIGS:
        _TILE_CACHE.popitem(last=False)
    return list(tiles)


def _load_tiles(split: str, cfg: dict, source: str = "auto") -> list[TileMap]:
    """Tiles of one split from data/maps/. `source="synthetic"` (or no built tiles) → procedural tiles."""
    tiles: list[TileMap] = []
    excluded = set((cfg.get("tile_bank") or {}).get("excluded") or [])  # D217: e.g. bank_38 (outside Lebanon)
    if source in ("auto", "tiles") and MAPS_DIR.exists():
        for directory in sorted(MAPS_DIR.iterdir()):
            if directory.name in excluded:
                continue
            if (directory / "meta.json").exists():
                tile = TileMap.load(directory)
                if tile_split(tile, cfg) == split:
                    attach_roads(tile)  # OSM road layer when data/roads has a frame-checked cache (D101)
                    tiles.append(tile)
    if source == "tiles" and not tiles:
        raise FileNotFoundError(f"no built '{split}' tiles in {MAPS_DIR}; run src.mapprep.build_tile")
    if not tiles:
        fuel_keys = list(cfg["fire"]["fuel_models"])
        offset = 0 if split == "train" else 10_000  # different procedural worlds for test
        tiles = [procedural_map(cfg["tiles"]["tile_cells"], offset + s, cfg, fuel_keys) for s in range(4)]
        for tile in tiles:
            tile.meta["split"] = split
    for tile in tiles:
        refresh_fuel(tile, cfg)
    return tiles


def tile_split(tile: TileMap, cfg: dict) -> str:
    """train | val | test. The CONFIG is authoritative (configs/tiles.yaml, then configs/tile_bank.yaml),
    not the meta.json written at build time — so moving a region to val/test can't be undone by a stale file."""
    named = cfg["tiles"]["tiles"].get(tile.tile_id)
    if named is not None:
        return named["split"]
    bank = cfg.get("tile_bank") or {}
    if tile.tile_id in (bank.get("tiles") or {}):
        return "train"
    return tile.meta.get("split", "train")


def refresh_fuel(tile: TileMap, cfg: dict) -> None:
    """Re-derive the fuel layer from land cover with the CURRENT configs.

    Why: a tile stores fuel as an index into the fuel-model list of configs/fire.yaml at build time.
    Adding a model (e.g. FM8) or remapping a class (villages FM9 → FM8) would silently shift those
    indices. Land cover is the raw data, so the fuel is always rebuilt from it at load time.
    """
    fuel_keys = list(cfg["fire"]["fuel_models"])
    layers = landcover_to_layers(tile.landcover, cfg["tiles"], fuel_keys)
    tile.fuel = layers["fuel"]
    tile.fuel_keys = fuel_keys
    # D216: the value layer too (the land values changed in Phase 5). Cedar cells are not a land-cover class: they are
    # the cells the build gave the cedar value of its time (`value_weights_built`, configs/tiles.yaml).
    built = cfg["tiles"].get("value_weights_built")
    if built is not None:
        now = float(cfg["tiles"]["value_weights"]["cedar"])
        cedar = np.isclose(tile.value, float(built["cedar"])) | np.isclose(tile.value, now)  # idempotent
        tile.value = layers["value"].astype(np.float32)
        tile.value[cedar] = now


def load_tile(tile_id: str, cfg: dict) -> TileMap:
    """One built tile, ready to crop: fuel re-derived with the current fuel models, OSM road layer attached (D101).

    Used to replay one explicit scenario (frozen sets, recorded scenarios). Not cached: it is called once per replay."""
    tile = TileMap.load(MAPS_DIR / tile_id)
    refresh_fuel(tile, cfg)
    attach_roads(tile)
    return tile
