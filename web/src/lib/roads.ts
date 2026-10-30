// Real roads, tracks and footpaths (OpenStreetMap, decision D93) — visual only, the physics has no roads.
//
// A map file may carry `roads`: polylines in episode metres, already cut to the window and turned like the map
// (scripts/add_viewer_roads.py). This module answers four questions about them:
// 1. Where do they go? `RoadNet.cellClass` — the best road class crossing each 30 m cell, plus the point of
//    the road nearest the cell centre (`anchorX/Y`).
// 1b. How are they connected? The road graph (D111): one node per distinct polyline vertex (OpenStreetMap ways
//    share the vertex where they meet, so junctions connect by themselves) and one edge per segment. The truck
//    router in tracks.ts searches this graph, so a truck drives on the road's centre line, bend by bend.
// 2. Is this point on a road? `RoadNet.onRoad(x, y, margin)` — Vegetation keeps trees and houses off them.
// 3. How high is the drawn ground here? `meshGroundY` — the exact height of the terrain MESH (not the smooth
//    groundY it was sampled from), so a road ribbon lying on it never sinks into or floats over the slope.

import type { MapFile } from "./data";
import { groundY, type TerrainInfo } from "./terrain";

export const MAJOR = 1;
export const MINOR = 2;
export const TRACK = 3;
export const PATH = 4;

export interface RoadPiece {
  c: number; // class: 1 major paved · 2 minor paved · 3 dirt track · 4 footpath
  p: number[]; // x0, y0, x1, y1, ... episode metres
}

/** Look of each class. 🔴 viewer assumptions: typical Lebanese mountain roads (OSM carries no widths here). */
export const ROAD_STYLE: Record<number, { width: number; color: string; name: string }> = {
  [MAJOR]: { width: 7, color: "#4a4a4c", name: "main road" }, // two-lane asphalt (primary–tertiary)
  [MINOR]: { width: 4.5, color: "#5d5b58", name: "village street" }, // one-lane asphalt / concrete
  [TRACK]: { width: 3.2, color: "#8a7458", name: "dirt track" }, // agricultural / forest track, 4×4
  [PATH]: { width: 1.2, color: "#9b8566", name: "footpath" }, // trail: people only, no truck
};

/**
 * Truck speed on each class relative to the sim's off-road drive speed (configs/units.yaml crew.drive_speed_kmh
 * = 15 km/h): main road 40 km/h, street 25 km/h, track 15 km/h. 🔴 viewer assumptions. Footpaths are not drivable.
 */
export const ROAD_SPEED_FACTOR: Record<number, number> = { [MAJOR]: 40 / 15, [MINOR]: 25 / 15, [TRACK]: 1.0 };

export const SEG = 6; // numbers per stored segment

export class RoadNet {
  readonly n: number;
  /** Best class per window cell (0 = no road). Lower number = bigger road. */
  readonly cellClass: Uint8Array;
  /** Point of that road nearest the cell centre (episode metres); the cell centre if there is no road. */
  readonly anchorX: Float32Array;
  readonly anchorY: Float32Array;
  readonly pieces: RoadPiece[];
  private buckets = new Map<number, number[]>(); // cell → ids of the segments crossing it
  /** x0, y0, x1, y1, halfWidth, class per segment (SEG numbers each). */
  readonly segs: number[] = [];
  /** Road graph: node positions, the two end nodes of each segment, the segments meeting at each node. */
  readonly nodeX: number[] = [];
  readonly nodeY: number[] = [];
  readonly segNodes: number[] = [];
  readonly nodeSegs: number[][] = [];
  /** Window cells each segment crosses (the router closes a segment while one of them burns). */
  readonly segCells: number[][] = [];
  private readonly cell: number;

  constructor(pieces: RoadPiece[], n: number, cell: number) {
    this.n = n;
    this.cell = cell;
    this.pieces = pieces;
    this.cellClass = new Uint8Array(n * n);
    this.anchorX = new Float32Array(n * n);
    this.anchorY = new Float32Array(n * n);
    const best = new Float32Array(n * n).fill(Infinity);
    for (let i = 0; i < n * n; i++) {
      this.anchorX[i] = ((i % n) + 0.5) * cell;
      this.anchorY[i] = (Math.floor(i / n) + 0.5) * cell;
    }
    const nodeOf = new Map<string, number>();
    const node = (x: number, y: number) => {
      const key = `${x.toFixed(1)},${y.toFixed(1)}`; // same vertex to 0.1 m = same node
      let id = nodeOf.get(key);
      if (id === undefined) {
        id = this.nodeX.length;
        nodeOf.set(key, id);
        this.nodeX.push(x);
        this.nodeY.push(y);
        this.nodeSegs.push([]);
      }
      return id;
    };
    for (const piece of pieces) {
      const half = ROAD_STYLE[piece.c].width / 2;
      for (let k = 2; k < piece.p.length; k += 2) {
        const [x0, y0, x1, y1] = [piece.p[k - 2], piece.p[k - 1], piece.p[k], piece.p[k + 1]];
        const id = this.segs.length / SEG;
        this.segs.push(x0, y0, x1, y1, half, piece.c);
        const a = node(x0, y0);
        const b = node(x1, y1);
        this.segNodes.push(a, b);
        this.nodeSegs[a].push(id);
        if (b !== a) this.nodeSegs[b].push(id);
        // Sample every quarter cell: consecutive cells along a road are always 8-neighbours, so the router can follow it.
        const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / (cell / 4)));
        const seen = new Set<number>();
        for (let s = 0; s <= steps; s++) {
          const x = x0 + ((x1 - x0) * s) / steps;
          const y = y0 + ((y1 - y0) * s) / steps;
          const c = Math.floor(x / cell);
          const r = Math.floor(y / cell);
          if (r < 0 || c < 0 || r >= n || c >= n) continue;
          seen.add(r * n + c);
        }
        this.segCells.push([...seen]);
        for (const i of seen) {
          const bucket = this.buckets.get(i) ?? [];
          bucket.push(id);
          this.buckets.set(i, bucket);
          const cx = ((i % n) + 0.5) * cell;
          const cy = (Math.floor(i / n) + 0.5) * cell;
          const [px, py] = nearestOnSegment(cx, cy, x0, y0, x1, y1);
          const d = Math.hypot(px - cx, py - cy);
          const cls = this.cellClass[i];
          if (cls === 0 || piece.c < cls || (piece.c === cls && d < best[i])) {
            this.cellClass[i] = piece.c;
            best[i] = d;
            this.anchorX[i] = px;
            this.anchorY[i] = py;
          }
        }
      }
    }
  }

  /** Drivable road (main road, street or track) in this cell? Footpaths are for people only. */
  drivable(cell: number): boolean {
    const c = this.cellClass[cell];
    return c > 0 && c !== PATH;
  }

  /** Is (x, y) on a road surface, or within `margin` m of its edge? */
  onRoad(x: number, y: number, margin = 0): boolean {
    const c0 = Math.floor(x / this.cell);
    const r0 = Math.floor(y / this.cell);
    for (let r = r0 - 1; r <= r0 + 1; r++) {
      for (let c = c0 - 1; c <= c0 + 1; c++) {
        if (r < 0 || c < 0 || r >= this.n || c >= this.n) continue;
        for (const id of this.buckets.get(r * this.n + c) ?? []) {
          const s = this.segs;
          const k = SEG * id;
          const [px, py] = nearestOnSegment(x, y, s[k], s[k + 1], s[k + 2], s[k + 3]);
          if (Math.hypot(px - x, py - y) < s[k + 4] + margin) return true;
        }
      }
    }
    return false;
  }

  /**
   * The nearest road point within `radius` m (≤ one cell): where it is, the road's direction there and its half
   * width; null if none. `drivableOnly` skips footpaths. Used to face houses to their street and to stand water
   * points at the roadside.
   */
  nearest(x: number, y: number, radius: number, drivableOnly = false): { x: number; y: number; dx: number; dy: number; half: number } | null {
    const c0 = Math.floor(x / this.cell);
    const r0 = Math.floor(y / this.cell);
    let best = radius;
    let out: { x: number; y: number; dx: number; dy: number; half: number } | null = null;
    for (let r = r0 - 1; r <= r0 + 1; r++) {
      for (let c = c0 - 1; c <= c0 + 1; c++) {
        if (r < 0 || c < 0 || r >= this.n || c >= this.n) continue;
        for (const id of this.buckets.get(r * this.n + c) ?? []) {
          const s = this.segs;
          const k = SEG * id;
          if (drivableOnly && s[k + 5] === PATH) continue;
          const [x0, y0, x1, y1] = [s[k], s[k + 1], s[k + 2], s[k + 3]];
          const [px, py] = nearestOnSegment(x, y, x0, y0, x1, y1);
          const d = Math.hypot(px - x, py - y);
          const len = Math.hypot(x1 - x0, y1 - y0);
          if (d < best && len > 0) {
            best = d;
            out = { x: px, y: py, dx: (x1 - x0) / len, dy: (y1 - y0) / len, half: s[k + 4] };
          }
        }
      }
    }
    return out;
  }

  /** Ids of the drivable segments (no footpaths) passing within `radius` m of (x, y). */
  segmentsNear(x: number, y: number, radius: number): number[] {
    const reach = Math.ceil(radius / this.cell);
    const c0 = Math.floor(x / this.cell);
    const r0 = Math.floor(y / this.cell);
    const out = new Set<number>();
    for (let r = r0 - reach; r <= r0 + reach; r++) {
      for (let c = c0 - reach; c <= c0 + reach; c++) {
        if (r < 0 || c < 0 || r >= this.n || c >= this.n) continue;
        for (const id of this.buckets.get(r * this.n + c) ?? []) {
          const s = this.segs;
          const k = SEG * id;
          if (s[k + 5] === PATH || out.has(id)) continue;
          const [px, py] = nearestOnSegment(x, y, s[k], s[k + 1], s[k + 2], s[k + 3]);
          if (Math.hypot(px - x, py - y) <= radius) out.add(id);
        }
      }
    }
    return [...out];
  }

  /** Direction (unit dx, dy) of the nearest road segment within `radius` m, or null — houses face their street. */
  nearestDirection(x: number, y: number, radius: number): [number, number] | null {
    const hit = this.nearest(x, y, radius);
    return hit ? [hit.dx, hit.dy] : null;
  }
}

/** Closest point to (x, y) on segment (x0, y0)–(x1, y1). */
export function nearestOnSegment(x: number, y: number, x0: number, y0: number, x1: number, y1: number): [number, number] {
  const dx = x1 - x0;
  const dy = y1 - y0;
  const len2 = dx * dx + dy * dy;
  const u = len2 > 0 ? Math.min(1, Math.max(0, ((x - x0) * dx + (y - y0) * dy) / len2)) : 0;
  return [x0 + u * dx, y0 + u * dy];
}

const nets = new WeakMap<MapFile, RoadNet>();

/** The road network of a map (built once per map file; empty for maps without roads). */
export function roadNet(map: MapFile): RoadNet {
  let net = nets.get(map);
  if (!net) {
    net = new RoadNet(map.roads ?? [], map.size[0], map.cell_m);
    nets.set(map, net);
  }
  return net;
}

/** Terrain mesh vertices per cell — Terrain.tsx builds its grid with this, meshGroundY interpolates it. */
export const MESH_SUB = 3;

/**
 * Height of the drawn terrain mesh at (x, y) inside the window: groundY at the 4 corners of the mesh quad,
 * interpolated on the same two triangles the mesh uses (diagonal from top-right to bottom-left).
 */
export function meshGroundY(info: TerrainInfo, x: number, y: number): number {
  const step = info.cell / MESH_SUB;
  const last = info.n * MESH_SUB - 1;
  const c = Math.min(Math.max(Math.floor(x / step), 0), last);
  const r = Math.min(Math.max(Math.floor(y / step), 0), last);
  const u = Math.min(Math.max(x / step - c, 0), 1);
  const v = Math.min(Math.max(y / step - r, 0), 1);
  const h00 = groundY(info, c * step, r * step);
  const h01 = groundY(info, (c + 1) * step, r * step);
  const h10 = groundY(info, c * step, (r + 1) * step);
  const h11 = groundY(info, (c + 1) * step, (r + 1) * step);
  if (u + v <= 1) return h00 + u * (h01 - h00) + v * (h10 - h00);
  return h11 + (1 - u) * (h10 - h11) + (1 - v) * (h01 - h11);
}
