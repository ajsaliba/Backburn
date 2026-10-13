// Sun, sky, fog and water — driven by the episode's clock, so night looks like night
// (helicopters are grounded then, and the fire glow dominates the scene).

import { useFrame, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const DAY_SKY = new THREE.Color("#9ec5e8");
const DUSK_SKY = new THREE.Color("#e39a6b");
const NIGHT_SKY = new THREE.Color("#0b1022");

/** Sun elevation factor: 1 at noon, 0 at 06:00/18:00, negative at night (matches 18:00–06:00 grounding). */
export const sunHeight = (hour: number) => Math.sin((Math.PI * (hour - 6)) / 12);

export default function Environment({ replay, playhead, info, map }: { replay: Replay; playhead: React.MutableRefObject<Playhead>; info: TerrainInfo; map: MapFile }) {
  const sun = useRef<THREE.DirectionalLight>(null);
  const hemi = useRef<THREE.HemisphereLight>(null);
  const { scene } = useThree();
  const sky = useMemo(() => new THREE.Color(), []);

  // Sea / reservoir plane: only if the window contains water near sea level.
  const water = useMemo(() => {
    const cells = map.layers.landcover.map((lc, i) => (lc === 80 ? info.heights[i] : NaN)).filter((h) => !Number.isNaN(h));
    if (cells.length < 30) return null;
    const level = Math.min(...cells);
    return ((level - info.minElev) * info.exaggeration) + 0.8;
  }, [map, info]);

  useFrame(() => {
    const hour = replay.hourAt(playhead.current.position);
    const h = sunHeight(hour);
    const day = THREE.MathUtils.clamp(h * 2.5, 0, 1);
    const dusk = THREE.MathUtils.clamp(1 - Math.abs(h) * 4, 0, 1);
    sky.copy(NIGHT_SKY).lerp(DAY_SKY, day).lerp(DUSK_SKY, dusk * 0.5);
    scene.background = sky;
    if (scene.fog) (scene.fog as THREE.Fog).color.copy(sky);
    if (sun.current) {
      // Sun moves east → south → west through the day.
      const az = (Math.PI * (hour - 6)) / 12;
      sun.current.position.set(-Math.cos(az) * 3000, Math.max(h, 0.05) * 3000, 1200);
      sun.current.intensity = 0.15 + 2.2 * day;
      sun.current.color.set(dusk > 0.3 ? "#ffc58f" : "#fff6e8");
    }
    if (hemi.current) hemi.current.intensity = 0.12 + 0.55 * day;
  });

  return (
    <>
      <fog attach="fog" args={["#9ec5e8", info.half * 2.2, info.half * 6]} />
      <hemisphereLight ref={hemi} args={["#cfe3ff", "#3a3328", 0.6]} />
      <directionalLight ref={sun} castShadow intensity={2} shadow-mapSize={[2048, 2048]}>
        <orthographicCamera attach="shadow-camera" args={[-2200, 2200, 2200, -2200, 10, 9000]} />
      </directionalLight>
      {water !== null && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, water, 0]}>
          <planeGeometry args={[info.half * 2, info.half * 2]} />
          <meshStandardMaterial color="#2f6fa8" transparent opacity={0.82} roughness={0.15} metalness={0.1} />
        </mesh>
      )}
    </>
  );
}
