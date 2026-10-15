// Camera navigation with the mouse and keyboard, like an online map:
//
//   left-drag  pan (move across the map)          wheel        zoom towards the cursor
//   right-drag rotate / tilt                      double-click fly to that point and zoom in
//   W A S D / arrows  pan        Q / E  rotate     R / F  zoom in / out     Shift  faster
//   click a unit      follow it  Esc   stop following
//
// drei's MapControls does the mouse part (pan/rotate/zoom-to-cursor, with damping). This component
// adds the keyboard, the smooth fly-to (double-click, preset buttons), following a unit, a north-up
// reset, the compass needle in the UI, and keeps the camera above the ground. The world has no edge,
// so the orbit point may go anywhere (to the helibase, the reservoir, …).

import { MapControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapControls as MapControlsImpl } from "three-stdlib";
import type { CameraBus } from "../lib/camera";
import { STATE_CODE, type Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const MIN_DISTANCE = 30; // m — close enough to see a single tree or firefighter
const MAX_DISTANCE = 11000;
const MIN_CLEARANCE = 12; // camera never goes lower than this above the ground (m)
const FLY_RATE = 3.5; // 1/s — how quickly fly-to and follow converge (exponential smoothing)
const KEY_PAN = 0.9; // × camera distance per second
const KEY_ROTATE = 1.4; // rad/s
const KEY_ZOOM = 1.6; // zoom factor per second

interface Props {
  info: TerrainInfo;
  replay: Replay;
  bus: CameraBus;
}

/** Ignore key presses while the user types in a form control (episode select, sliders). */
const typing = () => {
  const el = document.activeElement;
  return el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement;
};

export default function CameraRig({ info, replay, bus }: Props) {
  const controls = useRef<MapControlsImpl>(null);
  const keys = useRef(new Set<string>());
  const north = useRef(false);
  const camera = useThree((s) => s.camera);
  const tmp = useMemo(() => ({ offset: new THREE.Vector3(), forward: new THREE.Vector3(), right: new THREE.Vector3(), up: new THREE.Vector3(0, 1, 0) }), []);

  // Keyboard state: a set of keys currently held down.
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (typing()) return;
      if (e.key === "Escape") {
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

  // Start orbiting the centre of the map; grabbing the map with the mouse cancels follow / fly-to.
  useEffect(() => {
    const c = controls.current;
    if (!c) return;
    c.target.y = groundY(info, c.target.x + info.half, c.target.z + info.half); // starts at the map centre
    const release = () => {
      bus.follow = null;
      bus.goal = null;
      north.current = false;
    };
    c.addEventListener("start", release);
    return () => c.removeEventListener("start", release);
  }, [bus, info]);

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

  useFrame((_, delta) => {
    const c = controls.current;
    if (!c) return;
    const dt = Math.min(delta, 0.1);
    const { offset, forward, right, up } = tmp;
    const k = keys.current;
    const fast = k.has("shift") ? 3 : 1;

    if (bus.preset === "north") {
      north.current = true; // turn smoothly until the camera looks north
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
    if (bus.compass) bus.compass.style.transform = `rotate(${THREE.MathUtils.radToDeg(azimuth)}deg)`;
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

    // Keep the camera above the ground (the orbit point itself may go anywhere: the world is endless).
    offset.setLength(THREE.MathUtils.clamp(offset.length(), MIN_DISTANCE, MAX_DISTANCE));
    camera.position.copy(c.target).add(offset);
    const floor = groundY(info, camera.position.x + info.half, camera.position.z + info.half) + MIN_CLEARANCE;
    if (camera.position.y < floor) camera.position.y = floor;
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
    />
  );
}
