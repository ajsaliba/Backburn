// Integration test: the viewer builds, loads an episode and plays it in a headless browser.
// Run by the `viewer` job of .github/workflows/integration.yml. Since contract v2 (2026-10-22) the web viewer is
// frozen at v1, so CI plays a COMMITTED v1 episode (RUN_ID); the current simulator's v2 episodes are checked by
// scripts/check_episode.py instead. RUN_ID picks the episode; without it the last entry of runs/index.json is used.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

type RunEntry = { id: string; map: string; sim_version: number };
const index: RunEntry[] = JSON.parse(readFileSync(join("public", "data", "runs", "index.json"), "utf8"));
const runId = process.env.RUN_ID || index[index.length - 1].id;

test(`episode ${runId} loads and plays without errors`, async ({ page }) => {
  expect(index.map((r) => r.id)).toContain(runId);

  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  page.on("crash", () => problems.push("renderer crashed"));

  // quality=low keeps software rendering fast; perf=1 turns on window.__perf (components/PerfProbe.tsx).
  await page.goto(`/?run=${encodeURIComponent(runId)}&quality=low&perf=1`);

  // The scene has drawn at least one frame.
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 120_000 }).toBeGreaterThan(0);

  // No loader error: a contract mismatch or a broken episode/map file shows one of these messages (App.tsx).
  await expect(page.getByText(/uses contract v|Could not load|is not 128/)).toHaveCount(0);

  // Playback advances: the T+h:mm clock changes.
  const clock = page.locator("text=/T\\+\\d+:\\d\\d/").first();
  await expect(clock).toBeVisible();
  const before = await clock.textContent();
  await expect.poll(() => clock.textContent(), { timeout: 60_000 }).not.toBe(before);

  expect(problems).toEqual([]);
});
