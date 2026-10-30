"""Real places around an episode window: helicopter bases, dip sites, roadside water points (SIM-V2 Phase 4b, D101).

Before Phase 4 the helibase sat at a random distance (8–25 km) and bearing, and a window without big
water got a dip site at a random bearing. Now, on georeferenced tiles:

- **Helibase** = the nearest Lebanese Air Force base with helicopters (`configs/units.yaml`
  helicopter.bases, lat/lon with sources), placed off-map at its true bearing and distance.
- **Dip sites** = the window's own water bodies that pass a size rule (≥ `dip_site_min_cells` cells,
  already applied when the tile was built, plus a W × W all-water block so a bucket can be dipped), and
  the real off-map list (`configs/scenario.yaml` real_geography.dip_sites: the sea, Qaraoun, Chabrouh).
  The sea point is the nearest point of the OpenStreetMap coastline (`data/geo/coastline_lb.json`).
- **Water points** for engines sit on the nearest drivable road cell (classes major/minor/track)
  within `water_point_road_m`, the simulator side of the viewer's roadside rule (D95).

Positions are metres in the window frame (x east, y south of the window's top-left corner), after the
same rot90/flip as the map, so off-map places turn with the map.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage

from src.contract import CELL_SIZE_M
from src.mapprep.roads import MAJOR, TRACK, _overpass, utm_forward, utm_zone
from src.mapprep.tilemap import TileMap
from src.mapprep.variation import transform_point

COAST_FILE = Path(__file__).resolve().parents[2] / "data" / "geo" / "coastline_lb.json"
# Lebanon's coast with a margin (south, west, north, east), degrees.
COAST_BBOX = (32.9, 34.9, 34.9, 36.1)


def georeferenced(window: TileMap) -> bool:
    """True for a real tile window (crs + transform + window origin known); synthetic maps are not."""
    meta = window.meta
    return bool(meta.get("crs")) and "transform" in meta and "window_origin" in meta


def _window_xy_unturned(lat, lon, window: TileMap) -> tuple[np.ndarray, np.ndarray]:
    """WGS84 → metres from the window's top-left corner BEFORE map variation (rot90/flip)."""
    meta = window.meta
    east, north = utm_forward(lat, lon, utm_zone(meta["crs"]))
    t = meta["transform"]
    r0, c0 = meta["window_origin"]
    x = np.asarray(east, dtype=float) - (float(t[2]) + c0 * float(t[0]))
    y = (float(t[5]) - r0 * float(t[0])) - np.asarray(north, dtype=float)
    return np.atleast_1d(x), np.atleast_1d(y)


def _turn(x: float, y: float, window: TileMap) -> tuple[float, float]:
    """Apply the window's rot90/flip to one point (an isometry about the window centre)."""
    meta = window.meta
    k, flip = int(meta.get("rot90", 0)), bool(meta.get("flip", False))
    return transform_point(float(x), float(y), k, flip, window.shape[0] * CELL_SIZE_M)


def latlon_to_window(lat, lon, window: TileMap) -> tuple[np.ndarray, np.ndarray]:
    """WGS84 points → metres in the window frame (same rot90/flip as the map)."""
    x, y = _window_xy_unturned(lat, lon, window)
    points = [_turn(a, b, window) for a, b in zip(x, y, strict=True)]
    return np.array([q[0] for q in points]), np.array([q[1] for q in points])


def nearest_place(places: list[dict], window: TileMap) -> dict:
    """The place (dict with lat, lon, name) nearest to the window centre, with its window x, y and distance (km)."""
    xs, ys = latlon_to_window([p["lat"] for p in places], [p["lon"] for p in places], window)
    centre = window.shape[0] * CELL_SIZE_M / 2
    d = np.hypot(xs - centre, ys - centre)
    i = int(np.argmin(d))
    return dict(places[i], x=float(xs[i]), y=float(ys[i]), dist_km=float(d[i]) / 1000.0)


# ---------------------------------------------------------------- coastline


def fetch_coastline(refresh: bool = False) -> Path:
    """Download the OSM coastline around Lebanon once (natural=coastline ways, lat/lon) into data/geo/."""
    if COAST_FILE.exists() and not refresh:
        return COAST_FILE
    osm, server = _overpass(COAST_BBOX, '["natural"="coastline"]')
    lines = [
        [[round(p["lat"], 6), round(p["lon"], 6)] for p in way.get("geometry") or []]
        for way in osm.get("elements", [])
    ]
    out = {
        "source": "OpenStreetMap contributors (ODbL 1.0) via the Overpass API, natural=coastline",
        "server": server,
        "bbox_s_w_n_e": list(COAST_BBOX),
        "lines": [line for line in lines if len(line) >= 2],
    }
    COAST_FILE.parent.mkdir(parents=True, exist_ok=True)
    COAST_FILE.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8", newline="\n")
    return COAST_FILE


@lru_cache(maxsize=1)
def coast_points() -> np.ndarray | None:
    """All coastline vertices [N, 2] (lat, lon), or None when the coastline was not downloaded."""
    if not COAST_FILE.exists():
        return None
    lines = json.loads(COAST_FILE.read_text(encoding="utf-8"))["lines"]
    return np.array([p for line in lines for p in line], dtype=float)


def nearest_sea_point(window: TileMap) -> tuple[float, float] | None:
    """Window-frame metres of the coastline vertex nearest to the window centre (vertices ≤ ~100 m apart)."""
    pts = coast_points()
    if pts is None:
        return None
    xs, ys = _window_xy_unturned(pts[:, 0], pts[:, 1], window)
    centre = window.shape[0] * CELL_SIZE_M / 2
    i = int(np.argmin(np.hypot(xs - centre, ys - centre)))  # rot90/flip keep distances to the centre
    return _turn(xs[i], ys[i], window)


# ---------------------------------------------------------------- dip sites and water points


def dippable_cells(window: TileMap, min_width_cells: int) -> np.ndarray:
    """Dip-site cells of water bodies that hold a min_width × min_width all-water block (room for a bucket).

    The window edge counts as water (border_value=1) so a lake or the sea cut by the edge is not rejected.
    """
    dip = window.dip_site.astype(bool)
    if not dip.any() or min_width_cells <= 1:
        return dip
    core = ndimage.binary_erosion(dip, np.ones((min_width_cells, min_width_cells), bool), border_value=1)
    labels, _ = ndimage.label(dip)
    keep = np.unique(labels[core & dip])
    return np.isin(labels, keep[keep > 0])


def offmap_dip_sites(window: TileMap, dips_cfg: list[dict]) -> list[dict]:
    """The real dip sites outside the map (sea + named reservoirs) in window metres, nearest first.

    A reservoir is a point at its centre moved towards the window by its equivalent radius √(area/π) (its
    near shore, 🔴 round-lake simplification); the sea is the nearest coastline vertex.
    """
    centre = window.shape[0] * CELL_SIZE_M / 2
    out = []
    for site in dips_cfg:
        if site["kind"] == "sea":
            xy = nearest_sea_point(window)
            if xy is None:
                continue
            x, y = xy
        else:
            xs, ys = latlon_to_window([site["lat"]], [site["lon"]], window)
            x, y = float(xs[0]), float(ys[0])
            radius_m = float(np.sqrt(site.get("area_ha", 0.0) * 1e4 / np.pi))
            d = float(np.hypot(x - centre, y - centre))
            if d > radius_m > 0:
                x, y = x + (centre - x) * radius_m / d, y + (centre - y) * radius_m / d
        out.append({"name": site["name"], "kind": site["kind"], "x": x, "y": y,
                    "dist_km": float(np.hypot(x - centre, y - centre)) / 1000.0})  # fmt: skip
    return sorted(out, key=lambda s: s["dist_km"])


def roadside_cell(road_class: np.ndarray | None, r: int, c: int, max_m: float) -> tuple[int, int] | None:
    """The drivable road cell (major/minor/track) nearest to cell (r, c) within max_m, or None."""
    if road_class is None:
        return None
    reach = int(max_m // CELL_SIZE_M)
    r0, r1 = max(0, r - reach), min(road_class.shape[0], r + reach + 1)
    c0, c1 = max(0, c - reach), min(road_class.shape[1], c + reach + 1)
    block = road_class[r0:r1, c0:c1]
    rr, cc = np.nonzero((block >= MAJOR) & (block <= TRACK))
    if rr.size == 0:
        return None
    d = np.hypot(rr + r0 - r, cc + c0 - c) * CELL_SIZE_M
    i = int(np.argmin(d))
    return (int(rr[i] + r0), int(cc[i] + c0)) if d[i] <= max_m else None
