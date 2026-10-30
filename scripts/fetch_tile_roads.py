"""Download (once) the OpenStreetMap roads of every built tile, and the coastline, into data/ (D101).

A tile whose cache passes the frame check (same CRS, covers the 384² tile) is skipped; old caches made for
the 256² tiles fail it and are downloaded again. Overpass is a shared public service: one request at a time,
with a pause between tiles. Prints the size and time per tile; stops before passing --max-mb. A tile that fails
(server down, DNS) is logged and retried after the others (--retries rounds); re-running the script resumes, because
tiles with a good cache are skipped.

    uv run python scripts/fetch_tile_roads.py                 # every tile in data/maps + the coastline
    uv run python scripts/fetch_tile_roads.py bentael_01 akkar_01
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.mapprep.places import fetch_coastline  # noqa: E402
from src.mapprep.roads import ROADS_DIR, _cache_path, fetch_tile_roads, load_tile_roads  # noqa: E402

MAPS = ROOT / "data" / "maps"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("tiles", nargs="*", help="tile ids (default: every tile in data/maps)")
    parser.add_argument("--pause", type=float, default=3.0, help="seconds between Overpass requests")
    parser.add_argument("--max-mb", type=float, default=1000.0, help="stop before the downloads pass this")
    parser.add_argument("--retries", type=int, default=3, help="extra rounds for tiles that failed")
    args = parser.parse_args()

    coast = fetch_coastline()
    print(f"coastline: {coast.relative_to(ROOT)} ({coast.stat().st_size / 1e6:.2f} MB)")
    tiles = args.tiles or sorted(d.name for d in MAPS.iterdir() if (d / "meta.json").exists())
    total_mb, t_start = 0.0, time.time()
    for attempt in range(1 + args.retries):
        failed = []
        for tile_id in tiles:
            meta = json.loads((MAPS / tile_id / "meta.json").read_text(encoding="utf-8"))
            if load_tile_roads(tile_id, meta) is not None:
                print(f"{tile_id}: cache OK (frame check passed)", flush=True)
                continue
            if total_mb >= args.max_mb:
                print(f"stopping: {total_mb:.0f} MB downloaded ≥ --max-mb {args.max_mb:.0f}")
                return
            t0 = time.time()
            try:
                roads = fetch_tile_roads(tile_id, meta, refresh=True)
            except Exception as err:  # noqa: BLE001 — a public server can fail in many ways; log and retry later
                print(
                    f"{tile_id}: FAILED ({type(err).__name__}: {err}) · {time.time() - t0:.0f} s", flush=True
                )
                failed.append(tile_id)
                time.sleep(args.pause)
                continue
            size_mb = _cache_path(tile_id).stat().st_size / 1e6
            total_mb += size_mb  # gzipped size on disk; the transfer is ~5x (uncompressed JSON)
            print(f"{tile_id}: {len(roads['ways'])} ways · {size_mb:.2f} MB gz · {time.time() - t0:.0f} s · "
                  f"total {total_mb:.1f} MB · {time.time() - t_start:.0f} s", flush=True)  # fmt: skip
            time.sleep(args.pause)
        if not failed:
            break
        print(f"round {attempt + 1}: {len(failed)} failed: {' '.join(failed)}", flush=True)
        tiles = failed
    print(f"done: {total_mb:.1f} MB gz in {ROADS_DIR.relative_to(ROOT)} · {time.time() - t_start:.0f} s")


if __name__ == "__main__":
    main()
