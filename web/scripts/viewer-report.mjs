// Viewer report tool (VIEWER_BRIEF "Report back"): the same 5 camera positions as screenshots, plus FPS / draw calls /
// triangles per quality preset, measured on the RTX 4050 (Chromium with --force_high_performance_gpu).
//
//   npm run build && npm run preview -- --port 4173      (in another terminal)
//   node scripts/viewer-report.mjs <label>               → docs/audit/screens/<label>-*.png + <label>-perf.json
//
// Every number is printed with the GPU it ran on. The camera positions use the viewer's own deep links, so "before"
// and "after" are exactly the same views.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const label = process.argv[2] ?? "now";
const BASE = "http://localhost:4173/";
const RUN = "bank_28_r169c68k0_nearest_s13"; // villages, forest, helicopters flying, daytime, ends in an escape
const T = 150; // sim-minute shown
const OUT = "../docs/audit/screens";
const VIEWS = {
  "1-overview": "",
  "2-fire": "&view=fire",
  "3-helibase": "&view=helibase",
  "4-reservoir": "&view=reservoir",
  "5-follow-heli": "&follow=heli_1",
};

mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL || undefined, // PW_CHANNEL=chrome → the installed Google Chrome
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion",
         "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--enable-precise-memory-info"],
});
const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1.5 });
const settle = async (ms) => {
  await page.waitForFunction(() => (window.__perf?.fps ?? 0) > 0, null, { timeout: 60000 });
  await page.waitForTimeout(ms);
};
/** Median of 5 one-second probe readings. */
const measure = async () => {
  const s = [];
  for (let i = 0; i < 5; i++) {
    await page.waitForTimeout(1100);
    s.push(await page.evaluate(() => window.__perf));
  }
  s.sort((a, b) => a.fps - b.fps);
  const m = s[2];
  return { fps: +m.fps.toFixed(1), fpsMin: +s[0].fps.toFixed(1), p95ms: +m.frameMsP95.toFixed(1), drawCalls: m.drawCalls,
           Mtriangles: +(m.triangles / 1e6).toFixed(2), geometries: m.geometries, textures: m.textures, canvas: m.canvas,
           heapMB: m.heapMB && +m.heapMB.toFixed(0), gpu: m.gpu };
};

const report = { label, date: new Date().toISOString(), run: RUN, t: T, screens: {}, presets: {} };
for (const [name, q] of Object.entries(VIEWS)) {
  await page.goto(`${BASE}?perf=1&run=${RUN}&t=${T}&paused=1&quality=high${q}`);
  await settle(name.includes("follow") ? 8000 : 12000);
  const file = `${OUT}/${label}-${name}.jpg`; // JPEG keeps the repo small (PNG was ~3 MB each)
  await page.screenshot({ path: file, type: "jpeg", quality: 82 });
  // The path as seen from the repository root (OUT starts with "../" because the script runs in web/), D263.
  report.screens[name] = { file: path.posix.relative("..", file), ...(await measure()) };
  console.log(name, JSON.stringify(report.screens[name]));
}
for (const quality of ["high", "medium", "low"]) {
  for (const [name, q] of [["overview", ""], ["fire", "&view=fire"]]) {
    await page.goto(`${BASE}?perf=1&run=${RUN}&t=${T}&paused=1&quality=${quality}${q}`);
    await settle(20000); // let the outer world finish streaming
    report.presets[`${quality}-${name}`] = await measure();
    console.log(quality, name, JSON.stringify(report.presets[`${quality}-${name}`]));
  }
}
writeFileSync(`${OUT}/${label}-perf.json`, JSON.stringify(report, null, 1) + "\n");
await browser.close();
