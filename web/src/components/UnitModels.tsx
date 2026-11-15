// The unit models: helicopter, wildland fire engine with its crew, drone (D127, viewer only).
//
// Still built from primitives, no model files (web/CLAUDE.md), but with the shapes that make each one readable:
// - Helicopter: a lathe-turned fuselage (a profile spun around its axis, like a part on a lathe), so the nose,
//   cabin and tail cone flow into each other instead of being three spheres; cockpit glazing, engine cowling,
//   exhaust, tapered tail boom, swept fin, stabiliser, 4 blades that sag when stopped (a real 7 m blade droops),
//   painted blade tips, a tail rotor, tubular skids, navigation lights (red = left, green = right, as on every
//   aircraft), a flashing red anti-collision beacon and a white tail strobe, and a bell-shaped Bambi bucket on its
//   long line with its suspension cables.
// - Fire engine: a 4×4 wildland engine (≈ 8.6 m): rounded cab with windscreen, side windows, grille, bumper,
//   mirrors and headlights; rear body with aluminium roll-up compartment doors, reflective stripe, hose reel, roof
//   rails, tail lights, mud flaps; wheels with rims and hubs that turn with the distance driven, front wheels that
//   steer; light bar; headlight beams at night.
// - Firefighters in wildland gear (yellow shirt, green trousers, helmet, pack, rake-hoe).
// Sizes are true size (REALISM_BRIEF Part C). Lengths in metres, nose towards −Z, +X = the vehicle's right.
// Geometries are built once at module load and shared by every unit; materials come from lib/vehicleLook.ts.

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { MAT, nightAmount, paint } from "../lib/vehicleLook";

const v2 = (x: number, y: number) => new THREE.Vector2(x, y);
const v3 = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);

/** A canvas texture drawn once (2D context callback). */
function canvasTexture(w: number, h: number, draw: (ctx: CanvasRenderingContext2D) => void, srgb = true): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = w;
  cv.height = h;
  draw(cv.getContext("2d")!);
  const tex = new THREE.CanvasTexture(cv);
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Soft round shadow / glow: a radial gradient from `inner` alpha at the centre to 0 at the rim. */
export const BLOB = canvasTexture(64, 64, (ctx) => {
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 31);
  g.addColorStop(0, "rgba(0,0,0,1)");
  g.addColorStop(0.55, "rgba(0,0,0,0.55)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
});

// ---------- helicopter (≈ 13 m fuselage + boom, 14 m main rotor: a medium utility helicopter)

// Fuselage profile: (radius, position along the axis) from the nose (−4.3 m) to where the tail boom starts (+3.7 m).
const PROFILE = [
  [0, -4.3], [0.55, -4.18], [0.95, -3.85], [1.25, -3.3], [1.42, -2.4], [1.5, -1.2],
  [1.5, 0.6], [1.38, 1.7], [1.05, 2.7], [0.62, 3.4], [0.42, 3.7],
].map(([r, z]) => v2(r, z));

/** Spin (part of) the profile around the length axis. phi = 0 is the belly, phi = π the top (after the turn below). */
function lathe(points: THREE.Vector2[], phiStart = 0, phiLength = Math.PI * 2, grow = 1): THREE.BufferGeometry {
  const g = new THREE.LatheGeometry(points.map((p) => v2(p.x * grow, p.y)), 28, phiStart, phiLength);
  g.rotateX(Math.PI / 2); // lathe axis Y → the helicopter's length axis Z
  g.scale(0.9, 1.05, 1); // a fuselage is a little taller than wide
  return g;
}

function tube(points: THREE.Vector3[], radius: number): THREE.TubeGeometry {
  return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 24, radius, 6);
}

const HELI = (() => {
  const fin = new THREE.Shape([v2(0, 0), v2(1.0, 0), v2(1.75, 2.1), v2(1.05, 2.1)]);
  const finGeo = new THREE.ExtrudeGeometry(fin, { depth: 0.12, bevelEnabled: false });
  finGeo.rotateY(-Math.PI / 2); // shape X → the length axis Z
  const blade = new THREE.BoxGeometry(6.4, 0.07, 0.42);
  blade.translate(0.3 + 3.2, 0, 0); // from the hub (0.3 m) out to 6.9 m
  const tip = new THREE.BoxGeometry(0.5, 0.075, 0.43);
  tip.translate(6.65, 0, 0);
  const skid = (x: number) => tube([v3(x, -1.9, 2.6), v3(x, -1.9, -2.2), v3(x, -1.76, -2.95), v3(x, -1.42, -3.25)], 0.07);
  const cross = (z: number) => tube([v3(-1.15, -1.9, z), v3(-0.98, -1.35, z), v3(0, -1.18, z), v3(0.98, -1.35, z), v3(1.15, -1.9, z)], 0.06);
  const bucket = new THREE.LatheGeometry([v2(0.06, -0.9), v2(0.7, -0.86), v2(0.95, -0.55), v2(1.05, 0.35), v2(1.0, 0.82), v2(1.06, 0.9)], 18);
  // Bucket cables: 8 lines from the rim (0.9 m above the bucket centre) to the swivel 1.7 m higher.
  const cables: number[] = [];
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * Math.PI * 2;
    cables.push(Math.cos(a) * 1.02, 0.9, Math.sin(a) * 1.02, 0, 2.6, 0);
  }
  const cableGeo = new THREE.BufferGeometry();
  cableGeo.setAttribute("position", new THREE.Float32BufferAttribute(cables, 3));
  const boom = new THREE.CylinderGeometry(0.2, 0.48, 5.8, 12);
  boom.rotateX(Math.PI / 2); // narrow end (cylinder top) towards the tail (+Z)
  return {
    body: lathe(PROFILE),
    glass: lathe(PROFILE.filter((p) => p.y < -1.3), Math.PI - 1.2, 2.4, 1.02),
    belly: lathe(PROFILE, -0.95, 1.9, 1.01),
    cowling: new RoundedBoxGeometry(1.25, 0.8, 3.4, 2, 0.25),
    exhaust: new THREE.CylinderGeometry(0.2, 0.17, 0.6, 10).rotateX(Math.PI / 2),
    boom,
    fin: finGeo,
    stab: new THREE.BoxGeometry(2.6, 0.08, 0.55),
    endPlate: new THREE.BoxGeometry(0.06, 0.5, 0.45),
    mast: new THREE.CylinderGeometry(0.14, 0.18, 0.7, 8),
    hub: new THREE.CylinderGeometry(0.36, 0.36, 0.25, 10),
    blade,
    tip,
    tailBlade: new THREE.BoxGeometry(0.05, 2.5, 0.2),
    skids: [skid(-1.15), skid(1.15), cross(-1.3), cross(1.1)],
    light: new THREE.SphereGeometry(0.11, 8, 6),
    line: new THREE.CylinderGeometry(0.03, 0.03, 8.2, 4),
    bucket,
    cables: cableGeo,
    disc: new THREE.CircleGeometry(6.9, 48).rotateX(-Math.PI / 2),
    tailDisc: new THREE.CircleGeometry(1.25, 24).rotateY(Math.PI / 2),
  };
})();

/** Rotor blur: what a camera sees of blades turning faster than its shutter — darker towards the tips, streaked. */
const ROTOR_BLUR = canvasTexture(256, 256, (ctx) => {
  const g = ctx.createRadialGradient(128, 128, 10, 128, 128, 127);
  g.addColorStop(0, "rgba(20,20,22,0.05)");
  g.addColorStop(0.75, "rgba(20,20,22,0.25)");
  g.addColorStop(0.93, "rgba(200,170,40,0.4)"); // the painted tips draw a faint yellow ring
  g.addColorStop(1, "rgba(20,20,22,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 256, 256);
  ctx.strokeStyle = "rgba(10,10,10,0.08)";
  for (let k = 0; k < 40; k++) {
    ctx.beginPath();
    ctx.arc(128, 128, 30 + k * 2.4, k, k + 1.2);
    ctx.stroke();
  }
});
const CABLE_MAT = new THREE.LineBasicMaterial({ color: "#1a1a1a" });
const STROBE = new THREE.MeshStandardMaterial({ color: "#ffffff", emissive: "#ffffff", emissiveIntensity: 0 });
const BEACON = new THREE.MeshStandardMaterial({ color: "#ff2020", emissive: "#ff2020", emissiveIntensity: 0 });
// Lights are shared by every helicopter, so they blink in step; set once per frame by whichever helicopter runs first.
let lightsFrame = -1;

interface HeliProps {
  color: string;
  spin: React.MutableRefObject<number>; // rotor speed 0 (stopped) … 1 (flight)
  bucket: React.RefObject<THREE.Group>; // shown while flying (Units.tsx)
  swing: React.RefObject<THREE.Group>; // the bucket's pendulum, turned by Units.tsx so it hangs plumb
}

export function Helicopter({ color, spin, bucket, swing }: HeliProps) {
  const rotor = useRef<THREE.Group>(null);
  const tail = useRef<THREE.Group>(null);
  const blades = useRef<(THREE.Group | null)[]>([]);
  const disc = useRef<THREE.MeshBasicMaterial>(null);
  const tailDisc = useRef<THREE.MeshBasicMaterial>(null);
  const body = paint(color);
  useFrame(({ clock }, dt) => {
    const s = spin.current;
    if (rotor.current) rotor.current.rotation.y += dt * 28 * s; // ≈ 270 rpm would alias; 28 rad/s reads as "turning"
    if (tail.current) tail.current.rotation.x += dt * 60 * s;
    // Blades droop up to ~4° at rest and fly straight (in fact cone up a little) when turning.
    const droop = 0.07 * (1 - s) - 0.02 * s;
    for (const b of blades.current) if (b) b.rotation.z = -droop;
    if (disc.current) disc.current.opacity = 0.9 * s * s;
    if (tailDisc.current) tailDisc.current.opacity = 0.7 * s * s;
    if (lightsFrame !== clock.elapsedTime) {
      lightsFrame = clock.elapsedTime;
      const t = clock.elapsedTime;
      const night = nightAmount();
      MAT.navRed.emissiveIntensity = MAT.navGreen.emissiveIntensity = 0.6 + 3 * night;
      BEACON.emissiveIntensity = t % 1 < 0.12 ? 5 : 0.1; // 1 flash per second
      STROBE.emissiveIntensity = (t + 0.5) % 1.3 < 0.06 ? 8 : 0;
    }
  });
  return (
    <group>
      <mesh geometry={HELI.body} material={body} castShadow />
      <mesh geometry={HELI.glass} material={MAT.glass} />
      <mesh geometry={HELI.belly} material={paint("#b3121b")} />
      <mesh geometry={HELI.cowling} material={body} position={[0, 1.45, 0.4]} castShadow />
      <mesh geometry={HELI.exhaust} material={MAT.darkMetal} position={[0, 1.55, 2.3]} />
      <mesh geometry={HELI.boom} material={body} position={[0, 0.55, 6.5]} castShadow />
      <mesh geometry={HELI.fin} material={paint("#b3121b")} position={[0.06, 0.55, 8.3]} />
      <mesh geometry={HELI.stab} material={body} position={[0, 0.6, 7.6]} />
      {[-1.31, 1.31].map((x) => (
        <mesh key={x} geometry={HELI.endPlate} material={body} position={[x, 0.6, 7.6]} />
      ))}
      {HELI.skids.map((g, i) => (
        <mesh key={i} geometry={g} material={MAT.steel} />
      ))}
      {/* navigation lights on the stabiliser tips, beacon on the cowling, strobe on the fin */}
      <mesh geometry={HELI.light} material={MAT.navRed} position={[-1.36, 0.6, 7.6]} />
      <mesh geometry={HELI.light} material={MAT.navGreen} position={[1.36, 0.6, 7.6]} />
      <mesh geometry={HELI.light} material={BEACON} position={[0, 1.9, 1.2]} />
      <mesh geometry={HELI.light} material={STROBE} position={[0, 2.68, 10.1]} />
      {/* main rotor */}
      <mesh geometry={HELI.mast} material={MAT.darkMetal} position={[0, 2.0, 0]} />
      <group ref={rotor} position={[0, 2.4, 0]}>
        <mesh geometry={HELI.hub} material={MAT.darkMetal} />
        {[0, 1, 2, 3].map((k) => (
          <group key={k} rotation={[0, (k * Math.PI) / 2, 0]}>
            <group ref={(g) => (blades.current[k] = g)}>
              <mesh geometry={HELI.blade} material={MAT.blade} castShadow />
              <mesh geometry={HELI.tip} material={MAT.tip} />
            </group>
          </group>
        ))}
      </group>
      <mesh geometry={HELI.disc} position={[0, 2.42, 0]} renderOrder={2}>
        <meshBasicMaterial ref={disc} map={ROTOR_BLUR} transparent opacity={0} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      {/* tail rotor on the left of the fin */}
      <group ref={tail} position={[-0.2, 1.95, 9.7]}>
        <mesh geometry={HELI.tailBlade} material={MAT.blade} />
        <mesh geometry={HELI.tailBlade} material={MAT.blade} rotation={[Math.PI / 2, 0, 0]} />
      </group>
      <mesh geometry={HELI.tailDisc} position={[-0.22, 1.95, 9.7]}>
        <meshBasicMaterial ref={tailDisc} map={ROTOR_BLUR} transparent opacity={0} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      {/* Bambi bucket: 8.2 m line from the belly hook, cables, bucket (bottom 13.5 m below the origin, tracks.ts heli.dip) */}
      <group ref={bucket}>
        <group ref={swing} position={[0, -1.9, 0]}>
          <mesh geometry={HELI.line} material={MAT.rope} position={[0, -4.1, 0]} />
          <group position={[0, -10.7, 0]}>
            <lineSegments geometry={HELI.cables} material={CABLE_MAT} />
            <mesh geometry={HELI.bucket} material={MAT.bucket} castShadow />
          </group>
        </group>
      </group>
    </group>
  );
}

// ---------- firefighters

const PERSON = {
  leg: new THREE.BoxGeometry(0.2, 0.9, 0.24).translate(0, -0.45, 0),
  torso: new THREE.CapsuleGeometry(0.26, 0.5, 4, 8),
  pack: new RoundedBoxGeometry(0.42, 0.5, 0.22, 2, 0.05),
  head: new THREE.SphereGeometry(0.2, 10, 8),
  helmet: new THREE.SphereGeometry(0.27, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2),
  brim: new THREE.CylinderGeometry(0.34, 0.34, 0.03, 14),
  handle: new THREE.CylinderGeometry(0.025, 0.025, 1.5, 4),
  hoe: new THREE.BoxGeometry(0.25, 0.04, 0.2),
};
const GEAR = {
  shirt: new THREE.MeshStandardMaterial({ color: "#d9a92b", roughness: 0.85 }), // yellow Nomex shirt
  trousers: new THREE.MeshStandardMaterial({ color: "#4b5a3c", roughness: 0.9 }), // green Nomex trousers
  pack: new THREE.MeshStandardMaterial({ color: "#3a3d33", roughness: 0.9 }),
  skin: new THREE.MeshStandardMaterial({ color: "#d9a57a", roughness: 0.7 }),
  helmet: new THREE.MeshStandardMaterial({ color: "#c8241c", roughness: 0.4 }),
  wood: new THREE.MeshStandardMaterial({ color: "#7a5a32", roughness: 0.9 }),
};

const STRIDE_M = 1.4; // one full leg cycle (two steps) per 1.4 m walked 🔴

/** `gait` (V3): metres walked along the recorded walk; the legs swing with the distance, so at any playback speed the
 * feet do not slide and a paused replay stands still. Without it the legs follow the clock (older callers). */
export function Firefighter({ x, z, phase, walking, gait }: { x: number; z: number; phase: number; walking?: React.MutableRefObject<number>; gait?: React.MutableRefObject<number> }) {
  const body = useRef<THREE.Group>(null);
  const legs = useRef<(THREE.Group | null)[]>([]);
  useFrame(({ clock }) => {
    const w = walking?.current ?? 0; // 0 = working, 1 = walking
    const t = clock.elapsedTime;
    const step = gait ? (gait.current / STRIDE_M) * 2 * Math.PI : t * 7;
    // Working: bending forward and back (digging line or working the hose). Walking: upright, legs swinging.
    if (body.current) body.current.rotation.x = (1 - w) * (-0.25 - 0.25 * Math.max(0, Math.sin(t * 4 + phase))) - w * 0.08;
    legs.current.forEach((leg, i) => leg && (leg.rotation.x = w * 0.45 * Math.sin(step + phase + i * Math.PI)));
  });
  return (
    <group position={[x, 0, z]}>
      {[-0.15, 0.15].map((lx, i) => (
        <group key={lx} ref={(g) => (legs.current[i] = g)} position={[lx, 0.9, 0]}>
          <mesh geometry={PERSON.leg} material={GEAR.trousers} />
        </group>
      ))}
      <group ref={body} position={[0, 0.9, 0]}>
        <mesh geometry={PERSON.torso} material={GEAR.shirt} position={[0, 0.45, 0]} />
        <mesh geometry={PERSON.pack} material={GEAR.pack} position={[0, 0.55, 0.28]} />
        <mesh geometry={PERSON.head} material={GEAR.skin} position={[0, 1.06, 0]} />
        <mesh geometry={PERSON.helmet} material={GEAR.helmet} position={[0, 1.12, 0]} />
        <mesh geometry={PERSON.brim} material={GEAR.helmet} position={[0, 1.12, 0]} />
        {/* rake-hoe (McLeod) held forward and down */}
        <group position={[0, 0.25, -0.6]} rotation={[1.0, 0, 0]}>
          <mesh geometry={PERSON.handle} material={GEAR.wood} />
          <mesh geometry={PERSON.hoe} material={MAT.steel} position={[0, -0.75, 0]} />
        </group>
      </group>
    </group>
  );
}

// ---------- fire engine (4×4 wildland engine, ≈ 8.6 m × 2.5 m × 3.1 m)

/** Aluminium roll-up compartment door: horizontal slats, a handle bar at the bottom. */
const SHUTTER = canvasTexture(64, 128, (ctx) => {
  ctx.fillStyle = "#c3c6c9";
  ctx.fillRect(0, 0, 64, 128);
  for (let y = 0; y < 118; y += 6) {
    ctx.fillStyle = "rgba(60,60,64,0.45)";
    ctx.fillRect(0, y, 64, 1);
    ctx.fillStyle = "rgba(255,255,255,0.35)";
    ctx.fillRect(0, y + 1, 64, 1);
  }
  ctx.fillStyle = "#4a4d52";
  ctx.fillRect(6, 116, 52, 7);
});
const SHUTTER_MAT = new THREE.MeshStandardMaterial({ map: SHUTTER, roughness: 0.35, metalness: 0.7 });
const BEAM_MAT = new THREE.MeshBasicMaterial({ color: "#fff1c4", transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });

export const WHEEL_R = 0.55; // m, a 37" off-road tyre
export const WHEELBASE_M = 5.0; // front axle z −2.85, rear axle z 2.15

const ENGINE = (() => {
  const beam = new THREE.ConeGeometry(2.6, 16, 16, 1, true);
  beam.rotateX(Math.PI / 2); // apex (+Y) → +Z …
  beam.translate(0, 0, -8); // … then the apex sits at the lamp and the cone opens forward (−Z)
  const tyre = (w: number) => new THREE.CylinderGeometry(WHEEL_R, WHEEL_R, w, 20).rotateZ(Math.PI / 2);
  return {
    chassis: new THREE.BoxGeometry(1.1, 0.35, 8.2),
    cab: new RoundedBoxGeometry(2.45, 2.1, 2.3, 3, 0.2),
    body: new RoundedBoxGeometry(2.5, 2.05, 5.5, 3, 0.12),
    windscreen: new THREE.BoxGeometry(2.1, 0.85, 0.04),
    sideWindow: new THREE.BoxGeometry(0.04, 0.72, 1.25),
    grille: new THREE.BoxGeometry(1.5, 0.6, 0.05),
    lamp: new THREE.BoxGeometry(0.36, 0.22, 0.05),
    bumper: new THREE.BoxGeometry(2.55, 0.32, 0.3),
    mirrorArm: new THREE.BoxGeometry(0.3, 0.04, 0.04),
    mirror: new THREE.BoxGeometry(0.06, 0.38, 0.22),
    lightBar: new RoundedBoxGeometry(0.9, 0.18, 0.32, 2, 0.06),
    stripeBody: new THREE.BoxGeometry(2.53, 0.14, 5.52),
    stripeCab: new THREE.BoxGeometry(2.48, 0.14, 2.32),
    door: new THREE.BoxGeometry(0.03, 1.45, 1.55),
    hatch: new THREE.BoxGeometry(1.2, 0.1, 1.2),
    reel: new THREE.CylinderGeometry(0.42, 0.42, 0.85, 16).rotateZ(Math.PI / 2),
    reelSide: new THREE.CylinderGeometry(0.55, 0.55, 0.04, 16).rotateZ(Math.PI / 2),
    rail: new THREE.CylinderGeometry(0.03, 0.03, 5.0, 5).rotateX(Math.PI / 2),
    post: new THREE.CylinderGeometry(0.03, 0.03, 0.3, 5),
    tailLamp: new THREE.BoxGeometry(0.25, 0.3, 0.05),
    step: new THREE.BoxGeometry(2.3, 0.12, 0.4),
    flap: new THREE.BoxGeometry(0.5, 0.5, 0.03),
    tyreFront: tyre(0.36),
    tyreRear: tyre(0.6), // dual rear wheels drawn as one wide tyre
    rim: new THREE.CylinderGeometry(0.33, 0.33, 0.02, 12).rotateZ(Math.PI / 2),
    hubNut: new THREE.CylinderGeometry(0.1, 0.1, 0.06, 6).rotateZ(Math.PI / 2),
    lug: new THREE.BoxGeometry(0.03, 0.22, 0.1),
    beam,
  };
})();

/** How the engine moves this frame, written by Units.tsx. */
export interface DriveState {
  roll: number; // wheel turn angle (rad), from the distance driven / WHEEL_R
  steer: number; // front wheel angle (rad), + = to the left
}

function Wheel({ x, rear, spinRef }: { x: number; rear?: boolean; spinRef: (g: THREE.Group | null) => void }) {
  const side = Math.sign(x);
  const half = (rear ? 0.6 : 0.36) / 2 + 0.01;
  return (
    <group ref={spinRef}>
      <mesh geometry={rear ? ENGINE.tyreRear : ENGINE.tyreFront} material={MAT.rubber} castShadow />
      <mesh geometry={ENGINE.rim} material={MAT.steel} position={[side * half, 0, 0]} />
      <mesh geometry={ENGINE.hubNut} material={MAT.chrome} position={[side * (half + 0.02), 0, 0]} />
      {/* a spoke mark, so the turning is visible */}
      <mesh geometry={ENGINE.lug} material={MAT.darkMetal} position={[side * (half + 0.01), 0.2, 0]} />
    </group>
  );
}

/** A fire engine, or with `carrier` the hand crew's own transport (V3; D140: hand crews have no tank and no hose): the
 * same 4×4 chassis in olive drab with passenger windows along the body instead of equipment lockers, no hose reel. */
export function FireEngine({ crew, drive, carrier = false }: { crew: React.RefObject<THREE.Group>; drive: React.MutableRefObject<DriveState>; carrier?: boolean }) {
  const lightA = useRef<THREE.MeshStandardMaterial>(null);
  const lightB = useRef<THREE.MeshStandardMaterial>(null);
  const spinning = useRef<(THREE.Group | null)[]>([]);
  const steering = useRef<(THREE.Group | null)[]>([]);
  const red = paint(carrier ? "#56633f" : "#c0161f");
  useFrame(({ clock }) => {
    const on = Math.sin(clock.elapsedTime * 12) > 0;
    if (lightA.current) lightA.current.emissiveIntensity = on ? 4 : 0.2;
    if (lightB.current) lightB.current.emissiveIntensity = on ? 0.2 : 4;
    for (const w of spinning.current) if (w) w.rotation.x = -drive.current.roll; // rolling forward (−Z)
    for (const s of steering.current) if (s) s.rotation.y = drive.current.steer;
    const night = nightAmount();
    MAT.head.emissiveIntensity = 0.3 + 4 * night;
    MAT.tail.emissiveIntensity = 0.2 + 2 * night;
    BEAM_MAT.opacity = 0.07 * night;
  });
  const wheels: [number, number, boolean][] = [
    [-1.08, -2.85, false],
    [1.08, -2.85, false],
    [-0.95, 2.15, true],
    [0.95, 2.15, true],
  ];
  return (
    <group>
      <mesh geometry={ENGINE.chassis} material={MAT.darkMetal} position={[0, 0.78, 0.1]} />
      {/* cab */}
      <mesh geometry={ENGINE.cab} material={red} position={[0, 1.95, -2.95]} castShadow />
      <mesh geometry={ENGINE.stripeCab} material={MAT.white} position={[0, 1.3, -2.95]} />
      <mesh geometry={ENGINE.windscreen} material={MAT.glass} position={[0, 2.45, -4.1]} rotation={[-0.08, 0, 0]} />
      {[-1.23, 1.23].map((x) => (
        <group key={x}>
          <mesh geometry={ENGINE.sideWindow} material={MAT.glass} position={[x, 2.45, -2.85]} />
          <mesh geometry={ENGINE.mirrorArm} material={MAT.darkMetal} position={[x + Math.sign(x) * 0.15, 2.3, -3.85]} />
          <mesh geometry={ENGINE.mirror} material={MAT.darkMetal} position={[x + Math.sign(x) * 0.32, 2.35, -3.85]} />
          <mesh geometry={ENGINE.lamp} material={MAT.head} position={[Math.sign(x) * 0.88, 1.32, -4.12]} />
          <mesh geometry={ENGINE.beam} material={BEAM_MAT} position={[Math.sign(x) * 0.88, 1.32, -4.15]} rotation={[0.06, 0, 0]} />
        </group>
      ))}
      <mesh geometry={ENGINE.grille} material={MAT.darkMetal} position={[0, 1.4, -4.11]} />
      <mesh geometry={ENGINE.bumper} material={MAT.chrome} position={[0, 0.85, -4.2]} />
      <mesh geometry={ENGINE.lightBar} position={[-0.5, 3.08, -2.9]}>
        <meshStandardMaterial ref={lightA} color="#ff2222" emissive="#ff2222" />
      </mesh>
      <mesh geometry={ENGINE.lightBar} position={[0.5, 3.08, -2.9]}>
        <meshStandardMaterial ref={lightB} color="#2255ff" emissive="#2255ff" />
      </mesh>
      {/* rear body: compartments, stripe, hose reel, roof rails */}
      <mesh geometry={ENGINE.body} material={red} position={[0, 1.95, 1.0]} castShadow />
      <mesh geometry={ENGINE.stripeBody} material={MAT.white} position={[0, 1.08, 1.0]} />
      {carrier
        ? [-1.255, 1.255].flatMap((x) =>
            [-0.85, 0.95, 2.75].map((z) => <mesh key={`${x}${z}`} geometry={ENGINE.sideWindow} material={MAT.glass} position={[x, 2.45, z]} scale={[1, 1, 1.2]} />),
          )
        : [-1.255, 1.255].flatMap((x) =>
            [-0.85, 0.95, 2.75].map((z) => <mesh key={`${x}${z}`} geometry={ENGINE.door} material={SHUTTER_MAT} position={[x, 2.0, z]} />),
          )}
      {!carrier && (
        <>
          <mesh geometry={ENGINE.hatch} material={MAT.darkMetal} position={[0, 3.02, 0.3]} />
          <mesh geometry={ENGINE.reel} material={MAT.hose} position={[0, 3.45, 2.5]} />
          {[-0.45, 0.45].map((x) => (
            <mesh key={x} geometry={ENGINE.reelSide} material={MAT.steel} position={[x, 3.45, 2.5]} />
          ))}
        </>
      )}
      {[-1.15, 1.15].map((x) => (
        <group key={x}>
          <mesh geometry={ENGINE.rail} material={MAT.chrome} position={[x, 3.28, 1.0]} />
          {[-1.3, 1.0, 3.3].map((z) => (
            <mesh key={z} geometry={ENGINE.post} material={MAT.chrome} position={[x, 3.13, z]} />
          ))}
          <mesh geometry={ENGINE.tailLamp} material={MAT.tail} position={[Math.sign(x) * 1.0, 1.35, 3.77]} />
          <mesh geometry={ENGINE.flap} material={MAT.rubber} position={[Math.sign(x) * 0.95, 0.55, 2.85]} />
        </group>
      ))}
      <mesh geometry={ENGINE.step} material={MAT.darkMetal} position={[0, 0.72, 3.95]} />
      {/* wheels: all turn with the distance driven, the front pair steers */}
      {wheels.map(([x, z, rear], i) => (
        <group key={i} position={[x, WHEEL_R, z]}>
          <group ref={(g) => (steering.current[i] = rear ? null : g)}>
            <Wheel x={x} rear={rear} spinRef={(g) => (spinning.current[i] = g)} />
          </group>
        </group>
      ))}
      {/* the crew, shown in front of the truck while working */}
      <group ref={crew} visible={false}>
        {[-3, -1, 1, 3].map((x, i) => (
          <Firefighter key={x} x={x} z={-7 - (i % 2) * 1.2} phase={i * 1.7} />
        ))}
      </group>
    </group>
  );
}

// ---------- fire shelter (V3: a crew caught by the fire)

/** A deployed fire shelter: the aluminised tent a caught firefighter lies under (≈ 2.2 m long, 0.4 m high). One
 * geometry and material for every shelter; Units.tsx places them where the caught crew is recorded. */
export const SHELTER = {
  geometry: new THREE.CylinderGeometry(0.45, 0.45, 2.2, 14, 1, false, 0, Math.PI).rotateZ(Math.PI / 2).rotateY(Math.PI / 2).scale(1, 0.9, 1),
  material: new THREE.MeshStandardMaterial({ color: "#d8d9d6", metalness: 0.85, roughness: 0.3 }),
};

// ---------- drone (small quadcopter, 1.6 m with rotors)

export function Drone({ color, spin }: { color: string; spin: React.MutableRefObject<number> }) {
  const props = useRef<(THREE.Mesh | null)[]>([]);
  const led = useRef<THREE.MeshStandardMaterial>(null);
  useFrame(({ clock }, dt) => {
    props.current.forEach((p, i) => p && (p.rotation.y += dt * (i % 2 ? 50 : -50) * spin.current));
    if (led.current) led.current.emissiveIntensity = Math.sin(clock.elapsedTime * 6) > 0.6 ? 6 : 0.3;
  });
  const arms = [Math.PI / 4, (3 * Math.PI) / 4, (5 * Math.PI) / 4, (7 * Math.PI) / 4];
  return (
    <group>
      <mesh castShadow material={MAT.darkMetal}>
        <boxGeometry args={[0.45, 0.16, 0.7]} />
      </mesh>
      <mesh position={[0, 0.1, 0]} material={paint(color)}>
        <boxGeometry args={[0.3, 0.06, 0.5]} />
      </mesh>
      {arms.map((a, i) => {
        const x = Math.cos(a) * 0.62;
        const z = Math.sin(a) * 0.62;
        return (
          <group key={a}>
            <mesh position={[x / 2, 0, z / 2]} rotation={[0, -a, 0]} material={MAT.darkMetal}>
              <boxGeometry args={[0.62, 0.05, 0.06]} />
            </mesh>
            <mesh ref={(m) => (props.current[i] = m)} position={[x, 0.08, z]} material={MAT.blade}>
              <boxGeometry args={[0.5, 0.01, 0.05]} />
            </mesh>
            <mesh position={[x, 0.08, z]} rotation={[-Math.PI / 2, 0, 0]}>
              <circleGeometry args={[0.25, 16]} />
              <meshBasicMaterial color="#000" transparent opacity={0.15} depthWrite={false} side={THREE.DoubleSide} />
            </mesh>
          </group>
        );
      })}
      {/* gimbal camera + blinking light */}
      <mesh position={[0, -0.16, -0.22]} material={MAT.glass}>
        <sphereGeometry args={[0.1, 10, 8]} />
      </mesh>
      <mesh position={[0, -0.08, 0.32]}>
        <sphereGeometry args={[0.05, 8, 6]} />
        <meshStandardMaterial ref={led} color="#ff3030" emissive="#ff3030" />
      </mesh>
    </group>
  );
}
