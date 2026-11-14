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
const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1.5 });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
for (const spec of shots) {
  const [name, query] = spec.split(/=(.*)/s);
  await page.goto(`http://localhost:4173/?perf=1&paused=1&quality=high&${query}`);
  await page.waitForFunction(() => (window.__perf?.fps ?? 0) > 0, null, { timeout: 60000 });
  await page.waitForTimeout(Number(process.env.SHOT_WAIT_MS ?? 6000));
  await page.screenshot({ path: `${outDir}/${name}.jpg`, type: "jpeg", quality: 80 });
  const perf = await page.evaluate(() => window.__perf);
  console.log(name, `fps ${perf.fps.toFixed(0)} calls ${perf.drawCalls} tris ${(perf.triangles / 1e6).toFixed(2)} M`);
}
if (errors.length) console.log("ERRORS:", errors.join(" | "));
await browser.close();
