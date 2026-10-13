// Where the units come from and where they get their water (PROJECT.md §5.4), drawn in the world:
//
// - Reservoir (dip site): the lake the helicopters fill their Bambi buckets from. Usually outside
//   the episode window (scenario dip_distance_km); it sits in a basin carved by lib/terrain.ts. Rings
//   ripple on the water while a helicopter is filling there.
// - Helibase: concrete apron, two helipads, hangar, fuel tanks and a windsock. Helicopters take off
//   from here, refuel here, and stay on the pads at night.
// - Staging area / incident command post (ICP): where engines and drones wait and drones swap batteries.
// - Water points: where engines refill their tank — hydrants/tanks at the village edges and lake
//   shores (the sim parks them on cells a truck can actually reach).
//
// Positions come from the map file's meta (written by the env for this episode). Real sizes; the
// labels say what each place is.

import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import { fbm } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { type Flat, groundY, lakeSurfaceY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const WATER_POINT_SCALE = 2.2; // tanks are ~5 m: drawn larger so they read from a few hundred metres

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  showLabels: boolean;
}

function PlaceLabel({ text, sub, y }: { text: string; sub?: string; y: number }) {
  return (
    <group position={[0, y, 0]}>
      <Html center zIndexRange={[9, 0]} style={{ pointerEvents: "none" }}>
        <div className="place-label">
          <span>{text}</span>
          {sub && <span className="place-label-sub">{sub}</span>}
        </div>
      </Html>
    </group>
  );
}

/** A helipad marking: white "H" in a circle on dark asphalt (drawn once to a canvas). */
function helipadTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d")!;
  g.fillStyle = "#3a3d40";
  g.fillRect(0, 0, 256, 256);
  g.strokeStyle = "#f2f2f2";
  g.lineWidth = 12;
  g.beginPath();
  g.arc(128, 128, 104, 0, Math.PI * 2);
  g.stroke();
  g.fillStyle = "#f2f2f2";
  g.font = "bold 150px sans-serif";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText("H", 128, 136);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function Helibase({ info, x, y, showLabels }: { info: TerrainInfo; x: number; y: number; showLabels: boolean }) {
  const pad = useMemo(helipadTexture, []);
  const sock = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (sock.current) sock.current.rotation.z = -1.2 + 0.08 * Math.sin(clock.elapsedTime * 3); // flapping
  });
  const g = groundY(info, x, y);
  return (
    <group position={[toWorldX(info, x), g, toWorldZ(info, y)]}>
      <mesh position={[0, -0.6, 0]} receiveShadow>
        <boxGeometry args={[220, 2, 140]} />
        <meshStandardMaterial color="#8f8e88" roughness={0.95} />
      </mesh>
      {[-45, 45].map((dx) => (
        <mesh key={dx} position={[dx, 0.45, 15]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <circleGeometry args={[16, 48]} />
          <meshStandardMaterial map={pad} roughness={0.9} />
        </mesh>
      ))}
      {/* hangar: walls + half-cylinder roof */}
      <group position={[-60, 0, -45]}>
        <mesh position={[0, 5, 0]} castShadow receiveShadow>
          <boxGeometry args={[40, 10, 26]} />
          <meshStandardMaterial color="#c9c4b8" roughness={0.8} />
        </mesh>
        <mesh position={[0, 10, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
          <cylinderGeometry args={[13, 13, 40, 24, 1, false, 0, Math.PI]} />
          <meshStandardMaterial color="#6f7b84" roughness={0.5} metalness={0.4} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0, 4.5, 13.05]}>
          <boxGeometry args={[30, 9, 0.2]} />
          <meshStandardMaterial color="#2d3136" />
        </mesh>
      </group>
      {/* fuel tanks */}
      {[0, 9].map((dx) => (
        <group key={dx} position={[60 + dx, 0, -45]}>
          <mesh position={[0, 2.5, 0]} castShadow>
            <cylinderGeometry args={[3.5, 3.5, 5, 20]} />
            <meshStandardMaterial color="#e9e9e4" roughness={0.5} />
          </mesh>
          <mesh position={[0, 3.6, 0]}>
            <cylinderGeometry args={[3.52, 3.52, 0.6, 20]} />
            <meshStandardMaterial color="#c0161f" />
          </mesh>
        </group>
      ))}
      {/* windsock */}
      <group position={[95, 0, 55]}>
        <mesh position={[0, 4, 0]}>
          <cylinderGeometry args={[0.12, 0.15, 8, 6]} />
          <meshStandardMaterial color="#d8d8d8" metalness={0.5} />
        </mesh>
        <group ref={sock} position={[0, 7.8, 0]}>
          <mesh position={[0, 1.6, 0]}>
            <coneGeometry args={[0.6, 3.2, 10, 1, true]} />
            <meshStandardMaterial color="#ff7a1a" side={THREE.DoubleSide} />
          </mesh>
        </group>
      </group>
      {showLabels && <PlaceLabel text="Helibase" sub="refuel · night parking" y={40} />}
    </group>
  );
}

function Staging({ info, x, y, showLabels }: { info: TerrainInfo; x: number; y: number; showLabels: boolean }) {
  const g = groundY(info, x, y);
  return (
    <group position={[toWorldX(info, x), g, toWorldZ(info, y)]}>
      <mesh position={[0, 0.12, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[42, 40]} />
        <meshStandardMaterial color="#8a7b66" roughness={1} />
      </mesh>
      {/* command tent */}
      <group position={[-18, 0, -14]}>
        <mesh position={[0, 1.5, 0]} castShadow>
          <boxGeometry args={[9, 3, 6]} />
          <meshStandardMaterial color="#efeee8" roughness={0.9} />
        </mesh>
        <mesh position={[0, 3.9, 0]} rotation={[0, Math.PI / 4, 0]} scale={[1.5, 1, 1]} castShadow>
          <coneGeometry args={[4.6, 1.8, 4]} />
          <meshStandardMaterial color="#c0161f" roughness={0.8} />
        </mesh>
      </group>
      {/* flag pole */}
      <mesh position={[-6, 5, -20]}>
        <cylinderGeometry args={[0.08, 0.1, 10, 6]} />
        <meshStandardMaterial color="#cfcfcf" />
      </mesh>
      <mesh position={[-5, 9.2, -20]}>
        <boxGeometry args={[2, 1.2, 0.05]} />
        <meshStandardMaterial color="#ff6a1a" side={THREE.DoubleSide} />
      </mesh>
      {showLabels && <PlaceLabel text="Staging · ICP" sub="engines · drone battery swap" y={26} />}
    </group>
  );
}

function Reservoir({ info, lake, replay, playhead, showLabels }: { info: TerrainInfo; lake: Flat; replay: Replay; playhead: React.MutableRefObject<Playhead>; showLabels: boolean }) {
  const ripples = useRef<(THREE.Mesh | null)[]>([]);
  const surface = lakeSurfaceY(info, lake);
  // Water outline: a circle whose radius wobbles with noise, so the shore is irregular.
  const geometry = useMemo(() => {
    const g = new THREE.CircleGeometry(lake.inner * 1.02, 96);
    const p = g.attributes.position as THREE.BufferAttribute;
    for (let i = 1; i < p.count; i++) {
      const a = Math.atan2(p.getY(i), p.getX(i));
      const k = 0.9 + 0.2 * fbm(Math.cos(a) * 2 + 5, Math.sin(a) * 2 + 5, 3);
      p.setXY(i, p.getX(i) * k, p.getY(i) * k);
    }
    return g;
  }, [lake]);
  useFrame(({ clock }) => {
    // Is a helicopter filling its bucket here right now?
    const frame = replay.frames[Math.floor(playhead.current.position)];
    const filling = frame.units.find((u) => u.type === "heli" && u.status === "refilling" && Math.hypot(u.x - lake.x, u.y - lake.y) < 200);
    ripples.current.forEach((m, i) => {
      if (!m) return;
      m.visible = !!filling;
      if (!filling) return;
      const k = (clock.elapsedTime * 0.6 + i / 3) % 1;
      m.position.set(toWorldX(info, filling.x) - toWorldX(info, lake.x), 0.3, toWorldZ(info, filling.y) - toWorldZ(info, lake.y));
      m.scale.setScalar(4 + 26 * k);
      (m.material as THREE.MeshBasicMaterial).opacity = 0.5 * (1 - k);
    });
  });
  return (
    <group position={[toWorldX(info, lake.x), surface, toWorldZ(info, lake.y)]}>
      <mesh geometry={geometry} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <meshStandardMaterial color="#2c6690" roughness={0.08} metalness={0.25} transparent opacity={0.92} />
      </mesh>
      {[0, 1, 2].map((i) => (
        <mesh key={i} ref={(m) => (ripples.current[i] = m)} rotation={[-Math.PI / 2, 0, 0]} visible={false}>
          <ringGeometry args={[0.9, 1, 40]} />
          <meshBasicMaterial color="#d8ecff" transparent depthWrite={false} />
        </mesh>
      ))}
      {showLabels && <PlaceLabel text="Reservoir" sub="helicopter dip site" y={30} />}
    </group>
  );
}

/** Water points: elevated tanks with a standpipe, instanced (dozens of them). */
function WaterPoints({ info, points }: { info: TerrainInfo; points: [number, number][] }) {
  const tank = useRef<THREE.InstancedMesh>(null);
  const post = useRef<THREE.InstancedMesh>(null);
  const ring = useRef<THREE.InstancedMesh>(null);
  useLayoutEffect(() => {
    const m = new THREE.Matrix4();
    const flat = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
    points.forEach(([x, y], i) => {
      const g = groundY(info, x, y);
      const wx = toWorldX(info, x);
      const wz = toWorldZ(info, y);
      const s = WATER_POINT_SCALE;
      tank.current?.setMatrixAt(i, m.makeScale(s, s, s).setPosition(wx, g + 5.2 * s, wz));
      post.current?.setMatrixAt(i, m.makeScale(s, s, s).setPosition(wx, g + 1.7 * s, wz));
      ring.current?.setMatrixAt(i, m.copy(flat).scale(new THREE.Vector3(s, s, s)).setPosition(wx, g + 0.4, wz));
    });
    for (const mesh of [tank.current, post.current, ring.current]) if (mesh) mesh.instanceMatrix.needsUpdate = true;
  }, [info, points]);
  if (!points.length) return null;
  return (
    <group>
      <instancedMesh ref={tank} args={[undefined, undefined, points.length]} castShadow>
        <cylinderGeometry args={[1.8, 1.8, 3, 16]} />
        <meshStandardMaterial color="#2f7fd0" roughness={0.45} metalness={0.2} />
      </instancedMesh>
      <instancedMesh ref={post} args={[undefined, undefined, points.length]}>
        <cylinderGeometry args={[0.35, 0.45, 3.6, 8]} />
        <meshStandardMaterial color="#c9ccd1" metalness={0.5} roughness={0.4} />
      </instancedMesh>
      <instancedMesh ref={ring} args={[undefined, undefined, points.length]} renderOrder={4}>
        <ringGeometry args={[4.5, 6, 32]} />
        <meshBasicMaterial color="#56b0ff" transparent opacity={0.8} depthWrite={false} />
      </instancedMesh>
    </group>
  );
}

export default function Logistics({ map, info, replay, playhead, showLabels }: Props) {
  const { heli_base, staging, water_points } = map.meta;
  return (
    <group>
      {info.lakes.map((lake, i) => (
        <Reservoir key={i} info={info} lake={lake} replay={replay} playhead={playhead} showLabels={showLabels} />
      ))}
      {heli_base && <Helibase info={info} x={heli_base[0]} y={heli_base[1]} showLabels={showLabels} />}
      {staging && <Staging info={info} x={staging[0]} y={staging[1]} showLabels={showLabels} />}
      <WaterPoints info={info} points={water_points ?? []} />
    </group>
  );
}
