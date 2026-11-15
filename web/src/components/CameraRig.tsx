// Camera navigation with the mouse and keyboard, like an online map:
//
//   left-drag  pan (move across the map)          wheel        zoom towards the cursor
//   right-drag rotate / tilt                      double-click fly to that point and zoom in
//   W A S D / arrows  pan        Q / E  rotate     R / F  zoom in / out     Shift  faster
//   click a unit      follow it  Esc   stop following
//
// drei's MapControls does the mouse part (pan/rotate/zoom-to-cursor, with damping). This component
// adds the keyboard, the smooth fly-to (double-click, preset buttons), following a unit, a north-up
// reset, the compass needle in the UI, and keeps the camera above the ground. Free navigation keeps the orbit
// point within the window + 2 km or near a logistics site (helibase, reservoirs, which may be 5–25 km away);
// fly-to buttons and following a unit may go anywhere.

import { MapControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { SELECTED } from "../lib/selection";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapControls as MapControlsImpl } from "three-stdlib";
import type { CameraBus } from "../lib/camera";
import { STATE_CODE, type Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

// Chase / cockpit cameras (D129, 🔴 visual): metres behind, above and ahead of the unit (chase); along the nose, eye
// height above the model origin and how far the view dips 100 m ahead (cockpit / cab).
const RIDE = {
  heli: { back: 38, up: 12, ahead: 25, nose: 3.0, eye: 0.6, dip: 30 },
  crew: { back: 20, up: 7, ahead: 15, nose: 2.9, eye: 2.4, dip: 4 },
  drone: { back: 8, up: 3, ahead: 10, nose: 0.5, eye: -0.3, dip: 20 },
} as const;
const CHASE_RATE = 4; // 1/s smoothing of the chase camera
const MIN_DISTANCE = 30; // m — close enough to see a single tree or firefighter
const MAX_DISTANCE = 11000;
const MIN_CLEARANCE = 12; // camera never goes lower than this above the ground (m)
// The ground is looked up under the camera AND on a ring around it (V2c): on a slope the ground a few metres to the
// side is higher than the ground under the camera, and the picture cut into it. 🔴
const CLEARANCE_RING_M = 24;
const CLEARANCE_RING = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => [Math.cos((k * Math.PI) / 4) * CLEARANCE_RING_M, Math.sin((k * Math.PI) / 4) * CLEARANCE_RING_M]);
export const LABEL_ZOOM_M = 1200; // labels are shown closer than this to the point looked at; farther, on hover only 🔴

/** World Y the camera must stay above at world (x, z): the highest ground under it and on the ring, plus `clearance`. */
function cameraFloor(info: TerrainInfo, x: number, z: number, clearance: number): number {
  let top = groundY(info, x + info.half, z + info.half);
  for (const [dx, dz] of CLEARANCE_RING) top = Math.max(top, groundY(info, x + dx + info.half, z + dz + info.half));
  return top + clearance;
}
const FLY_RATE = 3.5; // 1/s — how quickly fly-to and follow converge (exponential smoothing)
const KEY_PAN = 0.9; // × camera distance per second
const KEY_ROTATE = 1.4; // rad/s
const KEY_ZOOM = 1.6; // zoom factor per second
const ROAM_BEYOND_WINDOW = 2000; // m: free navigation may leave the episode window by this much (VIEWER_BRIEF V1)
const ROAM_NEAR_SITE = 1500; // m: … or stay this close to the helibase / a reservoir
const ROAM_SNAP_M = 500; // m: closer than this to the area's edge → stop at the edge, farther → ease back
const SCALE_BAR_MAX_PX = 110; // the scale bar is the longest "nice" length that fits in this many pixels
const NICE_M = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000];

/** Scale bar (REALISM_BRIEF Part C): metres per CSS pixel at the orbit point → the longest nice length that fits. */
function updateScaleBar(el: HTMLElement, distance: number, fovDeg: number, heightPx: number) {
  const metresPerPx = (2 * distance * Math.tan(THREE.MathUtils.degToRad(fovDeg / 2))) / heightPx;
  const metres = [...NICE_M].reverse().find((m) => m / metresPerPx <= SCALE_BAR_MAX_PX) ?? NICE_M[0];
  const bar = el.firstElementChild as HTMLElement | null;
  const text = el.lastElementChild as HTMLElement | null;
  if (bar) bar.style.width = `${Math.round(metres / metresPerPx)}px`;
  if (text) text.textContent = metres >= 1000 ? `${metres / 1000} km` : `${metres} m`;
}

/** The areas free navigation may use: index 0 = the window + ROAM_BEYOND_WINDOW (a square), then one disc of
 * ROAM_NEAR_SITE around the helibase and each reservoir. Centres in world metres. */
function roamAreas(info: TerrainInfo): { x: number; z: number; square: boolean; size: number }[] {
  const sites = [...(info.heliBase ? [info.heliBase] : []), ...info.lakes.map((l) => [l.x, l.y] as [number, number])];
  return [
    { x: 0, z: 0, square: true, size: info.half + ROAM_BEYOND_WINDOW },
    ...sites.map(([x, y]) => ({ x: toWorldX(info, x), z: toWorldZ(info, y), square: false, size: ROAM_NEAR_SITE })),
  ];
}

/** Is (x, z) inside the area? */
const insideArea = (a: ReturnType<typeof roamAreas>[number], x: number, z: number) =>
  a.square ? Math.abs(x - a.x) <= a.size && Math.abs(z - a.z) <= a.size : Math.hypot(x - a.x, z - a.z) <= a.size;

/** Nearest point of the area to `target`, written into `out`. */
function projectInto(a: ReturnType<typeof roamAreas>[number], target: THREE.Vector3, out: THREE.Vector3): THREE.Vector3 {
  out.copy(target);
  if (a.square) {
    out.x = THREE.MathUtils.clamp(target.x, a.x - a.size, a.x + a.size);
    out.z = THREE.MathUtils.clamp(target.z, a.z - a.size, a.z + a.size);
  } else {
    const d = Math.hypot(target.x - a.x, target.z - a.z);
    if (d > a.size) {
      out.x = a.x + ((target.x - a.x) * a.size) / d;
      out.z = a.z + ((target.z - a.z) * a.size) / d;
    }
  }
  return out;
}

interface Props {
  info: TerrainInfo;
  replay: Replay;
  bus: CameraBus;
  map2d?: boolean; // 2D map mode (D130): straight down, north up, no rotation
}

/** Ignore key presses while the user types in a form control (episode select, sliders). */
const typing = () => {
  const el = document.activeElement;
  return el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement;
};

export default function CameraRig({ info, replay, bus, map2d = false }: Props) {
  const controls = useRef<MapControlsImpl>(null);
  const keys = useRef(new Set<string>());
  const areas = useMemo(() => roamAreas(info), [info]);
  const area = useRef(0); // which roam area the camera is in (0 = the window)
  const wasInside = useRef(true); // the orbit point was inside an area on the last frame (so leaving it = user push)
  const north = useRef(false);
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  const canvas = useThree((s) => s.gl.domElement);
  const tmp = useMemo(() => ({ offset: new THREE.Vector3(), forward: new THREE.Vector3(), right: new THREE.Vector3(), up: new THREE.Vector3(0, 1, 0), roam: new THREE.Vector3() }), []);

  // Keyboard state: a set of keys currently held down.
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (typing()) return;
      if (e.key === "Escape") {
        bus.view = "orbit";
        bus.follow = null;
        bus.goal = null;
      }
      keys.current.add(e.key.toLowerCase());
    };
    const up = (e: KeyboardEvent) => keys.current.delete(e.key.toLowerCase());
    const clear = () => keys.current.clear();
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", clear);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", clear);
    };
  }, [bus]);

  // Start orbiting the centre of the map; grabbing the map with the mouse cancels follow / fly-to. Only a press does
  // (D127): the controls' own "start" event also fires on the mouse wheel, which made zooming in on a followed unit
  // stop following it.
  useEffect(() => {
    const c = controls.current;
    if (!c) return;
    c.target.y = groundY(info, c.target.x + info.half, c.target.z + info.half); // starts at the map centre
    const release = () => {
      if (bus.view !== "orbit") return; // riding along: the map is not grabbed
      bus.follow = null;
      bus.goal = null;
      north.current = false;
    };
    canvas.addEventListener("pointerdown", release);
    return () => canvas.removeEventListener("pointerdown", release);
  }, [bus, info, canvas]);

  // 2D map mode: jump to the top view (north up) on entering, back to the overview on leaving.
  const wasMap = useRef(false); // opening straight into 2D (?map=2d) also goes to the top view
  useEffect(() => {
    if (wasMap.current === map2d) return;
    wasMap.current = map2d;
    bus.view = "orbit";
    bus.follow = null;
    bus.preset = map2d ? "top" : "overview";
  }, [map2d, bus]);

  /** Turn a preset button into a fly-to goal. */
  const presetGoal = (preset: "overview" | "fire" | "helibase" | "reservoir") => {
    const at = (x: number, y: number, distance: number) => ({ target: new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y)), distance });
    if (preset === "helibase") return info.heliBase ? at(info.heliBase[0], info.heliBase[1], 520) : null;
    if (preset === "reservoir") return info.lakes.length ? at(info.lakes[0].x, info.lakes[0].y, 900) : null;
    if (preset === "overview") return { target: new THREE.Vector3(0, groundY(info, info.half, info.half), 0), distance: info.half * 2.3 };
    // Centre of the burning cells (or the burned area once the fire is out).
    let sx = 0;
    let sy = 0;
    let count = 0;
    for (const code of [STATE_CODE.BURNING, STATE_CODE.BURNED]) {
      for (let i = 0; i < replay.state.length; i++) {
        if (replay.state[i] !== code) continue;
        sx += ((i % info.n) + 0.5) * info.cell;
        sy += (Math.floor(i / info.n) + 0.5) * info.cell;
        count++;
      }
      if (count) break;
    }
    if (!count) return null;
    const x = sx / count;
    const y = sy / count;
    return { target: new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y)), distance: 650 };
  };

  // Deep link ?look=x,y,distance[,pitch[,heading]] (episode metres, V2): look at that ground point from that distance
  // (screenshots of a place: a village, a forest, a cedar stand). V2c: pitch = degrees the view looks down from the
  // horizon (45 = the fixed prototype view), heading = compass degrees the camera looks towards (0 = north). Read
  // once per map.
  useEffect(() => {
    const look = new URLSearchParams(window.location.search).get("look")?.split(",").map(Number);
    if (!look || look.length < 3 || look.some((v) => !Number.isFinite(v))) return;
    const [x, y, distance, pitch, heading = 0] = look;
    bus.goal = { target: new THREE.Vector3(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y)), distance };
    bus.snap = true;
    if (Number.isFinite(pitch) && controls.current) {
      const p = THREE.MathUtils.degToRad(THREE.MathUtils.clamp(pitch, 5, 89));
      const h = THREE.MathUtils.degToRad(heading);
      // The camera sits behind the point: looking north (h = 0) it is to the south (+Z) of it.
      controls.current.target.copy(bus.goal.target);
      camera.position.set(-Math.sin(h) * Math.cos(p), Math.sin(p), Math.cos(h) * Math.cos(p)).multiplyScalar(distance).add(bus.goal.target);
    }
  }, [info, bus, camera]);

  useFrame((_, delta) => {
    const c = controls.current;
    if (!c) return;
    const dt = Math.min(delta, 0.1);
    const { offset, forward, right, up } = tmp;
    const k = keys.current;
    const fast = k.has("shift") ? 3 : 1;

    if (!bus.follow) {
      SELECTED.id = ""; // nothing followed: the ride-along card and the sensor panel close
      bus.view = "orbit";
    }
    // Chase / cockpit (D129): the camera rides with the followed unit; the map controls are off meanwhile.
    c.enabled = bus.view === "orbit";
    if (bus.follow && bus.view !== "orbit") {
      const g = bus.follow;
      const yaw = g.children[0]?.rotation.y ?? 0; // the model's turn (nose towards local −Z), set by Units.tsx
      forward.set(-Math.sin(yaw), 0, -Math.cos(yaw));
      const p = RIDE[SELECTED.type] ?? RIDE.heli;
      if (bus.view === "chase") {
        tmp.roam.copy(g.position).addScaledVector(forward, -p.back);
        tmp.roam.y = g.position.y + p.up;
        camera.position.lerp(tmp.roam, 1 - Math.exp(-CHASE_RATE * dt));
        c.target.copy(g.position).addScaledVector(forward, p.ahead);
      } else {
        camera.position.copy(g.position).addScaledVector(forward, p.nose);
        camera.position.y += p.eye;
        c.target.copy(camera.position).addScaledVector(forward, 100);
        c.target.y -= p.dip;
      }
      const floor = groundY(info, camera.position.x + info.half, camera.position.z + info.half) + 1.5;
      if (camera.position.y < floor) camera.position.y = floor;
      camera.lookAt(c.target);
      document.documentElement.dataset.labels = "all";
      offset.subVectors(camera.position, c.target);
      const northCss = `rotate(${-THREE.MathUtils.radToDeg(Math.atan2(-offset.x, offset.z))}deg)`;
      if (bus.compass) bus.compass.style.transform = northCss;
      if (bus.windDial) bus.windDial.style.transform = northCss;
      if (bus.north) bus.north.style.transform = northCss;
      return;
    }

    if (bus.preset === "north") {
      north.current = true; // turn smoothly until the camera looks north
      bus.preset = null;
    } else if (bus.preset === "top") {
      // Straight down on the window centre, north at the top of the screen (world −Z = north): the camera sits
      // above the orbit point, nudged a hair to the south so the view direction stays defined. Used by the
      // direction check (?view=top): an east-running fire must then extend to the RIGHT.
      c.target.set(0, groundY(info, info.half, info.half), 0);
      camera.position.set(0, c.target.y + info.half * 2.1, 0.5);
      north.current = false;
      bus.goal = null;
      bus.follow = null;
      bus.preset = null;
    } else if (bus.preset) {
      bus.goal = presetGoal(bus.preset);
      bus.follow = null;
      bus.preset = null;
    }

    // Keyboard pan: move camera and orbit point together, along the ground.
    offset.subVectors(camera.position, c.target);
    const distance = offset.length();
    camera.getWorldDirection(forward).setY(0);
    if (forward.lengthSq() < 1e-6) forward.set(0, 0, -1); // looking straight down: "forward" = north
    forward.normalize();
    right.crossVectors(forward, up).normalize();
    const along = (k.has("w") || k.has("arrowup") ? 1 : 0) - (k.has("s") || k.has("arrowdown") ? 1 : 0);
    const across = (k.has("d") || k.has("arrowright") ? 1 : 0) - (k.has("a") || k.has("arrowleft") ? 1 : 0);
    if (along || across) {
      const step = distance * KEY_PAN * fast * dt;
      const move = forward.multiplyScalar(along * step).addScaledVector(right, across * step);
      c.target.add(move);
      camera.position.add(move);
      bus.follow = null;
      bus.goal = null;
    }
    // Keyboard rotate (Q/E) and zoom (R/F, +/-).
    const turn = (k.has("q") ? 1 : 0) - (k.has("e") ? 1 : 0);
    if (turn) {
      offset.applyAxisAngle(up, turn * KEY_ROTATE * fast * dt);
      north.current = false;
    }
    // Camera azimuth (0 = looking north). North-up: rotate the offset until the camera looks north.
    const azimuth = Math.atan2(-offset.x, offset.z);
    if (north.current) {
      // Rotating the offset by +θ about +Y changes this azimuth to (azimuth − θ), so turn by +azimuth·k.
      // (It was −azimuth·k: the camera turned AWAY from north, then shook around south forever — Charbel's
      //  "jitter / direction confused" bug, 2026-10-15; measured compass −50° → −107° → ±180° oscillation.)
      offset.applyAxisAngle(up, azimuth * Math.min(1, FLY_RATE * dt));
      if (Math.abs(azimuth) < 0.002) north.current = false;
    }
    // North arrows turn by −azimuth: facing east (azimuth +90°) north is on the screen's LEFT. (It was +azimuth —
    // mirrored, right only when facing exactly north or south.) The wind dial turns with it, so the arrow on
    // screen matches the 3D scene (VIEWER_BRIEF V8).
    const northCss = `rotate(${-THREE.MathUtils.radToDeg(azimuth)}deg)`;
    if (bus.compass) bus.compass.style.transform = northCss;
    if (bus.windDial) bus.windDial.style.transform = northCss;
      if (bus.north) bus.north.style.transform = northCss;
    const zoom = (k.has("f") || k.has("-") ? 1 : 0) - (k.has("r") || k.has("+") || k.has("=") ? 1 : 0);
    if (zoom) offset.multiplyScalar(Math.pow(KEY_ZOOM * fast, zoom * dt));

    // Fly-to: ease the orbit point and the distance towards the goal (or jump, for deep links).
    const ease = bus.snap ? 1 : 1 - Math.exp(-FLY_RATE * dt);
    bus.snap = false;
    if (bus.goal) {
      c.target.lerp(bus.goal.target, ease);
      offset.setLength(THREE.MathUtils.lerp(offset.length(), bus.goal.distance, ease));
      if (c.target.distanceTo(bus.goal.target) < 2 && Math.abs(offset.length() - bus.goal.distance) < 2) bus.goal = null;
    }
    // Follow: the orbit point chases the unit (the camera keeps its angle and distance).
    if (bus.follow) c.target.lerp(bus.follow.position, ease);
    else if (!bus.goal) {
      // Free navigation stays inside the area it is in (window + 2 km, or near a site reached by a button / follow):
      // drifting out eases back to that area's edge — never a jump, never a slide to another, far-away site.
      const inside = areas.findIndex((a) => insideArea(a, c.target.x, c.target.z));
      if (inside >= 0) area.current = inside;
      else {
        // Inside last frame, or just past the edge = the user is pushing (keys / drag): stop at the edge, however long
        // this frame's step was (a fast pan from high up on the 5.76 km window can jump > ROAM_SNAP_M in one frame).
        // Far outside = we arrive from a follow or fly-to that ended out there: ease back. (Easing alone loses against a
        // held key: measured 3 km overshoot.)
        const edge = projectInto(areas[area.current] ?? areas[0], c.target, tmp.roam);
        if (wasInside.current || edge.distanceTo(c.target) < ROAM_SNAP_M) c.target.copy(edge);
        else c.target.lerp(edge, ease);
      }
      wasInside.current = inside >= 0 || c.target.distanceTo(tmp.roam) < 1;
    }

    // Keep the camera above the ground (the orbit point itself may go anywhere: the world is endless).
    offset.setLength(THREE.MathUtils.clamp(offset.length(), MIN_DISTANCE, MAX_DISTANCE));
    camera.position.copy(c.target).add(offset);
    const floor = cameraFloor(info, camera.position.x, camera.position.z, MIN_CLEARANCE);
    if (camera.position.y < floor) {
      camera.position.y = floor;
      camera.lookAt(c.target); // keep looking at the orbit point from the raised position
    }
    // Labels (LabelDeclutter.tsx): all of them when zoomed in or following a unit, otherwise only the one pointed at.
    document.documentElement.dataset.labels = bus.follow || offset.length() < LABEL_ZOOM_M ? "all" : "hover";
    if (bus.scaleBar) updateScaleBar(bus.scaleBar, camera.position.distanceTo(c.target), (camera as THREE.PerspectiveCamera).fov, size.height);
  });

  return (
    <MapControls
      ref={controls}
      makeDefault
      zoomToCursor
      enableDamping
      dampingFactor={0.12}
      screenSpacePanning={false}
      minDistance={MIN_DISTANCE}
      maxDistance={MAX_DISTANCE}
      maxPolarAngle={Math.PI / 2.05}
      enableRotate={!map2d}
    />
  );
}
