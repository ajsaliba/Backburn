// Unit tracks: where each unit is, how high, and which way it points, at any moment of the replay.
//
// The episode file has one position per unit per sim-minute. A helicopter covers 2 km in a minute,
// so drawing straight jumps between those samples looks like teleporting. Here every track is
// precomputed once per episode, so playing, scrubbing and rewinding all show exactly the same motion:
//
// - Path: each unit gets ONE continuous polyline for the whole episode (the minute legs joined end to end),
//   and the arc length along it where it is at every minute sample. Positions are read off this polyline
//   exactly, so a truck never cuts a road bend between two samples (D111).
// - Speed (D111): inside a minute the distance along the path follows a cubic Hermite curve whose end speeds
//   are shared with the neighbouring minutes. So speed changes smoothly across minutes, a unit eases into a
//   stop and out of it (speed 0 next to a still minute or a turn-back), and still passes every recorded
//   minute position exactly. End speeds are capped at 3 × the minute's distance, so it never runs backwards.
// - Aircraft (helicopters, drones) follow a centripetal Catmull-Rom curve through the minute samples
//   (no loops or overshoot at sharp turns). Heading turns at a limited rate; the aircraft banks into
//   turns like a coordinated turn (tan(bank) = speed × turn rate / g), pitches nose-down with speed and
//   with acceleration, and nose-up (flare) while it slows down.
// - Aircraft altitude: never below the terrain ahead + a cruise clearance, climbs over the fire
//   (flames and smoke column) — so over a fire on a high slope they fly higher — descends to drop
//   height for a water drop, hovers low over the reservoir to fill the bucket, and lands on the
//   helipad / at staging. Climb and descent are rate-limited, and climbs start early enough to clear
//   the next ridge (a backward pass), so the altitude never jumps.
// - Fire engines on maps with real roads (OpenStreetMap, D93, lib/roads.ts) drive on the ROAD GRAPH (D111):
//   A* over the road polylines themselves (nodes = vertices, junctions shared), cost = time at the class speed
//   (main road 40, street 25, track 15 km/h), roads with a burning cell closed. The start and the goal join the
//   graph at the nearest points of the closest segments (≤ ACCESS_M away) by a slow off-road leg, and a fully
//   off-road route competes too. The result lies on the road's centre line. Off-road legs follow the sim's
//   routing rules (mirror of src/units/pathing.py: no water, no cliffs, no village cores, no burning cells),
//   straightened wherever the straight line is drivable. If the road route is too long to cover in the sim's
//   minute (above MAX_ROAD_KMH), the sim truck must have gone cross-country: the plain off-road route is shown.
// - A truck whose recorded position is within ROAD_SNAP_M of a road (inside the sim's 30 m cell) stands on the
//   road's centre line. Its heading is the line from its rear to its front axle on the path, so it turns with
//   the road; stacked trucks queue behind each other along the path (Units.tsx), never beside the road.
//
// Altitude numbers are viewer assumptions (the physics has no altitude): see AIR below.

import type { UnitTypeName } from "../contract";
import type { EpisodeEvent } from "./episode";
import type { MapFile } from "./data";
import type { Replay } from "./replay";
import { STATE_CODE } from "./replay";
import { MAJOR, MINOR, SEG, TRACK, nearestOnSegment, roadNet, type RoadNet } from "./roads";
import { waterSites } from "./waterPoints";
import { groundY, lakeSurfaceY, onMap, type TerrainInfo } from "./terrain";

export const SUB = 10; // samples per sim-minute (one every 6 sim-seconds)
const DT_S = 60 / SUB;

/** Flight rules per aircraft type (metres above ground, m/s, rad per sample). 🔴 viewer assumptions. */
const AIR = {
  heli: { cruise: 150, minSafe: 60, plume: 110, drop: 35, dip: 18, climb: 7.5, descent: 6, maxTurn: 0.5, maxBank: 0.5, cruisePitch: 0.14, vRef: 33 },
  drone: { cruise: 90, minSafe: 40, plume: 70, drop: 0, dip: 0, climb: 5, descent: 4, maxTurn: 1.6, maxBank: 0.35, cruisePitch: 0.3, vRef: 10 },
} as const;
const DROP_WINDOW = 0.15; // minutes either side of the drop moment flown at drop height (±9 s)
const DROP_RUN = 0.6; // minutes either side of it flown under the smoke column (approach and climb-out)
const LOOKAHEAD = 5; // samples (30 s) of terrain ahead the aircraft must already clear
const FIRE_RADIUS_CELLS = 5; // fire within 150 m raises the aircraft above the plume
const WALK_LIMIT_M = 90; // the sim walks (straight) for moves ≤ 3 cells, drives (routed) beyond
/** 🔴 Viewer assumptions (D93, D111): truck speed per road class and cross-country (slow, risky, damages the truck,
 * so a road is preferred whenever one exists), and no road route is shown that would need more than MAX_ROAD_KMH
 * to keep up with the sim's positions. */
const ROAD_KMH: Record<number, number> = { [MAJOR]: 40, [MINOR]: 25, [TRACK]: 15 };
const OFFROAD_KMH = 6;
const MAX_ROAD_KMH = 70;
const TRUCK_KMH = 40; // above this average in a minute, the truck spreads the drive over still minutes around it
const ACCESS_M = 300; // a truck joins a road at most this far away (off-road leg)
const ACCESS_SEGS = 8; // closest road segments tried as entry / exit points
const ROAD_SNAP_M = 15; // a recorded truck position this close to a road is on it (half a 30 m sim cell)
const PARK_M = 800; // further off the road, the truck parks at the road point nearest its crew, up to this far
const AXLE_M = 3; // rear and front axle this far behind / ahead of the truck's centre (9 m engine)
const PARK_SNAP_M = 5; // an engine this close to a water point while refilling is filling there
const STOP_TURN_COS = 0; // a turn sharper than 90° between two minutes = stop and turn back (speed 0 there)

/** Mirror of configs/units.yaml crew.routing (used if the episode header doesn't carry it). */
const DEFAULT_ROUTING = {
  max_grade: 0.35,
  village_core_neighbours: 8,
  speed_factor: { tree: 0.35, shrub: 0.5, grass: 1.0, crop: 0.9, built: 0.6, bare: 0.8, snow: 0.2, water: 0, wetland: 0 } as Record<string, number>,
};
const WORLDCOVER_NAMES: Record<number, string> = { 10: "tree", 20: "shrub", 30: "grass", 40: "crop", 50: "built", 60: "bare", 70: "snow", 80: "water", 90: "wetland", 95: "wetland", 100: "grass" };

export interface Track {
  type: UnitTypeName;
  path: Float32Array; // the whole episode's path: x0, y0, x1, y1, ... episode metres
  cum: Float32Array; // arc length (m) at each path point
  s: Float64Array; // arc length at each minute sample (one per frame)
  v: Float32Array; // speed along the path at each minute sample, metres per sim-minute
  x: Float32Array; // episode metres, SUB samples per minute (altitude and attitude are computed on these)
  y: Float32Array;
  alt: Float32Array; // world Y (aircraft); ground Y for crews
  agl: Float32Array; // metres above the ground under the unit
  heading: Float32Array; // radians, unwrapped; 0 = moving south (+Z), π/2 = east
  bank: Float32Array; // radians, + = left wing down
  pitch: Float32Array; // radians, + = nose up
  /** Helicopters: each bucket drop — the playhead position when the bucket is over the drop point, and the point. */
  drops: { at: number; x: number; y: number; liters: number }[];
  /** Engines: the recorded position at each minute = where the crew is, and 1 while the crew is on foot (D111). */
  crewX: Float32Array;
  crewY: Float32Array;
  crewOut: Uint8Array;
}

/**
 * Engine crew at a fractional frame position: on foot (`out`) and where, walking straight between the minutes.
 * A crew leaving the truck walks from the truck; one coming back walks to it.
 */
export function sampleCrew(t: Track, position: number, truck: TrackSample, out: { x: number; y: number; out: boolean }) {
  const F = t.crewOut.length;
  const p = Math.min(Math.max(position, 0), F - 1);
  const i = Math.min(Math.floor(p), Math.max(F - 2, 0));
  const f = p - i;
  const j = Math.min(i + 1, F - 1);
  out.out = t.crewOut[i] === 1 || (t.crewOut[j] === 1 && f > 0);
  if (!out.out) return out;
  const [ax, ay] = t.crewOut[i] ? [t.crewX[i], t.crewY[i]] : [truck.x, truck.y];
  const [bx, by] = t.crewOut[j] ? [t.crewX[j], t.crewY[j]] : [truck.x, truck.y];
  out.x = ax + (bx - ax) * f;
  out.y = ay + (by - ay) * f;
  return out;
}

export interface TrackSample {
  x: number;
  y: number;
  alt: number;
  agl: number;
  heading: number;
  bank: number;
  pitch: number;
}

export const makeSample = (): TrackSample => ({ x: 0, y: 0, alt: 0, agl: 0, heading: 0, bank: 0, pitch: 0 });

/**
 * Track state at a fractional frame position (1 frame = 1 sim-minute), written into `out`. The position is read
 * exactly off the path; `back` metres moves it back along the path (a truck queueing behind another one).
 */
export function sampleTrack(t: Track, position: number, out: TrackSample, back = 0): TrackSample {
  const last = t.x.length - 1;
  const p = Math.min(Math.max(position * SUB, 0), last);
  const k = Math.min(Math.floor(p), Math.max(last - 1, 0));
  const f = p - k;
  const lerp = (a: Float32Array) => (last > 0 ? a[k] + (a[k + 1] - a[k]) * f : a[0]);
  const s = arcAt(t, position) - back;
  [out.x, out.y] = pointAt(t, s);
  out.alt = lerp(t.alt);
  out.agl = lerp(t.agl);
  out.heading = lerp(t.heading);
  out.bank = lerp(t.bank);
  out.pitch = lerp(t.pitch);
  if (t.type === "crew") {
    // A truck points from its rear axle to its front axle, both on the path: it turns with the road.
    const [rx, ry] = pointAt(t, s - AXLE_M);
    const [fx, fy] = pointAt(t, s + AXLE_M);
    if (Math.hypot(fx - rx, fy - ry) > 0.5) out.heading = Math.atan2(fx - rx, fy - ry);
  }
  return out;
}

/** Arc length along the path at a fractional frame position: cubic Hermite between the minute samples. */
function arcAt(t: Track, position: number): number {
  const F = t.s.length;
  if (F < 2) return t.s[0] ?? 0;
  const p = Math.min(Math.max(position, 0), F - 1);
  const i = Math.min(Math.floor(p), F - 2);
  const f = p - i;
  const len = t.s[i + 1] - t.s[i];
  if (len <= 0) return t.s[i];
  const f2 = f * f;
  const f3 = f2 * f;
  return t.s[i] + (f3 - 2 * f2 + f) * t.v[i] + (3 * f2 - 2 * f3) * len + (f3 - f2) * t.v[i + 1];
}

/** Point at arc length `s` on the path (clamped to its ends). */
function pointAt(t: Track, s: number): [number, number] {
  const { path, cum } = t;
  const n = cum.length;
  if (n < 2 || s <= 0) return [path[0], path[1]];
  if (s >= cum[n - 1]) return [path[2 * n - 2], path[2 * n - 1]];
  let lo = 0;
  let hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= s) lo = mid;
    else hi = mid;
  }
  const seg = cum[hi] - cum[lo];
  const u = seg > 0 ? (s - cum[lo]) / seg : 0;
  return [path[2 * lo] + (path[2 * hi] - path[2 * lo]) * u, path[2 * lo + 1] + (path[2 * hi + 1] - path[2 * lo + 1]) * u];
}

// ---------------------------------------------------------------- off-road routing (mirror of pathing.py)

class Router {
  readonly n: number;
  readonly factor: Float32Array;
  readonly h: Float32Array; // raw DEM metres (the sim's grades, not the exaggerated drawing)
  readonly maxGrade: number;
  readonly best: number;
  private cost: Float64Array;
  private parent: Int32Array;
  private stamp: Int32Array;
  private run = 0;

  constructor(map: MapFile, cfg: typeof DEFAULT_ROUTING) {
    const n = map.size[0];
    this.n = n;
    this.h = Float32Array.from(map.layers.elevation);
    this.maxGrade = cfg.max_grade;
    const lc = map.layers.landcover;
    this.factor = new Float32Array(n * n);
    for (let i = 0; i < n * n; i++) this.factor[i] = cfg.speed_factor[WORLDCOVER_NAMES[lc[i]]] ?? 0;
    // Village cores: built-up cells with ≥ village_core_neighbours built-up neighbours.
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (lc[r * n + c] !== 50) continue;
        let built = 0;
        for (let dr = -1; dr <= 1; dr++)
          for (let dc = -1; dc <= 1; dc++) {
            const rr = r + dr;
            const cc = c + dc;
            if ((dr || dc) && rr >= 0 && cc >= 0 && rr < n && cc < n && lc[rr * n + cc] === 50) built++;
          }
        if (built >= cfg.village_core_neighbours) this.factor[r * n + c] = 0;
      }
    }
    this.best = Math.max(...this.factor, 1e-6);
    this.cost = new Float64Array(n * n);
    this.parent = new Int32Array(n * n);
    this.stamp = new Int32Array(n * n);
  }

  cellOf(x: number, y: number): number {
    const c = Math.min(this.n - 1, Math.max(0, Math.floor(x / 30)));
    const r = Math.min(this.n - 1, Math.max(0, Math.floor(y / 30)));
    return r * this.n + c;
  }

  private ok(cell: number, blocked: Uint8Array): boolean {
    return this.factor[cell] > 0 && blocked[cell] !== STATE_CODE.BURNING;
  }

  /** Speed factor of a step a → b (0 = not drivable), as in GroundRouter.step_speed. */
  private speed(a: number, b: number, len: number): number {
    if (this.factor[b] <= 0) return 0;
    const grade = (this.h[b] - this.h[a]) / len;
    if (Math.abs(grade) > this.maxGrade) return 0;
    const f = this.factor[a] > 0 ? 0.5 * (this.factor[a] + this.factor[b]) : this.factor[b];
    return (f * Math.exp(-3.5 * Math.abs(grade + 0.05))) / Math.exp(-3.5 * 0.05);
  }

  /** Quickest cell path a → b (A*), as cell indices after a; null if unreachable. */
  route(a: number, b: number, state: Uint8Array): number[] | null {
    const n = this.n;
    const run = ++this.run;
    const br = Math.floor(b / n);
    const bc = b % n;
    const heur = (cell: number) => (Math.hypot(Math.floor(cell / n) - br, (cell % n) - bc) * 30) / this.best;
    const heap = new MinHeap();
    this.stamp[a] = run;
    this.cost[a] = 0;
    heap.push(a, heur(a));
    while (heap.size) {
      const cell = heap.pop();
      if (cell === b) break;
      const r = Math.floor(cell / n);
      const c = cell % n;
      for (let dr = -1; dr <= 1; dr++) {
        for (let dc = -1; dc <= 1; dc++) {
          if (!dr && !dc) continue;
          const rr = r + dr;
          const cc = c + dc;
          if (rr < 0 || cc < 0 || rr >= n || cc >= n) continue;
          const next = rr * n + cc;
          if (!this.ok(next, state)) continue;
          if (dr && dc && !(this.ok(rr * n + c, state) && this.ok(r * n + cc, state))) continue;
          const len = dr && dc ? 42.43 : 30;
          const v = this.speed(cell, next, len);
          if (v <= 0) continue;
          const g = this.cost[cell] + len / v;
          if (this.stamp[next] === run && g >= this.cost[next]) continue;
          this.stamp[next] = run;
          this.cost[next] = g;
          this.parent[next] = cell;
          heap.push(next, g + heur(next));
        }
      }
    }
    if (this.stamp[b] !== run) return null;
    const path: number[] = [];
    for (let cell = b; cell !== a; cell = this.parent[cell]) path.push(cell);
    return path.reverse();
  }

  /** Can the truck drive straight from p to q? (every cell on the way drivable, grades OK) */
  clear(px: number, py: number, qx: number, qy: number, state: Uint8Array): boolean {
    const steps = Math.ceil(Math.hypot(qx - px, qy - py) / 10);
    let prev = this.cellOf(px, py);
    for (let s = 1; s <= steps; s++) {
      const cell = this.cellOf(px + ((qx - px) * s) / steps, py + ((qy - py) * s) / steps);
      if (cell === prev) continue;
      if (!this.ok(cell, state) || this.speed(prev, cell, 30) <= 0) return false;
      prev = cell;
    }
    return true;
  }
}

/** Binary min-heap of (item, priority). */
class MinHeap {
  private items: number[] = [];
  private prio: number[] = [];
  get size() {
    return this.items.length;
  }
  push(item: number, p: number) {
    const { items, prio } = this;
    let i = items.length;
    items.push(item);
    prio.push(p);
    while (i > 0) {
      const up = (i - 1) >> 1;
      if (prio[up] <= p) break;
      items[i] = items[up];
      prio[i] = prio[up];
      i = up;
    }
    items[i] = item;
    prio[i] = p;
  }
  pop(): number {
    const { items, prio } = this;
    const top = items[0];
    const lastItem = items.pop()!;
    const lastP = prio.pop()!;
    if (items.length) {
      let i = 0;
      for (;;) {
        let child = 2 * i + 1;
        if (child >= items.length) break;
        if (child + 1 < items.length && prio[child + 1] < prio[child]) child++;
        if (prio[child] >= lastP) break;
        items[i] = items[child];
        prio[i] = prio[child];
        i = child;
      }
      items[i] = lastItem;
      prio[i] = lastP;
    }
    return top;
  }
}

/**
 * Off-road polyline from a to b (episode metres): the sim's cell route, straightened wherever the straight line
 * is drivable (string pulling: from each kept point, jump to the furthest point still reachable in a straight line).
 */
function drivePath(router: Router, ax: number, ay: number, bx: number, by: number, state: Uint8Array): number[] {
  const cells = router.route(router.cellOf(ax, ay), router.cellOf(bx, by), state);
  if (!cells) return [ax, ay, bx, by];
  const pts: number[] = [ax, ay];
  for (const cell of cells.slice(0, -1)) pts.push((cell % router.n) * 30 + 15, Math.floor(cell / router.n) * 30 + 15);
  pts.push(bx, by);
  const out = [ax, ay];
  const count = pts.length / 2;
  let i = 0;
  while (i < count - 1) {
    let j = count - 1;
    while (j > i + 1 && !router.clear(pts[2 * i], pts[2 * i + 1], pts[2 * j], pts[2 * j + 1], state)) j--;
    out.push(pts[2 * j], pts[2 * j + 1]);
    i = j;
  }
  return out;
}

/** Off-road leg a → b: straight when short (the sim walks ≤ 3 cells straight), otherwise routed. */
const offRoadLeg = (router: Router, ax: number, ay: number, bx: number, by: number, state: Uint8Array) =>
  Math.hypot(bx - ax, by - ay) <= WALK_LIMIT_M ? [ax, ay, bx, by] : drivePath(router, ax, ay, bx, by, state);

const pathLength = (pts: number[]) => {
  let total = 0;
  for (let i = 2; i < pts.length; i += 2) total += Math.hypot(pts[i] - pts[i - 2], pts[i + 1] - pts[i - 1]);
  return total;
};

interface Edge {
  to: number;
  len: number; // metres
  ms: number; // speed, m/s
}

/**
 * Quickest truck route on the road graph (D111). Nodes 0…N−1 are road vertices (lib/roads.ts); for one search we
 * add the start A, the goal B and the points where they join the road ("entry" / "exit" points, the nearest point
 * of each of the ACCESS_SEGS closest segments). Edges: road segments at their class speed (closed while one of
 * their cells burns), off-road legs A → entry, exit → B and A → B at OFFROAD_KMH. A* with the straight-line
 * distance at the fastest road speed as the estimate (never over-estimates, so the route found is the quickest).
 */
class RoadRouter {
  private readonly N: number;
  private readonly fastest = Math.max(...Object.values(ROAD_KMH)) / 3.6;
  private cost: Float64Array;
  private parent: Int32Array;
  private stamp: Int32Array;
  private run = 0;

  constructor(
    private readonly net: RoadNet,
    private readonly offRoad: Router,
  ) {
    this.N = net.nodeX.length;
    const size = this.N + 2 + 2 * ACCESS_SEGS;
    this.cost = new Float64Array(size);
    this.parent = new Int32Array(size);
    this.stamp = new Int32Array(size);
  }

  route(ax: number, ay: number, bx: number, by: number, state: Uint8Array): number[] {
    const { net, N } = this;
    // A segment is drivable unless it is a footpath (no truck speed) or one of its cells burns.
    const open = (seg: number) => ROAD_KMH[net.segs[SEG * seg + 5]] !== undefined && !net.segCells[seg].some((c) => state[c] === STATE_CODE.BURNING);
    const segLen = (seg: number) => Math.hypot(net.segs[SEG * seg + 2] - net.segs[SEG * seg], net.segs[SEG * seg + 3] - net.segs[SEG * seg + 1]);
    const segMs = (seg: number) => ROAD_KMH[net.segs[SEG * seg + 5]] / 3.6;
    const off = OFFROAD_KMH / 3.6;
    // Extra nodes for this search: A = N, B = N + 1, then the entry / exit points.
    const px = [ax, bx];
    const py = [ay, by];
    const extra = new Map<number, Edge[]>();
    const link = (from: number, to: number, len: number, ms: number) => {
      const list = extra.get(from) ?? [];
      list.push({ to, len, ms });
      extra.set(from, list);
    };
    const nodeX = (i: number) => (i < N ? net.nodeX[i] : px[i - N]);
    const nodeY = (i: number) => (i < N ? net.nodeY[i] : py[i - N]);
    const A = N;
    const B = N + 1;
    link(A, B, Math.hypot(bx - ax, by - ay), off); // fully off-road
    const joins = (x: number, y: number) =>
      net
        .segmentsNear(x, y, ACCESS_M)
        .filter(open)
        .map((seg) => {
          const k = SEG * seg;
          const [qx, qy] = nearestOnSegment(x, y, net.segs[k], net.segs[k + 1], net.segs[k + 2], net.segs[k + 3]);
          return { seg, qx, qy, d: Math.hypot(qx - x, qy - y) };
        })
        .sort((p, q) => p.d - q.d)
        .slice(0, ACCESS_SEGS);
    const entries = new Map<number, number>(); // segment → entry node
    for (const j of joins(ax, ay)) {
      const id = N + px.length;
      px.push(j.qx);
      py.push(j.qy);
      entries.set(j.seg, id);
      link(A, id, j.d, off);
      for (const end of [net.segNodes[2 * j.seg], net.segNodes[2 * j.seg + 1]])
        link(id, end, Math.hypot(net.nodeX[end] - j.qx, net.nodeY[end] - j.qy), segMs(j.seg));
    }
    for (const j of joins(bx, by)) {
      const id = N + px.length;
      px.push(j.qx);
      py.push(j.qy);
      link(id, B, j.d, off);
      for (const end of [net.segNodes[2 * j.seg], net.segNodes[2 * j.seg + 1]])
        link(end, id, Math.hypot(net.nodeX[end] - j.qx, net.nodeY[end] - j.qy), segMs(j.seg));
      const entry = entries.get(j.seg); // start and goal on the same segment: drive straight along it
      if (entry !== undefined) link(entry, id, Math.hypot(j.qx - px[entry - N], j.qy - py[entry - N]), segMs(j.seg));
    }

    const run = ++this.run;
    const heur = (i: number) => Math.hypot(nodeX(i) - bx, nodeY(i) - by) / this.fastest;
    const heap = new MinHeap();
    this.stamp[A] = run;
    this.cost[A] = 0;
    heap.push(A, heur(A));
    const relax = (from: number, e: Edge) => {
      const g = this.cost[from] + e.len / e.ms;
      if (this.stamp[e.to] === run && g >= this.cost[e.to]) return;
      this.stamp[e.to] = run;
      this.cost[e.to] = g;
      this.parent[e.to] = from;
      heap.push(e.to, g + heur(e.to));
    };
    while (heap.size) {
      const i = heap.pop();
      if (i === B) break;
      if (i < N) {
        for (const seg of net.nodeSegs[i]) {
          if (!open(seg)) continue;
          const a = net.segNodes[2 * seg];
          const to = a === i ? net.segNodes[2 * seg + 1] : a;
          relax(i, { to, len: segLen(seg), ms: segMs(seg) });
        }
      }
      for (const e of extra.get(i) ?? []) relax(i, e);
    }

    // Read the route back (B is always reached through the direct off-road edge) and draw it: road nodes are on
    // the centre line; the off-road legs (A → entry, exit → B, A → B) follow the sim's off-road rules.
    const nodes: number[] = [];
    for (let i = B; i !== A; i = this.parent[i]) nodes.push(i);
    nodes.push(A);
    nodes.reverse();
    const out = [ax, ay];
    for (let k = 1; k < nodes.length; k++) {
      const [from, to] = [nodes[k - 1], nodes[k]];
      if (from === A || to === B) out.push(...offRoadLeg(this.offRoad, nodeX(from), nodeY(from), nodeX(to), nodeY(to), state).slice(2));
      else out.push(nodeX(to), nodeY(to));
    }
    return out;
  }
}

// ---------------------------------------------------------------- curves and angles

/** Centripetal Catmull-Rom between p1 and p2 (Barry–Goldman form), t in 0–1. */
function catmull(p0: number[], p1: number[], p2: number[], p3: number[], t: number): [number, number] {
  const knot = (a: number[], b: number[]) => Math.max(Math.sqrt(Math.hypot(b[0] - a[0], b[1] - a[1])), 1e-3);
  const t1 = knot(p0, p1);
  const t2 = t1 + knot(p1, p2);
  const t3 = t2 + knot(p2, p3);
  const u = t1 + (t2 - t1) * t;
  const mix = (a: number[], b: number[], ta: number, tb: number) => [((tb - u) * a[0] + (u - ta) * b[0]) / (tb - ta), ((tb - u) * a[1] + (u - ta) * b[1]) / (tb - ta)];
  const a1 = mix(p0, p1, 0, t1);
  const a2 = mix(p1, p2, t1, t2);
  const a3 = mix(p2, p3, t2, t3);
  const b1 = mix(a1, a2, 0, t2);
  const b2 = mix(a2, a3, t1, t3);
  const c = mix(b1, b2, t1, t2);
  return [c[0], c[1]];
}

/** Wrap an angle difference into (−π, π]. */
const wrap = (a: number) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

// ---------------------------------------------------------------- building

interface Places {
  heliBase: [number, number] | null;
  staging: [number, number] | null;
  dips: { x: number; y: number; waterY: number }[];
}

function places(map: MapFile, info: TerrainInfo): Places {
  const { heli_base, staging, dip_sites } = map.meta;
  const dips = (dip_sites ?? []).map(([x, y]) => {
    const lake = info.lakes.find((l) => Math.hypot(l.x - x, l.y - y) < 1);
    return { x, y, waterY: lake ? lakeSurfaceY(info, lake) : groundY(info, x, y) };
  });
  return { heliBase: heli_base ?? null, staging: staging ?? null, dips };
}

export function buildTracks(replay: Replay, info: TerrainInfo, map: MapFile): Track[] {
  const frames = replay.frames;
  const F = frames.length;
  const N = (F - 1) * SUB + 1;
  const units = frames[0].units;
  const cfg = (replay.config.crew_routing as typeof DEFAULT_ROUTING | undefined) ?? DEFAULT_ROUTING;
  const roads = map.roads?.length ? roadNet(map) : null;
  const offRoad = new Router(map, cfg); // the sim's own off-road rules
  const roadRouter = roads && roads.nodeX.length ? new RoadRouter(roads, offRoad) : null;
  const where = places(map, info);
  const n = info.n;

  // Ground height of every cell centre (fire-top lookups), and the fire state at each frame (replayed twice below).
  const cellGround = new Float32Array(n * n);
  for (let i = 0; i < n * n; i++) cellGround[i] = groundY(info, (i % n) * info.cell + 15, Math.floor(i / n) * info.cell + 15);
  const state = new Uint8Array(n * n);
  const resetState = () => {
    for (let i = 0; i < n * n; i++) state[i] = map.layers.fuel[i] < 0 ? STATE_CODE.NONFUEL : STATE_CODE.UNBURNED;
  };

  const tracks: Track[] = units.map((u) => ({
    type: u.type,
    path: new Float32Array(0),
    cum: new Float32Array(0),
    s: new Float64Array(F),
    v: new Float32Array(F),
    x: new Float32Array(N),
    y: new Float32Array(N),
    alt: new Float32Array(N),
    agl: new Float32Array(N),
    heading: new Float32Array(N),
    bank: new Float32Array(N),
    pitch: new Float32Array(N),
    drops: [],
    crewX: new Float32Array(F),
    crewY: new Float32Array(F),
    crewOut: new Uint8Array(F),
  }));
  // Per-sample flight targets for aircraft: lower bound and desired altitude (world Y).
  const lo = units.map(() => new Float32Array(N));
  const want = units.map(() => new Float32Array(N));
  // Where each unit is at every minute. Aircraft: the recorded position. Engines (D111, as D103 intends): the TRUCK
  // stays on the road and its CREW walks out to the work. The recorded position is where the crew is:
  // - filling at a water point: the truck stands on the road beside the drawn tank (D95), crew aboard;
  // - within ROAD_SNAP_M of a road (inside the sim's 30 m cell): truck on the road's centre line, crew aboard;
  // - further off the road: the truck parks at the nearest road point within PARK_M and the crew is on foot at the
  //   recorded position (straight walks between minutes, as the sim's crews walk);
  // - no road within PARK_M (or off the window): the truck itself goes there, off-road.
  const sites = waterSites(map);
  const nearestRoad = (x: number, y: number): [number, number] | null => {
    const near = roads!.nearest(x, y, ROAD_SNAP_M, true);
    if (near) return [near.x, near.y];
    let best: [number, number] | null = null;
    let bestD = Infinity;
    for (const seg of roads!.segmentsNear(x, y, PARK_M)) {
      const k = SEG * seg;
      const [qx, qy] = nearestOnSegment(x, y, roads!.segs[k], roads!.segs[k + 1], roads!.segs[k + 2], roads!.segs[k + 3]);
      const d = Math.hypot(qx - x, qy - y);
      if (d < bestD) [best, bestD] = [[qx, qy], d];
    }
    return best;
  };
  // A parked truck stays where it is while its crew works within PARK_M of it (it does not shadow the crew).
  const parked: ([number, number] | null)[] = units.map(() => null);
  const place = (ui: number, i: number): [number, number] => {
    const t = tracks[ui];
    const f = frames[i].units[ui];
    t.crewX[i] = f.x;
    t.crewY[i] = f.y;
    if (f.type !== "crew") return [f.x, f.y];
    if (f.status === "refilling") {
      const site = sites.find((s) => Math.hypot(s.simX - f.x, s.simY - f.y) < PARK_SNAP_M);
      if (site) {
        parked[ui] = null;
        return [site.parkX, site.parkY];
      }
    }
    const road = roads && onMap(info, f.x, f.y) ? nearestRoad(f.x, f.y) : null;
    if (!road) {
      parked[ui] = null; // no road within reach: the truck itself goes there
      return [f.x, f.y];
    }
    if (Math.hypot(road[0] - f.x, road[1] - f.y) <= ROAD_SNAP_M) {
      parked[ui] = null; // on the road: crew aboard
      return road;
    }
    t.crewOut[i] = 1;
    const p = parked[ui];
    if (p && Math.hypot(p[0] - f.x, p[1] - f.y) <= PARK_M) return p;
    parked[ui] = road;
    return road;
  };
  const placed = units.map((_, ui) => frames.map((_, i) => place(ui, i))); // in time order (parking is sticky)
  const pt = (ui: number, i: number) => placed[ui][Math.min(Math.max(i, 0), F - 1)];

  // Every bucket drop (the legs pass over the drop point): a drop recorded in frame i + 1 happened during minute
  // i → i + 1 (a frame's events are what happened since the previous frame). Its moment comes from the timing below.
  const dropPoint: { ui: number; i: number; x: number; y: number; liters: number; s: number }[] = [];
  for (let i = 0; i + 1 < F; i++) {
    for (const e of frames[i + 1].events as EpisodeEvent[]) {
      const ui = units.findIndex((u) => u.id === e.unit);
      if (e.type === "drop" && ui >= 0 && units[ui].type === "heli") dropPoint.push({ ui, i, x: e.x, y: e.y, liters: Number(e.liters ?? 0), s: 0 });
    }
  }

  // ---- pass 1: one leg per unit and minute, joined end to end into each unit's path.
  const paths: number[][] = units.map((_, ui) => [...pt(ui, 0)]);
  const length = units.map(() => 0);
  const append = (ui: number, leg: number[]) => {
    const path = paths[ui];
    for (let k = 2; k < leg.length; k += 2) {
      const d = Math.hypot(leg[k] - path[path.length - 2], leg[k + 1] - path[path.length - 1]);
      if (d < 1e-3) continue;
      path.push(leg[k], leg[k + 1]);
      length[ui] += d;
    }
  };
  const curve = (p0: number[], p1: number[], p2: number[], p3: number[], steps: number) => {
    const leg: number[] = [];
    for (let k = 0; k <= steps; k++) leg.push(...catmull(p0, p1, p2, p3, k / steps));
    return leg;
  };
  // Truck trips (D111): a run of moving minutes between two stops, cut where the truck turns back. Each trip is
  // routed as a whole, from where it starts to where it stops. Routing minute by minute would keep the truck off
  // the road whenever the sim drove it cross-country (before Phase 4d), because one minute's hop is always
  // shorter straight across than via a road. The minutes inside a trip keep the sim's progress (share of the
  // trip's distance done), not its exact position.
  const moving = (ui: number, i: number) => {
    const [ax, ay] = pt(ui, i);
    const [bx, by] = pt(ui, i + 1);
    return Math.hypot(bx - ax, by - ay) >= 0.5 && onMap(info, ax, ay) && onMap(info, bx, by);
  };
  const turnsBack = (ui: number, i: number) => {
    const [ax, ay] = pt(ui, i - 1);
    const [bx, by] = pt(ui, i);
    const [cx, cy] = pt(ui, i + 1);
    return (bx - ax) * (cx - bx) + (by - ay) * (cy - by) < STOP_TURN_COS;
  };
  const tripEnd = units.map(() => new Int32Array(F).fill(-1)); // trip start minute → its last minute
  const routed = units.map(() => new Uint8Array(F)); // 1 = minute inside a trip routed as a whole
  units.forEach((u, ui) => {
    if (u.type !== "crew") return;
    for (let i = 0; i + 1 < F; ) {
      if (!moving(ui, i)) {
        i++;
        continue;
      }
      let j = i + 1;
      while (j + 1 < F && moving(ui, j) && !turnsBack(ui, j)) j++;
      tripEnd[ui][i] = j;
      i = j;
    }
  });
  const trips: { ui: number; from: number; to: number; base: number; total: number }[] = [];

  resetState();
  for (let i = 0; i + 1 < F; i++) {
    for (const [idx, name] of frames[i].fire) state[idx] = STATE_CODE[name];
    units.forEach((u, ui) => {
      tracks[ui].s[i] = length[ui];
      const [ax, ay] = pt(ui, i);
      const [bx, by] = pt(ui, i + 1);
      if (u.type === "crew") {
        const end = tripEnd[ui][i];
        if (end > i && roadRouter) {
          const [ex, ey] = pt(ui, end);
          const route = roadRouter.route(ax, ay, ex, ey, state);
          // One sim-minute per frame: metres per minute → km/h is × 0.06. Too fast = the sim went cross-country.
          if ((pathLength(route) * 0.06) / (end - i) <= MAX_ROAD_KMH) {
            const base = length[ui];
            append(ui, route);
            trips.push({ ui, from: i, to: end, base, total: length[ui] - base });
            routed[ui].fill(1, i, end);
            return;
          }
        }
        if (routed[ui][i] || Math.hypot(bx - ax, by - ay) < 0.5) return; // inside a routed trip / standing still
        if (!onMap(info, ax, ay) || !onMap(info, bx, by)) return append(ui, [ax, ay, bx, by]);
        let leg = roadRouter ? roadRouter.route(ax, ay, bx, by, state) : offRoadLeg(offRoad, ax, ay, bx, by, state);
        if (roadRouter && pathLength(leg) * 0.06 > MAX_ROAD_KMH) leg = offRoadLeg(offRoad, ax, ay, bx, by, state);
        return append(ui, leg);
      }
      if (Math.hypot(bx - ax, by - ay) < 0.5) return; // standing still
      // Aircraft: a Catmull-Rom curve; a drop splits it at the drop point.
      const p1 = [ax, ay];
      const p2 = [bx, by];
      const drop = dropPoint.find((d) => d.ui === ui && d.i === i);
      if (drop) {
        const dp = [drop.x, drop.y];
        append(ui, curve(pt(ui, i - 1), p1, dp, p2, 12));
        drop.s = length[ui];
        append(ui, curve(p1, dp, p2, pt(ui, i + 2), 12));
      } else append(ui, curve(pt(ui, i - 1), p1, p2, pt(ui, i + 2), 16));
    });
  }

  // Inside a routed trip, minute k is as far along the route as the sim unit was along its own way (share of the
  // straight distances between its RECORDED positions; the truck points stand still while the truck is parked):
  // slow where the sim was slow, fast where it was fast.
  for (const { ui, from, to, base, total } of trips) {
    const t = tracks[ui];
    const done = [0];
    for (let k = from; k < to; k++) done.push(done[done.length - 1] + Math.hypot(t.crewX[k + 1] - t.crewX[k], t.crewY[k + 1] - t.crewY[k]));
    const all = done[done.length - 1];
    for (let k = from + 1; k < to; k++) t.s[k] = base + total * (all > 0 ? done[k - from] / all : (k - from) / (to - from));
  }

  // A truck that would need more than TRUCK_KMH on average in one minute leaves earlier (uses the still minutes
  // before it) or arrives later (the still minutes after it), as a driver would. Only still minutes are used.
  const cap = TRUCK_KMH / 0.06; // metres per sim-minute
  units.forEach((u, ui) => {
    if (u.type !== "crew") return;
    const s = tracks[ui].s;
    s[F - 1] = length[ui];
    for (let i = 0; i + 1 < F; i++) {
      const need = Math.ceil((s[i + 1] - s[i]) / cap);
      if (need <= 1) continue;
      let a = i;
      let b = i + 1;
      while (b - a < need && a > 0 && s[a - 1] === s[a]) a--;
      while (b - a < need && b + 1 < F && s[b + 1] === s[b]) b++;
      for (let k = a + 1; k < b; k++) s[k] = s[a] + ((s[b] - s[a]) * (k - a)) / (b - a);
    }
  });

  // ---- timing: each unit's path, its arc length at every minute and its speed there.
  units.forEach((_, ui) => {
    const t = tracks[ui];
    t.s[F - 1] = length[ui];
    t.path = Float32Array.from(paths[ui]);
    t.cum = new Float32Array(t.path.length / 2);
    for (let k = 1; k < t.cum.length; k++) t.cum[k] = t.cum[k - 1] + Math.hypot(t.path[2 * k] - t.path[2 * k - 2], t.path[2 * k + 1] - t.path[2 * k - 1]);
    for (let i = 1; i + 1 < F; i++) {
      const before = t.s[i] - t.s[i - 1];
      const after = t.s[i + 1] - t.s[i];
      if (before <= 0 || after <= 0) continue; // next to a still minute: speed 0 (ease in / out)
      // Turning back (sharper than 90°) means stopping first.
      const [x0, y0] = pointAt(t, t.s[i] - Math.min(10, before));
      const [x1, y1] = pointAt(t, t.s[i]);
      const [x2, y2] = pointAt(t, t.s[i] + Math.min(10, after));
      const cos = ((x1 - x0) * (x2 - x1) + (y1 - y0) * (y2 - y1)) / (Math.hypot(x1 - x0, y1 - y0) * Math.hypot(x2 - x1, y2 - y1) || 1);
      if (cos < STOP_TURN_COS) continue;
      t.v[i] = Math.min((before + after) / 2, 3 * before, 3 * after); // ≤ 3 × distance: never runs backwards
    }
  });
  // The moment of each drop: when the timed motion reaches the drop point (bisection; the arc only grows).
  for (const d of dropPoint) {
    const t = tracks[d.ui];
    let a = 0;
    let b = 1;
    for (let k = 0; k < 30; k++) {
      const m = (a + b) / 2;
      if (arcAt(t, d.i + m) < d.s) a = m;
      else b = m;
    }
    t.drops.push({ at: d.i + (a + b) / 2, x: d.x, y: d.y, liters: d.liters });
  }
  const dropMask = units.map(() => new Uint8Array(N)); // samples flown at drop height (exempt from look-ahead)

  // ---- pass 2: positions every SUB-th of a minute, and the flight targets of the aircraft.
  resetState();
  for (let i = 0; i < F; i++) {
    for (const [idx, name] of frames[i].fire) state[idx] = STATE_CODE[name];
    units.forEach((u, ui) => {
      const t = tracks[ui];
      const last = i === F - 1;
      for (let s = 0; s < (last ? 1 : SUB); s++) {
        const k = i * SUB + s;
        const f = s / SUB;
        [t.x[k], t.y[k]] = pointAt(t, arcAt(t, i + f));
        // --- flight targets (aircraft)
        const x = t.x[k];
        const y = t.y[k];
        const g = groundY(info, x, y);
        t.alt[k] = g;
        if (u.type === "crew") continue;
        const air = AIR[u.type];
        const fr = frames[i].units[ui];
        const near = (p: [number, number] | null, r: number) => p !== null && Math.hypot(p[0] - x, p[1] - y) < r;
        const parked = u.type === "heli" ? fr.status === "grounded" || ((fr.status === "idle" || fr.status === "refilling") && near(where.heliBase, 250)) : fr.status !== "working" && fr.status !== "traveling" && near(where.staging, 80);
        if (parked) {
          lo[ui][k] = want[ui][k] = g;
          continue;
        }
        let floor = g + air.minSafe;
        let desire = g + air.cruise;
        // A drop run: the approach, the drop and the climb-out are flown under the smoke column (DROP_RUN minutes).
        const run = u.type === "heli" && t.drops.some((d) => Math.abs(d.at - (i + f)) <= DROP_RUN);
        // Fire below: climb over the flames and the smoke column (higher if the fire is on a high slope).
        if (onMap(info, x, y) && !run) {
          const r0 = Math.floor(y / info.cell);
          const c0 = Math.floor(x / info.cell);
          let top = -Infinity;
          for (let r = r0 - FIRE_RADIUS_CELLS; r <= r0 + FIRE_RADIUS_CELLS; r++)
            for (let c = c0 - FIRE_RADIUS_CELLS; c <= c0 + FIRE_RADIUS_CELLS; c++)
              if (r >= 0 && c >= 0 && r < n && c < n && state[r * n + c] === STATE_CODE.BURNING) top = Math.max(top, cellGround[r * n + c]);
          if (top > -Infinity) floor = Math.max(floor, top + air.plume);
        }
        desire = Math.max(desire, floor);
        if (u.type === "heli") {
          // Bucket drop by this helicopter in this minute: down to drop height around the moment it is over the target.
          const drop = t.drops.find((d) => Math.abs(d.at - (i + f)) <= DROP_WINDOW);
          if (drop) {
            floor = desire = Math.max(groundY(info, drop.x, drop.y), g) + air.drop;
            dropMask[ui][k] = 1;
          }
          // Filling the bucket: hover low over the water.
          const dip = fr.status === "refilling" ? where.dips.find((d) => Math.hypot(d.x - x, d.y - y) < 200) : undefined;
          if (dip) floor = desire = dip.waterY + air.dip;
        }
        lo[ui][k] = floor;
        want[ui][k] = desire;
      }
    });
  }

  units.forEach((u, ui) => {
    const t = tracks[ui];
    if (u.type !== "crew") smoothAltitude(t, lo[ui], want[ui], u.type, info, dropMask[ui]);
    else t.agl.fill(0);
    computeAttitude(t, u.type);
  });
  return tracks;
}

/** Rate-limited altitude: respects the lower bound, starts climbs early, descends gradually. */
function smoothAltitude(t: Track, lo: Float32Array, want: Float32Array, type: "heli" | "drone", info: TerrainInfo, drop: Uint8Array) {
  const N = lo.length;
  const air = AIR[type];
  const climb = air.climb * DT_S * info.exaggeration;
  const descent = air.descent * DT_S * info.exaggeration;
  // Terrain ahead: the floor at k must already clear the floor of the next LOOKAHEAD samples.
  const floor = new Float32Array(N);
  // Drop samples are exempt: over the target the pilot flies the drop height, and climbs out after (D96).
  for (let k = 0; k < N; k++) {
    let m = lo[k];
    if (!drop[k]) for (let j = k + 1; j <= Math.min(N - 1, k + LOOKAHEAD); j++) m = Math.max(m, lo[j]);
    floor[k] = m;
  }
  // Make the floor flyable: climb in time for what is ahead, and never fall faster than `descent`.
  for (let k = N - 2; k >= 0; k--) if (!drop[k]) floor[k] = Math.max(floor[k], floor[k + 1] - climb);
  for (let k = 1; k < N; k++) floor[k] = Math.max(floor[k], floor[k - 1] - descent);
  // Forward pass towards the desired altitude, then a backward pass so descents start early enough.
  const a = t.alt;
  const ground = Float32Array.from(t.alt);
  a[0] = Math.max(floor[0], want[0]);
  for (let k = 1; k < N; k++) a[k] = Math.max(floor[k], Math.min(Math.max(want[k], a[k - 1] - descent), a[k - 1] + climb));
  for (let k = N - 2; k >= 0; k--) a[k] = Math.max(floor[k], Math.min(a[k], a[k + 1] + descent));
  for (let k = 0; k < N; k++) t.agl[k] = Math.max(0, (a[k] - ground[k]) / info.exaggeration);
}

/** Heading (rate-limited for aircraft), bank from turn rate × speed, pitch from speed. */
function computeAttitude(t: Track, type: UnitTypeName) {
  const N = t.x.length;
  let prev = 0;
  let found = false;
  // Raw heading from the direction of travel; hold it while stationary.
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const dx = t.x[b] - t.x[a];
    const dy = t.y[b] - t.y[a];
    if (Math.hypot(dx, dy) > 0.3) {
      const raw = Math.atan2(dx, dy);
      if (!found) {
        for (let j = 0; j < k; j++) t.heading[j] = raw; // face the first move from the start
        prev = raw;
        found = true;
      }
      const limit = type === "crew" ? Math.PI : AIR[type].maxTurn;
      prev += Math.max(-limit, Math.min(limit, wrap(raw - prev)));
    }
    t.heading[k] = prev;
  }
  // Light smoothing (moving average over ±2 samples of the unwrapped angle).
  const h = Float32Array.from(t.heading);
  for (let k = 0; k < N; k++) {
    let sum = 0;
    let cnt = 0;
    for (let j = Math.max(0, k - 2); j <= Math.min(N - 1, k + 2); j++) {
      sum += h[j];
      cnt++;
    }
    t.heading[k] = sum / cnt;
  }
  if (type === "crew") return;
  const air = AIR[type];
  const speed = new Float32Array(N);
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const span = (b - a) * DT_S || DT_S;
    speed[k] = Math.hypot(t.x[b] - t.x[a], t.y[b] - t.y[a]) / span; // m/s
  }
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const span = (b - a) * DT_S || DT_S;
    const v = speed[k];
    const omega = (t.heading[b] - t.heading[a]) / span; // rad/s, + = left turn
    const accel = (speed[b] - speed[a]) / span; // m/s², + = speeding up
    t.bank[k] = Math.max(-air.maxBank, Math.min(air.maxBank, Math.atan((v * omega) / 9.81)));
    // Nose down with speed, plus the rotor tilt that makes the acceleration (tan = a / g): forward to speed up,
    // back (flare) to slow down. Capped like the bank.
    const tilt = Math.max(-air.maxBank, Math.min(air.maxBank, Math.atan(accel / 9.81)));
    t.pitch[k] = -air.cruisePitch * Math.min(1, v / air.vRef) - tilt;
  }
}
