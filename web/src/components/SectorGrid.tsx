// Debug overlay (PROJECT.md §9 P2): the 8×8 command sectors draped over the terrain, with the
// sectors currently ordered by the commander highlighted per unit type.

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { SECTORS_PER_SIDE } from "../contract";
import { UNIT_COLORS } from "../lib/colors";
import type { Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

export default function SectorGrid({ info, replay, playhead }: { info: TerrainInfo; replay: Replay; playhead: React.MutableRefObject<Playhead> }) {
  const geometry = useMemo(() => {
    const pts: number[] = [];
    const size = info.half * 2;
    const step = (info.n / SECTORS_PER_SIDE) * info.cell; // a sector is window_cells / 8 cells (24 at window 192)
    const lift = 4;
    for (let k = 0; k <= SECTORS_PER_SIDE; k++) {
      const fixed = Math.min(k * step, size - 1);
      for (let s = 0; s < info.n; s++) {
        const a = (s / info.n) * size;
        const b = ((s + 1) / info.n) * size;
        // vertical line x = fixed
        pts.push(toWorldX(info, fixed), groundY(info, fixed, a) + lift, toWorldZ(info, a));
        pts.push(toWorldX(info, fixed), groundY(info, fixed, b) + lift, toWorldZ(info, b));
        // horizontal line y = fixed
        pts.push(toWorldX(info, a), groundY(info, a, fixed) + lift, toWorldZ(info, fixed));
        pts.push(toWorldX(info, b), groundY(info, b, fixed) + lift, toWorldZ(info, fixed));
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return g;
  }, [info]);

  const markers = useRef<(THREE.Mesh | null)[]>([]);
  const units = replay.frames[0].units;
  useFrame(() => {
    const frame = replay.frames[Math.floor(playhead.current.position)];
    frame.units.forEach((u, i) => {
      const m = markers.current[i];
      if (!m) return;
      const sector = u.order[0];
      const cx = ((sector % SECTORS_PER_SIDE) + 0.5) * (info.n / SECTORS_PER_SIDE) * info.cell;
      const cy = (Math.floor(sector / SECTORS_PER_SIDE) + 0.5) * (info.n / SECTORS_PER_SIDE) * info.cell;
      m.position.set(toWorldX(info, cx) + (i - 2.5) * 18, groundY(info, cx, cy) + 60, toWorldZ(info, cy));
    });
  });

  return (
    <group>
      <lineSegments geometry={geometry}>
        <lineBasicMaterial color="#ffffff" transparent opacity={0.35} />
      </lineSegments>
      {units.map((u, i) => (
        <mesh key={u.id} ref={(m) => (markers.current[i] = m)}>
          <octahedronGeometry args={[9, 0]} />
          <meshBasicMaterial color={UNIT_COLORS[u.type]} />
        </mesh>
      ))}
    </group>
  );
}
