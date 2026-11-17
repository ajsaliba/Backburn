// Headless browser tests for GitHub Actions (.github/workflows/integration.yml): npm run test:ci
//
// The laptop config (playwright.config.ts) needs a GPU and a visible window. A GitHub runner has neither, so this
// one runs Chromium headless with SwiftShader, Chrome's software WebGL. It is slow (a few FPS) but draws the same
// scene, so it proves the viewer loads and plays an episode. It only runs tests/ci/; FPS numbers here mean nothing.

import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests/ci",
  timeout: 300_000, // one load of up to 120 s + 5 s of errors check + two frame steps of up to 60 s each (D203, D204)
  workers: 1,
  retries: 1, // a software-rendered first frame can be very slow on a busy runner
  reporter: process.env.CI ? [["github"], ["list"]] : [["list"]],
  use: {
    baseURL: "http://localhost:4173",
    viewport: { width: 1280, height: 800 },
    headless: true,
    channel: process.env.PW_CHANNEL || undefined, // PW_CHANNEL=chrome: use the installed Chrome locally
    launchOptions: {
      args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  // The workflow builds first (npm run build), so the server only serves dist/.
  webServer: {
    command: "npx vite preview --port 4173 --strictPort",
    url: "http://localhost:4173",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
