"""Add a Sentinel-2 true-colour picture of the ground to each viewer map (viewer batch V2b, D181).

    uv run --no-sync python scripts/add_viewer_imagery.py            # every real map in web/public/data/maps/
    uv run --no-sync python scripts/add_viewer_imagery.py --refresh  # download again

For every real map: downloads "Sentinel-2 cloudless" (EOX IT Services, a cloud-free yearly mosaic of Sentinel-2
true-colour images, 10 m) for the episode window AND one window's width around it (3 × 3 windows = 17.28 km square),
re-projects it into the map's own grid (UTM 36N, north up, the grid the viewer draws) at 10 m per pixel and writes

    web/public/data/imagery/<map_id>.jpg    1728 × 1728 px
    web/public/data/imagery/<map_id>.json   where the picture lies (episode metres), source, licence

The viewer drapes it over the terrain as the ground's base colour (web/src/lib/imagery.ts). Visual only: the
simulator never reads it. Synthetic maps are skipped (they are not real places).

Source and licence: Sentinel-2 cloudless 2024 by EOX IT Services GmbH (https://s2maps.eu), contains modified
Copernicus Sentinel data 2024, CC BY-NC-SA 4.0 (non-commercial, share alike, credit). It is a mosaic of the least
cloudy pixels of the whole year, not a summer-only composite: winter-green fields can appear in it.
The raw download is cached in data/raw/imagery/ (gitignored).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.viewer_topo_compare import utm_to_latlon  # noqa: E402

MAPS = ROOT / "web" / "public" / "data" / "maps"
OUT = ROOT / "web" / "public" / "data" / "imagery"
CACHE = ROOT / "data" / "raw" / "imagery"
WMS = "https://tiles.maps.eox.at/wms"
LAYER = "s2cloudless-2024"
YEAR = 2024
PIXEL_M = 10  # Sentinel-2's own ground resolution
AROUND = 1  # windows of land kept around the episode window on every side
SOURCE_PX = (
    2048  # size of the downloaded lat / lon picture (finer than the output, so re-projecting loses little)
)
USER_AGENT = "wildfire-viewer-imagery/1.0 (course project, one picture per map)"


def fetch(bbox: tuple[float, float, float, float], cache: Path, refresh: bool) -> Image.Image:
    """The mosaic for a lon / lat box (west, south, east, north), SOURCE_PX square, from the cache or the WMS."""
    if refresh or not cache.exists():
        query = urllib.parse.urlencode(
            {
                "service": "WMS",
                "version": "1.1.1",
                "request": "GetMap",
                "layers": LAYER,
                "styles": "",
                "srs": "EPSG:4326",
                "bbox": ",".join(f"{v:.7f}" for v in bbox),
                "width": SOURCE_PX,
                "height": SOURCE_PX,
                "format": "image/jpeg",
            }
        )
        req = urllib.request.Request(f"{WMS}?{query}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as resp:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(resp.read())
    return Image.open(io.BytesIO(cache.read_bytes())).convert("RGB")


def add_imagery(map_path: Path, refresh: bool) -> dict | None:
    """Write the picture and its description for one map file; None for a synthetic map."""
    meta = json.loads(map_path.read_text(encoding="utf-8"))
    info = meta["meta"]
    if "transform" not in info or "window_origin" not in info:
        return None
    size_m = meta["size"][0] * meta["cell_m"]
    t = info["transform"]  # parent tile: [cell, 0, east of its left edge, 0, -cell, north of its top edge]
    r0, c0 = info["window_origin"]
    east0 = t[2] + c0 * t[0] - AROUND * size_m  # the picture's top-left corner (UTM metres)
    north0 = t[5] + r0 * t[4] + AROUND * size_m
    side_m = (1 + 2 * AROUND) * size_m
    side_px = int(round(side_m / PIXEL_M))
    s = (np.arange(side_px) + 0.5) * PIXEL_M
    ee, nn = np.meshgrid(east0 + s, north0 - s)
    lat, lon = utm_to_latlon(ee, nn)
    pad = 0.002  # degrees (~200 m) around the square, so every pixel has a source pixel
    bbox = (float(lon.min()) - pad, float(lat.min()) - pad, float(lon.max()) + pad, float(lat.max()) + pad)
    src = np.asarray(fetch(bbox, CACHE / f"{map_path.stem}_{LAYER}.jpg", refresh))
    # Plain lat / lon picture: columns are linear in longitude, rows in latitude (top = north). Bilinear sampling.
    fx = (lon - bbox[0]) / (bbox[2] - bbox[0]) * SOURCE_PX - 0.5
    fy = (bbox[3] - lat) / (bbox[3] - bbox[1]) * SOURCE_PX - 0.5
    x0 = np.clip(np.floor(fx).astype(int), 0, SOURCE_PX - 2)
    y0 = np.clip(np.floor(fy).astype(int), 0, SOURCE_PX - 2)
    u = np.clip(fx - x0, 0, 1)[..., None]
    v = np.clip(fy - y0, 0, 1)[..., None]
    top = src[y0, x0] * (1 - u) + src[y0, x0 + 1] * u
    bottom = src[y0 + 1, x0] * (1 - u) + src[y0 + 1, x0 + 1] * u
    out = (top * (1 - v) + bottom * v).round().astype(np.uint8)
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(OUT / f"{map_path.stem}.jpg", quality=86, optimize=True)
    side = {
        "file": f"{map_path.stem}.jpg",
        "x0": -AROUND * size_m,  # episode metres of the picture's top-left corner (the window starts at 0, 0)
        "y0": -AROUND * size_m,
        "size_m": side_m,
        "pixels": side_px,
        "pixel_m": PIXEL_M,
        "source": f"Sentinel-2 cloudless {YEAR} by EOX IT Services GmbH (https://s2maps.eu), contains modified Copernicus Sentinel data {YEAR}",
        "licence": "CC BY-NC-SA 4.0",
        "note": "least-cloudy pixels of the whole year, not a summer-only composite",
    }
    (OUT / f"{map_path.stem}.json").write_text(json.dumps(side, indent=1), encoding="utf-8")
    return side


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--refresh", action="store_true", help="download again even if data/raw/imagery has it"
    )
    args = parser.parse_args()
    for path in sorted(MAPS.glob("*.json")):
        side = add_imagery(path, args.refresh)
        size = (OUT / f"{path.stem}.jpg").stat().st_size / 1e6 if side else 0
        print(
            f"{path.stem:<28} {side['pixels']} px, {size:.2f} MB"
            if side
            else f"{path.stem:<28} skipped (synthetic)"
        )


if __name__ == "__main__":
    main()
