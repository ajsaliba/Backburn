// Roads, tracks and footpaths of the real map (OpenStreetMap, D93) drawn as flat ribbons on the terrain.
//
// One mesh per road class (4 draw calls), built once per map. Each polyline is resampled every STEP_M metres so
// the ribbon follows the slope; every vertex sits on the exact height of the terrain mesh (meshGroundY) plus a
// small lift, and polygonOffset pulls it in front of the ground so it never flickers. True size: widths are real
// road widths (lib/roads.ts ROAD_STYLE), so from far away small tracks fade out like they would on a photo.

import { useMemo } from "react";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import { MAJOR, MINOR, PATH, ROAD_STYLE, TRACK, meshGroundY, type RoadPiece } from "../lib/roads";
import { toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const STEP_M = 5; // resampling distance along a road (terrain mesh vertices are 10 m apart)
const LIFT_M = 0.25; // above the mesh, before exaggeration; bigger roads a little higher so they cover crossings
const CLASSES = [PATH, TRACK, MINOR, MAJOR];

/** Polyline resampled to points at most STEP_M apart (keeps every original vertex, so bends stay sharp). */
function resample(p: number[]): number[] {
  const out = [p[0], p[1]];
  for (let k = 2; k < p.length; k += 2) {
    const [x0, y0, x1, y1] = [p[k - 2], p[k - 1], p[k], p[k + 1]];
    const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / STEP_M));
    for (let s = 1; s <= steps; s++) out.push(x0 + ((x1 - x0) * s) / steps, y0 + ((y1 - y0) * s) / steps);
  }
  return out;
}

/** Triangle strip of one class: left/right edge vertices at ± width/2 around every resampled point. */
function ribbon(pieces: RoadPiece[], info: TerrainInfo, width: number, lift: number): THREE.BufferGeometry {
  const positions: number[] = [];
  const index: number[] = [];
  const half = width / 2;
  for (const piece of pieces) {
    const p = resample(piece.p);
    const count = p.length / 2;
    const base = positions.length / 3;
    for (let i = 0; i < count; i++) {
      // Direction = average of the segments before and after (a mitre), so bends have no gaps.
      const a = Math.max(0, i - 1);
      const b = Math.min(count - 1, i + 1);
      let dx = p[2 * b] - p[2 * a];
      let dy = p[2 * b + 1] - p[2 * a + 1];
      const len = Math.hypot(dx, dy) || 1;
      dx /= len;
      dy /= len;
      for (const side of [-1, 1]) {
        const x = p[2 * i] - dy * half * side;
        const y = p[2 * i + 1] + dx * half * side;
        positions.push(toWorldX(info, x), meshGroundY(info, x, y) + lift * info.exaggeration, toWorldZ(info, y));
      }
      if (i > 0) {
        const v = base + 2 * i;
        index.push(v - 2, v, v - 1, v - 1, v, v + 1);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

export default function Roads({ map, info }: { map: MapFile; info: TerrainInfo }) {
  const layers = useMemo(() => {
    const roads = map.roads ?? [];
    return CLASSES.map((c, k) => ({
      c,
      geometry: ribbon(
        roads.filter((r) => r.c === c),
        info,
        ROAD_STYLE[c].width,
        LIFT_M * (1 + k * 0.2),
      ),
    }));
  }, [map, info]);
  if (!map.roads?.length) return null;
  return (
    <group>
      {layers.map(({ c, geometry }, k) => (
        <mesh key={c} geometry={geometry} receiveShadow renderOrder={1}>
          <meshStandardMaterial
            color={ROAD_STYLE[c].color}
            roughness={c === TRACK || c === PATH ? 1 : 0.85}
            side={THREE.DoubleSide}
            polygonOffset
            polygonOffsetFactor={-2 - k}
            polygonOffsetUnits={-2 - k}
          />
        </mesh>
      ))}
    </group>
  );
}
