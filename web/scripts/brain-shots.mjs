// Screenshots of Brain mode (D241): the panel's four views and the "why" pictures, for docs and checks.
//
//   npm run build && npm run preview -- --port 4173        (in another terminal)
//   node scripts/brain-shots.mjs <out-dir> <run id> [minute] [unit]
//   e.g. node scripts/brain-shots.mjs ../shots chouf_01_r167c152k0_ppo_s13 60 "Heli 1"
// [unit] is plain text matched inside the unit button's name (any case), never a regular expression (D263).
//
// Writes brain-decision.jpg (whole window), brain-why.jpg, brain-network.jpg, brain-critic.jpg, brain-training.jpg
// (the panel only, scrolled). SHOT_SIZE=1600x900 (default), SHOT_THEME=light for the light theme.
// Then the big view on its own tab (D242), at BIG_SIZE=1920x1080: brain-bigview.jpg (the Decision view),
// brain-explain.jpg (one box's ⓘ explanation open) and brain-guide.jpg (the guided tour on its "why" step).

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [outDir, run, minute = "60", unit = ""] = process.argv.slice(2);
if (!outDir || !run) throw new Error("usage: node scripts/brain-shots.mjs <out-dir> <run id> [minute] [unit]");
mkdirSync(outDir, { recursive: true });
const [W, H] = (process.env.SHOT_SIZE ?? "1600x900").split("x").map(Number);
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1.5 });
await page.addInitScript(() => localStorage.setItem("wf-brain-tour-done", "1")); // no first-visit guide over the shots
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const theme = process.env.SHOT_THEME ? `&theme=${process.env.SHOT_THEME}` : "";
await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?run=${run}&t=${minute}&paused=1&brain=1&view=fire&quality=high${theme}`);
const panel = page.locator('aside[aria-label^="Side Brain"]');
await panel.waitFor({ timeout: 90_000 });
await page.waitForTimeout(6000); // terrain and trees stream in
if (unit) await panel.getByRole("button", { name: unit }).first().click();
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

// The big view (?brain=page): its own tab, no 3D scene. It starts on decision 1; step to the asked minute.
const [BW, BH] = (process.env.BIG_SIZE ?? "1920x1080").split("x").map(Number);
await page.setViewportSize({ width: BW, height: BH });
await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?run=${run}&brain=page${theme}`);
const big = page.locator('aside[aria-label^="Big view Brain"]');
await big.getByRole("heading", { name: /^Why / }).waitFor({ timeout: 90_000 });
for (let i = 0; i < Math.round(Number(minute) / 5); i++) await page.keyboard.press(">");
if (unit) await big.getByRole("button", { name: unit }).first().click();
await page.waitForTimeout(800);
await page.screenshot({ path: `${outDir}/brain-bigview.jpg`, quality: 85 });
await big.getByRole("button", { name: /^What is Where it looked/ }).click();
await page.waitForTimeout(600);
await page.screenshot({ path: `${outDir}/brain-explain.jpg`, quality: 85 });
await big.getByRole("button", { name: /^Hide the explanation of Where it looked/ }).click();
await big.getByRole("button", { name: "Guide", exact: true }).click();
for (let i = 0; i < 3; i++) await big.getByRole("button", { name: /^(Show me|Next)$/ }).click();
await page.waitForTimeout(900);
await page.screenshot({ path: `${outDir}/brain-guide.jpg`, quality: 85 });
await browser.close();
console.log(errors.length ? `page errors:\n${errors.join("\n")}` : "brain shots saved, no page errors");
