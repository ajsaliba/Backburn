// Debug tools switch (V3b, D192): deep-link and probe helpers made for screenshots and checks (`?dist=`,
// `window.__viewer.crews()`, `.events()`, `.heliSpeeds()`) exist only in the dev server (`npm run dev`) or in a build made
// with VITE_VIEWER_DEBUG=1 (the check builds). The published viewer does not carry them. The truth / draw / scene checks'
// own probe calls (units, cells, sites, sprays, drops, …) stay in every build: the checks run on the preview build.
export const DEBUG_TOOLS: boolean = import.meta.env.DEV || import.meta.env.VITE_VIEWER_DEBUG === "1";
