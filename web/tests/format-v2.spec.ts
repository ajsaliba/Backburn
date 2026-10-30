// Episode format v2 (docs/audit/simv2/phase4_design.md §4, VIEWER_V2_GUIDE): the viewer reads every v2 field.
//
// Python writes the full format from Phase 4g on; until then no committed file has `path`, `crew`, `decision` or
// `ending`. This test takes a committed demo episode, upgrades it to format v2 HERE (a bent `path` per unit, engine 1's
// crew on foot for 15 minutes, a decision every 5 minutes with reasons and ETAs, the 9 statuses, `header.map`, a
// recorded `ending`, `line_cut` events with cells only) and serves it in place of the original through the network
// layer. Nothing is written to public/data: the demo data stays exactly what Python recorded.

import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";

const RUN = "bank_28_r169c68k1_nearest_s13"; // engines and helicopters at work, ends in an escape
const CELL = 30;
const CREW_OUT = [30, 45]; // minutes engine 1's crew is on foot
const STATUSES = ["idle", "waiting", "traveling", "working", "refilling", "refueling", "retreating", "grounded", "caught"];

type Json = Record<string, any>; // the episode JSON, rewritten field by field

/** The committed episode, rewritten in format v2 (see header). */
function upgrade(): Buffer {
  const raw: Json = JSON.parse(gunzipSync(readFileSync(`public/data/runs/${RUN}.json.gz`)).toString("utf-8"));
  const map: Json = JSON.parse(readFileSync(`public/data/maps/${raw.header.map_id}.json`, "utf-8"));
  const n = map.size[0];
  const scenario = raw.header.config.scenario;
  raw.format_version = 2;
  raw.header.map = { map_id: raw.header.map_id, tile_id: scenario.tile_id, window_cells: n, cell_m: CELL, window_origin_rc: scenario.window_origin };
  raw.header.statuses = STATUSES;
  raw.header.sim_version = "2.0.0-test";
  let prevOrders: [number, string][] | null = null;
  raw.frames.forEach((f: Json, i: number) => {
    const prev = raw.frames[Math.max(0, i - 1)];
    f.units.forEach((u: Json, ui: number) => {
      const p = prev.units[ui];
      // The recorded path (D110), or a bent one for a file without: via a point 25 m off the straight line.
      u.path ??= i === 0 ? [[u.x, u.y]] : [[(p.x + u.x) / 2, (p.y + u.y) / 2 + 25], [u.x, u.y]];
      u.water_L = u.water;
      delete u.water;
      u.reason = u.status === "working" ? "intercept" : u.status;
      u.fuel = u.type === "heli" ? 150 - f.t / 3 : null;
      if (u.id === "engine_1") {
        const out = f.t >= CREW_OUT[0] && f.t < CREW_OUT[1];
        u.crew = out ? { x: u.x + 60, y: u.y + 40, on_foot: true, path: [[u.x + 50, u.y + 30], [u.x + 60, u.y + 40]] } : null;
        if (out) u.status = "working";
      }
    });
    f.events = f.events.map((e: Json) =>
      e.type === "firebreak" ? { type: "line_cut", unit: e.unit, cells: [Math.floor(e.y / CELL) * n + Math.floor(e.x / CELL)] } : e,
    );
    if (f.t % 5 === 0) {
      const orders = f.units.map((u: Json) => u.order);
      f.decision = {
        k: f.t / 5,
        units: f.units.map((u: Json, ui: number) => ({
          id: u.id,
          order: u.order,
          new_order: !prevOrders || prevOrders[ui][0] !== u.order[0] || prevOrders[ui][1] !== u.order[1],
          masked: false,
          reason: "intercept",
          target: [u.x, u.y],
          eta_min: 3.5,
        })),
      };
      prevOrders = orders;
    }
  });
  const last = raw.frames[raw.frames.length - 1];
  raw.ending = { t: last.t, reason: "escaped", escape_cells: [n - 1], burned_ha: last.metrics.burned_ha, value_lost: last.metrics.value_lost, crews_caught: 0 };
  return gzipSync(Buffer.from(JSON.stringify(raw)));
}

async function openV2(page: Page, t: number) {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  const body = upgrade();
  await page.route(`**/data/runs/${RUN}.json.gz`, (route) => route.fulfill({ body, contentType: "application/octet-stream" }));
  await page.goto(`/?perf=1&run=${RUN}&t=${t}&paused=1`);
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 60_000 }).toBeGreaterThan(0);
  return problems;
}

test("a format v2 episode plays: decision log with reasons, 9 statuses, no errors", async ({ page }) => {
  const problems = await openV2(page, 35);
  await expect(page.getByText(/uses (contract|format) v|Could not load|is not square/)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Decision 7" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Why" })).toBeVisible(); // only for recorded decisions
  await expect(page.getByText(/min fuel/).first()).toBeVisible(); // helicopter fuel minutes in the roster
  await page.keyboard.press("Space");
  await page.waitForTimeout(3000);
  expect(problems).toEqual([]);
});

test("a format v2 episode shows its recorded ending", async ({ page }) => {
  const frames = JSON.parse(gunzipSync(readFileSync(`public/data/runs/${RUN}.json.gz`)).toString("utf-8")).frames;
  const problems = await openV2(page, frames[frames.length - 1].t); // the last minute (a later t starts at frame 0)
  await expect(page.getByRole("status").filter({ hasText: "Fire escaped" }).first()).toBeVisible();
  await expect(page.getByText(/no recorded ending/)).toHaveCount(0); // the ending came from the file
  expect(problems).toEqual([]);
});
