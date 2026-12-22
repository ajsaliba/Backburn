"""Side-by-side picture: the viewer's 2D map of an episode window next to a real topographic map of the same ground.

    uv run python scripts/viewer_topo_compare.py <map id> <viewer.png> <out.png> [--zoom 14]

VIEWER_PLAN V2 check: "screenshots next to a real topo map at the same north and scale". The viewer draws the episode
window in the map's own grid (UTM zone 36N, 30 m cells, north = grid north; demo episodes are true north, D171). This
script cuts the same square out of OpenTopoMap (© OpenStreetMap contributors, SRTM; map style © OpenTopoMap, CC BY-SA)
by re-projecting it into that grid, pixel by pixel. So both pictures show the same square of ground, the same way up
and at the same scale, and the comparison needs no guessing.

Reads the window's corner from the map file in web/public/data/maps/ (`meta.transform` of the parent tile +
`meta.window_origin`). Downloads about 16 map tiles at zoom 14 (~8 m per pixel) and caches them in
`data/raw/topo_tiles/` (gitignored). Nothing here touches the simulator.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "raw" / "topo_tiles"
TILE_URL = "https://tile.opentopomap.org/{z}/{x}/{y}.png"
USER_AGENT = "backburn-viewer-topo-check/1.0 (open-source project, https://github.com/ajsaliba/Backburn; a few tiles once)"
SIDE_PX = 720  # each picture of the pair is this many pixels square
ZONE_LON0 = 33.0  # UTM zone 36N central meridian (EPSG:32636)


def utm_to_latlon(e: np.ndarray, n: np.ndarray, lon0: float = ZONE_LON0) -> tuple[np.ndarray, np.ndarray]:
    """Inverse transverse Mercator on WGS84 (Snyder 1987, eqs. 8-18 to 8-25); northern hemisphere. Degrees out."""
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x = e - 500000.0
    m = n / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * np.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * np.sin(4 * mu)
        + (151 * e1**3 / 96) * np.sin(6 * mu)
    )
    c1 = ep2 * np.cos(phi1) ** 2
    t1 = np.tan(phi1) ** 2
    n1 = a / np.sqrt(1 - e2 * np.sin(phi1) ** 2)
    r1 = a * (1 - e2) / (1 - e2 * np.sin(phi1) ** 2) ** 1.5
    d = x / (n1 * k0)
    lat = phi1 - (n1 * np.tan(phi1) / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ep2) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ep2 - 3 * c1**2) * d**6 / 720
    )
    lon = (
        d
        - (1 + 2 * t1 + c1) * d**3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ep2 + 24 * t1**2) * d**5 / 120
    ) / np.cos(phi1)
    return np.degrees(lat), lon0 + np.degrees(lon)


def tile(z: int, x: int, y: int) -> Image.Image:
    """One map tile, from the cache or downloaded once (politely: a pause between downloads)."""
    path = CACHE / f"{z}_{x}_{y}.png"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            path.write_bytes(resp.read())
        time.sleep(0.5)
    return Image.open(io.BytesIO(path.read_bytes())).convert("RGB")


def topo_window(map_id: str, zoom: int) -> tuple[Image.Image, dict]:
    """The window of `map_id` cut out of OpenTopoMap, re-projected into the window's own grid (north up)."""
    meta = json.loads(
        (ROOT / "web" / "public" / "data" / "maps" / f"{map_id}.json").read_text(encoding="utf-8")
    )
    size_m = meta["size"][0] * meta["cell_m"]
    t = meta["meta"][
        "transform"
    ]  # parent tile: [cell, 0, east of the left edge, 0, -cell, north of the top edge]
    r0, c0 = meta["meta"]["window_origin"]
    east0 = t[2] + c0 * t[0]
    north0 = t[5] + r0 * t[4]
    # Ground point of every output pixel (pixel centres), then its lat / lon and its web-mercator pixel at `zoom`.
    s = (np.arange(SIDE_PX) + 0.5) / SIDE_PX * size_m
    ee, nn = np.meshgrid(east0 + s, north0 - s)
    lat, lon = utm_to_latlon(ee, nn)
    scale = 256 * 2**zoom
    px = (lon + 180) / 360 * scale
    py = (1 - np.log(np.tan(np.radians(lat)) + 1 / np.cos(np.radians(lat))) / math.pi) / 2 * scale
    tx0, ty0 = int(px.min() // 256), int(py.min() // 256)
    tx1, ty1 = int(px.max() // 256), int(py.max() // 256)
    mosaic = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            mosaic.paste(tile(zoom, tx, ty), ((tx - tx0) * 256, (ty - ty0) * 256))
    src = np.asarray(mosaic)
    ix = np.clip((px - tx0 * 256).astype(int), 0, src.shape[1] - 1)
    iy = np.clip((py - ty0 * 256).astype(int), 0, src.shape[0] - 1)
    centre_lat, centre_lon = utm_to_latlon(np.array(east0 + size_m / 2), np.array(north0 - size_m / 2))
    info = {
        "map": map_id,
        "window_m": size_m,
        "utm_top_left": [round(east0, 1), round(north0, 1)],
        "centre_latlon": [round(float(centre_lat), 5), round(float(centre_lon), 5)],
        "zoom": zoom,
        "tiles": (tx1 - tx0 + 1) * (ty1 - ty0 + 1),
    }
    return Image.fromarray(src[iy, ix]), info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("map_id")
    ap.add_argument("viewer_png")
    ap.add_argument("out_png")
    ap.add_argument("--zoom", type=int, default=14)
    args = ap.parse_args()
    topo, info = topo_window(args.map_id, args.zoom)
    viewer = Image.open(args.viewer_png).convert("RGB")
    corners_file = Path(
        f"{args.viewer_png}.json"
    )  # written by web/scripts/topo-shot.mjs: NW, NE, SE, SW in pixels
    if corners_file.exists():
        (nw, ne, se, sw) = json.loads(corners_file.read_text(encoding="utf-8"))["corners"]
        # PIL's QUAD maps the output square's corners (upper left, lower left, lower right, upper right) to these.
        quad = (*nw, *sw, *se, *ne)
        viewer = viewer.transform((SIDE_PX, SIDE_PX), Image.QUAD, quad, Image.BICUBIC)
    else:
        viewer = viewer.resize((SIDE_PX, SIDE_PX), Image.LANCZOS)
    # Third picture: the topo map with the map file's own OSM roads (episode metres, the lines the viewer draws) on
    # top in red. If the window's grid is placed right, the red lines lie on the topo map's own roads.
    roads = topo.copy()
    pen = ImageDraw.Draw(roads)
    k = SIDE_PX / info["window_m"]
    meta = json.loads(
        (ROOT / "web" / "public" / "data" / "maps" / f"{args.map_id}.json").read_text(encoding="utf-8")
    )
    for piece in meta.get("roads", []):
        if piece["c"] > 2:  # main roads and village streets: the ones OpenTopoMap draws clearly
            continue
        pts = [(piece["p"][i] * k, piece["p"][i + 1] * k) for i in range(0, len(piece["p"]), 2)]
        pen.line(pts, fill=(220, 20, 60), width=2)
    gap, foot = 16, 46
    out = Image.new("RGB", (3 * SIDE_PX + 2 * gap, SIDE_PX + foot), (14, 17, 22))
    out.paste(viewer, (0, 0))
    out.paste(topo, (SIDE_PX + gap, 0))
    out.paste(roads, (2 * (SIDE_PX + gap), 0))
    draw = ImageDraw.Draw(out)
    km = info["window_m"] / 1000
    draw.text(
        (8, SIDE_PX + 6),
        f"Viewer, 2D map (relief x1, north up): {args.map_id}, {km:.2f} km square",
        fill=(231, 234, 238),
    )
    draw.text(
        (SIDE_PX + gap + 8, SIDE_PX + 6),
        "OpenTopoMap, same square, re-projected to the same grid",
        fill=(231, 234, 238),
    )
    draw.text(
        (2 * (SIDE_PX + gap) + 8, SIDE_PX + 6),
        "The same, with the map file's roads (red) on top",
        fill=(231, 234, 238),
    )
    draw.text(
        (8, SIDE_PX + 24),
        "Map data (c) OpenStreetMap contributors, SRTM | map style (c) OpenTopoMap (CC BY-SA)",
        fill=(154, 165, 177),
    )
    out.save(args.out_png)
    print(json.dumps(info))


if __name__ == "__main__":
    sys.exit(main())
