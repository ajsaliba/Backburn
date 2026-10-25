"""Download, once, the whole DEM + WorldCover source files that the tiles need (SIM-V2, D90).

Why: src.mapprep.build_tile can read the source COGs straight over HTTP, but that fetches the same blocks again for
every tile (~50 MB per 384² tile, ~3 GB for the 60-tile bank, measured 2026-10-25). The 4 DEM + 2 WorldCover files
covering every bank and test tile are 233 MB together. Saved to data/raw/sources/ (gitignored); build_tile then
opens the local copy instead of the URL. Same files, same pixels: the tiles come out identical.

    uv run python scripts/fetch_tile_sources.py            # list the files + sizes, download the missing ones
    uv run python scripts/fetch_tile_sources.py --dry-run  # list only (HTTP HEAD, nothing downloaded)
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_tile_bank import BANK_FILE, bank_tile_cells, utm_xy  # noqa: E402
from src.config import load_config  # noqa: E402
from src.mapprep.build_tile import (  # noqa: E402
    LOCAL_SOURCES_DIR,
    _grid_bounds_latlon,
    _source_urls,
    _target_grid,
)


def needed_urls(cfg: dict) -> list[str]:
    """Every source file that overlaps a named tile (configs/tiles.yaml) or a bank tile, at its built size."""
    tiles, crs = cfg["tiles"], cfg["tiles"]["crs"]
    bank = yaml.safe_load(BANK_FILE.read_text(encoding="utf-8"))
    sizes = {tid: (s["center"], int(tiles["tile_cells"])) for tid, s in tiles["tiles"].items()}
    for tid, s in bank["tiles"].items():
        cells = bank_tile_cells(utm_xy(s["center"], crs), cfg, float(bank["holdout_buffer_km"]))
        sizes[tid] = (s["center"], cells)
    urls: set[str] = set()
    for (lat, lon), cells in sizes.values():
        bounds = _grid_bounds_latlon(_target_grid(lat, lon, cells, 30.0, crs), crs, cells)
        for group in _source_urls(bounds, tiles["sources"]).values():
            urls.update(group)
    return sorted(urls)


def remote_size(url: str) -> int | None:
    """Content-Length from an HTTP HEAD request, or None if there is no such file (open sea for the DEM)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return int(r.headers["Content-Length"])
    except urllib.error.HTTPError:
        return None


def download(url: str, size: int, target: Path) -> None:
    """Stream the file to target (via a .part file, so a broken download never looks complete)."""
    part = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)
    if part.stat().st_size != size:
        raise RuntimeError(f"{url}: got {part.stat().st_size} bytes, expected {size}")
    part.replace(target)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    LOCAL_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    total = fetched = 0
    for url in needed_urls(load_config()):
        name = url.rsplit("/", 1)[-1]
        size = remote_size(url)
        if size is None:
            print(f"{name}: no such file (open sea), skipped")
            continue
        total += size
        target = LOCAL_SOURCES_DIR / name
        have = target.exists() and target.stat().st_size == size
        print(
            f"{name}: {size / 1e6:.1f} MB {'(have it)' if have else '(dry run)' if args.dry_run else '→ downloading'}"
        )
        if not have and not args.dry_run:
            download(url, size, target)
            fetched += size
    print(
        f"total {total / 1e6:.1f} MB · downloaded now {fetched / 1e6:.1f} MB → {LOCAL_SOURCES_DIR.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
