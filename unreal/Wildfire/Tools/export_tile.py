"""Export map tiles from the course repo (data/maps/<tile>/static.npz + meta.json) for the Unreal simulator.

Writes Data/Tiles/<tile>/:
    tile.json            id, name, split (train/val/test), centre lat/lon, CRS + affine transform, shape
    elevation.f32.bin    Copernicus DEM GLO-30, metres            float32, row-major, little-endian
    landcover.u8.bin     ESA WorldCover class code (10..100)       uint8
    canopy.f32.bin       canopy fraction 0-1                       float32
    value.f32.bin        value weight per cell (village 100, cedar 50, farm 20 ...)
    water_point.u8.bin   1 = crews can refill                      uint8
    dip_site.u8.bin      1 = helicopters can fill                  uint8

The fuel layer is NOT exported: the simulator re-derives fuel from land cover at load (decision of
2026-10-14), so a change of the fuel mapping can never be silently baked into old tiles.
The split comes from the repo's configs/tiles.yaml (not meta.json, decision 2026-10-14): tiles marked
"test" are the frozen held-out set and the simulator refuses them unless an evaluation explicitly
allows it; "val" tiles are for tuning / early stopping only.

Usage (needs numpy; the course repo's environment has it):
    uv run --no-sync python Tools/export_tile.py --repo C:/Users/anton/Desktop/Wildfire-Multi-Agent
    uv run --no-sync python Tools/export_tile.py --repo <repo> --tiles chouf_01 bentael_01
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np

LAYERS = {
    # npz key: (file name, dtype)
    "elevation": ("elevation.f32.bin", "<f4"),
    "landcover": ("landcover.u8.bin", "u1"),
    "canopy": ("canopy.f32.bin", "<f4"),
    "value": ("value.f32.bin", "<f4"),
    "water_point": ("water_point.u8.bin", "u1"),
    "dip_site": ("dip_site.u8.bin", "u1"),
}


def config_splits(repo: Path) -> dict[str, str]:
    """Tile -> split from configs/tiles.yaml (the source of truth; stale meta.json files must not leak)."""
    import yaml  # in the course repo's environment

    tiles = yaml.safe_load((repo / "configs" / "tiles.yaml").read_text(encoding="utf-8")).get("tiles", {})
    return {tile_id: spec.get("split", "train") for tile_id, spec in tiles.items()}


def export_tile(tile_dir: Path, out_root: Path, splits: dict[str, str]) -> dict:
    """Convert one tile folder; returns its tile.json content."""
    meta = json.loads((tile_dir / "meta.json").read_text(encoding="utf-8"))
    tile_id = meta.get("tile_id", tile_dir.name)
    if tile_id not in splits:
        raise ValueError(f"{tile_id} is not listed in configs/tiles.yaml: its split is unknown")
    with np.load(tile_dir / "static.npz") as layers:
        shape = layers["elevation"].shape
        out_dir = out_root / tile_id
        out_dir.mkdir(parents=True, exist_ok=True)
        for key, (file_name, dtype) in LAYERS.items():
            if key not in layers:
                continue
            array = np.ascontiguousarray(layers[key].astype(dtype))
            if array.shape != shape:
                raise ValueError(f"{tile_id}: layer {key} has shape {array.shape}, expected {shape}")
            array.tofile(out_dir / file_name)

    info = {
        "tile_id": tile_id,
        "name": meta.get("name", tile_id),
        "split": splits[tile_id],
        "center_latlon": meta.get("center_latlon"),
        "crs": meta.get("crs"),
        "transform": meta.get("transform"),
        "cell_m": meta.get("cell_m", 30.0),
        "shape": list(shape),
        "sources": meta.get("sources", {}),
        "cedar_cells": meta.get("cedar_cells"),
        "exported_from": str(tile_dir),
        "exported": dt.date.today().isoformat(),
    }
    (out_dir / "tile.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repo", type=Path, required=True, help="course repo root (contains data/maps)")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "Data" / "Tiles")
    parser.add_argument("--tiles", nargs="*", help="tile ids (default: every tile in data/maps)")
    args = parser.parse_args()

    maps = args.repo / "data" / "maps"
    tile_dirs = (
        [maps / t for t in args.tiles]
        if args.tiles
        else sorted(p for p in maps.iterdir() if (p / "meta.json").exists())
    )
    splits = config_splits(args.repo)
    for tile_dir in tile_dirs:
        info = export_tile(tile_dir, args.out, splits)
        print(
            f"{info['tile_id']:<20} split={info['split']:<6} shape={info['shape']}  -> {args.out / info['tile_id']}"
        )


if __name__ == "__main__":
    main()
