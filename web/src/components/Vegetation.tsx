// Instanced low-poly trees, shrubs and village houses (PROJECT.md §9 P0).
//
// The physics stores one average per 30 m cell; here we draw individual objects so it looks like a
// landscape. Tree count per cell comes from the canopy fraction, positions from a seeded PRNG, so
// every load looks identical. One InstancedMesh per object type keeps it to a handful of draw calls.
// When a cell's state changes: BURNING → crowns turn ember-red, BURNED → crowns vanish and trunks go
// black (charred), FIREBREAK → trees are cut (hidden). Only changed cells are updated while playing.

import { useFrame } from "@react-three/fiber";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { CELL_STATES } from "../contract";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { groundY, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const SIZE = 2.2; // drawing exaggeration so 10 m trees are visible on a 3.8 km map
const MAX_TREES = 40000;
const TREE = 10;
const SHRUB = 20;
const BUILT = 50;

interface Instance {
  cell: number;
  matrix: THREE.Matrix4;
  color: THREE.Color;
}

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
}

function layout(map: MapFile, info: TerrainInfo) {
  const rand = mulberry32(42);
  const crowns: Instance[] = [];
  const trunks: Instance[] = [];
  const shrubs: Instance[] = [];
  const houses: Instance[] = [];
  const roofs: Instance[] = [];
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const up = new THREE.Vector3(0, 1, 0);
  const place = (cell: number) => {
    const r = Math.floor(cell / info.n);
    const c = cell % info.n;
    const x = (c + 0.15 + rand() * 0.7) * info.cell;
    const y = (r + 0.15 + rand() * 0.7) * info.cell;
    return new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y));
  };
  for (let cell = 0; cell < info.n * info.n; cell++) {
    const lc = map.layers.landcover[cell];
    const canopy = map.layers.canopy[cell];
    if (lc === TREE && crowns.length < MAX_TREES) {
      const count = Math.round(canopy * 6 + rand() * 1.5);
      for (let k = 0; k < count; k++) {
        const p = place(cell);
        const s = SIZE * (0.75 + rand() * 0.5);
        q.setFromAxisAngle(up, rand() * Math.PI * 2);
        m.compose(p.clone().add(new THREE.Vector3(0, 2 * s, 0)), q, new THREE.Vector3(s, s, s));
        trunks.push({ cell, matrix: m.clone(), color: new THREE.Color("#5b4030") });
        m.compose(p.clone().add(new THREE.Vector3(0, 7.5 * s, 0)), q, new THREE.Vector3(s, s * (0.9 + rand() * 0.4), s));
        crowns.push({ cell, matrix: m.clone(), color: new THREE.Color().setHSL(0.27 + rand() * 0.06, 0.45, 0.2 + rand() * 0.08) });
      }
    } else if (lc === SHRUB) {
      const count = 2 + Math.floor(rand() * 3);
      for (let k = 0; k < count; k++) {
        const s = SIZE * (0.6 + rand() * 0.6);
        m.compose(place(cell).add(new THREE.Vector3(0, s, 0)), q, new THREE.Vector3(s * 1.4, s, s * 1.4));
        shrubs.push({ cell, matrix: m.clone(), color: new THREE.Color().setHSL(0.2 + rand() * 0.05, 0.35, 0.28) });
      }
    } else if (lc === BUILT && rand() < 0.7) {
      const p = place(cell);
      const s = SIZE * (0.8 + rand() * 0.4);
      q.setFromAxisAngle(up, (Math.floor(rand() * 4) * Math.PI) / 2 + rand() * 0.3);
      m.compose(p.clone().add(new THREE.Vector3(0, 3 * s, 0)), q, new THREE.Vector3(s, s, s));
      houses.push({ cell, matrix: m.clone(), color: new THREE.Color().setHSL(0.09, 0.15, 0.82 + rand() * 0.1) });
      m.compose(p.clone().add(new THREE.Vector3(0, 7.5 * s, 0)), q, new THREE.Vector3(s, s, s));
      roofs.push({ cell, matrix: m.clone(), color: new THREE.Color().setHSL(0.02, 0.6, 0.42) });
    }
  }
  return { crowns, trunks, shrubs, houses, roofs };
}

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
  return { ref, byCell };
}

const HIDDEN = new THREE.Matrix4().makeScale(0, 0, 0);
const EMBER = new THREE.Color("#ff4a12");
const CHAR = new THREE.Color("#141110");
const SCORCHED = new THREE.Color("#2a2420");

export default function Vegetation({ map, info, replay }: Props) {
  const data = useMemo(() => layout(map, info), [map, info]);
  const crowns = useInstanced(data.crowns);
  const trunks = useInstanced(data.trunks);
  const shrubs = useInstanced(data.shrubs);
  const houses = useInstanced(data.houses);
  const roofs = useInstanced(data.roofs);
  const lastVersion = useRef(-1);

  const geoms = useMemo(
    () => ({
      crown: new THREE.ConeGeometry(2.6, 9, 6),
      trunk: new THREE.CylinderGeometry(0.35, 0.5, 4, 5),
      shrub: new THREE.IcosahedronGeometry(1.2, 0),
      house: new THREE.BoxGeometry(7, 6, 7),
      roof: new THREE.ConeGeometry(5.6, 3, 4),
    }),
    [],
  );

  /** Restyle all instances of one cell according to its state. */
  const styleCell = (cell: number) => {
    const state = CELL_STATES[replay.state[cell]];
    const apply = (group: ReturnType<typeof useInstanced>, list: Instance[], kind: "crown" | "trunk" | "solid" | "roof") => {
      const mesh = group.ref.current;
      const ids = group.byCell.get(cell);
      if (!mesh || !ids) return;
      for (const i of ids) {
        const inst = list[i];
        let matrix = inst.matrix;
        let color = inst.color;
        if (state === "FIREBREAK" && kind !== "roof" && kind !== "solid") matrix = HIDDEN; // cut down
        else if (state === "BURNED") {
          if (kind === "crown") matrix = HIDDEN;
          else color = kind === "roof" ? SCORCHED : CHAR;
        } else if (state === "BURNING") color = kind === "trunk" ? CHAR : EMBER;
        mesh.setMatrixAt(i, matrix);
        mesh.setColorAt(i, color);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    };
    apply(crowns, data.crowns, "crown");
    apply(trunks, data.trunks, "trunk");
    apply(shrubs, data.shrubs, "crown");
    apply(houses, data.houses, "solid");
    apply(roofs, data.roofs, "roof");
  };

  useFrame(() => {
    if (replay.version === lastVersion.current) return;
    lastVersion.current = replay.version;
    if (replay.changed) replay.changed.forEach(styleCell);
    else for (let cell = 0; cell < info.n * info.n; cell++) styleCell(cell);
  });

  return (
    <group>
      <instancedMesh ref={crowns.ref} args={[geoms.crown, undefined, data.crowns.length]} castShadow>
        <meshLambertMaterial />
      </instancedMesh>
      <instancedMesh ref={trunks.ref} args={[geoms.trunk, undefined, data.trunks.length]}>
        <meshLambertMaterial />
      </instancedMesh>
      <instancedMesh ref={shrubs.ref} args={[geoms.shrub, undefined, data.shrubs.length]}>
        <meshLambertMaterial flatShading />
      </instancedMesh>
      <instancedMesh ref={houses.ref} args={[geoms.house, undefined, data.houses.length]} castShadow>
        <meshLambertMaterial />
      </instancedMesh>
      <instancedMesh ref={roofs.ref} args={[geoms.roof, undefined, data.roofs.length]}>
        <meshLambertMaterial flatShading />
      </instancedMesh>
    </group>
  );
}
