// The followed unit's telemetry, shared between the 3D scene and the HTML panels (D129, viewer only).
// Units.tsx writes it every frame for the unit the camera follows (from its recorded track); CameraRig clears it
// when nothing is followed; the ride-along card and the sensor panel (App.tsx) read it ~10 times a second. A plain
// mutable object like lib/sky.ts: nothing re-renders the 3D tree.

import type { UnitTypeName } from "../contract";

export type CameraView = "orbit" | "chase" | "cockpit";
export type SensorMode = "eo" | "ir" | "off";

export const SELECTED = {
  id: "", // "" = no unit followed
  type: "heli" as UnitTypeName,
  status: "",
  mode: "", // ordered mode (DROP, ATTACK…)
  sector: 0, // ordered sector 0–63
  speedKmh: 0, // along the recorded path, sim time
  agl: 0, // m above the ground
  heading: 0, // degrees, compass (0 = north)
  water: 0, // litres on board
  targetRange: 0, // m from the unit to its target: the recorded `target` if there is one, else its sector's centre
  targetX: 0, // episode metres of that target
  targetY: 0,
  targetRecorded: false, // true = the simulator recorded this target (format v2 `target`), false = the sector's centre
  reason: "", // the script's reason code in the minute being played (format v2 `reason`), "" = not recorded
  index: -1, // the unit's slot in the episode (the panel's reason timeline reads its frames)
  caught: false,
  retreat: false,
};

/** Where the sensor picture sits on the canvas (CSS pixels from the canvas' top-right corner). App.tsx draws its HUD
 * frame at the same place, SensorView.tsx draws the picture there. `right` moves with the console (App sets it when
 * the panel opens or closes, V1.5); the rest is fixed. Above it: the "Following" chip; below it: the telemetry. */
export const PIP: { readonly width: number; readonly height: number; right: number; readonly top: number } = { width: 400, height: 225, right: 72, top: 144 };

/** Render layer of map symbols (icons, rings, routes, annotations): the main camera sees it, the sensor camera
 * does not (a camera picture has no map symbols). */
export const SYMBOL_LAYER = 1;
