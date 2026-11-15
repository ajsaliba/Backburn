// Quality presets (FIX_BRIEF Phase 7b), chosen from measurements, not guesses.
//
// Measured 2026-10-15 (production build, Intel UHD iGPU, 1339×951 @ DPR 1, ?perf=1 + switch-off flags):
// the old scene drew 24.2 M triangles per frame — ~22 M of them trees, drawn twice (the camera pass and the
// sun's shadow-map pass). Shadows off halved the triangles and doubled the FPS; DPR, bloom, labels and flames
// changed little. So the GPU was limited by geometry, and the presets mainly cut tree triangles:
//   - lighter tree meshes everywhere (≤ 300 triangles per tree, Vegetation.tsx);
//   - trees cast shadows only on High (houses, units and the relief still cast them on Medium);
//   - a tree budget per preset (the forest is thinned evenly, never cut off at the map edge);
//   - the outer "world" forest clumps are hidden on Low.

export type Quality = "low" | "medium" | "high";
export const QUALITY_LEVELS: Quality[] = ["low", "medium", "high"];

export interface QualitySettings {
  maxTrees: number; // inside the episode window
  treeShadows: boolean; // trees draw into the shadow map
  shadows: boolean; // any shadows at all
  dpr: [number, number]; // device-pixel-ratio range (the browser's own value, clamped)
  bloom: boolean;
  worldTrees: boolean; // forest clumps outside the window
  // Land around the window drawn like the window itself (World.tsx DETAIL chunks, 2026-10-27): every 1.92 km chunk whose
  // nearest point is within worldDetailM of the point looked at, with up to worldDetailTrees individual trees each.
  worldDetailM: number;
  worldDetailTrees: number;
  // Model trees (V2, D180): cells closer to the camera than this are drawn with the Polyfork models (0 = never).
  modelTreesM: number;
}

// V2 (2026-11-15, Charbel): every tree budget +25 % with the forest density (Vegetation.tsx TREES_PER_FULL_CELL 24 → 30).
// V2c (2026-11-15): tree budgets raised about 2.5× so a forest reads as a forest at mid distance; the far shapes are
// cheap (about 110 triangles a tree). 🔴 measured on the RTX 4050, see docs/audit/viewer/v2c/REPORT.md.
export const QUALITY: Record<Quality, QualitySettings> = {
  // Tree budgets raised 2026-10-16 with true-size trees (3× more per forest cell); the draw-call target was dropped
  // (REALISM_BRIEF Part C) — the RTX had 2.5× FPS headroom. Re-measured in docs/log/WORKLOG.md.
  high: { maxTrees: 250000, treeShadows: true, shadows: true, dpr: [1, 1.5], bloom: true, worldTrees: true, worldDetailM: 2400, worldDetailTrees: 45000, modelTreesM: 900 },
  medium: { maxTrees: 162500, treeShadows: false, shadows: true, dpr: [1, 1.25], bloom: false, worldTrees: true, worldDetailM: 2000, worldDetailTrees: 27500, modelTreesM: 600 },
  low: { maxTrees: 50000, treeShadows: false, shadows: false, dpr: [1, 1], bloom: false, worldTrees: false, worldDetailM: 2000, worldDetailTrees: 3750, modelTreesM: 0 },
};

/** One step down / up the ladder (clamped). */
export const lower = (q: Quality): Quality => QUALITY_LEVELS[Math.max(0, QUALITY_LEVELS.indexOf(q) - 1)];
export const higher = (q: Quality): Quality =>
  QUALITY_LEVELS[Math.min(QUALITY_LEVELS.length - 1, QUALITY_LEVELS.indexOf(q) + 1)];

// Auto mode (drei PerformanceMonitor): below 30 FPS → one step down; above 58 FPS → one step up, but never
// up again after a step down, so the quality cannot oscillate (each step rebuilds the trees).
export const AUTO_BOUNDS: [number, number] = [30, 58];
