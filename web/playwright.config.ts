// Browser tests for the viewer (VIEWER_BRIEF V1/V8, FIX_BRIEF Phase 8): npm run test:e2e
//
// Runs against the PRODUCTION build (vite preview), in a visible Chromium window, because:
// - `--force_high_performance_gpu` puts Chromium on the RTX 4050 (Playwright's Chromium is its own program, so the
//   Windows "High performance" setting for Chrome does not apply to it — measured: Intel UHD without the flag);
// - Chromium throttles a covered window to 1 FPS on Windows; the three switches below turn that off.

import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests",
  timeout: 180_000,
  workers: 1, // one GPU: tests must not compete for it
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:4173",
    viewport: { width: 1707, height: 1067 }, // the 2560×1600 laptop screen at 150 % scaling
    deviceScaleFactor: 1.5,
    headless: false,
    // PW_CHANNEL=chrome runs the installed Google Chrome instead of Playwright's own Chromium (useful when the
    // Chromium download is missing or stale and the network is slow; same flags, same GPU choice).
    channel: process.env.PW_CHANNEL || undefined,
    launchOptions: {
      args: [
        "--force_high_performance_gpu",
        "--disable-features=CalculateNativeWinOcclusion",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--enable-precise-memory-info",
      ],
    },
  },
  webServer: {
    command: "npm run build && npm run preview -- --port 4173 --strictPort",
    url: "http://localhost:4173",
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
