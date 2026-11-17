// Truth check (VIEWER_PLAN V1): does the viewer draw exactly what the simulator did?
//
//   uv run python scripts/viewer_truth_reference.py <ref.json>      (repo root: plays the demo episodes again in memory)
//   npm run build && npm run preview -- --port 4173                 (in another terminal, in web/)
//   node scripts/truth-check.mjs <out-dir> <ref.json>
//
// The reference holds, for 20 random frames of every recorded episode (web/public/data/runs/index.json), what the simulator recorded in a fresh run: the
// class of every cell and every unit's position. The viewer shows the committed episode FILES of the same runs. This
// script asks the running viewer what it drew and compares, frame by frame:
//   1. truth view, cells  — the pixel at the centre of every cell of the truth view (?truthraw=1) is read back from
//      the canvas and decoded to a state by its colour. Pass: 100 % of cells equal the reference.
//   2. truth view, units  — where each unit's dot was drawn (window.__truth), converted back to metres, against the
//      recorded x, y; and the pixel there must be a dot colour. Pass: every unit within 1 cell.
//   3. 3D and 2D scene, cells — the class the terrain draws for each cell (window.__viewer.cells(): the overlay buffer
//      it uploads to the GPU + the fire times its shader uses). Pass: 100 % equal the reference.
//   4. 3D and 2D scene, units — each unit's scene object position (window.__viewer.units()) against the recorded
//      x, y. Pass: every unit within 1 cell.
// A pass therefore says two things: the committed file equals a fresh simulator run, and the viewer draws it as it
// is. Exit code 1 if anything fails.

import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

const [outDir = "truth-check", refPath] = process.argv.slice(2);
if (!refPath) throw new Error("usage: node scripts/truth-check.mjs <out-dir> <ref.json>  (ref: scripts/viewer_truth_reference.py)");
const REF = JSON.parse(readFileSync(refPath, "utf8"));
const RUNS = Object.keys(REF.runs);
const BASE = process.env.BASE_URL ?? "http://localhost:4173";
const PUT_OUT = 6;
mkdirSync(outDir, { recursive: true });

// TRUTH_CI=1 (GitHub Actions, .github/workflows/integration.yml job viewer-truth): Playwright's own headless Chromium
// with software WebGL. The check reads cell classes and unit positions from the probe and the truth canvas, not GPU
// colours, so software rendering gives the same answer (only slower). Otherwise: the installed Chrome on the GPU.
const CI_MODE = process.env.TRUTH_CI === "1";
// CI only (D203): software WebGL draws the full V6 scene at ~0.1–0.2 frames/s (measured on a GitHub runner and on the
// RTX 4050 laptop with SwiftShader, 2026-11-17), and every seek waits for drawn frames. The decorative layers are
// switched off with the viewer's own measuring flags (lib/perf.ts). They are read only by Scene.tsx / Environment.tsx:
// the terrain's cell buffer, the units and the truth canvas this check reads are drawn exactly as without them.
const CI_OFF = CI_MODE ? "&world=0&trees=0&flames=0&bloom=0&shadows=0&history=0&labels=0" : "";
const browser = await chromium.launch(
  CI_MODE
    ? { headless: true, args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] }
    : {
        headless: false,
        channel: process.env.PW_CHANNEL ?? "chrome",
        args: ["--force_high_performance_gpu", "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
      },
);

// V6 (D198): SWITCH_FROM=<run>,<run> opens another episode first (playing), then switches to the one checked inside the
// page, as the episode picker does, so the check covers "right after switching episodes".
const SWITCH_FROM = (process.env.SWITCH_FROM ?? "").split(",").filter(Boolean);
async function arrive(page, url, target) {
  const from = SWITCH_FROM.find((r) => r !== target);
  if (!from) return page.goto(url);
  await page.goto(url.replace(`run=${target}`, `run=${from}`).replace("paused=1", "t=26"));
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 0, null, { timeout: 90000 });
  await page.waitForTimeout(2500); // the first episode plays: its fire, units and textures are on the GPU
  await page.evaluate((id) => window.__switchRun(id), target);
  await page.waitForFunction((id) => window.__viewerRun === id, target, { timeout: 90000 });
}
const errors = [];
async function open(query) {
  const page = await browser.newPage({ viewport: { width: 1707, height: 1067 }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  const target = /(?:^|&)run=([^&]+)/.exec(query)?.[1];
  await arrive(page, `${BASE}/?paused=1&charts=0&quality=low${CI_OFF}&${query}`, target);
  await page.waitForFunction(() => window.__viewer && window.__viewer.frame() >= 0, null, { timeout: CI_MODE ? 300000 : 90000 });
  return page;
}
/** Move the viewer to frame `f` and wait until it has drawn it (two more animation frames for the scene objects). */
async function seek(page, f, truth) {
  await page.evaluate((frame) => window.__viewer.seek(frame), f);
  await page.waitForFunction(([frame, t]) => window.__viewer.frame() === frame && (!t || window.__truth?.frame === frame), [f, truth], { timeout: CI_MODE ? 120000 : 30000 });
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done)))));
}

const rows = [];
const worst = [];
let failed = false;
for (const id of RUNS) {
  const ref = REF.runs[id];
  const file = { cell: ref.cell_m, frames: ref.frames };
  const frames = Object.keys(ref.frames).map(Number).sort((x, y) => x - y);
  const want = new Map(frames.map((f) => [f, ref.frames[f].classes]));
  const row = { run: id, frames: frames.length, cells: 0, truthCellsWrong: 0, sceneCellsWrong: { "3d": 0, "2d": 0 }, units: 0, truthUnitsFar: 0, truthUnitsOff: 0, truthDotMissing: 0, sceneUnitsFar: { "3d": 0, "2d": 0 }, maxTruthM: 0, maxSceneM: { "3d": 0, "2d": 0 }, putOutCells: 0, dronesHidden: 0 };

  // ---- 1. truth view, cells: read the pixels
  let page = await open(`run=${id}&truthraw=1`);
  for (const f of frames) {
    await seek(page, f, true);
    const drawn = await page.evaluate(() => {
      const p = window.__truth;
      const cv = document.getElementById("truth-view");
      const img = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data;
      const lookup = new Map(p.classes.map((c, i) => [p.rgb[c].join(","), i]));
      const out = [];
      for (let r = 0; r < p.n; r++) {
        for (let c = 0; c < p.n; c++) {
          const x = Math.floor(p.x0 + (c + 0.5) * p.cellPx);
          const y = Math.floor(p.y0 + (r + 0.5) * p.cellPx);
          const k = 4 * (y * cv.width + x);
          out.push(lookup.get(`${img[k]},${img[k + 1]},${img[k + 2]}`) ?? -1);
        }
      }
      return out;
    });
    const expected = want.get(f);
    row.cells += expected.length;
    row.putOutCells += expected.filter((c) => c === PUT_OUT).length;
    row.truthCellsWrong += expected.filter((c, i) => c !== drawn[i]).length;
  }
  await page.close();

  // ---- 2. truth view, units: where the dots were drawn
  page = await open(`run=${id}&map=truth`);
  for (const f of frames) {
    await seek(page, f, true);
    const dots = await page.evaluate(() => {
      const p = window.__truth;
      const cv = document.getElementById("truth-view");
      const ctx = cv.getContext("2d");
      return { ...p, units: p.units.map((u) => ({ ...u, pixel: [...ctx.getImageData(Math.round(u.px), Math.round(u.py), 1, 1).data].slice(0, 3) })) };
    });
    for (const unit of file.frames[f].units) {
      const dot = dots.units.find((u) => u.id === unit.id);
      // Drones are recorded but switched off in these episodes (header drones_enabled = false): the viewer hides
      // them in every view (lib/data.ts). Counted apart, not as an error.
      if (!dot && unit.id.startsWith("drone") && !dots.units.some((u) => u.id.startsWith("drone"))) {
        row.dronesHidden++;
        continue;
      }
      row.units++;
      if (!dot) {
        row.truthUnitsFar++;
        continue;
      }
      if (!dot.inside) {
        row.truthUnitsOff++; // outside the picture: drawn as a ring on its edge, said in words on the screen
        continue;
      }
      const x = ((dot.px - dots.x0) / dots.cellPx) * file.cell;
      const y = ((dot.py - dots.y0) / dots.cellPx) * file.cell;
      const d = Math.hypot(x - unit.x, y - unit.y);
      row.maxTruthM = Math.max(row.maxTruthM, d);
      if (d > file.cell) row.truthUnitsFar++;
      // A dot (some unit's colour, or the white crew dot on top of it) must really be there: not a cell colour.
      const isCell = Object.values(dots.rgb).some((rgb) => rgb.join(",") === dot.pixel.join(","));
      if (isCell) row.truthDotMissing++;
    }
  }
  await page.close();

  // ---- 3 and 4. the 3D and 2D scene
  for (const mode of ["3d", "2d"]) {
    page = await open(`run=${id}${mode === "2d" ? "&map=2d" : ""}`);
    for (const f of frames) {
      await seek(page, f, false);
      const scene = await page.evaluate(() => ({ cells: window.__viewer.cells(), units: window.__viewer.units() }));
      const expected = want.get(f);
      // The terrain draws no state on plain ground (−1): that must be an UNBURNED or NONFUEL cell in the file.
      row.sceneCellsWrong[mode] += expected.filter((c, i) => (scene.cells[i] === -1 ? c !== 0 && c !== 5 : scene.cells[i] !== c)).length;
      for (const unit of file.frames[f].units) {
        const drawn = scene.units.find((u) => u.id === unit.id);
        if (!drawn && unit.id.startsWith("drone") && !scene.units.some((u) => u.id.startsWith("drone"))) continue; // hidden, see above
        const d = drawn ? Math.hypot(drawn.x - unit.x, drawn.y - unit.y) : Infinity;
        row.maxSceneM[mode] = Math.max(row.maxSceneM[mode], d);
        if (d > file.cell) {
          row.sceneUnitsFar[mode]++;
          worst.push({ run: id, mode, frame: f, unit: unit.id, metres: Math.round(d), status: unit.status, reason: unit.reason });
        }
      }
    }
    await page.close();
  }
  rows.push(row);
  failed ||= row.truthCellsWrong > 0 || row.truthUnitsFar > 0 || row.truthDotMissing > 0 || row.sceneCellsWrong["3d"] > 0 || row.sceneCellsWrong["2d"] > 0 || row.sceneUnitsFar["3d"] > 0 || row.sceneUnitsFar["2d"] > 0;
  console.log(JSON.stringify(row));
}
await browser.close();

const pct = (wrong, all) => `${(100 * (1 - wrong / all)).toFixed(all && wrong ? 3 : 0)} %`;
const md = [
  "| Episode | Frames | Cells checked | Truth view cells equal | 3D cells equal | 2D cells equal | Unit records | Truth dots within 1 cell | 3D units within 1 cell | 2D units within 1 cell | Largest distance (truth / 3D / 2D) |",
  "|---|---|---|---|---|---|---|---|---|---|---|",
  ...rows.map((r) => {
    const onPicture = r.units - r.truthUnitsOff;
    return `| \`${r.run}\` | ${r.frames} | ${r.cells.toLocaleString("en-US")} | ${pct(r.truthCellsWrong, r.cells)} | ${pct(r.sceneCellsWrong["3d"], r.cells)} | ${pct(r.sceneCellsWrong["2d"], r.cells)} | ${r.units} | ${onPicture - r.truthUnitsFar} / ${onPicture} (${r.truthUnitsOff} off the picture) | ${r.units - r.sceneUnitsFar["3d"]} / ${r.units} | ${r.units - r.sceneUnitsFar["2d"]} / ${r.units} | ${r.maxTruthM.toFixed(1)} / ${r.maxSceneM["3d"].toFixed(1)} / ${r.maxSceneM["2d"].toFixed(1)} m |`;
  }),
].join("\n");
writeFileSync(`${outDir}/truth-check.json`, JSON.stringify({ date: new Date().toISOString(), pick_seed: REF.pick_seed, runs: rows, worst: worst.slice(0, 200), consoleErrors: errors }, null, 1));
writeFileSync(`${outDir}/truth-check.md`, `${md}\n\nConsole errors: ${errors.length}\nResult: ${failed ? "FAIL" : "PASS"}\n`);
console.log(md);
console.log(`drone records hidden (drones off in these episodes): ${rows.reduce((a, r) => a + r.dronesHidden, 0)}`);
console.log(`console errors: ${errors.length}`, errors.slice(0, 5).join(" | "));
console.log(failed ? "FAIL" : "PASS");
process.exit(failed ? 1 : 0);
