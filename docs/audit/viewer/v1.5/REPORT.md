# Viewer V1.5: UI rework (map-first HUD)

Date 2026-11-14 · branch `viewer/v1.5-ui` (from `viewer/v1-truth`) · viewer only: nothing changed in `src/`, `configs/`
or the contract · decision D179 (proposed).

## 1. Design critique of V1 (10 findings, ranked)

Run with `design:design-critique` on four V1 screenshots (`../v1/01-3d.jpg`, `02-2d.jpg`, `03-truth.jpg`,
`14-live-preview.jpg`).

1. **The map got about 60 % of the screen.** The sidebar (400 px) and the dock (about 270 px) were always open, so the
   thing the viewer is for was the smallest it could be.
2. **The live start form did not fit the top bar.** It wrapped onto two rows, ran into the logo row and pushed the
   status away.
3. **The main V1 feature was two clicks away.** Layers sat under "Command" and "Incident" in the sidebar, below the fold;
   the colour layer could not be changed from the map.
4. **View controls were in three places.** A "View" menu (theme, quality), a 3D / 2D / Truth switch floating at the
   bottom right, and camera buttons in a third column.
5. **Plates covered each other.** The performance line lay on top of the tile name; in the truth view the labels of
   units off the picture were written over each other.
6. **The sidebar used display type for data.** A 32 px "Command" title and 34 px figures; 13 units needed scrolling
   to see 9 of them.
7. **The legend was always open** on tall screens: a 220 × 350 px plate over the map for something read once.
8. **The clock card was large and changed shape** between views (a wide card in 3D, a tall one in the truth view).
9. **Small text was hard to read.** 10.5–11.5 px labels in the faintest grey, all-caps labels in the telemetry card,
   and arrows and crosses typed as text characters instead of icons.
10. **Things moved without a reason.** The status dots pulsed all the time; the sidebar section animated in on every
    tab change, the most frequent action.

What worked and was kept: the palette and square corners (D144), amber for the chosen option, the timeline with event
ticks, the roster rows with the water bar, the incident facts as plain rows.

## 2. Layout spec

**Direction.** The map fills the window. The HUD is a set of flat plates on its edges, each in a fixed place. Panels
open *over* the map and never resize the 3D canvas. Dark by default; the light theme still works.

```
┌ top bar 48 px: mark · episode / live run · status ─────────── Display (quality) · Help ┐
│ status strip · map tools                         unit column          │ console │ rail │
│ (ending banner)                                  following chip       │ panel   │ 60px │
│                                                  sensor picture       │ 344 px  │      │
│                    M A P                         telemetry            │ opens / │ Com. │
│                                                                       │ closes  │ Inc. │
│ legend (on request)                                                   │         │ Lay. │
│ cursor readout                                                        │         │ Live │
│ view bar: 3D 2D Truth · Normal Heat Arrival · Legend    north · scale │         │      │
│ charts drawer 172 px (over the map, closed at start)                  │         │      │
├ transport bar 52 px: play · time · timeline + event ticks · speed · Charts ────────────┤
```

| Place | Holds today | Reserved for |
|---|---|---|
| Top bar | mark, episode picker or the live run in words, replay / live status, **Display** (theme, **quality**, relief), Help | quality presets stay here (V2–V4 effects go behind Low / Medium / High) |
| Status strip, top left | local time, day or night, time since ignition, wind dial, longest flame, tile name | nothing more: one line, 44 px |
| Map tools, beside the strip | overview, fire, helibase, reservoir, north up | V2: terrain camera presets |
| Unit column, top right beside the console | "Following" chip with Orbit / Chase / Cockpit, sensor picture (EO / IR), telemetry | **V3: unit detail and the drone point of view + sensors** |
| Console rail, right edge (always visible) | Command, Incident, Layers, Live | one more tab if a batch needs it |
| Console panel (344 px, opens from the rail) | Command: situation, units, decision log · Incident · Layers · Live: the start form | **V5: live demo panel** (map picker, ignition click, wind) in the Live tab |
| View bar, bottom left | **view switcher** 3D / 2D / Truth, **colour layer** Normal / Heat / Arrival, Legend on or off | V4: further colour layers when their data exists (threat map) |
| North arrow and scale, bottom right | as before | — |
| Charts drawer (over the bottom of the map) | damage, rate of spread, elevation profile, key events / water log | **V5: charts** (comparison, per-unit) |
| Transport bar (bottom row) | play, step, time, **event timeline** (ticks for drops and crews caught), speed, Charts button | **V5: labelled events on the timeline** |

Rules:
- A plate never covers another plate. The plates beside the console and above the drawer shift when those open.
- 1600 × 900: the console panel starts open. 1280 × 720: it also starts open (the map keeps 884 px); below 1100 px
  wide it starts closed. `?panel=0` starts closed, `?panel=layers` opens a tab, `?charts=1` opens the drawer,
  `?legend=1` shows the key.
- Motion only on a state change: a panel or the drawer slides 24 px and fades in 220 ms, out in 150 ms; buttons press
  to 0.97. Switching tabs, the view or the colour layer does not animate (frequent actions). Nothing pulses.
  `prefers-reduced-motion`: a short fade, no slide.

**Tokens.** One file, `web/src/tokens.css`: colour (unchanged palette, both themes), a type scale of seven sizes
(11 / 12 / 13 / 15 / 18 / 22 / 28 px as `text-micro` … `text-display`), layout sizes (`--bar-h`, `--dock-h`, `--rail-w`,
`--panel-w`, `--drawer-h`, `--edge`) and motion (`--ease-out`, `--t-in`, `--t-out`). `index.css` imports it and keeps
the component classes.

## 3. What was built

| Finding | Change |
|---|---|
| 1 | Map fills the window. Sidebar → console (rail + panel over the map). Dock → a 52 px transport bar + a charts drawer that starts closed. At 1600 × 900 the map went from about 60 % of the window to the whole stage above the transport bar (75 % uncovered with the panel open, 96 % with it closed). |
| 2 | The start form moved to the console's **Live** tab (full-width fields). The top bar shows the run in words: `bank_28 · Nearest flames · seed 13`. |
| 3, 4 | One **view bar** on the map: view, colour layer, legend. "View" menu renamed **Display** and shows the quality in use. Camera buttons sit beside the status strip. |
| 5 | The performance line has its own row above the view bar. Units off the truth picture: rings on the edge and one line under the picture that names them. |
| 6 | Panel title 18 px, figures 22 px, rows denser: 8 units visible at 900 px high without scrolling (V1 showed 9 at 1250 px). |
| 7 | Legend closed at start in 3D / 2D, opened from the view bar. It starts open in the truth view (its colours need the key). |
| 8 | One status strip, 44 px, the same in every view. |
| 9 | Text sizes from the scale (smallest 11 px), labels in the muted grey instead of the faintest, no all-caps labels in the telemetry card, close and chevron drawn as icons. |
| 10 | Pulsing dots and the tab animation removed; see the motion rules above. |

Files: `web/src/tokens.css` (new), `index.css`, `App.tsx`, `components/Shell.tsx` (`Console`, `Dock`, `ChartsDrawer`),
`Hud.tsx`, `LiveBar.tsx`, `RidePanels.tsx`, `TruthView.tsx`, `LabelDeclutter.tsx`, `icons.tsx`, `lib/selection.ts`,
`scripts/quick-shot.mjs` (`SHOT_SIZE`, `SHOT_DPR`, `SHOT_PERF`).

Motion review (Emil skill format):

| Before | After | Why |
|---|---|---|
| `panel-in` keyframe on every sidebar tab change | no animation on tab change | a frequent action must not wait for motion |
| `animate-pulse` on status dots | static dot | constant motion says nothing about state |
| sidebar and charts took layout space (canvas resized) | panel and drawer slide over the map with `transform` + `opacity` | no resize of the 3D canvas, no layout work |
| same speed in and out | in 220 ms, out 150 ms, `cubic-bezier(0.23, 1, 0.32, 1)` | leaving should be quicker than arriving |
| no reduced-motion rule | fade only under `prefers-reduced-motion` | movement can be switched off |

## 4. Checks

Machine: laptop, RTX 4050, Chrome on the NVIDIA GPU, 2026-11-14.

| Check | Result |
|---|---|
| V1 truth check (`scripts/viewer_truth_reference.py` + `web/scripts/truth-check.mjs`) | **PASS**: 3 episodes × 20 frames, 2,211,840 cells, 100 % equal in truth / 3D / 2D; truth dots 160 / 160, 181 / 181, 170 / 170 (the rest are off the picture); 3D and 2D units 200 / 200 each; largest distance 22 m; 0 console errors (`truth-check.md`) |
| FPS replay, 3D Medium, playing 5× (`fps.md`) | 135 (panel open) · 115 (panel closed) · 168 (panel + charts open). Budget 45. The numbers move a lot between runs, as in V1; the canvas is now the full window (1707 × 1015 instead of 1307 × 838). |
| FPS live, production build (`live.json`) | 152, one `POST /api/live`, clock starts at the asked 09:00, 0 console errors. Budget 30. |
| Existing Playwright tests | 9 of 9 pass (smoke, direction, format v2, integration) |
| `npm run typecheck`, `npm run build` | OK |
| Console errors in every run above | 0 |

Not measured: live fps on the dev server (49 in V1); fps of the 2D and truth views after the rework.

Screenshots (this folder):

| File | Shows |
|---|---|
| `01-3d-1600x900.jpg` | 3D, Command panel open |
| `02-2d-1600x900.jpg` | 2D map, Layers panel, legend open |
| `03-truth-1600x900.jpg` | truth view, Incident panel |
| `04-live-1707x1067.jpg` | live run, Live panel (with the `?perf=1` line) |
| `05-follow-charts-1600x900.jpg` | unit column (following Heli 2) and the charts drawer |
| `06-3d-1280x720.jpg` | 3D at 1280 × 720 |
| `07-3d-light-1600x900.jpg` | light theme |
| `08-map-only-1280x720.jpg` | panel closed at 1280 × 720 |

## 5. Open issues

1. **`modern-web-guidance` was not consulted.** The search command (an `npx` download) was refused by the permission
   system. I did not try another route. No guide was applied.
2. **Readability was checked by eye on screenshots only**, not with a contrast tool; `design:accessibility-review` was
   not run. Keyboard: the rail, view bar and panels are buttons with `aria-pressed`; a full keyboard pass was not done.
3. **Truth view at 1280 × 720 with the charts drawer open** is small (1 px per cell): the picture uses whole-pixel
   cells and the drawer takes 172 px. Close the drawer or the panel.
4. **Type scale not applied everywhere.** The parts rebuilt here use the tokens; `Analysis.tsx`, `EpisodePicker.tsx`,
   the decision table and the help dialog still have one-off pixel sizes.
5. **View and colour layer appear twice** (view bar and Layers panel). The panel keeps the explanations; decide in V5
   whether to drop the duplicates.
6. **Light theme:** the helicopter icon in the roster is yellow on white (unit colours are shared with the map).
7. **Site copy** of the viewer (`vite build --mode site`) was not rebuilt or re-shot; the Live tab is hidden there.
8. **Phones:** the layout was not checked below 1100 px wide.
9. Still open from V1: hose is a 1-pixel line (V3); threat map and per-cell heat need recorded data
   (`../DATA_REQUESTS.md`).

## 6. Tracker log line

2026-11-14 · Charbel + Claude · Work · Viewer V1.5 UI rework on `viewer/v1.5-ui` (viewer only): design critique (10
findings), layout spec and one token file (`web/src/tokens.css`); map now fills the window with the HUD on its edges
(status strip, view bar, unit column, console rail + panel, charts drawer, 52 px transport bar), fixed places for what
V2–V5 add; motion only on state changes. Truth check still PASS (100 % of 2.21 M cells, units within 1 cell), fps 3D
Medium 115–168, live 152 (budget 45 / 30, RTX 4050), 9 / 9 browser tests, 0 console errors. D179 proposed.
