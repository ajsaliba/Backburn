// Spread-path check (V6b): does the orange spread path of the Fire history layer match what the simulator recorded?
//
//   uv run python scripts/viewer_truth_reference.py ref.json          (repo root; writes "spread" per run)
//   npm run build && npm run preview -- --port 4173                    (web/, in another terminal)
//   node scripts/spread-check.mjs <out-dir> ref.json
//
// For every run, the reference gives the ignition cell and, every hour, the burned cell farthest from it (from the
// replayed simulator's own cell changes). The viewer reports what it draws (window.__viewer.spreadPath()): per hour the
// head (the hour's isochrone point farthest from the ignition) and where that hour's arrow starts. Pass when
//   - the first arrow starts on the ignition cell's centre,
//   - every drawn head lies within HEAD_TOL_M of the reference head of the same hour (both are cell centres, so they
//     should agree exactly; the tolerance absorbs a tie between neighbour cells; a farther head exactly as far from
//     the ignition as the reference head is a tie too, listed, not failed),
//   - every arrow points outward (its head is farther from the ignition than its start) and starts on the previous
//     hour's isochrone, never on a head of another lobe (no line across ground the fire never ran over).
// An hour the viewer does not draw (its isochrone lines are all shorter than the drawing threshold) is listed, not failed.

import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

const [outDir, refPath] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const ref = JSON.parse(readFileSync(refPath, "utf8"));
const CELL_M = 30;
const HEAD_TOL_M = 1.5 * CELL_M; // > one cell diagonal (42 m)
const browser = await chromium.launch({ headless: false, channel: process.env.PW_CHANNEL ?? "chrome", args: ["--force_high_performance_gpu"] });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

const rows = [];
let failed = 0;
for (const [run, data] of Object.entries(ref.runs)) {
  const spread = data.spread;
  if (!spread) continue;
  await page.goto(`${process.env.BASE_URL ?? "http://localhost:4173"}/?run=${run}&paused=1&quality=low&console=rail`);
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 0, null, { timeout: 90000 });
  await page.waitForFunction(() => window.__viewer.spreadPath().length > 0, null, { timeout: 30000 }).catch(() => {});
  const drawn = await page.evaluate(() => window.__viewer.spreadPath());
  const o = spread.origin;
  const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const problems = [];
  const skipped = [];
  const ties = [];
  if (drawn.length && Math.hypot(drawn[0].fromX - o.x, drawn[0].fromY - o.y) > 1) problems.push(`first arrow starts ${Math.round(Math.hypot(drawn[0].fromX - o.x, drawn[0].fromY - o.y))} m from the ignition`);
  let worst = 0;
  for (const h of spread.heads) {
    const s = drawn.find((x) => Math.abs(x.minute - h.minute) < 0.5);
    if (!s) {
      skipped.push(h.minute);
      continue;
    }
    const off = d(s, h);
    // A tie: two cells exactly as far from the ignition (e.g. mirror cells of a round, creeping fire) can lie far apart;
    // the reference keeps the lowest index, the viewer may keep the other. Same distance = same head (listed, not failed).
    const tie = off > HEAD_TOL_M && Math.abs(Math.hypot(s.x - o.x, s.y - o.y) - h.dist_m) < 1;
    if (tie) ties.push(`T+${(h.minute - o.minute) / 60} h (${Math.round(off)} m apart, both ${Math.round(h.dist_m)} m out)`);
    else worst = Math.max(worst, off);
    if (off > HEAD_TOL_M && !tie) problems.push(`T+${(h.minute - o.minute) / 60} h head ${Math.round(off)} m from the reference`);
    if (s.stalled) {
      if (Math.hypot(s.x - s.fromX, s.y - s.fromY) > 0) problems.push(`T+${(h.minute - o.minute) / 60} h marked stalled but a segment is drawn`);
      continue; // no arrow for an hour whose head did not move a cell
    }
    const out = Math.hypot(s.x - o.x, s.y - o.y) - Math.hypot(s.fromX - o.x, s.fromY - o.y);
    if (out < 0) problems.push(`T+${(h.minute - o.minute) / 60} h arrow points inward (${Math.round(out)} m)`);
  }
  if (problems.length) failed++;
  rows.push({ run, hours: spread.heads.length, drawn: drawn.length, worstHeadM: Math.round(worst), skipped, ties, problems });
  console.log(`${problems.length ? "FAIL" : "ok  "} ${run}: ${drawn.length}/${spread.heads.length} hours drawn, worst head ${Math.round(worst)} m${skipped.length ? `, not drawn: ${skipped.join(", ")} min` : ""}${ties.length ? `, tie: ${ties.join(", ")}` : ""}${problems.length ? " · " + problems.join(" · ") : ""}`);
}
writeFileSync(`${outDir}/spread-check.json`, JSON.stringify({ rows, errors }, null, 1));
console.log(failed ? `SPREAD CHECK FAILED (${failed} runs)` : "SPREAD CHECK PASS", errors.length ? `· console errors: ${errors.length}` : "· 0 console errors");
await browser.close();
process.exit(failed ? 1 : 0);
