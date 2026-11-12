"""Per-tile real-geography table (SIM-V2 Phase 4b, D101): what a fire in the middle of each tile gets.

For a W × W window at the tile centre (W from configs, no map variation):
- nearest helibase (name, km) and nearest dip site (window water that passes the size rule, or the off-map
  list: sea, Qaraoun, Chabrouh), distance from the window centre;
- drivable road cells as % of the window;
- % of the window an engine can serve within 30 min: cells within hose reach (crew.hose_reach_cells) of a road
  cell reached by road in ≤ 30 min from the Civil Defense station (the scenario's station rule); with no
  station in the window, from every road cell on the window edge (the engine comes from outside).

Tiles without a frame-checked road cache are listed with "no roads". Writes experiments/<run>/geography.json
and geography.md.

    uv run python scripts/phase4b_geography.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M  # noqa: E402
from src.env.scenario import _station_cell  # noqa: E402
from src.experiments import new_run_dir  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.places import dippable_cells, nearest_place, offmap_dip_sites  # noqa: E402
from src.mapprep.roads import attach_roads  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.units.roadgraph import RoadGraph  # noqa: E402

REACH_MIN = 30.0


def tile_row(tile: TileMap, cfg: dict) -> dict:
    n = int(cfg["scenario"]["window"]["cells"])
    r0 = (tile.shape[0] - n) // 2
    c0 = (tile.shape[1] - n) // 2
    window = tile.crop(r0, c0, n)
    centre = n * CELL_SIZE_M / 2
    geo = cfg["scenario"]["real_geography"]
    base = nearest_place(cfg["units"]["helicopter"]["bases"], window)
    dips = [(s["name"], s["dist_km"]) for s in offmap_dip_sites(window, geo["dip_sites"])]
    cells = np.argwhere(dippable_cells(window, geo["dip_min_width_cells"]))
    if len(cells):
        d = np.hypot((cells[:, 0] + 0.5) * CELL_SIZE_M - centre, (cells[:, 1] + 0.5) * CELL_SIZE_M - centre)
        dips.append(("water in window", float(d.min()) / 1000.0))
    dip_name, dip_km = min(dips, key=lambda x: x[1])
    row = {"tile": tile.tile_id, "split": tile_split(tile, cfg), "tile_cells": tile.shape[0],
           "helibase": base["name"], "helibase_km": round(base["dist_km"], 1),
           "dip": dip_name, "dip_km": round(dip_km, 1)}  # fmt: skip
    if window.road_class is None:
        return dict(row, roads="no roads")
    graph = RoadGraph(window.road_class, cfg["units"]["roads"]["speed_kmh"])
    station = _station_cell(tile, (r0 + n // 2, c0 + n // 2), cfg["units"]["crew"]["station_min_cells"])
    if station and r0 <= station[0] < r0 + n and c0 <= station[1] < c0 + n:
        start = graph.nearest_road_cell(station[0] - r0, station[1] - c0)
        sources, start_from = [start] if start else [], "station"
    else:
        edge = [
            (int(r), int(c)) for r, c in np.argwhere(graph.speed > 0) if min(r, c) == 0 or max(r, c) == n - 1
        ]
        sources, start_from = edge, "window edge"
    minutes = graph.minutes_from(sources)
    reached = minutes <= REACH_MIN
    hose = int(cfg["units"]["crew"]["hose_reach_cells"])
    served = ndimage.distance_transform_edt(~reached) <= hose if reached.any() else reached
    return dict(row, roads="ok", road_pct=round(100 * graph.n_road_cells / n**2, 1), start=start_from,
                reach30_pct=round(100 * float(served.mean()), 1))  # fmt: skip


def main() -> None:
    cfg = load_config()
    rows = []
    for directory in sorted(MAPS_DIR.iterdir()):
        if not (directory / "meta.json").exists():
            continue
        tile = TileMap.load(directory)
        attach_roads(tile)
        rows.append(tile_row(tile, cfg))
        print(rows[-1], flush=True)
    run_dir = new_run_dir("phase4b_geography", cfg, seed=0)
    (run_dir / "geography.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    lines = ["| Tile | Split | Helibase (km) | Nearest dip (km) | Drivable road cells % | Served by road ≤ 30 min % (from) |",
             "|---|---|---|---|---|---|"]  # fmt: skip
    for r in rows:
        road = (
            f"{r['road_pct']} | {r['reach30_pct']} ({r['start']})" if r["roads"] == "ok" else "no roads | –"
        )
        lines.append(
            f"| {r['tile']} | {r['split']} | {r['helibase']} ({r['helibase_km']}) | {r['dip']} ({r['dip_km']}) | {road} |"
        )
    (run_dir / "geography.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
