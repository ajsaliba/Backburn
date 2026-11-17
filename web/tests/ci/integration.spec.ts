// Integration test: the viewer builds, loads an episode and plays it in a headless browser.
// Run by the `viewer` job of .github/workflows/integration.yml. CI plays a COMMITTED demo episode (RUN_ID, recorded by
// scripts/make_sample_episode.py: contract v2, window 192, real roads and places); the episode the current simulator
// records in CI is checked by scripts/check_episode.py. RUN_ID picks the episode; without it the last entry of
// runs/index.json is used.
//
// Two loads (D203, 2026-11-17). CI has only software WebGL (SwiftShader): the full V6 scene draws its first frames,
// then falls to ~0.1–0.2 frames/s (measured on a GitHub runner and on the laptop with SwiftShader), and the replay
// clock moves only on drawn frames.
//   1. Full scene, every layer: it loads, draws, shows no loader error, and raises no page or console error.
//   2. Same episode with the decorative layers off (the viewer's own measuring flags, lib/perf.ts): playback advances.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

type RunEntry = { id: string; map: string; sim_version: number };
const index: RunEntry[] = JSON.parse(readFileSync(join("public", "data", "runs", "index.json"), "utf8"));
const runId = process.env.RUN_ID || index[index.length - 1].id;
const LIGHT = "world=0&trees=0&flames=0&bloom=0&shadows=0&history=0&labels=0"; // decorative layers off (lib/perf.ts)

function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  page.on("crash", () => problems.push("renderer crashed"));
  return problems;
}

/** Open the episode and wait until the scene has drawn at least one frame (perf=1 turns on window.__perf). */
async function open(page: Page, extra = "") {
  await page.goto(`/?run=${encodeURIComponent(runId)}&quality=low&perf=1${extra ? `&${extra}` : ""}`);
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

  // 2. Playback advances: the T+h:mm clock changes.
  await open(page, LIGHT);
  const clock = page.locator("text=/T\\+\\d+:\\d\\d/").first();
  await expect(clock).toBeVisible();
  const before = await clock.textContent();
  await expect.poll(() => clock.textContent(), { timeout: 90_000 }).not.toBe(before);

  expect(problems).toEqual([]);
});
