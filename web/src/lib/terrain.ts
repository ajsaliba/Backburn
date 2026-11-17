// Terrain helpers shared by the scene components.
// World frame: 1 unit = 1 m. X = east, Z = south (= episode "y"), Y = up. The map is centred on 0.
//
// The world has no edge. Inside the n×n episode window (192×192 since D89) the height is the real DEM. Outside it the
// DEM blends (over BLEND_M) into procedural mountains, so the camera can fly anywhere and units that
// leave the window (helibase, the reservoir the helicopters dip from) are drawn where they really are.
// Visual only: the physics only ever sees the window.
//
// Places that need flat ground get it here, so every layer (terrain mesh, trees, units) agrees:
// the helibase apron and the staging area are levelled, and the reservoir sits in a carved basin.

import type { MapFile } from "./data";
import { fbm } from "./noise";

/** A levelled area: flat at `level` within `inner` m, blending back to the terrain by `outer` m.
 * `depth` > 0 makes it a lake basin (deepest at the centre; water surface = level − LAKE_FREEBOARD_M). */
export interface Flat {
  x: number;
  y: number;
  inner: number;
  outer: number;
  level: number;
  depth: number;
}

export interface TerrainInfo {
  n: number; // cells per side (window_cells of the map file: 192 since D89, 128 in sim-v1)
  cell: number; // metres per cell (30)
  half: number; // half the map width in metres
  minElev: number;
  meanElev: number;
  exaggeration: number;
  heights: Float32Array; // elevation (m) per cell, row-major
  flats: Flat[];
  lakes: Flat[]; // the flats that are reservoirs (also in `flats`)
  heliBase: [number, number] | null; // episode metres (may be off the window)
  staging: [number, number] | null;
}

/** Visual-only roughness added on top of the 30 m DEM (± metres), so slopes are not perfectly smooth. Was 2.5 m; 0.6 m
 * since V2 so the drawn ground stays within 1 m of the DEM at every cell centre (the terrain check, D180). 🔴 */
const MICRO_RELIEF_M = 0.6;
/** Distance outside the window over which the real DEM fades into the procedural mountains. */
const BLEND_M = 1800;
/** Typical relief of the procedural mountains around the window (Mount Lebanon: ±400 m over a few km). */
const FAR_RELIEF_M = 1500;
const LAKE_RADIUS_M = 260;
const LAKE_DEPTH_M = 14;
export const LAKE_FREEBOARD_M = 1.5; // water surface below the shore level
const HELIBASE_RADIUS_M = 120;
const STAGING_RADIUS_M = 45;
const STATION_PAD_M = 20; // 🔴 station pad: tower 14.3 m from the centre + its 3 m + the road 16 m in front (D190)

export function makeTerrainInfo(map: MapFile, exaggeration: number, stationPads: { x: number; y: number }[] = []): TerrainInfo {
  const n = map.size[0];
  const heights = Float32Array.from(map.layers.elevation);
  let minElev = Infinity;
  let sum = 0;
  for (const h of heights) {
    minElev = Math.min(minElev, h);
    sum += h;
  }
  const info: TerrainInfo = {
    n,
    cell: map.cell_m,
    half: (n * map.cell_m) / 2,
    minElev,
    meanElev: sum / heights.length,
    exaggeration,
    heights,
    flats: [],
    lakes: [],
    heliBase: map.meta.heli_base ?? null,
    staging: map.meta.staging ?? null,
  };
  // Level each place at the terrain height it would have without levelling.
  const flat = (x: number, y: number, inner: number, depth: number): Flat => ({
    x,
    y,
    inner,
    outer: inner * 2.4,
    level: elevationAt(info, x, y),
    depth,
  });
  const { heli_base, staging, dip_sites } = map.meta;
  // Off-map dip sites become reservoirs (on-map water bodies are already in the DEM / land cover).
  const lakes = (dip_sites ?? []).filter(([x, y]) => !onMap(info, x, y)).slice(0, 3);
  info.lakes = lakes.map(([x, y]) => flat(x, y, LAKE_RADIUS_M, LAKE_DEPTH_M));
  const pads: Flat[] = [];
  if (heli_base) pads.push(flat(heli_base[0], heli_base[1], HELIBASE_RADIUS_M, 0));
  if (staging) pads.push(flat(staging[0], staging[1], STAGING_RADIUS_M, 0));
  // Civil Defence stations (lib/waterPoints.ts stationSpot): building, water tower and forecourt down to the road.
  for (const s of stationPads) pads.push(flat(s.x, s.y, STATION_PAD_M, 0));
  info.flats = [...info.lakes, ...pads];
  return info;
}

export const mapSize = (t: TerrainInfo) => t.n * t.cell;
export const onMap = (t: TerrainInfo, x: number, y: number) => x >= 0 && y >= 0 && x < mapSize(t) && y < mapSize(t);

/** Catmull-Rom cubic through p0..p3, evaluated between p1 (t = 0) and p2 (t = 1). */
function cubic(p0: number, p1: number, p2: number, p3: number, t: number): number {
  return p1 + 0.5 * t * (p2 - p0 + t * (2 * p0 - 5 * p1 + 4 * p2 - p3 + t * (3 * (p1 - p2) + p3 - p0)));
}

const smoothstep = (a: number, b: number, v: number) => {
  const k = Math.min(Math.max((v - a) / (b - a), 0), 1);
  return k * k * (3 - 2 * k);
};

/** The DEM, smoothly interpolated between cell centres (clamped to the window edge outside it). */
function demAt(t: TerrainInfo, x: number, y: number): number {
  const fx = Math.min(Math.max(x / t.cell - 0.5, 0), t.n - 1.001);
  const fy = Math.min(Math.max(y / t.cell - 0.5, 0), t.n - 1.001);
  const c1 = Math.floor(fx);
  const r1 = Math.floor(fy);
  const clamp = (i: number) => Math.min(Math.max(i, 0), t.n - 1);
  const row = (r: number) => {
    const base = clamp(r) * t.n;
    return cubic(t.heights[base + clamp(c1 - 1)], t.heights[base + c1], t.heights[base + clamp(c1 + 1)], t.heights[base + clamp(c1 + 2)], fx - c1);
  };
  return cubic(row(r1 - 1), row(r1), row(r1 + 1), row(r1 + 2), fy - r1);
}

/** Procedural mountains around the window: broad massifs plus sharper ridges. */
function farElevation(t: TerrainInfo, x: number, y: number): number {
  const massif = fbm(x / 4200 + 11.3, y / 4200 - 7.9, 5) - 0.5;
  const ridge = 1 - Math.abs(2 * fbm(x / 1500 - 3.1, y / 1500 + 5.7, 4) - 1); // sharp crests
  return t.meanElev + FAR_RELIEF_M * massif + 160 * (ridge - 0.5);
}

/**
 * Elevation (m) at episode coordinates (x, y in metres), anywhere in the world. Inside the window:
 * smooth Catmull-Rom interpolation of the DEM (bilinear would show the 30 m grid as creases) plus a
 * little fractal micro-relief. Outside: blended into the procedural mountains. Then the levelled
 * places. The terrain mesh, trees and units all use this one function, so nothing floats or sinks.
 */
export function elevationAt(t: TerrainInfo, x: number, y: number): number {
  const size = mapSize(t);
  const dx = Math.max(0, -x, x - size);
  const dy = Math.max(0, -y, y - size);
  let h = demAt(t, x, y);
  if (dx > 0 || dy > 0) {
    const w = smoothstep(0, BLEND_M, Math.hypot(dx, dy));
    h += (farElevation(t, x, y) - h) * w;
  }
  h += (fbm(x / 70, y / 70, 3) - 0.5) * 2 * MICRO_RELIEF_M;
  for (const f of t.flats) {
    const r = Math.hypot(x - f.x, y - f.y);
    if (r >= f.outer) continue;
    let target = f.level;
    if (f.depth > 0 && r < f.inner) target = f.level - f.depth * (1 - (r / f.inner) ** 2);
    h += (target - h) * smoothstep(f.outer, f.inner, r);
  }
  return h;
}

/** Is (x, y) on a levelled place (reservoir, helibase apron, staging pad)? Nothing grows or stands there. */
export function inFlat(t: TerrainInfo, x: number, y: number, margin = 1.15): boolean {
  return t.flats.some((f) => Math.hypot(x - f.x, y - f.y) < f.inner * margin);
}

/** World Y of the ground at episode coordinates (x, y in metres). */
export function groundY(t: TerrainInfo, x: number, y: number): number {
  return (elevationAt(t, x, y) - t.minElev) * t.exaggeration;
}

/** World Y of a reservoir's water surface. */
export const lakeSurfaceY = (t: TerrainInfo, lake: Flat) => (lake.level - LAKE_FREEBOARD_M - t.minElev) * t.exaggeration;

/** Episode metres → world X/Z, and back. */
export const toWorldX = (t: TerrainInfo, x: number) => x - t.half;
export const toWorldZ = (t: TerrainInfo, y: number) => y - t.half;
export const fromWorld = (t: TerrainInfo, wx: number, wz: number) => ({ x: wx + t.half, y: wz + t.half });

/** Small deterministic PRNG (mulberry32) so tree positions are the same on every load. */
export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
