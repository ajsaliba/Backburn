// Baked noise for the fire shaders (V6, lossless performance): the flames used to compute four octaves of hash noise
// per pixel per frame. The same kind of field is computed once, here, into a small tileable texture (4 independent
// fractal noises in R, G, B, A), and the shaders scroll through it: one texture read instead of ~16 hash evaluations.
// Seeded and deterministic, like every random number in the project.

import * as THREE from "three";
import { mulberry32 } from "./terrain";

const SIZE = 128; // texels per side; tiles seamlessly
let baked: THREE.DataTexture | null = null;

/** Tileable value noise: lattice of `period` cells over the texture, smooth (quintic) interpolation, wrapped. */
function layer(rand: () => number, period: number): Float32Array {
  const lattice = Float32Array.from({ length: period * period }, () => rand());
  const out = new Float32Array(SIZE * SIZE);
  const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
  for (let y = 0; y < SIZE; y++) {
    for (let x = 0; x < SIZE; x++) {
      const gx = (x / SIZE) * period;
      const gy = (y / SIZE) * period;
      const x0 = Math.floor(gx);
      const y0 = Math.floor(gy);
      const fx = fade(gx - x0);
      const fy = fade(gy - y0);
      const at = (i: number, j: number) => lattice[((j + period) % period) * period + ((i + period) % period)];
      const a = at(x0, y0) + (at(x0 + 1, y0) - at(x0, y0)) * fx;
      const b = at(x0, y0 + 1) + (at(x0 + 1, y0 + 1) - at(x0, y0 + 1)) * fx;
      out[y * SIZE + x] = a + (b - a) * fy;
    }
  }
  return out;
}

/** The shared fire noise texture (built on first use). */
export function fireNoiseTexture(): THREE.DataTexture {
  if (baked) return baked;
  const data = new Uint8Array(SIZE * SIZE * 4);
  for (let ch = 0; ch < 4; ch++) {
    const rand = mulberry32(1234 + ch * 97);
    const sum = new Float32Array(SIZE * SIZE);
    let amp = 0.5;
    let total = 0;
    for (const period of [4, 8, 16, 32]) {
      const l = layer(rand, period);
      for (let i = 0; i < sum.length; i++) sum[i] += amp * l[i];
      total += amp;
      amp *= 0.5;
    }
    for (let i = 0; i < sum.length; i++) data[4 * i + ch] = Math.round((sum[i] / total) * 255);
  }
  const tex = new THREE.DataTexture(data, SIZE, SIZE, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  baked = tex;
  return tex;
}
