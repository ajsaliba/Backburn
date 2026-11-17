// Integration test: the viewer builds, loads an episode and plays it in a headless browser.
// Run by the `viewer` job of .github/workflows/integration.yml. CI plays a COMMITTED demo episode (RUN_ID, recorded by
// scripts/make_sample_episode.py: contract v2, window 192, real roads and places); the episode the current simulator
// records in CI is checked by scripts/check_episode.py. RUN_ID picks the episode; without it the last entry of
// runs/index.json is used.
//
// One load, two checks (D203, D204; 2026-11-17). CI has only software WebGL (SwiftShader): the full V6 scene draws its
// first frames, then falls to ~0.1–0.2 frames/s (measured on a GitHub runner and on the laptop with SwiftShader).
//   1. Full scene, every layer: it loads, draws, shows no loader error, and raises no page or console error.
//   2. The replay moves: the frame-step keys (`.` one sim-minute forward, `,` one back; App.tsx) change the T+h:mm
//      clock. They set the playhead and the HUD through React state, so they do not wait for drawn frames. Waiting for
//      playback itself does: the playhead moves only on drawn frames, and under SwiftShader even the light scene
//      (decorative layers off) left the clock unchanged for 90 s on a runner (D204).

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

type RunEntry = { id: string; map: string; sim_version: number };
const index: RunEntry[] = JSON.parse(readFileSync(join("public", "data", "runs", "index.json"), "utf8"));
const runId = process.env.RUN_ID || index[index.length - 1].id;

function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  page.on("crash", () => problems.push("renderer crashed"));
  return problems;
}

/** Sim-minutes shown by the HUD clock ("T+1:05 · ▶ 5× · …" → 65). */
function minutes(text: string | null): number {
  const m = /T\+(\d+):(\d\d)/.exec(text ?? "");
  if (!m) throw new Error(`no T+h:mm clock in "${text}"`);
  return Number(m[1]) * 60 + Number(m[2]);
}

/** Open the episode and wait until the scene has drawn at least one frame (perf=1 turns on window.__perf). */
async function open(page: Page) {
  await page.goto(`/?run=${encodeURIComponent(runId)}&quality=low&perf=1`);
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 120_000 }).toBeGreaterThan(0);
}

test(`episode ${runId} loads and plays without errors`, async ({ page }) => {
  expect(index.map((r) => r.id)).toContain(runId);

  // 1. The full scene loads and draws without errors.
  const problems = watch(page);
  await open(page);
  // No loader error: a contract mismatch or a broken episode/map file shows one of these messages (App.tsx).
  await expect(page.getByText(/uses contract v|Could not load|is not square/)).toHaveCount(0);
  await page.waitForTimeout(5_000); // a few more frames with every layer, so late errors show up
  expect(problems).toEqual([]);

  // 2. The replay moves: one step forward (also pauses playback), then one step back.
  const clock = page.locator("text=/T\\+\\d+:\\d\\d/").first();
  await expect(clock).toBeVisible();
  const before = minutes(await clock.textContent());
  await page.keyboard.press(".");
  await expect.poll(async () => minutes(await clock.textContent()), { timeout: 60_000 }).toBeGreaterThan(before);
  const stepped = minutes(await clock.textContent());
  await page.keyboard.press(",");
  await expect.poll(async () => minutes(await clock.textContent()), { timeout: 60_000 }).toBe(stepped - 1);

  expect(problems).toEqual([]);
});
