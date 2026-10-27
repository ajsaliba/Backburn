"""Real roads, tracks and footpaths from OpenStreetMap for the web viewer (decision D93).

The simulator has no road layer: engine crews move between per-minute positions, and the viewer
filled in the drive between them over open cells, so trucks cut through forest and between
houses. This module gives the viewer the real network:

1. `fetch_tile_roads`: download every OSM way tagged `highway=*` around a tile once (Overpass API)
   and cache it as compact polylines in the tile's own UTM metres (`data/roads/<tile>.json`, in git,
   so the viewer data rebuilds offline and identically).
2. `window_roads`: cut those polylines to an episode window and apply the same rot90/flip as the
   map, giving the optional `roads` field of a viewer map file (web/public/data/maps/*.json).

Viewer only: nothing here changes the physics, the observation or the episode format.
Road data (c) OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

from src.mapprep.variation import transform_point

ROADS_DIR = Path(__file__).resolve().parents[2] / "data" / "roads"

# Public Overpass servers, tried in order (the main one is often at capacity).
OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "COE550-Wildfire-RL/1.0 (LAU course project; road layer for a fire viewer)"

# Road classes, as the viewer draws them. OSM `highway` values not listed (construction, proposed,
# platform, ...) are dropped.
MAJOR, MINOR, TRACK, PATH = 1, 2, 3, 4
CLASS_NAMES = {MAJOR: "major", MINOR: "minor", TRACK: "track", PATH: "path"}
HIGHWAY_CLASS = {
    **dict.fromkeys(["motorway", "trunk", "primary", "secondary", "tertiary"], MAJOR),
    **dict.fromkeys(
        ["motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"], MAJOR
    ),
    **dict.fromkeys(["unclassified", "residential", "service", "living_street", "road"], MINOR),
    "track": TRACK,
    **dict.fromkeys(["path", "footway", "bridleway", "steps", "pedestrian", "cycleway"], PATH),
}

# ---------------------------------------------------------------- WGS84 -> UTM
# Snyder (1987), "Map Projections: A Working Manual", USGS PP 1395, eq. 8-9 to 8-10.
# Hand-written so the core environment needs no pyproj; tests check it against the tile builder.
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
UTM_K0 = 0.9996


def utm_forward(lat_deg, lon_deg, zone: int) -> tuple[np.ndarray, np.ndarray]:
    """Latitude/longitude (degrees, WGS84) -> UTM easting/northing (m), northern hemisphere."""
    e2 = WGS84_F * (2.0 - WGS84_F)
    ep2 = e2 / (1.0 - e2)
    phi = np.radians(np.asarray(lat_deg, dtype=float))
    lam = np.radians(np.asarray(lon_deg, dtype=float)) - math.radians(-183.0 + 6.0 * zone)
    sin_phi, cos_phi, tan_phi = np.sin(phi), np.cos(phi), np.tan(phi)
    n = WGS84_A / np.sqrt(1.0 - e2 * sin_phi**2)  # radius of curvature in the prime vertical
    t = tan_phi**2
    c = ep2 * cos_phi**2
    a = cos_phi * lam
    m = WGS84_A * (  # meridian arc length from the equator
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * np.sin(2 * phi)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * np.sin(4 * phi)
        - (35 * e2**3 / 3072) * np.sin(6 * phi)
    )
    easting = 500000.0 + UTM_K0 * n * (
        a + (1 - t + c) * a**3 / 6 + (5 - 18 * t + t**2 + 72 * c - 58 * ep2) * a**5 / 120
    )
    northing = UTM_K0 * (
        m
        + n
        * tan_phi
        * (
            a**2 / 2
            + (5 - t + 9 * c + 4 * c**2) * a**4 / 24
            + (61 - 58 * t + t**2 + 600 * c - 330 * ep2) * a**6 / 720
        )
    )
    return easting, northing


def utm_inverse(
    easting: float, northing: float, zone: int, guess: tuple[float, float]
) -> tuple[float, float]:
    """UTM -> lat/lon by Newton's method on `utm_forward` (only used for a few bounding-box corners)."""
    lat, lon = guess
    for _ in range(20):
        e0, n0 = (float(v) for v in utm_forward(lat, lon, zone))
        if abs(e0 - easting) < 0.01 and abs(n0 - northing) < 0.01:
            break
        h = 1e-5  # degrees, finite-difference Jacobian
        e_lat, n_lat = (float(v) for v in utm_forward(lat + h, lon, zone))
        e_lon, n_lon = (float(v) for v in utm_forward(lat, lon + h, zone))
        jac = np.array([[e_lat - e0, e_lon - e0], [n_lat - n0, n_lon - n0]]) / h
        step = np.linalg.solve(jac, np.array([easting - e0, northing - n0]))
        lat, lon = lat + float(step[0]), lon + float(step[1])
    return lat, lon


def utm_zone(crs: str) -> int:
    """'EPSG:326ZZ' (WGS84 / UTM zone ZZ north) -> ZZ."""
    code = int(crs.split(":")[1])
    if not 32601 <= code <= 32660:
        raise ValueError(f"{crs} is not a northern UTM zone (EPSG:326xx)")
    return code - 32600


# ---------------------------------------------------------------- download + cache


def _overpass(bbox: tuple[float, float, float, float]) -> tuple[dict, str]:
    """Every highway way in (south, west, north, east) with node coordinates; tries each server 3 times."""
    south, west, north, east = bbox
    query = f'[out:json][timeout:120];way["highway"]({south:.6f},{west:.6f},{north:.6f},{east:.6f});out tags geom;'
    body = urllib.parse.urlencode({"data": query}).encode()
    errors = []
    for attempt in range(3):
        for server in OVERPASS_SERVERS:
            request = urllib.request.Request(server, data=body, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    return json.loads(response.read().decode("utf-8")), server
            except Exception as exc:  # busy server (502/504), timeout, HTML error page...
                errors.append(f"{server}: {exc}")
        time.sleep(10 * 2**attempt)
    raise RuntimeError("no Overpass server answered:\n  " + "\n  ".join(errors[-4:]))


def fetch_tile_roads(tile_id: str, meta: dict, refresh: bool = False, margin_m: float = 300.0) -> dict:
    """Roads of one tile in tile metres (x east, y south of the tile's top-left corner), cached in data/roads.

    `meta` needs crs, transform, shape and center_latlon (a tile's meta.json or a viewer map's meta).
    """
    path = ROADS_DIR / f"{tile_id}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    zone = utm_zone(meta["crs"])
    cell = float(meta["transform"][0])
    e0, n0 = float(meta["transform"][2]), float(meta["transform"][5])
    rows, cols = meta["shape"]
    corners = [
        (e0 + dx, n0 - dy)
        for dx in (-margin_m, cols * cell + margin_m)
        for dy in (-margin_m, rows * cell + margin_m)
    ]
    latlon = [utm_inverse(e, n, zone, tuple(meta["center_latlon"])) for e, n in corners]
    bbox = (
        min(p[0] for p in latlon),
        min(p[1] for p in latlon),
        max(p[0] for p in latlon),
        max(p[1] for p in latlon),
    )
    osm, server = _overpass(bbox)

    ways = []
    for way in osm.get("elements", []):
        road_class = HIGHWAY_CLASS.get(way.get("tags", {}).get("highway", ""))
        geometry = way.get("geometry") or []
        if road_class is None or len(geometry) < 2:
            continue
        east, north = utm_forward([p["lat"] for p in geometry], [p["lon"] for p in geometry], zone)
        xy = np.column_stack([east - e0, n0 - north]).round(1)
        ways.append({"c": road_class, "p": xy.ravel().tolist()})
    out = {
        "tile_id": tile_id,
        "source": "OpenStreetMap contributors (ODbL 1.0) via the Overpass API",
        "server": server,
        "fetched": dt.date.today().isoformat(),
        "frame": "metres east (x) and south (y) of the tile's top-left corner, "
        f"origin E {e0:.3f} N {n0:.3f} in {meta['crs']}",
        "classes": {str(k): v for k, v in CLASS_NAMES.items()},
        "ways": ways,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8", newline="\n")
    return out


# ---------------------------------------------------------------- cut to a window


def _clip_segment(p: np.ndarray, q: np.ndarray, lo: float, hi: float) -> tuple[np.ndarray, np.ndarray] | None:
    """Liang-Barsky: the part of segment p-q inside the square [lo, hi]², or None."""
    t0, t1 = 0.0, 1.0
    d = q - p
    for axis in (0, 1):
        for sign, bound in ((-1.0, lo), (1.0, hi)):
            denom = sign * d[axis]
            num = bound - p[axis] if sign > 0 else p[axis] - bound
            if denom == 0.0:
                if num < 0.0:
                    return None
                continue
            t = num / denom
            if denom < 0.0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return None
    return p + t0 * d, p + t1 * d


def window_roads(
    roads: dict,
    window_origin: tuple[int, int],
    size_cells: int,
    k_rot90: int,
    flip: bool,
    cell_m: float = 30.0,
) -> list[dict]:
    """Polylines of the tile cut to the window and turned like the map: [{"c": class, "p": [x0, y0, ...]}].

    Coordinates are episode metres (x east, y south of the window's top-left corner), the frame of
    unit positions in the episode file. A road leaving and re-entering the window becomes two pieces.
    """
    size_m = size_cells * cell_m
    ox, oy = window_origin[1] * cell_m, window_origin[0] * cell_m
    out = []
    for way in roads["ways"]:
        pts = np.asarray(way["p"], dtype=float).reshape(-1, 2) - (ox, oy)
        piece: list[np.ndarray] = []
        for a, b in zip(pts[:-1], pts[1:], strict=True):
            clipped = _clip_segment(a, b, 0.0, size_m)
            if clipped is None:
                if len(piece) > 1:
                    out.append((way["c"], piece))
                piece = []
                continue
            ca, cb = clipped
            if piece and not np.allclose(piece[-1], ca):
                if len(piece) > 1:
                    out.append((way["c"], piece))
                piece = []
            if not piece:
                piece.append(ca)
            piece.append(cb)
        if len(piece) > 1:
            out.append((way["c"], piece))
    result = []
    for road_class, piece in out:
        flat = []
        for x, y in piece:
            tx, ty = transform_point(float(x), float(y), k_rot90, flip, size_m)
            flat += [round(tx, 1), round(ty, 1)]
        result.append({"c": road_class, "p": flat})
    return result


def add_roads_to_map_file(map_path: Path, refresh: bool = False) -> int:
    """Add the `roads` field to a viewer map file that knows its tile (crs, transform, window_origin).

    Returns the number of road pieces written (0 for synthetic maps, which have no georeference).
    """
    data = json.loads(map_path.read_text(encoding="utf-8"))
    meta = data["meta"]
    if not meta.get("crs") or "window_origin" not in meta:
        return 0
    tile_id = meta.get("parent_tile") or meta["tile_id"]
    roads = fetch_tile_roads(tile_id, meta, refresh=refresh)
    data["roads"] = window_roads(
        roads,
        tuple(meta["window_origin"]),
        data["size"][0],
        int(meta.get("rot90", 0)),
        bool(meta.get("flip", False)),
    )
    meta["roads_source"] = roads["source"]
    map_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return len(data["roads"])
