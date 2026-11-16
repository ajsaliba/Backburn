// Live setup (V5, D197): where the user placed the ignition: a ring on the ground that breathes and a thin column of
// light, so it reads from any distance. Reads `bus.mark` every frame (no React render); hidden when there is none.

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import type { CameraBus } from "../lib/camera";

const RING_M = 22; // ring radius (m): a little under a cell
const BEAM_M = 140; // column height (m)

export default function IgnitionMarker({ bus }: { bus: CameraBus }) {
  const group = useRef<THREE.Group>(null);
  const ring = useRef<THREE.Mesh>(null);
  const beam = useRef<THREE.Group>(null);
  useFrame(({ clock, camera }) => {
    const g = group.current;
    if (!g) return;
    const at = bus.mark;
    g.visible = !!at;
    if (!at) return;
    g.position.copy(at);
    const t = clock.elapsedTime;
    // Never smaller than ~2.5 % of the camera distance (a constant-size mark from far away, true size close up).
    const far = Math.max(1, (camera.position.distanceTo(at) * 0.025) / RING_M);
    const k = far * (1 + 0.12 * Math.sin(t * 3)); // breathes slowly
    ring.current?.scale.set(k, k, 1);
    if (beam.current) beam.current.scale.set(far, far, far);
  });
  return (
    <group ref={group} visible={false}>
      <mesh ref={ring} rotation-x={-Math.PI / 2} position-y={1.5} renderOrder={5}>
        <ringGeometry args={[RING_M * 0.82, RING_M, 48]} />
        <meshBasicMaterial color="#ff8a2a" transparent opacity={0.95} depthWrite={false} toneMapped={false} />
      </mesh>
      <group ref={beam}>
        <mesh position-y={BEAM_M / 2} renderOrder={5}>
          <cylinderGeometry args={[0.8, 0.8, BEAM_M, 8, 1, true]} />
          <meshBasicMaterial color="#ffb060" transparent opacity={0.55} depthWrite={false} toneMapped={false} />
        </mesh>
      </group>
    </group>
  );
}
