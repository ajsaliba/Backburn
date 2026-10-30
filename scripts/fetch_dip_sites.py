"""Find real dip sites in Lebanon from OpenStreetMap (D101 follow-up, team 2026-10-30: sourced sites only).

Downloads every NAMED still-water body inside Lebanon's OSM boundary (natural=water with water = reservoir,
lake, pond or untagged; not rivers, canals, wastewater), measures it in UTM and keeps the ones a helicopter
bucket can use: the same rule as water inside the window, a 3 × 3 all-water block of 30 m cells
(scenario.real_geography.dip_min_width_cells). Writes every candidate with its OSM link, area and verdict to
data/geo/dip_sites_osm_lb.json; the ones that pass are copied by hand into configs/scenario.yaml with their
source. Unnamed water bodies are counted but not used (the team asked for a name per site).

    uv run python scripts/fetch_dip_sites.py
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.mapprep.roads import USER_AGENT, _servers_alive_first, utm_forward  # noqa: E402

OUT = ROOT / "data" / "geo" / "dip_sites_osm_lb.json"
STILL = {None, "reservoir", "lake", "pond"}
QUERY = """[out:json][timeout:180];
area["ISO3166-1"="LB"][admin_level=2]->.lb;
(way["natural"="water"](area.lb); relation["natural"="water"](area.lb););
out tags geom;"""


def overpass(query: str) -> tuple[dict, str]:
    body = urllib.parse.urlencode({"data": query}).encode()
    errors = []
    for server in _servers_alive_first():
        request = urllib.request.Request(server, data=body, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                return json.loads(response.read().decode("utf-8")), server
        except Exception as exc:  # noqa: BLE001 — busy server, timeout
            errors.append(f"{server}: {exc}")
    raise RuntimeError("no Overpass server answered: " + "; ".join(errors))


def rings(element: dict) -> list[list[tuple[float, float]]]:
    """Outer rings (lat, lon) of a way or a multipolygon relation (inner rings ignored: islands are small)."""
    if element["type"] == "way":
        return [[(p["lat"], p["lon"]) for p in element.get("geometry") or []]]
    return [
        [(p["lat"], p["lon"]) for p in m.get("geometry") or []]
        for m in element.get("members", [])
        if m.get("role") == "outer" and m.get("geometry")
    ]


def measure(ring_list: list, min_width: int, cell_m: float = 30.0) -> tuple[float, bool, float, float]:
    """Area (ha), whether a min_width × min_width block of cells fits, and the centroid (lat, lon)."""
    area_m2, fits, pts = 0.0, False, []
    for ring in ring_list:
        if len(ring) < 4:
            continue
        lat, lon = np.array(ring).T
        e, n = utm_forward(lat, lon, 36)
        area_m2 += 0.5 * abs(np.dot(e, np.roll(n, 1)) - np.dot(n, np.roll(e, 1)))
        pts.append(np.array(ring))
        # rasterise at cell_m: cell centres inside the polygon (even-odd ray casting)
        xs = np.arange(e.min() + cell_m / 2, e.max(), cell_m)
        ys = np.arange(n.min() + cell_m / 2, n.max(), cell_m)
        if len(xs) < min_width or len(ys) < min_width:
            continue
        gx, gy = np.meshgrid(xs, ys)
        inside = np.zeros(gx.shape, dtype=bool)
        for i in range(len(e) - 1):
            x1, y1, x2, y2 = e[i], n[i], e[i + 1], n[i + 1]
            cross = (y1 > gy) != (y2 > gy)
            with np.errstate(divide="ignore", invalid="ignore"):
                xint = x1 + (gy - y1) * (x2 - x1) / (y2 - y1)
            inside ^= cross & (gx < xint)
        block = np.ones((min_width, min_width), dtype=bool)
        fits = fits or bool(ndimage.binary_erosion(inside, block).any())
    centre = np.concatenate(pts).mean(axis=0) if pts else (np.nan, np.nan)
    return area_m2 / 1e4, fits, float(centre[0]), float(centre[1])


def main() -> None:
    min_width = int(load_config()["scenario"]["real_geography"]["dip_min_width_cells"])
    osm, server = overpass(QUERY)
    rows, unnamed = [], 0
    for el in osm.get("elements", []):
        tags = el.get("tags", {})
        if tags.get("water") not in STILL:
            continue
        name = tags.get("name:en") or tags.get("name")
        if not name:
            unnamed += 1
            continue
        area_ha, fits, lat, lon = measure(rings(el), min_width)
        rows.append({"name": name, "name_local": tags.get("name"), "water": tags.get("water", "untagged"),
                     "lat": round(lat, 5), "lon": round(lon, 5), "area_ha": round(area_ha, 2),
                     "dippable": fits, "source": f"https://www.openstreetmap.org/{el['type']}/{el['id']}"})  # fmt: skip
    rows.sort(key=lambda r: -r["area_ha"])
    out = {"source": "OpenStreetMap contributors (ODbL 1.0) via the Overpass API", "server": server,
           "rule": f"named still water inside Lebanon; dippable = holds a {min_width}x{min_width} block of 30 m cells",
           "unnamed_still_water_bodies": unnamed, "sites": rows}  # fmt: skip
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    ok = [r for r in rows if r["dippable"]]
    print(
        f"{len(rows)} named still-water bodies ({unnamed} unnamed skipped); {len(ok)} dippable → {OUT.relative_to(ROOT)}"
    )
    for r in ok:
        print(f"  {r['name']} ({r['water']}) {r['lat']}, {r['lon']} · {r['area_ha']} ha · {r['source']}")


if __name__ == "__main__":
    main()
