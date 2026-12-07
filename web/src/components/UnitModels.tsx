// The unit models (D127, V3b D192, viewer only).
//
// From vetted model files (Polyfork, CC BY 4.0, web/ASSETS.md; loaded and prepared once in lib/unitAssets.ts):
// - Helicopter: a utility helicopter at Bell 212 / Huey II size in the Lebanese Air Force's two-tone, main and tail
//   rotor turning (a blur disc when fast), navigation lights (red = left, green = right), a flashing red
//   anti-collision beacon and a white tail strobe, and our Bambi bucket on its long line (the pendulum, V3).
// - Firefighters: one rigged person (31 bones) with the file's Idle and Walk clips. Walk is driven by the metres the
//   figure has walked along the recorded walk (no sliding feet at any playback speed, still when paused); work is a pose
//   added on top in code (the file has no work clip): digging line with the tool, or holding the hose. Civil Defence
//   engine crews in a navy uniform with reflective stripes and a yellow helmet, army hand crews in olive.
// - Crew truck: the hand crew's transport (D140: no tank, no hose), an army 2½-ton cargo truck; the crew climbs in and
//   out over the tailgate. Six wheels turning, the front pair steering.
// Built from primitives here: the 4×4 wildland fire engine (≈ 8.6 m), the fire shelter, the drone.
// Sizes are true size (REALISM_BRIEF Part C). Lengths in metres, nose towards −Z, +X = the vehicle's right.

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { clone as cloneSkinned } from "three/examples/jsm/utils/SkeletonUtils.js";
import { loadUnitAssets, type FigureAsset, type UnitAssets } from "../lib/unitAssets";
import { MAT, nightAmount, paint } from "../lib/vehicleLook";

const v2 = (x: number, y: number) => new THREE.Vector2(x, y);

/** The vetted models, once loaded (null until then: the units draw their map symbols meanwhile). */
export function useUnitAssets(): UnitAssets | null {
  const [assets, setAssets] = useState<UnitAssets | null>(null);
  useEffect(() => {
    let alive = true;
    loadUnitAssets()
      .then((a) => alive && setAssets(a))
      .catch((e) => console.warn("Unit models not loaded.", e));
    return () => {
      alive = false;
    };
  }, []);
  return assets;
}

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

// ---------- helicopter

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

const BUCKET_GEO = (() => {
  const bucket = new THREE.LatheGeometry([v2(0.06, -0.9), v2(0.7, -0.86), v2(0.95, -0.55), v2(1.05, 0.35), v2(1.0, 0.82), v2(1.06, 0.9)], 18);
  // Bucket cables: 8 lines from the rim (0.9 m above the bucket centre) to the swivel 1.7 m higher.
  const cables: number[] = [];
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * Math.PI * 2;
    cables.push(Math.cos(a) * 1.02, 0.9, Math.sin(a) * 1.02, 0, 2.6, 0);
  }
  const cableGeo = new THREE.BufferGeometry();
  cableGeo.setAttribute("position", new THREE.Float32BufferAttribute(cables, 3));
  return {
    bucket,
    cables: cableGeo,
    line: new THREE.CylinderGeometry(0.03, 0.03, 8.2, 4),
    light: new THREE.SphereGeometry(0.11, 8, 6),
    disc: new THREE.CircleGeometry(1, 48).rotateX(-Math.PI / 2),
    tailDisc: new THREE.CircleGeometry(1, 24).rotateY(Math.PI / 2),
  };
})();
const CABLE_MAT = new THREE.LineBasicMaterial({ color: "#1a1a1a" });
const STROBE = new THREE.MeshStandardMaterial({ color: "#ffffff", emissive: "#ffffff", emissiveIntensity: 0 });
const BEACON = new THREE.MeshStandardMaterial({ color: "#ff2020", emissive: "#ff2020", emissiveIntensity: 0 });
// Lights are shared by every helicopter, so they blink in step; set once per frame by whichever helicopter runs first.
let lightsFrame = -1;

interface HeliProps {
  assets: UnitAssets | null;
  spin: React.MutableRefObject<number>; // rotor speed 0 (stopped) … 1 (flight)
  bucket: React.RefObject<THREE.Group>; // shown while flying (Units.tsx)
  swing: React.RefObject<THREE.Group>; // the bucket's pendulum, turned by Units.tsx so it hangs plumb
}

export function Helicopter({ assets, spin, bucket, swing }: HeliProps) {
  const rotor = useRef<THREE.Group>(null);
  const tail = useRef<THREE.Group>(null);
  const disc = useRef<THREE.MeshBasicMaterial>(null);
  const tailDisc = useRef<THREE.MeshBasicMaterial>(null);
  useFrame(({ clock }, dt) => {
    const s = spin.current;
    if (rotor.current) rotor.current.rotation.y += dt * 28 * s; // ≈ 324 rpm would alias; 28 rad/s reads as "turning"
    if (tail.current) tail.current.rotation.x += dt * 60 * s;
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
  const h = assets?.heli;
  return (
    <group>
      {h && (
        <>
          <mesh geometry={h.airframe} material={MAT.modelPaint} castShadow />
          <group ref={rotor} position={h.rotor.at}>
            <mesh geometry={h.rotor.geometry} material={MAT.modelPaint} castShadow />
          </group>
          <mesh geometry={BUCKET_GEO.disc} position={[h.rotor.at.x, h.rotor.at.y + 0.05, h.rotor.at.z]} scale={[h.rotorRadius, 1, h.rotorRadius]} renderOrder={2}>
            <meshBasicMaterial ref={disc} map={ROTOR_BLUR} transparent opacity={0} depthWrite={false} side={THREE.DoubleSide} />
          </mesh>
          <group ref={tail} position={h.tail.at}>
            <mesh geometry={h.tail.geometry} material={MAT.modelPaint} />
          </group>
          <mesh geometry={BUCKET_GEO.tailDisc} position={h.tail.at} scale={1.3}>
            <meshBasicMaterial ref={tailDisc} map={ROTOR_BLUR} transparent opacity={0} depthWrite={false} side={THREE.DoubleSide} />
          </mesh>
          <mesh geometry={BUCKET_GEO.light} material={MAT.navRed} position={h.navLeft} />
          <mesh geometry={BUCKET_GEO.light} material={MAT.navGreen} position={h.navRight} />
          <mesh geometry={BUCKET_GEO.light} material={BEACON} position={h.beacon} />
          <mesh geometry={BUCKET_GEO.light} material={STROBE} position={h.strobe} />
        </>
      )}
      {/* Bambi bucket: 8.2 m line from the belly hook, cables, bucket (bottom 13.5 m below the origin, tracks.ts heli.dip) */}
      <group ref={bucket}>
        <group ref={swing} position={[0, -1.9, 0]}>
          <mesh geometry={BUCKET_GEO.line} material={MAT.rope} position={[0, -4.1, 0]} />
          <group position={[0, -10.7, 0]}>
            <lineSegments geometry={BUCKET_GEO.cables} material={CABLE_MAT} />
            <mesh geometry={BUCKET_GEO.bucket} material={MAT.bucket} castShadow />
          </group>
        </group>
      </group>
    </group>
  );
}

// ---------- firefighters

/** What a crew is doing, written by Units.tsx every frame and read by each of its figures. */
export interface CrewPose {
  walk: number; // 0 standing … 1 walking (blended)
  work: 0 | 1 | 2; // 0 waiting (idle) · 1 digging line · 2 on the hose
  workers: number; // how many figures from the front of the file do the work (the rest wait)
  gaits: Float32Array; // metres each figure has walked along the recorded walk
  clock: number; // seconds of playback (advances only while playing: a paused replay stands still)
}
export const makeCrewPose = (n: number): CrewPose => ({ walk: 0, work: 0, workers: n, gaits: new Float32Array(n), clock: 0 });

const STRIDE_M = 1.4; // one Walk clip cycle (two steps) per 1.4 m walked 🔴
const DIG_S = 1.6; // one stroke of the tool 🔴
const FIGURE_LOD_M = 700; // beyond this the figures are a few pixels: their pose is not updated
// Work poses (radians, added to the Idle clip in each bone's own frame; tuned on the file's rig): the tool raised,
// the stroke down, the hose held in front at chest height. Demo fix 2026-12-07: the stroke bent the back 0.7 rad on top
// of the Idle lean and the figures read as lying on the ground; the trunk now leans at most 0.45 rad (≈ 26°, a natural
// tool swing, the head always above the hips) and the arms carry the stroke.
type Pose = Record<string, [number, number, number]>;
const DIG_UP: Pose = { Spine: [0.1, 0, 0], RightArm: [0, 1.7, 0], LeftArm: [0, -1.7, 0] };
const DIG_DOWN: Pose = { Spine: [0.33, 0, 0], Spine1: [0.12, 0, 0], RightArm: [0, 0.8, 0], LeftArm: [0, -0.8, 0], RightForeArm: [0, 0.4, 0], LeftForeArm: [0, -0.4, 0] };
const HOSE: Pose = { Spine: [0.12, 0, 0], RightArm: [0, 1.2, 0], LeftArm: [0, -1.2, 0], RightForeArm: [0, 0.6, 0], LeftForeArm: [0, -0.6, 0] };
const POSE_BONES = ["Spine", "Spine1", "RightArm", "LeftArm", "RightForeArm", "LeftForeArm"];
const ZERO: [number, number, number] = [0, 0, 0];
const tmpEuler = new THREE.Euler();
const tmpQuat = new THREE.Quaternion();
const tmpVec = new THREE.Vector3();

/** Digging stroke 0 … 1 (1 = tool up): a slow lift, a quick chop down. */
function stroke(phase: number): number {
  return phase < 0.65 ? THREE.MathUtils.smoothstep(phase, 0, 0.65) : 1 - THREE.MathUtils.smoothstep(phase, 0.65, 0.8);
}

/** One firefighter (index `index` in its crew's file). Faces −Z, feet at the origin. */
export function Figure({ asset, pose, index }: { asset: FigureAsset; pose: React.MutableRefObject<CrewPose>; index: number }) {
  const rig = useMemo(() => {
    const root = cloneSkinned(asset.template);
    const mixer = new THREE.AnimationMixer(root);
    const idle = mixer.clipAction(asset.idle);
    const walk = mixer.clipAction(asset.walk);
    idle.play();
    walk.play();
    const bones = POSE_BONES.map((n) => root.getObjectByName(n) ?? null);
    return { root, mixer, idle, walk, bones, last: { gait: NaN, clock: NaN, walk: NaN, work: -1 } };
  }, [asset]);
  useEffect(
    () => () => {
      rig.mixer.stopAllAction();
    },
    [rig],
  );
  useFrame(({ camera }) => {
    const { root, mixer, idle, walk, bones } = rig;
    // Shown at all (the crew and this figure), and close enough to see?
    for (let o: THREE.Object3D | null = root; o; o = o.parent) if (!o.visible) return;
    root.getWorldPosition(tmpVec);
    if (tmpVec.distanceTo(camera.position) > FIGURE_LOD_M) return;
    const p = pose.current;
    const w = p.walk;
    // Nothing moved since the last pose (paused, or standing still at the same minute): keep it, skip the skinning work.
    const last = rig.last;
    if (last.gait === p.gaits[index] && last.clock === p.clock && last.walk === w && last.work === p.work) return;
    last.gait = p.gaits[index];
    last.clock = p.clock;
    last.walk = w;
    last.work = p.work;
    walk.setEffectiveWeight(w);
    idle.setEffectiveWeight(1 - w);
    const wd = asset.walk.duration;
    walk.time = ((((p.gaits[index] / STRIDE_M) * wd) % wd) + wd) % wd;
    idle.time = (p.clock + index * 0.9) % asset.idle.duration;
    mixer.update(0);
    // Work on top of the idle pose, faded out while walking.
    const works = p.work !== 0 && index < p.workers ? 1 - w : 0;
    if (works <= 0.001) return;
    let a: Pose, b: Pose, k: number;
    if (p.work === 1) {
      k = stroke((p.clock / DIG_S + index * 0.37) % 1); // the crew's strokes out of step
      a = DIG_DOWN;
      b = DIG_UP;
    } else {
      k = 0;
      a = HOSE;
      b = HOSE;
    }
    for (let i = 0; i < bones.length; i++) {
      const bone = bones[i];
      if (!bone) continue;
      const pa = a[POSE_BONES[i]] ?? ZERO;
      const pb = b[POSE_BONES[i]] ?? ZERO;
      const sway = p.work === 2 && i === 0 ? 0.05 * Math.sin(p.clock * 1.3 + index) : 0; // working the nozzle
      tmpEuler.set((pa[0] + (pb[0] - pa[0]) * k) * works, ((pa[1] + (pb[1] - pa[1]) * k) + sway) * works, (pa[2] + (pb[2] - pa[2]) * k) * works);
      bone.quaternion.multiply(tmpQuat.setFromEuler(tmpEuler));
    }
  });
  return <primitive object={rig.root} />;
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
export const ENGINE_TAIL_M = 4.2; // the engine's rear step: where its crew gets on and off (behind the centre)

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

/** How the truck moves this frame, written by Units.tsx. */
export interface DriveState {
  roll: number; // distance driven / WHEEL_R (rad); a truck with other wheels scales it by WHEEL_R / its radius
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

/** The crew standing in front of the engine while it works from the road with no walk recorded (Units.tsx). */
const AT_FRONT: [number, number][] = [
  [-3, -7],
  [-1, -8.2],
  [1, -7],
  [3, -8.2],
];

/** The wildland fire engine (Civil Defence), with its crew of four standing in front while it works from the road. */
export function FireEngine({ crew, drive, figure, pose }: { crew: React.RefObject<THREE.Group>; drive: React.MutableRefObject<DriveState>; figure: FigureAsset | null; pose: React.MutableRefObject<CrewPose> }) {
  const lightA = useRef<THREE.MeshStandardMaterial>(null);
  const lightB = useRef<THREE.MeshStandardMaterial>(null);
  const spinning = useRef<(THREE.Group | null)[]>([]);
  const steering = useRef<(THREE.Group | null)[]>([]);
  const red = paint("#c0161f");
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
      {[-1.255, 1.255].flatMap((x) => [-0.85, 0.95, 2.75].map((z) => <mesh key={`${x}${z}`} geometry={ENGINE.door} material={SHUTTER_MAT} position={[x, 2.0, z]} />))}
      <mesh geometry={ENGINE.hatch} material={MAT.darkMetal} position={[0, 3.02, 0.3]} />
      <mesh geometry={ENGINE.reel} material={MAT.hose} position={[0, 3.45, 2.5]} />
      {[-0.45, 0.45].map((x) => (
        <mesh key={x} geometry={ENGINE.reelSide} material={MAT.steel} position={[x, 3.45, 2.5]} />
      ))}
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
      {/* the crew, shown in front of the truck while working from the road */}
      <group ref={crew} visible={false}>
        {figure &&
          AT_FRONT.map(([x, z], i) => (
            <group key={i} position={[x, 0, z]}>
              <Figure asset={figure} pose={pose} index={i} />
            </group>
          ))}
      </group>
    </group>
  );
}

// ---------- crew truck (the hand crew's transport: an army 2½-ton cargo truck)

/** The hand crew's truck. `drive.roll` is in fire-engine wheel turns (WHEEL_R); it is rescaled to this truck's tyres. */
export function CrewTruck({ assets, drive }: { assets: UnitAssets | null; drive: React.MutableRefObject<DriveState> }) {
  const spinning = useRef<(THREE.Group | null)[]>([]);
  const steering = useRef<(THREE.Group | null)[]>([]);
  const t = assets?.truck;
  useFrame(() => {
    if (!t) return;
    const roll = (drive.current.roll * WHEEL_R) / t.wheelR;
    for (const w of spinning.current) if (w) w.rotation.x = -roll;
    for (const s of steering.current) if (s) s.rotation.y = drive.current.steer;
  });
  if (!t) return null;
  return (
    <group>
      <mesh geometry={t.body} material={MAT.modelPaint} castShadow />
      {t.wheels.map((w, i) => (
        <group key={i} position={w.at}>
          <group ref={(g) => (steering.current[i] = w.steer ? g : null)}>
            <group ref={(g) => (spinning.current[i] = g)}>
              <mesh geometry={w.geometry} material={MAT.modelPaint} castShadow />
            </group>
          </group>
        </group>
      ))}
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

