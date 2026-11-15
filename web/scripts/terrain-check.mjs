// Terrain check (VIEWER_PLAN V2): is the drawn land where the map file says it is?
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/terrain-check.mjs <out-dir> [run id …]    (default: the four real-terrain demo episodes)
//
// 1. Height: 50 random cells per map (fixed seed). For each, the height of the DRAWN terrain mesh at the cell centre
//    (window.__viewer.ground: a ray cast straight down onto the mesh the GPU draws, ÷ the relief exaggeration) against
//    the DEM value of that cell in the map file. Pass: every cell within 1 m. Cells on a levelled place (the staging
//    pad, flattened on purpose so vehicles stand level, lib/terrain.ts) are not sampled; the count is reported.
// 2. Roads: every frame of the episode, every engine truck (ids engine_* / crew_*) at its drawn position: is it on
//    a drawn road ribbon (window.__viewer.onRoad, the road's real width + ROAD_TOL_M)? Pass: ≥ 99 % of the
//    engine-frames. Trucks parked off the window (not drawn on the map) are counted apart.
// Also: 0 console errors. Exit code 1 if anything fails.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const [outDir = "terrain-check", ...asked] = process.argv.slice(2);
const RUNS = asked.length
  ? asked
  : ["chouf_01_r167c152k0_nearest_s13", "akkar_01_r65c67k0_nearest_s8", "bentael_01_r116c159k0_nearest_s7", "bank_28_r169c68k0_nearest_s13"];
const BASE = process.env.BASE_URL ?? "http://localhost:4173";
const SAMPLES = 50;
const TOL_M = 1; // height tolerance (VIEWER_PLAN V2)
const ROAD_TOL_M = 0.5; // 🔴 a truck's centre may be this far outside the ribbon edge
const ROAD_PASS = 0.99;
const STAGING_OUTER_M = 45 * 2.4; // lib/terrain.ts STAGING_RADIUS_M × outer factor: the levelled pad and its blend
mkdirSync(outDir, { recursive: true });

/** Seeded PRNG (mulberry32), the same as the viewer's. */
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
const errors = [];
const rows = [];
let failed = false;
for (const run of RUNS) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => errors.push(`${run}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`${run}: ${m.text()}`));
  await page.goto(`${BASE}/?paused=1&charts=0&panel=0&quality=low&run=${run}`);
  await page.waitForFunction(() => window.__viewer && window.__viewer.ground(100, 100) != null, null, { timeout: 90000 });
  const mapId = run.replace(/_(nearest|do_nothing|line_ahead|random)_s\d+$/, "");
  const map = await page.evaluate(async (id) => {
    const m = await (await fetch(`data/maps/${id}.json`)).json();
    return { n: m.size[0], cell: m.cell_m, elevation: m.layers.elevation, staging: m.meta.staging ?? null };
  }, mapId);

  // ---- 1. height of the drawn ground at 50 cell centres
  const rand = rng(20261114);
  const cells = [];
  let skipped = 0;
  while (cells.length < SAMPLES) {
    const cell = Math.floor(rand() * map.n * map.n);
    const x = ((cell % map.n) + 0.5) * map.cell;
    const y = (Math.floor(cell / map.n) + 0.5) * map.cell;
    if (map.staging && Math.hypot(x - map.staging[0], y - map.staging[1]) < STAGING_OUTER_M) {
      skipped++;
      continue;
    }
    cells.push({ cell, x, y, dem: map.elevation[cell] });
  }
  const drawn = await page.evaluate((list) => list.map((c) => window.__viewer.ground(c.x, c.y)), cells);
  const diffs = cells.map((c, i) => ({ ...c, drawn: drawn[i], diff: drawn[i] == null ? Infinity : drawn[i] - c.dem }));
  const maxDiff = Math.max(...diffs.map((d) => Math.abs(d.diff)));
  const heightOk = diffs.every((d) => Math.abs(d.diff) <= TOL_M);

  // ---- 2. engines on a drawn road, every frame
  const frames = await page.evaluate(() => window.__viewer.length() - 1); // index of the last frame
  let checked = 0;
  let onRoad = 0;
  let offMap = 0;
  const misses = [];
  const size = map.n * map.cell;
  for (let f = 0; f <= frames; f++) {
    await page.evaluate((frame) => window.__viewer.seek(frame), f);
    await page.waitForFunction((frame) => window.__viewer.frame() === frame, f, { timeout: 30000 });
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done)))));
    const result = await page.evaluate(
      ([tol, size]) =>
        window.__viewer
          .units()
          .filter((u) => /^(engine|crew)_/.test(u.id))
          .map((u) => ({ id: u.id, x: u.x, y: u.y, inside: u.x >= 0 && u.y >= 0 && u.x < size && u.y < size, road: window.__viewer.onRoad(u.x, u.y, tol) })),
      [ROAD_TOL_M, size],
    );
    for (const u of result) {
      if (!u.inside) {
        offMap++;
        continue;
      }
      checked++;
      if (u.road) onRoad++;
      else if (misses.length < 12) misses.push({ frame: f, id: u.id, x: Math.round(u.x), y: Math.round(u.y) });
    }
  }
  const roadShare = checked ? onRoad / checked : 1;
  const roadOk = roadShare >= ROAD_PASS;
  const row = { run, samples: SAMPLES, stagingSkipped: skipped, maxHeightDiffM: Number(maxDiff.toFixed(3)), heightOk, frames: frames + 1, engineFrames: checked, onRoad, offMap, roadShare: Number(roadShare.toFixed(4)), roadOk, misses, worstCells: diffs.sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff)).slice(0, 3) };
  rows.push(row);
  failed ||= !heightOk || !roadOk;
  console.log(JSON.stringify({ ...row, misses: row.misses.length, worstCells: row.worstCells.map((d) => `${d.cell}: ${d.diff.toFixed(2)} m`) }));
  await page.close();
}
await browser.close();
failed ||= errors.length > 0;
const md = [
  "| Episode | Cells sampled | Largest height difference | Height within 1 m | Engine-frames on the map | On a drawn road | Share | ≥ 99 % |",
  "|---|---|---|---|---|---|---|---|",
  ...rows.map((r) => `| \`${r.run}\` | ${r.samples} (${r.stagingSkipped} on the staging pad skipped) | ${r.maxHeightDiffM.toFixed(2)} m | ${r.heightOk ? "yes" : "NO"} | ${r.engineFrames} | ${r.onRoad} | ${(r.roadShare * 100).toFixed(2)} % | ${r.roadOk ? "yes" : "NO"} |`),
].join("\n");
writeFileSync(`${outDir}/terrain-check.json`, JSON.stringify({ date: new Date().toISOString(), tolM: TOL_M, roadTolM: ROAD_TOL_M, rows, consoleErrors: errors }, null, 1));
writeFileSync(`${outDir}/terrain-check.md`, `${md}\n\nConsole errors: ${errors.length}\n${failed ? "FAIL" : "PASS"}\n`);
console.log(md);
console.log("console errors:", errors.length, errors.slice(0, 3).join(" | "));
console.log(failed ? "FAIL" : "PASS");
process.exit(failed ? 1 : 0);
