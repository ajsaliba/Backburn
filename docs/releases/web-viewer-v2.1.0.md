# Web viewer v2.1.0: new interface, re-recorded demos, hand crews

**Tag:** `web-viewer-v2.1.0` on the merge commit of the PR that adds this file · **Date:** 2026-11-08 · **Track:** web viewer
(also published with the project website, which shares this tag)

The viewer and the project website now share one design, and the demo episodes come from the current simulator. The frozen
`web/src/contract.ts` stays at contract v1.

## Changes since v2.0.0
**Viewer**
- **New interface (D144).** The map runs to the top of its column under a see-through bar. The sidebar's three tabs become
  expanding headings (Command, Incident, Layers). Thin lines replace boxed cards, every corner is square, and the numbers and
  titles are larger. Colours, controls, shortcuts, deep links and the 3D scene are unchanged.
- **Phones.** The page scrolls as a whole, and the timeline has its own row.
- **Hand crews (D140, D145).** Drawn like an engine crew, and named *Hand crew* in the roster and on the map.
- **Demo episodes re-recorded (D145)** with `python-sim-v2.0.0-alpha.5`, `config_hash b6fb7887086c`: fleet 3 · 4 · 3 · 3, the
  water and hose fixes, the engagement doctrine.

**Project website**
- **New layout (D141, D143).** The simulator's colours in a large, spacious layout: a see-through header over an edge-to-edge
  map, centred statements, thin-line columns, and a pinned section where the five pipeline layers open in turn. The layout
  patterns follow the UX of idealworks.com; no code, text, images or colours were taken.
- **Motion (D142).** A recorded fire plays over the hero map with a running clock and a pause button (1.9 MB WebM, screens of
  1024 px and up). Reduced-motion settings get the finished page.
- **Night and day** from one button, shared with the viewer.
- **Facts brought up to date (D145):** versions, fleet, engine and hand-crew rules, window 192, the current schedule.

Burned area by the end, nearest flames, in hectares:

| Fire | v2.0.0 demo | v2.1.0 demo |
|---|---|---|
| Chouf | 309.8 | 329.1 |
| Akkar | 417.0 | 572.8 |
| Tile bank 28 | 721.2 | 284.1 |
| Bentael | 33.6 | 32.0 |

## Known limits
- This version still does not draw the `extinguish` event or the hose work from the simulator; that is Batch 2.
- A hand crew's map icon is the same E as an engine's.
- The clip is VP8 WebM and was only tested in Chromium; a browser that cannot play it keeps the still picture.
- The screenshots were rendered on an Intel integrated GPU, and performance was not re-measured for this release.
- The demos will be recorded again at the sim-v2 freeze (about Nov 15).

**Compare:** [`web-viewer-v2.0.0...web-viewer-v2.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v2.0.0...web-viewer-v2.1.0)
