// Short-lived visual effects for episode events: helicopter water drops (a falling column of water),
// crew spray (a short jet), spot fires (an ember flash), crews caught (a red pulse).
// A fixed pool of meshes is reused, so nothing is allocated while playing.

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { EpisodeEvent } from "../contract";
import type { Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const POOL = 32;
const DURATION = { drop: 1.6, spray: 0.9, spot: 1.4, caught: 2.5 } as const;
const COLOR = { drop: "#5aa9ff", spray: "#8cc8ff", spot: "#ffb030", caught: "#ff2020" } as const;
type Kind = keyof typeof DURATION;

interface Active {
  kind: Kind;
  x: number;
  y: number;
  start: number;
}

export default function Effects({ replay, playhead, info }: { replay: Replay; playhead: React.MutableRefObject<Playhead>; info: TerrainInfo }) {
  const meshes = useRef<(THREE.Mesh | null)[]>([]);
  const active = useRef<Active[]>([]);
  const lastFrame = useRef(-1);
  const geometry = useMemo(() => new THREE.CylinderGeometry(6, 14, 1, 12, 1, true), []);

  useFrame(({ clock }) => {
    const now = clock.elapsedTime;
    const frame = Math.floor(playhead.current.position);
    if (frame !== lastFrame.current) {
      if (frame === lastFrame.current + 1) {
        for (const e of replay.frames[frame].events as EpisodeEvent[]) {
          if (e.type in DURATION) active.current.push({ kind: e.type as Kind, x: e.x, y: e.y, start: now });
        }
        if (active.current.length > POOL) active.current.splice(0, active.current.length - POOL);
      } else {
        active.current = []; // scrubbed: drop stale effects
      }
      lastFrame.current = frame;
    }
    active.current = active.current.filter((a) => now - a.start < DURATION[a.kind]);
    meshes.current.forEach((mesh, i) => {
      if (!mesh) return;
      const a = active.current[i];
      if (!a) {
        mesh.visible = false;
        return;
      }
      const k = (now - a.start) / DURATION[a.kind];
      const ground = groundY(info, a.x, a.y);
      const mat = mesh.material as THREE.MeshBasicMaterial;
      mesh.visible = true;
      mat.color.set(COLOR[a.kind]);
      mat.opacity = 0.75 * (1 - k);
      if (a.kind === "drop") {
        const height = 110 * (1 - k * 0.6); // water column falling from the bucket
        mesh.scale.set(1 + k, height, 1 + k);
        mesh.position.set(toWorldX(info, a.x), ground + height / 2, toWorldZ(info, a.y));
      } else if (a.kind === "spray") {
        mesh.scale.set(0.35, 18, 0.35);
        mesh.position.set(toWorldX(info, a.x), ground + 9, toWorldZ(info, a.y));
      } else {
        const r = a.kind === "spot" ? 1 + 2 * k : 1 + 4 * k;
        mesh.scale.set(r, 4, r);
        mesh.position.set(toWorldX(info, a.x), ground + 3, toWorldZ(info, a.y));
      }
    });
  });

  return (
    <group>
      {Array.from({ length: POOL }, (_, i) => (
        <mesh key={i} ref={(m) => (meshes.current[i] = m)} geometry={geometry} visible={false}>
          <meshBasicMaterial transparent depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      ))}
    </group>
  );
}
