# Web viewer v2.0.0: episode format v2, real-terrain demos, simulator console

**Tag:** `web-viewer-v2.0.0` on `9b92c99` (#46) · **Date:** 2026-11-03, tagged 2026-11-08 · **Track:** web viewer

The viewer now reads what the sim-v2 simulator records and draws only that. It still opens older episode files through
the same loader. The frozen `web/src/contract.ts` stays at contract v1.

## Changes since v1.1.0
- **Episode format v2 and any window size (D109).** Decision log, ending card and episode identity.
- **Real-terrain demo maps (D108).** Re-recorded with sim-v2 on the 384² tiles with real roads, helibases, dip sites and
  water points. Daytime demo episodes (D126).
- **Draws only what Python recorded (D122).** Every unit follows its recorded per-minute path and crews follow their
  recorded walk. The browser no longer routes or guesses, which replaces the road-graph motion of D111. One label per
  fire when there are several.
- **Live mode (D124).**
- **Simulator console (D132).** Top bar, 3D/2D view with a dock, and a sidebar with Command, Incident and Layers tabs.
  Dark by default with a light variant. Replaces the website look of D112.
- **Realism and analysis (D125, D127–D131).** Interactive dip-site water, detailed vehicles and houses, relief shading
  and fire history, sensor view and ride-along cameras, 2D topographic map, and an analysis panel with wind streamlines.

## Known limits
- This version does not draw the `extinguish` event or the hose work from `python-sim-v2.0.0-alpha.4`; that is Batch 2.
- The demo episodes were recorded before Batch 1, so they show the older water and hose behaviour.
- Performance was not re-measured for this release as a whole.

**Compare:** [`web-viewer-v1.1.0...web-viewer-v2.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v1.1.0...web-viewer-v2.0.0)
