// Unit tracks: where each unit is, how high, and which way it points, at any moment of the replay.
//
// The episode file has one position per unit per sim-minute. A helicopter covers 2 km in a minute,
// so drawing straight jumps between those samples looks like teleporting. Here every track is
// precomputed once per episode at SUB samples per minute, so playing, scrubbing and rewinding all
// show exactly the same smooth motion:
//
// - Aircraft (helicopters, drones) follow a centripetal Catmull-Rom curve through the minute samples
//   (no loops or overshoot at sharp turns). Heading turns at a limited rate; the aircraft banks into
//   turns like a coordinated turn (tan(bank) = speed × turn rate / g) and pitches nose-down with speed.
// - Aircraft altitude: never below the terrain ahead + a cruise clearance, climbs over the fire
//   (flames and smoke column) — so over a fire on a high slope they fly higher — descends to drop
//   height for a water drop, hovers low over the reservoir to fill the bucket, and lands on the
//   helipad / at staging. Climb and descent are rate-limited, and climbs start early enough to clear
//   the next ridge (a backward pass), so the altitude never jumps.
// - Fire engines drive the sim's routing rules between the minute samples (mirror of
//   src/units/pathing.py: no water, no cliffs, no village cores, no burning cells), then straighten
//   the zig-zag grid path wherever the straight line is drivable.
// - On maps with real roads (OpenStreetMap, D93, lib/roads.ts) the engines prefer them: road cells drive at road
//   speed (also through village cores, over bridges and up engineered grades), off-road costs OFFROAD_PENALTY more,
//   and the drawn path follows the road line itself. Only off-road stretches are straightened. If the road route
//   is too long to cover in the sim's minute (above MAX_ROAD_KMH), the sim truck must have gone cross-country,
//   so the viewer shows the plain off-road route instead.
//
// Altitude numbers are viewer assumptions (the physics has no altitude): see AIR below.

import type { UnitTypeName } from "../contract";
import type { EpisodeEvent } from "./episode";
import type { MapFile } from "./data";
import type { Replay } from "./replay";
import { STATE_CODE } from "./replay";
import { ROAD_SPEED_FACTOR, roadNet, type RoadNet } from "./roads";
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
/** 🔴 Viewer assumptions (D93): an engine avoids driving cross-country when a road exists (slow, risky, damages the
 * truck), and no road route is shown that would need more than MAX_ROAD_KMH to keep up with the sim's positions. */
const OFFROAD_PENALTY = 0.4;
const PARK_SNAP_M = 5; // an engine this close to a water point while refilling is filling there
const MAX_ROAD_KMH = 70;

/** Mirror of configs/units.yaml crew.routing (used if the episode header doesn't carry it). */
const DEFAULT_ROUTING = {
  max_grade: 0.35,
  village_core_neighbours: 8,
  speed_factor: { tree: 0.35, shrub: 0.5, grass: 1.0, crop: 0.9, built: 0.6, bare: 0.8, snow: 0.2, water: 0, wetland: 0 } as Record<string, number>,
};
const WORLDCOVER_NAMES: Record<number, string> = { 10: "tree", 20: "shrub", 30: "grass", 40: "crop", 50: "built", 60: "bare", 70: "snow", 80: "water", 90: "wetland", 95: "wetland", 100: "grass" };

export interface Track {
  type: UnitTypeName;
  x: Float32Array; // episode metres
  y: Float32Array;
  alt: Float32Array; // world Y (aircraft); ground Y for crews
  agl: Float32Array; // metres above the ground under the unit
  heading: Float32Array; // radians, unwrapped; 0 = moving south (+Z), π/2 = east
  bank: Float32Array; // radians, + = left wing down
  pitch: Float32Array; // radians, + = nose up
  /** Helicopters: each bucket drop — the playhead position when the bucket is over the drop point, and the point. */
  drops: { at: number; x: number; y: number; liters: number }[];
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

/** Track state at a fractional frame position (1 frame = 1 sim-minute), written into `out`. */
export function sampleTrack(t: Track, position: number, out: TrackSample): TrackSample {
  const last = t.x.length - 1;
  const s = Math.min(Math.max(position * SUB, 0), last);
  const k = Math.min(Math.floor(s), last - 1);
  const f = s - k;
  const lerp = (a: Float32Array) => a[k] + (a[k + 1] - a[k]) * f;
  out.x = lerp(t.x);
  out.y = lerp(t.y);
  out.alt = lerp(t.alt);
  out.agl = lerp(t.agl);
  out.heading = lerp(t.heading);
  out.bank = lerp(t.bank);
  out.pitch = lerp(t.pitch);
  return out;
}

// ---------------------------------------------------------------- ground routing (mirror of pathing.py)

class Router {
  readonly n: number;
  readonly factor: Float32Array;
  readonly road: Uint8Array; // 1 = drivable road cell (roads are used only if the router was given them)
  readonly h: Float32Array; // raw DEM metres (the sim's grades, not the exaggerated drawing)
  readonly maxGrade: number;
  readonly best: number;
  private cost: Float64Array;
  private parent: Int32Array;
  private stamp: Int32Array;
  private run = 0;

  constructor(map: MapFile, cfg: typeof DEFAULT_ROUTING, roads: RoadNet | null) {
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
    // Roads: off-road gets slower, road cells drive at road speed (streets run through village cores, bridges over water).
    this.road = new Uint8Array(n * n);
    if (roads && roads.pieces.length) {
      for (let i = 0; i < n * n; i++) {
        this.factor[i] *= OFFROAD_PENALTY;
        if (!roads.drivable(i)) continue;
        this.road[i] = 1;
        this.factor[i] = ROAD_SPEED_FACTOR[roads.cellClass[i]];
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
    if (this.road[a] && this.road[b]) return 0.5 * (this.factor[a] + this.factor[b]); // engineered road: no grade rule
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
 * Drivable polyline from a to b (episode metres). Road cells contribute the point of the road nearest their
 * centre (so the truck stays on the road line); runs of off-road points are straightened wherever the straight
 * line is drivable (string pulling), but never across a road stretch.
 */
function drivePath(router: Router, roads: RoadNet | null, ax: number, ay: number, bx: number, by: number, state: Uint8Array): number[] {
  const cells = router.route(router.cellOf(ax, ay), router.cellOf(bx, by), state);
  if (!cells) return [ax, ay, bx, by];
  const pts: number[] = [ax, ay];
  const onRoad: boolean[] = [false];
  for (const cell of cells.slice(0, -1)) {
    const road = router.road[cell] === 1 && roads !== null;
    pts.push(road ? roads.anchorX[cell] : (cell % router.n) * 30 + 15, road ? roads.anchorY[cell] : Math.floor(cell / router.n) * 30 + 15);
    onRoad.push(road);
  }
  pts.push(bx, by);
  onRoad.push(false);
  // String pulling: from each kept point, jump to the furthest point still reachable in a straight line,
  // without skipping a road point (a shortcut across a bend would leave the road).
  const out = [ax, ay];
  const count = pts.length / 2;
  let i = 0;
  while (i < count - 1) {
    let j = i + 1;
    while (j < count - 1 && !onRoad[j] && !onRoad[i]) j++;
    while (j > i + 1 && !router.clear(pts[2 * i], pts[2 * i + 1], pts[2 * j], pts[2 * j + 1], state)) j--;
    out.push(pts[2 * j], pts[2 * j + 1]);
    i = j;
  }
  return out;
}

const pathLength = (pts: number[]) => {
  let total = 0;
  for (let i = 2; i < pts.length; i += 2) total += Math.hypot(pts[i] - pts[i - 2], pts[i + 1] - pts[i - 1]);
  return total;
};

/** Point at fraction `f` (0–1) of a polyline's length. */
function alongPolyline(pts: number[], f: number): [number, number] {
  let total = 0;
  for (let i = 2; i < pts.length; i += 2) total += Math.hypot(pts[i] - pts[i - 2], pts[i + 1] - pts[i - 1]);
  let want = total * f;
  for (let i = 2; i < pts.length; i += 2) {
    const seg = Math.hypot(pts[i] - pts[i - 2], pts[i + 1] - pts[i - 1]);
    if (want <= seg || i === pts.length - 2) {
      const k = seg > 0 ? Math.min(1, want / seg) : 0;
      return [pts[i - 2] + (pts[i] - pts[i - 2]) * k, pts[i - 1] + (pts[i + 1] - pts[i - 1]) * k];
    }
    want -= seg;
  }
  return [pts[pts.length - 2], pts[pts.length - 1]];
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
  const router = new Router(map, cfg, roads);
  const offRoad = roads ? new Router(map, cfg, null) : router; // the sim's own rules, for the speed fallback
  const where = places(map, info);
  const n = info.n;

  // Ground height of every cell centre (fire-top lookups), and the fire state at each frame.
  const cellGround = new Float32Array(n * n);
  for (let i = 0; i < n * n; i++) cellGround[i] = groundY(info, (i % n) * info.cell + 15, Math.floor(i / n) * info.cell + 15);
  const state = new Uint8Array(n * n);
  for (let i = 0; i < n * n; i++) state[i] = map.layers.fuel[i] < 0 ? STATE_CODE.NONFUEL : STATE_CODE.UNBURNED;

  const tracks: Track[] = units.map((u) => ({
    type: u.type,
    x: new Float32Array(N),
    y: new Float32Array(N),
    alt: new Float32Array(N),
    agl: new Float32Array(N),
    heading: new Float32Array(N),
    bank: new Float32Array(N),
    pitch: new Float32Array(N),
    drops: [],
  }));
  // Per-sample flight targets for aircraft: lower bound and desired altitude (world Y).
  const lo = units.map(() => new Float32Array(N));
  const want = units.map(() => new Float32Array(N));
  const crewPath: number[][] = []; // current minute's drive path per crew
  // An engine filling at a water point stands on the road beside the drawn tank (D95), not at the bare sim point.
  const sites = waterSites(map);
  const pt = (u: number, i: number) => {
    const f = frames[Math.min(Math.max(i, 0), F - 1)].units[u];
    if (f.type === "crew" && f.status === "refilling") {
      const site = sites.find((s) => Math.hypot(s.simX - f.x, s.simY - f.y) < PARK_SNAP_M);
      if (site) return [site.parkX, site.parkY];
    }
    return [f.x, f.y];
  };

  // Every bucket drop first (the altitude rules below need to know a drop is coming): a drop recorded in frame
  // i + 1 happened during minute i → i + 1 (a frame's events are what happened since the previous frame), at the
  // share of the minute given by the distances p_i → drop point → p_(i+1). (Before D96 the dive came a minute late.)
  const dropShare = (ui: number, i: number, e: EpisodeEvent) => {
    const [ax, ay] = pt(ui, i);
    const [bx, by] = pt(ui, i + 1);
    const d1 = Math.hypot(e.x - ax, e.y - ay);
    const d2 = Math.hypot(bx - e.x, by - e.y);
    return d1 + d2 > 1 ? d1 / (d1 + d2) : 0.5;
  };
  for (let i = 0; i + 1 < F; i++) {
    for (const e of frames[i + 1].events as EpisodeEvent[]) {
      const ui = units.findIndex((u) => u.id === e.unit);
      if (e.type === "drop" && ui >= 0 && units[ui].type === "heli") {
        tracks[ui].drops.push({ at: i + dropShare(ui, i, e), x: e.x, y: e.y, liters: Number(e.liters ?? 0) });
      }
    }
  }
  const dropMask = units.map(() => new Uint8Array(N)); // samples flown at drop height (exempt from look-ahead)

  for (let i = 0; i < F; i++) {
    for (const [idx, name] of frames[i].fire) state[idx] = STATE_CODE[name];
    units.forEach((u, ui) => {
      const t = tracks[ui];
      const last = i === F - 1;
      for (let s = 0; s < (last ? 1 : SUB); s++) {
        const k = i * SUB + s;
        const f = s / SUB;
        // --- position
        if (u.type === "crew") {
          const [ax, ay] = pt(ui, i);
          const [bx, by] = pt(ui, i + 1);
          const far = Math.hypot(bx - ax, by - ay) > WALK_LIMIT_M;
          if (s === 0 || !far || !onMap(info, ax, ay) || !onMap(info, bx, by)) {
            t.x[k] = ax + (bx - ax) * f;
            t.y[k] = ay + (by - ay) * f;
          } else {
            if (s === 1) {
              crewPath[ui] = drivePath(router, roads, ax, ay, bx, by, state);
              // One sim-minute per frame: path length in metres per minute → km/h is × 0.06.
              if (roads && pathLength(crewPath[ui]) * 0.06 > MAX_ROAD_KMH) crewPath[ui] = drivePath(offRoad, null, ax, ay, bx, by, state);
            }
            [t.x[k], t.y[k]] = alongPolyline(crewPath[ui], f);
          }
        } else {
          const p1 = pt(ui, i);
          const p2 = pt(ui, i + 1);
          const drop = t.drops.find((d) => d.at >= i && d.at < i + 1);
          if (drop) {
            // The path passes over the drop point, at the share of the minute its distance gives.
            const dp = [drop.x, drop.y];
            const fD = drop.at - i;
            if (f <= fD) [t.x[k], t.y[k]] = fD > 0 ? catmull(pt(ui, i - 1), p1, dp, p2, f / fD) : p1;
            else [t.x[k], t.y[k]] = catmull(p1, dp, p2, pt(ui, i + 2), (f - fD) / (1 - fD));
          } else if (Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 0.5) [t.x[k], t.y[k]] = p1;
          else [t.x[k], t.y[k]] = catmull(pt(ui, i - 1), p1, p2, pt(ui, i + 2), f);
        }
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
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const span = (b - a) * DT_S || DT_S;
    const v = Math.hypot(t.x[b] - t.x[a], t.y[b] - t.y[a]) / span; // m/s
    const omega = (t.heading[b] - t.heading[a]) / span; // rad/s, + = left turn
    t.bank[k] = Math.max(-air.maxBank, Math.min(air.maxBank, Math.atan((v * omega) / 9.81)));
    t.pitch[k] = -air.cruisePitch * Math.min(1, v / air.vRef);
  }
}
