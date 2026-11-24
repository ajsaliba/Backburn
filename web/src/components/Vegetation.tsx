// Instanced trees, shrubs and village houses (PROJECT.md §9 P0).
//
// The physics stores one average per 30 m cell; here we draw individual objects so it looks like a
// landscape. Tree count per cell comes from the canopy fraction, positions from a seeded PRNG, so
// every load looks identical. One InstancedMesh per object type keeps it to ~10 draw calls.
// Budget (Phase 7, measured): ≤ 300 triangles per tree (80-triangle crowns), at most `maxTrees` trees from the
// quality preset (lib/quality.ts) — thinned evenly over the map — and trees cast shadows only on High.
//
// Species (visual only): Lebanese cedar where the map marks a cedar reserve (value weight 50) or above
// CEDAR_ABOVE_M, otherwise a mix of umbrella pine and evergreen oak — the typical Chouf slopes.
// Houses (D127): limestone/plaster walls with a facade texture (stone courses, door, shuttered windows, the arched
// triple window of the Lebanese village house); most have flat concrete roofs with a parapet, black rooftop water
// tanks and solar water heaters (as on almost every roof in Lebanon), some the traditional red-tile hip roof; concrete
// balconies on the upper floors. Their windows light up at night.
//
// When a cell's state changes: BURNING → crowns turn dark red (flames come from Fire.tsx),
// BURNED → crowns and shrubs vanish, trunks stay as charred snags, houses go black,
// PUT OUT by water (a BURNED cell with an `extinguish` event) → crowns stay, dark and wet, trunks dark, no snag,
// FIREBREAK → trees and shrubs are cut (hidden). Only changed cells are updated while playing.
//
// Two levels of detail (V2, D180): near the camera (lib/quality.ts `modelTreesM`) pines, oaks and bushes are drawn
// with low-poly models (Polyfork, CC BY 4.0, lib/treeModels.ts) and a burned tree is a charred dead tree with its
// branches; farther away the simple shapes below. The switch is per 30 m cell, re-done when the camera has moved
// NEAR_STEP_M: the cells that come near hide their simple trees and the model meshes are refilled with the near cells
// only (compact, so far trees cost nothing in the model meshes). Cedars keep their tiered shape at every distance
// (no cedar model in the library).
// Species by fuel model (V2): pine share per fuel model (PINE_SHARE), the rest evergreen oak; maquis bushes per cell
// by fuel model too. Village houses per built-up cell from the built-up share of the 3 × 3 cells around it, so the
// core of a village is denser than its edge.

import { useFrame } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { mergeGeometries, mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL_STATES, VALUE_WEIGHTS_V1 } from "../contract";
import type { MapFile } from "../lib/data";
import { valueNoise } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { windowPatch, type Patch } from "../lib/patch";
import { roadNet, type RoadNet } from "../lib/roads";
import { reservedAt, STATION_CLEAR_M, stationSpot, drawnWaterSites, type WaterSite } from "../lib/waterPoints";
import { elevationAt, groundY, inFlat, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { loadTreeModels, type TreeModels } from "../lib/treeModels";
import { sunHeight } from "./Environment";
import { SCENE_VEGETATION } from "../lib/probe";
import { setCrowns } from "../lib/crowns";
import { markShadowsDirty } from "../lib/shadowCache";
import { applyTreeLod, ChunkedInstances, type InstanceSink } from "../lib/treeChunks";

/** Cedar / reserve land value in map files recorded since Phase 5 (configs/tiles.yaml value_weights.cedar, D216). */
const CEDAR_VALUE_P5 = 15;

// True size (REALISM_BRIEF Part C, 2026-10-16: trees and houses are never inflated). Was 1.7.
// Real references: umbrella pine 10–20 m tall, crown 6–12 m · evergreen oak 3–8 m · maquis 1–3 m · houses 10–15 m.
const SIZE = 1.0;
// Trees per cell at canopy 1 = canopy cover × 900 m² / mean crown area (≈ 38 m² at true size). At the old 1.7× each
// crown covered 2.9× more ground, so 8 trees per cell gave the same cover that 24 true-size trees give now.
// V2 2026-11-15 (Charbel): forests +25 % 🔴 (24 → 30): the forest read thin against the summer photos at mid distance.
const TREES_PER_FULL_CELL = 30;
const CEDAR_ABOVE_M = 1500; // cedars grow ~1400–1900 m in the Chouf
// Nothing stands on a road (D93): distance from the road edge to a tree trunk / a house's centre point.
// A house's centre needs half its 8–13 m depth (≤ 6.5 m); it then fronts the street like a village house.
const TREE_CLEARANCE_M = 1.5;
const FACE_STREET_M = 25; // a house within this distance of a road is turned parallel to it
const TREE = 10;
const SHRUB = 20;
const BUILT = 50;

// Species (V2c): cedar of Lebanon (cedar reserves and above CEDAR_ABOVE_M), "pine" = stone / umbrella pine (flat crown
// on a tall bare trunk), "aleppo" = Aleppo pine (irregular rounded crown, the common pine of the Chouf slopes), oak =
// evergreen kermes oak. Olive trees in gardens are drawn as small silver-green oaks.
type Species = "cedar" | "pine" | "aleppo" | "oak";
const STONE_PINE_SHARE = 0.3; // of the pines of a cell; the rest are Aleppo pines 🔴 visual
const TREE_TILT_RAD = (5 * Math.PI) / 180; // a tree leans at most 5° 🔴
const TREE_SUNK_M = 0.35; // the trunk's base is this far under the ground, so no gap shows on a slope 🔴
const SHADE_OPACITY = 0.5; // the soft dark disc under each tree (contact shadow) 🔴
// Houses (V2c, 🔴 visual shares and sizes; typical of Mount Lebanon villages): [name, floors, width m, depth m, roof,
// share]. The footprint's bounding circle always stays inside the house's own 30 m cell, so houses of different cells
// can never touch; houses of one cell are tested against each other (HOUSE_GAP_M).
const HOUSE_KINDS = [
  { floors: 1, w: [8, 11], d: [7, 9], tiled: 0.85, stubs: 0, stone: true, share: 0.15 }, // old farmhouse, red tiles
  { floors: 2, w: [9, 12], d: [8, 10], tiled: 0.7, stubs: 0, stone: true, share: 0.2 }, // stone house, red tiles
  { floors: 2, w: [9, 13], d: [8, 11], tiled: 0.1, stubs: 0.25, stone: false, share: 0.3 }, // concrete, flat roof
  { floors: 3, w: [10, 13], d: [9, 11], tiled: 0, stubs: 0.45, stone: false, share: 0.2 }, // 3-storey family block
  { floors: 1, w: [8, 12], d: [8, 10], tiled: 0, stubs: 0.8, stone: false, share: 0.15 }, // ground floor built, more to come
] as const;
const FLOOR_M = 3.2;
const HOUSE_GAP_M = 1.5;
const GARDEN_M = 3; // a garden wall stands this far from the house walls
const GARDEN_SHARE = 0.6; // of the houses that stand alone in their cell

/** A house's footprint on the ground: centre (episode metres), size, turn about the vertical (radians). */
export interface Footprint {
  x: number;
  y: number;
  w: number;
  d: number;
  angle: number;
  cell: number;
}

/** Do two footprints overlap, or come closer than `gap` metres? (Separating-axis test on the two rectangles.) */
export function footprintsOverlap(a: Footprint, b: Footprint, gap = 0): boolean {
  const axes = [a.angle, a.angle + Math.PI / 2, b.angle, b.angle + Math.PI / 2];
  for (const t of axes) {
    const ux = Math.cos(t);
    const uy = -Math.sin(t); // the footprint's local X in episode (x east, y south) for a turn about world Y
    const reach = (f: Footprint) => {
      const fx = Math.cos(f.angle);
      const fy = -Math.sin(f.angle);
      return (f.w / 2) * Math.abs(ux * fx + uy * fy) + (f.d / 2) * Math.abs(-ux * fy + uy * fx);
    };
    const apart = Math.abs((b.x - a.x) * ux + (b.y - a.y) * uy);
    if (apart > reach(a) + reach(b) + gap) return false;
  }
  return true;
}
// Share of pines among the non-cedar trees of a forest cell, by its fuel model (🔴 visual, V2): FM10 timber with
// understory = pine stands; FM9 hardwood / long-needle litter = oak-pine mix; FM8 closed timber litter = mostly oak.
const PINE_SHARE: Record<string, number> = { FM10: 0.75, FM9: 0.45, FM8: 0.35 };
const PINE_SHARE_DEFAULT = 0.6;
// Maquis bushes per shrub cell by fuel model (🔴 visual): FM4 dense chaparral, FM6 dormant brush (sparser).
const SHRUBS_PER_CELL: Record<string, [number, number]> = { FM4: [9, 5], FM6: [4, 4] };
const SHRUBS_DEFAULT: [number, number] = [5, 5]; // [minimum, random extra]
const NEAR_STEP_M = 40; // re-pick the near cells after the camera moved this far

interface Instance {
  cell: number;
  matrix: THREE.Matrix4;
  color: THREE.Color;
  species?: Species; // trees: crowns and trunks know their species (cedars stay simple at every distance)
}

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  maxTrees: number; // quality preset (lib/quality.ts)
  treeShadows: boolean;
  nearM: number; // model trees within this distance of the camera (0 = never)
}

// ---------- geometry (built once, shared by every instance)

/** A lumpy blob: an icosphere whose vertices are pushed in/out by noise, so crowns look organic. */
/** detail 1 = 80 triangles (detail 2 = 320 made the trees 22 of the 24 M triangles per frame). */
function blob(radius: number, lumpiness: number, seed: number, detail = 1): THREE.BufferGeometry {
  let g: THREE.BufferGeometry = new THREE.IcosahedronGeometry(radius, detail);
  g.deleteAttribute("normal");
  g.deleteAttribute("uv");
  g = mergeVertices(g); // share vertices, so displacement doesn't tear the surface apart
  const p = g.attributes.position as THREE.BufferAttribute;
  const v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const n = valueNoise(v.x * 1.3 + seed, v.y * 1.3 + v.z * 0.7 - seed);
    v.multiplyScalar(1 + (n - 0.5) * 2 * lumpiness);
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  return g;
}

/** Darken a shape towards its base (vertex colours, × the instance colour): the part near the ground and inside the
 * crown gets less sky light. `floor` = brightness at the lowest point. */
function shadeByHeight<T extends THREE.BufferGeometry>(g: T, floor: number): T {
  g.computeBoundingBox();
  const { min, max } = g.boundingBox!;
  const pos = g.attributes.position as THREE.BufferAttribute;
  const col = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i++) {
    const k = floor + (1 - floor) * Math.min(1, Math.max(0, (pos.getY(i) - min.y) / (max.y - min.y || 1))) ** 0.8;
    col.set([k, k, k], 3 * i);
  }
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  return g;
}

/** The soft round shadow under a tree: a flat disc of radius 1 (scaled per tree), dark in the middle. */
export function shadeMaterial(): THREE.MeshBasicMaterial {
  const S = 64;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = S;
  const ctx = canvas.getContext("2d")!;
  const g = ctx.createRadialGradient(S / 2, S / 2, 0, S / 2, S / 2, S / 2);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.55, "rgba(255,255,255,0.75)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, S, S);
  return new THREE.MeshBasicMaterial({ color: "#0b0d08", alphaMap: new THREE.CanvasTexture(canvas), transparent: true, opacity: SHADE_OPACITY, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
}

export function makeGeometries() {
  // Cedar of Lebanon: flat horizontal tiers of foliage, widest at the bottom (3 tiers × 80 = 240 triangles).
  const tiers = [0, 1, 2].map((k) => {
    const tier = blob(3.4 - k * 0.95, 0.18, k * 3.1);
    tier.scale(1, 0.34, 1);
    tier.translate(0, 3.6 + k * 2.4, 0);
    return tier;
  });
  const cedar = mergeGeometries(tiers)!;
  // Umbrella (stone) pine: a wide flat crown on a tall bare trunk.
  const pine = blob(3.2, 0.25, 7.7);
  pine.scale(1, 0.48, 1);
  pine.translate(0, 8.2, 0);
  // Evergreen oak: a round, bushy crown close to the ground.
  const oak = blob(2.9, 0.3, 4.2);
  oak.scale(1, 0.85, 1);
  oak.translate(0, 5.0, 0);
  // Aleppo pine: an irregular rounded crown, lower than the umbrella pine's.
  const aleppo = blob(3.0, 0.32, 1.9);
  aleppo.scale(1, 1.0, 1);
  aleppo.translate(0, 6.4, 0);
  // Trunk (base at y = 0, height scaled per species) with three bare branches near its top: hidden inside the crown
  // of a living tree, they are what is left standing when the crown has burned (the same trunk in both states).
  const branch = (turn: number) => new THREE.CylinderGeometry(0.05, 0.1, 1.9, 3, 1, true).rotateZ(-0.9).scale(1, 0.3, 1).translate(0.74, 0.9, 0).rotateY(turn).toNonIndexed();
  const trunk = mergeGeometries([new THREE.CylinderGeometry(0.2, 0.42, 1, 5, 1, true).translate(0, 0.5, 0).toNonIndexed(), branch(0.4), branch(2.5), branch(4.6)])!;
  const shade = new THREE.CircleGeometry(1, 10).rotateX(-Math.PI / 2);
  const shrub = blob(1.3, 0.3, 2.2);
  shrub.scale(1.3, 0.75, 1.3);
  shrub.translate(0, 0.8, 0);
  const house = new THREE.BoxGeometry(1, 1, 1);
  house.translate(0, 0.5, 0);
  // Garden wall: a ring of four thin walls on a unit square, base at y = 0 (scaled × (width, height, depth)).
  const side = (sx: number, sz: number, x: number, z: number) => new THREE.BoxGeometry(sx, 1, sz).translate(x, 0.5, z);
  const wall = mergeGeometries([side(1, 0.025, 0, 0.4875), side(1, 0.025, 0, -0.4875), side(0.025, 0.95, 0.4875, 0), side(0.025, 0.95, -0.4875, 0)])!;
  // Columns left standing on a flat roof for the next floor, with their rebar (scaled × (width, 1, depth)).
  const post = (x: number, z: number) => new THREE.BoxGeometry(0.03, 1.1, 0.03).translate(x, 0.55, z);
  const stubs = mergeGeometries([post(0.44, 0.43), post(-0.44, 0.43), post(0.44, -0.43), post(-0.44, -0.43), post(0, 0.43), post(0, -0.43)])!;
  // Concrete slab with a small overhang + a parapet around it (scaled ×(w, 2.5, d): 0.3 m slab, 0.9 m parapet).
  const parapet = (sx: number, sz: number, x: number, z: number) => new THREE.BoxGeometry(sx, 0.36, sz).translate(x, 0.24, z);
  const flatRoof = mergeGeometries([
    new THREE.BoxGeometry(1.06, 0.12, 1.06),
    parapet(1.06, 0.025, 0, 0.518),
    parapet(1.06, 0.025, 0, -0.518),
    parapet(0.025, 1.01, 0.518, 0),
    parapet(0.025, 1.01, -0.518, 0),
  ])!;
  // Rooftop water tank (true size, metres): a ~1 m³ plastic drum.
  const tank = new THREE.CylinderGeometry(0.55, 0.55, 1.3, 12).translate(0, 0.65, 0);
  // Solar water heater (metres): a panel tilted 35° towards the sun, the storage cylinder across its top, two legs.
  // Non-indexed so the parts merge (CylinderGeometry and BoxGeometry differ in their groups).
  const solar = mergeGeometries([
    new THREE.BoxGeometry(1.0, 0.06, 2.0).rotateX(-0.6).translate(0, 0.75, 0).toNonIndexed(),
    new THREE.CylinderGeometry(0.3, 0.3, 1.2, 10).rotateZ(Math.PI / 2).translate(0, 1.45, -0.85).toNonIndexed(),
    new THREE.BoxGeometry(0.05, 1.3, 0.05).translate(-0.45, 0.65, -0.85).toNonIndexed(),
    new THREE.BoxGeometry(0.05, 1.3, 0.05).translate(0.45, 0.65, -0.85).toNonIndexed(),
  ])!;
  // Balcony: concrete slab + solid front and side walls, sticking out along local +Z (scaled ×(width, 1, 1.3 m)).
  const balcony = mergeGeometries([
    new THREE.BoxGeometry(1, 0.18, 1).translate(0, 0.09, 0.5),
    new THREE.BoxGeometry(1, 0.9, 0.05).translate(0, 0.63, 0.98),
    new THREE.BoxGeometry(0.04, 0.9, 1).translate(0.48, 0.63, 0.5),
    new THREE.BoxGeometry(0.04, 0.9, 1).translate(-0.48, 0.63, 0.5),
  ])!;
  for (const crown of [cedar, pine, aleppo, oak]) shadeByHeight(crown, 0.5);
  shadeByHeight(shrub, 0.6);
  shadeByHeight(trunk, 0.7);
  return { cedar, pine, aleppo, oak, trunk, shrub, shade, house, wall, stubs, flatRoof, tiledRoof: hipRoof(), tank, solar, balcony };
}

/** The far level of detail (V6, lib/treeChunks.ts): the same shapes, sizes and shading with fewer triangles: 20-triangle
 * crowns (icosahedron detail 0, less lumpy so 12 vertices stay round), a trunk without its branches (hidden in the
 * crown of a living tree; a burned stand far away is a dark stroke either way), a 6-sided shade disc. Still 3D. */
export function makeFarGeometries() {
  const tiers = [0, 1, 2].map((k) => {
    const tier = blob(3.4 - k * 0.95, 0.1, k * 3.1, 0);
    tier.scale(1, 0.34, 1);
    tier.translate(0, 3.6 + k * 2.4, 0);
    return tier;
  });
  const cedar = mergeGeometries(tiers)!;
  const pine = blob(3.2, 0.12, 7.7, 0);
  pine.scale(1, 0.48, 1);
  pine.translate(0, 8.2, 0);
  const oak = blob(2.9, 0.15, 4.2, 0);
  oak.scale(1, 0.85, 1);
  oak.translate(0, 5.0, 0);
  const aleppo = blob(3.0, 0.15, 1.9, 0);
  aleppo.translate(0, 6.4, 0);
  const trunk = new THREE.CylinderGeometry(0.2, 0.42, 1, 4, 1, true).translate(0, 0.5, 0);
  const shrub = blob(1.3, 0.15, 2.2, 0);
  shrub.scale(1.3, 0.75, 1.3);
  shrub.translate(0, 0.8, 0);
  const shade = new THREE.CircleGeometry(1, 6).rotateX(-Math.PI / 2);
  for (const crown of [cedar, pine, aleppo, oak]) shadeByHeight(crown, 0.5);
  shadeByHeight(shrub, 0.6);
  shadeByHeight(trunk, 0.7);
  return { cedar, pine, aleppo, oak, trunk, shrub, shade };
}

/**
 * Hip roof on a unit footprint (scaled ×(w, h, d) per house): four slopes, the ridge along X, 3 % eave overhang.
 * UV v = height up the slope, so the tile texture's courses run parallel to the eaves.
 */
function hipRoof(): THREE.BufferGeometry {
  const e = 0.53; // half-footprint with the overhang
  const r = 0.22; // half-length of the ridge
  const A = [-e, 0, -e];
  const B = [e, 0, -e];
  const C = [e, 0, e];
  const D = [-e, 0, e];
  const L = [-r, 1, 0];
  const R = [r, 1, 0];
  // Counter-clockwise seen from outside, so the normals point out.
  const triangles = [A, L, R, A, R, B, C, R, L, C, L, D, B, R, C, D, L, A];
  const pos: number[] = [];
  const uv: number[] = [];
  for (const p of triangles) {
    pos.push(p[0], p[1], p[2]);
    uv.push(p[0] + p[2] + 1, p[1]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.computeVertexNormals(); // not indexed → one flat normal per face, crisp hips
  return g;
}

/** Clay tile courses (greyscale; the instance colour gives the red). Repeats ~6 courses up each slope. */
export function roofTileTexture(): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = cv.height = 64;
  const ctx = cv.getContext("2d")!;
  ctx.fillStyle = "#e8e8e8";
  ctx.fillRect(0, 0, 64, 64);
  const rand = mulberry32(11);
  for (let y = 0; y < 64; y += 8) {
    ctx.fillStyle = "rgba(0,0,0,0.35)"; // shadow line under each course
    ctx.fillRect(0, y + 6, 64, 2);
    for (let x = (y / 8) % 2 ? 4 : 0; x < 64; x += 8) {
      ctx.fillStyle = `rgba(0,0,0,${0.05 + rand() * 0.12})`; // each tile a slightly different fired colour
      ctx.fillRect(x, y, 7, 6);
    }
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 6);
  return tex;
}

/**
 * Facade texture of a Lebanese village house, 2 storeys (the box UV maps it once onto each wall): limestone ashlar
 * courses, a ground floor with a wooden door between two shuttered windows, and upstairs the arched triple window
 * (qantara) between two more. The second texture is the same drawing at night: black, lit windows only, for the
 * emissive map (about 45 % of the windows are lit).
 */
export function facadeTextures(): { map: THREE.CanvasTexture; glow: THREE.CanvasTexture } {
  const S = 256;
  const draw = (night: boolean) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = S;
    const ctx = canvas.getContext("2d")!;
    const rand = mulberry32(3);
    ctx.fillStyle = night ? "#000" : "#ece4d6";
    ctx.fillRect(0, 0, S, S);
    // Ashlar: courses 14 px high, staggered joints, every block a slightly different stone. The random draws happen
    // by day and by night alike, so both drawings light the same windows.
    for (let y = 0, row = 0; y < S; y += 14, row++) {
      for (let x = row % 2 ? -18 : 0; x < S; x += 36) {
        const t = 0.9 + rand() * 0.14;
        if (night) continue;
        ctx.fillStyle = `rgb(${236 * t},${226 * t},${208 * t})`;
        ctx.fillRect(x + 1, y + 1, 34, 12);
      }
    }
    if (!night) {
      ctx.fillStyle = "rgba(255,255,255,0.5)"; // cornice between the floors
      ctx.fillRect(0, 124, S, 6);
      ctx.fillStyle = "rgba(90,80,65,0.25)";
      ctx.fillRect(0, 130, S, 2);
    }
    const glassColor = (on: boolean) => (night ? (on ? "#ffcf7a" : "#000") : "#2f3a45");
    const drawWindow = (x: number, y: number, w: number, h: number) => {
      ctx.fillStyle = glassColor(rand() < 0.45);
      ctx.fillRect(x, y, w, h);
      if (night) return;
      ctx.strokeStyle = "#d9d2c4"; // stone frame
      ctx.lineWidth = 3;
      ctx.strokeRect(x - 1.5, y - 1.5, w + 3, h + 3);
      ctx.fillStyle = "#56664f"; // green-painted wooden shutters, folded open
      ctx.fillRect(x - 10, y, 9, h);
      ctx.fillRect(x + w + 1, y, 9, h);
      ctx.fillStyle = "rgba(0,0,0,0.2)";
      for (let k = y + 4; k < y + h; k += 5) {
        ctx.fillRect(x - 10, k, 9, 1);
        ctx.fillRect(x + w + 1, k, 9, 1);
      }
    };
    // Upper floor: two windows and the arched triple window in the middle.
    drawWindow(26, 40, 28, 52);
    drawWindow(202, 40, 28, 52);
    const arches = rand() < 0.45;
    for (const x of [95, 118, 141]) {
      ctx.beginPath();
      ctx.moveTo(x, 100);
      ctx.lineTo(x, 50);
      ctx.arc(x + 10, 50, 10, Math.PI, 0);
      ctx.lineTo(x + 20, 100);
      ctx.closePath();
      ctx.fillStyle = glassColor(arches);
      ctx.fill();
      if (!night) {
        ctx.strokeStyle = "#d9d2c4";
        ctx.lineWidth = 3;
        ctx.stroke();
      }
    }
    // Ground floor: two windows and the door.
    drawWindow(26, 164, 28, 50);
    drawWindow(202, 164, 28, 50);
    const doorLight = rand() < 0.3;
    if (!night) {
      ctx.fillStyle = "#5a3f2a"; // wooden double door with a stone surround
      ctx.fillRect(108, 158, 40, 98);
      ctx.strokeStyle = "#d9d2c4";
      ctx.lineWidth = 4;
      ctx.strokeRect(106, 156, 44, 100);
      ctx.fillStyle = "rgba(0,0,0,0.25)";
      ctx.fillRect(127, 162, 2, 90);
    } else if (doorLight) {
      ctx.fillStyle = "#a8803f"; // light under the door
      ctx.fillRect(108, 252, 40, 4);
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    return tex;
  };
  return { map: draw(false), glow: draw(true) };
}

// ---------- layout (where every object goes)

/**
 * Every tree, shrub and house of a patch (lib/patch.ts): the episode window, or a terrain chunk around it (World.tsx).
 * `margin` cells along the patch edge are skipped (a chunk's patch has a 1-cell border for its ground texture);
 * `roads` keeps objects off the road surfaces and `sites` out of the water points' footprints (D95);
 * `seed` makes each chunk's layout different but repeatable.
 * Instance `cell` = the patch cell index (for the window: the map cell, which Vegetation restyles by fire state).
 */
export function layout(patch: Patch, info: TerrainInfo, maxTrees: number, roads: RoadNet | null, margin = 0, seed = 42, sites: WaterSite[] = [], keepClear: [number, number, number][] = []) {
  const rand = mulberry32(seed);
  const n = patch.n;
  const inner = (cell: number) => {
    const r = Math.floor(cell / n);
    const c = cell % n;
    return r >= margin && c >= margin && r < n - margin && c < n - margin;
  };
  // Thin the forest EVENLY to the budget: keep each tree with probability budget / expected count
  // (a hard cap would fill the northern rows and leave the south of the map bare).
  let expected = 0;
  for (let cell = 0; cell < n * n; cell++) {
    if (inner(cell) && patch.landcover[cell] === TREE) expected += patch.canopy[cell] * TREES_PER_FULL_CELL + 1;
  }
  const keep = Math.min(1, maxTrees / Math.max(expected, 1));
  const crowns: Record<Species, Instance[]> = { cedar: [], pine: [], aleppo: [], oak: [] };
  const shades: Instance[] = []; // the soft shadow under each tree
  const plinths: Instance[] = []; // the stone base that carries a house down to the ground
  const walls: Instance[] = []; // garden walls
  const stubs: Instance[] = []; // columns waiting for the next floor
  const footprints: Footprint[] = [];
  const trunks: Instance[] = [];
  const shrubs: Instance[] = [];
  const houses: Instance[] = [];
  const flatRoofs: Instance[] = [];
  const tiledRoofs: Instance[] = [];
  const tanks: Instance[] = [];
  const solars: Instance[] = [];
  const balconies: Instance[] = [];
  // Near level of detail (V2): the same trees and bushes with a uniform scale (the models carry their own shape) and
  // a light tint (the models carry their own colours).
  const models: { pine: Instance[]; oak: Instance[]; shrub: Instance[] } = { pine: [], oak: [], shrub: [] };
  // The models are light and saturated: the tint brings them down to the far shapes' dark, dry-summer greens.
  const tint = () => new THREE.Color().setScalar(0.5 + rand() * 0.22);
  const tilt = new THREE.Quaternion();
  const lean = new THREE.Vector3();
  const normal = new THREE.Vector3();
  const flatOn = new THREE.Quaternion();
  /** One tree at world point p (already on the ground): trunk, crown, model stand-in, shadow disc. `k` = size. */
  const tree = (cell: number, species: Species, p: THREE.Vector3, k: number, olive = false) => {
    const s = SIZE * k;
    // Turned any way, and leaning up to TREE_TILT_RAD in a random direction.
    const dir = rand() * Math.PI * 2;
    q.setFromAxisAngle(up, rand() * Math.PI * 2);
    tilt.setFromAxisAngle(lean.set(Math.cos(dir), 0, Math.sin(dir)), rand() * TREE_TILT_RAD);
    q.premultiply(tilt);
    // Shadow disc lying on the slope (its normal from the ground 2 m around).
    const ex = p.x + info.half;
    const ey = p.z + info.half;
    normal.set(groundY(info, ex - 2, ey) - groundY(info, ex + 2, ey), 4, groundY(info, ex, ey - 2) - groundY(info, ex, ey + 2)).normalize();
    flatOn.setFromUnitVectors(up, normal);
    const reach = { cedar: 4.2, pine: 4.4, aleppo: 3.8, oak: 3.6 }[species] * s;
    m.compose(pos.copy(p).addScaledVector(normal, 0.12), flatOn, scale.set(reach, 1, reach));
    push(shades, cell, new THREE.Color(1, 1, 1));
    p.y -= TREE_SUNK_M;
    // Trunk height per species: stone pines have long bare trunks, oaks short ones.
    const trunkH = { cedar: 4.5, pine: 8.5, aleppo: 6.2, oak: 4 }[species] * s;
    if (species !== "cedar") {
      m.compose(p, q, scale.set(s, s, s));
      push(models[species === "oak" ? "oak" : "pine"], cell, tint());
    }
    m.compose(p, q, scale.set(s * 1.1, trunkH, s * 1.1));
    push(trunks, cell, new THREE.Color().setHSL(0.07, 0.28, 0.2 + rand() * 0.08));
    trunks[trunks.length - 1].species = species;
    m.compose(p, q, scale.set(s * (0.9 + rand() * 0.2), s * (0.85 + rand() * 0.3), s * (0.9 + rand() * 0.2)));
    // Dry-summer greens (🔴 by eye): dark, a little grey; cedars bluer, oaks browner, olives silver.
    const hue = { cedar: 0.37, pine: 0.29, aleppo: 0.26, oak: 0.23 }[species] + rand() * 0.035;
    const light = (olive ? 0.3 : { cedar: 0.13, pine: 0.15, aleppo: 0.18, oak: 0.16 }[species]) + rand() * 0.06;
    push(crowns[species], cell, new THREE.Color().setHSL(hue, olive ? 0.16 : 0.36 + rand() * 0.1, light));
    crowns[species][crowns[species].length - 1].species = species;
  };
  const fuelKey = (cell: number) => (patch.fuel && patch.fuelKeys ? patch.fuelKeys[patch.fuel[cell]] : undefined);
  /** Share of built-up cells in the 3 × 3 around a cell (1 = the middle of a village). */
  const builtShare = (cell: number) => {
    const r = Math.floor(cell / n);
    const c = cell % n;
    let built = 0;
    let all = 0;
    for (let dr = -1; dr <= 1; dr++) {
      for (let dc = -1; dc <= 1; dc++) {
        if (r + dr < 0 || c + dc < 0 || r + dr >= n || c + dc >= n) continue;
        all++;
        if (patch.landcover[(r + dr) * n + c + dc] === BUILT) built++;
      }
    }
    return built / all;
  };
  const m = new THREE.Matrix4();
  const offset = new THREE.Vector3();
  const one = new THREE.Vector3(1, 1, 1);
  const turned = new THREE.Quaternion();
  /** World point (ox, oy, oz) in the house's own frame (X along the street, turned by q) around its centre `at`. */
  const local = (at: THREE.Vector3, ox: number, oy: number, oz: number) => offset.set(ox, oy, oz).applyQuaternion(q).add(at);
  const q = new THREE.Quaternion();
  const up = new THREE.Vector3(0, 1, 0);
  const pos = new THREE.Vector3();
  const scale = new THREE.Vector3();
  let treeCount = 0;

  /** A random point inside the cell, on the ground (world coordinates); null if it falls on a road (D93). */
  const place = (cell: number, clearance: number) => {
    const r = Math.floor(cell / n);
    const c = cell % n;
    const x = patch.x0 + (c + 0.1 + rand() * 0.8) * patch.cell;
    const y = patch.y0 + (r + 0.1 + rand() * 0.8) * patch.cell;
    if (roads?.onRoad(x, y, clearance) || reservedAt(sites, x, y, clearance)) return null;
    if (keepClear.some(([kx, ky, r]) => Math.hypot(x - kx, y - ky) < r + clearance)) return null; // e.g. the station (V2)
    return new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y));
  };
  const push = (list: Instance[], cell: number, color: THREE.Color) => list.push({ cell, matrix: m.clone(), color });

  for (let cell = 0; cell < n * n; cell++) {
    if (!inner(cell)) continue;
    // Keep the staging pad (and any other levelled place) clear.
    if (inFlat(info, patch.x0 + ((cell % n) + 0.5) * patch.cell, patch.y0 + (Math.floor(cell / n) + 0.5) * patch.cell)) continue;
    const lc = patch.landcover[cell];
    const canopy = patch.canopy[cell];
    if (lc === TREE && treeCount < maxTrees) {
      // D216: episodes recorded after Phase 5 store the cedar value 15 (configs/tiles.yaml), older ones 50 (v1)
      const cedarZone = patch.value[cell] === VALUE_WEIGHTS_V1.cedar || patch.value[cell] === CEDAR_VALUE_P5 || patch.heights[cell] > CEDAR_ABOVE_M;
      const count = Math.round(canopy * TREES_PER_FULL_CELL + rand() * 2);
      for (let k = 0; k < count; k++) {
        if (rand() >= keep) continue;
        treeCount++;
        const pine = rand() < (PINE_SHARE[fuelKey(cell) ?? ""] ?? PINE_SHARE_DEFAULT);
        const species: Species = cedarZone ? "cedar" : pine ? (rand() < STONE_PINE_SHARE ? "pine" : "aleppo") : "oak";
        const p = place(cell, TREE_CLEARANCE_M);
        if (!p) continue;
        tree(cell, species, p, 0.7 + rand() * 0.6);
      }
    } else if (lc === SHRUB) {
      const [least, extra] = SHRUBS_PER_CELL[fuelKey(cell) ?? ""] ?? SHRUBS_DEFAULT;
      const count = least + Math.floor(rand() * extra); // true-size maquis bushes, by fuel model
      for (let k = 0; k < count; k++) {
        const s = SIZE * (0.6 + rand() * 0.7);
        q.setFromAxisAngle(up, rand() * Math.PI * 2);
        const p = place(cell, 0.5);
        if (!p) continue;
        m.compose(p, q, scale.set(s, s, s));
        push(shrubs, cell, new THREE.Color().setHSL(0.19 + rand() * 0.06, 0.32, 0.2 + rand() * 0.08));
        push(models.shrub, cell, tint());
      }
    } else if (lc === BUILT) {
      // 1–3 houses per built cell by the built-up share around it. Each is one of HOUSE_KINDS, stands along the
      // nearest real street (D93) or, away from streets, along the contour of the slope; its bounding circle stays
      // inside the cell and it keeps HOUSE_GAP_M from the cell's other houses, so no two houses overlap.
      const count = 1 + Math.floor(builtShare(cell) * 1.6 + rand());
      const street = Math.floor(rand() * 4) * (Math.PI / 2) + rand() * 0.4;
      const here: Footprint[] = [];
      const cx0 = patch.x0 + (cell % n) * patch.cell;
      const cy0 = patch.y0 + Math.floor(cell / n) * patch.cell;
      for (let k = 0; k < count; k++) {
        let pick = rand();
        const kind = HOUSE_KINDS.find((h) => (pick -= h.share) < 0) ?? HOUSE_KINDS[2];
        const w = kind.w[0] + rand() * (kind.w[1] - kind.w[0]);
        const d = kind.d[0] + rand() * (kind.d[1] - kind.d[0]);
        const h = kind.floors * FLOOR_M;
        const R = Math.hypot(w, d) / 2 + 0.5;
        let foot: Footprint | null = null;
        for (let attempt = 0; attempt < 6 && !foot; attempt++) {
          const x = cx0 + R + rand() * (patch.cell - 2 * R);
          const y = cy0 + R + rand() * (patch.cell - 2 * R);
          const clearance = Math.min(w, d) / 2 + 2;
          if (roads?.onRoad(x, y, clearance) || reservedAt(sites, x, y, clearance)) continue;
          if (keepClear.some(([kx, ky, r]) => Math.hypot(x - kx, y - ky) < r + R)) continue;
          const along = roads?.nearestDirection(x, y, FACE_STREET_M);
          let facing = street;
          if (along) facing = Math.atan2(-along[1], along[0]); // local X along the street
          else {
            const gx = elevationAt(info, x + 6, y) - elevationAt(info, x - 6, y);
            const gy = elevationAt(info, x, y + 6) - elevationAt(info, x, y - 6);
            if (Math.hypot(gx, gy) > 0.7) facing = Math.atan2(-gx, -gy); // long side along the contour (⊥ to the slope)
          }
          const candidate = { x, y, w, d, angle: facing + (rand() - 0.5) * 0.12, cell };
          if (!here.some((other) => footprintsOverlap(candidate, other, HOUSE_GAP_M))) foot = candidate;
        }
        if (!foot) continue;
        here.push(foot);
        footprints.push(foot);
        q.setFromAxisAngle(up, foot.angle);
        // The floor is level with the highest ground under the house; a stone plinth carries it down to the lowest.
        let top = -Infinity;
        let bottom = Infinity;
        for (const [ox, oz] of [[0, 0], [w / 2, d / 2], [-w / 2, d / 2], [w / 2, -d / 2], [-w / 2, -d / 2]]) {
          offset.set(ox, 0, oz).applyQuaternion(q);
          const gy = groundY(info, foot.x + offset.x, foot.y + offset.z);
          top = Math.max(top, gy);
          bottom = Math.min(bottom, gy);
        }
        const p = new THREE.Vector3(toWorldX(info, foot.x), top, toWorldZ(info, foot.y));
        m.compose(pos.copy(p).setY(bottom - 0.6), q, scale.set(w + 0.35, top - bottom + 0.6, d + 0.35));
        push(plinths, cell, new THREE.Color().setHSL(0.09, 0.12, 0.42 + rand() * 0.08));
        m.compose(p, q, scale.set(w, h, d));
        // Walls: warm limestone for the old houses, painted or bare concrete for the others.
        const wallColor = kind.stone ? new THREE.Color().setHSL(0.1, 0.28, 0.66 + rand() * 0.08) : new THREE.Color().setHSL([0.1, 0.11, 0.08][Math.floor(rand() * 3)], 0.1 + rand() * 0.14, 0.74 + rand() * 0.14);
        push(houses, cell, wallColor);
        pos.copy(p).setY(top + h);
        if (rand() < kind.tiled) {
          m.compose(pos, q, scale.set(w, Math.min(w, d) * 0.26, d)); // hip roof, ~25–30° pitch
          push(tiledRoofs, cell, new THREE.Color().setHSL(0.03, 0.5, 0.36 + rand() * 0.1));
        } else {
          m.compose(pos, q, scale.set(w, 2.5, d)); // 0.3 m concrete slab, 0.9 m parapet
          push(flatRoofs, cell, new THREE.Color().setHSL(0.08, 0.05, 0.6 + rand() * 0.12));
          // 1–3 water tanks in one corner of the roof and, on about half the roofs, a solar water heater in the
          // opposite corner (🔴 visual shares, typical of Lebanese villages).
          const sx = rand() < 0.5 ? -1 : 1;
          const sz = rand() < 0.5 ? -1 : 1;
          const tanksHere = 1 + Math.floor(rand() * 3);
          for (let t = 0; t < tanksHere; t++) {
            m.compose(local(pos, sx * (w / 2 - 1.1 - t * 1.25), 0.15, sz * (d / 2 - 1.1)), q, one);
            const black = rand() < 0.75; // black plastic, else white fibreglass
            push(tanks, cell, new THREE.Color().setHSL(0.1, black ? 0.05 : 0.15, black ? 0.06 : 0.75));
          }
          if (rand() < 0.55) {
            m.compose(local(pos, -sx * (w / 2 - 1.4), 0.15, -sz * (d / 2 - 1.6)), q, one);
            push(solars, cell, new THREE.Color().setHSL(0.6, 0.25, 0.16 + rand() * 0.05));
          }
          if (rand() < kind.stubs) {
            m.compose(local(pos, 0, 0.15, 0), q, scale.set(w, 1, d));
            push(stubs, cell, new THREE.Color().setHSL(0.08, 0.04, 0.5));
          }
        }
        // A concrete balcony on each upper floor, on one long wall, 40–55 % of the wall wide.
        const front = rand() < 0.5 ? 1 : -1;
        const bw = w * (0.4 + rand() * 0.15);
        const shift = (rand() - 0.5) * (w - bw) * 0.6;
        turned.copy(q).multiply(front < 0 ? FLIP : NO_TURN);
        for (let floor = 1; floor < kind.floors; floor++) {
          m.compose(local(p, shift, floor * FLOOR_M, front * (d / 2)), turned, scale.set(bw, 1, 1.3));
          push(balconies, cell, new THREE.Color().setHSL(0.09, 0.08, 0.7 + rand() * 0.1));
        }
        // A house alone in its cell often has a walled garden with olive trees, if the wall fits in the cell and
        // crosses no road.
        const gw = w + 2 * GARDEN_M;
        const gd = d + 2 * GARDEN_M;
        const corners = [[gw / 2, gd / 2], [-gw / 2, gd / 2], [gw / 2, -gd / 2], [-gw / 2, -gd / 2], [gw / 2, 0], [-gw / 2, 0], [0, gd / 2], [0, -gd / 2]];
        const fits = corners.every(([ox, oz]) => {
          offset.set(ox, 0, oz).applyQuaternion(q);
          const x = foot!.x + offset.x;
          const y = foot!.y + offset.z;
          return x > cx0 && y > cy0 && x < cx0 + patch.cell && y < cy0 + patch.cell && !roads?.onRoad(x, y, 1);
        });
        if (count === 1 && fits && rand() < GARDEN_SHARE) {
          m.compose(pos.copy(p).setY(bottom - 1.2), q, scale.set(gw, top - bottom + 2.3, gd)); // 1.1 m above the floor level
          push(walls, cell, new THREE.Color().setHSL(0.1, 0.18, 0.55 + rand() * 0.08));
          const olives = 1 + Math.floor(rand() * 3);
          for (let o = 0; o < olives; o++) {
            const [ox, oz] = corners[o];
            offset.set(ox * 0.78, 0, oz * 0.78).applyQuaternion(q);
            const x = foot.x + offset.x;
            const y = foot.y + offset.z;
            const saved = q.clone(); // tree() turns q
            tree(cell, "oak", new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y)), 0.5 + rand() * 0.15, true);
            q.copy(saved);
          }
        }
      }
    }
  }
  return { crowns, trunks, shrubs, shades, houses, plinths, walls, stubs, flatRoofs, tiledRoofs, tanks, solars, balconies, models, footprints };
}

const FLIP = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI); // balcony on the other wall
const NO_TURN = new THREE.Quaternion();

// ---------- per-state restyling

// "roof" = what a fire takes off a house (roof, tanks, heaters); "wall" = what is left standing, blackened.
type Kind = "crown" | "trunk" | "shrub" | "shade" | "house" | "wall" | "roof";

function useInstanced(instances: Instance[], chunked?: ChunkedInstances) {
  const ref = useRef<InstanceSink | null>(null);
  if (chunked) ref.current = chunked;
  const byCell = useMemo(() => {
    const map = new Map<number, number[]>();
    instances.forEach((inst, i) => {
      const list = map.get(inst.cell) ?? [];
      list.push(i);
      map.set(inst.cell, list);
    });
    return map;
  }, [instances]);
  useLayoutEffect(() => {
    const mesh = ref.current;
    if (!mesh) return;
    instances.forEach((inst, i) => {
      mesh.setMatrixAt(i, inst.matrix);
      mesh.setColorAt(i, inst.color);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    chunked?.bound(); // every tree at its place: the chunks' culling spheres
  }, [instances, chunked]);
  return { ref, byCell, instances };
}

const HIDDEN = new THREE.Matrix4().makeScale(0, 0, 0);
const EMBER = new THREE.Color("#6e1a06");
const CHAR = new THREE.Color("#121010");
const SCORCHED = new THREE.Color("#2a2420");
const WET_SCORCH = new THREE.Color("#2c3026"); // a crown the water saved: scorched, dark and wet
// The models' own vertex colours are multiplied by the instance colour: these turn a green crown orange-red / dark.
const MODEL_EMBER = new THREE.Color(3.2, 0.75, 0.18);
const MODEL_WET = new THREE.Color(0.42, 0.4, 0.36);
const MODEL_CHAR = new THREE.Color(0.12, 0.11, 0.1);

/** Matrix + colour of one simple-shape instance for a given cell state (`near` = the models draw this tree). */
function styleFor(state: string, kind: Kind, inst: Instance, putOut = false, near = false): [THREE.Matrix4, THREE.Color] {
  // Near the camera the models draw pines, oaks and bushes; cedars keep their simple shape (no cedar model).
  if (near && (kind === "shrub" || (inst.species != null && inst.species !== "cedar"))) return [HIDDEN, inst.color];
  if (state === "FIREBREAK" && (kind === "crown" || kind === "trunk" || kind === "shrub" || kind === "shade")) return [HIDDEN, inst.color];
  if (kind === "shade") return [inst.matrix, inst.color];
  if (state === "BURNED" && putOut) {
    // Put out by water: the trees were saved (scorched, wet); a house was burning, so it is a roofless, blackened shell
    // like a burned one (V2 2026-11-15).
    if (kind === "roof") return [HIDDEN, inst.color];
    if (kind === "crown" || kind === "shrub") return [inst.matrix, WET_SCORCH];
    return [inst.matrix, kind === "trunk" ? CHAR : SCORCHED];
  }
  if (state === "BURNED") {
    // Burned: no leaves (crowns and bushes gone), the trunk and its bare branches charred; a house is a roofless,
    // blackened shell.
    if (kind === "crown" || kind === "shrub" || kind === "roof") return [HIDDEN, inst.color];
    return [inst.matrix, kind === "trunk" ? CHAR : SCORCHED];
  }
  if (state === "BURNING") return [inst.matrix, kind === "trunk" || kind === "house" || kind === "wall" ? CHAR : kind === "roof" ? SCORCHED : EMBER];
  return [inst.matrix, inst.color];
}

type ModelPart = "crown" | "trunk" | "shrub" | "snag";

/** Matrix + colour of one model instance for a cell state. A burned tree shows only its charred snag. */
function modelStyle(state: string, part: ModelPart, inst: Instance, putOut: boolean): [THREE.Matrix4, THREE.Color] {
  if (state === "FIREBREAK") return [HIDDEN, inst.color];
  if (state === "BURNED" && !putOut) return part === "snag" ? [inst.matrix, MODEL_CHAR] : [HIDDEN, inst.color];
  if (part === "snag") return [HIDDEN, inst.color];
  if (state === "BURNED") return [inst.matrix, part === "trunk" ? MODEL_CHAR : MODEL_WET]; // put out: kept, dark and wet
  if (state === "BURNING") return [inst.matrix, part === "trunk" ? MODEL_CHAR : MODEL_EMBER];
  return [inst.matrix, inst.color];
}

/** The model meshes (near level of detail): which instance each slot holds, refilled when the near cells change. */
interface NearMesh {
  ref: React.RefObject<THREE.InstancedMesh>;
  part: ModelPart;
  list: Instance[]; // all candidates (one per tree or bush of the window)
  byCell: Map<number, number[]>;
  slots: Map<number, [number, number][]>; // cell → [slot, instance index]
}

function useNearMesh(list: Instance[], part: ModelPart): NearMesh {
  const ref = useRef<THREE.InstancedMesh>(null);
  const byCell = useMemo(() => {
    const map = new Map<number, number[]>();
    list.forEach((inst, i) => {
      const ids = map.get(inst.cell) ?? [];
      ids.push(i);
      map.set(inst.cell, ids);
    });
    return map;
  }, [list]);
  const slots = useMemo(() => new Map<number, [number, number][]>(), []);
  return { ref, part, list, byCell, slots };
}

export default function Vegetation({ map, info, replay, maxTrees, treeShadows, nearM }: Props) {
  // The Civil Defence station's building (recorded place, V2) keeps its ground clear of houses and trees.
  const stations = replay.header.places?.stations;
  const data = useMemo(() => {
    const clear = (stations ?? []).map((st): [number, number, number] => {
      const spot = stationSpot(map, st.x, st.y);
      return [spot.x, spot.y, STATION_CLEAR_M];
    });
    const built = layout(windowPatch(map, info), info, maxTrees, roadNet(map), 0, 42, drawnWaterSites(map), clear);
    // V4 (D195): where each tree stands and how tall its trunk is, for Fire.tsx's crown flames.
    const byCell = new Map<number, number[]>();
    const e = new THREE.Vector3();
    const sc = new THREE.Vector3();
    const qq = new THREE.Quaternion();
    for (const t of built.trunks) {
      t.matrix.decompose(e, qq, sc);
      let list = byCell.get(t.cell);
      if (!list) byCell.set(t.cell, (list = []));
      list.push(e.x, e.y + TREE_SUNK_M, e.z, sc.y);
    }
    setCrowns(byCell);
    return built;
  }, [map, info, maxTrees, stations]);
  // V6: the tree-heavy groups (crowns, trunks, bushes, shade discs) in spatial chunks with a far shape (lib/treeChunks.ts).
  const geoms = useMemo(makeGeometries, []);
  const far = useMemo(makeFarGeometries, []);
  const shadeMat = useMemo(shadeMaterial, []);
  const treeMats = useMemo(
    () => ({
      crown: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 }),
      trunk: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, side: THREE.DoubleSide }),
      shrub: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }),
    }),
    [],
  );
  const chunks = useMemo(() => {
    const cellsOf = (list: Instance[]) => list.map((t) => t.cell);
    const make = (list: Instance[], near: THREE.BufferGeometry, farG: THREE.BufferGeometry, mat: THREE.Material, castShadow: boolean, receiveShadow: boolean, renderOrder?: number) =>
      new ChunkedInstances(cellsOf(list), info.n, { near, far: farG }, mat, { castShadow, receiveShadow, renderOrder });
    return {
      cedar: make(data.crowns.cedar, geoms.cedar, far.cedar, treeMats.crown, treeShadows, true),
      pine: make(data.crowns.pine, geoms.pine, far.pine, treeMats.crown, treeShadows, true),
      aleppo: make(data.crowns.aleppo, geoms.aleppo, far.aleppo, treeMats.crown, treeShadows, true),
      oak: make(data.crowns.oak, geoms.oak, far.oak, treeMats.crown, treeShadows, true),
      trunk: make(data.trunks, geoms.trunk, far.trunk, treeMats.trunk, treeShadows, false),
      shrub: make(data.shrubs, geoms.shrub, far.shrub, treeMats.shrub, false, true),
      shade: make(data.shades, geoms.shade, far.shade, shadeMat, false, false, 1),
    };
  }, [data, info, geoms, far, treeMats, shadeMat, treeShadows]);
  useEffect(() => () => Object.values(chunks).forEach((c) => c.dispose()), [chunks]);
  const chunkMeshes = useMemo(() => Object.values(chunks).flatMap((c) => c.meshes), [chunks]);
  const groups: [ReturnType<typeof useInstanced>, Kind][] = [
    [useInstanced(data.crowns.cedar, chunks.cedar), "crown"],
    [useInstanced(data.crowns.pine, chunks.pine), "crown"],
    [useInstanced(data.crowns.aleppo, chunks.aleppo), "crown"],
    [useInstanced(data.crowns.oak, chunks.oak), "crown"],
    [useInstanced(data.trunks, chunks.trunk), "trunk"],
    [useInstanced(data.shrubs, chunks.shrub), "shrub"],
    [useInstanced(data.houses), "house"],
    [useInstanced(data.flatRoofs), "roof"],
    [useInstanced(data.tiledRoofs), "roof"],
    [useInstanced(data.tanks), "roof"],
    [useInstanced(data.solars), "roof"],
    [useInstanced(data.balconies), "wall"],
    [useInstanced(data.shades, chunks.shade), "shade"],
    [useInstanced(data.plinths), "wall"],
    [useInstanced(data.walls), "wall"],
    [useInstanced(data.stubs), "wall"],
  ];
  const [, , , , , , houses, flatRoofs, tiledRoofs, tanks, solars, balconies, , plinths, walls, stubs] = groups.map(([g]) => g);
  // The non-chunked groups (houses, roofs …) are plain instanced meshes in the JSX below.
  const meshRef = (g: ReturnType<typeof useInstanced>) => g.ref as unknown as React.RefObject<THREE.InstancedMesh>;
  const facade = useMemo(facadeTextures, []);
  const tiles = useMemo(roofTileTexture, []);
  const houseMaterial = useRef<THREE.MeshStandardMaterial>(null);
  const lastVersion = useRef(-1);
  const rebuilt = useRef(true);
  useLayoutEffect(() => {
    rebuilt.current = true; // instances were (re)built from `data` (or re-chunked: shadows changed)
  }, [data, chunks]);

  // ---- near level of detail (V2): model meshes, filled with the cells near the camera
  const [models, setModels] = useState<TreeModels | null>(null);
  useEffect(() => {
    if (nearM <= 0) return;
    let alive = true;
    loadTreeModels()
      .then((m) => alive && setModels(m))
      .catch((e) => console.warn("Tree models not loaded; the simple shapes are drawn everywhere.", e));
    return () => {
      alive = false;
    };
  }, [nearM]);
  const near = [
    useNearMesh(data.models.pine, "crown"),
    useNearMesh(data.models.pine, "trunk"),
    useNearMesh(data.models.oak, "crown"),
    useNearMesh(data.models.oak, "trunk"),
    useNearMesh(data.models.shrub, "shrub"),
    useNearMesh(data.models.pine, "snag"),
    useNearMesh(data.models.oak, "snag"),
  ];
  const nearCells = useRef(new Set<number>());
  const nearAt = useRef(new THREE.Vector3(Infinity, 0, 0));
  const nearOn = models != null && nearM > 0;

  const stateOf = (cell: number) => (replay.smouldering(cell) ? "BURNED" : CELL_STATES[replay.state[cell]]);

  /** Restyle all instances of one cell according to its state. */
  const styleCell = (cell: number) => {
    // A smouldering cell (past its flaming time, V5) looks burned: crowns gone, trunks charred.
    const state = stateOf(cell);
    const putOut = replay.putOut(cell);
    const isNear = nearOn && nearCells.current.has(cell);
    for (const [group, kind] of groups) {
      const mesh = group.ref.current;
      const ids = group.byCell.get(cell);
      if (!mesh || !ids) continue;
      for (const i of ids) {
        const [matrix, color] = styleFor(state, kind, group.instances[i], putOut, isNear);
        mesh.setMatrixAt(i, matrix);
        mesh.setColorAt(i, color);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    if (!isNear) return;
    for (const nm of near) {
      const mesh = nm.ref.current;
      const slots = nm.slots.get(cell);
      if (!mesh || !slots) continue;
      for (const [slot, i] of slots) {
        const [matrix, color] = modelStyle(state, nm.part, nm.list[i], putOut);
        mesh.setMatrixAt(slot, matrix);
        mesh.setColorAt(slot, color);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  };

  // What the scene check reads (lib/probe.ts): the house footprints, and for every BURNED cell (not put out) whether
  // any crown or bush is still drawn and whether every trunk is charred, read back from the instanced meshes.
  SCENE_VEGETATION.footprints = data.footprints;
  SCENE_VEGETATION.burnedTrees = () => {
    const out = { burnedCells: 0, cellsWithTrees: 0, leavesStillDrawn: 0, trunksNotCharred: 0, roofsStillDrawn: 0, charredTrunks: 0, putOutRoofsStillDrawn: 0, wallsNotBlackened: 0, wallsBlackenedEarly: 0, houseCellsChecked: 0 };
    const mat = new THREE.Matrix4();
    const col = new THREE.Color();
    const dark = (c: THREE.Color) => [CHAR, SCORCHED].some((d) => Math.abs(c.r - d.r) + Math.abs(c.g - d.g) + Math.abs(c.b - d.b) < 1e-4);
    // Houses (V2 2026-11-15): walls blackened exactly while the cell is BURNING / BURNED (put out too), never before;
    // a put-out house has no roof either.
    for (let cell = 0; cell < info.n * info.n; cell++) {
      const state = stateOf(cell);
      const hit = state === "BURNING" || state === "BURNED";
      for (const [group, kind] of groups) {
        if (kind !== "house" && kind !== "roof") continue;
        const mesh = group.ref.current;
        const ids = group.byCell.get(cell);
        if (!mesh || !ids) continue;
        if (kind === "house") out.houseCellsChecked++;
        for (const i of ids) {
          mesh.getMatrixAt(i, mat);
          const drawn = mat.elements[0] !== 0 || mat.elements[5] !== 0 || mat.elements[10] !== 0;
          if (kind === "roof" && drawn && state === "BURNED" && replay.putOut(cell)) out.putOutRoofsStillDrawn++;
          if (kind !== "house" || !drawn) continue;
          mesh.getColorAt(i, col);
          if (hit && !dark(col)) out.wallsNotBlackened++;
          if (!hit && dark(col)) out.wallsBlackenedEarly++;
        }
      }
    }
    for (let cell = 0; cell < info.n * info.n; cell++) {
      if (stateOf(cell) !== "BURNED" || replay.putOut(cell)) continue;
      out.burnedCells++;
      let trees = false;
      for (const [group, kind] of groups) {
        const mesh = group.ref.current;
        const ids = group.byCell.get(cell);
        if (!mesh || !ids) continue;
        for (const i of ids) {
          mesh.getMatrixAt(i, mat);
          const drawn = mat.elements[0] !== 0 || mat.elements[5] !== 0 || mat.elements[10] !== 0;
          if ((kind === "crown" || kind === "shrub") && drawn) out.leavesStillDrawn++;
          if (kind === "roof" && drawn) out.roofsStillDrawn++;
          if (kind === "trunk") {
            trees = true;
            mesh.getColorAt(i, col);
            // (the mesh keeps colours as 32-bit floats, so compare with a small tolerance)
            const charred = Math.abs(col.r - CHAR.r) + Math.abs(col.g - CHAR.g) + Math.abs(col.b - CHAR.b) < 1e-4;
            if (drawn && !charred) out.trunksNotCharred++;
            else if (drawn) out.charredTrunks++;
          }
        }
      }
      for (const nm of near) {
        const mesh = nm.ref.current;
        const slots = nm.slots.get(cell);
        if (!mesh || !slots || nm.part === "snag") continue;
        for (const [slot] of slots) {
          mesh.getMatrixAt(slot, mat);
          if (mat.elements[0] !== 0 || mat.elements[5] !== 0) out.leavesStillDrawn++;
        }
      }
      if (trees) out.cellsWithTrees++;
    }
    return out;
  };

  /** Pick the cells within nearM of the camera; swap the trees of the cells that changed; refill the model meshes. */
  const pickNear = (camera: THREE.Camera) => {
    const next = new Set<number>();
    const cx = camera.position.x + info.half;
    const cz = camera.position.z + info.half;
    const span = Math.ceil(nearM / info.cell);
    const c0 = Math.floor(cx / info.cell);
    const r0 = Math.floor(cz / info.cell);
    for (let r = Math.max(0, r0 - span); r <= Math.min(info.n - 1, r0 + span); r++) {
      for (let c = Math.max(0, c0 - span); c <= Math.min(info.n - 1, c0 + span); c++) {
        const cell = r * info.n + c;
        const dx = (c + 0.5) * info.cell - cx;
        const dz = (r + 0.5) * info.cell - cz;
        const dy = (info.heights[cell] - info.minElev) * info.exaggeration - camera.position.y;
        if (dx * dx + dy * dy + dz * dz < nearM * nearM) next.add(cell);
      }
    }
    const before = nearCells.current;
    nearCells.current = next;
    for (const cell of before) if (!next.has(cell)) styleCell(cell);
    for (const nm of near) {
      const mesh = nm.ref.current;
      if (!mesh) continue;
      nm.slots.clear();
      let slot = 0;
      for (const cell of next) {
        const ids = nm.byCell.get(cell);
        if (!ids) continue;
        const list: [number, number][] = [];
        for (const i of ids) list.push([slot++, i]);
        nm.slots.set(cell, list);
      }
      mesh.count = slot;
    }
    for (const cell of next) styleCell(cell); // hides their simple trees, styles their model slots
    if (treeShadows) markShadowsDirty();
  };

  useFrame(({ clock, camera }) => {
    applyTreeLod(chunkMeshes, camera); // far chunks: the simple 3D shapes (V6)
    if (nearOn && camera.position.distanceTo(nearAt.current) > NEAR_STEP_M) {
      nearAt.current.copy(camera.position);
      pickNear(camera);
    }
    // Windows glow from dusk to dawn (with a slight flicker of TVs and lamps).
    if (houseMaterial.current) {
      const night = THREE.MathUtils.clamp(-sunHeight(replay.hourAt(replay.frame)) * 4 + 0.3, 0, 1);
      houseMaterial.current.emissiveIntensity = night * (1.6 + 0.1 * Math.sin(clock.elapsedTime * 3));
    }
    if (replay.version === lastVersion.current && !rebuilt.current) return;
    lastVersion.current = replay.version;
    // After a rebuild (new tree budget) every instance is fresh, so restyle ALL cells, not just the changed ones.
    if (replay.changed && !rebuilt.current) replay.changed.forEach(styleCell);
    else for (let cell = 0; cell < info.n * info.n; cell++) styleCell(cell);
    rebuilt.current = false;
    if (treeShadows || houses.byCell.size) markShadowsDirty(); // burned crowns, roofless houses: the cached sun map is redrawn (lib/shadowCache.ts)
  });
  // Models arrived, the budget changed or the radius changed: pick the near cells again on the next frame.
  useEffect(() => {
    nearAt.current.set(Infinity, 0, 0);
    if (!nearOn) {
      const was = nearCells.current;
      nearCells.current = new Set();
      was.forEach(styleCell); // give the simple shapes back
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nearOn, data, nearM]);
  const nearGeometry: Record<string, THREE.BufferGeometry | undefined> = models
    ? { "0": models.pineCrown, "1": models.pineTrunk, "2": models.oakCrown, "3": models.oakTrunk, "4": models.shrub, "5": models.snag, "6": models.snag }
    : {};

  return (
    <group>
      {Object.entries(chunks).map(([k, c]) => (
        <primitive key={k} object={c.group} />
      ))}
      <instancedMesh ref={meshRef(plinths)} args={[geoms.house, undefined, data.plinths.length]} castShadow receiveShadow>
        <meshStandardMaterial roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={meshRef(walls)} args={[geoms.wall, undefined, data.walls.length]} castShadow receiveShadow>
        <meshStandardMaterial roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={meshRef(stubs)} args={[geoms.stubs, undefined, data.stubs.length]} castShadow>
        <meshStandardMaterial roughness={0.9} />
      </instancedMesh>
      <instancedMesh ref={meshRef(houses)} args={[geoms.house, undefined, data.houses.length]} castShadow receiveShadow>
        <meshStandardMaterial ref={houseMaterial} map={facade.map} emissiveMap={facade.glow} emissive="#ffffff" emissiveIntensity={0} roughness={0.85} />
      </instancedMesh>
      <instancedMesh ref={meshRef(flatRoofs)} args={[geoms.flatRoof, undefined, data.flatRoofs.length]} castShadow>
        <meshStandardMaterial roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={meshRef(tiledRoofs)} args={[geoms.tiledRoof, undefined, data.tiledRoofs.length]} castShadow>
        <meshStandardMaterial map={tiles} roughness={0.8} />
      </instancedMesh>
      <instancedMesh ref={meshRef(tanks)} args={[geoms.tank, undefined, data.tanks.length]} castShadow>
        <meshStandardMaterial roughness={0.6} />
      </instancedMesh>
      <instancedMesh ref={meshRef(solars)} args={[geoms.solar, undefined, data.solars.length]} castShadow>
        <meshStandardMaterial roughness={0.3} metalness={0.4} />
      </instancedMesh>
      <instancedMesh ref={meshRef(balconies)} args={[geoms.balcony, undefined, data.balconies.length]} castShadow receiveShadow>
        <meshStandardMaterial roughness={0.9} />
      </instancedMesh>
      {nearOn &&
        near.map((nm, k) => (
          // key: a new mesh when the candidate list changes size (instanced meshes cannot grow)
          <instancedMesh key={`${k}-${nm.list.length}`} ref={nm.ref} args={[nearGeometry[k], undefined, Math.max(1, nm.list.length)]} count={0} castShadow={treeShadows && nm.part !== "shrub"} receiveShadow frustumCulled={false}>
            <meshStandardMaterial vertexColors roughness={0.9} />
          </instancedMesh>
        ))}
    </group>
  );
}
