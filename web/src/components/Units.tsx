// Helicopters, fire engines with their crews, and drones — built from primitives (no model files). The models are in
// UnitModels.tsx, the route / dust effects in UnitFx.tsx (D127); this file places them and drives their moving parts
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
import { SELECTED, SYMBOL_LAYER } from "../lib/selection";
import { SKY } from "../lib/sky";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { arcAt, makeSample, sampleCrew, sampleTrack, type Track } from "../lib/tracks";
import type { Playhead } from "./Director";
import { Downwash, downwashAmount, DustTrail, RouteLine } from "./UnitFx";
import { BLOB, Drone, FireEngine, Firefighter, Helicopter, WHEEL_R, WHEELBASE_M, type DriveState } from "./UnitModels";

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
}

function Unit({ map, index, unit, tracks, siblings, replay, playhead, info, bus, showLabels }: UnitProps) {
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
    for (const o of [icon.current, marker.current, tether.current, scan.current]) o?.traverse((c) => c.layers.set(SYMBOL_LAYER));
  }, []);

  useFrame(({ camera, size }, dt) => {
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
    if (type === "crew" && rank > 0) sampleTrack(track, pos, sample, rank * SPREAD_M.crew);
    const h = sample.heading;
    // Aircraft at one recorded point are spread around it, centred, so each stays within one cell (30 m) of its
    // record (VIEWER_PLAN V1 truth check; it was rank × 45 m to one side: up to 90 m away).
    const side = type === "crew" ? 0 : (rank - (together - 1) / 2) * SPREAD_M[type];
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
    // The bucket hangs plumb under the hook (undo most of the bank and pitch) and sways a little.
    if (swing.current) swing.current.rotation.set(-pitch * 0.85 + 0.03 * Math.sin(playhead.current.position * 9), 0, -bank * 0.85);

    if (type === "crew") {
      // Wheels turn by the distance driven along the recorded path; the front wheels steer by the turn rate
      // (bicycle model: steer = atan(wheelbase × heading change / distance)). Scrubs are not driven through.
      const s = arcAt(track, pos) - rank * SPREAD_M.crew;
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
      // Crew on foot: along the walk the simulator recorded (`crew.path`), the truck stays on the road (lib/tracks.ts).
      sampleCrew(track, pos, crewAt);
      foot.current.visible = crewAt.out;
      if (crewAt.out) {
        sampleCrew(track, pos + 0.05, crewNext); // 3 sim-seconds later: which way and how fast it walks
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
      SELECTED.targetX = ((frame.order[0] % 8) + 0.5) * sectorCells * info.cell;
      SELECTED.targetY = (Math.floor(frame.order[0] / 8) + 0.5) * sectorCells * info.cell;
      SELECTED.targetRange = Math.hypot(SELECTED.targetX - x, SELECTED.targetY - y);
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
      label.current.textContent = `${unitShortName(frame.id)} · ${modeLabel(frame.order[1])} S${frame.order[0]}${extra}`;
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
        {type === "heli" && <Helicopter color={color} spin={spin} bucket={bucket} swing={swing} />}
        {type === "crew" && <FireEngine crew={crew} drive={drive} />}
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
  const route = <RouteLine track={track} info={info} color={color} playhead={playhead} owner={outer} bus={bus} />;
  if (type !== "crew")
    return (
      <>
        {truck}
        {route}
      </>
    );
  return (
    <>
      {truck}
      {route}
      <DustTrail at={dust} roads={roadNet(map)} info={info} />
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

export default function Units({ map, replay, playhead, info, bus, showLabels, tracks }: Props) {
  const units = useMemo(() => replay.frames[0].units, [replay]);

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
        />
      ))}
    </group>
  );
}
