// Unit tracks: where each unit is, how high, and which way it points, at any moment of the replay.
//
// The simulator records, for every unit and every sim-minute, the polyline it actually moved along in that minute
// (episode format v2 `path`, Phase 4g, D122). The viewer draws ONLY that, exactly (D98, D123): it never routes a unit,
// never moves a recorded point and never adds one. Every track is precomputed once per episode, so playing, scrubbing
// and rewinding all show exactly the same motion:
//
// - Path: each unit gets ONE continuous polyline for the whole episode (the recorded minute paths joined end to end),
//   and the arc length along it at every minute sample. Positions are read off this polyline exactly.
// - Fire engines: the simulator drives them ON the OpenStreetMap road line (D123, src/units/roadgraph.py): their
//   recorded points are the road's own vertices and the trucks' anchors on it, the same polylines this viewer draws
//   as roads (the map file's `roads`). So a truck follows the drawn road bend by bend.
// - Speed (D111, D195): inside a minute the distance along the path follows a trapezoid speed profile (was a cubic Hermite) whose end speeds are
//   shared with the neighbouring minutes. So speed changes smoothly across minutes, a unit eases into a stop and out
//   of it (speed 0 next to a still minute or a turn-back), and still passes every recorded minute position exactly.
//   End speeds are capped at 3 × the minute's distance, so it never runs backwards. Only the timing inside a minute
//   is the viewer's; where the unit is at each minute is the file's.
// - Aircraft (helicopters, drones) fly the recorded polyline too: straight legs between the recorded turning
//   points (base, dip site, drop target), as the simulator flies them. They slow down to a hover at a sharp turn
//   (the stop-and-turn rule of the timing), their heading turns at a limited rate, they bank into turns like a
//   coordinated turn (tan(bank) = speed × turn rate / g), pitch nose-down with speed and acceleration, and nose-up
//   (flare) while they slow down. Only the height is the viewer's.
// - Aircraft altitude: never below the terrain ahead + a cruise clearance, climbs over the fire
//   (flames and smoke column) — so over a fire on a high slope they fly higher — descends to drop
//   height for a water drop, hovers low over the reservoir to fill the bucket, and lands on the
//   helipad / at staging. Climb and descent are rate-limited, and climbs start early enough to clear
//   the next ridge (a backward pass), so the altitude never jumps.
// - An engine's crew on foot (D103) walks its own recorded path (`crew.path`) at constant speed inside the minute;
//   in the minute it gets off, it rides in the truck until the truck passes the point where it got off.
//
// Altitude numbers are viewer assumptions (the physics has no altitude): see AIR below.

import type { UnitTypeName } from "../contract";
import type { EpisodeEvent } from "./episode";
import type { MapFile } from "./data";
import type { Replay } from "./replay";
import { STATE_CODE } from "./replay";
import { groundY, lakeSurfaceY, onMap, type TerrainInfo } from "./terrain";

export const SUB = 10; // samples per sim-minute (one every 6 sim-seconds)
const DT_S = 60 / SUB;

/** Flight rules per aircraft type (metres above ground, m/s, rad per sample). 🔴 viewer assumptions.
 * heli.dip (D125): the helicopter origin 12 m above the water puts the bucket bottom 1.5 m under it (bucket bottom is
 * 13.5 m below the origin, Units.tsx), so the 1.8 m bucket really fills; at 18 m it hung 4.5 m above the water. */
const AIR = {
  heli: { cruise: 150, minSafe: 60, plume: 110, drop: 35, dip: 12, climb: 7.5, descent: 6, maxTurn: 0.5, maxBank: 0.5, cruisePitch: 0.14, vRef: 33 },
  drone: { cruise: 90, minSafe: 40, plume: 70, drop: 0, dip: 0, climb: 5, descent: 4, maxTurn: 1.6, maxBank: 0.35, cruisePitch: 0.3, vRef: 10 },
} as const;
const DROP_WINDOW = 0.15; // minutes either side of the drop moment flown at drop height (±9 s)
const DROP_RUN = 0.6; // minutes either side of it flown under the smoke column (approach and climb-out)
// Mirror of configs/units.yaml `heli.drop_min` (0.5 🔴): the helicopter hovers over the target this long and the water
// leaves at the end (V2 audit 2026-11-15). Not in the episode file yet: docs/audit/viewer/DATA_REQUESTS.md.
export const DROP_MIN = 0.5;
const LOOKAHEAD = 5; // samples (30 s) of terrain ahead the aircraft must already clear
const FIRE_RADIUS_CELLS = 5; // fire within 150 m raises the aircraft above the plume
const AXLE_M = 3; // rear and front axle this far behind / ahead of the truck's centre (9 m engine)
const STOP_TURN_COS = 0; // a turn sharper than 90° between two minutes = stop and turn back (speed 0 there)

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
  /** Helicopters: each bucket drop — `from` … `at`: the playhead positions of the hover over the drop point (DROP_MIN
   * long; the water leaves at `at`), and the point. */
  drops: { from: number; at: number; x: number; y: number; liters: number }[];
  /** Minute i → its drop hover: the timed motion reaches arc `s` at share `a` of the minute and stays there for share
   * `h`, then flies on (arcAt). */
  holds: Map<number, { a: number; h: number; s: number }>;
  /** Engines: the crew's recorded walk during the minute that ends at frame i (x, y, ...), null while aboard. */
  crewLegs: (Float32Array | null)[];
  /** Engines: share of minute i - 1 → i before the crew is out (the truck first drives to where it gets off). */
  crewStart: Float32Array;
  /** Engines: every recorded crew walk joined into one polyline (V3), so the firefighters can walk it in single file
   * and the hose can lie along it. Arc length at its points; per frame i (the walk of minute i - 1 → i): the arc where
   * that walk starts and ends, where the outing it belongs to began (the truck), and 1 if the crew boards after it. */
  crewPath: Float32Array;
  crewCum: Float32Array;
  crewA: Float32Array;
  crewB: Float32Array;
  crewFrom: Float32Array;
  crewLast: Uint8Array;
  /** Helicopters: the bucket line's angle from plumb, [east, south] radians, PEND samples per minute (V3 pendulum). */
  swing: Float32Array | null;
}

/** Bucket pendulum (V3): one sample per sim-second. Numbers 🔴 viewer assumptions (docs/knowledge/assumptions.md). */
const PEND = 60;
const BUCKET = {
  lineM: 10.7, // hook swivel → bucket centre (UnitModels.tsx: swivel 1.9 m under the origin, bucket centre 10.7 m lower)
  emptyKg: 80, // a 700–1,000 L Bambi bucket with its line
  cdaM2: 1.5, // drag area: a ~1.4 m bell, Cd ≈ 1
  damping: 0.12, // share of critical damping (line friction + air)
  maxRad: 1.1,
};
const AIR_RHO = 1.2;
const G = 9.81;

/**
 * An engine's crew at a fractional frame position (D103, D122). During minute i → i + 1 the crew is drawn on foot if
 * frame i + 1 has a `crew` entry (it walked in that minute: out to the work, along the line, or back to the truck before
 * boarding), at the point of its recorded walk reached at the same share of the minute (constant speed). Otherwise it
 * rides in the truck and is not drawn on foot.
 */
export function sampleCrew(t: Track, position: number, out: { x: number; y: number; out: boolean }) {
  const F = t.crewLegs.length;
  out.out = false;
  if (F < 2) return out;
  const p = Math.min(Math.max(position, 0), F - 1);
  const i = Math.min(Math.floor(p), F - 2);
  const leg = t.crewLegs[i + 1];
  const start = t.crewStart[i + 1];
  const f = p - i;
  if (!leg || f < start) return out;
  out.out = true;
  [out.x, out.y] = alongPolyline(leg, start < 1 ? (f - start) / (1 - start) : 1);
  return out;
}

/** Where an engine's crew is on its joined walk (V3), at a fractional frame position: `s` = the lead firefighter's arc
 * (exactly the point sampleCrew gives), `from` = the arc where this outing began at the truck, `close` 0–1 = how far
 * the file has closed up while the crew walks back to board. `out` false = aboard. */
export interface CrewArc {
  out: boolean;
  s: number;
  from: number;
  close: number;
}

export function crewArc(t: Track, position: number, out: CrewArc): CrewArc {
  const F = t.crewLegs.length;
  out.out = false;
  if (F < 2) return out;
  const p = Math.min(Math.max(position, 0), F - 1);
  const i = Math.min(Math.floor(p), F - 2);
  const L = i + 1;
  const start = t.crewStart[L];
  const f = p - i;
  if (!t.crewLegs[L] || f < start) return out;
  const u = start < 1 ? (f - start) / (1 - start) : 1;
  out.out = true;
  out.s = t.crewA[L] + (t.crewB[L] - t.crewA[L]) * u;
  out.from = t.crewFrom[L];
  // Walking back to board: the firefighters behind the lead close up on it, so all of them reach the truck together.
  const k = Math.min(Math.max((u - 0.55) / 0.45, 0), 1);
  out.close = t.crewLast[L] && t.crewB[L] - t.crewA[L] > 1 ? k * k * (3 - 2 * k) : 0;
  return out;
}

/** The point at arc length `s` on an engine crew's joined walk, written into `out` ([x, y]). */
export function crewPointAt(t: Track, s: number, out: [number, number]): [number, number] {
  const { crewPath: path, crewCum: cum } = t;
  const n = cum.length;
  if (n === 0) return out;
  if (n < 2 || s <= 0) {
    out[0] = path[0];
    out[1] = path[1];
    return out;
  }
  if (s >= cum[n - 1]) {
    out[0] = path[2 * n - 2];
    out[1] = path[2 * n - 1];
    return out;
  }
  let lo = 0;
  let hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= s) lo = mid;
    else hi = mid;
  }
  const seg = cum[hi] - cum[lo];
  const u = seg > 0 ? (s - cum[lo]) / seg : 0;
  out[0] = path[2 * lo] + (path[2 * hi] - path[2 * lo]) * u;
  out[1] = path[2 * lo + 1] + (path[2 * hi + 1] - path[2 * lo + 1]) * u;
  return out;
}

/** The bucket line's angle from plumb at a fractional frame position ([east, south] radians, 0 when none). */
export function sampleSwing(t: Track, position: number, out: [number, number]): [number, number] {
  const sw = t.swing;
  out[0] = out[1] = 0;
  if (!sw) return out;
  const last = sw.length / 2 - 1;
  const p = Math.min(Math.max(position * PEND, 0), last);
  const k = Math.min(Math.floor(p), Math.max(last - 1, 0));
  const f = p - k;
  out[0] = sw[2 * k] + (sw[2 * k + 2] - sw[2 * k]) * f;
  out[1] = sw[2 * k + 1] + (sw[2 * k + 3] - sw[2 * k + 1]) * f;
  return out;
}

/** The point at share `u` (0–1) of a flat x, y polyline's length. */
function alongPolyline(pts: Float32Array, u: number): [number, number] {
  let total = 0;
  for (let k = 2; k < pts.length; k += 2) total += Math.hypot(pts[k] - pts[k - 2], pts[k + 1] - pts[k - 1]);
  let left = total * Math.min(Math.max(u, 0), 1);
  for (let k = 2; k < pts.length; k += 2) {
    const d = Math.hypot(pts[k] - pts[k - 2], pts[k + 1] - pts[k - 1]);
    if (d > 0 && left <= d) return [pts[k - 2] + ((pts[k] - pts[k - 2]) * left) / d, pts[k - 1] + ((pts[k + 1] - pts[k - 1]) * left) / d];
    left -= d;
  }
  return [pts[pts.length - 2], pts[pts.length - 1]];
}

/** The playhead position inside minute i → i + 1 at which the timed motion reaches arc length s (bisection; the arc
 * only grows). A minute without motion gives its middle. */
function momentOf(t: Track, i: number, s: number): number {
  if (t.s[i + 1] - t.s[i] < 0.5) return i + 0.5;
  let a = 0;
  let b = 1;
  for (let k = 0; k < 30; k++) {
    const m = (a + b) / 2;
    if (arcAt(t, i + m) < s) a = m;
    else b = m;
  }
  return i + (a + b) / 2;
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
export function arcAt(t: Track, position: number): number {
  const F = t.s.length;
  if (F < 2) return t.s[0] ?? 0;
  const p = Math.min(Math.max(position, 0), F - 1);
  const i = Math.min(Math.floor(p), F - 2);
  const f = p - i;
  const len = t.s[i + 1] - t.s[i];
  if (len <= 0) return t.s[i];
  const hold = t.holds.get(i);
  if (!hold) return hermite(t.s[i], len, t.v[i], t.v[i + 1], f);
  // A drop hover in this minute: fly to the drop point, stay there, fly on (each part eased, speed 0 at the hover).
  const { a, h, s } = hold;
  if (f < a) return hermite(t.s[i], s - t.s[i], Math.min(t.v[i] * a, 3 * (s - t.s[i])), 0, f / a);
  if (f < a + h || a + h >= 1) return s;
  const rest = 1 - a - h;
  return hermite(s, t.s[i + 1] - s, 0, Math.min(t.v[i + 1] * rest, 3 * (t.s[i + 1] - s)), (f - a - h) / rest);
}

/** Share of a stretch spent changing speed at each end (V4, D195) 🔴 visual. */
const RAMP = 0.25;

/** Arc length over one stretch with a trapezoid speed profile: start s0, length len, end speeds v0, v1 (metres per
 * stretch), share f. The speed ramps linearly from v0 to a steady vm over the first RAMP of the stretch, holds vm, and
 * ramps to v1 over the last RAMP; vm is chosen so the stretch covers exactly `len`. It replaces the cubic Hermite (D111),
 * whose speed peaked at 1.5 × the stretch's mean between two stops: drawn helicopters flew up to ~320 km/h for a
 * moment where the simulator flies 120 km/h (V3b speed report). The trapezoid peaks at 1.33 × the mean at most. */
function hermite(s0: number, len: number, v0: number, v1: number, f: number): number {
  const r = RAMP;
  const vm = Math.max(0, (len - (r * (v0 + v1)) / 2) / (1 - r));
  if (f < r) return s0 + v0 * f + ((vm - v0) * f * f) / (2 * r);
  const d0 = (r * (v0 + vm)) / 2;
  if (f <= 1 - r) return s0 + d0 + vm * (f - r);
  const g = f - (1 - r);
  return s0 + d0 + vm * (1 - 2 * r) + vm * g + ((v1 - vm) * g * g) / (2 * r);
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

// ---------------------------------------------------------------- curves and angles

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
  const where = places(map, info);
  const n = info.n;

  // Ground height of every cell centre (fire-top lookups), and the fire state at each frame (replayed in pass 2).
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
    holds: new Map(),
    crewLegs: new Array<Float32Array | null>(F).fill(null),
    crewStart: new Float32Array(F),
    crewPath: new Float32Array(0),
    crewCum: new Float32Array(0),
    crewA: new Float32Array(F),
    crewB: new Float32Array(F),
    crewFrom: new Float32Array(F),
    crewLast: new Uint8Array(F),
    swing: null,
  }));
  // Per-sample flight targets for aircraft: lower bound and desired altitude (world Y).
  const lo = units.map(() => new Float32Array(N));
  const want = units.map(() => new Float32Array(N));

  const pt = (ui: number, i: number): [number, number] => {
    const f = frames[Math.min(Math.max(i, 0), F - 1)].units[ui];
    return [f.x, f.y];
  };
  // What unit ui moved along in minute i → i + 1: frame i + 1's recorded `path` (it starts at frame i's position and
  // ends at frame i + 1's, scripts/check_episode.py). Files from before Phase 4g have no path: the straight line
  // between the two positions.
  const recorded = (ui: number, i: number): [number, number][] => {
    const b = frames[i + 1].units[ui];
    const raw = b.path?.length ? b.path.map((q) => [q[0], q[1]] as [number, number]) : [[frames[i].units[ui].x, frames[i].units[ui].y], [b.x, b.y]] as [number, number][];
    const pts: [number, number][] = [pt(ui, i), ...raw.slice(1, -1), pt(ui, i + 1)];
    return pts.filter((q, k) => k === 0 || Math.hypot(q[0] - pts[k - 1][0], q[1] - pts[k - 1][1]) > 1e-3);
  };

  const cellM = replay.header.cellM;
  const centre = (q: [number, number]) => Math.abs(((q[0] / cellM) % 1) - 0.5) < 0.02 && Math.abs(((q[1] / cellM) % 1) - 0.5) < 0.02;
  // Every bucket drop (the legs pass over the drop point): a drop recorded in frame i + 1 happened during minute
  // i → i + 1 (a frame's events are what happened since the previous frame). Its moment comes from the timing below.
  const dropPoint: { ui: number; i: number; x: number; y: number; liters: number; s: number }[] = [];
  for (let i = 0; i + 1 < F; i++) {
    for (const e of frames[i + 1].events as EpisodeEvent[]) {
      const ui = units.findIndex((u) => u.id === e.unit);
      if (e.type === "drop" && ui >= 0 && units[ui].type === "heli") dropPoint.push({ ui, i, x: e.x, y: e.y, liters: Number(e.liters ?? 0), s: -1 });
    }
  }

  // ---- pass 1: one leg per unit and minute (the recorded path), joined end to end into each unit's path.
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
  for (let i = 0; i + 1 < F; i++) {
    units.forEach((_, ui) => {
      tracks[ui].s[i] = length[ui];
      const pts = recorded(ui, i);
      const drop = dropPoint.find((d) => d.ui === ui && d.i === i);
      if (pts.length < 2) {
        if (drop) drop.s = length[ui]; // dropping while hovering over the target: the drop moment is mid-minute
        return; // standing still
      }
      const start = length[ui];
      append(ui, pts.flat()); // trucks and aircraft alike: exactly the recorded points
      if (drop) {
        // The drop moment: where the helicopter is when it releases = its recorded point nearest the drop point (the
        // water lands a little off it: wind drift and aim error, shown by WaterFx).
        // The simulator hovers over its target cell's CENTRE (D182) and records where the water landed (aim error
        // σ 12 m): the hover is the recorded point that is a cell centre nearest the landing point.
        const off = (q: [number, number]) => Math.hypot(q[0] - drop.x, q[1] - drop.y) + (centre(q) ? 0 : 1e4);
        let best = off(pts[0]);
        let s0 = start;
        let at = start;
        for (let k = 1; k < pts.length; k++) {
          s0 += Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]);
          const d = off(pts[k]);
          if (d < best) [best, at] = [d, s0];
        }
        drop.s = at;
      }
    });
  }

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

  // ---- engine crews (D103): each minute's recorded walk; in the minute the crew gets off, it is out only once the
  // truck has driven to the point where it got off (its walk starts there, on the truck's own recorded path).
  units.forEach((u, ui) => {
    if (u.type !== "crew") return;
    const t = tracks[ui];
    for (let i = 1; i < F; i++) {
      const crew = frames[i].units[ui].crew;
      if (!crew) continue;
      const before = frames[i - 1].units[ui];
      const from: [number, number] = before.crew ? [before.crew.x, before.crew.y] : [before.x, before.y];
      const walk = crew.path?.length ? crew.path : [from, [crew.x, crew.y] as [number, number]];
      t.crewLegs[i] = Float32Array.from(walk.flatMap((q) => [q[0], q[1]]));
      if (before.crew) continue; // already out at the start of the minute
      // Got off this minute: the truck's path point (inside this minute) nearest to where the walk starts.
      const [gx, gy] = walk[0];
      let sOff = t.s[i - 1];
      let best = Infinity;
      for (let k = 0; k < t.cum.length; k++) {
        if (t.cum[k] < t.s[i - 1] - 1e-3 || t.cum[k] > t.s[i] + 1e-3) continue;
        const d = Math.hypot(t.path[2 * k] - gx, t.path[2 * k + 1] - gy);
        if (d < best) [best, sOff] = [d, t.cum[k]];
      }
      t.crewStart[i] = t.s[i] - t.s[i - 1] < 0.5 ? 0 : momentOf(t, i - 1, sOff) - (i - 1);
    }
    joinCrewWalks(t);
  });

  // Each drop: the helicopter hovers over the drop point for DROP_MIN, as the simulator does, and the water leaves at
  // the end. In a minute it also flew in, the flying shares the rest of the minute in proportion to its length (the
  // simulator flies at one speed); the hover starts when the flight reaches the drop point.
  for (const d of dropPoint) {
    const t = tracks[d.ui];
    const len = t.s[d.i + 1] - t.s[d.i];
    if (d.s < 0 || len < 0.5 || t.holds.has(d.i)) {
      const at = d.s < 0 || len < 0.5 ? d.i + Math.min(1, DROP_MIN) : momentOf(t, d.i, d.s); // hovering all minute
      t.drops.push({ from: Math.max(d.i, at - DROP_MIN), at, x: d.x, y: d.y, liters: d.liters });
      continue;
    }
    const h = Math.min(DROP_MIN, 0.9);
    const a = ((1 - h) * (d.s - t.s[d.i])) / len;
    t.holds.set(d.i, { a, h, s: d.s });
    if (a < 1e-3) t.v[d.i] = 0; // the hover starts at the minute: arrive at rest
    if (a + h > 1 - 1e-3) t.v[d.i + 1] = 0;
    t.drops.push({ from: d.i + a, at: d.i + a + h, x: d.x, y: d.y, liters: d.liters });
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
          const drop = t.drops.find((d) => i + f >= d.from - DROP_WINDOW && i + f <= d.at + DROP_WINDOW);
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
    if (u.type === "heli") t.swing = bucketSwing(t, Float32Array.from(frames, (f) => f.units[ui].water ?? 0));
  });
  return tracks;
}

/** Engines (V3): the recorded crew walks of every minute, joined into one polyline with the arc at each minute. A new
 * outing starts at the truck; the jump from the last outing's end is never walked (the file is clamped at `crewFrom`). */
function joinCrewWalks(t: Track) {
  const F = t.crewLegs.length;
  const pts: number[] = [];
  const cum: number[] = [];
  const add = (x: number, y: number) => {
    const n = pts.length;
    if (n && Math.hypot(x - pts[n - 2], y - pts[n - 1]) < 1e-3) return;
    cum.push(n ? cum[cum.length - 1] + Math.hypot(x - pts[n - 2], y - pts[n - 1]) : 0);
    pts.push(x, y);
  };
  const arc = () => cum[cum.length - 1] ?? 0;
  let from = 0;
  for (let i = 1; i < F; i++) {
    const leg = t.crewLegs[i];
    if (!leg) continue;
    add(leg[0], leg[1]);
    if (!t.crewLegs[i - 1]) from = arc();
    t.crewA[i] = arc();
    for (let k = 2; k < leg.length; k += 2) add(leg[k], leg[k + 1]);
    t.crewB[i] = arc();
    t.crewFrom[i] = from;
    t.crewLast[i] = i + 1 >= F || !t.crewLegs[i + 1] ? 1 : 0;
  }
  t.crewPath = Float32Array.from(pts);
  t.crewCum = Float32Array.from(cum);
}

/**
 * The Bambi bucket as a damped pendulum under the helicopter (V3), integrated once per episode in sim time so playing,
 * scrubbing and rewinding show the same swing. Forces on the bucket, relative to the hook: gravity (restoring,
 * tan θ = horizontal / g, so a steady drag gives the exact trail angle), the helicopter's own acceleration (the bucket
 * lags when it speeds up, swings ahead when it brakes) and air drag ½ρ·CdA·v² on the bucket (empty buckets trail far
 * behind at cruise, full ones hang almost plumb: water mass from the recorded `water`). Still air (no wind). On the
 * ground it rests plumb. Small-angle per axis, semi-implicit Euler at 0.25 s.
 */
function bucketSwing(t: Track, water: Float32Array): Float32Array {
  const N = t.x.length;
  const F = water.length;
  const vx = new Float32Array(N);
  const vy = new Float32Array(N);
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const span = (b - a) * DT_S || DT_S;
    vx[k] = (t.x[b] - t.x[a]) / span;
    vy[k] = (t.y[b] - t.y[a]) / span;
  }
  const ax = new Float32Array(N);
  const ay = new Float32Array(N);
  for (let k = 0; k < N; k++) {
    const a = Math.max(0, k - 1);
    const b = Math.min(N - 1, k + 1);
    const span = (b - a) * DT_S || DT_S;
    ax[k] = (vx[b] - vx[a]) / span;
    ay[k] = (vy[b] - vy[a]) / span;
  }
  const M = (F - 1) * PEND + 1;
  const out = new Float32Array(2 * M);
  const L = BUCKET.lineM;
  const w0 = Math.sqrt(G / L);
  const c = 2 * BUCKET.damping * w0;
  const STEPS = 4;
  const dt = 60 / PEND / STEPS;
  let te = 0;
  let ts = 0;
  let we = 0;
  let ws = 0;
  const at = (arr: Float32Array, q: number) => {
    const k = Math.min(Math.floor(q), N - 2);
    return N < 2 ? arr[0] : arr[k] + (arr[k + 1] - arr[k]) * (q - k);
  };
  for (let m = 0; m < M; m++) {
    out[2 * m] = te;
    out[2 * m + 1] = ts;
    for (let j = 0; j < STEPS; j++) {
      const minute = (m + j / STEPS) / PEND;
      const q = Math.min(minute * SUB, N - 1);
      if (at(t.agl, q) < 2) {
        te = ts = we = ws = 0; // on the ground: the bucket rests (and is not drawn)
        continue;
      }
      const ux = at(vx, q);
      const uy = at(vy, q);
      const v = Math.hypot(ux, uy);
      const mass = BUCKET.emptyKg + water[Math.min(Math.floor(minute), F - 1)];
      const drag = (0.5 * AIR_RHO * BUCKET.cdaM2 * v * v) / mass; // m/s², against the motion
      const fe = -at(ax, q) - (v > 0.1 ? (drag * ux) / v : 0);
      const fs = -at(ay, q) - (v > 0.1 ? (drag * uy) / v : 0);
      we += (-G * Math.tan(te) + fe - c * L * we) * (dt / L);
      ws += (-G * Math.tan(ts) + fs - c * L * ws) * (dt / L);
      te = Math.max(-BUCKET.maxRad, Math.min(BUCKET.maxRad, te + we * dt));
      ts = Math.max(-BUCKET.maxRad, Math.min(BUCKET.maxRad, ts + ws * dt));
    }
  }
  return out;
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
