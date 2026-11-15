// The viewer's 2D map of a whole episode window, cropped to the window, for the topo-map comparison (VIEWER_PLAN V2).
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/topo-shot.mjs <out.png> <run id>
//   then (repo root): uv run python scripts/viewer_topo_compare.py <map id> <out.png> <side-by-side.png>
//
// The 2D map in the top view (north up), relief at true scale (?relief=1), no labels, every HUD plate hidden. The four
// window corners are projected to the screen (window.__viewer.project) and saved next to the picture (<out>.json);
// the comparison script warps that quadrilateral to a square, so it shows the 5.76 km window and nothing else.

import { chromium } from "@playwright/test";
import { writeFileSync } from "node:fs";

const [out, run] = process.argv.slice(2);
if (!out || !run) throw new Error("usage: node scripts/topo-shot.mjs <out.png> <run id>");
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const page = await browser.newPage({ viewport: { width: 1400, height: 1400 }, deviceScaleFactor: 1 });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?run=${run}&t=0&paused=1&map=2d&view=top&relief=1&panel=0&labels=0&flames=0&quality=high`);
await page.waitForFunction(() => window.__viewer && window.__viewer.ground(100, 100) != null, null, { timeout: 90000 });
await page.waitForTimeout(6000);
await page.addStyleTag({ content: "#top-bar, [data-hud], .glass, header { display: none !important; }" });
// Zoom out until the whole window is on the screen (the top view frames it tightly).
const size0 = await page.evaluate(() => Math.sqrt(window.__viewer.cells().length) * 30);
for (let k = 0; k < 12; k++) {
  const fits = await page.evaluate((s) => [[0, 0], [s, 0], [s, s], [0, s]].every(([x, y]) => {
    const p = window.__viewer.project(x, y);
    return p && p.x > 20 && p.y > 20 && p.x < innerWidth - 20 && p.y < innerHeight - 20;
  }), size0);
  if (fits) break;
  await page.mouse.move(700, 700);
  await page.mouse.wheel(0, 250);
  await page.waitForTimeout(1500);
}
await page.waitForTimeout(3000);
const size = await page.evaluate(() => Math.sqrt(window.__viewer.cells().length) * 30);
const corners = await page.evaluate((s) => [[0, 0], [s, 0], [s, s], [0, s]].map(([x, y]) => window.__viewer.project(x, y)), size);
// The whole page, plus the window's corners (NW, NE, SE, SW) in its pixels: the comparison script warps that
// quadrilateral to a square (the top view is tilted a fraction of a degree, so the window is not exactly square).
await page.screenshot({ path: out });
const meta = { out, windowM: size, corners: corners.map((c) => [Number(c.x.toFixed(1)), Number(c.y.toFixed(1))]), consoleErrors: errors };
writeFileSync(`${out}.json`, JSON.stringify(meta));
console.log(JSON.stringify(meta));
await browser.close();
