// Scene check (viewer batch V2c): two things the truth check does not see.
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/scene-check.mjs <out-dir> [run id …]       (default: the Chouf and Qaraoun demo episodes)
//
// 1. Houses: the footprints of every house drawn in the window (window.__viewer.houses()) are tested pair by pair
//    with a separating-axis test written here (not the viewer's own): 0 pairs may overlap.
// 2. Burned trees: at 6 frames of the episode, every BURNED cell that was not put out by water must show no crown and
//    no bush, only charred trunks, and no roof on its houses (window.__viewer.burnedTrees(), read back from the
//    instanced meshes the GPU draws). Pass = 0 leaves, 0 uncharred trunks, 0 roofs, and at least one burned cell with
//    trees was seen (so the check is not empty).
// Writes scene-check.md and scene-check.json; exit code 1 on failure.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const [outDir, ...asked] = process.argv.slice(2);
if (!outDir) throw new Error("usage: node scripts/scene-check.mjs <out-dir> [run id …]");
const runs = asked.length ? asked : ["chouf_01_r167c152k0_nearest_s13", "bank_42_r9c135k0_nearest_s29"];
mkdirSync(outDir, { recursive: true });
const BASE = process.env.BASE_URL ?? "http://localhost:4173";

/** Do two rectangles (centre x, y; size w, d; turned by angle about the vertical) overlap? */
function overlap(a, b) {
  for (const t of [a.angle, a.angle + Math.PI / 2, b.angle, b.angle + Math.PI / 2]) {
    const ux = Math.cos(t);
    const uy = -Math.sin(t);
    const reach = (f) => (f.w / 2) * Math.abs(ux * Math.cos(f.angle) - uy * Math.sin(f.angle)) + (f.d / 2) * Math.abs(ux * Math.sin(f.angle) + uy * Math.cos(f.angle));
    if (Math.abs((b.x - a.x) * ux + (b.y - a.y) * uy) > reach(a) + reach(b)) return false;
  }
  return true;
}

const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"] });
const errors = [];
const rows = [];
let failed = false;
for (const run of runs) {
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`${BASE}/?run=${run}&paused=1&quality=medium&panel=0&t=0`);
  await page.waitForFunction(() => window.__viewer && window.__viewer.burnedTrees() != null, null, { timeout: 90000 });
  await page.waitForTimeout(4000);
  const houses = await page.evaluate(() => window.__viewer.houses());
  let overlaps = 0;
  for (let i = 0; i < houses.length; i++) {
    for (let j = i + 1; j < houses.length; j++) {
      if (Math.hypot(houses[i].x - houses[j].x, houses[i].y - houses[j].y) < 40 && overlap(houses[i], houses[j])) overlaps++;
    }
  }
  const length = await page.evaluate(() => window.__viewer.length());
  const frames = [0.1, 0.25, 0.45, 0.65, 0.85, 1].map((k) => Math.min(length - 1, Math.round(k * (length - 1))));
  const total = { burnedCells: 0, cellsWithTrees: 0, leavesStillDrawn: 0, trunksNotCharred: 0, roofsStillDrawn: 0, charredTrunks: 0 };
  for (const f of frames) {
    await page.evaluate((frame) => window.__viewer.seek(frame), f);
    await page.waitForFunction((frame) => window.__viewer.frame() === frame, f, { timeout: 30000 });
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done)))));
    const t = await page.evaluate(() => window.__viewer.burnedTrees());
    for (const k of Object.keys(total)) total[k] += t[k];
  }
  const ok = overlaps === 0 && total.leavesStillDrawn === 0 && total.trunksNotCharred === 0 && total.roofsStillDrawn === 0 && total.cellsWithTrees > 0;
  failed ||= !ok;
  rows.push({ run, houses: houses.length, overlaps, frames, ...total, ok });
  console.log(JSON.stringify(rows.at(-1)));
  await page.close();
}
await browser.close();
failed ||= errors.length > 0;
const md = [
  "| Episode | Houses | Overlapping pairs | Frames | Burned cells seen | … with trees | Leaves still drawn | Trunks not charred | Roofs still drawn | Charred trunks | OK |",
  "|---|---|---|---|---|---|---|---|---|---|---|",
  ...rows.map((r) => `| \`${r.run}\` | ${r.houses} | ${r.overlaps} | ${r.frames.length} | ${r.burnedCells} | ${r.cellsWithTrees} | ${r.leavesStillDrawn} | ${r.trunksNotCharred} | ${r.roofsStillDrawn} | ${r.charredTrunks} | ${r.ok ? "yes" : "NO"} |`),
].join("\n");
writeFileSync(`${outDir}/scene-check.json`, JSON.stringify({ date: new Date().toISOString(), runs: rows, consoleErrors: errors }, null, 1));
writeFileSync(`${outDir}/scene-check.md`, `${md}\n\nConsole errors: ${errors.length}\nResult: ${failed ? "FAIL" : "PASS"}\n`);
console.log(md);
console.log(`console errors: ${errors.length}`, errors.slice(0, 5).join(" | "));
console.log(failed ? "FAIL" : "PASS");
process.exit(failed ? 1 : 0);
