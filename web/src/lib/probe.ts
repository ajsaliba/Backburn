// `window.__viewer`: what the 3D / 2D scene is drawing right now, for the truth check (web/scripts/truth-check.mjs,
// VIEWER_PLAN V1). Read-only except `seek`. It reports the scene's own data, not the episode file:
// - units(): where each unit's scene object stands (world position → episode metres);
// - cells(): the class the terrain draws for each cell, decoded from the per-cell overlay buffer the terrain uploads
//   to the GPU (wet, firebreak, put-out) and the fire times its shader compares with the clock (burning, burned).
// The check compares both with the episode file it reads itself.

import type * as THREE from "three";
import { CELL_STATES } from "../contract";
import type { Replay } from "./replay";

const CODE = Object.fromEntries(CELL_STATES.map((s, i) => [s, i])) as Record<string, number>;

/** The terrain's overlay buffer (RGBA per cell), registered by Terrain.tsx each time it repaints. */
export const SCENE_OVERLAY: { data: Uint8Array | null } = { data: null };

/** Overlay colour → truth class (the colours of lib/layers.ts `cellOverlay`, normal colour layer). */
const OVERLAY_CLASS: [number, number, number, number][] = [
  [60, 110, 170, CODE.WET],
  [122, 86, 54, CODE.FIREBREAK],
  [26, 44, 62, 6], // PUT_OUT
];

export interface ViewerProbe {
  seek(frame: number): void;
  frame(): number;
  units(): { id: string; x: number; y: number }[];
  cells(): number[];
}

export function installProbe(replay: Replay, units: Map<string, THREE.Object3D>, cellM: number, playhead: { current: { position: number; playing: boolean } }) {
  const n2 = replay.state.length;
  const half = (Math.sqrt(n2) * cellM) / 2;
  const probe: ViewerProbe = {
    seek: (frame) => {
      playhead.current.position = frame;
      playhead.current.playing = false;
    },
    frame: () => replay.frame,
    units: () =>
      [...units].map(([id, object]) => {
        object.updateWorldMatrix(true, false);
        const e = object.matrixWorld.elements;
        return { id, x: e[12] + half, y: e[14] + half };
      }),
    cells: () => {
      const t = replay.frames[replay.frame].t;
      const overlay = SCENE_OVERLAY.data;
      return Array.from({ length: n2 }, (_, i) => {
        if (overlay && overlay[4 * i + 3] > 0) {
          const hit = OVERLAY_CLASS.find(([r, g, b]) => overlay[4 * i] === r && overlay[4 * i + 1] === g && overlay[4 * i + 2] === b);
          if (hit) return hit[3];
        }
        const ignite = replay.igniteT[i];
        if (ignite >= 0 && ignite <= t) return replay.leaveT[i] <= t ? CODE.BURNED : CODE.BURNING;
        return -1; // plain ground: UNBURNED or NONFUEL, the terrain draws no state on it
      });
    },
  };
  (window as unknown as { __viewer?: ViewerProbe }).__viewer = probe;
}
