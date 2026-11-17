// The endless world around the episode window: terrain chunks streamed around the camera.
//
// The world is cut into square chunks of CHUNK metres, aligned so the episode window is a whole number of
// chunks (192 cells = 3×3 chunks of 64 cells; drawn in full detail by Terrain.tsx, skipped here). Every other chunk within FAR_RADIUS of
// the point the camera looks at is built on demand — a few ms of work per frame, nearest first, so moving
// around never stalls — and dropped again when the camera moves away. Wherever you fly there is
// ground; the haze (Environment.tsx) hides where the chunks stop.
//
// Each chunk is one mesh: heights from `groundY` (the same function as everything else), normals from
// central differences on a one-vertex border (so lighting matches across chunk seams), and a short "skirt"
// hanging down its edges to hide cracks between detail levels. Three levels, by distance from the point looked at:
// - DETAIL (within the quality preset's `worldDetailM`): drawn exactly like the episode window — 10 m mesh, the
//   window's ground-texture recipe at the same 3.75 m texels, and individual cedars, pines, oaks, shrubs and houses
//   from the same layout code (lib/patch.ts + Vegetation.tsx), so the land around the window is not "low quality".
//   Building one takes a few hundred ms, so it is a generator run a slice per frame (BUILD_BUDGET_MS) while the
//   chunk's cheap version stays on screen; then the two are swapped (never a hole).
// - NEAR (within NEAR_RADIUS): 40 m mesh, vertex colours from `coverAt`, forest clumps.
// - FAR: 160 m mesh, vertex colours.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapControls as MapControlsImpl } from "three-stdlib";
import type { MapFile } from "../lib/data";
import { BUILT, coverAt, SHRUB, TREE } from "../lib/landscape";
import { fbm, hash2 } from "../lib/noise";
import { GROUND_TONE, groundTexture, runAll, TEXELS_PER_CELL, worldPatch } from "../lib/patch";
import type { Replay } from "../lib/replay";
import { MESH_SUB } from "../lib/roads";
import { drawnWaterSites } from "../lib/waterPoints";
import { elevationAt, groundY, inFlat, mapSize, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { sunHeight } from "./Environment";
import { facadeTextures, layout, makeFarGeometries, makeGeometries, roofTileTexture, shadeMaterial } from "./Vegetation";
import { applyTreeLod } from "../lib/treeChunks";
import { markShadowsDirty } from "../lib/shadowCache";
import { groundPatch } from "../lib/groundMaterial";
import { topoPatch } from "../lib/mapMode";

const CHUNK = 1920; // m: 64 cells, a third of the 192-cell window (half of the old 128-cell one)
const CELLS = 64; // 30 m cells per chunk side
const DETAIL_RES = CELLS * MESH_SUB + 1; // vertices per side (10 m spacing, the window's mesh)
const NEAR_RES = 49; // vertices per side (40 m spacing)
const FAR_RES = 13; // (160 m spacing)
const NEAR_RADIUS = 4500; // m from the camera target: fine mesh + trees
const FAR_RADIUS = 15000; // m: beyond this, haze
const BUILD_BUDGET_MS = 6; // chunk building per frame (keeps the frame rate smooth)
const SKIRT_M = 60;
const TREE_SPACING = 24; // m between forest clumps (each clump stands for a group of trees)
const ROCK_RGB = GROUND_TONE[60]; // limestone, as in the window

interface Chunk {
  ground: THREE.Mesh;
  trees: THREE.InstancedMesh | null; // forest clumps (NEAR)
  objects: THREE.InstancedMesh[]; // trees, shrubs, houses (DETAIL)
  texture: THREE.Texture | null; // DETAIL: its own ground texture and material
  res: number;
}

/** Geometries and materials shared by every DETAIL chunk (the same look as Vegetation.tsx). */
interface Kit {
  geoms: ReturnType<typeof makeGeometries>;
  far: ReturnType<typeof makeFarGeometries>; // V6: the simple 3D shapes for far chunks (lib/treeChunks.ts)
  crown: THREE.Material;
  trunk: THREE.Material;
  shrub: THREE.Material;
  shade: THREE.Material; // the soft shadow under each tree
  house: THREE.MeshStandardMaterial;
  flatRoof: THREE.Material;
  tiledRoof: THREE.MeshStandardMaterial;
  rooftop: THREE.Material; // water tanks, solar heaters, balconies (colour per instance)
  facade: ReturnType<typeof facadeTextures>;
}

function makeKit(): Kit {
  const facade = facadeTextures();
  return {
    geoms: makeGeometries(),
    far: makeFarGeometries(),
    crown: new THREE.MeshStandardMaterial({ roughness: 0.9, vertexColors: true }),
    trunk: new THREE.MeshStandardMaterial({ roughness: 1, vertexColors: true, side: THREE.DoubleSide }),
    shrub: new THREE.MeshStandardMaterial({ roughness: 0.95, vertexColors: true }),
    shade: shadeMaterial(),
    house: new THREE.MeshStandardMaterial({ map: facade.map, emissiveMap: facade.glow, emissive: "#ffffff", emissiveIntensity: 0, roughness: 0.85 }),
    flatRoof: new THREE.MeshStandardMaterial({ roughness: 0.95 }),
    tiledRoof: new THREE.MeshStandardMaterial({ roughness: 0.8, map: roofTileTexture() }),
    rooftop: new THREE.MeshStandardMaterial({ roughness: 0.6 }),
    facade,
  };
}

/** Linear-space colour of a WorldCover class (the table is sRGB 0–255). */
const coverColor = (() => {
  const cache = new Map<number, THREE.Color>();
  return (code: number) => {
    let c = cache.get(code);
    if (!c) {
      const rgb = GROUND_TONE[code] ?? [150, 140, 120];
      c = new THREE.Color().setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
      cache.set(code, c);
    }
    return c;
  };
})();
const ROCK = new THREE.Color().setRGB(ROCK_RGB[0] / 255, ROCK_RGB[1] / 255, ROCK_RGB[2] / 255, THREE.SRGBColorSpace);

/** Greyscale grain texture tiled in world space, so coarse chunks don't look like smooth plastic. */
function grainTexture(): THREE.DataTexture {
  const S = 256;
  const data = new Uint8Array(S * S * 4);
  for (let y = 0; y < S; y++) {
    for (let x = 0; x < S; x++) {
      // Tileable: noise on a torus-like wrap is overkill here; mirrored repeat hides the seam.
      const v = 205 + 50 * (0.6 * fbm(x / 9, y / 9, 3) + 0.4 * hash2(x, y)) - 25;
      const i = 4 * (y * S + x);
      data[i] = data[i + 1] = data[i + 2] = Math.min(255, v);
      data[i + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, S, S, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.MirroredRepeatWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

/** A low forest-clump crown: a squashed icosahedron (one per instance). */
function clumpGeometry(): THREE.BufferGeometry {
  const g = new THREE.IcosahedronGeometry(1, 1);
  g.scale(7, 4.5, 7);
  g.translate(0, 4, 0);
  return g;
}

/** The chunk's ground mesh (a generator: yields every few rows). `colored` = vertex colours from the cover (NEAR/FAR);
 * a DETAIL chunk is white and takes its colour from its ground texture, mapped by `uv` over the whole chunk. */
function* chunkGeometry(map: MapFile, info: TerrainInfo, ci: number, cj: number, res: number, colored: boolean): Generator<void, THREE.BufferGeometry> {
  const x0 = ci * CHUNK;
  const y0 = cj * CHUNK;
  const step = CHUNK / (res - 1);
  // Heights on a grid with a one-vertex border (for the normals).
  const R = res + 2;
  const h = new Float32Array(R * R);
  for (let r = 0; r < R; r++) {
    for (let c = 0; c < R; c++) h[r * R + c] = groundY(info, x0 + (c - 1) * step, y0 + (r - 1) * step);
    if (r % 32 === 31) yield;
  }

  const nVerts = res * res + 4 * res; // grid + skirt
  const pos = new Float32Array(nVerts * 3);
  const nor = new Float32Array(nVerts * 3);
  const col = new Float32Array(nVerts * 3);
  const uv = new Float32Array(nVerts * 2);
  const normal = new THREE.Vector3();
  const color = new THREE.Color();
  const ex = info.exaggeration;
  for (let r = 0; r < res; r++) {
    for (let c = 0; c < res; c++) {
      const i = r * res + c;
      const x = x0 + c * step;
      const y = y0 + r * step;
      const hc = h[(r + 1) * R + c + 1];
      const dhdx = (h[(r + 1) * R + c + 2] - h[(r + 1) * R + c]) / (2 * step);
      const dhdy = (h[(r + 2) * R + c + 1] - h[r * R + c + 1]) / (2 * step);
      normal.set(-dhdx, 1, -dhdy).normalize();
      pos.set([toWorldX(info, x), hc, toWorldZ(info, y)], 3 * i);
      nor.set([normal.x, normal.y, normal.z], 3 * i);
      if (!colored) {
        uv.set([c / (res - 1), r / (res - 1)], 2 * i); // texture row = map row (DataTextures are not flipped)
        col.set([1, 1, 1], 3 * i);
        continue;
      }
      uv.set([x / 140, y / 140], 2 * i);
      const slope = Math.hypot(dhdx, dhdy) / ex;
      const elev = hc / ex + info.minElev;
      const code = coverAt(map, info, x, y, elev, slope);
      // Same tone recipe as the window's ground texture (Terrain.tsx): patches, darker forest floor.
      const shade = 0.86 + 0.28 * fbm(x / 90, y / 90, 3);
      color.copy(coverColor(code)).multiplyScalar(shade);
      const rock = Math.min(1, Math.max(0, (slope - 0.45) / 0.5));
      color.lerp(ROCK, rock);
      col.set([color.r, color.g, color.b], 3 * i);
    }
    if (r % 32 === 31) yield;
  }
  // Skirt: a copy of each edge vertex, SKIRT_M lower.
  const edges: number[][] = [[], [], [], []];
  for (let k = 0; k < res; k++) {
    edges[0].push(k); // north row
    edges[1].push(k * res + res - 1); // east column
    edges[2].push((res - 1) * res + (res - 1 - k)); // south row, reversed
    edges[3].push((res - 1 - k) * res); // west column, reversed
  }
  const index: number[] = [];
  for (let r = 0; r < res - 1; r++) {
    for (let c = 0; c < res - 1; c++) {
      const a = r * res + c;
      index.push(a, a + res, a + 1, a + 1, a + res, a + res + 1);
    }
  }
  let next = res * res;
  for (const edge of edges) {
    const start = next;
    for (const v of edge) {
      pos.set([pos[3 * v], pos[3 * v + 1] - SKIRT_M, pos[3 * v + 2]], 3 * next);
      nor.set([nor[3 * v], nor[3 * v + 1], nor[3 * v + 2]], 3 * next);
      col.set([col[3 * v], col[3 * v + 1], col[3 * v + 2]], 3 * next); // drawn like the ground above it: no dark wall (V2c)
      uv.set([uv[2 * v], uv[2 * v + 1]], 2 * next);
      next++;
    }
    for (let k = 0; k < res - 1; k++) index.push(edge[k], start + k, edge[k + 1], edge[k + 1], start + k, start + k + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.setIndex(index);
  g.computeBoundingSphere();
  return g;
}

/** A NEAR or FAR chunk, built in one go (cheap). */
function buildChunk(map: MapFile, info: TerrainInfo, ci: number, cj: number, res: number, material: THREE.Material, treeGeo: THREE.BufferGeometry, treeMat: THREE.Material): Chunk {
  const ground = new THREE.Mesh(runAll(chunkGeometry(map, info, ci, cj, res, true)), material);
  ground.receiveShadow = true;
  ground.matrixAutoUpdate = false;
  const trees = res === NEAR_RES ? buildTrees(map, info, ci * CHUNK, cj * CHUNK, treeGeo, treeMat) : null;
  return { ground, trees, objects: [], texture: null, res };
}

/** An instanced mesh of one kind of object (null if the chunk has none). */
function instanced(list: { matrix: THREE.Matrix4; color: THREE.Color }[], geo: THREE.BufferGeometry, mat: THREE.Material, shadows: boolean, far?: THREE.BufferGeometry): THREE.InstancedMesh | null {
  if (!list.length) return null;
  const mesh = new THREE.InstancedMesh(geo, mat, list.length);
  if (far) mesh.userData.lod = { near: geo, far }; // V6: far shape beyond FAR_TREE_M (lib/treeChunks.ts)
  list.forEach((inst, i) => {
    mesh.setMatrixAt(i, inst.matrix);
    mesh.setColorAt(i, inst.color);
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.computeBoundingSphere();
  mesh.castShadow = shadows;
  mesh.receiveShadow = true;
  mesh.matrixAutoUpdate = false;
  return mesh;
}

/**
 * A DETAIL chunk, drawn like the episode window (see header). A generator: the caller runs it a slice per frame.
 * The patch has a 1-cell border, so the ground texture's noise-shifted cover lookups (±20 m) never clamp at a seam.
 */
function* buildDetail(map: MapFile, info: TerrainInfo, ci: number, cj: number, kit: Kit, maxTrees: number, treeShadows: boolean): Generator<void, Chunk> {
  const x0 = ci * CHUNK;
  const y0 = cj * CHUNK;
  const patch = worldPatch(map, info, x0 - info.cell, y0 - info.cell, CELLS + 2);
  yield;
  const geometry = yield* chunkGeometry(map, info, ci, cj, DETAIL_RES, false);
  const texture = yield* groundTexture(patch, x0, y0, CHUNK, CELLS * TEXELS_PER_CELL, info);
  const groundMat = new THREE.MeshStandardMaterial({ map: texture, roughness: 0.97, metalness: 0, side: THREE.DoubleSide });
  groundMat.onBeforeCompile = (shader) => {
    groundPatch(shader, texture.userData.control); // the same materials as the window (lib/groundMaterial.ts)
    topoPatch(shader); // 2D map mode (D130)
  };
  groundMat.customProgramCacheKey = () => "detail-ground-topo-materials";
  const ground = new THREE.Mesh(geometry, groundMat);
  ground.receiveShadow = true;
  ground.matrixAutoUpdate = false;
  yield;
  const data = layout(patch, info, maxTrees, null, 1, Math.imul(ci + 7919, 31) ^ (cj + 104729), drawnWaterSites(map));
  yield;
  const { geoms, far } = kit;
  const objects = [
    instanced(data.crowns.cedar, geoms.cedar, kit.crown, treeShadows, far.cedar),
    instanced(data.crowns.pine, geoms.pine, kit.crown, treeShadows, far.pine),
    instanced(data.crowns.aleppo, geoms.aleppo, kit.crown, treeShadows, far.aleppo),
    instanced(data.crowns.oak, geoms.oak, kit.crown, treeShadows, far.oak),
    instanced(data.shades, geoms.shade, kit.shade, false, far.shade),
    instanced(data.plinths, geoms.house, kit.flatRoof, true),
    instanced(data.walls, geoms.wall, kit.flatRoof, true),
    instanced(data.stubs, geoms.stubs, kit.flatRoof, true),
    instanced(data.trunks, geoms.trunk, kit.trunk, treeShadows, far.trunk),
    instanced(data.shrubs, geoms.shrub, kit.shrub, false, far.shrub),
    instanced(data.houses, geoms.house, kit.house, true),
    instanced(data.flatRoofs, geoms.flatRoof, kit.flatRoof, true),
    instanced(data.tiledRoofs, geoms.tiledRoof, kit.tiledRoof, true),
    instanced(data.tanks, geoms.tank, kit.rooftop, true),
    instanced(data.solars, geoms.solar, kit.rooftop, true),
    instanced(data.balconies, geoms.balcony, kit.rooftop, true),
  ].filter((m): m is THREE.InstancedMesh => m !== null);
  return { ground, trees: null, objects, texture, res: DETAIL_RES };
}

/** Forest clumps on a jittered grid wherever the cover is forest (and a few in maquis / villages). */
function buildTrees(map: MapFile, info: TerrainInfo, x0: number, y0: number, geo: THREE.BufferGeometry, mat: THREE.Material): THREE.InstancedMesh {
  const rand = mulberry32(Math.imul(x0 + 7919, 31) ^ (y0 + 104729));
  const per = Math.floor(CHUNK / TREE_SPACING);
  const matrices: THREE.Matrix4[] = [];
  const colors: THREE.Color[] = [];
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const s = new THREE.Vector3();
  const p = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  for (let r = 0; r < per; r++) {
    for (let c = 0; c < per; c++) {
      const x = x0 + (c + rand()) * TREE_SPACING;
      const y = y0 + (r + rand()) * TREE_SPACING;
      if (inFlat(info, x, y)) continue; // no trees in the reservoir or on the helibase apron
      const e = elevationAt(info, x, y);
      const ex = elevationAt(info, x + 15, y);
      const ey = elevationAt(info, x, y + 15);
      const slope = Math.hypot(ex - e, ey - e) / 15;
      const code = coverAt(map, info, x, y, e, slope);
      const chance = code === TREE ? 0.92 : code === SHRUB ? 0.22 : code === BUILT ? 0.08 : 0;
      if (rand() >= chance) continue;
      const size = (code === TREE ? 0.85 + 0.6 * rand() : 0.45 + 0.3 * rand()) * 1.5;
      p.set(toWorldX(info, x), groundY(info, x, y) - 1, toWorldZ(info, y));
      q.setFromAxisAngle(up, rand() * Math.PI * 2);
      s.set(size, size * (0.8 + 0.4 * rand()), size);
      matrices.push(m.compose(p, q, s).clone());
      const g = 0.75 + 0.4 * rand();
      colors.push(new THREE.Color().setRGB(0.07 * g, 0.13 * g, 0.05 * g));
    }
  }
  const mesh = new THREE.InstancedMesh(geo, mat, Math.max(1, matrices.length));
  mesh.count = matrices.length;
  matrices.forEach((mm, i) => {
    mesh.setMatrixAt(i, mm);
    mesh.setColorAt(i, colors[i]);
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.computeBoundingSphere();
  mesh.castShadow = false;
  mesh.receiveShadow = true;
  return mesh;
}

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  trees?: boolean; // forest clumps of NEAR chunks (quality preset: hidden on Low)
  vegetation?: boolean; // trees, shrubs and houses of DETAIL chunks (the Display menu's vegetation switch)
  detailM: number; // DETAIL radius (quality preset worldDetailM), 0 = no DETAIL chunks
  detailTrees: number; // tree budget per DETAIL chunk (quality preset)
  treeShadows: boolean;
}

export default function World({ map, info, replay, trees = true, vegetation = true, detailM, detailTrees, treeShadows }: Props) {
  const group = useRef<THREE.Group>(null);
  const showTrees = useRef(trees); // quality preset: forest clumps are hidden on Low (lib/quality.ts)
  showTrees.current = trees;
  const showObjects = useRef(vegetation);
  showObjects.current = vegetation;
  const controls = useThree((s) => s.controls) as unknown as MapControlsImpl | null;
  const material = useMemo(() => {
    const m = new THREE.MeshStandardMaterial({ vertexColors: true, map: grainTexture(), roughness: 0.97, metalness: 0, side: THREE.DoubleSide });
    m.onBeforeCompile = topoPatch; // 2D map mode (D130)
    m.customProgramCacheKey = () => "coarse-ground-topo";
    return m;
  }, []);
  const treeGeo = useMemo(clumpGeometry, []);
  const treeMat = useMemo(() => new THREE.MeshStandardMaterial({ roughness: 0.9, flatShading: true }), []);
  const kit = useMemo(makeKit, []);
  // Rebuilt when the relief or the quality preset changes.
  const chunks = useMemo(() => new Map<string, Chunk>(), [map, info, detailM, detailTrees, treeShadows]);
  const wanted = useRef<{ key: string; i: number; j: number; res: number }[]>([]);
  const job = useRef<{ key: string; gen: Generator<void, Chunk> } | null>(null); // the DETAIL chunk being built
  const centre = useRef("");
  const windowChunks = mapSize(info) / CHUNK; // 3 at window 192

  const drop = (key: string) => {
    const c = chunks.get(key);
    if (!c) return;
    markShadowsDirty();
    group.current?.remove(c.ground);
    c.ground.geometry.dispose();
    if (c.texture) {
      (c.texture.userData.control as THREE.Texture | undefined)?.dispose();
      c.texture.dispose();
      (c.ground.material as THREE.Material).dispose();
    }
    if (c.trees) {
      group.current?.remove(c.trees);
      c.trees.dispose();
    }
    for (const m of c.objects) {
      group.current?.remove(m);
      m.dispose();
    }
    chunks.delete(key);
  };

  /** Show a chunk, replacing what was there under the same key. */
  const show = (key: string, c: Chunk) => {
    drop(key);
    group.current?.add(c.ground);
    if (c.trees) {
      c.trees.visible = showTrees.current;
      group.current?.add(c.trees);
    }
    for (const m of c.objects) {
      m.visible = showObjects.current;
      group.current?.add(m);
    }
    chunks.set(key, c);
    markShadowsDirty(); // a new land chunk casts shadows
  };

  useEffect(() => {
    chunks.forEach((c) => {
      if (c.trees) c.trees.visible = trees;
      for (const m of c.objects) m.visible = vegetation;
    });
  }, [chunks, trees, vegetation]);

  useEffect(() => {
    centre.current = ""; // force a new wanted-list for the new map / relief / preset
    job.current = null;
    return () => [...chunks.keys()].forEach(drop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chunks]);
  useEffect(
    () => () => {
      material.map?.dispose();
      material.dispose();
      treeGeo.dispose();
      treeMat.dispose();
      Object.values(kit.geoms).forEach((g) => g.dispose());
      [kit.crown, kit.trunk, kit.shrub, kit.house, kit.flatRoof, kit.tiledRoof].forEach((m) => m.dispose());
      kit.facade.map.dispose();
      kit.facade.glow.dispose();
      kit.tiledRoof.map?.dispose();
    },
    [material, treeGeo, treeMat, kit],
  );

  useFrame(({ clock, camera }) => {
    if (!group.current) return;
    chunks.forEach((c) => applyTreeLod(c.objects, camera)); // V6: far chunks draw the simple 3D shapes
    // Village windows glow from dusk to dawn, as in the window (Vegetation.tsx).
    const night = THREE.MathUtils.clamp(-sunHeight(replay.hourAt(replay.frame)) * 4 + 0.3, 0, 1);
    kit.house.emissiveIntensity = night * (1.6 + 0.1 * Math.sin(clock.elapsedTime * 3));
    const tx = (controls?.target.x ?? 0) + info.half;
    const ty = (controls?.target.z ?? 0) + info.half;
    const ci = Math.floor(tx / CHUNK);
    const cj = Math.floor(ty / CHUNK);
    const key = `${ci},${cj}`;
    if (key !== centre.current) {
      // The camera moved into another chunk: list the chunks we want, nearest first.
      centre.current = key;
      const span = Math.ceil(FAR_RADIUS / CHUNK);
      const list: typeof wanted.current = [];
      for (let j = cj - span; j <= cj + span; j++) {
        for (let i = ci - span; i <= ci + span; i++) {
          if (i >= 0 && i < windowChunks && j >= 0 && j < windowChunks) continue; // the window itself
          const d = Math.hypot((i + 0.5) * CHUNK - tx, (j + 0.5) * CHUNK - ty);
          if (d > FAR_RADIUS) continue;
          // DETAIL by the distance to the chunk's nearest point: a chunk you look into is detailed even if its centre is far.
          const edge = Math.hypot(Math.max(i * CHUNK - tx, 0, tx - (i + 1) * CHUNK), Math.max(j * CHUNK - ty, 0, ty - (j + 1) * CHUNK));
          list.push({ key: `${i},${j}`, i, j, res: edge < detailM ? DETAIL_RES : d < NEAR_RADIUS ? NEAR_RES : FAR_RES });
        }
      }
      list.sort((a, b) => Math.hypot(a.i - ci, a.j - cj) - Math.hypot(b.i - ci, b.j - cj));
      wanted.current = list;
      const keep = new Set(list.map((w) => w.key));
      for (const k of [...chunks.keys()]) if (!keep.has(k)) drop(k);
      // A DETAIL chunk being built that is no longer wanted at DETAIL: abandon it.
      if (job.current && list.find((w) => w.key === job.current?.key)?.res !== DETAIL_RES) job.current = null;
    }
    const start = performance.now();
    const busy = () => performance.now() - start > BUILD_BUDGET_MS;
    // 1) Cheap chunks first, so there is ground everywhere: NEAR/FAR as wanted, and a NEAR stand-in for a
    //    DETAIL chunk until its DETAIL version is ready.
    for (const w of wanted.current) {
      if (busy()) return;
      const have = chunks.get(w.key);
      if (w.res === DETAIL_RES ? have && have.res !== FAR_RES : have?.res === w.res) continue;
      show(w.key, buildChunk(map, info, w.i, w.j, w.res === DETAIL_RES ? NEAR_RES : w.res, material, treeGeo, treeMat));
    }
    // 2) Then the nearest DETAIL chunk still missing, a slice at a time.
    if (!job.current) {
      const next = wanted.current.find((w) => w.res === DETAIL_RES && chunks.get(w.key)?.res !== DETAIL_RES);
      if (!next) return;
      job.current = { key: next.key, gen: buildDetail(map, info, next.i, next.j, kit, detailTrees, treeShadows) };
    }
    while (!busy()) {
      const step = job.current.gen.next();
      if (step.done) {
        show(job.current.key, step.value);
        job.current = null;
        return;
      }
    }
  });

  return <group ref={group} />;
}
