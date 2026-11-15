// `window.__viewer`: what the 3D / 2D scene is drawing right now, for the truth check (web/scripts/truth-check.mjs,
// VIEWER_PLAN V1). Read-only except `seek`. It reports the scene's own data, not the episode file:
// - units(): where each unit's scene object stands (world position → episode metres);
// - cells(): the class the terrain draws for each cell, decoded from the per-cell overlay buffer the terrain uploads
//   to the GPU (wet, firebreak, put-out) and the fire times its shader compares with the clock (burning, burned).
// The check compares both with the episode file it reads itself.
// V2 (terrain check, web/scripts/terrain-check.mjs):
// - ground(x, y): the height of the DRAWN terrain mesh at episode metres (x, y), found by casting a ray straight down
//   onto the mesh the GPU draws, converted back to metres above sea level (÷ relief exaggeration);
// - onRoad(x, y, tol): is the point on a drawn road ribbon (its real width + tol metres)?
// - project(x, y): where the ground point (x, y) is on the screen, in CSS pixels (for the topo-map comparison).

import * as THREE from "three";
import { CELL_STATES } from "../contract";
import type { Replay } from "./replay";
import type { RoadNet } from "./roads";
import type { TerrainInfo } from "./terrain";

const CODE = Object.fromEntries(CELL_STATES.map((s, i) => [s, i])) as Record<string, number>;

/** The terrain's overlay buffer (RGBA per cell), registered by Terrain.tsx each time it repaints. */
export const SCENE_OVERLAY: { data: Uint8Array | null } = { data: null };

/** The drawn terrain (Terrain.tsx registers its mesh, the camera and the canvas on every render). */
export const SCENE_TERRAIN: { mesh: THREE.Mesh | null; info: TerrainInfo | null; camera: THREE.Camera | null; canvas: HTMLCanvasElement | null; roads: RoadNet | null } = {
  mesh: null,
  info: null,
  camera: null,
  canvas: null,
  roads: null,
};
const ray = new THREE.Raycaster();
const DOWN = new THREE.Vector3(0, -1, 0);

/** Overlay colour → truth class (the colours of lib/layers.ts `cellOverlay`, normal colour layer). */
const OVERLAY_CLASS: [number, number, number, number][] = [
  [60, 110, 170, CODE.WET],
  [122, 86, 54, CODE.FIREBREAK],
  [26, 44, 62, 6], // PUT_OUT
];

/** What Vegetation.tsx draws, for the scene check (V2c): the houses' footprints and the burned-tree count. */
export interface BurnedTrees {
  burnedCells: number; // BURNED cells that were not put out by water
  cellsWithTrees: number; // … of which have trees
  leavesStillDrawn: number; // crowns / bushes still drawn there (must be 0)
  trunksNotCharred: number; // trunks drawn there in another colour than char (must be 0)
  roofsStillDrawn: number; // roofs / tanks still drawn on burned houses (must be 0)
  charredTrunks: number;
}
export const SCENE_VEGETATION: { footprints: { x: number; y: number; w: number; d: number; angle: number; cell: number }[]; burnedTrees: (() => BurnedTrees) | null } = { footprints: [], burnedTrees: null };

export interface ViewerProbe {
  houses(): { x: number; y: number; w: number; d: number; angle: number; cell: number }[];
  burnedTrees(): BurnedTrees | null;
  seek(frame: number): void;
  frame(): number;
  length(): number;
  units(): { id: string; x: number; y: number }[];
  cells(): number[];
  ground(x: number, y: number): number | null;
  onRoad(x: number, y: number, tol: number): boolean;
  project(x: number, y: number): { x: number; y: number } | null;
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
    houses: () => SCENE_VEGETATION.footprints,
    burnedTrees: () => SCENE_VEGETATION.burnedTrees?.() ?? null,
    length: () => replay.frames.length,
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
    ground: (x, y) => {
      const { mesh, info } = SCENE_TERRAIN;
      if (!mesh || !info) return null;
      mesh.updateWorldMatrix(true, false);
      ray.set(new THREE.Vector3(x - info.half, 1e5, y - info.half), DOWN);
      const hit = ray.intersectObject(mesh, false)[0];
      return hit ? hit.point.y / info.exaggeration + info.minElev : null;
    },
    onRoad: (x, y, tol) => Boolean(SCENE_TERRAIN.roads?.onRoad(x, y, tol)),
    project: (x, y) => {
      const { info, camera, canvas, mesh } = SCENE_TERRAIN;
      if (!info || !camera || !canvas || !mesh) return null;
      const h = probe.ground(x, y);
      const v = new THREE.Vector3(x - info.half, h == null ? 0 : (h - info.minElev) * info.exaggeration, y - info.half).project(camera);
      const r = canvas.getBoundingClientRect();
      return { x: r.left + ((v.x + 1) / 2) * r.width, y: r.top + ((1 - v.y) / 2) * r.height };
    },
  };
  (window as unknown as { __viewer?: ViewerProbe }).__viewer = probe;
}
