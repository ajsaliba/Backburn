"""Tile bank: training tiles from all of Lebanon, with a geographic hold-out (FIX_BRIEF Phase 4).

Why: three hand-picked training tiles let the agent memorise one region. The bank slides a 256² tile
(7.68 km) over Lebanon and keeps the ones that look like a real initial-attack problem.

Steps (all deterministic, seed in configs/tile_bank.yaml):
1. Candidate centres every `stride_km` on the UTM 36N grid inside an approximate Lebanon polygon
   (the whole central 128² window must lie inside it, so no Syrian / Israeli land leaks in).
2. Screening on a coarse (`screening_res_m`) WorldCover mosaic read from the COGs' overviews (a few MB):
   central window ≥ min_burnable burnable, ≥ min_asset_cells village/farm cells, ≤ max_water water.
3. Geographic hold-out: drop candidates whose 256² tile comes within `holdout_buffer_km` of a test or
   validation tile (configs/tiles.yaml, split test|val).
4. Seeded greedy pick with ≥ min_spacing_km between centres, up to max_tiles.
5. `--build`: build each picked tile with src.mapprep.build_tile (same DEM + WorldCover sources, exact
   30 m reprojection), re-check the criteria on the real tile, save data/maps/<id>/ (gitignored).

Usage:
    uv run python scripts/build_tile_bank.py            # screen + pick → rewrites configs/tile_bank.yaml "tiles"
    uv run python scripts/build_tile_bank.py --build    # also (re)build every bank tile (~10 s each)
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.mapprep.build_tile import (  # noqa: E402  (also points PROJ at rasterio's own data)
    MAPS_DIR,
    _source_urls,
    build_tile,
)
from src.mapprep.synthetic import BUILT, CROP, WATER  # noqa: E402

BANK_FILE = ROOT / "configs" / "tile_bank.yaml"


def lebanon_grid(bank: dict, crs: str):
    """UTM bounding box (left, bottom, right, top) of the Lebanon polygon, plus the polygon in UTM."""
    from rasterio.warp import transform as warp_transform

    lats, lons = zip(*bank["lebanon_polygon_latlon"], strict=True)
    xs, ys = warp_transform("EPSG:4326", crs, list(lons), list(lats))
    poly = np.column_stack([xs, ys])
    return (min(xs), min(ys), max(xs), max(ys)), poly


def screening_landcover(bounds_utm, crs: str, res_m: float, sources: dict):
    """Coarse WorldCover mosaic over the bounds (mode resampling, read from COG overviews)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import from_bounds

    left, bottom, right, top = bounds_utm
    w, h = int(math.ceil((right - left) / res_m)), int(math.ceil((top - bottom) / res_m))
    dst_transform = from_origin(left, top, res_m, res_m)
    out = np.zeros((h, w), dtype=np.uint8)
    w_, s_, e_, n_ = transform_bounds(crs, "EPSG:4326", left, bottom, right, top, densify_pts=21)
    for url in _source_urls((s_, w_, n_, e_), sources)["worldcover"]:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4"):
            with rasterio.open(url) as src:
                b = transform_bounds(crs, src.crs, left, bottom, right, top, densify_pts=21)
                win = from_bounds(*b, src.transform).intersection(
                    rasterio.windows.Window(0, 0, src.width, src.height)
                )
                factor = max(1, int(res_m / 3 / abs(src.res[0] * 111_000)))  # read ~3 px per screening cell
                shape = (max(1, int(win.height // factor)), max(1, int(win.width // factor)))
                data = src.read(1, window=win, out_shape=shape, resampling=Resampling.mode)
                tf = src.window_transform(win) * src.window_transform(win).scale(
                    win.width / shape[1], win.height / shape[0]
                )
                part = np.zeros_like(out)
                reproject(data, part, src_transform=tf, src_crs=src.crs, src_nodata=0,
                          dst_transform=dst_transform, dst_crs=crs, dst_nodata=0,
                          resampling=Resampling.mode)  # fmt: skip
                out[out == 0] = part[out == 0]
    return out, dst_transform


def window_stats(landcover: np.ndarray, burnable_codes: list[int]) -> dict:
    """Share burnable / water and the number of asset (village or farm) cells in a land-cover window."""
    return {
        "burnable": float(np.isin(landcover, burnable_codes).mean()),
        "water": float((landcover == WATER).mean()),
        "asset_cells": int(np.isin(landcover, [BUILT, CROP]).sum()),
    }


def heldout_squares(cfg: dict, crs: str) -> list[tuple[float, float, float]]:
    """(x, y, half-size m) of every test / validation tile in UTM."""
    from rasterio.warp import transform as warp_transform

    half = cfg["tiles"]["tile_cells"] * 30.0 / 2
    out = []
    for spec in cfg["tiles"]["tiles"].values():
        if spec["split"] in ("test", "val"):
            xs, ys = warp_transform("EPSG:4326", crs, [spec["center"][1]], [spec["center"][0]])
            out.append((xs[0], ys[0], half))
    return out


def square_gap_m(ax: float, ay: float, ah: float, bx: float, by: float, bh: float) -> float:
    """Shortest distance between two axis-aligned squares (0 if they overlap)."""
    dx = max(0.0, abs(ax - bx) - ah - bh)
    dy = max(0.0, abs(ay - by) - ah - bh)
    return float(math.hypot(dx, dy))


def pick_tiles(cfg: dict, bank: dict) -> list[dict]:
    """Steps 1–4: candidate grid → polygon → screening → hold-out → seeded greedy spacing."""
    from matplotlib.path import Path as PolyPath
    from rasterio.warp import transform as warp_transform

    crs, crit = cfg["tiles"]["crs"], bank["criteria"]
    bounds, poly = lebanon_grid(bank, crs)
    inside = PolyPath(poly)
    res = bank["screening_res_m"]
    lc, tf = screening_landcover(bounds, crs, res, cfg["tiles"]["sources"])
    burnable_codes = [int(c) for c, s in cfg["tiles"]["landcover"].items() if s["fuel"] is not None]
    tile_half, win_half = cfg["tiles"]["tile_cells"] * 15.0, 128 * 15.0
    held = heldout_squares(cfg, crs)
    stride = bank["stride_km"] * 1000.0
    left, bottom, right, top = bounds
    candidates = []
    for y in np.arange(bottom + tile_half, top - tile_half + 1, stride):
        for x in np.arange(left + tile_half, right - tile_half + 1, stride):
            corners = [(x + dx, y + dy) for dx in (-win_half, win_half) for dy in (-win_half, win_half)]
            if not all(inside.contains_point(c) for c in corners + [(x, y)]):
                continue
            if any(
                square_gap_m(x, y, tile_half, hx, hy, hh) < bank["holdout_buffer_km"] * 1000
                for hx, hy, hh in held
            ):
                continue
            c0, r0 = int((x - win_half - tf.c) / res), int((tf.f - (y + win_half)) / res)
            n = int(2 * win_half / res)
            stats = window_stats(lc[r0 : r0 + n, c0 : c0 + n], burnable_codes)
            if (
                stats["burnable"] >= crit["min_burnable"]
                and stats["water"] <= crit["max_water"]
                and (stats["asset_cells"] >= crit["min_asset_cells"])
            ):
                candidates.append((x, y, stats))
    rng = np.random.default_rng(bank["seed"])
    order = rng.permutation(len(candidates))
    picked: list[tuple[float, float, dict]] = []
    for i in order:
        x, y, stats = candidates[i]
        if all(math.hypot(x - px, y - py) >= bank["min_spacing_km"] * 1000 for px, py, _ in picked):
            picked.append((x, y, stats))
        if len(picked) >= bank["max_tiles"]:
            break
    picked.sort(key=lambda p: (-p[1], p[0]))  # north → south, west → east (stable ids)
    lons, lats = warp_transform(crs, "EPSG:4326", [p[0] for p in picked], [p[1] for p in picked])
    print(f"candidates passing screening + hold-out: {len(candidates)} · picked {len(picked)}")
    return [
        {"id": f"bank_{i:02d}", "center": [round(lat, 4), round(lon, 4)],
         "screening": {k: round(v, 3) if isinstance(v, float) else v for k, v in st.items()}}
        for i, ((_, _, st), lat, lon) in enumerate(zip(picked, lats, lons, strict=True))
    ]  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--build", action="store_true", help="also build every bank tile into data/maps/")
    args = parser.parse_args()
    cfg = load_config()
    bank = yaml.safe_load(BANK_FILE.read_text(encoding="utf-8"))
    tiles = pick_tiles(cfg, bank)
    bank["tiles"] = {t["id"]: {"center": t["center"], "screening": t["screening"]} for t in tiles}
    text = BANK_FILE.read_text(encoding="utf-8").split("# ---- generated below")[0]
    text += "# ---- generated below by scripts/build_tile_bank.py (do not edit by hand) ----\n"
    text += yaml.safe_dump({"tiles": bank["tiles"]}, sort_keys=False, allow_unicode=True)
    BANK_FILE.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(tiles)} tiles to {BANK_FILE.relative_to(ROOT)}")
    if not args.build:
        return
    crit, kept = bank["criteria"], 0
    burnable_codes = [int(c) for c, s in cfg["tiles"]["landcover"].items() if s["fuel"] is not None]
    for tid, spec in bank["tiles"].items():
        cfg["tiles"]["tiles"][tid] = {
            "name": f"Lebanon tile bank {tid}",
            "center": spec["center"],
            "split": "train",
        }
        tile = build_tile(tid, cfg)
        st = window_stats(tile.landcover[64:192, 64:192], burnable_codes)
        ok = (
            st["burnable"] >= crit["min_burnable"]
            and st["water"] <= crit["max_water"]
            and (st["asset_cells"] >= crit["min_asset_cells"])
        )
        if ok:
            tile.save(MAPS_DIR / tid)
            kept += 1
        print(f"{tid}: {spec['center']} burnable {st['burnable']:.2f} water {st['water']:.2f} "
              f"assets {st['asset_cells']} → {'kept' if ok else 'REJECTED (exact criteria)'}")  # fmt: skip
    print(f"built {kept}/{len(bank['tiles'])} bank tiles")


if __name__ == "__main__":
    main()
