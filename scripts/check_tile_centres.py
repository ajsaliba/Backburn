"""Realism check for rebuilt tiles (SIM-V2, D90): the central 256² of a new tile must equal the old 256² tile.

Why: the 384² rebuild must show the SAME real place, only with more land around it. If the centre moved by one cell
or the reprojection drifted, every frozen fire would land on different terrain. This compares, cell for cell:

    raw layers   elevation · land cover · fuel · value · canopy · villages (built-up cells) · cedar reserves · water
    derived      crew water points · helicopter dip sites (from whole water bodies and village centres: a village or
                 lake cut by the old 256² edge is whole in the new tile, so these may move near that edge — reported
                 with the distance from the old edge and whether such a cut village / water body explains each
                 difference; not part of PASS)

PASS = every raw layer identical. Old tiles come from a backup folder (the bank tiles are gitignored).

    uv run python scripts/check_tile_centres.py --old data/cache/tiles256 damour_test horsh_ehden_test bank_00 ...
    uv run python scripts/check_tile_centres.py --old data/cache/tiles256 --all      # every tile in the backup
    → experiments/<stamp>_check_tile_centres/results.json + a printed table. Exit code 1 if a raw layer differs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, refresh_fuel  # noqa: E402
from src.mapprep.synthetic import BUILT, WATER  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402


def raw_layers(tile: TileMap, cedar_value: float) -> dict[str, np.ndarray]:
    """The layers that come straight from the source data (plus the per-cell rules applied to them)."""
    return {
        "elevation": tile.elevation,
        "landcover": tile.landcover,
        "fuel": tile.fuel,
        "value": tile.value,
        "canopy": tile.canopy,
        "villages": tile.landcover == BUILT,
        "reserves": tile.value == cedar_value,
        "water": tile.landcover == WATER,
    }


def hydrant_cells(landcover: np.ndarray, min_cells: int, keep) -> np.ndarray:
    """Hydrant cells (rounded village centroids, as in build_tile.water_layers) of the villages where keep(mask)."""
    labels, n = ndimage.label(landcover == BUILT)
    out = np.zeros(landcover.shape, dtype=bool)
    for i in range(1, n + 1):
        village = labels == i
        if village.sum() >= min_cells and keep(village):
            r, c = ndimage.center_of_mass(village)
            out[int(round(r)), int(round(c))] = True
    return out


def cut_by_old_edge(old: TileMap, new: TileMap, off: int, min_cells: int) -> np.ndarray:
    """Centre cells where a water-point difference is expected: the new hydrant of a village that crosses the old
    edge, the old hydrant of a village the old edge cut, or a water body that crosses the old edge."""
    n = old.shape[0]
    centre = np.zeros(new.shape, dtype=bool)
    centre[off : off + n, off : off + n] = True
    edge = np.zeros((n, n), dtype=bool)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    ok = hydrant_cells(new.landcover, min_cells, lambda v: (v & centre).any() and (v & ~centre).any())
    ok = ok[off : off + n, off : off + n] | hydrant_cells(
        old.landcover, min_cells, lambda v: (v & edge).any()
    )
    labels, _ = ndimage.label(new.landcover == WATER)
    crossing = np.intersect1d(
        np.unique(labels[centre & (labels > 0)]), np.unique(labels[~centre & (labels > 0)])
    )
    return ok | np.isin(labels, crossing)[off : off + n, off : off + n]


def compare_tile(tile_id: str, old_dir: Path, cfg: dict) -> dict:
    """Cell-for-cell comparison of the old tile with the same-size centre of the new tile."""
    old, new = TileMap.load(old_dir / tile_id), TileMap.load(MAPS_DIR / tile_id)
    refresh_fuel(old, cfg)  # stored fuel indices can be stale (FM8 added); land cover is the raw data
    refresh_fuel(new, cfg)
    n, size = old.shape[0], new.shape[0]
    off = (size - n) // 2
    centre = new.crop(off, off, n, suffix="")
    cedar = float(cfg["tiles"]["value_weights"]["cedar"])
    raw = {}
    for name, a in raw_layers(old, cedar).items():
        b = raw_layers(centre, cedar)[name]
        raw[name] = int((a != b).sum())
    rows, cols = np.indices((n, n))
    edge_dist = np.minimum.reduce([rows, cols, n - 1 - rows, n - 1 - cols])
    explained = cut_by_old_edge(old, new, off, int(cfg["tiles"]["village_min_cells"]))
    derived = {}
    for name in ("water_point", "dip_site"):
        diff = getattr(old, name) != getattr(centre, name)
        derived[name] = {
            "cells_differ": int(diff.sum()),
            "max_cells_from_old_edge": int(edge_dist[diff].max()) if diff.any() else None,
            "not_explained_by_old_edge": int((diff & ~explained).sum()),
        }
    return {
        "tile": tile_id,
        "old_cells": n,
        "new_cells": size,
        "raw_cells_differ": raw,
        "derived": derived,
        "pass": all(v == 0 for v in raw.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("tiles", nargs="*")
    parser.add_argument(
        "--old", type=Path, required=True, help="folder with the old tiles (<id>/meta.json ...)"
    )
    parser.add_argument("--all", action="store_true", help="every tile found in --old")
    args = parser.parse_args()
    cfg = load_config()
    ids = sorted(d.name for d in args.old.iterdir() if (d / "meta.json").exists()) if args.all else args.tiles
    results = [compare_tile(t, args.old, cfg) for t in ids]
    for r in results:
        bad = {k: v for k, v in r["raw_cells_differ"].items() if v}
        moved = {k: v["cells_differ"] for k, v in r["derived"].items() if v["cells_differ"]}
        print(f"{r['tile']:>17} {r['old_cells']}² in {r['new_cells']}² {'PASS' if r['pass'] else 'FAIL'}"
              f"{'  raw differs: ' + str(bad) if bad else ''}{'  derived differs: ' + str(moved) if moved else ''}")  # fmt: skip
    passed = sum(r["pass"] for r in results)
    unexplained = sum(v["not_explained_by_old_edge"] for r in results for v in r["derived"].values())
    print(
        f"derived differences not explained by a village / water body cut by the old edge: {unexplained} cells"
    )
    print(f"{passed}/{len(results)} tiles PASS (raw layers identical)")

    from src.experiments import new_run_dir

    run_dir = new_run_dir("check_tile_centres", cfg, seed=0)
    out = {"old_dir": str(args.old), "passed": passed, "tiles": len(results), "results": results}
    (run_dir / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"→ {run_dir.relative_to(ROOT)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
