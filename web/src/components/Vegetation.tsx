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
// Houses: stone/plaster walls with a window texture; most have flat concrete roofs, some the
// traditional red-tile hip roof. Their windows light up at night.
//
// When a cell's state changes: BURNING → crowns turn dark red (flames come from Fire.tsx),
// BURNED → crowns and shrubs vanish, trunks stay as charred snags, houses go black,
// FIREBREAK → trees and shrubs are cut (hidden). Only changed cells are updated while playing.

import { useFrame } from "@react-three/fiber";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { mergeGeometries, mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL_STATES, VALUE_WEIGHTS_V1 } from "../contract";
import type { MapFile } from "../lib/data";
import { valueNoise } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { groundY, inFlat, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { sunHeight } from "./Environment";

// True size (REALISM_BRIEF Part C, 2026-10-16: trees and houses are never inflated). Was 1.7.
// Real references: umbrella pine 10–20 m tall, crown 6–12 m · evergreen oak 3–8 m · maquis 1–3 m · houses 10–15 m.
const SIZE = 1.0;
// Trees per cell at canopy 1 = canopy cover × 900 m² / mean crown area (≈ 38 m² at true size). At the old 1.7× each
// crown covered 2.9× more ground, so 8 trees per cell gave the same cover that 24 true-size trees give now.
const TREES_PER_FULL_CELL = 24;
const CEDAR_ABOVE_M = 1500; // cedars grow ~1400–1900 m in the Chouf
const TREE = 10;
const SHRUB = 20;
const BUILT = 50;

type Species = "cedar" | "pine" | "oak";
const SPECIES: Species[] = ["cedar", "pine", "oak"];

interface Instance {
  cell: number;
  matrix: THREE.Matrix4;
  color: THREE.Color;
}

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  maxTrees: number; // quality preset (lib/quality.ts)
  treeShadows: boolean;
}

// ---------- geometry (built once, shared by every instance)

/** A lumpy blob: an icosphere whose vertices are pushed in/out by noise, so crowns look organic. */
/** detail 1 = 80 triangles (detail 2 = 320 made the trees 22 of the 24 M triangles per frame). */
function blob(radius: number, lumpiness: number, seed: number): THREE.BufferGeometry {
  let g: THREE.BufferGeometry = new THREE.IcosahedronGeometry(radius, 1);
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

function makeGeometries() {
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
  const trunk = new THREE.CylinderGeometry(0.22, 0.42, 1, 6);
  trunk.translate(0, 0.5, 0); // base at y = 0, height scaled per species
  const shrub = blob(1.3, 0.3, 2.2);
  shrub.scale(1.3, 0.75, 1.3);
  shrub.translate(0, 0.8, 0);
  const house = new THREE.BoxGeometry(1, 1, 1);
  house.translate(0, 0.5, 0);
  const flatRoof = new THREE.BoxGeometry(1.06, 0.12, 1.06); // concrete slab with a small overhang
  const tiledRoof = new THREE.ConeGeometry(0.78, 0.5, 4, 1);
  tiledRoof.rotateY(Math.PI / 4);
  tiledRoof.translate(0, 0.25, 0);
  return { cedar, pine, oak, trunk, shrub, house, flatRoof, tiledRoof };
}

/** Facade texture: plaster with two rows of windows. The alpha-free emissive copy lights the windows at night. */
function facadeTextures(): { map: THREE.CanvasTexture; glow: THREE.CanvasTexture } {
  const draw = (night: boolean) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = night ? "#000" : "#eeeae2";
    ctx.fillRect(0, 0, 128, 128);
    if (!night) {
      // Faint stone courses.
      ctx.strokeStyle = "rgba(120,110,95,0.18)";
      for (let y = 8; y < 128; y += 12) ctx.strokeRect(-1, y, 130, 0.5);
    }
    const rand = mulberry32(3);
    for (const row of [26, 82]) {
      for (const col of [14, 54, 94]) {
        const lit = rand() < 0.45;
        ctx.fillStyle = night ? (lit ? "#ffcf7a" : "#000") : "#3c4652";
        ctx.fillRect(col, row, 20, 26);
        if (!night) {
          ctx.fillStyle = "#6b5a46"; // wooden shutters
          ctx.fillRect(col - 4, row, 4, 26);
          ctx.fillRect(col + 20, row, 4, 26);
        }
      }
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  };
  return { map: draw(false), glow: draw(true) };
}

// ---------- layout (where every object goes)

function layout(map: MapFile, info: TerrainInfo, maxTrees: number) {
  const rand = mulberry32(42);
  // Thin the forest EVENLY to the budget: keep each tree with probability budget / expected count
  // (a hard cap would fill the northern rows and leave the south of the map bare).
  let expected = 0;
  for (let cell = 0; cell < info.n * info.n; cell++) {
    if (map.layers.landcover[cell] === TREE) expected += map.layers.canopy[cell] * TREES_PER_FULL_CELL + 1;
  }
  const keep = Math.min(1, maxTrees / Math.max(expected, 1));
  const crowns: Record<Species, Instance[]> = { cedar: [], pine: [], oak: [] };
  const trunks: Instance[] = [];
  const shrubs: Instance[] = [];
  const houses: Instance[] = [];
  const flatRoofs: Instance[] = [];
  const tiledRoofs: Instance[] = [];
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const up = new THREE.Vector3(0, 1, 0);
  const pos = new THREE.Vector3();
  const scale = new THREE.Vector3();
  let treeCount = 0;

  /** A random point inside the cell, on the ground (world coordinates). */
  const place = (cell: number) => {
    const r = Math.floor(cell / info.n);
    const c = cell % info.n;
    const x = (c + 0.1 + rand() * 0.8) * info.cell;
    const y = (r + 0.1 + rand() * 0.8) * info.cell;
    return new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y));
  };
  const push = (list: Instance[], cell: number, color: THREE.Color) => list.push({ cell, matrix: m.clone(), color });

  for (let cell = 0; cell < info.n * info.n; cell++) {
    // Keep the staging pad (and any other levelled place) clear.
    if (inFlat(info, ((cell % info.n) + 0.5) * info.cell, (Math.floor(cell / info.n) + 0.5) * info.cell)) continue;
    const lc = map.layers.landcover[cell];
    const canopy = map.layers.canopy[cell];
    if (lc === TREE && treeCount < maxTrees) {
      const cedarZone = map.layers.value[cell] === VALUE_WEIGHTS_V1.cedar || info.heights[cell] > CEDAR_ABOVE_M;
      const count = Math.round(canopy * TREES_PER_FULL_CELL + rand() * 2);
      for (let k = 0; k < count; k++) {
        if (rand() >= keep) continue;
        treeCount++;
        const species: Species = cedarZone ? "cedar" : rand() < 0.6 ? "pine" : "oak";
        const p = place(cell);
        const s = SIZE * (0.7 + rand() * 0.6);
        q.setFromAxisAngle(up, rand() * Math.PI * 2);
        // Trunk height per species: pines have long bare trunks, oaks short ones.
        const trunkH = { cedar: 4.5, pine: 8.5, oak: 4 }[species] * s;
        m.compose(p, q, scale.set(s * 1.1, trunkH, s * 1.1));
        push(trunks, cell, new THREE.Color().setHSL(0.07, 0.3, 0.18 + rand() * 0.08));
        m.compose(p, q, scale.set(s * (0.9 + rand() * 0.2), s * (0.85 + rand() * 0.3), s * (0.9 + rand() * 0.2)));
        const hue = { cedar: 0.36, pine: 0.27, oak: 0.24 }[species] + rand() * 0.04;
        const light = { cedar: 0.15, pine: 0.2, oak: 0.22 }[species] + rand() * 0.07;
        push(crowns[species], cell, new THREE.Color().setHSL(hue, 0.42, light));
      }
    } else if (lc === SHRUB) {
      const count = 5 + Math.floor(rand() * 5); // true-size maquis bushes: more of them
      for (let k = 0; k < count; k++) {
        const s = SIZE * (0.6 + rand() * 0.7);
        q.setFromAxisAngle(up, rand() * Math.PI * 2);
        m.compose(place(cell), q, scale.set(s, s, s));
        push(shrubs, cell, new THREE.Color().setHSL(0.19 + rand() * 0.06, 0.32, 0.2 + rand() * 0.08));
      }
    } else if (lc === BUILT) {
      // 1–3 houses per built cell, aligned to a random street direction.
      const count = 1 + Math.floor(rand() * 2);
      const street = Math.floor(rand() * 4) * (Math.PI / 2) + rand() * 0.4;
      for (let k = 0; k < count; k++) {
        const p = place(cell);
        const w = (8 + rand() * 6) * SIZE; // footprint 8–14 m
        const d = (8 + rand() * 5) * SIZE;
        const h = (rand() < 0.6 ? 6.5 : 9.5) * SIZE; // 2 or 3 storeys
        q.setFromAxisAngle(up, street + (rand() - 0.5) * 0.15);
        p.y -= 1.5; // sink a little so slopes don't show a gap under the house
        m.compose(p, q, scale.set(w, h + 1.5, d));
        const tone = [0.1, 0.11, 0.08][Math.floor(rand() * 3)];
        push(houses, cell, new THREE.Color().setHSL(tone, 0.18 + rand() * 0.15, 0.78 + rand() * 0.12));
        pos.copy(p).setY(p.y + h + 1.5);
        if (rand() < 0.35) {
          m.compose(pos, q, scale.set(w, h * 0.45, d));
          push(tiledRoofs, cell, new THREE.Color().setHSL(0.03, 0.55, 0.38 + rand() * 0.1));
        } else {
          m.compose(pos, q, scale.set(w, 2.5, d)); // 0.3 m concrete slab
          push(flatRoofs, cell, new THREE.Color().setHSL(0.08, 0.05, 0.62 + rand() * 0.12));
        }
      }
    }
  }
  return { crowns, trunks, shrubs, houses, flatRoofs, tiledRoofs };
}

// ---------- per-state restyling

type Kind = "crown" | "trunk" | "shrub" | "house" | "roof";

function useInstanced(instances: Instance[]) {
  const ref = useRef<THREE.InstancedMesh>(null);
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
  }, [instances]);
  return { ref, byCell, instances };
}

const HIDDEN = new THREE.Matrix4().makeScale(0, 0, 0);
const EMBER = new THREE.Color("#6e1a06");
const CHAR = new THREE.Color("#121010");
const SCORCHED = new THREE.Color("#2a2420");

/** Matrix + colour of one instance for a given cell state. */
function styleFor(state: string, kind: Kind, inst: Instance): [THREE.Matrix4, THREE.Color] {
  if (state === "FIREBREAK" && (kind === "crown" || kind === "trunk" || kind === "shrub")) return [HIDDEN, inst.color];
  if (state === "BURNED") {
    if (kind === "crown" || kind === "shrub") return [HIDDEN, inst.color];
    return [inst.matrix, kind === "trunk" ? CHAR : SCORCHED];
  }
  if (state === "BURNING") return [inst.matrix, kind === "trunk" || kind === "house" ? CHAR : EMBER];
  return [inst.matrix, inst.color];
}

export default function Vegetation({ map, info, replay, maxTrees, treeShadows }: Props) {
  const data = useMemo(() => layout(map, info, maxTrees), [map, info, maxTrees]);
  const groups: [ReturnType<typeof useInstanced>, Kind][] = [
    [useInstanced(data.crowns.cedar), "crown"],
    [useInstanced(data.crowns.pine), "crown"],
    [useInstanced(data.crowns.oak), "crown"],
    [useInstanced(data.trunks), "trunk"],
    [useInstanced(data.shrubs), "shrub"],
    [useInstanced(data.houses), "house"],
    [useInstanced(data.flatRoofs), "roof"],
    [useInstanced(data.tiledRoofs), "roof"],
  ];
  const [cedars, pines, oaks, trunks, shrubs, houses, flatRoofs, tiledRoofs] = groups.map(([g]) => g);
  const geoms = useMemo(makeGeometries, []);
  const facade = useMemo(facadeTextures, []);
  const houseMaterial = useRef<THREE.MeshStandardMaterial>(null);
  const lastVersion = useRef(-1);
  const rebuilt = useRef(true);
  useLayoutEffect(() => {
    rebuilt.current = true; // instances were (re)built from `data`
  }, [data]);
  const crownMeshes = { cedar: cedars, pine: pines, oak: oaks };

  /** Restyle all instances of one cell according to its state. */
  const styleCell = (cell: number) => {
    // A smouldering cell (past its flaming time, V5) looks burned: crowns gone, trunks charred.
    const state = replay.smouldering(cell) ? "BURNED" : CELL_STATES[replay.state[cell]];
    for (const [group, kind] of groups) {
      const mesh = group.ref.current;
      const ids = group.byCell.get(cell);
      if (!mesh || !ids) continue;
      for (const i of ids) {
        const [matrix, color] = styleFor(state, kind, group.instances[i]);
        mesh.setMatrixAt(i, matrix);
        mesh.setColorAt(i, color);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  };

  useFrame(({ clock }) => {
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
  });

  return (
    <group>
      {SPECIES.map((s) => (
        <instancedMesh key={s} ref={crownMeshes[s].ref} args={[geoms[s], undefined, data.crowns[s].length]} castShadow={treeShadows} receiveShadow>
          <meshStandardMaterial roughness={0.9} />
        </instancedMesh>
      ))}
      <instancedMesh ref={trunks.ref} args={[geoms.trunk, undefined, data.trunks.length]} castShadow={treeShadows}>
        <meshStandardMaterial roughness={1} />
      </instancedMesh>
      <instancedMesh ref={shrubs.ref} args={[geoms.shrub, undefined, data.shrubs.length]} receiveShadow>
        <meshStandardMaterial roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={houses.ref} args={[geoms.house, undefined, data.houses.length]} castShadow receiveShadow>
        <meshStandardMaterial ref={houseMaterial} map={facade.map} emissiveMap={facade.glow} emissive="#ffffff" emissiveIntensity={0} roughness={0.85} />
      </instancedMesh>
      <instancedMesh ref={flatRoofs.ref} args={[geoms.flatRoof, undefined, data.flatRoofs.length]} castShadow>
        <meshStandardMaterial roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={tiledRoofs.ref} args={[geoms.tiledRoof, undefined, data.tiledRoofs.length]} castShadow>
        <meshStandardMaterial roughness={0.8} flatShading />
      </instancedMesh>
    </group>
  );
}
