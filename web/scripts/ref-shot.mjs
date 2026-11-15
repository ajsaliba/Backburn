// A picture of a public web page, used as a look reference next to our own screenshot (viewer batch V2c).
//
//   node scripts/ref-shot.mjs <out.jpg> <url> [wait ms]
//
// The picture is for comparing by eye only: it is somebody else's work, so it is never committed (keep it outside
// the repository) and the report links the page instead.

import { chromium } from "@playwright/test";

const [out, url, wait = "15000"] = process.argv.slice(2);
if (!out || !url) throw new Error("usage: node scripts/ref-shot.mjs <out.jpg> <url> [wait ms]");
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60000 });
await page.waitForTimeout(Number(wait));
await page.screenshot({ path: out, type: "jpeg", quality: 82 });
console.log("saved", out, await page.title());
await browser.close();
