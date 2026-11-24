# Web viewer v2.3.0: the "Fireline" incident-tool look, one font, site motion

**Tag:** `web-viewer-v2.3.0` on c6396ca (merge of #58 into `main`) · **Date:** 2026-11-17 · **Track:** web viewer (also
published with the project website, which shares this tag) · **Tagged:** 2026-11-25, after the fact (D227)

Frontend only: the simulator, server, contract and episodes did not change, and the 3D scene keeps its own colours.

## Changes since v2.2.0
- **"Fireline" look (D205):** the viewer and the website look like a wildfire incident tool.
  - Char surfaces and ash text.
  - **Nomex yellow `#F5C400`** as the interface accent. Fire keeps its ember red-orange, so a button never reads as
    flames.
  - A parchment day mode, like a printed incident map.
  - Faint topographic contour lines (decorative, from `web/scripts/make-topo.mjs`).
  - An ember-to-yellow heat line on the timeline.
  - Hazard stripes on the "fire escaped" ending card.
  - The colours were chosen after studying the stylesheets of Watch Duty, OroraTech, Technosylva and Overstory. D205
    replaces the colour part of D200 and the site colours of D143.
- **One font family, Inter (D206)**, with tabular figures. The site also gets choreographed section entrances, column
  rules that draw in, a gliding nav underline and a reading-progress line. The motion follows D142: opacity and
  transform only, and reduced-motion settings get the finished page.
- **Viewer CI with the frame-step keys (D204, #57):** the test presses `.` and `,` to move the playhead, because
  under SwiftShader the clock advances only on drawn frames. Timeout 420 → 300 s.
- **Fixes:** the "burning" dot uses the fire colour, and unit icons are darker in day mode for contrast.

## Known limits
- The truth check was not re-run, because how cells and units are drawn did not change.

**Compare:** [`web-viewer-v2.2.0...web-viewer-v2.3.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v2.2.0...web-viewer-v2.3.0)
