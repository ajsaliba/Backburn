// The endless world around the episode window: terrain chunks streamed around the camera.
//
// The world is cut into square chunks of CHUNK metres, aligned so the 3.84 km window is exactly 2×2
// chunks (drawn in full detail by Terrain.tsx, skipped here). Every other chunk within FAR_RADIUS of
// the point the camera looks at is built on demand — a few ms of work per frame, nearest first, so moving
// around never stalls — and dropped again when the camera moves away. Wherever you fly there is
// ground; the haze (Environment.tsx) hides where the chunks stop.
//
// Each chunk is one mesh: heights from `groundY` (the same function as everything else), normals from
// central differences on a one-vertex border (so lighting matches across chunk seams), vertex colours
// from `coverAt`, and a short "skirt" hanging down its edges to hide cracks between detail levels.
// Close chunks are finer (NEAR_RES) and carry forest clumps; far ones are coarse (FAR_RES).

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapControls as MapControlsImpl } from "three-stdlib";
import { LANDCOVER_RGB } from "../lib/colors";
import type { MapFile } from "../lib/data";
import { BUILT, coverAt, SHRUB, TREE } from "../lib/landscape";
import { fbm, hash2 } from "../lib/noise";
import { elevationAt, groundY, inFlat, mapSize, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const CHUNK = 1920; // m: half the window width
const NEAR_RES = 49; // vertices per side (40 m spacing)
const FAR_RES = 13; // (160 m spacing)
const NEAR_RADIUS = 4500; // m from the camera target: fine mesh + trees
const FAR_RADIUS = 15000; // m: beyond this, haze
const BUILD_BUDGET_MS = 6; // chunk building per frame (keeps the frame rate smooth)
const SKIRT_M = 60;
const TREE_SPACING = 24; // m between forest clumps (each clump stands for a group of trees)
const ROCK_RGB: [number, number, number] = [138, 128, 116];

interface Chunk {
  ground: THREE.Mesh;
  trees: THREE.InstancedMesh | null;
  res: number;
}

/** Linear-space colour of a WorldCover class (the table is sRGB 0–255). */
const coverColor = (() => {
  const cache = new Map<number, THREE.Color>();
  return (code: number) => {
    let c = cache.get(code);
    if (!c) {
      const rgb = LANDCOVER_RGB[code] ?? [150, 140, 120];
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

function buildChunk(map: MapFile, info: TerrainInfo, ci: number, cj: number, res: number, material: THREE.Material, treeGeo: THREE.BufferGeometry, treeMat: THREE.Material): Chunk {
  const x0 = ci * CHUNK;
  const y0 = cj * CHUNK;
  const step = CHUNK / (res - 1);
  // Heights on a grid with a one-vertex border (for the normals).
  const R = res + 2;
  const h = new Float32Array(R * R);
  for (let r = 0; r < R; r++) for (let c = 0; c < R; c++) h[r * R + c] = groundY(info, x0 + (c - 1) * step, y0 + (r - 1) * step);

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
      uv.set([x / 140, y / 140], 2 * i);
      const slope = Math.hypot(dhdx, dhdy) / ex;
      const elev = hc / ex + info.minElev;
      const code = coverAt(map, info, x, y, elev, slope);
      // Same tone recipe as the window's ground texture (Terrain.tsx): patches, darker forest floor.
      let shade = 0.82 + 0.36 * fbm(x / 90, y / 90, 3);
      if (code === TREE) shade *= 0.78;
      color.copy(coverColor(code)).multiplyScalar(shade * 1.08);
      const rock = Math.min(1, Math.max(0, (slope - 0.45) / 0.5));
      color.lerp(ROCK, rock);
      col.set([color.r, color.g, color.b], 3 * i);
    }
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
      col.set([col[3 * v] * 0.7, col[3 * v + 1] * 0.7, col[3 * v + 2] * 0.7], 3 * next);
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
  const ground = new THREE.Mesh(g, material);
  ground.receiveShadow = true;
  ground.matrixAutoUpdate = false;

  let trees: THREE.InstancedMesh | null = null;
  if (res === NEAR_RES) trees = buildTrees(map, info, x0, y0, treeGeo, treeMat);
  return { ground, trees, res };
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

export default function World({ map, info, trees = true }: { map: MapFile; info: TerrainInfo; trees?: boolean }) {
  const group = useRef<THREE.Group>(null);
  const showTrees = useRef(trees); // quality preset: forest clumps are hidden on Low (lib/quality.ts)
  showTrees.current = trees;
  const controls = useThree((s) => s.controls) as unknown as MapControlsImpl | null;
  const material = useMemo(() => new THREE.MeshStandardMaterial({ vertexColors: true, map: grainTexture(), roughness: 0.97, metalness: 0, side: THREE.DoubleSide }), []);
  const treeGeo = useMemo(clumpGeometry, []);
  const treeMat = useMemo(() => new THREE.MeshStandardMaterial({ roughness: 0.9, flatShading: true }), []);
  const chunks = useMemo(() => new Map<string, Chunk>(), [map, info]); // rebuilt when relief changes
  const wanted = useRef<{ key: string; i: number; j: number; res: number }[]>([]);
  const centre = useRef("");
  const windowChunks = mapSize(info) / CHUNK; // 2

  const drop = (key: string) => {
    const c = chunks.get(key);
    if (!c) return;
    group.current?.remove(c.ground);
    c.ground.geometry.dispose();
    if (c.trees) {
      group.current?.remove(c.trees);
      c.trees.dispose();
    }
    chunks.delete(key);
  };

  useEffect(() => {
    chunks.forEach((c) => {
      if (c.trees) c.trees.visible = trees;
    });
  }, [chunks, trees]);

  useEffect(() => {
    centre.current = ""; // force a new wanted-list for the new map / relief
    return () => [...chunks.keys()].forEach(drop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chunks]);
  useEffect(
    () => () => {
      material.map?.dispose();
      material.dispose();
      treeGeo.dispose();
      treeMat.dispose();
    },
    [material, treeGeo, treeMat],
  );

  useFrame(() => {
    if (!group.current) return;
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
          list.push({ key: `${i},${j}`, i, j, res: d < NEAR_RADIUS ? NEAR_RES : FAR_RES });
        }
      }
      list.sort((a, b) => Math.hypot(a.i - ci, a.j - cj) - Math.hypot(b.i - ci, b.j - cj));
      wanted.current = list;
      const keep = new Set(list.map((w) => w.key));
      for (const k of [...chunks.keys()]) if (!keep.has(k)) drop(k);
    }
    // Build (or re-detail) the nearest missing chunks, within the per-frame time budget.
    const start = performance.now();
    for (const w of wanted.current) {
      if (performance.now() - start > BUILD_BUDGET_MS) break;
      const have = chunks.get(w.key);
      if (have && have.res === w.res) continue;
      if (have) drop(w.key);
      const c = buildChunk(map, info, w.i, w.j, w.res, material, treeGeo, treeMat);
      group.current.add(c.ground);
      if (c.trees) {
        c.trees.visible = showTrees.current;
        group.current.add(c.trees);
      }
      chunks.set(w.key, c);
    }
  });

  return <group ref={group} />;
}
