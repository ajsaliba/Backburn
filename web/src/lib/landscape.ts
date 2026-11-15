// Land cover anywhere in the world (visual only). Inside the episode window it is the real ESA
// WorldCover map. Outside it is procedural — forest, maquis, grass, farmland, villages and bare karst
// chosen by noise, elevation and slope, the mix of a Mount Lebanon landscape. Near the window edge
// the real map's cover is dithered into the procedural one, so the boundary does not show.

import type { MapFile } from "./data";
import { fbm, hash2 } from "./noise";
import { mapSize, type TerrainInfo } from "./terrain";

const EDGE_BLEND_M = 900;
export const TREE = 10;
export const SHRUB = 20;
export const GRASS = 30;
export const CROP = 40;
export const BUILT = 50;
export const BARE = 60;
export const WATER = 80;

/** Real land cover of the window cell under (x, y), with (x, y) clamped onto the window. */
function windowCover(map: MapFile, t: TerrainInfo, x: number, y: number): number {
  const c = Math.min(t.n - 1, Math.max(0, Math.floor(x / t.cell)));
  const r = Math.min(t.n - 1, Math.max(0, Math.floor(y / t.cell)));
  return map.layers.landcover[r * t.n + c];
}

/** Procedural cover from noise patches, elevation (m) and slope (rise/run). */
function proceduralCover(x: number, y: number, elev: number, slope: number): number {
  if (slope > 0.75 || elev > 2100) return BARE; // cliffs, high karst
  const veg = fbm(x / 900 + 3.7, y / 900 - 2.1, 4);
  const town = fbm(x / 1600 + 41.0, y / 1600 + 17.0, 3);
  if (town > 0.66 && slope < 0.22 && elev < 1500) return BUILT;
  if (veg > 0.56) return TREE;
  if (veg > 0.47) return SHRUB;
  if (slope < 0.18 && fbm(x / 650 - 9.0, y / 650 + 4.0, 3) > 0.55) return CROP; // terraces
  return slope > 0.5 ? BARE : GRASS;
}

/** WorldCover code at episode coordinates (x, y), anywhere. */
export function coverAt(map: MapFile, t: TerrainInfo, x: number, y: number, elev: number, slope: number): number {
  const size = mapSize(t);
  const d = Math.hypot(Math.max(0, -x, x - size), Math.max(0, -y, y - size));
  if (d === 0) return windowCover(map, t, x, y);
  if (d < EDGE_BLEND_M && hash2(Math.floor(x / 23), Math.floor(y / 23)) > d / EDGE_BLEND_M) return windowCover(map, t, x, y);
  return proceduralCover(x, y, elev, slope);
}
