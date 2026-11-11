// Burst screenshots of something that happens while playing (e.g. a water drop, D96). Development aid.
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/burst-shot.mjs <out-dir> <name> "<query>" <ms after play, comma-separated>
//   e.g. node scripts/burst-shot.mjs ../shots drop "run=chouf_01_r167c152k0_nearest_s13&t=25.95&follow=heli_2" 300,900,1800
//
// Loads the deep link paused, waits for the scene (?perf=1 probe) and the outer world, presses Space to play (or
// "." to step one frame, STEP=1), then saves one screenshot per delay as <name>_<ms>.jpg.

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, name, query, delays] = process.argv.slice(2);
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
await page.goto(`http://localhost:4173/?perf=1&paused=1&quality=high&${query}`);
await page.waitForFunction(() => (window.__perf?.fps ?? 0) > 0, null, { timeout: 60000 });
await page.waitForTimeout(Number(process.env.SHOT_WAIT_MS ?? 8000));
await page.mouse.move(700, 500);
// STEP=1: step one frame and stay paused (effects that run in real seconds, like water, then play out on a frozen
// scene); otherwise Space starts playback. ZOOM_MS: hold "r" this long to zoom the camera in first.
if (process.env.ZOOM_MS) {
  await page.keyboard.down("r");
  await page.waitForTimeout(Number(process.env.ZOOM_MS));
  await page.keyboard.up("r");
}
// SPEED=1: click that playback-speed button (sim-minutes per second) before playing.
if (process.env.SPEED) await page.getByRole("radio", { name: `${process.env.SPEED}×`, exact: true }).click();
await page.mouse.move(700, 500);
await page.keyboard.press(process.env.STEP ? "." : "Space");
const start = Date.now();
for (const ms of delays.split(",").map(Number)) {
  await page.waitForTimeout(Math.max(0, ms - (Date.now() - start)));
  await page.screenshot({ path: `${outDir}/${name}_${ms}.jpg`, type: "jpeg", quality: 80 });
}
if (errors.length) console.log("ERRORS:", errors.join(" | "));
await browser.close();
