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
import { BARE, BUILT, CROP, coverAt, GRASS, SHRUB, TREE, WATER } from "./landscape";
import { fbm, hash2 } from "./noise";
import { IMAGERY, IMAGERY_GAIN, imageryWeight, sampleImagery } from "./imagery";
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
  fuel?: ArrayLike<number>; // fuel model index per cell (window only; index into fuelKeys)
  fuelKeys?: string[]; // e.g. FM1 … FM10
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
  return { x0: 0, y0: 0, n, cell, landcover: map.layers.landcover, canopy: map.layers.canopy, value: map.layers.value, heights, slopes, fuel: map.layers.fuel, fuelKeys: map.fuel_keys };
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

const ROCK_RGB = [176, 164, 148]; // pale limestone

// Lebanese ground details (viewer batch V2, visual only, 🔴 numbers chosen by eye against photos):
const TERRACE_RISE_M = 3; // farmland on a slope is terraced: one dry-stone wall every 3 m of height
const TERRACE_MIN_SLOPE = 0.08; // below this slope farmland is open fields
const PARCEL_M: [number, number] = [55, 32]; // open fields: parcels about 55 × 32 m, each its own crop
const FIELD_TONES: [number, number, number][] = [
  [196, 160, 112], // ploughed red-brown soil (terra rossa)
  [214, 190, 128], // wheat stubble
  [150, 146, 92], // olive / fruit orchard (grassy floor)
  [184, 150, 104], // fallow
];
const SAND_RGB = [214, 198, 160]; // beach and shore
const SHALLOW_RGB = [72, 150, 160]; // water near the shore
const DEEP_RGB = [30, 74, 120]; // open water
const SHORE_M = 18; // land within this distance of water is sand; water within 3× this is shallow

// Relief shading baked into the ground (D128): gullies darker, crests lighter, like ambient occlusion. The sun light
// already shades slopes by their direction; this adds what it misses, that a hollow sees less of the sky.
// Rise of the surroundings above the point, averaged over 4 directions at each radius, weighted (🔴 visual numbers).
const AO_RADII: [number, number][] = [
  [30, 0.45],
  [90, 0.35],
  [240, 0.2],
];
const AO_STRENGTH = 1.7;
const AO_RANGE: [number, number] = [0.62, 1.12];
// Scattered dark bushes on open ground (D128): one candidate every DOT_M metres, kept with this probability per cover.
const DOT_M = 6;
const DOT_SHARE: Record<number, number> = { [SHRUB]: 0.5, [GRASS]: 0.12, [CROP]: 0.04, [BARE]: 0.06 };

/** Relief light at (x, y): 1 on even ground, < 1 in a hollow, > 1 on a crest (see AO_RADII). Real metres (no exaggeration). */
export function reliefLight(info: TerrainInfo, x: number, y: number): number {
  const e = elevationAt(info, x, y);
  let k = 0;
  for (const [r, w] of AO_RADII) {
    const around = (elevationAt(info, x + r, y) + elevationAt(info, x - r, y) + elevationAt(info, x, y + r) + elevationAt(info, x, y - r)) / 4;
    k += (w * (around - e)) / r; // rise / run: positive in a hollow
  }
  return Math.min(AO_RANGE[1], Math.max(AO_RANGE[0], 1 - AO_STRENGTH * k));
}
export const TEXELS_PER_CELL = 8; // 3.75 m per texel, in the window and around it

/**
 * The ground texture of the square (ax0, ay0)–(ax0 + size, ay0 + size), `detail` texels per side, from a patch that
 * covers it (with ≥ 20 m to spare, or it is clamped at the patch edge like the window). A generator: it yields
 * every few rows so a caller can spread the work over frames; `runAll` does it in one go.
 *
 * Recipe (unchanged from the window's original): cover looked up at a noise-shifted point, so borders are irregular
 * instead of 30 m squares; large patches (±18 %) + fine grain (±8 %) of brightness; dappled forest floor; bare
 * limestone on steep slopes (Mount Lebanon is mostly karst). V2: terraces on sloping farmland, crop parcels on flat
 * farmland, karst cracks on bare rock, sand along the shore, shallow and deep water.
 */
export function* groundTexture(patch: Patch, ax0: number, ay0: number, size: number, detail: number, info?: TerrainInfo): Generator<void, THREE.DataTexture> {
  const { n, cell } = patch;
  const data = new Uint8Array(detail * detail * 4);
  // Relief light at every cell centre of the patch (13 height lookups each), sampled bilinearly per texel below.
  const light = new Float32Array(n * n).fill(1);
  if (info) {
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) light[r * n + c] = reliefLight(info, patch.x0 + (c + 0.5) * cell, patch.y0 + (r + 0.5) * cell);
      if (r % 16 === 15) yield;
    }
  }
  const lightAt = (x: number, y: number) => {
    const fx = Math.min(Math.max((x - patch.x0) / cell - 0.5, 0), n - 1.001);
    const fy = Math.min(Math.max((y - patch.y0) / cell - 0.5, 0), n - 1.001);
    const c = Math.floor(fx);
    const r = Math.floor(fy);
    const u = fx - c;
    const v = fy - r;
    const i = r * n + c;
    const top = light[i] + (light[i + 1] - light[i]) * u;
    const bottom = light[i + n] + (light[i + n + 1] - light[i + n]) * u;
    return top + (bottom - top) * v;
  };
  /** Patch height (m) at (x, y): bilinear between cell centres (the terraces follow it). */
  const heightAt = (x: number, y: number) => {
    const fx = Math.min(Math.max((x - patch.x0) / cell - 0.5, 0), n - 1.001);
    const fy = Math.min(Math.max((y - patch.y0) / cell - 0.5, 0), n - 1.001);
    const c = Math.floor(fx);
    const r = Math.floor(fy);
    const i = r * n + c;
    const top = patch.heights[i] + (patch.heights[i + 1] - patch.heights[i]) * (fx - c);
    const bottom = patch.heights[i + n] + (patch.heights[i + n + 1] - patch.heights[i + n]) * (fx - c);
    return top + (bottom - top) * (fy - r);
  };
  const coverAtPoint = (x: number, y: number) => {
    const c = Math.min(n - 1, Math.max(0, Math.floor((x - patch.x0) / cell)));
    const r = Math.min(n - 1, Math.max(0, Math.floor((y - patch.y0) / cell)));
    return patch.landcover[r * n + c];
  };
  /** Is there water within `d` metres of (x, y)? (4 looks, enough for a shore band.) */
  const waterNear = (x: number, y: number, d: number) =>
    coverAtPoint(x + d, y) === WATER || coverAtPoint(x - d, y) === WATER || coverAtPoint(x, y + d) === WATER || coverAtPoint(x, y - d) === WATER;
  const texel = size / detail;
  const picture = IMAGERY.current; // the satellite picture of this map, if it has one (V2b)
  const seen = [0, 0, 0];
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
      let base: readonly number[] = LANDCOVER_RGB[lc] ?? [150, 140, 120];
      const patches = 0.82 + 0.36 * fbm(x / 90, y / 90, 3);
      const grain = 0.92 + 0.16 * hash2(gx0 + tx, gy0 + ty);
      let shade = patches * grain;
      if (lc === TREE) shade *= 0.78 + 0.2 * fbm(x / 8, y / 8, 2);
      if (lc === CROP) {
        if (patch.slopes[cellIdx] >= TERRACE_MIN_SLOPE) {
          // Terraces: a flat bench, then a pale dry-stone wall with its shadow below it, every TERRACE_RISE_M of height.
          const band = (((heightAt(x, y) + (fbm(x / 60, y / 60, 2) - 0.5) * 0.8) / TERRACE_RISE_M) % 1 + 1) % 1;
          if (band < 0.1) {
            base = ROCK_RGB;
            shade *= 1.05;
          } else if (band < 0.22) shade *= 0.72;
          else shade *= 0.95 + 0.08 * Math.sin(band * 40); // rows along the bench
        } else {
          // Open fields: parcels of different crops, furrows across each.
          const px = Math.floor(x / PARCEL_M[0] + fbm(y / 200, x / 200, 2) * 0.6);
          const py = Math.floor(y / PARCEL_M[1]);
          base = FIELD_TONES[Math.floor(hash2(px * 3 + 1, py * 7 + 2) * FIELD_TONES.length)];
          const across = hash2(px - 9, py + 4) < 0.5 ? x : y;
          shade *= 0.92 + 0.08 * Math.sin(across * 2.1);
          const edgeX = (x / PARCEL_M[0]) % 1;
          const edgeY = (y / PARCEL_M[1]) % 1;
          if (edgeX < 0.03 || edgeY < 0.05) shade *= 0.8; // a dirt path or hedge between parcels
        }
      } else if (lc === BARE) {
        // Limestone karst: pale clints cut by dark grikes (cracks), lichen-grey patches.
        const crack = Math.abs(fbm(x / 7, y / 7, 3) - 0.5);
        base = ROCK_RGB;
        shade *= crack < 0.025 ? 0.55 : 0.95 + 0.1 * fbm(x / 25 + 7, y / 25, 2);
      } else if (lc === WATER) {
        base = waterNear(x, y, SHORE_M * 3) && !(coverAtPoint(x + SHORE_M * 3, y) === WATER && coverAtPoint(x - SHORE_M * 3, y) === WATER && coverAtPoint(x, y + SHORE_M * 3) === WATER && coverAtPoint(x, y - SHORE_M * 3) === WATER) ? SHALLOW_RGB : DEEP_RGB;
        shade = 0.94 + 0.06 * fbm(x / 30, y / 30, 2);
      }
      if (lc !== WATER && lc !== BUILT && waterNear(x, y, SHORE_M)) base = SAND_RGB; // beach / shore
      // A bush every few metres on open ground: a dark disc of 1–2.4 m with a soft edge.
      const share = DOT_SHARE[lc] ?? 0;
      if (share > 0) {
        const bx = Math.floor(x / DOT_M);
        const by = Math.floor(y / DOT_M);
        if (hash2(bx * 7 + 3, by * 13 + 1) < share) {
          const cx = (bx + 0.2 + 0.6 * hash2(bx + 91, by - 17)) * DOT_M;
          const cy = (by + 0.2 + 0.6 * hash2(bx - 33, by + 57)) * DOT_M;
          const rad = 1 + 1.4 * hash2(bx + 5, by + 5);
          const d = Math.hypot(x - cx, y - cy) / rad;
          if (d < 1) shade *= 0.45 + 0.35 * d * d;
        }
      }
      shade *= lightAt(x, y);
      const rock = lc === WATER ? 0 : Math.min(1, Math.max(0, (patch.slopes[cellIdx] - 0.45) / 0.5)) * (0.6 + 0.4 * fbm(x / 20, y / 20, 2));
      const i = 4 * (ty * detail + tx);
      // With a satellite picture (V2b): its colour IS the ground (real fields, forest edges, rock), with only the fine
      // grain on top, so no 30 m land-cover square shows. The procedural recipe above stays for maps without one
      // and fades in at the picture's edge.
      const w = picture ? imageryWeight(picture, x, y) : 0;
      if (w > 0) sampleImagery(picture!, x, y, seen);
      for (let k = 0; k < 3; k++) {
        const drawn = base[k] * shade * (1 - rock) + ROCK_RGB[k] * grain * rock;
        data[i + k] = Math.min(255, w > 0 ? seen[k] * IMAGERY_GAIN * grain * w + drawn * (1 - w) : drawn);
      }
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
