// Episode format v2 (docs/audit/simv2/phase4_design.md §4, D122): the viewer plays what Python recorded.
//
// Since Phase 4g Python writes the full format v2 itself (per-minute unit `path`, the crew's walk `crew`, `reason`,
// `decision` on decision minutes, `ending`), so these tests open the committed demo episodes exactly as
// `scripts/make_sample_episode.py` wrote them: the decision log with the scripts' reasons and the recorded ending.

import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

const RUN = "bank_28_r169c68k0_nearest_s13"; // engines and helicopters at work
const ENDING_TITLE: Record<string, string> = { fire_out: "Fire out", escaped: "Fire escaped", time_limit: "Time limit" };

type Json = Record<string, any>; // the episode JSON

const episode = (run: string): Json => JSON.parse(gunzipSync(readFileSync(`public/data/runs/${run}.json.gz`)).toString("utf-8"));

async function open(page: Page, run: string, t: number) {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  await page.goto(`/?perf=1&run=${run}&t=${t}&paused=1`);
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 60_000 }).toBeGreaterThan(0);
  return problems;
}

test("the demo episodes are format v2, written by Python", () => {
  const raw = episode(RUN);
  expect(raw.format_version).toBe(2);
  expect(raw.ending?.reason).toBeTruthy();
  expect(raw.frames[1].units.every((u: Json) => Array.isArray(u.path) && u.path.length > 0)).toBe(true);
  expect(raw.header.config.scenario.ignitions).toHaveLength(1); // one fire per map (D121)
});

test("a format v2 episode plays: decision log with reasons, fuel minutes, no errors", async ({ page }) => {
  const problems = await open(page, RUN, 35);
  await expect(page.getByText(/uses (contract|format) v|Could not load|is not square/)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Decision 7" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Why" })).toBeVisible(); // only for recorded decisions
  await expect(page.getByText(/min fuel/).first()).toBeVisible(); // helicopter fuel minutes in the roster
  await page.keyboard.press("Space");
  await page.waitForTimeout(3000);
  expect(problems).toEqual([]);
});

test("a format v2 episode shows its recorded ending", async ({ page }) => {
  const raw = episode(RUN);
  const problems = await open(page, RUN, raw.frames[raw.frames.length - 1].t); // the last minute
  await expect(page.getByRole("status").filter({ hasText: ENDING_TITLE[raw.ending.reason] }).first()).toBeVisible();
  await expect(page.getByText(/no recorded ending/)).toHaveCount(0); // the ending came from the file
  expect(problems).toEqual([]);
});

