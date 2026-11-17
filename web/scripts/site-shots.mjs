// Screenshots of the project website and its /simulator/ viewer copy (D97), served by the site's own server.
// Development aid (uses this folder's Playwright):
//   (in site/) npm run build && PORT=3001 npm start
//   node scripts/site-shots.mjs <out-dir> [base URL, default http://localhost:3001]
// Writes the site's images (hero-map.jpg + viewer-*.jpg: copy them to site/client/public/images/), then for the docs
// site-hero-dark.jpg (first screen), site-hero-light.jpg (first section in day mode), page-1280-light/dark.jpg and
// page-375-light/dark.jpg, and prints any page error or Content-Security-Policy violation
// (the site allows only its own files). Env: SKIP_VIEWER=1 = only the page, SHOT_WAIT_MS = wait for the 3D scene.
// Uses the machine's GPU through Direct3D (software rendering times out at high quality).

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, base = "http://localhost:3001"] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "chromium", args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-webgl"] });
const problems = [];
const watch = (page) => {
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
};

// `map`: only the 3D map, without the panels around it. The viewports are chosen so the map comes out about 1600 px wide
// (hero) or 16:10 (figures); the whole-console shots are 1600 × 1000.
const CHOUF = "run=chouf_01_r167c152k0_nearest_s13";
const BENTAEL = "run=bentael_01_r116c159k0_nearest_s7";
const SHOTS = [
  { name: "hero-map", width: 2000, height: 1155, query: `${CHOUF}&view=overview&t=345`, map: true, sectors: true },
  { name: "viewer-live", width: 1600, height: 1000, query: `${CHOUF}&view=overview&t=200` },
  { name: "viewer-fire", width: 1720, height: 1097, query: `${BENTAEL}&view=fire&t=42`, map: true },
  { name: "viewer-terrain", width: 1720, height: 1097, query: `${CHOUF}&view=top&t=0`, map: true },
  { name: "viewer-do-nothing", width: 1720, height: 1097, query: "run=chouf_01_r167c152k0_do_nothing_s13&view=top&t=345", map: true },
  { name: "viewer-follow-heli", width: 1600, height: 1000, query: `${CHOUF}&t=212`, followHeli: true },
];

if (!process.env.SKIP_VIEWER) {
  for (const shot of SHOTS) {
    const viewer = await browser.newPage({ viewport: { width: shot.width, height: shot.height }, deviceScaleFactor: 1 });
    watch(viewer);
    await viewer.goto(`${base}/simulator/?quality=high&paused=1&${shot.query}`);
    await viewer.locator("canvas").first().waitFor();
    await viewer.waitForTimeout(Number(process.env.SHOT_WAIT_MS ?? 10000));
    if (shot.sectors) {
      await viewer.getByRole("button", { name: "Layers", exact: true }).click();
      await viewer.getByRole("switch", { name: /^Sectors/ }).click(); // V6 HUD: the console's Layers section (Shell.tsx)
      await viewer.waitForTimeout(5000);
    }
    if (shot.followHeli) {
      await viewer.getByText("Helicopter 1", { exact: true }).first().click();
      await viewer.waitForTimeout(9000);
    }
    let clip;
    if (shot.map) {
      // The largest canvas is the 3D map (the charts are small canvases). Hide everything else, then cut it out.
      const boxes = await viewer.$$eval("canvas", (all) => all.map((c) => {
        const r = c.getBoundingClientRect();
        return { x: r.x, y: r.y, width: r.width, height: r.height };
      }));
      clip = boxes.sort((a, b) => b.width * b.height - a.width * a.height)[0];
      await viewer.addStyleTag({ content: "body *{visibility:hidden!important} canvas{visibility:visible!important}" });
      await viewer.waitForTimeout(600);
    }
    await viewer.screenshot({ path: `${outDir}/${shot.name}.jpg`, type: "jpeg", quality: 78, timeout: 170000, ...(clip ? { clip } : {}) });
    await viewer.close();
  }
}

// The page, desktop and phone, in both themes (the page reads the theme from browser storage, dark when empty).
for (const [w, h] of [[1280, 900], [375, 812]]) {
  for (const theme of ["light", "dark"]) {
    const context = await browser.newContext({ viewport: { width: w, height: h } });
    await context.addInitScript((t) => window.localStorage.setItem("viewer-theme", t), theme);
    const page = await context.newPage();
    watch(page);
    await page.goto(base);
    await page.locator("#simulator").waitFor(); // content arrives from the API after the first paint
    await page.waitForTimeout(1500); // images above it settle their height
    if (w === 1280) {
      // The first screen looks the same in both themes (it is the map), so day mode shows the first section instead.
      if (theme === "light") await page.evaluate(() => window.scrollTo({ top: document.getElementById("problem").offsetTop, behavior: "instant" }));
      await page.waitForTimeout(3000); // the hero clip and the count-up get going
      await page.screenshot({ path: `${outDir}/site-hero-${theme}.jpg`, type: "jpeg", quality: 80 });
    }
    await page.evaluate(() => window.scrollTo(0, document.getElementById("simulator").offsetTop + 120));
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${outDir}/page-${w}-${theme}.jpg`, type: "jpeg", quality: 80 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (overflow) problems.push(`page ${w} px ${theme}: horizontal scroll`);
    await context.close();
  }
}
console.log(problems.length ? `PROBLEMS:\n  ${problems.join("\n  ")}` : "no page errors, no CSP violations, no horizontal scroll");
await browser.close();
