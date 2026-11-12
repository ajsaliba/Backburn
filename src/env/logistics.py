"""Where the logistics points of an episode are: staging, station, helibase, water, roads and routers (D166).

This was the middle third of `WildfireEnv._setup_world`. It is a job of its own (it reads the map and the scenario,
never the fire or the units), so it lives here and the env only keeps the episode loop:

    place_logistics(window, scenario, cfg, wind_from_deg, rng)  →  Logistics

The lines are the same as before, in the same order, so every random draw happens at the same point of the episode
(same seed → same episode, checked with episode fingerprints). Positions are metres from the window's top-left corner
(x east, y south) and may be off the map (helibase, far dip site).

Real geography on real tiles (Phase 4b, D101): nearest Air Force base, real dip sites, roadside water points.
Synthetic maps (and `real_geography.enabled: false`) keep the old random rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from src.contract import CELL_SIZE_M
from src.env.scenario import Scenario
from src.mapprep.places import dippable_cells, georeferenced, nearest_place, offmap_dip_sites, roadside_cell
from src.mapprep.roads import window_roads
from src.mapprep.tilemap import TileMap
from src.units.base import cell_center, offset_point
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph


@dataclass
class Logistics:
    """Everything fixed for the episode that units travel between or on. The env copies these onto itself."""

    router: GroundRouter  # trucks over passable terrain (no road layer) and "nearest passable cell"
    walk_router: GroundRouter | None  # crews on foot; None without a road graph (v1 terrain driving)
    roads: RoadGraph | None  # the road network the engines drive on; None = no road layer
    road_pieces: list[dict]  # the real road lines of the window (D123), the same ones the viewer draws
    staging: tuple[float, float]  # upwind of the fire, on a road when there is one
    station: tuple[float, float]  # Civil Defense station: engines, hand crews and drones start here
    heli_base: tuple[float, float]  # helicopters start (and refuel) here
    dip_sites: np.ndarray  # [N, 2] where helicopters fill their bucket
    water_points: np.ndarray  # [N, 2] where crews fill (v1 rules)
    engine_water_points: np.ndarray  # [N, 2] the same points moved onto a road cell (engines fill only there)
    places: dict = field(default_factory=dict)  # names and distances for the episode header (real tiles)


def on_road(
    roads: RoadGraph | None, xy: tuple[float, float], size_m: float, main_only: bool = False
) -> tuple[float, float]:
    """Point on the real road line (the anchor, D123) of the road cell nearest to an on-map point (unchanged
    without a road graph or off the map); `main_only`: on the largest piece of the network (station, staging:
    every engine must reach them)."""
    if roads is None or not (0 <= xy[0] < size_m and 0 <= xy[1] < size_m):
        return (float(xy[0]), float(xy[1]))
    cell = roads.nearest_road_cell(int(xy[1] // CELL_SIZE_M), int(xy[0] // CELL_SIZE_M), main_only)
    return roads.anchor(cell)


def place_logistics(
    window: TileMap, sc: Scenario, cfg: dict, wind_from_deg: float, rng: np.random.Generator
) -> Logistics:
    """Place every logistics point of the episode on `window` for scenario `sc`.

    `wind_from_deg` is the wind at the start (staging goes upwind of the fire = safer); `rng` is the episode's
    generator (one draw: the bearing of the off-map dip site on a map without water)."""
    units_cfg = cfg["units"]
    n_cells = window.shape[0]
    size_m = n_cells * CELL_SIZE_M
    ir, ic = sc.ignitions[0]
    fx, fy = cell_center(ir, ic)
    staging_dist = units_cfg["crew"]["staging_distance_cells"] * CELL_SIZE_M
    sx, sy = offset_point(fx, fy, wind_from_deg, staging_dist)  # upwind of the fire = safer
    staging = (float(np.clip(sx, 60, size_m - 60)), float(np.clip(sy, 60, size_m - 60)))
    # Trucks follow passable terrain; staging and water points sit where a truck can park.
    router = GroundRouter(window.elevation, window.landcover, units_cfg["crew"]["routing"])
    staging = router.nearest_passable(*staging)
    center = size_m / 2
    geo_cfg = cfg["scenario"]["real_geography"]
    real = bool(geo_cfg["enabled"]) and georeferenced(window)
    places: dict = {}
    # Bases, no patrol (team decision 2026-10-14): the helibase is off-map; crews start at the Civil Defense
    # station (snapped to a drivable cell if on-map).
    if real:
        base = nearest_place(units_cfg["helicopter"]["bases"], window)
        heli_base = (base["x"], base["y"])
        places["helibase"] = {k: base[k] for k in ("name", "x", "y", "dist_km")}
    else:
        heli_base = offset_point(center, center, sc.helibase["bearing_deg"], sc.helibase["dist_km"] * 1000.0)
    # Phase 4d (D100, D103): on a real tile with a road layer the engines drive only on the road graph and their
    # crews walk (passable cells, walk factor × Tobler); the station and staging sit on a road cell.
    has_roads = real and window.road_class is not None
    roads_cfg = units_cfg["roads"]
    roads = (
        RoadGraph(window.road_class, roads_cfg["speed_kmh"], roads_cfg["bridge_gap_cells"])
        if has_roads
        else None
    )
    if roads is not None and roads.n_road_cells == 0:
        roads = None
    # D123: the real road lines of the window (the same ones the viewer draws), and the trucks' anchors on them.
    road_pieces: list[dict] = []
    if roads is not None and window.road_ways is not None:
        road_pieces = window_roads(
            window.road_ways, tuple(window.meta["window_origin"]), n_cells,
            int(window.meta.get("rot90", 0)), bool(window.meta.get("flip", False)),
        )  # fmt: skip
        roads.set_geometry(road_pieces)
    walk_router = (
        GroundRouter(window.elevation, window.landcover, units_cfg["crew"]["walking"]) if roads else None
    )
    station = tuple(float(v) for v in sc.station_xy)
    if 0 <= station[0] < size_m and 0 <= station[1] < size_m:
        station = on_road(roads, router.nearest_passable(*station), size_m, main_only=True)
    staging = on_road(roads, staging, size_m, main_only=True)
    if real:  # dippable water of the window + the real off-map sites; helicopters use the nearest
        dips = np.argwhere(dippable_cells(window, geo_cfg["dip_min_width_cells"]))
        on_map = [cell_center(r, c) for r, c in dips[:: max(1, len(dips) // 200)]]
        off_map = offmap_dip_sites(window, geo_cfg["dip_sites"])
        dip_sites = np.array(on_map + [(d["x"], d["y"]) for d in off_map])
        places["dip_sites"] = off_map
        places["dip_cells_in_window"] = len(dips)
    elif (dips := np.argwhere(window.dip_site)).size and cfg["scenario"]["prefer_real_dip_sites"]:
        dip_sites = np.array([cell_center(r, c) for r, c in dips[:: max(1, len(dips) // 200)]])
    else:
        dip_sites = np.array(
            [offset_point(center, center, float(rng.uniform(0, 360)), sc.dip_distance_km * 1000)]
        )
    wps = np.argwhere(window.water_point)
    if wps.size:
        road_m = units_cfg["roads"]["water_point_road_m"]
        points = []
        for r, c in wps:  # on the nearest drivable road cell (D95 rule), else the nearest passable cell
            road = roadside_cell(window.road_class, int(r), int(c), road_m) if real else None
            points.append(cell_center(*road) if road else router.nearest_passable(*cell_center(r, c)))
        water_points = np.array(points)
    else:
        away = (wind_from_deg + 180.0 + 180.0) % 360  # further upwind, away from the fire
        water_points = np.array(
            [offset_point(*staging, away, units_cfg["crew"]["offmap_water_point_km"] * 1000)]
        )
    # Engines fill only at road cells: each water point moved to its nearest road cell (4d).
    engine_water_points = np.array([on_road(roads, tuple(p), size_m) for p in water_points])
    return Logistics(
        router, walk_router, roads, road_pieces, staging, station, heli_base,
        dip_sites, water_points, engine_water_points, places,
    )  # fmt: skip
