// Viewer smoke tests (VIEWER_BRIEF V1, FIX_BRIEF Phase 8). Run: npm run test:e2e (from web/).
// Every test opens the production build with ?perf=1, so window.__perf (components/PerfProbe.tsx) reports FPS,
// draw calls, triangles, geometries, the GPU and the camera target once per second.

import { expect, test, type Page } from "@playwright/test";

// Free navigation stays in the window + 2 km or within 1.5 km of the helibase / a reservoir (components/CameraRig.tsx).
// A reservoir disc may touch the window square, so the far edge can be ~7–9 km out; never tens of km.
const ROAM_MAX_M = 30_000;

/** Collects page errors, console errors and WebGL context losses for the whole test. */
function watch(page: Page) {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  page.on("crash", () => problems.push("renderer crashed"));
  page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, ...args: Parameters<typeof original>) {
      this.addEventListener("webglcontextlost", () => console.error("webglcontextlost"), { once: true });
      return original.apply(this, args);
    } as typeof original;
  });
  return problems;
}

/** Open the viewer and wait until the probe reports (the scene is drawn). */
async function open(page: Page, query = "") {
  await page.goto(`/?perf=1${query}`);
  await expect.poll(() => page.evaluate(() => window.__perf?.fps ?? 0), { timeout: 60_000 }).toBeGreaterThan(0);
}

/** Compass needle angle in degrees (0 = camera looks north), read from the UI. */
const compass = (page: Page) =>
  page.evaluate(() => {
    const el = [...document.querySelectorAll<HTMLElement>("*")].find((e) => /rotate\(/.test(e.style.transform));
    const m = el?.style.transform.match(/rotate\((-?[\d.e-]+)deg\)/);
    return m ? Number(m[1]) : NaN;
  });

test("loads, plays and draws on the GPU without errors", async ({ page }) => {
  const problems = watch(page);
  await open(page);
  const timeline = page.locator("text=/T\\+\\d+:\\d\\d/").first();
  const before = await timeline.textContent();
  await page.waitForTimeout(3000);
  expect(await timeline.textContent()).not.toBe(before); // playback advances
  const gpu = await page.evaluate(() => window.__perf?.gpu ?? "");
  test.info().annotations.push({ type: "gpu", description: gpu });
  expect(gpu).not.toBe("");
  expect(problems).toEqual([]);
});

test("North up turns the camera back to north smoothly, from any angle (V1 jitter bug)", async ({ page }) => {
  const problems = watch(page);
  await open(page);
  await page.mouse.move(700, 500);
  for (const [key, ms] of [["q", 600], ["e", 1500], ["q", 2300]] as const) {
    await page.keyboard.down(key);
    await page.waitForTimeout(ms);
    await page.keyboard.up(key);
    const start = Math.abs(await compass(page));
    expect(start).toBeGreaterThan(10); // really rotated
    await page.getByRole("button", { name: "North up" }).click();
    // Never turns AWAY from north (the bug went −50° → −107° → ±180° and shook there).
    let previous = start;
    for (let i = 0; i < 25; i++) {
      await page.waitForTimeout(100);
      const now = Math.abs(await compass(page));
      expect(now).toBeLessThanOrEqual(previous + 0.5);
      previous = now;
    }
    expect(previous).toBeLessThan(1); // arrived
    await page.waitForTimeout(800);
    expect(Math.abs(await compass(page))).toBeLessThan(1); // and stays
  }
  expect(problems).toEqual([]);
});

test("flying N, E, S, W stays near the map, without errors, context loss or memory growth (V1)", async ({ page }) => {
  const problems = watch(page);
  await open(page, "&quality=high");
  await page.mouse.move(700, 500);
  const geometries: number[] = [];
  for (const key of ["w", "d", "s", "a"]) {
    await page.keyboard.down("Shift");
    await page.keyboard.down(key);
    const targets: [number, number][] = [];
    for (let i = 0; i < 4; i++) {
      await page.waitForTimeout(2000);
      const p = await page.evaluate(() => window.__perf!);
      geometries.push(p.geometries);
      targets.push(p.target);
      expect(Math.hypot(...p.target)).toBeLessThan(ROAM_MAX_M);
    }
    // Key still held for 8 s at full speed (~10 km/s unclamped): the camera has reached an edge and stopped.
    const [a, b] = targets.slice(-2);
    expect(Math.hypot(a[0] - b[0], a[1] - b[1])).toBeLessThan(50);
    await page.keyboard.up(key);
    await page.keyboard.up("Shift");
  }
  expect(Math.max(...geometries)).toBeLessThan(2 * Math.min(...geometries) + 50); // chunks are disposed
  expect(problems).toEqual([]);
});
