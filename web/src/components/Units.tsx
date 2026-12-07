// Helicopters, fire engines and hand-crew trucks with their crews, and drones. The models are in UnitModels.tsx (the
// helicopter, firefighters and crew truck from vetted model files, D192; engine and drone from primitives), the route / dust effects in UnitFx.tsx (D127); this file places them and drives their moving parts
// (rotor speed, bucket swing, wheel roll and steering from the recorded path).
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
// Crews: the engine carries the crew; while the unit is "working" from the road (ATTACK: the hose) the firefighters
// stand in a line in front of the truck. When the simulator records the crew on foot (`crew`, D103), it is drawn as its
// own small group walking the recorded path while the truck waits on the road (D122; nothing is guessed from the
// truck's distance to the road any more). The truck tilts with the slope it stands on.

import { carriesWater, modeLabel, unitShortName } from "../lib/labels";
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
import { roadNet } from "../lib/roads";
import { SCENE_CREWS } from "../lib/probe";
import { SELECTED, SYMBOL_LAYER } from "../lib/selection";

/** World X/Z → episode metres (x, y), for the check report. Only runs for crews, once a frame. */
const fromWorldXY = (info: TerrainInfo, wx: number, wz: number): [number, number] => [wx + info.half, wz + info.half];
import { SKY } from "../lib/sky";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { arcAt, crewArc, crewPointAt, makeSample, sampleCrew, sampleSwing, sampleTrack, type CrewArc, type Track } from "../lib/tracks";
import type { Playhead } from "./Director";
import { Downwash, downwashAmount, DustTrail, RouteLine } from "./UnitFx";
import { BLOB, CrewTruck, Drone, ENGINE_TAIL_M, Figure, FireEngine, Helicopter, makeCrewPose, SHELTER, useUnitAssets, WHEEL_R, WHEELBASE_M, type CrewPose, type DriveState } from "./UnitModels";
import { baseToEpisode, DECK_H_M, helibaseLayout, PAD_COUNT, padX, type HelibaseLayout } from "../lib/helibase";
import type { UnitAssets } from "../lib/unitAssets";

const MODEL_LENGTH = { heli: 17, crew: 9, drone: 1.6 } as const; // model size in metres (drawn 1:1)
const ICON_PX = { heli: 26, crew: 22, drone: 18 } as const; // icon diameter on screen
const ICON_GLYPH = { heli: "H", crew: "E", drone: "D" } as const;
const ICON_NEAR = 800; // m camera distance: below this, only the true-size model
const ICON_FAR = 1300; // m: above this, the icon is fully shown (the model stays, true size)
const SPREAD_M = { heli: 22, crew: 14, drone: 12 } as const; // heli: 17 m rotor + 5 m; 3 side by side stay within a cell
const SKID = { heli: 2.0, crew: 0.2, drone: 0.2 } as const; // model origin above its skids/wheels (× scale)
const OVERLAP_M = 5; // units closer than this are treated as "same spot"
const MAX_STEER = 0.6; // rad, a truck's front wheel lock
const SCRUB_M = 40; // a jump longer than this in one frame is a timeline scrub: the wheels do not spin through it
const SHADOW_M = { heli: 11, crew: 0, drone: 1.4 } as const; // soft contact shadow under an aircraft (diameter)
// V3 crews in single file on their recorded walk: the lead is exactly on the record, the others follow at these
// distances behind it along the same walk (gaps shrink a little towards the back, so the file reads as people, not a
// metronome). An engine crew is 4; a hand crew (~20 people, D140) is drawn as 8. 🔴 viewer assumptions.
const FILE_M = { engine: [0, 2.4, 4.5, 6.3], hand: [0, 2.4, 4.6, 6.6, 8.4, 10.0, 11.5, 12.9] } as const;
const AT_TRUCK_M = 5; // a recorded crew this close to the truck's centre is "at the truck" 🔴
const SIDE_M = 5.5; // … and stands this far out from the truck's centre line: beside the body (2.5 m wide) and outside
// the halo ring (4.5 m, drawn over everything), still inside the truck's cell 🔴
const STATE_RGB = { caught: "#ff3b30", retreat: "#f5a623" } as const; // map-symbol colours of the two alarm states
// V3b (D192): helicopters at the helibase stand on their own pad (lib/helibase.ts), facing into the wind. Within
// PARK_NEAR_M of the recorded base point the pad offset applies fully; it fades out by PARK_FAR_M on the way out, and
// the turn into the wind happens in the last PARK_TURN_AGL_M of the descent (a pedal turn), undone on the climb. 🔴
const PARK_ROW_M = 10; // stacked trucks: row depth (a 9 m engine + 1 m) 🔴
const PARK_LANE_M = [0, 4, -4] as const; // … and the three lanes, 4 m apart (a 2.5 m truck + 1.5 m) 🔴
const PARK_NEAR_M = 80;
const PARK_FAR_M = 600;
const PARK_TURN_AGL_M = 30;
// V3b: the crew gets off and on at the back of its truck. A figure the record puts within TAIL_BLEND_M of the truck's
// centre is drawn on the line from the tailgate to its recorded point (at the centre: at the tailgate). 🔴
const TAIL_BLEND_M = 7;
// Demo fix 2026-12-07: figures closer than this are spread sideways (a short walk clamps several of them to its start
// point, and the tailgate blend pulls them together), so no two firefighters stand inside each other. 🔴
const CREW_GAP_M = 1.1;
const HOSE_HANDS = 2; // on the hose: the nozzle operator and the one behind; the others wait (🔴 crew of 4–6)
const CHEVRON_PX = 30; // retreat chevron, constant screen size (a map symbol)
/** Reduced motion asked for: the caught ring stays red and enlarged instead of beating. */
const REDUCED_MOTION = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Keep CREW_GAP_M between the shown figures of a file: a figure too close to one before it steps sideways (left, then
 * right, then further out), across the way it faces. Front figures keep their place; no allocation. */
function spreadFile(xy: Float32Array, face: Float32Array, on: Float32Array | Uint8Array, n: number): void {
  for (let j = 1; j < n; j++) {
    if (!on[j]) continue;
    const bx = xy[2 * j];
    const by = xy[2 * j + 1];
    const sx = Math.cos(face[j]); // across the facing direction (face = atan2(dx, dy))
    const sy = -Math.sin(face[j]);
    for (let k = 0; k < 7; k++) {
      const off = k === 0 ? 0 : Math.ceil(k / 2) * CREW_GAP_M * (k % 2 ? 1 : -1);
      const x = bx + sx * off;
      const y = by + sy * off;
      let clear = true;
      for (let i = 0; i < j && clear; i++) if (on[i] && Math.hypot(xy[2 * i] - x, xy[2 * i + 1] - y) < CREW_GAP_M) clear = false;
      if (clear || k === 6) {
        xy[2 * j] = x;
        xy[2 * j + 1] = y;
        break;
      }
    }
  }
}

/** One chevron (^) of the retreat symbol, 1 unit wide, pointing +Y in its plane, its tip at `y` + 0.3. */
function chevron(y: number): THREE.ShapeGeometry {
  const s = new THREE.Shape();
  s.moveTo(-0.5, y - 0.35);
  s.lineTo(0, y + 0.05);
  s.lineTo(0.5, y - 0.35);
  s.lineTo(0.5, y - 0.1);
  s.lineTo(0, y + 0.3);
  s.lineTo(-0.5, y - 0.1);
  s.closePath();
  return new THREE.ShapeGeometry(s);
}
/** The double chevron, laid flat over a retreating unit and turned to point the way it drives. Built once. */
const CHEVRONS = [chevron(0.2), chevron(-0.25)];
const CHEVRON_MAT = new THREE.MeshBasicMaterial({ color: STATE_RGB.retreat, transparent: true, opacity: 0.95, depthTest: false, depthWrite: false, side: THREE.DoubleSide });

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

// ---------- one unit: positioning, attitude, scaling, marker, label

interface UnitProps {
  map: MapFile;
  index: number;
  unit: EpisodeUnit;
  tracks: Track[];
  siblings: number[]; // indices of the other units of the same type (for the side-by-side offset)
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  bus: CameraBus;
  showLabels: boolean;
  assets: UnitAssets | null;
  base: HelibaseLayout | null;
}

function Unit({ map, index, unit, tracks, siblings, replay, playhead, info, bus, showLabels, assets, base }: UnitProps) {
  const outer = useRef<THREE.Group>(null); // world position (followed by the camera)
  const model = useRef<THREE.Group>(null); // attitude + screen-size scale
  const marker = useRef<THREE.Group>(null); // ring on the ground
  const tether = useRef<THREE.Mesh>(null); // line from the ground up to an aircraft
  const scan = useRef<THREE.Mesh>(null); // drone camera footprint
  const crew = useRef<THREE.Group>(null);
  const foot = useRef<THREE.Group>(null); // the engine's crew on foot, away from the truck (D111)
  const crewAt = useMemo(() => ({ x: 0, y: 0, out: false }), []);
  const bucket = useRef<THREE.Group>(null);
  const swing = useRef<THREE.Group>(null); // the bucket's pendulum
  const spin = useRef(0);
  const drive = useRef<DriveState>({ roll: 0, steer: 0 });
  const last = useRef({ s: NaN, h: 0 }); // previous frame's arc length and heading (wheels, steering, dust)
  const wash = useRef(0); // downwash strength 0–1
  const washAt = useRef<THREE.Group>(null);
  const dust = useRef({ x: 0, y: 0, wx: 0, wy: 0, wz: 0, speed: 0 });
  const shadow = useRef<THREE.Mesh>(null);
  const shadowMat = useMemo(() => new THREE.MeshBasicMaterial({ map: BLOB, transparent: true, opacity: 0.5, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4 }), []);
  useEffect(() => () => shadowMat.dispose(), [shadowMat]);
  const labelAnchor = useRef<THREE.Group>(null);
  const icon = useRef<THREE.Sprite>(null);
  const label = useRef<HTMLDivElement>(null);
  const sample = useMemo(makeSample, []);
  const other = useMemo(makeSample, []);
  const type: UnitTypeName = unit.type;
  const color = UNIT_COLORS[type];
  const track = tracks[index];
  // V3: the crew in single file, its fire shelters when caught, the alarm symbols, the recorded target.
  const engine = type === "crew" && carriesWater(unit.id); // a fire engine; otherwise a hand crew (D140)
  const file: readonly number[] = type === "crew" ? (engine ? FILE_M.engine : FILE_M.hand) : [];
  const pose = useRef<CrewPose>(makeCrewPose(file.length)); // the crew on foot (UnitModels Figure)
  const frontPose = useRef<CrewPose>(makeCrewPose(4)); // the engine's crew in front of it, working from the road
  const heliSlot = type === "heli" ? siblings.filter((j) => j < index).length % PAD_COUNT : 0; // its pad at the base
  const tailM = engine ? ENGINE_TAIL_M : (assets?.truck.tailgateZ ?? 3.5);
  const figures = useRef<(THREE.Group | null)[]>([]);
  const crewReport = useMemo(() => ({ shown: 0, lead: null as [number, number] | null, footVisible: false }), []);
  const shelters = useRef<(THREE.Group | null)[]>([]);
  const ringMat = useRef<THREE.MeshBasicMaterial>(null);
  const chevronAt = useRef<THREE.Group>(null);
  const caughtRing = useRef<THREE.Group>(null);
  const targetAt = useRef<THREE.Group>(null);
  const scratch = useMemo(
    () => ({
      arc: { out: false, s: 0, from: 0, close: 0 } as CrewArc,
      arcNext: { out: false, s: 0, from: 0, close: 0 } as CrewArc,
      pt: [0, 0] as [number, number],
      back: [0, 0] as [number, number],
      ahead: [0, 0] as [number, number],
      swing: [0, 0] as [number, number],
      fileXY: new Float32Array(16),
      fileFace: new Float32Array(8),
      fileOn: new Uint8Array(8),
      euler: new THREE.Euler(),
      qWorld: new THREE.Quaternion(),
      unitColor: new THREE.Color(color),
      caughtColor: new THREE.Color(STATE_RGB.caught),
      retreatColor: new THREE.Color(STATE_RGB.retreat),
    }),
    [color],
  );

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

  // Map symbols (icon, ring, tether, scan cone) are not seen by the sensor camera (SensorView.tsx).
  useEffect(() => {
    for (const o of [icon.current, marker.current, tether.current, scan.current, chevronAt.current, targetAt.current, caughtRing.current]) o?.traverse((c) => c.layers.set(SYMBOL_LAYER));
  }, []);

  useFrame(({ camera, size, clock }, dt) => {
    const g = outer.current;
    if (!g || !model.current) return;
    const pos = playhead.current.position;
    sampleTrack(track, pos, sample);

    // Side-by-side offset when an earlier unit of the same type is at (almost) the same spot.
    let rank = 0; // earlier units of this type at the same spot
    let together = 1; // all of them, this one included
    for (const j of siblings) {
      sampleTrack(tracks[j], pos, other);
      if (Math.hypot(other.x - sample.x, other.y - sample.y) >= OVERLAP_M) continue;
      together++;
      if (j < index) rank++;
    }
    // Trucks queue behind each other along their path (they stay on the road); aircraft fly side by side.
    // Trucks at one recorded point (waiting at the station) park three abreast, rows 10 m deep, so all seven stay within
    // one cell of their record (D193; the old single queue, rank × 14 m back along the road, put the 7th 84 m away).
    if (type === "crew" && rank > 0) sampleTrack(track, pos, sample, Math.floor(rank / 3) * PARK_ROW_M);
    let h = sample.heading;
    // Aircraft at one recorded point are spread around it, centred, so each stays within one cell (30 m) of its
    // record (VIEWER_PLAN V1 truth check; it was rank × 45 m to one side: up to 90 m away).
    const side = type === "crew" ? PARK_LANE_M[rank % 3] : (rank - (together - 1) / 2) * SPREAD_M[type];
    let x = sample.x + Math.cos(h) * side; // perpendicular to the heading
    let y = sample.y - Math.sin(h) * side;
    let padLift = 0;
    if (type === "heli" && base) {
      // At the helibase: on its own pad (≤ 22 m from the record), facing into the wind (lib/helibase.ts).
      const near = 1 - THREE.MathUtils.smoothstep(Math.hypot(sample.x - base.x, sample.y - base.y), PARK_NEAR_M, PARK_FAR_M);
      if (near > 0) {
        const [px, py] = baseToEpisode(base, padX(heliSlot), 0);
        x += (px - base.x - (x - sample.x)) * near;
        y += (py - base.y - (y - sample.y)) * near;
        const low = near * (1 - THREE.MathUtils.smoothstep(sample.agl, 3, PARK_TURN_AGL_M));
        h += Math.atan2(Math.sin(base.heading - h), Math.cos(base.heading - h)) * low;
        padLift = DECK_H_M * near * (1 - THREE.MathUtils.smoothstep(sample.agl, 0, 4)); // standing on the deck
      }
    }
    const ground = groundY(info, x, y);
    const frame = replay.frames[Math.floor(pos)].units[index];
    // The minute being played, i → i + 1, is what frame i + 1 records (its reason and target), as in WaterFx.
    const next = replay.frames[Math.min(Math.floor(pos) + 1, replay.frames.length - 1)].units[index];
    const caught = frame.status === "caught"; // at the recorded minute exactly (format v2 status, D100)
    const retreat = type === "crew" && !caught && (next.reason === "retreat" || next.reason === "to_staging");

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
    const baseY = type === "crew" ? ground : Math.max(sample.alt, ground);
    g.position.y = baseY + SKID[type] * scale + padLift;
    const altitude = g.position.y - ground;
    const landed = type !== "crew" && sample.agl < 2;

    // Rotors / propellers idle on the ground and stop when grounded for the night.
    const wantSpin = type === "crew" || frame.status === "grounded" ? 0 : landed ? 0.3 : 1;
    spin.current += (wantSpin - spin.current) * Math.min(1, dt * 1.5);
    if (bucket.current) bucket.current.visible = !landed;
    // The bucket hangs on its line at the pendulum's angle from plumb (lib/tracks.ts bucketSwing: lags when the
    // helicopter speeds up, trails behind in cruise when empty, settles over the drop point). The angle is in the world
    // frame; the swivel sits inside the tilted helicopter, so undo the helicopter's attitude.
    if (swing.current) {
      const [se, ss] = sampleSwing(track, pos, scratch.swing);
      scratch.euler.set(-ss, 0, se, "XYZ");
      scratch.qWorld.setFromEuler(scratch.euler);
      swing.current.quaternion.copy(model.current.quaternion).invert().multiply(scratch.qWorld);
    }

    if (type === "crew") {
      // Wheels turn by the distance driven along the recorded path; the front wheels steer by the turn rate
      // (bicycle model: steer = atan(wheelbase × heading change / distance)). Scrubs are not driven through.
      const s = arcAt(track, pos) - Math.floor(rank / 3) * PARK_ROW_M;
      const ds = Number.isNaN(last.current.s) ? 0 : s - last.current.s;
      const dh = Math.atan2(Math.sin(h - last.current.h), Math.cos(h - last.current.h));
      if (Math.abs(ds) < SCRUB_M) {
        drive.current.roll += ds / WHEEL_R;
        if (Math.abs(ds) > 0.02) {
          const want = THREE.MathUtils.clamp(Math.atan((WHEELBASE_M * dh) / ds), -MAX_STEER, MAX_STEER);
          drive.current.steer += (want - drive.current.steer) * Math.min(1, dt * 6);
        }
      }
      last.current.s = s;
      last.current.h = h;
      // Rear of the truck (4.5 m behind its centre) for the dust trail.
      const rx = x - Math.sin(h) * 4.5;
      const ry = y - Math.cos(h) * 4.5;
      Object.assign(dust.current, { x: rx, y: ry, wx: toWorldX(info, rx), wy: groundY(info, rx, ry), wz: toWorldZ(info, ry), speed: dt > 0 && Math.abs(ds) < SCRUB_M ? Math.abs(ds) / dt : 0 });
    } else {
      wash.current = type === "heli" ? downwashAmount(sample.agl, spin.current) : 0;
      if (washAt.current) washAt.current.position.y = -altitude + 0.6;
      if (shadow.current) {
        // Soft contact shadow on the ground under the aircraft: sharp and dark when landed, gone by ~60 m up.
        shadow.current.position.y = -altitude + 0.3;
        shadowMat.opacity = 0.55 * Math.exp(-altitude / 20) * (0.25 + 0.75 * SKY.day);
      }
    }

    if (marker.current) {
      marker.current.position.set(0, -altitude + 1.5, 0);
      // Halo ring under the unit: real size close up (≈ the model's length), ≥ ~12 px wide far away.
      // Caught: the ring turns red and beats (the one alarm that keeps moving until the recorded state ends).
      // Retreating: amber. Otherwise the unit's colour.
      const beat = caught ? 1 + (REDUCED_MOTION ? 0.2 : 0.35 * (0.5 + 0.5 * Math.sin(clock.elapsedTime * 5))) : 1;
      marker.current.scale.setScalar(Math.max(MODEL_LENGTH[type] * 0.05, metresPerPixel * 1.2) * beat);
      ringMat.current?.color.copy(caught ? scratch.caughtColor : retreat ? scratch.retreatColor : scratch.unitColor);
    }
    if (chevronAt.current) {
      // Retreat: a double chevron over the truck pointing the way it drives (a map symbol, constant screen size).
      chevronAt.current.visible = retreat;
      if (retreat) {
        chevronAt.current.scale.setScalar(Math.max(6, metresPerPixel * CHEVRON_PX));
        chevronAt.current.position.y = 6 + metresPerPixel * CHEVRON_PX * 0.5;
        chevronAt.current.rotation.set(0, h + Math.PI, 0);
      }
    }
    if (targetAt.current) {
      // The recorded target (format v2 `target`): always for drones, and for the unit the camera follows.
      const tgt = next.target;
      const show = !!tgt && (type === "drone" || bus.follow === g);
      targetAt.current.visible = show;
      if (show && tgt) {
        targetAt.current.position.set(toWorldX(info, tgt[0]), groundY(info, tgt[0], tgt[1]) + 1.5, toWorldZ(info, tgt[1]));
        targetAt.current.scale.setScalar(Math.max(5, metresPerPixel * 14));
      }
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
      // Crew on foot (V3): in single file along the walk the simulator recorded (`crew.path`, joined in lib/tracks.ts).
      // The lead is exactly on the record; the others follow the same walk FILE_M behind it. A firefighter whose place
      // is still before the start of this outing has not got off yet, so they step off the truck one after another,
      // and close up on the lead when walking back to board. The truck stays on the road.
      sampleCrew(track, pos, crewAt);
      const { arc, arcNext, pt, back, ahead, fileXY, fileFace, fileOn } = scratch;
      crewArc(track, pos, arc);
      crewArc(track, pos + 0.05, arcNext); // 3 sim-seconds later: is it walking?
      const moving = arc.out && arcNext.out && Math.abs(arcNext.s - arc.s) > 0.1; // > 2 m/min
      let face = 0;
      for (let j = 0; j < file.length; j++) {
        const want = arc.s - file[j] * (1 - arc.close);
        fileOn[j] = arc.out && want >= arc.from - 0.01 ? 1 : 0;
        if (!fileOn[j]) continue;
        const s = Math.max(arc.from, want);
        pose.current.gaits[j] = s; // the Walk clip runs on the metres walked
        crewPointAt(track, s, pt);
        // Facing: the way the walk came into this point (towards the work); at the very start, the way it goes on.
        crewPointAt(track, Math.max(arc.from, s - 0.8), back);
        crewPointAt(track, s + 0.8, ahead);
        const came = Math.hypot(pt[0] - back[0], pt[1] - back[1]) > 0.05;
        const fx = came ? pt[0] - back[0] : ahead[0] - pt[0];
        const fy = came ? pt[1] - back[1] : ahead[1] - pt[1];
        if (Math.hypot(fx, fy) > 0.01) face = Math.atan2(fx, fy);
        fileXY[2 * j] = pt[0];
        fileXY[2 * j + 1] = pt[1];
        fileFace[j] = face;
      }
      // A crew recorded AT the truck (the hose worked from the road: the record is the truck's own point) would stand
      // inside the body: it stands in a row along the truck's side that faces its target instead (≤ 4 m from the
      // record, inside its cell), facing the target.
      if (arc.out && file.length && Math.hypot(fileXY[0] - x, fileXY[1] - y) < AT_TRUCK_M) {
        const px = Math.cos(h);
        const py = -Math.sin(h); // the truck's right-hand side (perpendicular to its heading)
        const tgt = next.target;
        const sign = tgt && (tgt[0] - x) * px + (tgt[1] - y) * py < 0 ? -1 : 1;
        for (let j = 0; j < file.length; j++) {
          if (!fileOn[j] && j > 0) fileOn[j] = 1; // all of them got off
          const along = (j - (file.length - 1) / 2) * (6 / Math.max(1, file.length - 1));
          fileXY[2 * j] = x + sign * px * SIDE_M + Math.sin(h) * along;
          fileXY[2 * j + 1] = y + sign * py * SIDE_M + Math.cos(h) * along;
          fileFace[j] = tgt ? Math.atan2(tgt[0] - fileXY[2 * j], tgt[1] - fileXY[2 * j + 1]) : Math.atan2(sign * px, sign * py);
        }
      } else if (arc.out) {
        // Getting off and on at the back (V3b): near the truck, each figure is drawn on the line from the tailgate to
        // its recorded point, so the file comes out of the load bed / off the rear step instead of through the body.
        const rx = x - Math.sin(h) * tailM;
        const ry = y - Math.cos(h) * tailM;
        for (let j = 0; j < file.length; j++) {
          if (!fileOn[j]) continue;
          const fx = fileXY[2 * j];
          const fy = fileXY[2 * j + 1];
          const u = THREE.MathUtils.clamp((Math.hypot(fx - x, fy - y) - 1) / (TAIL_BLEND_M - 1), 0, 1);
          if (u >= 1) continue;
          fileXY[2 * j] = rx + (fx - rx) * u;
          fileXY[2 * j + 1] = ry + (fy - ry) * u;
          if (u < 0.15) fileFace[j] = h + Math.PI; // stepping down, back to the truck
        }
      }
      spreadFile(fileXY, fileFace, fileOn, file.length);
      // What the crew is doing (the minute in progress, frame i + 1's recorded reason): walking, digging line, on the
      // hose, or waiting. The work rhythm runs on playback time (still when paused).
      const p = pose.current;
      if (playhead.current.playing) p.clock += dt;
      p.work = moving ? 0 : next.reason === "cut_line" ? 1 : next.reason === "spray" || next.reason === "hose" ? 2 : 0;
      p.workers = p.work === 2 ? HOSE_HANDS : file.length;
      frontPose.current.clock = p.clock;
      frontPose.current.work = 2;
      frontPose.current.workers = HOSE_HANDS;
      foot.current.visible = arc.out && !caught;
      for (let j = 0; j < file.length; j++) {
        const fig = figures.current[j];
        if (!fig) continue;
        fig.visible = !!fileOn[j];
        if (!fileOn[j]) continue;
        const fx = fileXY[2 * j];
        const fy = fileXY[2 * j + 1];
        fig.position.set(toWorldX(info, fx), groundY(info, fx, fy), toWorldZ(info, fy));
        fig.rotation.set(0, fileFace[j] + Math.PI, 0);
      }
      // For the check (lib/probe.ts crews()): what is really drawn, read back from the scene objects.
      const report = crewReport;
      report.footVisible = foot.current.visible;
      report.shown = 0;
      report.lead = null;
      for (let j = 0; j < file.length; j++) {
        const fig = figures.current[j];
        if (!fig?.visible || !foot.current.visible) continue;
        report.shown++;
        if (j === 0) report.lead = fromWorldXY(info, fig.position.x, fig.position.z);
      }
      SCENE_CREWS.set(unit.id, report);
      p.walk += ((moving ? 1 : 0) - p.walk) * Math.min(1, dt * 4);
      // Caught on foot: the beating red ring also marks the crew itself (it may be far from the truck, under canopy).
      if (caughtRing.current) {
        const show = caught && !!fileOn[0];
        caughtRing.current.visible = show;
        if (show) {
          caughtRing.current.position.set(toWorldX(info, fileXY[0]), groundY(info, fileXY[0], fileXY[1]) + 1.5, toWorldZ(info, fileXY[1]));
          caughtRing.current.scale.setScalar(marker.current?.scale.x ?? 1);
        }
      }
      // Caught: each firefighter under a deployed fire shelter where they are (on foot), or beside the truck.
      for (let j = 0; j < file.length; j++) {
        const sh = shelters.current[j];
        if (!sh) continue;
        sh.visible = caught;
        if (!caught) continue;
        let sx = fileXY[2 * j];
        let sy = fileXY[2 * j + 1];
        let yaw = fileFace[j];
        if (!fileOn[j]) {
          // Aboard when caught: in a row along the truck's side, 3.5 m out.
          const along = (j - (file.length - 1) / 2) * 1.3;
          sx = x + Math.cos(h) * 3.5 + Math.sin(h) * along;
          sy = y - Math.sin(h) * 3.5 + Math.cos(h) * along;
          yaw = h + Math.PI / 2;
        }
        sh.position.set(toWorldX(info, sx), groundY(info, sx, sy), toWorldZ(info, sy));
        sh.rotation.set(0, yaw, 0);
      }
    }
    if (crew.current) crew.current.visible = frame.status === "working" && !crewAt.out;
    if (bus.follow === g) {
      // Telemetry of the followed unit for the ride-along card and the sensor panel (lib/selection.ts), all from the
      // recorded track: speed = arc length over ±3 sim-seconds, heading as a compass bearing (track: 0 = south).
      const sectorCells = info.n / 8;
      SELECTED.id = unit.id;
      SELECTED.type = type;
      SELECTED.status = frame.status;
      SELECTED.mode = frame.order[1];
      SELECTED.sector = frame.order[0];
      SELECTED.speedKmh = Math.abs(arcAt(track, pos + 0.05) - arcAt(track, pos - 0.05)) * 10 * 0.06;
      SELECTED.agl = type === "crew" ? 0 : Math.max(0, sample.agl);
      SELECTED.heading = (((180 - THREE.MathUtils.radToDeg(h)) % 360) + 360) % 360;
      SELECTED.water = frame.water;
      SELECTED.targetRecorded = !!next.target;
      SELECTED.targetX = next.target ? next.target[0] : ((frame.order[0] % 8) + 0.5) * sectorCells * info.cell;
      SELECTED.targetY = next.target ? next.target[1] : (Math.floor(frame.order[0] / 8) + 0.5) * sectorCells * info.cell;
      SELECTED.targetRange = Math.hypot(SELECTED.targetX - x, SELECTED.targetY - y);
      SELECTED.reason = next.reason ?? "";
      SELECTED.index = index;
      SELECTED.caught = caught;
      SELECTED.retreat = retreat;
    }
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
      // A hand crew carries no water (D140): nothing after its order.
      const extra = type === "crew" ? (carriesWater(frame.id) ? ` · ${Math.round(frame.water)} L` : "") : landed ? " · landed" : ` · ${Math.round(sample.agl)} m`;
      // The two alarm states say so in words, first, in their colour (index.css .unit-label[data-state]).
      const state = caught ? "caught" : retreat ? "retreat" : "";
      if (label.current.dataset.state !== state) label.current.dataset.state = state;
      label.current.textContent = caught
        ? `${unitShortName(frame.id)} · CAUGHT`
        : retreat
          ? `${unitShortName(frame.id)} · RETREAT${extra}`
          : `${unitShortName(frame.id)} · ${modeLabel(frame.order[1])} S${frame.order[0]}${extra}`;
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
        {type === "heli" && <Helicopter assets={assets} spin={spin} bucket={bucket} swing={swing} />}
        {engine && <FireEngine crew={crew} drive={drive} figure={assets?.figure.cd ?? null} pose={frontPose} />}
        {type === "crew" && !engine && <CrewTruck assets={assets} drive={drive} />}
        {type === "crew" && (
          // Soft contact shadow under the truck (ambient occlusion where it touches the road), tilted with it.
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.12, 0.3]} scale={[3.6, 10, 1]} material={shadowMat}>
            <planeGeometry args={[1, 1]} />
          </mesh>
        )}
        {type === "drone" && <Drone color={color} spin={spin} />}
      </group>
      <sprite ref={icon} onClick={follow} renderOrder={10} visible={false}>
        <spriteMaterial map={iconTexture(type, color)} transparent depthTest={false} depthWrite={false} />
      </sprite>
      {type !== "crew" && (
        <mesh ref={shadow} rotation={[-Math.PI / 2, 0, 0]} scale={[SHADOW_M[type], SHADOW_M[type], 1]} material={shadowMat}>
          <planeGeometry args={[1, 1]} />
        </mesh>
      )}
      {type === "heli" && (
        <group ref={washAt}>
          <Downwash amount={wash} />
        </group>
      )}
      <group ref={marker}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} renderOrder={5}>
          <ringGeometry args={[7, 10, 32]} />
          <meshBasicMaterial ref={ringMat} color={color} transparent opacity={0.85} depthTest={false} />
        </mesh>
      </group>
      {type === "crew" && (
        <group ref={chevronAt} visible={false}>
          {CHEVRONS.map((g, k) => (
            <mesh key={k} geometry={g} material={CHEVRON_MAT} rotation={[-Math.PI / 2, 0, 0]} renderOrder={11} />
          ))}
        </group>
      )}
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
  const route = <RouteLine track={track} info={info} color={color} playhead={playhead} owner={outer} bus={bus} />;
  // The recorded target: a ring with a cross on the ground (map symbol, constant screen size, not seen by the sensor).
  const target = (
    <group ref={targetAt} visible={false}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} renderOrder={5}>
        <ringGeometry args={[0.8, 1, 32]} />
        <meshBasicMaterial color={color} transparent opacity={0.9} depthTest={false} />
      </mesh>
      {[0, Math.PI / 2].map((a) => (
        <mesh key={a} rotation={[-Math.PI / 2, 0, a]} renderOrder={5}>
          <planeGeometry args={[1.5, 0.08]} />
          <meshBasicMaterial color={color} transparent opacity={0.9} depthTest={false} />
        </mesh>
      ))}
    </group>
  );
  if (type !== "crew")
    return (
      <>
        {truck}
        {route}
        {target}
      </>
    );
  return (
    <>
      {truck}
      {route}
      {target}
      <DustTrail at={dust} roads={roadNet(map)} info={info} />
      <group ref={foot} visible={false}>
        {file.map((_, j) => (
          <group key={j} ref={(g) => (figures.current[j] = g)}>
            {assets && <Figure asset={engine ? assets.figure.cd : assets.figure.army} pose={pose} index={j} />}
          </group>
        ))}
      </group>
      <group ref={caughtRing} visible={false}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} renderOrder={5}>
          <ringGeometry args={[7, 10, 32]} />
          <meshBasicMaterial color={STATE_RGB.caught} transparent opacity={0.85} depthTest={false} />
        </mesh>
      </group>
      {file.map((_, j) => (
        <group key={j} ref={(g) => (shelters.current[j] = g)} visible={false}>
          <mesh geometry={SHELTER.geometry} material={SHELTER.material} castShadow />
        </group>
      ))}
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

export default function Units({ map, replay, playhead, info, bus, showLabels, tracks }: Props) {
  const units = useMemo(() => replay.frames[0].units, [replay]);
  const assets = useUnitAssets(); // the vetted models (lib/unitAssets.ts), loaded once
  const base = useMemo(() => helibaseLayout(map, replay), [map, replay]);

  return (
    <group>
      {units.map((u, i) => (
        <Unit
          key={u.id}
          map={map}
          index={i}
          unit={u}
          tracks={tracks}
          siblings={units.flatMap((other, j) => (j !== i && other.type === u.type ? [j] : []))}
          replay={replay}
          playhead={playhead}
          info={info}
          bus={bus}
          showLabels={showLabels}
          assets={assets}
          base={base}
        />
      ))}
    </group>
  );
}
