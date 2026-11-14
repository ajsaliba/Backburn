// FPS table of a viewer batch (VIEWER_PLAN rule 4: ≥ 45 fps replay, ≥ 30 fps live at the default quality).
//
//   npm run build && npm run preview -- --port 4173        (in another terminal; for the live rows also the live
//                                                           server: uv run python -m src.server.live)
//   node scripts/fps-table.mjs <out-dir> ["name=query" …]   (default: the V1 views on the Chouf demo episode)
//
// Each row: the page is opened PLAYING, left 8 s to settle, then animation frames are counted for 10 s (the browser's
// own requestAnimationFrame, so it is what the screen shows). Also reported: the p95 frame time and the GPU from the
// ?perf=1 probe, and how often the truth view redrew. Chrome on the high-performance GPU, 1707×1067 at 1.5× (the
// laptop screen), like the other viewer scripts.

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const [outDir = "fps", ...asked] = process.argv.slice(2);
const RUN = "run=chouf_01_r167c152k0_nearest_s13&t=100&view=fire";
const CASES = asked.length
  ? asked.map((spec) => spec.split(/=(.*)/s).slice(0, 2))
  : [
      ["Replay 3D, Medium (default)", `${RUN}&quality=medium`],
      ["Replay 3D, Low", `${RUN}&quality=low`],
      ["Replay 3D, High", `${RUN}&quality=high`],
      ["Replay 2D map, Medium", `${RUN}&quality=medium&map=2d`],
      ["Replay truth view, Medium", `${RUN}&quality=medium&map=truth`],
      ["Replay 3D + truth inset, Medium", `${RUN}&quality=medium&inset=1`],
      ["Replay 3D heat layer, Medium", `${RUN}&quality=medium&layer=heat`],
      ["Replay 3D paths + sectors, Medium", `${RUN}&quality=medium&on=paths,sectors`],
    ];
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
const rows = [];
const errors = [];
for (const [name, query] of CASES) {
  const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1.5 });
  page.on("pageerror", (e) => errors.push(`${name}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`${name}: ${m.text()}`));
  await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?perf=1&${query}`);
  await page.waitForFunction(() => (window.__perf?.fps ?? 0) > 0, null, { timeout: 120000 });
  await page.waitForTimeout(8000);
  const m = await page.evaluate(
    () =>
      new Promise((done) => {
        let frames = 0;
        let redraws = 0;
        let last = window.__truth;
        const t0 = performance.now();
        const tick = () => {
          frames++;
          if (window.__truth !== last) redraws++;
          last = window.__truth;
          const dt = performance.now() - t0;
          if (dt < 10000) requestAnimationFrame(tick);
          else done({ fps: (frames * 1000) / dt, truthRedrawsPerS: (redraws * 1000) / dt, p95: window.__perf.frameMsP95, gpu: window.__perf.gpu, calls: window.__perf.drawCalls, frame: window.__viewer?.frame() });
        };
        requestAnimationFrame(tick);
      }),
  );
  rows.push({ name, query, ...m });
  console.log(name, JSON.stringify(m));
  await page.close();
}
await browser.close();
const md = ["| View | FPS | p95 frame (ms) | Draw calls | Truth redraws / s |", "|---|---|---|---|---|", ...rows.map((r) => `| ${r.name} | ${r.fps.toFixed(0)} | ${Number(r.p95 ?? 0).toFixed(1)} | ${r.calls ?? "?"} | ${r.truthRedrawsPerS.toFixed(1)} |`)].join("\n");
writeFileSync(`${outDir}/fps.json`, JSON.stringify({ date: new Date().toISOString(), gpu: rows[0]?.gpu, rows, consoleErrors: errors }, null, 1));
writeFileSync(`${outDir}/fps.md`, `${md}\n\nGPU: ${rows[0]?.gpu}\nConsole errors: ${errors.length}\n`);
console.log(md);
console.log("GPU:", rows[0]?.gpu, "· console errors:", errors.length, errors.slice(0, 3).join(" | "));
