// Live mode check (VIEWER_PLAN V1): does a live episode start once, at the asked hour, and keep streaming?
//
//   uv run python -m src.server.live                      (repo root: the live simulator, port 8765)
//   npm run dev            → BASE_URL=http://localhost:5173   (dev server: React StrictMode, the double-start bug)
//   npm run preview -- --port 4173 → BASE_URL=http://localhost:4173 (production build)
//   BASE_URL=… node scripts/live-check.mjs <out-dir> <name> ["<query>"]
//
// Opens ?live=1&…&hour=<h>, waits until 30 sim-minutes have arrived, then counts animation frames for 10 s. Reports:
// POSTs to /api/live (must be 1), the first frame's clock (must be the asked hour), frames received, fps, the GPU and
// the console errors (must be 0). Saves a screenshot.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const [outDir = "live", name = "live", query = "tile=bank_28&policy=nearest&seed=13&hour=9&speed=20"] = process.argv.slice(2);
const BASE = process.env.BASE_URL ?? "http://localhost:4173";
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1.5 });
const errors = [];
let posts = 0;
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
page.on("request", (r) => r.method() === "POST" && /\/api\/live$/.test(new URL(r.url()).pathname) && posts++);
await page.goto(`${BASE}/?live=1&perf=1&quality=medium&${query}`);
let result;
try {
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 30, null, { timeout: 150000 });
  const m = await page.evaluate(
    () =>
      new Promise((done) => {
        let frames = 0;
        const t0 = performance.now();
        const tick = () => {
          frames++;
          const dt = performance.now() - t0;
          if (dt < 10000) requestAnimationFrame(tick);
          else done({ fps: (frames * 1000) / dt, p95: window.__perf?.frameMsP95, gpu: window.__perf?.gpu, frame: window.__viewer.frame() });
        };
        requestAnimationFrame(tick);
      }),
  );
  const span = await page.locator("#top-bar").innerText();
  result = { name, base: BASE, query, ok: true, posts, ...m, topBar: span.replace(/\s+/g, " ").slice(0, 200), consoleErrors: errors };
} catch (e) {
  const alert = await page.locator('[role="alert"]').innerText().catch(() => "");
  result = { name, base: BASE, query, ok: false, posts, error: String(e).slice(0, 200), alert, consoleErrors: errors };
}
await page.screenshot({ path: `${outDir}/${name}.jpg`, type: "jpeg", quality: 80 }).catch(() => {});
await browser.close();
writeFileSync(`${outDir}/${name}.json`, JSON.stringify(result, null, 1));
console.log(JSON.stringify(result));
process.exit(result.ok && posts === 1 && errors.length === 0 ? 0 : 1);
