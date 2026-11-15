// Where each crew water point (the blue tank) stands — visual only (D95).
//
// The simulator only knows a water point's 30 m cell: the env puts it at the passable point nearest the cell
// centre (src/env/wildfire_env.py). Drawn there, the tank stood in the middle of houses, trees and roads, which
// were placed in the same cell without knowing it. A real hydrant / village water tank stands at the ROADSIDE,
// where an engine can pull up next to it. So:
// - If a drivable road passes within SEARCH_M of the sim point, the tank goes beside it, its marker ring just clear
//   of the road edge, on the side closer to the sim point (the other side if that one is on a road, in water,
//   or on another tank). The engine refilling there parks on the road next to it (`park`, used by tracks.ts).
// - Otherwise (a lake shore without a mapped road) it stays at the sim point, pushed off any footpath.
// Vegetation.tsx keeps trees, shrubs and houses out of every tank's footprint (`reservedAt`).

import type { MapFile } from "./data";
import { roadNet } from "./roads";

/** Radius of the drawn footprint (the blue marker ring, Logistics.tsx); the tank itself is 1.8 m. True size. */
export const WATER_POINT_RADIUS_M = 6;
const SEARCH_M = 30; // 🔴 how far from the sim point a roadside spot may be (one cell)
const SET_BACK_M = 0.5; // gap between the road edge and the marker ring
const WATER = 80;

export interface WaterSite {
  x: number; // tank (episode metres)
  y: number;
  parkX: number; // where an engine stands while filling (on the road; the sim point if there is no road)
  parkY: number;
  simX: number; // the simulator's water point
  simY: number;
  lake: boolean; // the sim point is in a water cell: the water body itself is the water point (nothing is drawn for it)
}

const cache = new WeakMap<MapFile, WaterSite[]>();

/** The drawn place of every water point of the map file (computed once per map). */
export function waterSites(map: MapFile): WaterSite[] {
  const hit = cache.get(map);
  if (hit) return hit;
  const roads = roadNet(map);
  const n = map.size[0];
  const cell = map.cell_m;
  const inWater = (x: number, y: number) => {
    const c = Math.floor(x / cell);
    const r = Math.floor(y / cell);
    return r >= 0 && c >= 0 && r < n && c < n && map.layers.landcover[r * n + c] === WATER;
  };
  const sites: WaterSite[] = [];
  const clash = (x: number, y: number) => sites.some((s) => !s.lake && Math.hypot(s.x - x, s.y - y) < 2 * WATER_POINT_RADIUS_M);
  // A lake or the sea: every one of its cells is recorded as a water point, snapped to the nearest ground a truck
  // can reach, so the same shore point comes thousands of times (Qaraoun: 8,946 records). Each distinct point is kept
  // once. A point in the water or within a cell of it is the water body itself: the water drawn there IS the water
  // point, so no tank, hydrant or label is drawn for it (one per record froze the page, V2c).
  const seen = new Set<string>();
  const byWater = (x: number, y: number) => [-1, 0, 1].some((dr) => [-1, 0, 1].some((dc) => inWater(x + dc * cell, y + dr * cell)));
  for (const [sx, sy] of map.meta.water_points ?? []) {
    const key = `${Math.round(sx)},${Math.round(sy)}`;
    if (seen.has(key)) continue;
    seen.add(key);
    let site: WaterSite = { x: sx, y: sy, parkX: sx, parkY: sy, simX: sx, simY: sy, lake: byWater(sx, sy) };
    if (site.lake) {
      sites.push(site);
      continue;
    }
    const road = roads.nearest(sx, sy, SEARCH_M, true);
    if (road) {
      // Both sides of the road at the same distance; the side nearer the sim point first.
      const off = road.half + WATER_POINT_RADIUS_M + SET_BACK_M;
      const sides = [1, -1]
        .map((k) => ({ x: road.x - road.dy * off * k, y: road.y + road.dx * off * k }))
        .sort((a, b) => Math.hypot(a.x - sx, a.y - sy) - Math.hypot(b.x - sx, b.y - sy));
      const ok = sides.find((p) => !roads.onRoad(p.x, p.y, WATER_POINT_RADIUS_M) && !inWater(p.x, p.y) && !clash(p.x, p.y));
      if (ok) site = { ...site, x: ok.x, y: ok.y, parkX: road.x, parkY: road.y };
    } else {
      const path = roads.nearest(sx, sy, WATER_POINT_RADIUS_M); // a footpath through the spot: step off it
      if (path) {
        const away = Math.hypot(sx - path.x, sy - path.y);
        const [ux, uy] = away > 0.1 ? [(sx - path.x) / away, (sy - path.y) / away] : [-path.dy, path.dx];
        const off = path.half + WATER_POINT_RADIUS_M + SET_BACK_M;
        site = { ...site, x: path.x + ux * off, y: path.y + uy * off };
      }
    }
    sites.push(site);
  }
  cache.set(map, sites);
  return sites;
}

const drawnCache = new WeakMap<MapFile, WaterSite[]>();
/** The water points that are drawn (tank, hydrant, label) and keep their ground clear: all but the lake cells. */
export function drawnWaterSites(map: MapFile): WaterSite[] {
  let list = drawnCache.get(map);
  if (!list) drawnCache.set(map, (list = waterSites(map).filter((s) => !s.lake)));
  return list;
}

/** Is (x, y) inside a tank's footprint, widened by `clearance` m (the object's own half size)? */
export function reservedAt(sites: WaterSite[], x: number, y: number, clearance: number): boolean {
  for (const s of sites) if (Math.hypot(s.x - x, s.y - y) < WATER_POINT_RADIUS_M + clearance) return true;
  return false;
}

/**
 * Where a Civil Defence station's building stands (V2): the recorded station point is on a road cell (the simulator
 * snaps it there, src/env/logistics.py), so the building goes beside the nearest road, STATION_SETBACK_M from the
 * road's centre line, facing it; the recorded point stays its forecourt. Visual only. Nothing else (houses, trees)
 * is placed within STATION_CLEAR_M of the building.
 */
export const STATION_SETBACK_M = 16;
export const STATION_CLEAR_M = 16;
const STATION_SITE_CLEAR_M = 22; // station centre → tank centre: building half-diagonal 11 + tower 6 + tank 1.8 + gap 🔴
export function stationSpot(map: MapFile, x: number, y: number): { x: number; y: number; angle: number } {
  // A drivable road only (V2 2026-11-15, Charbel: "the station needs a road in front of it"): a footpath is drawn 1.2 m
  // wide and does not read as the station's road.
  const net = roadNet(map);
  const road = net.nearest(x, y, 60, true) ?? net.nearest(x, y, 60);
  if (!road) return { x, y, angle: 0 };
  // Normal to the road, pointing from the road towards the recorded point (or either side if it is on the line).
  let nx = -road.dy;
  let ny = road.dx;
  if ((x - road.x) * nx + (y - road.y) * ny < 0) [nx, ny] = [-nx, -ny];
  // The building and its water tower keep STATION_SITE_CLEAR_M from every drawn water-point tank (V2 2026-11-15: a tank
  // stood inside the station on Chouf and Akkar): the preferred side first, then the other, then slid along the road.
  const tanks = drawnWaterSites(map);
  for (const along of [0, 10, -10, 20, -20, 30, -30, 40, -40]) {
    // Slid along the road's direction, the spot in front of the doors must still be ON a drivable road (a road that
    // bends or ends would otherwise leave the station facing bare ground).
    if (along !== 0 && !net.nearest(road.x + road.dx * along, road.y + road.dy * along, road.half + 1, true)) continue;
    for (const side of [1, -1]) {
      const px = road.x + road.dx * along + nx * side * STATION_SETBACK_M;
      const py = road.y + road.dy * along + ny * side * STATION_SETBACK_M;
      if (tanks.every((t) => Math.hypot(t.x - px, t.y - py) >= STATION_SITE_CLEAR_M)) {
        return { x: px, y: py, angle: Math.atan2(nx * side, ny * side) }; // local +Z away from the road (doors face it)
      }
    }
  }
  return { x: road.x + nx * STATION_SETBACK_M, y: road.y + ny * STATION_SETBACK_M, angle: Math.atan2(nx, ny) };
}
