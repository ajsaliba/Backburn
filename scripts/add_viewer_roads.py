"""Add real OpenStreetMap roads to the viewer's map files (decision D93).

For every web/public/data/maps/<map_id>.json of a real tile: downloads the tile's roads once
(cached in data/roads/<tile>.json.gz, frame-checked, D101), cuts them to the episode window, turns them like
the map (rot90/flip) and writes them as the map's optional `roads` field. Synthetic maps are skipped.
No episode is re-run; scripts/make_sample_episode.py calls the same function for new maps.

Usage:
    uv run --no-sync python scripts/add_viewer_roads.py            # every viewer map
    uv run --no-sync python scripts/add_viewer_roads.py --refresh  # download the roads again
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.mapprep.roads import add_roads_to_map_file  # noqa: E402

MAPS = ROOT / "web" / "public" / "data" / "maps"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--refresh", action="store_true", help="download again even if data/roads has the tile"
    )
    args = parser.parse_args()
    for path in sorted(MAPS.glob("*.json")):
        pieces = add_roads_to_map_file(path, refresh=args.refresh)
        print(
            f"{path.stem:<28} {pieces:>5} road pieces" if pieces else f"{path.stem:<28} skipped (synthetic)"
        )


if __name__ == "__main__":
    main()
