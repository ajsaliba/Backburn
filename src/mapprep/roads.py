"""Real roads, tracks and footpaths from OpenStreetMap, for the simulator and the web viewer (D93, D101).

1. `fetch_tile_roads`: download every OSM way tagged `highway=*` around a tile once (Overpass API)
   and cache it as compact polylines in the tile's own UTM metres (`data/roads/<tile>.json.gz`, in
   git, so maps rebuild offline and identically).
2. Frame check (D101): a cache records its CRS, origin and the area it covers. It is used for a tile
   only if it covers that tile in the same CRS; its polylines are then translated into the tile's
   frame. (The first caches were made for the 256² tiles, 1,920 m off the 384² frame, and did not
   cover the outer ring; nothing checked that.)
3. `road_class_grid`: the polylines rasterised onto the tile's 30 m cells (best class per cell),
   the road layer the simulator's units use (`TileMap.road_class`).
4. `window_roads`: cut those polylines to an episode window and apply the same rot90/flip as the
   map, giving the optional `roads` field of a viewer map file (web/public/data/maps/*.json).

Road data (c) OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright).
"""

from __future__ import annotations

import datetime as dt
import gzip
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
USER_AGENT = "Backburn/1.0 (open-source project, https://github.com/ajsaliba/Backburn; road layer for a fire viewer)"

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


def _servers_alive_first(timeout_s: float = 8.0) -> list[str]:
    """Overpass servers whose /status answers within timeout_s first, then the rest (a dead server costs 180 s)."""
    alive = []
    for server in OVERPASS_SERVERS:
        request = urllib.request.Request(
            server.replace("/interpreter", "/status"), headers={"User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_s):
                alive.append(server)
        except Exception:  # down, busy or blocked: try it last
            pass
    return alive + [s for s in OVERPASS_SERVERS if s not in alive]


def _overpass(bbox: tuple[float, float, float, float], selector: str = '["highway"]') -> tuple[dict, str]:
    """Every way matching `selector` in (south, west, north, east) with node coordinates; tries each server 3 times."""
    south, west, north, east = bbox
    query = (
        f"[out:json][timeout:120];way{selector}({south:.6f},{west:.6f},{north:.6f},{east:.6f});out tags geom;"
    )
    body = urllib.parse.urlencode({"data": query}).encode()
    errors = []
    for attempt in range(3):
        for server in _servers_alive_first():
            request = urllib.request.Request(server, data=body, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    return json.loads(response.read().decode("utf-8")), server
            except Exception as exc:  # busy server (502/504), timeout, HTML error page...
                errors.append(f"{server}: {exc}")
        time.sleep(10 * 2**attempt)
    raise RuntimeError("no Overpass server answered:\n  " + "\n  ".join(errors[-4:]))


def _cache_path(tile_id: str) -> Path | None:
    """The tile's road cache: gzipped (D101) or the first plain-JSON caches (D93); None if there is none."""
    for path in (ROADS_DIR / f"{tile_id}.json.gz", ROADS_DIR / f"{tile_id}.json"):
        if path.exists():
            return path
    return None


def read_cache(path: Path) -> dict:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def cache_frame(cache: dict) -> tuple[str, float, float, list[float] | None]:
    """(crs, origin E, origin N, covered area [x0, y0, x1, y1] in cache metres or None if unknown)."""
    if "origin_e" in cache:
        return cache["crs"], float(cache["origin_e"]), float(cache["origin_n"]), cache.get("covers_m")
    # First caches (D93): only the frame sentence, no coverage.
    words = cache["frame"].split()
    return words[-1], float(words[words.index("E") + 1]), float(words[words.index("N") + 1]), None


def fit_roads_to_tile(cache: dict, meta: dict) -> dict | None:
    """The cache's roads in this tile's frame, or None if the cache cannot serve this tile (D101).

    Same CRS required. The cache must cover the whole tile; a cache with unknown coverage (D93) is
    accepted only for exactly its own origin. Translation is exact: both frames are the same UTM grid.
    """
    crs, ce, cn, covers = cache_frame(cache)
    if crs != meta["crs"]:
        return None
    cell = float(meta["transform"][0])
    te, tn = float(meta["transform"][2]), float(meta["transform"][5])
    rows, cols = meta["shape"]
    dx, dy = ce - te, tn - cn  # cache metres + (dx, dy) = tile metres
    if covers is None:
        if abs(dx) > 0.01 or abs(dy) > 0.01:
            return None
    else:
        x0, y0, x1, y1 = covers[0] + dx, covers[1] + dy, covers[2] + dx, covers[3] + dy
        if x0 > 0.5 or y0 > 0.5 or x1 < cols * cell - 0.5 or y1 < rows * cell - 0.5:
            return None
    if abs(dx) < 0.01 and abs(dy) < 0.01:
        return cache
    ways = []
    for way in cache["ways"]:
        p = np.asarray(way["p"], dtype=float).reshape(-1, 2) + (dx, dy)
        ways.append({"c": way["c"], "p": p.round(1).ravel().tolist()})
    out = dict(cache, ways=ways, origin_e=te, origin_n=tn)
    if covers is not None:
        out["covers_m"] = [round(v, 1) for v in (x0, y0, x1, y1)]
    return out


def load_tile_roads(tile_id: str, meta: dict) -> dict | None:
    """Roads of a tile from the cache only (never downloads), in the tile's frame; None if unusable."""
    path = _cache_path(tile_id)
    return fit_roads_to_tile(read_cache(path), meta) if path else None


def fetch_tile_roads(tile_id: str, meta: dict, refresh: bool = False, margin_m: float = 300.0) -> dict:
    """Roads of one tile in tile metres (x east, y south of the tile's top-left corner), cached in data/roads.

    `meta` needs crs, transform, shape and center_latlon (a tile's meta.json or a viewer map's meta).
    A cache that fails the frame check (wrong CRS, does not cover the tile) is downloaded again.
    """
    if not refresh:
        cached = load_tile_roads(tile_id, meta)
        if cached is not None:
            return cached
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
        "crs": meta["crs"],
        "origin_e": round(e0, 3),
        "origin_n": round(n0, 3),
        "covers_m": [-margin_m, -margin_m, cols * cell + margin_m, rows * cell + margin_m],
        "classes": {str(k): v for k, v in CLASS_NAMES.items()},
        "ways": ways,
    }
    ROADS_DIR.mkdir(parents=True, exist_ok=True)
    (ROADS_DIR / f"{tile_id}.json").unlink(missing_ok=True)  # replaced by the gzipped, frame-checked cache
    with gzip.open(ROADS_DIR / f"{tile_id}.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    return out


def road_class_grid(
    roads: dict, shape: tuple[int, int], cell_m: float = 30.0, step_m: float = 7.5
) -> np.ndarray:
    """The polylines on the tile's cells: uint8, 0 = no road, else the best (lowest) class crossing the cell.

    Every segment is sampled every `step_m` (a quarter cell), so a road crossing a cell's corner still marks it.
    """
    if not roads["ways"]:
        return np.zeros(shape, dtype=np.uint8)
    pts = [np.asarray(w["p"], dtype=float).reshape(-1, 2) for w in roads["ways"]]
    a = np.concatenate([p[:-1] for p in pts])  # every segment's start, end and class, all ways at once
    b = np.concatenate([p[1:] for p in pts])
    k = np.concatenate(
        [np.full(len(p) - 1, w["c"], dtype=np.uint8) for p, w in zip(pts, roads["ways"], strict=True)]
    )
    n = (np.hypot(*(b - a).T) // step_m).astype(np.int64) + 2  # samples per segment
    seg = np.repeat(np.arange(len(a)), n)
    first = np.repeat(np.cumsum(n) - n, n)
    t = ((np.arange(seg.size) - first) / (n[seg] - 1))[:, None]  # 0 … 1 along each segment
    xy = a[seg] + t * (b[seg] - a[seg])
    r, c = (xy[:, 1] // cell_m).astype(np.int64), (xy[:, 0] // cell_m).astype(np.int64)
    inside = (r >= 0) & (r < shape[0]) & (c >= 0) & (c < shape[1])
    grid = np.full(shape, 255, dtype=np.uint8)
    np.minimum.at(grid, (r[inside], c[inside]), k[seg][inside])
    grid[grid == 255] = 0
    return grid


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


def _clip_segments(
    p: np.ndarray, q: np.ndarray, lo: float, hi: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`_clip_segment` for many segments at once (rows of p, q): (inside?, clipped start, clipped end).

    The same Liang-Barsky arithmetic per segment, so the result is bit-identical to the scalar version (tested). t0
    only grows and t1 only shrinks, so "t0 > t1 after any update" equals "t0 > t1 at the end"."""
    d = q - p
    t0 = np.zeros(len(p))
    t1 = np.ones(len(p))
    ok = np.ones(len(p), dtype=bool)
    for axis in (0, 1):
        for sign, bound in ((-1.0, lo), (1.0, hi)):
            denom = sign * d[:, axis]
            num = bound - p[:, axis] if sign > 0 else p[:, axis] - bound
            zero = denom == 0.0
            ok &= ~(zero & (num < 0.0))
            t = num / np.where(zero, 1.0, denom)
            t0 = np.where(~zero & (denom < 0.0), np.maximum(t0, t), t0)
            t1 = np.where(~zero & (denom > 0.0), np.minimum(t1, t), t1)
    ok &= ~(t0 > t1)
    return ok, p + t0[:, None] * d, p + t1[:, None] * d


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
    Runs at every env reset: all segments of the tile are clipped at once (`_clip_segments`), then only the ones
    inside the window are joined into pieces (Batch 1 Step 0: the per-segment Python loop over the whole 11.5 km
    tile took ~0.9 s per reset).
    """
    size_m = size_cells * cell_m
    ox, oy = window_origin[1] * cell_m, window_origin[0] * cell_m
    pts = [np.asarray(way["p"], dtype=float).reshape(-1, 2) - (ox, oy) for way in roads["ways"]]
    starts = [w[:-1] for w in pts]
    if not starts or sum(len(a) for a in starts) == 0:
        return []
    a = np.concatenate(starts)
    b = np.concatenate([w[1:] for w in pts])
    way_of = np.concatenate(
        [np.full(len(w) - 1 if len(w) else 0, i, dtype=np.int64) for i, w in enumerate(pts)]
    )
    ok, ca, cb = _clip_segments(a, b, 0.0, size_m)
    # Does segment i start where segment i - 1 ended (after clipping)? `np.allclose` per pair, all at once (same
    # formula, default rtol 1e-5 and atol 1e-8).
    joins = np.zeros(len(a), dtype=bool)
    joins[1:] = (np.abs(cb[:-1] - ca[1:]) <= 1e-08 + 1e-05 * np.abs(ca[1:])).all(axis=1)
    out: list[tuple[int, list[np.ndarray]]] = []
    piece: list[np.ndarray] = []
    cur_way, prev = -1, -2
    for i in np.flatnonzero(ok):
        w = int(way_of[i])
        # A new piece when the way changes, a segment outside the window came in between, or the clipped start is
        # not where the piece ends (the same rules as the segment-by-segment version).
        if not (w == cur_way and i == prev + 1 and joins[i]):
            if len(piece) > 1:
                out.append((roads["ways"][cur_way]["c"], piece))
            piece, cur_way = [ca[i]], w
        piece.append(cb[i])
        prev = i
    if len(piece) > 1:
        out.append((roads["ways"][cur_way]["c"], piece))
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


# Per process: tile id + frame → (road lines, road raster). The env loads the same tile again at every reset (frozen
# sets, tile sampling); reading and rasterising the cache took ~0.1 s each time (Batch 1 Step 0). Read-only use only:
# nobody changes the lines or the raster after loading (window_roads and the crop copy what they need).
_ROAD_CACHE: dict[tuple, tuple[dict, np.ndarray] | None] = {}


def attach_roads(tile) -> bool:
    """Set `tile.road_class` (and `tile.road_ways`, the polylines) from the tile's road cache (frame-checked, never
    downloads); False if unusable."""
    if not tile.meta.get("crs") or "transform" not in tile.meta:
        return False
    meta = dict(tile.meta, shape=list(tile.shape))
    key = (tile.tile_id, tuple(tile.shape), tuple(meta["transform"]), meta.get("crs"))
    if key not in _ROAD_CACHE:
        roads = load_tile_roads(tile.tile_id, meta)
        grid = None if roads is None else road_class_grid(roads, tile.shape, float(meta["transform"][0]))
        _ROAD_CACHE[key] = None if roads is None else (roads, grid)
    if _ROAD_CACHE[key] is None:
        return False
    roads, grid = _ROAD_CACHE[key]
    tile.road_class = grid.copy()  # a copy: the tile may be cropped / turned in place later
    tile.road_ways = roads  # the lines themselves: trucks drive on them (D123)
    return True
