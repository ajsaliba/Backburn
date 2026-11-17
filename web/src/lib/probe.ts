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

import { wakeRender } from "../components/RenderPump";
import * as THREE from "three";
import { CELL_STATES } from "../contract";
import { cellOverlay, type RGBA } from "./layers";
import type { Replay } from "./replay";
import { DEBUG_TOOLS } from "./debug";
import { crewArc, crewPointAt, makeSample, sampleTrack, SUB, type Track } from "./tracks";
import type { RoadNet } from "./roads";
import type { TerrainInfo } from "./terrain";

const CODE = Object.fromEntries(CELL_STATES.map((s, i) => [s, i])) as Record<string, number>;

/** V3: what each engine / hand crew draws on foot this frame (Units.tsx writes it): figures shown and the lead's
 * world-to-episode position, read back from the scene objects themselves. */
export const SCENE_CREWS = new Map<string, { shown: number; lead: [number, number] | null; footVisible: boolean }>();

/** The terrain's overlay buffer (RGBA per cell), registered by Terrain.tsx each time it repaints. */
export const SCENE_OVERLAY: { data: Uint8Array | null } = { data: null };

/** The drawn terrain (Terrain.tsx registers its mesh, the camera and the canvas on every render). */
export const SCENE_TERRAIN: {
  mesh: THREE.Mesh | null;
  info: TerrainInfo | null;
  camera: THREE.Camera | null;
  canvas: HTMLCanvasElement | null;
  roads: RoadNet | null;
  gl: THREE.WebGLRenderer | null;
  now: { value: number } | null; // the shader's clock (uNow), sim minutes
  drawCheck: { value: number }; // the shader's uDrawCheck uniform
} = { mesh: null, info: null, camera: null, canvas: null, roads: null, gl: null, now: null, drawCheck: { value: 0 } };

/** The water effects (WaterFx.tsx registers each jet it aims, Scene.tsx the unit tracks), for the draw check. */
export const SCENE_WATER: {
  sprays: Map<string, { frame: number; nozzle: [number, number]; target: [number, number]; lands: [number, number] }>;
  tracks: Track[] | null;
} = { sprays: new Map(), tracks: null };

/** Site models and water-point tanks (Logistics.tsx registers each as drawn), for the spacing check: each footprint
 * as its 4 ground corners in episode metres (x east, y south), from the model's own bounding box and its world matrix. */
export const SCENE_SITES = new Map<string, { kind: string; corners: [number, number][] }>();
/** The Fire history layer's spread path as drawn (V6b): per hour, the head of the isochrone and where its arrow starts,
 * in episode metres (x east, y south from the window's corner). FireHistory writes it. */
export const SCENE_HISTORY: { path: SpreadStep[] } = { path: [] };
/** One hour of the drawn spread path: the head at `minute`, and where its arrow starts (on the previous isochrone). */
export interface SpreadStep {
  x: number;
  y: number;
  minute: number;
  fromX: number;
  fromY: number;
  /** The head did not move a cell further from the ignition this hour: no arrow is drawn. */
  stalled: boolean;
}

/** Register a drawn site mesh's footprint (no-op until the mesh has a geometry). */
export function registerSite(key: string, kind: string, mesh: THREE.Mesh | null) {
  const info = SCENE_TERRAIN.info;
  if (!mesh || !info) {
    SCENE_SITES.delete(key);
    return;
  }
  mesh.geometry.computeBoundingBox();
  const b = mesh.geometry.boundingBox!;
  mesh.updateWorldMatrix(true, false);
  const v = new THREE.Vector3();
  const corners = ([[b.min.x, b.min.z], [b.max.x, b.min.z], [b.max.x, b.max.z], [b.min.x, b.max.z]] as const).map(([x, z]) => {
    v.set(x, 0, z).applyMatrix4(mesh.matrixWorld);
    return [v.x + info.half, v.z + info.half] as [number, number];
  });
  SCENE_SITES.set(key, { kind, corners });
}

/** Only the terrain mesh is on this layer too: the draw check renders it alone. */
export const DRAW_CHECK_LAYER = 5;
const DRAW_CHECK_PX = 10; // pixels per cell side in the draw check
const DRAW_CHECK_EDGE_PX = 3; // edge band left out: overlay patches have organic, noise-warped outlines (Terrain layer 4, D195)
// The smooth front (bilinear ignition time + noise, Charbel 2026-11-15) runs up to this many minutes ahead of / behind
// the recorded minute inside a cell; glow and embers fade over the same time after a cell goes out.
const DRAW_CHECK_TOL_MIN = 3;

/** Draw check result: cells whose drawn pixels disagree with the episode at the shader's minute. */
export interface DrawCheck {
  t: number; // the shader's minute
  cells: number;
  burnWrong: number; // burn (char / front) drawn where the cell has not ignited, or missing where it has
  glowWrong: number; // glow drawn on a cell that is not BURNING
  overlayWrong: number; // wet / put-out / firebreak colour not exactly the cell's own (bleeding in from a neighbour)
  burning: number; // BURNING cells (for scale)
  wet: number;
  putOut: number;
  examples: { cell: number; kind: string; detail: string }[];
}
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
  putOutRoofsStillDrawn: number; // roofs / tanks still drawn on put-out house cells (must be 0)
  wallsNotBlackened: number; // house walls not black on a BURNING / BURNED cell (must be 0)
  wallsBlackenedEarly: number; // house walls black on a cell that has not burned (must be 0)
  houseCellsChecked: number;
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
  drawCheck(): DrawCheck | null;
  eventFrames(type: string): number[];
  /** Footprints of the drawn site models and water-point tanks (spacing check). */
  sites(): { key: string; kind: string; corners: [number, number][] }[];
  /** The drawn spread path (Fire history): ignition, then the head of the fire at each hourly isochrone (V6b). */
  spreadPath(): SpreadStep[];
  /** Jets drawn at the current frame: start (nozzle), recorded crew position, recorded target, where the core lands. */
  sprays(): { id: string; nozzle: [number, number]; crew: [number, number] | null; target: [number, number]; lands: [number, number] }[];
  /** Every helicopter drop: the hover (from … at, sim minutes), how far the drawn helicopter moves during it, and how
   * far it is from the drop point when the water leaves. */
  drops(): { id: string; from: number; at: number; hoverMoveM: number; offM: number; x: number; y: number }[];
  /** V3 (debug builds only, lib/debug.ts): per engine / hand crew, the drawn lead firefighter and the recorded crew. */
  crews?(position: number): {
    id: string;
    out: boolean;
    lead: [number, number] | null;
    recorded: [number, number] | null;
    drawn: { shown: number; lead: [number, number] | null; footVisible: boolean } | null;
  }[];
  /** V3 (debug builds only): every event of a type with its frame, unit and place (screenshots aim at them). */
  events?(type: string): { frame: number; unit: string | null; x: number; y: number }[];
  /** V3b (debug builds only): the drawn helicopter speeds by flight phase, read from the tracks (speed check). */
  heliSpeeds?(): HeliSpeeds[];
  ground(x: number, y: number): number | null;
  onRoad(x: number, y: number, tol: number): boolean;
  project(x: number, y: number): { x: number; y: number } | null;
}

export function installProbe(replay: Replay, units: Map<string, THREE.Object3D>, cellM: number, playhead: { current: { position: number; playing: boolean } }) {
  const n2 = replay.state.length;
  const half = (Math.sqrt(n2) * cellM) / 2;
  const probe: ViewerProbe = {
    seek: (frame) => {
      wakeRender(); // the canvas may be resting (components/RenderPump.tsx)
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
    drawCheck: () => drawCheck(replay),
    sites: () => [...SCENE_SITES].map(([key, s]) => ({ key, ...s })),
    spreadPath: () => SCENE_HISTORY.path,
    sprays: () => {
      const minute = Math.min(replay.frame + 1, replay.frames.length - 1); // the minute in progress (WaterFx)
      const frame = replay.frames[minute];
      return [...SCENE_WATER.sprays]
        .filter(([, s]) => s.frame === minute && minute > replay.frame)
        .map(([id, s]) => {
          const u = frame.units.find((v) => v.id === id);
          return { id, nozzle: s.nozzle, crew: u?.crew ? [u.crew.x, u.crew.y] : null, target: s.target, lands: s.lands };
        });
    },
    drops: () => {
      const tracks = SCENE_WATER.tracks;
      if (!tracks) return [];
      const a = makeSample();
      const b = makeSample();
      const ids = replay.frames[0].units.map((u) => u.id);
      return tracks.flatMap((t, ui) =>
        t.drops.map((d) => {
          sampleTrack(t, d.from, a);
          let move = 0;
          for (let k = 1; k <= 10; k++) {
            sampleTrack(t, d.from + ((d.at - d.from) * k) / 10, b);
            move = Math.max(move, Math.hypot(b.x - a.x, b.y - a.y));
          }
          sampleTrack(t, d.at, b);
          return { id: ids[ui], from: d.from, at: d.at, hoverMoveM: move, offM: Math.hypot(b.x - d.x, b.y - d.y), x: d.x, y: d.y };
        }),
      );
    },
    eventFrames: (type) => replay.frames.flatMap((f, i) => (f.events.some((e) => e.type === type) ? [i] : [])),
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
  if (DEBUG_TOOLS) Object.assign(probe, debugProbe(replay));
  (window as unknown as { __viewer?: ViewerProbe }).__viewer = probe;
}

/** One helicopter's drawn speeds per phase (km/h; climb also m/s up), recorded travel speed, refill and drop times. */
export interface HeliSpeeds {
  id: string;
  phases: Record<string, { samples: number; medianKmh: number; p90Kmh: number; maxKmh: number; medianClimbMs?: number }>;
  recordedTravelKmh: { minutes: number; median: number; p90: number };
  refillMinutes: number[]; // each run of recorded "refilling" minutes
  dropHoverMinutes: number[]; // each drop's hover (tracks.ts drops: from … at)
  fastest: { at: number; kmh: number; minuteM: number; hold: boolean; status: string }[]; // the 5 fastest drawn samples
}

const stats = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  const q = (f: number) => (s.length ? s[Math.min(s.length - 1, Math.floor(f * s.length))] : 0);
  return { samples: s.length, medianKmh: q(0.5), p90Kmh: q(0.9), maxKmh: s.length ? s[s.length - 1] : 0 };
};

/** The debug-only probe calls (lib/debug.ts). */
function debugProbe(replay: Replay): Pick<ViewerProbe, "crews" | "events" | "heliSpeeds"> {
  return {
    crews: (position) => {
      // V3: each engine / hand crew at a playhead position: the drawn lead firefighter (tracks.ts crewArc) and the
      // crew the episode records at the end of the minute in progress.
      const tracks = SCENE_WATER.tracks;
      if (!tracks) return [];
      const ids = replay.frames[0].units.map((u) => u.id);
      const minute = Math.min(Math.floor(position) + 1, replay.frames.length - 1);
      const arc = { out: false, s: 0, from: 0, close: 0 };
      const pt: [number, number] = [0, 0];
      return tracks.flatMap((t, ui) => {
        if (t.type !== "crew") return [];
        crewArc(t, position, arc);
        const rec = replay.frames[minute].units[ui].crew;
        const drawn = SCENE_CREWS.get(ids[ui]);
        return [{ id: ids[ui], out: arc.out, lead: arc.out ? [...crewPointAt(t, arc.s, pt)] as [number, number] : null, recorded: rec ? ([rec.x, rec.y] as [number, number]) : null, drawn: drawn ? { ...drawn } : null }];
      });
    },
    events: (type) => replay.frames.flatMap((f, i) => f.events.filter((e) => e.type === type).map((e) => ({ frame: i, unit: e.unit ?? null, x: e.x, y: e.y }))),
    heliSpeeds: () => {
      // Every 6 sim-seconds along each helicopter's drawn track: horizontal speed over the next 6 s and the climb rate;
      // the phase from the drawn height and the recorded status of the minute in progress. Read-only.
      const tracks = SCENE_WATER.tracks;
      if (!tracks) return [];
      const ids = replay.frames[0].units.map((u) => u.id);
      const a = makeSample();
      const b = makeSample();
      const dt = 60 / SUB;
      return tracks.flatMap((t, ui) => {
        if (t.type !== "heli") return [];
        const by: Record<string, number[]> = {};
        const climb: number[] = [];
        const add = (k: string, v: number) => (by[k] ??= []).push(v);
        const fast: HeliSpeeds["fastest"] = [];
        const last = replay.frames.length - 1;
        for (let p = 0; p + 1 / SUB <= last; p += 1 / SUB) {
          sampleTrack(t, p, a);
          sampleTrack(t, p + 1 / SUB, b);
          const kmh = (Math.hypot(b.x - a.x, b.y - a.y) / dt) * 3.6;
          const vz = (b.alt - a.alt) / dt;
          const u = replay.frames[Math.min(Math.floor(p) + 1, last)].units[ui];
          if (a.agl >= 2 && kmh > 140) fast.push({ at: Math.round(p * 10) / 10, kmh: Math.round(kmh), minuteM: Math.round(t.s[Math.floor(p) + 1] - t.s[Math.floor(p)]), hold: t.holds.has(Math.floor(p)), status: u.status });
          if (t.drops.some((d) => p >= d.from && p < d.at)) add("drop hover", kmh);
          else if (u.status === "refilling" && a.agl < 40) add("dip hover", kmh);
          else if (a.agl < 2) continue; // on the ground
          else if (vz > 1.5) {
            add("climb", kmh);
            climb.push(vz);
          } else if (vz < -1.5) add("descent", kmh);
          else if (a.agl > 80) add("cruise", kmh);
          else add("low level", kmh);
        }
        const phases: HeliSpeeds["phases"] = {};
        for (const [k, v] of Object.entries(by)) phases[k] = stats(v);
        if (phases.climb) phases.climb.medianClimbMs = stats(climb).medianKmh;
        const travel: number[] = [];
        const refills: number[] = [];
        let run = 0;
        for (let i = 1; i <= last; i++) {
          const u = replay.frames[i].units[ui];
          if (u.status === "traveling") travel.push(t.v[i] * 0.06);
          if (u.status === "refilling") run++;
          else if (run) {
            refills.push(run);
            run = 0;
          }
        }
        const ts = stats(travel);
        return [{ id: ids[ui], phases, recordedTravelKmh: { minutes: ts.samples, median: ts.medianKmh, p90: ts.p90Kmh }, refillMinutes: refills, dropHoverMinutes: t.drops.map((d) => d.at - d.from), fastest: fast.sort((x, y) => y.kmh - x.kmh).slice(0, 5) }];
      });
    },
  };
}


/** Render the terrain mesh alone, straight from above, with the real shader in check mode (Terrain.tsx `uDrawCheck`),
 * DRAW_CHECK_PX pixels per cell, and compare every pixel with the episode at the shader's minute:
 * judged on each cell's core (its edge band may blend with the neighbour):
 * - a cell that never burns (wet patch that held, unburned island): no burn (R) at all; a cell ignited more than
 *   DRAW_CHECK_TOL_MIN minutes ago: burned everywhere; one igniting later than that: not burned (the smooth front);
 * - glow (G) only on cells BURNING within DRAW_CHECK_TOL_MIN of that minute (never on wet, unburned, put-out cells);
 * - overlay alpha (B) exactly the cell's own `cellOverlay` alpha (no wet patch bigger than its cell + the band).
 * Debug only (truth check): allocates. */
function drawCheck(replay: Replay): DrawCheck | null {
  const { mesh, info, gl, now } = SCENE_TERRAIN;
  if (!mesh || !info || !gl || !now) return null;
  const n = info.n;
  const K = DRAW_CHECK_PX;
  const size = n * K;
  const half = (n * info.cell) / 2;
  const target = new THREE.WebGLRenderTarget(size, size);
  const camera = new THREE.OrthographicCamera(-half, half, half, -half, 1, 2e5);
  camera.position.set(0, 1e5, 0);
  camera.up.set(0, 0, -1); // screen up = north (−Z)
  camera.lookAt(0, 0, 0);
  camera.layers.set(DRAW_CHECK_LAYER);
  let root: THREE.Object3D = mesh;
  while (root.parent) root = root.parent;
  const pixels = new Uint8Array(size * size * 4);
  SCENE_TERRAIN.drawCheck.value = 1;
  const before = gl.getRenderTarget();
  gl.setRenderTarget(target);
  gl.render(root, camera);
  gl.readRenderTargetPixels(target, 0, 0, size, size, pixels);
  gl.setRenderTarget(before);
  SCENE_TERRAIN.drawCheck.value = 0;
  target.dispose();

  const t = now.value;
  const TOL = DRAW_CHECK_TOL_MIN;
  const E = DRAW_CHECK_EDGE_PX;
  const rgba: RGBA = [0, 0, 0, 0];
  const out: DrawCheck = { t, cells: n * n, burnWrong: 0, glowWrong: 0, overlayWrong: 0, burning: 0, wet: 0, putOut: 0, examples: [] };
  const note = (cell: number, kind: string, detail: string) => out.examples.length < 12 && out.examples.push({ cell, kind, detail });
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const i = r * n + c;
      const ignite = replay.igniteT[i];
      const leave = replay.leaveT[i];
      const burnAll = ignite >= 0 && ignite <= t - TOL;
      const burnNone = ignite < 0 || ignite > t + TOL;
      const glowOk = ignite >= 0 && ignite <= t + TOL && leave > t - TOL;
      const alpha = cellOverlay(replay, i, rgba)[3];
      if (replay.state[i] === CODE.BURNING) out.burning++;
      if (replay.state[i] === CODE.WET) out.wet++;
      if (replay.putOut(i)) out.putOut++;
      let burned = 0;
      let glow = 0;
      let alphaBad = 0;
      for (let a = E; a < K - E; a++) {
        const py = size - 1 - (r * K + a); // read-back rows go bottom (south) → top (north)
        for (let b = E; b < K - E; b++) {
          const p = 4 * (py * size + c * K + b);
          if (pixels[p] > 127) burned++;
          if (pixels[p + 1] > 127) glow++;
          if (pixels[p + 2] !== alpha) alphaBad++;
        }
      }
      if ((burnAll && burned < (K - 2 * E) ** 2) || (burnNone && burned > 0)) {
        out.burnWrong++;
        note(i, "burn", `${burned}/${(K - 2 * E) ** 2} px drawn burned, ignite ${ignite}, t ${t}`);
      }
      if (glow > 0 && !glowOk) {
        out.glowWrong++;
        note(i, "glow", `${glow} px glow, state ${CELL_STATES[replay.state[i]]}${replay.putOut(i) ? " (put out)" : ""}, ignite ${ignite}, leave ${leave}`);
      }
      if (alphaBad > 0) {
        out.overlayWrong++;
        note(i, "overlay", `${alphaBad}/${(K - 2 * E) ** 2} px overlay alpha ≠ ${alpha}, state ${CELL_STATES[replay.state[i]]}`);
      }
    }
  }
  return out;
}
