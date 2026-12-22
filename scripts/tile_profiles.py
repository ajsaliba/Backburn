"""Tile names and profiles (viewer V2.5, 2026-11-15): metadata only, the simulator never reads it.

For every tile of the bank (configs/tiles.yaml + configs/tile_bank.yaml):
- name: the nearest OpenStreetMap place (city / town / village / hamlet) to the tile centre, and the caza (district,
  OSM admin_level 5 in Lebanon) and governorate (admin_level 4) whose boundary contains the centre. Empty when OSM has none:
  nothing is guessed.
- profile: land-cover shares (ESA WorldCover classes of the built tile), elevation range (Copernicus DEM, p2–p98 and
  min–max), the OSM villages inside the tile, and a type by simple rules (TYPE_RULES below, 🔴):
    reserve / forest        tree ≥ 50 % and built-up < 5 %, or a cedar reserve tile
    forest + villages       tree ≥ 15 % and built-up ≥ 2 %
    farmland + scrub        everything else (cropland, shrubland, grassland dominate)

Writes data/maps/tile_profiles.json (all tiles, with their split) and web/public/data/tiles.json (train + val only:
the test tiles are never shown in the viewer). OSM answers are cached in data/geo/ (one query each, ~1 MB).

    uv run python scripts/tile_profiles.py [--refresh]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import load_config  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "data" / "geo"
OUT_ALL = MAPS_DIR / "tile_profiles.json"
OUT_VIEWER = ROOT / "web" / "public" / "data" / "tiles.json"
LEBANON_BBOX = (33.0, 35.05, 34.72, 36.65)  # south, west, north, east
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
USER_AGENT = "Backburn/1.0 (open-source project, https://github.com/ajsaliba/Backburn; tile names for a fire viewer)"
TYPE_RULES = {
    "forest_pct": 50.0,
    "forest_built_max_pct": 5.0,
    "mixed_forest_pct": 15.0,
    "mixed_built_pct": 2.0,
}  # 🔴


def overpass(query: str) -> dict:
    """POST one Overpass query; tries each public server a few times (busy servers answer 429 / 504)."""
    body = urllib.parse.urlencode({"data": query}).encode()
    errors = []
    for attempt in range(3):
        for server in SERVERS:
            try:
                req = urllib.request.Request(server, data=body, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=240) as r:
                    return json.loads(r.read().decode("utf-8"))
            except Exception as exc:  # noqa: BLE001 — any failure: try the next server
                errors.append(f"{server}: {exc}")
        time.sleep(10 * 2**attempt)
    raise RuntimeError("no Overpass server answered:\n  " + "\n  ".join(errors[-4:]))


def cached(name: str, query: str, refresh: bool) -> dict:
    path = GEO / name
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = overpass(query)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def en_name(tags: dict) -> str:
    return tags.get("name:en") or tags.get("int_name") or tags.get("name") or ""


def boundaries(admin: dict, level: str) -> list[tuple[str, list[tuple[float, float, float, float]]]]:
    """(name, segments) of every relation of this admin level; segments = all member ways' edges (lat0, lon0, lat1,
    lon1). Even-odd over all segments gives point-in-polygon without assembling rings (holes included)."""
    out = []
    for rel in admin.get("elements", []):
        if rel.get("type") != "relation" or rel.get("tags", {}).get("admin_level") != level:
            continue
        segs = []
        for m in rel.get("members", []):
            g = m.get("geometry") or []
            segs += [
                (a["lat"], a["lon"], b["lat"], b["lon"]) for a, b in zip(g, g[1:], strict=False)
            ]  # consecutive points
        if segs:
            out.append((en_name(rel["tags"]), segs))
    return out


def inside(lat: float, lon: float, segs) -> bool:
    hit = False
    for la0, lo0, la1, lo1 in segs:
        if (la0 > lat) != (la1 > lat) and lon < lo0 + (lat - la0) * (lo1 - lo0) / (la1 - la0):
            hit = not hit
    return hit


def km(lat0, lon0, lat1, lon1) -> float:
    dy = (lat1 - lat0) * 111.32
    dx = (lon1 - lon0) * 111.32 * math.cos(math.radians((lat0 + lat1) / 2))
    return math.hypot(dx, dy)


def tile_type(shares: dict[str, float], cedar_cells: int) -> str:
    tree, built = shares.get("tree", 0.0), shares.get("built-up", 0.0)
    if cedar_cells > 0 or (tree >= TYPE_RULES["forest_pct"] and built < TYPE_RULES["forest_built_max_pct"]):
        return "reserve / forest"
    if tree >= TYPE_RULES["mixed_forest_pct"] and built >= TYPE_RULES["mixed_built_pct"]:
        return "forest + villages"
    return "farmland + scrub"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--refresh", action="store_true", help="query OpenStreetMap again instead of the data/geo cache"
    )
    args = ap.parse_args()
    s, w, n, e = LEBANON_BBOX
    places = cached(
        "osm_places_lb.json",
        f'[out:json][timeout:180];node["place"~"^(city|town|village|hamlet)$"]({s},{w},{n},{e});out;',
        args.refresh,
    )
    admin = cached(
        "osm_admin_lb.json",
        f'[out:json][timeout:240];relation["boundary"="administrative"]["admin_level"~"^(4|5)$"]({s},{w},{n},{e});out geom;',
        args.refresh,
    )
    nodes = [
        (p["lat"], p["lon"], en_name(p.get("tags", {})), p.get("tags", {}).get("place"))
        for p in places.get("elements", [])
    ]
    nodes = [p for p in nodes if p[2]]
    cazas, govs = boundaries(admin, "5"), boundaries(admin, "4")
    cfg = load_config()
    lc_names = {int(k): v["name"] for k, v in cfg["tiles"]["landcover"].items()}
    rows = []
    for folder in sorted(p for p in MAPS_DIR.iterdir() if (p / "meta.json").exists()):
        tile = TileMap.load(folder)
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        lat, lon = meta["center_latlon"]
        half_km = meta["shape"][0] * meta["cell_m"] / 2000
        near = min(nodes, key=lambda p: km(lat, lon, p[0], p[1]), default=None)
        within = [
            p
            for p in nodes
            if abs(p[0] - lat) * 111.32 <= half_km
            and abs(p[1] - lon) * 111.32 * math.cos(math.radians(lat)) <= half_km
        ]
        codes = Counter(tile.landcover.ravel().tolist())
        total = sum(codes.values())
        shares = {lc_names.get(int(c), str(c)): round(100 * k / total, 1) for c, k in codes.most_common()}
        elev = tile.elevation[np.isfinite(tile.elevation)]
        rows.append(
            {
                "tile_id": tile.tile_id,
                "split": tile_split(tile, cfg),
                "center_latlon": [lat, lon],
                "place": near[2] if near and km(lat, lon, near[0], near[1]) <= half_km * 1.5 else "",
                "place_km": round(km(lat, lon, near[0], near[1]), 1) if near else None,
                "caza": next((nm for nm, sg in cazas if inside(lat, lon, sg)), ""),
                "governorate": next((nm for nm, sg in govs if inside(lat, lon, sg)), ""),
                "landcover_pct": shares,
                "elevation_m": {
                    "min": int(elev.min()),
                    "p2": int(np.percentile(elev, 2)),
                    "p98": int(np.percentile(elev, 98)),
                    "max": int(elev.max()),
                },
                "villages": len([p for p in within if p[3] in ("village", "town", "city")]),
                "village_names": sorted({p[2] for p in within if p[3] in ("village", "town", "city")})[:12],
                "type": tile_type(shares, int(meta.get("cedar_cells", 0))),
            }
        )
    note = (
        "Metadata only (viewer V2.5): names from OpenStreetMap (ODbL), nearest place + caza (admin_level 5) + "
        "governorate (admin_level 4), empty when unknown; profile from the built tile; type rules in scripts/tile_profiles.py"
    )
    OUT_ALL.write_text(
        json.dumps({"note": note, "tiles": rows}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    shown = [r for r in rows if r["split"] in ("train", "val")]
    OUT_VIEWER.write_text(
        json.dumps({"note": note + "; test tiles left out", "tiles": shown}, ensure_ascii=False),
        encoding="utf-8",
    )
    by = Counter((r["type"], r["split"]) for r in rows)
    print(
        f"{len(rows)} tiles · named {sum(bool(r['place']) for r in rows)} · caza {sum(bool(r['caza']) for r in rows)} · governorate {sum(bool(r['governorate']) for r in rows)} · viewer gets {len(shown)}"
    )
    for (t, sp), k in sorted(by.items()):
        print(f"  {t:18s} {sp:5s} {k}")


if __name__ == "__main__":
    main()
