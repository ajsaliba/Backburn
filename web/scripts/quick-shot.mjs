// Quick screenshots of any deep link (development aid; the full before/after report is viewer-report.mjs).
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/quick-shot.mjs <out-dir> "<name>=<query>" ...
//   e.g. node scripts/quick-shot.mjs ../shots "fire=run=bank_28_r169c68k0_nearest_s13&t=150&view=fire"
//
// Uses the installed Google Chrome (PW_CHANNEL=chrome by default here) on the high-performance GPU, waits until the
// ?perf=1 probe reports, then 6 s for the outer world to stream in.

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, ...shots] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion",
         "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
// SHOT_SIZE=1600x900 (default 1707x1067, the laptop screen at 150 %), SHOT_DPR=1 (default 1.5), SHOT_PERF=0 hides the perf line.
const [W, H] = (process.env.SHOT_SIZE ?? "1707x1067").split("x").map(Number);
const PERF = process.env.SHOT_PERF === "0" ? "" : "perf=1&";
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: Number(process.env.SHOT_DPR ?? 1.5) });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
for (const spec of shots) {
  const [name, query] = spec.split(/=(.*)/s);
  await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?${PERF}paused=1&quality=${process.env.SHOT_QUALITY ?? "high"}&${query}`);
  await page.waitForFunction(() => Boolean(window.__viewer), null, { timeout: 60000 });
  await page.waitForTimeout(Number(process.env.SHOT_WAIT_MS ?? 6000));
  await page.screenshot({ path: `${outDir}/${name}.jpg`, type: "jpeg", quality: 80 });
  const perf = await page.evaluate(() => window.__perf);
  console.log(name, perf ? `fps ${perf.fps.toFixed(0)} calls ${perf.drawCalls} tris ${(perf.triangles / 1e6).toFixed(2)} M` : "saved");
}
if (errors.length) console.log("ERRORS:", errors.join(" | "));
await browser.close();
