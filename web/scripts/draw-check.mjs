// Draw check (V2 audit 2026-11-15): does the 3D terrain DRAW each cell exactly as the episode records it, pixel by pixel?
//
//   npm run build && npm run preview -- --port 4173      (in web/, another terminal)
//   node scripts/draw-check.mjs <out-dir> [run ids…]      (default: the 4 demo fires + Qaraoun, nearest)
//
// The truth check (truth-check.mjs) compares the class the terrain is GIVEN per cell. This one asks the GPU: the
// viewer renders the terrain mesh alone from straight above with the real shader in check mode (lib/probe.ts
// `drawCheck`, Terrain.tsx `uDrawCheck`), 10 × 10 pixels per cell, and compares each cell's inner 6 × 6 (the outer
// band may blend with the neighbour, 0.2 cell) with the episode:
//   burn    — never on a cell that never burns (a wet patch that held, an unburned island); everywhere on a cell
//             ignited > 3 min ago; nowhere on one igniting > 3 min later (the smooth front may lead or lag 3 min)
//   glow    — fire glow (flames, front, embers) only on cells BURNING within 3 min: never on wet, unburned,
//             put-out or burned-out cells
//   overlay — the wet (with its time left), put-out and firebreak colour exactly the cell's own: no patch bigger
//             than its cell + the blend band
// at whole frames (the frame's minute exactly) and half-way between frames (playback). Pass = 0 cells wrong.
// Units: every helicopter drop hovers DROP_MIN over its point and releases there; every sampled jet leaves the
// recorded crew position and lands on the recorded cell, in the minute the spray was recorded.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const [outDir = "draw-check", ...ids] = process.argv.slice(2);
const RUNS = ids.length
  ? ids
  : ["chouf_01_r167c152k0_nearest_s13", "akkar_01_r65c67k0_nearest_s8", "bank_28_r169c68k0_nearest_s13", "bentael_01_r116c159k0_nearest_s7", "bank_42_r9c135k0_nearest_s29"];
const BASE = process.env.BASE_URL ?? "http://localhost:4173";
const EVERY = Number(process.env.EVERY ?? 15); // whole frames checked: every 15th + every frame with an extinguish
// Unit tolerances (check numbers, not physics): the drawn helicopter may drift ≤ 1 m during its hover, over a recorded
// cell centre ≤ 4σ of aim error from where the water landed; a jet starts ≤ 1 m from the recorded crew and its core lands ≤ 3 m from the cell
// centre the simulator sprayed (a tenth of a 30 m cell).
const DROP_MIN = 0.5; // configs/units.yaml heli.drop_min
const HOVER_M = 1;
const DROP_OFF_M = 48; // the drop event records where the WATER landed: the target cell centre + aim error σ 12 m (4σ)
const NOZZLE_M = 1;
const LAND_M = 3;
const SPRAY_SAMPLES = 30;
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
const errors = [];
const rows = [];
const examples = [];
let failed = false;

// V6 (D198): SWITCH_FROM=<run>,<run> opens another episode first (playing), then switches to the one checked inside the
// page, as the episode picker does, so the check covers "right after switching episodes".
const SWITCH_FROM = (process.env.SWITCH_FROM ?? "").split(",").filter(Boolean);
async function arrive(page, url, target) {
  const from = SWITCH_FROM.find((r) => r !== target);
  if (!from) return page.goto(url);
  await page.goto(url.replace(`run=${target}`, `run=${from}`).replace("paused=1", "t=26"));
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 0, null, { timeout: 90000 });
  await page.waitForTimeout(2500); // the first episode plays: its fire, units and textures are on the GPU
  await page.evaluate((id) => window.__switchRun(id), target);
  await page.waitForFunction((id) => window.__viewerRun === id, target, { timeout: 90000 });
}
for (const id of RUNS) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => errors.push(`${id}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`${id}: ${m.text()}`));
  await arrive(page, `${BASE}/?run=${id}&paused=1&charts=0&quality=low`, id);
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 0, null, { timeout: 90000 });
  const length = await page.evaluate(() => window.__viewer.length());
  const putOutFrames = await page.evaluate(() => window.__viewer.eventFrames("extinguish"));
  const whole = [...new Set([...Array.from({ length: Math.ceil(length / EVERY) }, (_, k) => k * EVERY), ...putOutFrames, length - 1])].filter((f) => f < length).sort((a, b) => a - b);
  const positions = [...whole, ...whole.filter((f) => f + 1 < length).map((f) => f + 0.5)];
  const row = { run: id, positions: positions.length, burnWrong: 0, glowWrong: 0, overlayWrong: 0, burningCells: 0, wetCells: 0, putOutCells: 0 };
  for (const pos of positions) {
    await page.evaluate((p) => window.__viewer.seek(p), pos);
    await page.waitForFunction((p) => window.__viewer.frame() === Math.floor(p), pos, { timeout: 30000 });
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done)))));
    const r = await page.evaluate(() => window.__viewer.drawCheck());
    if (!r) throw new Error(`${id}: drawCheck unavailable`);
    row.burnWrong += r.burnWrong;
    row.glowWrong += r.glowWrong;
    row.overlayWrong += r.overlayWrong;
    row.burningCells += r.burning;
    row.wetCells += r.wet;
    row.putOutCells += r.putOut;
    for (const e of r.examples) if (examples.length < 40) examples.push({ run: id, position: pos, t: r.t, ...e });
  }
  // ---- units: drops (hover over the point for DROP_MIN, water at the end) and jets (recorded nozzle → recorded cell)
  const drops = await page.evaluate(() => window.__viewer.drops());
  row.drops = drops.length;
  row.dropHoverMin = drops.length ? Math.min(...drops.map((d) => d.at - d.from)) : null;
  row.dropMoveMaxM = drops.length ? Math.max(...drops.map((d) => d.hoverMoveM)) : 0;
  row.dropOffMaxM = drops.length ? Math.max(...drops.map((d) => d.offM)) : 0;
  row.dropOffMeanM = drops.length ? drops.reduce((a, d) => a + d.offM, 0) / drops.length : 0; // ≈ σ√(π/2) = 15 m if all is right
  const bad = drops.filter((d) => d.hoverMoveM > HOVER_M || d.offM > DROP_OFF_M || d.at - d.from < DROP_MIN - 1e-6);
  row.dropsWrong = bad.length;
  for (const d of bad.slice(0, 3)) examples.push({ run: id, kind: "drop", ...d });
  const sprayFrames = await page.evaluate(() => window.__viewer.eventFrames("spray"));
  const pick = sprayFrames.filter((f) => f > 0).filter((_, k, all) => k % Math.max(1, Math.floor(all.length / SPRAY_SAMPLES)) === 0);
  row.sprays = 0;
  row.sprayNozzleMaxM = 0;
  row.sprayLandMaxM = 0;
  row.spraysWrong = 0;
  for (const f of pick) {
    await page.evaluate((p) => window.__viewer.seek(p), f - 0.5); // inside the minute f − 1 → f that recorded the spray
    await page.waitForFunction((p) => window.__viewer.frame() === p, f - 1, { timeout: 30000 });
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done)))));
    for (const s of await page.evaluate(() => window.__viewer.sprays())) {
      row.sprays++;
      const nozzleM = s.crew ? Math.hypot(s.nozzle[0] - s.crew[0], s.nozzle[1] - s.crew[1]) : 0; // aboard: from the truck
      const landM = Math.hypot(s.lands[0] - s.target[0], s.lands[1] - s.target[1]);
      row.sprayNozzleMaxM = Math.max(row.sprayNozzleMaxM, nozzleM);
      row.sprayLandMaxM = Math.max(row.sprayLandMaxM, landM);
      if (nozzleM > NOZZLE_M || landM > LAND_M) {
        row.spraysWrong++;
        if (examples.length < 40) examples.push({ run: id, kind: "spray", frame: f, ...s, nozzleM, landM });
      }
    }
  }
  if (row.burnWrong || row.glowWrong || row.overlayWrong || row.dropsWrong || row.spraysWrong) failed = true;
  rows.push(row);
  console.log(JSON.stringify(row));
  await page.close();
}
await browser.close();
writeFileSync(`${outDir}/draw-check.json`, JSON.stringify({ rows, examples, errors }, null, 1));
console.log(`${failed ? "FAIL" : "PASS"}: cells drawn differently from the data; console errors: ${errors.length}`);
for (const e of examples.slice(0, 10)) console.log("  ", JSON.stringify(e));
for (const e of errors.slice(0, 5)) console.log("  error:", e);
process.exit(failed || errors.length ? 1 : 0);
