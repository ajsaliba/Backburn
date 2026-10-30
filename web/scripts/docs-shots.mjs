// Screenshots for the documentation (README, docs/how-viewer-works.md). Same as quick-shot.mjs, but the
// ?perf=1 overlay is hidden before each capture so the pictures show the viewer as a user sees it.
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/docs-shots.mjs                            → ../docs/figures/screens/*.jpg
//
// Uses the installed Google Chrome (PW_CHANNEL=chrome by default) on the high-performance GPU.

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const OUT = "../docs/figures/screens";
const SHOTS = {
  "viewer-overview": "run=bank_28_r169c68k1_nearest_s13&t=150&view=overview",
  "viewer-fire": "run=bank_28_r169c68k1_nearest_s13&t=150&view=fire",
  "viewer-helibase": "run=bank_28_r169c68k1_nearest_s13&t=40&view=helibase",
  "viewer-follow-heli": "run=bank_28_r169c68k1_nearest_s13&t=60&follow=heli_1",
  "viewer-top": "run=chouf_01_r167c152k1_nearest_s13&t=200&view=top",
  "viewer-do-nothing": "run=bank_28_r169c68k1_do_nothing_s13&t=170&view=overview",
};

mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({
  headless: false,
  channel: process.env.PW_CHANNEL ?? "chrome",
  args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion",
         "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
});
const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1.5 });
for (const [name, query] of Object.entries(SHOTS)) {
  await page.goto(`http://localhost:4173/?perf=1&paused=1&quality=high&${query}`);
  await page.waitForFunction(() => (window.__perf?.fps ?? 0) > 0, null, { timeout: 60000 });
  await page.waitForTimeout(7000); // let the outer world stream in
  await page.addStyleTag({ content: "#perf-overlay { display: none !important; }" });
  await page.screenshot({ path: `${OUT}/${name}.jpg`, type: "jpeg", quality: 80 });
  console.log("saved", name);
}
await browser.close();
