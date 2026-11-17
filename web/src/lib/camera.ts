// Shared camera "mailbox" between the scene, the UI buttons and the camera rig.
// Anyone can post a request (fly somewhere, follow a unit, a preset view); CameraRig reads it in
// useFrame and moves the camera smoothly. Plain mutable object, not React state: nothing re-renders.

import type * as THREE from "three";
import type { CameraView } from "./selection";

// "top" = straight down on the window centre, north up (direction checks, REALISM_BRIEF A1 / VIEWER_BRIEF V8).
export type CameraPreset = "overview" | "fire" | "north" | "helibase" | "reservoir" | "top";

export interface CameraBus {
  /** Unit the camera tracks (click a unit or a roster card to set, Esc / drag the map to release). */
  follow: THREE.Object3D | null;
  /** Smooth fly-to in progress: orbit point and camera distance to reach. */
  goal: { target: THREE.Vector3; distance: number } | null;
  /** Preset view requested by a UI button; the rig turns it into a goal. */
  preset: CameraPreset | null;
  /** Every unit's scene object by id (registered by Units.tsx), so the UI can follow one. */
  units: Map<string, THREE.Object3D>;
  /** Jump straight to the next goal instead of flying (deep links, screenshots). */
  snap: boolean;
  /** Compass needle in the UI, rotated by the rig to the camera's heading (no React render). */
  compass: HTMLElement | null;
  windDial: HTMLElement | null; // HUD wind dial: turns with the camera like the compass
  north: HTMLElement | null; // the north arrow beside the scale bar (VIEWER_PLAN V1): turns with the camera too
  /** Scale bar in the UI: CameraRig sets its width and text from the metres per pixel at the orbit point. */
  scaleBar: HTMLElement | null;
  /** How the camera follows a unit (D129): orbit around it, chase behind it, or sit in its cockpit / cab. */
  view: CameraView;
  /** Live setup (V5, D197): a click on the map (not a drag) is passed here, in episode metres (x east, y south). */
  pick?: ((x: number, y: number) => void) | null;
  /** Live setup: where the chosen ignition is drawn (world point), or null. */
  mark?: THREE.Vector3 | null;
}

export const makeCameraBus = (): CameraBus => ({ follow: null, goal: null, preset: null, units: new Map(), snap: false, compass: null, windDial: null, north: null, scaleBar: null, view: "orbit" });
