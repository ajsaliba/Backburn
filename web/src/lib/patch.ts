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
import type { MapFile } from "./data";
import { BARE, BUILT, CROP, coverAt, GRASS, SHRUB, TREE, WATER } from "./landscape";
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

// The land's colours seen from far (viewer batch V2c, visual only, 🔴 chosen by eye against summer photos of the
// Chouf): one palette for the whole ground, so the window, the chunks around it and the far land agree. sRGB 0–255.
export const GROUND_TONE: Record<number, [number, number, number]> = {
  [TREE]: [112, 100, 68], // forest floor: pine litter
  [SHRUB]: [150, 140, 108], // maquis: stony ground between the bushes
  [GRASS]: [180, 166, 126], // dry summer grass (straw)
  [CROP]: [146, 112, 84], // terra rossa, the red soil of the terraces
  [BUILT]: [172, 162, 146], // village ground: gravel, concrete dust
  [BARE]: [180, 173, 158], // limestone
  [WATER]: [30, 74, 120],
};
const OTHER_TONE: [number, number, number] = [150, 140, 120];
const ROCK_RGB = GROUND_TONE[BARE];

// How much of each ground material a cover is made of (lib/groundMaterial.ts): [grass, litter, soil, rock]; what is
// left to 1 is stony ground. 🔴 visual.
const COVER_MATERIAL: Record<number, [number, number, number, number]> = {
  [TREE]: [0, 1, 0, 0],
  [SHRUB]: [0.2, 0, 0, 0],
  [GRASS]: [0.9, 0, 0, 0],
  [CROP]: [0.1, 0, 0.9, 0],
  [BUILT]: [0, 0, 0.15, 0.15],
  [BARE]: [0, 0, 0, 1],
  [WATER]: [0, 0, 0, 0],
};
const NO_MATERIAL: [number, number, number, number] = [0, 0, 0, 0];

// Lebanese ground details (viewer batch V2, visual only, 🔴 numbers chosen by eye against photos):
const TERRACE_RISE_M = 3; // farmland on a slope is terraced: one dry-stone wall every 3 m of height
const TERRACE_MIN_SLOPE = 0.08; // below this slope farmland is open fields
const PARCEL_M: [number, number] = [55, 32]; // open fields: parcels about 55 × 32 m, each its own crop
const FIELD_TONES: [number, number, number][] = [
  [146, 106, 78], // ploughed red-brown soil (terra rossa)
  [200, 178, 122], // wheat stubble
  [140, 132, 84], // olive / fruit orchard (grassy floor)
  [168, 128, 92], // fallow
];
const FIELD_GRASS = [0.05, 0.85, 0.6, 0.3];
const FIELD_CONTRAST = 0.45; // how far a parcel's tone departs from the farmland tone (1 = the full FIELD_TONES) 🔴 visual // how grassy each field tone is (the rest is soil)
const SAND_RGB = [214, 198, 160]; // beach and shore
const SHALLOW_RGB = [72, 150, 160]; // water near the shore
const DEEP_RGB = [30, 74, 120]; // open water
const SHORE_M = 18; // land within this distance of water is sand; water within 3× this is shallow
// Soft, irregular borders between covers (V2c): the cover is looked up at a point shifted by two noises (a broad one
// and a fine one), and blended between the four nearest cell centres, then sharpened. So a border is a wavy line a
// few metres wide, never the side of a 30 m square. 🔴 visual.
const BORDER_WARP_M: [number, number, number, number] = [70, 38, 13, 9]; // [wavelength, shift] broad, then fine
const BORDER_SHARPEN = 3; // weights are raised to this power: higher = narrower blend
// Limestone outcrops on sloping open ground (the karst shows through): noise patches, more of them on steeper ground.
const SCRUB_RGB = [136, 134, 98]; // low thorny scrub among the dry grass
const STONY_SHARE = 0.75; // at most this much of a grass texel turns to stony ground
const OUTCROP_M = 38;
const OUTCROP_SLOPE: [number, number] = [0.1, 0.42];
const STEEP_ROCK: [number, number] = [0.45, 0.95]; // slope where the ground turns to bare rock (start, full)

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
 * The ground of the square (ax0, ay0)–(ax0 + size, ay0 + size), `detail` texels per side, from a patch that covers it
 * (with ≥ 50 m to spare, or it is clamped at the patch edge like the window). A generator: it yields every few rows
 * so a caller can spread the work over frames; `runAll` does it in one go.
 *
 * It returns the macro colour map; its `userData.control` is the control map of the same size (which ground material
 * is where). Both are read by the shader in lib/groundMaterial.ts, which adds the materials' grain.
 *
 * Recipe (V2c): soft irregular cover borders (BORDER_*); per cover a tone from GROUND_TONE and a material mix;
 * terraces on sloping farmland, crop parcels on flat farmland; limestone outcrops on sloping open ground and bare
 * rock on steep slopes (Mount Lebanon is mostly karst); sand along the shore, shallow and deep water; large patches
 * of brightness and warmth; relief light. No per-texel random grain: the grain is the material textures'.
 */
export function* groundTexture(patch: Patch, ax0: number, ay0: number, size: number, detail: number, info?: TerrainInfo): Generator<void, THREE.DataTexture> {
  const { n, cell } = patch;
  const data = new Uint8Array(detail * detail * 4);
  const control = new Uint8Array(detail * detail * 4);
  // Relief light at every cell centre of the patch (13 height lookups each), sampled bilinearly per texel below.
  const light = new Float32Array(n * n).fill(1);
  if (info) {
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) light[r * n + c] = reliefLight(info, patch.x0 + (c + 0.5) * cell, patch.y0 + (r + 0.5) * cell);
      if (r % 16 === 15) yield;
    }
  }
  // The four cell centres around a point and their bilinear weights (clamped at the patch edge).
  const corner = { i: 0, u: 0, v: 0 };
  const around = (x: number, y: number) => {
    const fx = Math.min(Math.max((x - patch.x0) / cell - 0.5, 0), n - 1.001);
    const fy = Math.min(Math.max((y - patch.y0) / cell - 0.5, 0), n - 1.001);
    const c = Math.floor(fx);
    const r = Math.floor(fy);
    corner.i = r * n + c;
    corner.u = fx - c;
    corner.v = fy - r;
  };
  /** A per-cell layer at (x, y), bilinear between cell centres. */
  const smooth = (layer: ArrayLike<number>, x: number, y: number) => {
    around(x, y);
    const { i, u, v } = corner;
    const top = layer[i] + (layer[i + 1] - layer[i]) * u;
    const bottom = layer[i + n] + (layer[i + n + 1] - layer[i + n]) * u;
    return top + (bottom - top) * v;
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
  const codes = [0, 0, 0, 0];
  const weights = [0, 0, 0, 0];
  const tone = [0, 0, 0];
  const mat = [0, 0, 0, 0];
  const [warpA, shiftA, warpB, shiftB] = BORDER_WARP_M;
  for (let ty = 0; ty < detail; ty++) {
    for (let tx = 0; tx < detail; tx++) {
      const x = ax0 + (tx + 0.5) * texel;
      const y = ay0 + (ty + 0.5) * texel;
      // ---- which covers are here, and how much of each (soft, warped borders)
      const jx = x + (fbm(x / warpA, y / warpA, 3) - 0.5) * 2 * shiftA + (fbm(x / warpB + 9, y / warpB, 2) - 0.5) * 2 * shiftB;
      const jy = y + (fbm(x / warpA + 50, y / warpA + 50, 3) - 0.5) * 2 * shiftA + (fbm(x / warpB, y / warpB + 9, 2) - 0.5) * 2 * shiftB;
      around(jx, jy);
      const { i: ci, u, v } = corner;
      let kinds = 0;
      const add = (code: number, w: number) => {
        for (let k = 0; k < kinds; k++) {
          if (codes[k] === code) {
            weights[k] += w;
            return;
          }
        }
        codes[kinds] = code;
        weights[kinds++] = w;
      };
      add(patch.landcover[ci], (1 - u) * (1 - v));
      add(patch.landcover[ci + 1], u * (1 - v));
      add(patch.landcover[ci + n], (1 - u) * v);
      add(patch.landcover[ci + n + 1], u * v);
      let total = 0;
      for (let k = 0; k < kinds; k++) total += weights[k] = weights[k] ** BORDER_SHARPEN;
      const slope = smooth(patch.slopes, x, y);
      const patches = 0.86 + 0.28 * fbm(x / 90, y / 90, 3); // brightness over ~100 m
      const warm = (fbm(x / 520 + 3, y / 520 - 8, 3) - 0.5) * 0.16; // warmth over ~500 m (macro variation)
      // Open ground is not one material: stretches of it are stony (thin soil over the limestone), over ~170 m.
      const stony = Math.min(1, Math.max(0, (fbm(x / 170 + 31, y / 170 - 6, 3) - 0.44) / 0.18)) * STONY_SHARE;
      tone[0] = tone[1] = tone[2] = 0;
      mat[0] = mat[1] = mat[2] = mat[3] = 0;
      let land = 0; // share that is not water
      for (let k = 0; k < kinds; k++) {
        const lc = codes[k];
        const w = weights[k] / total;
        let base: readonly number[] = GROUND_TONE[lc] ?? OTHER_TONE;
        let m: readonly number[] = COVER_MATERIAL[lc] ?? NO_MATERIAL;
        let shade = patches;
        let wall = 0; // dry-stone wall (rock) share of this texel
        let grassy = -1; // fields: the grass share instead of the cover's
        let thin = 0; // share of the cover's grass replaced by stony ground
        if (lc === TREE) shade *= 0.9 + 0.14 * fbm(x / 11, y / 11, 2); // dappled forest floor
        else if (lc === GRASS) {
          thin = stony;
          // Low thorny scrub among the straw: grey-olive patches over ~60 m.
          const scrub = Math.min(1, Math.max(0, (fbm(x / 60 - 17, y / 60 + 23, 3) - 0.5) / 0.2)) * 0.45;
          base = [base[0] + (SCRUB_RGB[0] - base[0]) * scrub, base[1] + (SCRUB_RGB[1] - base[1]) * scrub, base[2] + (SCRUB_RGB[2] - base[2]) * scrub];
        }
        else if (lc === CROP) {
          if (slope >= TERRACE_MIN_SLOPE) {
            // Terraces: a flat bench, then a pale dry-stone wall with its shadow below it, every TERRACE_RISE_M of height.
            const band = (((smooth(patch.heights, x, y) + (fbm(x / 60, y / 60, 2) - 0.5) * 0.8) / TERRACE_RISE_M) % 1 + 1) % 1;
            if (band < 0.14) {
              wall = 1;
              shade *= 1.04;
            } else if (band < 0.26) shade *= 0.74;
            else {
              shade *= 0.95 + 0.07 * Math.sin(band * 40); // rows along the bench
              grassy = 0.15 + 0.5 * fbm(x / 26 + 4, y / 26, 2); // weeds on the bench
            }
          } else {
            // Open fields: parcels of different crops, furrows across each.
            const px = Math.floor(x / PARCEL_M[0] + fbm(y / 200, x / 200, 2) * 0.6);
            const py = Math.floor(y / PARCEL_M[1]);
            const kind = Math.floor(hash2(px * 3 + 1, py * 7 + 2) * FIELD_TONES.length);
            // V4 (D195): parcels only a little apart from the farmland tone (they read as a checkerboard at full strength).
            const ft = FIELD_TONES[kind];
            const own = GROUND_TONE[CROP] ?? OTHER_TONE;
            base = [own[0] + (ft[0] - own[0]) * FIELD_CONTRAST, own[1] + (ft[1] - own[1]) * FIELD_CONTRAST, own[2] + (ft[2] - own[2]) * FIELD_CONTRAST];
            grassy = FIELD_GRASS[kind];
            const across = hash2(px - 9, py + 4) < 0.5 ? x : y;
            shade *= 0.94 + 0.06 * Math.sin(across * 2.1);
            const edgeX = (x / PARCEL_M[0]) % 1;
            const edgeY = (y / PARCEL_M[1]) % 1;
            if (edgeX < 0.03 || edgeY < 0.05) shade *= 0.82; // a dirt path or hedge between parcels
          }
        } else if (lc === BARE) {
          // Limestone karst: pale clints cut by dark grikes (cracks), lichen-grey patches.
          const crack = Math.abs(fbm(x / 7, y / 7, 3) - 0.5);
          shade *= crack < 0.025 ? 0.62 : 0.95 + 0.1 * fbm(x / 25 + 7, y / 25, 2);
        } else if (lc === WATER) {
          // Shallow near the shore: where this point is only partly water (the soft border), not by whole cells.
          base = w < 0.93 ? SHALLOW_RGB : DEEP_RGB;
          shade = 0.94 + 0.06 * fbm(x / 30, y / 30, 2);
        }
        if (lc !== WATER) land += w;
        if (lc !== WATER && lc !== BUILT && waterNear(x, y, SHORE_M)) base = SAND_RGB; // beach / shore
        // Limestone showing through open ground: outcrops on slopes, bare rock where it is steep.
        let rock = wall;
        if (lc !== WATER && lc !== BARE && !wall) {
          const steep = Math.min(1, Math.max(0, (slope - STEEP_ROCK[0]) / (STEEP_ROCK[1] - STEEP_ROCK[0])));
          const prone = Math.min(1, Math.max(0, (slope - OUTCROP_SLOPE[0]) / (OUTCROP_SLOPE[1] - OUTCROP_SLOPE[0]))) * (lc === CROP || lc === BUILT ? 0.25 : lc === TREE ? 0.5 : 1);
          const o = fbm(x / OUTCROP_M + 13, y / OUTCROP_M - 4, 4);
          const outcrop = Math.min(1, Math.max(0, (o - (0.72 - 0.2 * prone)) / 0.07));
          rock = Math.max(steep * (0.6 + 0.4 * fbm(x / 20, y / 20, 2)), outcrop * prone);
        }
        for (let c = 0; c < 3; c++) tone[c] += w * ((base[c] + (GROUND_TONE[SHRUB][c] - base[c]) * thin) * shade * (1 - rock) + ROCK_RGB[c] * patches * rock);
        const grass = (grassy >= 0 ? grassy : m[0]) * (1 - thin);
        const soil = grassy >= 0 ? 1 - grassy : m[2];
        mat[0] += w * grass * (1 - rock);
        mat[1] += w * m[1] * (1 - rock);
        mat[2] += w * soil * (1 - rock);
        mat[3] += w * (m[3] * (1 - rock) + (lc === WATER ? 0 : rock));
      }
      const lit = smooth(light, x, y);
      const i = 4 * (ty * detail + tx);
      data[i] = Math.min(255, tone[0] * lit * (1 + warm));
      data[i + 1] = Math.min(255, tone[1] * lit);
      data[i + 2] = Math.min(255, tone[2] * lit * (1 - warm));
      data[i + 3] = land > 0.5 ? 255 : 0; // 0 = water: no ground detail
      for (let c = 0; c < 4; c++) control[i + c] = Math.round(255 * Math.min(1, mat[c]));
    }
    if (ty % 16 === 15) yield;
  }
  const finish = (pixels: Uint8Array, srgb: boolean) => {
    const tex = new THREE.DataTexture(pixels, detail, detail, THREE.RGBAFormat);
    if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
    tex.magFilter = THREE.LinearFilter;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.generateMipmaps = true;
    tex.anisotropy = 8;
    tex.needsUpdate = true;
    return tex;
  };
  const tex = finish(data, true);
  tex.userData.control = finish(control, false);
  return tex;
}

/** Run a generator to its end and return its result (for work that may happen in one go). */
export function runAll<T>(gen: Generator<void, T>): T {
  for (;;) {
    const step = gen.next();
    if (step.done) return step.value;
  }
}
