// Terrain helpers shared by the scene components.
// World frame: 1 unit = 1 m. X = east, Z = south (= episode "y"), Y = up. The map is centred on 0.

import type { MapFile } from "./data";

export interface TerrainInfo {
  n: number; // cells per side (128)
  cell: number; // metres per cell (30)
  half: number; // half the map width in metres
  minElev: number;
  exaggeration: number;
  heights: Float32Array; // elevation (m) per cell, row-major
}

export function makeTerrainInfo(map: MapFile, exaggeration: number): TerrainInfo {
  const n = map.size[0];
  const heights = Float32Array.from(map.layers.elevation);
  let minElev = Infinity;
  for (const h of heights) minElev = Math.min(minElev, h);
  return { n, cell: map.cell_m, half: (n * map.cell_m) / 2, minElev, exaggeration, heights };
}

/** World Y of the ground at episode coordinates (x, y in metres), bilinear between cell centres. */
export function groundY(t: TerrainInfo, x: number, y: number): number {
  const fx = Math.min(Math.max(x / t.cell - 0.5, 0), t.n - 1.001);
  const fy = Math.min(Math.max(y / t.cell - 0.5, 0), t.n - 1.001);
  const c0 = Math.floor(fx);
  const r0 = Math.floor(fy);
  const dx = fx - c0;
  const dy = fy - r0;
  const h = (r: number, c: number) => t.heights[r * t.n + c];
  const top = h(r0, c0) * (1 - dx) + h(r0, c0 + 1) * dx;
  const bottom = h(r0 + 1, c0) * (1 - dx) + h(r0 + 1, c0 + 1) * dx;
  return ((top * (1 - dy) + bottom * dy) - t.minElev) * t.exaggeration;
}

/** Episode metres → world X/Z. */
export const toWorldX = (t: TerrainInfo, x: number) => x - t.half;
export const toWorldZ = (t: TerrainInfo, y: number) => y - t.half;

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
