// Helicopters, fire engines with their crews, and drones — built from primitives (no model files).
//
// Motion comes from precomputed tracks (lib/tracks.ts): smooth curves between the sim's 1-minute
// samples with smooth speed, trucks on the road's centre line (road-graph A*, D111), aircraft that bank into turns, climb over ridges and
// the fire's smoke column, dive to drop height, hover over the reservoir to fill the bucket and land
// on the helipad. Units are drawn where they really are, even far outside the episode window.
//
// Making them easy to see without lying about where they are or how big they are (REALISM_BRIEF Part C):
// - True size: every model is drawn 1:1 (a 17 m helicopter, a 9 m engine). Nothing is scaled up.
// - Icon beyond ~1 km: a real 17 m helicopter is a few pixels from 4 km away, so a flat round icon of constant
//   screen size (ICON_PX) fades in between ICON_NEAR and ICON_FAR metres of camera distance. The icon is a map
//   symbol, not the object: it never pretends the helicopter is 150 m long (the old "minimum pixels" rule did).
// - Ground marker: a ring in the unit's colour on the terrain under it, and for aircraft a thin line
//   down to that ring, so you can read where an aircraft is over the map and how high it flies.
// - Overlap: units of the same type often share exactly the same position (same base, same order).
//   Aircraft are then drawn side by side (wingman / next parking spot), SPREAD_M apart; fire engines queue
//   SPREAD_M behind each other along the road they came on (D111), so they stay on it.
// Click a unit (or its card in the side panel) to make the camera follow it.
//
// Crews: the engine carries the crew; while the unit is "working" (cutting LINE or ATTACKing the fire)
// the firefighters stand in a line in front of the truck, digging/spraying. When the recorded position is off the
// road, the truck waits on the road and the crew is drawn on foot at that position, walking out and back (D111). The truck tilts with the
// slope it stands on.

import { modeLabel, unitShortName } from "../lib/labels";
import { Html } from "@react-three/drei";
import { type ThreeEvent, useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { UnitTypeName } from "../contract";
import type { EpisodeUnit } from "../lib/episode";
import type { CameraBus } from "../lib/camera";
import { UNIT_COLORS } from "../lib/colors";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { makeSample, sampleCrew, sampleTrack, type Track } from "../lib/tracks";
import type { Playhead } from "./Director";

const MODEL_LENGTH = { heli: 17, crew: 9, drone: 1.6 } as const; // model size in metres (drawn 1:1)
const ICON_PX = { heli: 26, crew: 22, drone: 18 } as const; // icon diameter on screen
const ICON_GLYPH = { heli: "H", crew: "E", drone: "D" } as const;
const ICON_NEAR = 800; // m camera distance: below this, only the true-size model
const ICON_FAR = 1300; // m: above this, the icon is fully shown (the model stays, true size)
const SPREAD_M = { heli: 45, crew: 14, drone: 12 } as const;
const SKID = { heli: 2.0, crew: 0.2, drone: 0.2 } as const; // model origin above its skids/wheels (× scale)
const OVERLAP_M = 5; // units closer than this are treated as "same spot"

/** Round map-symbol texture for a unit type: coloured disc, white rim, one letter. Built once per type. */
const iconTextures = new Map<string, THREE.CanvasTexture>();
function iconTexture(type: UnitTypeName, color: string): THREE.CanvasTexture {
  const cached = iconTextures.get(type);
  if (cached) return cached;
  const cv = document.createElement("canvas");
  cv.width = cv.height = 64;
  const ctx = cv.getContext("2d")!;
  ctx.beginPath();
  ctx.arc(32, 32, 28, 0, Math.PI * 2);
  ctx.fillStyle = color;
  ctx.fill();
  ctx.lineWidth = 5;
  ctx.strokeStyle = "#ffffff";
  ctx.stroke();
  ctx.fillStyle = "#101214";
  ctx.font = "bold 30px Inter, system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(ICON_GLYPH[type], 32, 34);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  iconTextures.set(type, tex);
  return tex;
}

// ---------- models (nose points to −Z; lengths in metres at scale 1)

interface HeliProps {
  color: string;
  spin: React.MutableRefObject<number>; // rotor speed 0 (stopped) … 1 (flight)
  bucket: React.RefObject<THREE.Group>;
}

function Helicopter({ color, spin, bucket }: HeliProps) {
  const rotor = useRef<THREE.Group>(null);
  const tail = useRef<THREE.Mesh>(null);
  const disc = useRef<THREE.MeshBasicMaterial>(null);
  useFrame((_, dt) => {
    if (rotor.current) rotor.current.rotation.y += dt * 28 * spin.current;
    if (tail.current) tail.current.rotation.x += dt * 60 * spin.current;
    if (disc.current) disc.current.opacity = 0.12 * spin.current;
  });
  return (
    <group>
      {/* fuselage + cockpit glass */}
      <mesh castShadow scale={[1.5, 1.45, 2.9]}>
        <sphereGeometry args={[1, 16, 12]} />
        <meshStandardMaterial color={color} roughness={0.35} metalness={0.3} />
      </mesh>
      <mesh position={[0, 0.35, -1.9]} scale={[1.15, 0.95, 1.3]}>
        <sphereGeometry args={[1, 14, 10]} />
        <meshStandardMaterial color="#1d2b3a" roughness={0.05} metalness={0.6} />
      </mesh>
      <mesh position={[0, -0.25, 0]} scale={[1.52, 0.25, 2.92]}>
        <sphereGeometry args={[1, 16, 8]} />
        <meshStandardMaterial color="#b3121b" roughness={0.4} />
      </mesh>
      {/* tail boom, fin, tail rotor */}
      <mesh position={[0, 0.5, 5.6]} rotation={[Math.PI / 2, 0, 0]} castShadow>
        <cylinderGeometry args={[0.22, 0.5, 6, 8]} />
        <meshStandardMaterial color={color} roughness={0.35} metalness={0.3} />
      </mesh>
      <mesh position={[0, 1.5, 8.4]} rotation={[0.35, 0, 0]}>
        <boxGeometry args={[0.15, 2.2, 1.0]} />
        <meshStandardMaterial color="#b3121b" />
      </mesh>
      <mesh ref={tail} position={[0.35, 1.6, 8.5]}>
        <boxGeometry args={[0.05, 2.4, 0.22]} />
        <meshStandardMaterial color="#222" />
      </mesh>
      {/* skids */}
      {[-1.15, 1.15].map((x) => (
        <group key={x}>
          <mesh position={[x, -1.9, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.09, 0.09, 5.2, 6]} />
            <meshStandardMaterial color="#333" metalness={0.6} />
          </mesh>
          {[-1.2, 1.2].map((z) => (
            <mesh key={z} position={[x * 0.85, -1.45, z]} rotation={[0, 0, x > 0 ? 0.35 : -0.35]}>
              <cylinderGeometry args={[0.07, 0.07, 1.0, 5]} />
              <meshStandardMaterial color="#333" />
            </mesh>
          ))}
        </group>
      ))}
      {/* main rotor: mast, 4 blades and a faint disc that suggests motion blur */}
      <mesh position={[0, 1.7, 0]}>
        <cylinderGeometry args={[0.15, 0.15, 0.7, 6]} />
        <meshStandardMaterial color="#222" />
      </mesh>
      <group ref={rotor} position={[0, 2.05, 0]}>
        {[0, Math.PI / 2].map((a) => (
          <mesh key={a} rotation={[0, a, 0]}>
            <boxGeometry args={[14, 0.06, 0.45]} />
            <meshStandardMaterial color="#1a1a1a" />
          </mesh>
        ))}
      </group>
      <mesh position={[0, 2.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[7, 32]} />
        <meshBasicMaterial ref={disc} color="#000" transparent opacity={0.12} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      {/* Bambi bucket on a long line (stowed while parked) */}
      <group ref={bucket}>
        <mesh position={[0, -7, 0]}>
          <cylinderGeometry args={[0.04, 0.04, 10, 4]} />
          <meshStandardMaterial color="#111" />
        </mesh>
        <mesh position={[0, -12.6, 0]}>
          <cylinderGeometry args={[1.1, 0.75, 1.8, 10]} />
          <meshStandardMaterial color="#e2541f" roughness={0.6} />
        </mesh>
      </group>
    </group>
  );
}

function Firefighter({ x, z, phase, walking }: { x: number; z: number; phase: number; walking?: React.MutableRefObject<number> }) {
  const body = useRef<THREE.Group>(null);
  const legs = useRef<(THREE.Group | null)[]>([]);
  useFrame(({ clock }) => {
    const w = walking?.current ?? 0; // 0 = working, 1 = walking
    const t = clock.elapsedTime;
    // Working: bending forward and back (digging line or working the hose). Walking: upright, legs swinging.
    if (body.current) body.current.rotation.x = (1 - w) * (-0.25 - 0.25 * Math.max(0, Math.sin(t * 4 + phase))) - w * 0.08;
    legs.current.forEach((leg, i) => leg && (leg.rotation.x = w * 0.45 * Math.sin(t * 7 + phase + i * Math.PI)));
  });
  return (
    <group position={[x, 0, z]}>
      {[-0.17, 0.17].map((lx, i) => (
        <group key={lx} ref={(g) => (legs.current[i] = g)} position={[lx, 0.9, 0]}>
          <mesh position={[0, -0.45, 0]}>
            <boxGeometry args={[0.22, 0.9, 0.25]} />
            <meshStandardMaterial color="#3b3426" />
          </mesh>
        </group>
      ))}
      <group ref={body} position={[0, 0.9, 0]}>
        <mesh position={[0, 0.45, 0]}>
          <capsuleGeometry args={[0.28, 0.5, 4, 8]} />
          <meshStandardMaterial color="#d8a92a" roughness={0.8} />
        </mesh>
        <mesh position={[0, 0.48, -0.05]}>
          <boxGeometry args={[0.6, 0.06, 0.62]} />
          <meshStandardMaterial color="#c9d63a" emissive="#9aa82a" emissiveIntensity={0.4} />
        </mesh>
        <mesh position={[0, 1.08, 0]}>
          <sphereGeometry args={[0.22, 10, 8]} />
          <meshStandardMaterial color="#f0c08a" />
        </mesh>
        <mesh position={[0, 1.2, 0]} scale={[1, 0.6, 1.15]}>
          <sphereGeometry args={[0.28, 10, 8]} />
          <meshStandardMaterial color="#d81e1e" roughness={0.4} />
        </mesh>
        {/* tool: a rake-hoe (McLeod) held forward and down */}
        <mesh position={[0, 0.25, -0.6]} rotation={[1.0, 0, 0]}>
          <cylinderGeometry args={[0.03, 0.03, 1.5, 4]} />
          <meshStandardMaterial color="#7a5a32" />
        </mesh>
      </group>
    </group>
  );
}

function FireEngine({ crew }: { crew: React.RefObject<THREE.Group> }) {
  const lightA = useRef<THREE.MeshStandardMaterial>(null);
  const lightB = useRef<THREE.MeshStandardMaterial>(null);
  useFrame(({ clock }) => {
    const on = Math.sin(clock.elapsedTime * 12) > 0;
    if (lightA.current) lightA.current.emissiveIntensity = on ? 4 : 0.2;
    if (lightB.current) lightB.current.emissiveIntensity = on ? 0.2 : 4;
  });
  return (
    <group>
      {/* cab */}
      <mesh position={[0, 1.6, -2.9]} castShadow>
        <boxGeometry args={[2.5, 2.3, 2.0]} />
        <meshStandardMaterial color="#c0161f" roughness={0.4} metalness={0.2} />
      </mesh>
      <mesh position={[0, 2.0, -3.92]}>
        <boxGeometry args={[2.2, 0.9, 0.05]} />
        <meshStandardMaterial color="#1d2b3a" roughness={0.05} metalness={0.6} />
      </mesh>
      {/* body with water tank, white stripe, hose reel and ladder */}
      <mesh position={[0, 1.7, 0.9]} castShadow>
        <boxGeometry args={[2.5, 2.5, 5.6]} />
        <meshStandardMaterial color="#c0161f" roughness={0.45} metalness={0.2} />
      </mesh>
      <mesh position={[0, 1.4, 0.9]}>
        <boxGeometry args={[2.53, 0.25, 5.62]} />
        <meshStandardMaterial color="#f2f2f2" />
      </mesh>
      <mesh position={[0, 3.05, 1.2]}>
        <boxGeometry args={[0.9, 0.12, 4.6]} />
        <meshStandardMaterial color="#b8b8b8" metalness={0.7} roughness={0.3} />
      </mesh>
      {/* light bar */}
      <mesh position={[-0.55, 2.85, -2.9]}>
        <boxGeometry args={[0.9, 0.2, 0.35]} />
        <meshStandardMaterial ref={lightA} color="#ff2222" emissive="#ff2222" />
      </mesh>
      <mesh position={[0.55, 2.85, -2.9]}>
        <boxGeometry args={[0.9, 0.2, 0.35]} />
        <meshStandardMaterial ref={lightB} color="#2255ff" emissive="#2255ff" />
      </mesh>
      {/* wheels */}
      {[-2.9, 0.4, 2.4].map((z) =>
        [-1.2, 1.2].map((x) => (
          <mesh key={`${x}${z}`} position={[x, 0.55, z]} rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.55, 0.55, 0.4, 12]} />
            <meshStandardMaterial color="#161616" roughness={0.9} />
          </mesh>
        )),
      )}
      {/* the crew, shown in front of the truck while working */}
      <group ref={crew} visible={false}>
        {[-3, -1, 1, 3].map((x, i) => (
          <Firefighter key={x} x={x} z={-7 - (i % 2) * 1.2} phase={i * 1.7} />
        ))}
      </group>
    </group>
  );
}

function Drone({ color, spin }: { color: string; spin: React.MutableRefObject<number> }) {
  const props = useRef<(THREE.Mesh | null)[]>([]);
  const led = useRef<THREE.MeshStandardMaterial>(null);
  useFrame(({ clock }, dt) => {
    props.current.forEach((p, i) => p && (p.rotation.y += dt * (i % 2 ? 50 : -50) * spin.current));
    if (led.current) led.current.emissiveIntensity = Math.sin(clock.elapsedTime * 6) > 0.6 ? 6 : 0.3;
  });
  const arms = [Math.PI / 4, (3 * Math.PI) / 4, (5 * Math.PI) / 4, (7 * Math.PI) / 4];
  return (
    <group>
      <mesh castShadow>
        <boxGeometry args={[0.45, 0.16, 0.7]} />
        <meshStandardMaterial color="#2c2f33" roughness={0.4} />
      </mesh>
      <mesh position={[0, 0.1, 0]}>
        <boxGeometry args={[0.3, 0.06, 0.5]} />
        <meshStandardMaterial color={color} />
      </mesh>
      {arms.map((a, i) => {
        const x = Math.cos(a) * 0.62;
        const z = Math.sin(a) * 0.62;
        return (
          <group key={a}>
            <mesh position={[x / 2, 0, z / 2]} rotation={[0, -a, 0]}>
              <boxGeometry args={[0.62, 0.05, 0.06]} />
              <meshStandardMaterial color="#2c2f33" />
            </mesh>
            <mesh ref={(m) => (props.current[i] = m)} position={[x, 0.08, z]}>
              <boxGeometry args={[0.5, 0.01, 0.05]} />
              <meshStandardMaterial color="#888" />
            </mesh>
            <mesh position={[x, 0.08, z]} rotation={[-Math.PI / 2, 0, 0]}>
              <circleGeometry args={[0.25, 16]} />
              <meshBasicMaterial color="#000" transparent opacity={0.15} depthWrite={false} side={THREE.DoubleSide} />
            </mesh>
          </group>
        );
      })}
      {/* gimbal camera + blinking light */}
      <mesh position={[0, -0.16, -0.22]}>
        <sphereGeometry args={[0.1, 10, 8]} />
        <meshStandardMaterial color="#111" roughness={0.1} metalness={0.5} />
      </mesh>
      <mesh position={[0, -0.08, 0.32]}>
        <sphereGeometry args={[0.05, 8, 6]} />
        <meshStandardMaterial ref={led} color="#ff3030" emissive="#ff3030" />
      </mesh>
    </group>
  );
}

// ---------- one unit: positioning, attitude, scaling, marker, label

interface UnitProps {
  index: number;
  unit: EpisodeUnit;
  tracks: Track[];
  siblings: number[]; // indices of earlier units of the same type (for the side-by-side offset)
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  bus: CameraBus;
  showLabels: boolean;
}

function Unit({ index, unit, tracks, siblings, replay, playhead, info, bus, showLabels }: UnitProps) {
  const outer = useRef<THREE.Group>(null); // world position (followed by the camera)
  const model = useRef<THREE.Group>(null); // attitude + screen-size scale
  const marker = useRef<THREE.Group>(null); // ring on the ground
  const tether = useRef<THREE.Mesh>(null); // line from the ground up to an aircraft
  const scan = useRef<THREE.Mesh>(null); // drone camera footprint
  const crew = useRef<THREE.Group>(null);
  const foot = useRef<THREE.Group>(null); // the engine's crew on foot, away from the truck (D111)
  const walking = useRef(0);
  const crewAt = useMemo(() => ({ x: 0, y: 0, out: false }), []);
  const crewNext = useMemo(() => ({ x: 0, y: 0, out: false }), []);
  const bucket = useRef<THREE.Group>(null);
  const spin = useRef(0);
  const labelAnchor = useRef<THREE.Group>(null);
  const icon = useRef<THREE.Sprite>(null);
  const label = useRef<HTMLDivElement>(null);
  const sample = useMemo(makeSample, []);
  const other = useMemo(makeSample, []);
  const type: UnitTypeName = unit.type;
  const color = UNIT_COLORS[type];
  const track = tracks[index];

  // Register the scene object so the side panel can ask the camera to follow this unit.
  useEffect(() => {
    const g = outer.current;
    if (!g) return;
    g.name = unit.id;
    bus.units.set(unit.id, g);
    return () => {
      bus.units.delete(unit.id);
      if (bus.follow === g) bus.follow = null;
    };
  }, [bus, unit.id]);

  useFrame(({ camera, size }, dt) => {
    const g = outer.current;
    if (!g || !model.current) return;
    const pos = playhead.current.position;
    sampleTrack(track, pos, sample);

    // Side-by-side offset when an earlier unit of the same type is at (almost) the same spot.
    let rank = 0;
    for (const j of siblings) {
      sampleTrack(tracks[j], pos, other);
      if (Math.hypot(other.x - sample.x, other.y - sample.y) < OVERLAP_M) rank++;
    }
    // Trucks queue behind each other along their path (they stay on the road); aircraft fly side by side.
    if (type === "crew" && rank > 0) sampleTrack(track, pos, sample, rank * SPREAD_M.crew);
    const h = sample.heading;
    const side = type === "crew" ? 0 : rank * SPREAD_M[type];
    const x = sample.x + Math.cos(h) * side; // perpendicular to the heading
    const y = sample.y - Math.sin(h) * side;
    const ground = groundY(info, x, y);
    const frame = replay.frames[Math.floor(pos)].units[index];

    // True size always; far away a constant-size icon fades in (world metres per pixel × icon pixels).
    g.position.set(toWorldX(info, x), ground, toWorldZ(info, y));
    const cam = camera as THREE.PerspectiveCamera;
    const dist = cam.position.distanceTo(g.position);
    const metresPerPixel = (2 * dist * Math.tan(THREE.MathUtils.degToRad(cam.fov / 2))) / size.height;
    const scale = 1;
    const iconAmount = THREE.MathUtils.smoothstep(dist, ICON_NEAR, ICON_FAR);
    const iconSize = metresPerPixel * ICON_PX[type];

    let pitch = sample.pitch;
    let bank = sample.bank;
    if (type === "crew") {
      // The truck sits on the slope: pitch along its heading, roll across it.
      const d = 4 * scale;
      const fx = Math.sin(h);
      const fy = Math.cos(h);
      pitch = Math.atan2(groundY(info, x + fx * d, y + fy * d) - groundY(info, x - fx * d, y - fy * d), 2 * d);
      bank = Math.atan2(groundY(info, x - fy * d, y + fx * d) - groundY(info, x + fy * d, y - fx * d), 2 * d);
    }
    model.current.rotation.set(pitch, h + Math.PI, bank, "YXZ");
    const base = type === "crew" ? ground : Math.max(sample.alt, ground);
    g.position.y = base + SKID[type] * scale;
    const altitude = g.position.y - ground;
    const landed = type !== "crew" && sample.agl < 2;

    // Rotors / propellers idle on the ground and stop when grounded for the night.
    const wantSpin = type === "crew" || frame.status === "grounded" ? 0 : landed ? 0.3 : 1;
    spin.current += (wantSpin - spin.current) * Math.min(1, dt * 1.5);
    if (bucket.current) bucket.current.visible = !landed;

    if (marker.current) {
      marker.current.position.set(0, -altitude + 1.5, 0);
      // Halo ring under the unit: real size close up (≈ the model's length), ≥ ~12 px wide far away.
      marker.current.scale.setScalar(Math.max(MODEL_LENGTH[type] * 0.05, metresPerPixel * 1.2));
    }
    if (tether.current) {
      tether.current.visible = altitude > 8;
      tether.current.position.y = -altitude / 2;
      tether.current.scale.set(Math.max(1, metresPerPixel * 1.5), altitude, Math.max(1, metresPerPixel * 1.5));
    }
    if (scan.current) {
      const scanning = frame.status === "working" && frame.order[1] === "SCAN";
      scan.current.visible = scanning;
      scan.current.position.y = -altitude / 2;
      scan.current.scale.set(altitude * 0.7, altitude, altitude * 0.7);
    }
    if (type === "crew" && foot.current) {
      // Crew on foot: where the sim put the unit, while the truck waits on the road (lib/tracks.ts sampleCrew).
      sampleCrew(track, pos, sample, crewAt);
      foot.current.visible = crewAt.out;
      if (crewAt.out) {
        sampleCrew(track, pos + 0.05, sample, crewNext); // 3 sim-seconds later: which way and how fast it walks
        const dx = crewNext.x - crewAt.x;
        const dy = crewNext.y - crewAt.y;
        const moving = Math.hypot(dx, dy) > 0.1; // > 2 m/min
        // Walking: face the way it goes. Working: face away from the truck, towards the work.
        const face = moving ? Math.atan2(dx, dy) : Math.atan2(crewAt.x - x, crewAt.y - y);
        foot.current.position.set(toWorldX(info, crewAt.x), groundY(info, crewAt.x, crewAt.y), toWorldZ(info, crewAt.y));
        foot.current.rotation.set(0, face + Math.PI, 0);
        walking.current += ((moving ? 1 : 0) - walking.current) * Math.min(1, dt * 4);
      }
    }
    if (crew.current) crew.current.visible = frame.status === "working" && !crewAt.out;
    if (icon.current) {
      icon.current.visible = iconAmount > 0.01;
      icon.current.scale.setScalar(iconSize);
      icon.current.position.y = iconSize * 0.6;
      (icon.current.material as THREE.SpriteMaterial).opacity = iconAmount;
    }
    if (labelAnchor.current) labelAnchor.current.position.y = MODEL_LENGTH[type] * 0.45 + 4 + iconSize * 1.1 * iconAmount;
    if (label.current) {
      // Stacked units are merged by the label declutter (components/LabelDeclutter.tsx), not offset.
      // Compact: who · order · the one number that matters (water for engines, height for aircraft).
      const extra = type === "crew" ? `${Math.round(frame.water)} L` : landed ? "landed" : `${Math.round(sample.agl)} m`;
      label.current.textContent = `${unitShortName(frame.id)} · ${modeLabel(frame.order[1])} S${frame.order[0]} · ${extra}`;
    }
  });

  const follow = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    bus.follow = outer.current;
    bus.goal = null;
  };

  const truck = (
    <group ref={outer}>
      <group
        ref={model}
        onClick={follow}
        onPointerOver={() => (document.body.style.cursor = "pointer")}
        onPointerOut={() => (document.body.style.cursor = "")}
      >
        {type === "heli" && <Helicopter color={color} spin={spin} bucket={bucket} />}
        {type === "crew" && <FireEngine crew={crew} />}
        {type === "drone" && <Drone color={color} spin={spin} />}
      </group>
      <sprite ref={icon} onClick={follow} renderOrder={10} visible={false}>
        <spriteMaterial map={iconTexture(type, color)} transparent depthTest={false} depthWrite={false} />
      </sprite>
      <group ref={marker}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} renderOrder={5}>
          <ringGeometry args={[7, 10, 32]} />
          <meshBasicMaterial color={color} transparent opacity={0.85} depthTest={false} />
        </mesh>
      </group>
      {type !== "crew" && (
        <mesh ref={tether}>
          <cylinderGeometry args={[0.5, 0.5, 1, 4]} />
          <meshBasicMaterial color={color} transparent opacity={0.45} />
        </mesh>
      )}
      {type === "drone" && (
        <mesh ref={scan}>
          <coneGeometry args={[1, 1, 24, 1, true]} />
          <meshBasicMaterial color={color} transparent opacity={0.1} depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      )}
      {showLabels && (
        <group ref={labelAnchor}>
          <Html center zIndexRange={[10, 0]} style={{ pointerEvents: "none" }}>
            <div ref={label} className="unit-label" style={{ borderLeftColor: color }} />
          </Html>
        </group>
      )}
    </group>
  );
  if (type !== "crew") return truck;
  return (
    <>
      {truck}
      <group ref={foot} visible={false}>
        {[-3, -1, 1, 3].map((cx, i) => (
          <Firefighter key={cx} x={cx} z={-(i % 2) * 1.2} phase={i * 1.7} walking={walking} />
        ))}
      </group>
    </>
  );
}

interface Props {
  map: MapFile;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  bus: CameraBus;
  showLabels: boolean;
  tracks: Track[]; // every unit's smooth track (built once per episode in Scene.tsx, shared with WaterFx)
}

export default function Units({ replay, playhead, info, bus, showLabels, tracks }: Props) {
  const units = useMemo(() => replay.frames[0].units, [replay]);

  return (
    <group>
      {units.map((u, i) => (
        <Unit
          key={u.id}
          index={i}
          unit={u}
          tracks={tracks}
          siblings={units.flatMap((other, j) => (j < i && other.type === u.type ? [j] : []))}
          replay={replay}
          playhead={playhead}
          info={info}
          bus={bus}
          showLabels={showLabels}
        />
      ))}
    </group>
  );
}
