// Measuring the viewer (FIX_BRIEF Phase 7a: measure before changing anything).
//
//   ?perf=1                 overlay + window.__perf: FPS, p95 frame time, draw calls, triangles, geometries,
//                           textures, canvas size × device-pixel ratio, JS heap, React commits per second
//   ?trees=0  ?bloom=0  ?shadows=0  ?labels=0  ?world=0  ?flames=0  ?unitshadows=0  ?shadowcache=0
//                           switch ONE layer off, to find the real culprit by bisection instead of guessing
//   ?dpr=1                  fixed device-pixel ratio (default: the preset's range)
//   ?shadowtype=percentage  shadow filter: soft (PCF soft, R3F default) | percentage (PCF) | basic
//
// Flags only switch things OFF; with no flags the viewer is unchanged.

const query = new URLSearchParams(window.location.search);
const on = (key: string) => query.get(key) !== "0";

export const FLAGS = {
  perf: query.get("perf") === "1",
  trees: on("trees"),
  bloom: on("bloom"),
  shadows: on("shadows"),
  labels: on("labels"),
  world: on("world"),
  flames: on("flames"),
  unitShadows: on("unitshadows"), // V6: the units' own shadow pass (UnitShadows.tsx)
  shadowCache: on("shadowcache"), // V6: 0 = redraw the sun's shadow map every frame, as before (lib/shadowCache.ts)
  history: on("history"), // fire-history overlay (D128): its orange lines would count as fire in the direction check
  dpr: query.has("dpr") ? Number(query.get("dpr")) : null,
  shadowType: query.get("shadowtype") as "soft" | "percentage" | "basic" | null, // measuring only
};

export interface PerfStats {
  fps: number;
  frameMsP95: number;
  drawCalls: number; // per frame, all render passes (bloom included)
  triangles: number;
  geometries: number;
  textures: number;
  canvas: string; // "width×height CSS px @ DPR"
  heapMB: number | null; // Chrome only
  reactCommitsPerSec: number; // NaN in production builds (React's Profiler is dev-only)
  sceneCommitsPerSec: number; // renders of the 3D Scene (target 0 during playback; dev StrictMode doubles)
  flags: string;
  target: [number, number];
  northOnScreenDeg: number; // where world north points on screen, clockwise from up (tests compare the compass) // camera orbit point (x east, z south, m from the window centre) — for tests
  gpu: string; // WEBGL_debug_renderer_info: which GPU this measurement ran on (VIEWER_BRIEF V2)
}

/** React commits, counted by the <Profiler> in main.tsx when ?perf=1. */
export const reactCommits = { count: 0, scene: 0 }; // App commits (Profiler) · Scene function renders

declare global {
  interface Window {
    __perf?: PerfStats;
  }
}
