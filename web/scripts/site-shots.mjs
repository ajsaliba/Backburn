// Screenshots of the project website and its /simulator/ viewer copy (D97), served by the site's own server.
// Development aid (uses this folder's Playwright):
//   (in site/) npm run build && PORT=3001 npm start
//   node scripts/site-shots.mjs <out-dir> [base URL, default http://localhost:3001]
// Writes viewer.jpg (1600 × 1000, the site's image size), page-1280-light/dark.jpg, page-375-light/dark.jpg, and
// prints any page error or Content-Security-Policy violation (the site allows only its own files).

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, base = "http://localhost:3001"] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const problems = [];
const watch = (page) => {
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
};

// The viewer, as a visitor opens it from the site (SKIP_VIEWER=1: only the page).
if (!process.env.SKIP_VIEWER) {
  const viewer = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
  watch(viewer);
  await viewer.goto(`${base}/simulator/?run=bentael_01_r116c159k2_nearest_s7&t=42&paused=1&view=fire&quality=high`);
  await viewer.waitForTimeout(Number(process.env.SHOT_WAIT_MS ?? 14000));
  await viewer.screenshot({ path: `${outDir}/viewer.jpg`, type: "jpeg", quality: 78 });
}

// The page, desktop and phone, light and dark.
for (const [w, h] of [[1280, 900], [375, 812]]) {
  for (const scheme of ["light", "dark"]) {
    const page = await browser.newPage({ viewport: { width: w, height: h }, colorScheme: scheme });
    watch(page);
    await page.goto(base);
    await page.locator("#simulator").waitFor(); // content arrives from the API after the first paint
    await page.waitForTimeout(1500); // images above it settle their height
    await page.evaluate(() => window.scrollTo(0, document.getElementById("simulator").offsetTop + 120));
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${outDir}/page-${w}-${scheme}.jpg`, type: "jpeg", quality: 80 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (overflow) problems.push(`page ${w} px ${scheme}: horizontal scroll`);
    await page.close();
  }
}
console.log(problems.length ? `PROBLEMS:\n  ${problems.join("\n  ")}` : "no page errors, no CSP violations, no horizontal scroll");
await browser.close();
