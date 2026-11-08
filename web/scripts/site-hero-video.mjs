// Records the website's hero clip (site/client/public/video/hero-fire.webm) from the real viewer: a recorded episode
// stepped frame by frame, so the clip is the same every time and doesn't depend on how fast the machine renders.
// Development aid (uses this folder's Playwright and the ffmpeg Playwright installs):
//   (in site/) npm run build && PORT=3001 npm start
//   node scripts/site-hero-video.mjs <out-dir> [base URL, default http://localhost:3001]
// Same episode, camera and viewport as hero-map.jpg (site-shots.mjs), so the clip ends on that picture.
// START_MIN, END_MIN below must match CLIP in site/client/src/useHeroClip.ts.

import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";

const [outDir, base = "http://localhost:3001"] = process.argv.slice(2);
const RUN = "chouf_01_r167c152k1_nearest_s13";
const START_MIN = 30;
const END_MIN = 345;
const MIN_PER_SHOT = 3; // simulated minutes between two video frames
const FPS = 15;
const FFMPEG = process.env.FFMPEG ?? path.join(process.env.LOCALAPPDATA ?? "", "ms-playwright/ffmpeg-1011/ffmpeg-win64.exe");

const framesDir = path.join(outDir, "frames");
mkdirSync(framesDir, { recursive: true });
const browser = await chromium.launch({ channel: "chromium", args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-webgl"] });
const page = await browser.newPage({ viewport: { width: 2000, height: 1155 }, deviceScaleFactor: 1 });
await page.goto(`${base}/simulator/?quality=high&paused=1&run=${RUN}&view=overview&t=${START_MIN}`);
await page.locator("canvas").first().waitFor();
await page.waitForTimeout(10000);
await page.getByRole("button", { name: "Layers", exact: true }).click();
await page.getByRole("switch", { name: /Sector grid/ }).click();
await page.waitForTimeout(5000);

/** The viewer's clock in minutes since ignition ("T+3:20" somewhere on the page). */
async function clock() {
  const text = await page.evaluate(() => document.body.textContent);
  const m = text.match(/T\+(\d+):(\d\d)/);
  return Number(m[1]) * 60 + Number(m[2]);
}

// How many simulated minutes one press of "." (next frame) moves the episode.
const first = await clock();
await page.keyboard.press(".");
await page.waitForTimeout(400);
const minPerStep = (await clock()) - first;
await page.keyboard.press(",");
await page.waitForTimeout(400);
const pressesPerShot = Math.max(1, Math.round(MIN_PER_SHOT / minPerStep));
console.log(`one step = ${minPerStep} min, ${pressesPerShot} steps per video frame, clock starts at ${first} min`);

// Only the 3D map: the largest canvas (the charts are small canvases).
const boxes = await page.$$eval("canvas", (all) => all.map((c) => {
  const r = c.getBoundingClientRect();
  return { x: r.x, y: r.y, width: r.width, height: r.height };
}));
const clip = boxes.sort((a, b) => b.width * b.height - a.width * a.height)[0];
await page.addStyleTag({ content: "body *{visibility:hidden!important} canvas{visibility:visible!important}" });

const files = [];
for (let minute = first; minute <= END_MIN; minute += pressesPerShot * minPerStep) {
  const file = path.join(framesDir, `f${String(files.length).padStart(4, "0")}.jpg`);
  await page.screenshot({ path: file, type: "jpeg", quality: 92, clip, timeout: 120000 });
  files.push(file);
  for (let i = 0; i < pressesPerShot; i++) await page.keyboard.press(".");
  await page.waitForTimeout(350); // the scene redraws the new fire state
}
console.log(`${files.length} frames, last at ${await clock()} min`);
await browser.close();

// Playwright's ffmpeg only reads JPEGs from a pipe and only writes VP8, which every desktop browser plays.
const output = path.join(outDir, "hero-fire.webm");
const ffmpeg = spawn(FFMPEG, ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", String(FPS), "-i", "pipe:0", "-an", "-c:v", "vp8", "-b:v", "3M", "-crf", "10", "-qmin", "4", "-qmax", "40", "-deadline", "good", "-cpu-used", "1", "-auto-alt-ref", "0", output], { stdio: ["pipe", "inherit", "inherit"] });
for (const file of files) if (!ffmpeg.stdin.write(readFileSync(file))) await new Promise((r) => ffmpeg.stdin.once("drain", r));
ffmpeg.stdin.end();
await new Promise((resolve, reject) => ffmpeg.on("close", (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exit ${code}`)))));
console.log(`wrote ${output}`);
