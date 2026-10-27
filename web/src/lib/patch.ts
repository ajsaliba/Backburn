// A "patch": a square of 30 m cells anywhere in the world, with the layers the drawing needs
// (land cover, canopy, value, elevation, slope). Visual only — the physics never sees any of it.
//
// The episode window is one patch, read from the map file (windowPatch). Every terrain chunk around it is
// another patch, filled from the procedural landscape (worldPatch, lib/landscape.ts). Because the ground
// texture (groundTexture below) and the vegetation (Vegetation.tsx `layout`) are computed from a patch, the
// land outside the window is drawn with exactly the same recipe as the window itself — same texel size,
// same irregular cover borders, same individual trees, shrubs and houses.

import * as THREE from "three";
import { VALUE_WEIGHTS_V1 } from "../contract";
import { LANDCOVER_RGB } from "./colors";
import type { MapFile } from "./data";
import { BUILT, CROP, coverAt, GRASS, SHRUB, TREE } from "./landscape";
import { fbm, hash2 } from "./noise";
import { elevationAt, type TerrainInfo } from "./terrain";

export interface Patch {
  x0: number; // episode metres of the patch's top-left corner
  y0: number;
  n: number; // cells per side
  cell: number; // metres per cell (30)
  landcover: ArrayLike<number>; // ESA WorldCover code per cell, row-major
  canopy: ArrayLike<number>; // 0–1
  value: ArrayLike<number>; // value weight (cedar reserves = 50)
  heights: ArrayLike<number>; // elevation (m) at the cell centre
  slopes: Float32Array; // rise / run at the cell centre
}

/** The episode window as a patch: the real map layers (slopes by central differences, clamped at the edge). */
export function windowPatch(map: MapFile, info: TerrainInfo): Patch {
  const { n, cell, heights } = info;
  const slopes = new Float32Array(n * n);
  const h = (r: number, c: number) => heights[Math.min(Math.max(r, 0), n - 1) * n + Math.min(Math.max(c, 0), n - 1)];
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const gx = (h(r, c + 1) - h(r, c - 1)) / (2 * cell);
      const gy = (h(r + 1, c) - h(r - 1, c)) / (2 * cell);
      slopes[r * n + c] = Math.hypot(gx, gy);
    }
  }
  return { x0: 0, y0: 0, n, cell, landcover: map.layers.landcover, canopy: map.layers.canopy, value: map.layers.value, heights, slopes };
}

const COVER_VALUE: Record<number, number> = {
  [BUILT]: VALUE_WEIGHTS_V1.village,
  [CROP]: VALUE_WEIGHTS_V1.farm,
  [TREE]: VALUE_WEIGHTS_V1.forest,
  [SHRUB]: VALUE_WEIGHTS_V1.shrub,
  [GRASS]: VALUE_WEIGHTS_V1.grass,
};

/**
 * A patch of the world around the window, n × n cells from (x0, y0): elevation from the same `elevationAt` the
 * terrain uses, cover from `coverAt`, forest canopy 0.45–0.9 from broad noise (🔴 visual assumption: the map files
 * carry canopy only inside the window).
 */
export function worldPatch(map: MapFile, info: TerrainInfo, x0: number, y0: number, n: number): Patch {
  const { cell } = info;
  const landcover = new Uint8Array(n * n);
  const canopy = new Float32Array(n * n);
  const value = new Float32Array(n * n);
  const heights = new Float32Array(n * n);
  const slopes = new Float32Array(n * n);
  const d = cell / 2;
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const i = r * n + c;
      const x = x0 + (c + 0.5) * cell;
      const y = y0 + (r + 0.5) * cell;
      const e = elevationAt(info, x, y);
      const slope = Math.hypot(elevationAt(info, x + d, y) - elevationAt(info, x - d, y), elevationAt(info, x, y + d) - elevationAt(info, x, y - d)) / cell;
      const code = coverAt(map, info, x, y, e, slope);
      heights[i] = e;
      slopes[i] = slope;
      landcover[i] = code;
      canopy[i] = code === TREE ? 0.45 + 0.45 * fbm(x / 300 - 5.3, y / 300 + 8.1, 3) : code === SHRUB ? 0.4 : 0;
      value[i] = COVER_VALUE[code] ?? 0;
    }
  }
  return { x0, y0, n, cell, landcover, canopy, value, heights, slopes };
}

const ROCK_RGB = [138, 128, 116];
export const TEXELS_PER_CELL = 8; // 3.75 m per texel, in the window and around it

/**
 * The ground texture of the square (ax0, ay0)–(ax0 + size, ay0 + size), `detail` texels per side, from a patch that
 * covers it (with ≥ 20 m to spare, or it is clamped at the patch edge like the window). A generator: it yields
 * every few rows so a caller can spread the work over frames; `runAll` does it in one go.
 *
 * Recipe (unchanged from the window's original): cover looked up at a noise-shifted point, so borders are irregular
 * instead of 30 m squares; large patches (±18 %) + fine grain (±8 %) of brightness; dappled forest floor; bare
 * limestone on steep slopes (Mount Lebanon is mostly karst).
 */
export function* groundTexture(patch: Patch, ax0: number, ay0: number, size: number, detail: number): Generator<void, THREE.DataTexture> {
  const { n, cell } = patch;
  const data = new Uint8Array(detail * detail * 4);
  const texel = size / detail;
  const gx0 = Math.round(ax0 / texel); // global texel index, so the grain never repeats between chunks
  const gy0 = Math.round(ay0 / texel);
  for (let ty = 0; ty < detail; ty++) {
    for (let tx = 0; tx < detail; tx++) {
      const x = ax0 + (tx + 0.5) * texel;
      const y = ay0 + (ty + 0.5) * texel;
      const jx = x + (fbm(x / 45, y / 45, 2) - 0.5) * 40;
      const jy = y + (fbm(x / 45 + 50, y / 45 + 50, 2) - 0.5) * 40;
      const c = Math.min(n - 1, Math.max(0, Math.floor((jx - patch.x0) / cell)));
      const r = Math.min(n - 1, Math.max(0, Math.floor((jy - patch.y0) / cell)));
      const cellIdx = r * n + c;
      const lc = patch.landcover[cellIdx];
      const base = LANDCOVER_RGB[lc] ?? [150, 140, 120];
      const patches = 0.82 + 0.36 * fbm(x / 90, y / 90, 3);
      const grain = 0.92 + 0.16 * hash2(gx0 + tx, gy0 + ty);
      let shade = patches * grain;
      if (lc === TREE) shade *= 0.78 + 0.2 * fbm(x / 8, y / 8, 2);
      const rock = Math.min(1, Math.max(0, (patch.slopes[cellIdx] - 0.45) / 0.5)) * (0.6 + 0.4 * fbm(x / 20, y / 20, 2));
      const i = 4 * (ty * detail + tx);
      for (let k = 0; k < 3; k++) data[i + k] = Math.min(255, base[k] * shade * (1 - rock) + ROCK_RGB[k] * grain * rock);
      data[i + 3] = 255;
    }
    if (ty % 16 === 15) yield;
  }
  const tex = new THREE.DataTexture(data, detail, detail, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

/** Run a generator to its end and return its result (for work that may happen in one go). */
export function runAll<T>(gen: Generator<void, T>): T {
  for (;;) {
    const step = gen.next();
    if (step.done) return step.value;
  }
}
