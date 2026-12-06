// Screenshots of Brain mode (D241): the panel's four views and the "why" pictures, for docs and checks.
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/brain-shots.mjs <out-dir> <run id> [minute] [unit]
//   e.g. node scripts/brain-shots.mjs ../shots chouf_01_r167c152k0_ppo_s13 60 "Heli 1"
//
// Writes brain-decision.jpg (whole window), brain-why.jpg, brain-network.jpg, brain-critic.jpg, brain-training.jpg
// (the panel only, scrolled). SHOT_SIZE=1600x900 (default), SHOT_THEME=light for the light theme.

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, run, minute = "60", unit = ""] = process.argv.slice(2);
if (!outDir || !run) throw new Error("usage: node scripts/brain-shots.mjs <out-dir> <run id> [minute] [unit]");
mkdirSync(outDir, { recursive: true });
const [W, H] = (process.env.SHOT_SIZE ?? "1600x900").split("x").map(Number);
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1.5 });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const theme = process.env.SHOT_THEME ? `&theme=${process.env.SHOT_THEME}` : "";
await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?run=${run}&t=${minute}&paused=1&brain=1&view=fire&quality=high${theme}`);
const panel = page.locator('aside[aria-label^="Brain mode"]');
await panel.waitFor({ timeout: 90_000 });
await page.waitForTimeout(6000); // terrain and trees stream in
if (unit) await panel.getByRole("button", { name: new RegExp(unit) }).first().click();
await page.waitForTimeout(500);
await page.screenshot({ path: `${outDir}/brain-decision.jpg`, quality: 85 });
const scroller = panel.locator(".overflow-y-auto");
const shoot = async (name) => {
  await page.waitForTimeout(600);
  await panel.screenshot({ path: `${outDir}/brain-${name}.jpg`, quality: 88 });
};
await panel.getByRole("heading", { name: /^Why / }).evaluate((h) => h.scrollIntoView({ block: "start" }));
await shoot("why");
for (const tab of ["Network", "Critic", "Training"]) {
  await panel.getByRole("tab", { name: tab }).click();
  await scroller.evaluate((el) => el.scrollTo(0, 0));
  await shoot(tab.toLowerCase());
}
await browser.close();
console.log(errors.length ? `page errors:\n${errors.join("\n")}` : "brain shots saved, no page errors");
