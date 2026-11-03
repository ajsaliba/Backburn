// Direction check, end to end (REALISM_BRIEF A1 (a)/(b), VIEWER_BRIEF V8).
//
// scripts/realism_audit.py direction records two synthetic episodes through the real env + recorder and has already
// measured them in the DATA (wind from W → fire leans 90°; slope rising NE → 45°). This test checks the last two
// links of the chain: the viewer reads the same frames and draws them with east on the right and north at the top.
//
// How: open each run with ?view=top (straight down, north up), screenshot at T+0 (no fire yet) and T+t (CASES), and find the
// pixels that got clearly darker (char, ash) or orange (flames). Their centroid, relative to the ignition at the
// window centre, must point the same way as the data says. Screenshots are kept in docs/audit/screens/.

import { expect, test, type Page } from "@playwright/test";

// `t`: the minute compared with T+0. The slope fire (no wind) grows slowly: at T+60 it is ~4 ha, a few dozen pixels on
// the 5.76 km top view (window 192), so it is read at T+120 (~18 ha), the end of its recording.
const CASES = [
  { run: "synthetic_wind_from_w_do_nothing_s0", expectedDeg: 90, label: "wind-from-west", t: 60 },
  { run: "synthetic_slope_ne_do_nothing_s0", expectedDeg: 45, label: "slope-up-to-ne", t: 120 },
];
const TOLERANCE_DEG = 30;

async function shot(page: Page, run: string, t: number): Promise<Buffer> {
  // charts=0: the dock's charts folded, so the 3D view keeps its full height (D132). flames=0: no flame billboards or smoke (random puffs drift over a small fire); shadows=0: no tree shadows moving with
  // the sun. What is left of the fire is the terrain's fire-time texture, drawn from the recorded cells only.
  await page.goto(`/?perf=1&run=${run}&t=${t}&paused=1&quality=high&view=top&labels=0&flames=0&shadows=0&history=0&charts=0`);
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 60_000 }).toBeGreaterThan(0);
  await page.waitForTimeout(2500);
  return page.locator("canvas").first().screenshot();
}

/** Bearing (0 = up/north, clockwise) of the centroid of pixels that turned dark or orange between two shots. */
async function changedBearing(page: Page, before: Buffer, after: Buffer): Promise<{ bearing: number; pixels: number }> {
  return page.evaluate(
    async ([a, b]) => {
      const load = async (b64: string) => {
        const img = new Image();
        img.src = `data:image/png;base64,${b64}`;
        await img.decode();
        const cv = document.createElement("canvas");
        cv.width = img.width;
        cv.height = img.height;
        const ctx = cv.getContext("2d")!;
        ctx.drawImage(img, 0, 0);
        return ctx.getImageData(0, 0, img.width, img.height);
      };
      const [p, q] = [await load(a), await load(b)];
      const { width: w, height: h } = p;
      let sx = 0;
      let sy = 0;
      let n = 0;
      // Only a disc around the ignition (= the canvas centre with ?view=top): the HUD panels drawn over the canvas
      // change too (clock, KPIs, the orange chart line) and would outweigh a small fire.
      const radius = 0.4 * Math.min(w, h);
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          if (Math.hypot(x - w / 2, y - h / 2) > radius) continue;
          const i = 4 * (y * w + x);
          const l0 = 0.3 * p.data[i] + 0.59 * p.data[i + 1] + 0.11 * p.data[i + 2];
          const l1 = 0.3 * q.data[i] + 0.59 * q.data[i + 1] + 0.11 * q.data[i + 2];
          const orange = q.data[i] > 180 && q.data[i + 1] < 150 && q.data[i + 2] < 90;
          // Burned ground is dark (luminance ~55), not just darker: over two hours the sun moves and a whole slope
          // darkens a little, which must not count as fire.
          if ((l0 - l1 > 35 && l1 < 90) || orange) {
            sx += x - w / 2;
            sy += y - h / 2;
            n++;
          }
        }
      }
      const bearing = ((Math.atan2(sx / n, -sy / n) * 180) / Math.PI + 360) % 360; // screen up = north
      return { bearing, pixels: n };
    },
    [before.toString("base64"), after.toString("base64")] as const,
  );
}

for (const c of CASES) {
  test(`direction: ${c.label} → the fire grows towards ${c.expectedDeg}° on screen (T+${c.t})`, async ({ page }) => {
    const before = await shot(page, c.run, 0);
    const after = await shot(page, c.run, c.t);
    await page.screenshot({ path: `../docs/audit/screens/direction-${c.label}.jpg`, type: "jpeg", quality: 85 });
    const { bearing, pixels } = await changedBearing(page, before, after);
    console.log(`direction ${c.label}: ${bearing.toFixed(1)}° from ${pixels} px`);
    test.info().annotations.push({ type: "direction", description: `${c.label}: ${bearing.toFixed(1)}° from ${pixels} px` });
    expect(pixels).toBeGreaterThan(200);
    const error = ((bearing - c.expectedDeg + 540) % 360) - 180;
    expect(Math.abs(error)).toBeLessThan(TOLERANCE_DEG);
  });
}
