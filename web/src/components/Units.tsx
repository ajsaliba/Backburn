// Helicopters, crew trucks and drones built from primitives (no model files), moving smoothly
// between sim minutes by interpolating the episode positions. Helicopters fly ~120 m above ground
// with a spinning rotor and a bucket; drones ~70 m; trucks follow the terrain. Off-map units
// (helibase, far dip site) are clamped to the map edge and drawn semi-transparent.

import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { EpisodeUnit } from "../contract";
import { UNIT_COLORS } from "../lib/colors";
import { type Replay, unitPosition } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const SCALE = 3.5; // drawing exaggeration (a 17 m helicopter is invisible on a 3.8 km map)
const ALTITUDE = { heli: 120, crew: 0, drone: 70 } as const;

function Helicopter({ color }: { color: string }) {
  const rotor = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => {
    if (rotor.current) rotor.current.rotation.y += dt * 30;
  });
  return (
    <group scale={SCALE}>
      <mesh castShadow>
        <capsuleGeometry args={[1.4, 4, 4, 8]} />
        <meshStandardMaterial color={color} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.3, 4.8]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.25, 0.45, 5, 6]} />
        <meshStandardMaterial color={color} />
      </mesh>
      <mesh ref={rotor} position={[0, 2, 0]}>
        <boxGeometry args={[13, 0.08, 0.5]} />
        <meshStandardMaterial color="#222" />
      </mesh>
      {/* Bambi bucket on a long line */}
      <mesh position={[0, -6, 0]}>
        <cylinderGeometry args={[0.04, 0.04, 8, 4]} />
        <meshStandardMaterial color="#111" />
      </mesh>
      <mesh position={[0, -10.5, 0]}>
        <cylinderGeometry args={[1.0, 0.7, 1.6, 8]} />
        <meshStandardMaterial color="#d24d2c" />
      </mesh>
    </group>
  );
}

function Truck({ color }: { color: string }) {
  return (
    <group scale={SCALE}>
      <mesh position={[0, 1.4, 0.8]} castShadow>
        <boxGeometry args={[2.4, 2.2, 4.2]} />
        <meshStandardMaterial color={color} />
      </mesh>
      <mesh position={[0, 1.6, -2.1]} castShadow>
        <boxGeometry args={[2.4, 2.6, 1.8]} />
        <meshStandardMaterial color="#ddd" />
      </mesh>
      {[-1.6, 1.6].map((z) => (
        <mesh key={z} position={[0, 0.5, z]} rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.5, 0.5, 2.6, 8]} />
          <meshStandardMaterial color="#111" />
        </mesh>
      ))}
    </group>
  );
}

function Drone({ color }: { color: string }) {
  return (
    <group scale={SCALE}>
      <mesh>
        <boxGeometry args={[1.2, 0.4, 1.2]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.4} />
      </mesh>
      {[0, Math.PI / 2].map((a) => (
        <mesh key={a} rotation={[0, a + Math.PI / 4, 0]}>
          <boxGeometry args={[4, 0.15, 0.25]} />
          <meshStandardMaterial color="#333" />
        </mesh>
      ))}
    </group>
  );
}

interface UnitProps {
  index: number;
  unit: EpisodeUnit;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  showLabels: boolean;
}

function Unit({ index, unit, replay, playhead, info, showLabels }: UnitProps) {
  const group = useRef<THREE.Group>(null);
  const label = useRef<HTMLDivElement>(null);
  const heading = useRef(0);
  const color = UNIT_COLORS[unit.type];
  const edge = info.half * 2;

  useFrame(() => {
    const g = group.current;
    if (!g) return;
    const pos = playhead.current.position;
    const { x, y } = unitPosition(replay.frames, index, pos);
    const cx = Math.min(Math.max(x, 0), edge);
    const cy = Math.min(Math.max(y, 0), edge);
    const offMap = cx !== x || cy !== y;
    const ahead = unitPosition(replay.frames, index, Math.min(pos + 0.5, replay.length - 1));
    if (Math.hypot(ahead.x - x, ahead.y - y) > 0.5) heading.current = Math.atan2(ahead.x - x, ahead.y - y);
    g.position.set(toWorldX(info, cx), groundY(info, cx, cy) + ALTITUDE[unit.type], toWorldZ(info, cy));
    g.rotation.y = heading.current + Math.PI;
    g.visible = true;
    g.scale.setScalar(offMap ? 0.6 : 1);
    if (label.current) {
      const frame = replay.frames[Math.floor(pos)].units[index];
      label.current.textContent = `${frame.id} · ${frame.status}${offMap ? " (off-map)" : ""} · ${frame.order[1]}→${frame.order[0]}`;
    }
  });

  return (
    <group ref={group}>
      {unit.type === "heli" && <Helicopter color={color} />}
      {unit.type === "crew" && <Truck color={color} />}
      {unit.type === "drone" && <Drone color={color} />}
      {showLabels && (
        <Html position={[0, 45, 0]} center distanceFactor={1600} zIndexRange={[10, 0]}>
          <div
            ref={label}
            className="whitespace-nowrap rounded bg-black/70 px-1.5 py-0.5 font-mono text-[10px] text-white"
            style={{ borderLeft: `3px solid ${color}` }}
          />
        </Html>
      )}
    </group>
  );
}

interface Props {
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  showLabels: boolean;
}

export default function Units({ replay, playhead, info, showLabels }: Props) {
  const units = useMemo(() => replay.frames[0].units, [replay]);
  return (
    <group>
      {units.map((u, i) => (
        <Unit key={u.id} index={i} unit={u} replay={replay} playhead={playhead} info={info} showLabels={showLabels} />
      ))}
    </group>
  );
}
