# Web viewer v1.0.0: true size, continuous fire, frame source

**Tag:** `web-viewer-v1.0.0` · **Date:** 2026-10-16 · **Commit:** `1852edc` (PR #2) · **Track:** web viewer

REALISM_BRIEF Part C. The episode format is unchanged: v0.x recordings still play.

## Changes since v0.3.0
- **Everything at true size** (the old ×1.7 scale is gone). Trees, houses, flames, hangar, water tanks and units are
  drawn 1:1. Forests stay dense with 24 trees per full-canopy cell. Tree budgets are 110k / 50k / 16k.
- **Unit icons:** a constant-size round icon fades in beyond 0.8–1.3 km, with a halo ring of at least 12 px.
- **Scale bar.** **Label declutter:** labels never overlap or cover the HUD, and stacked units merge as "+N".
- The dip site is labelled "(assumed)". Smooth shoreline and a water shader.
- **V5 continuous fire:** per-cell ignite/leave minutes are taken from the 1-minute frames into a half-float texture.
  The front moves smoothly between frames, with distinct flaming / smouldering / burned looks. Flames appear only on
  flaming cells, and trees char while a cell smoulders.
- **V9 FrameSource:** the Director reads frames from a source. Replay works today; a live source can plug in later.
- **Direction check:** the `?view=top` deep link (straight down, north up). `web/tests/direction.spec.ts` checks that
  the fire grows the right way on screen.
- Screenshots in the README and docs.

**Compare:** [`web-viewer-v0.3.0...web-viewer-v1.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v0.3.0...web-viewer-v1.0.0)
