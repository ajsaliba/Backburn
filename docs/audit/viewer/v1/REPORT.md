# Viewer batch V1: truth and layers · report · 2026-11-14

**Branch:** `viewer/v1-truth`, stacked on `integration/cleanup-merge` (`2e579f8`). Not pushed.
**Plan:** `docs/audit/viewer/VIEWER_PLAN_2026-11-14.md`, section V1. **Gaps closed:** `docs/audit/simv3/VIEWER_GAPS_2026-11-10.md`.
**Machine:** laptop i7-13650HX, NVIDIA RTX 4050 Laptop GPU, Chrome on the NVIDIA GPU, window 1707 × 1067 at 1.5×.
**Not changed:** `src/`, `configs/`, the contract, the episode files. One new script in `scripts/` (it only records).

## Result in one line
The viewer now has a raw **truth view**, and a check proves that the truth view, the 3D view and the 2D map all show the
same cells as the simulator: **100 % of 2,211,840 cells**, every unit within one cell, 0 console errors.

## What was done
| Item of the plan | Done | How |
|---|---|---|
| View modes 3D · 2D · truth | ✅ | Switch on the map (3D / 2D / Truth) and in Layers. The truth view is a plain 2D drawing, north up: one flat square per cell, a dot at each recorded unit position of that minute, a small dot for a crew on foot, this minute's events on their cell (drop, spray, line cut, put out, spot fire, caught, escape). No smoothing. Also as a small inset beside the 3D view. |
| Layer: normal | ✅ | The default. |
| Layer: heat / IR | ✅ partly | Colours the burning stage (flaming, smouldering, cooling for 30 min) from the recorded ignite and burn-out minutes. The longest flame of the minute is shown as a number. Per-cell intensity is **not recorded**: data request 1. |
| Layer: threat / arrival | ✅ arrival · ⬜ threat | **Fire arrival** = the minute the fire reached each cell (recorded). **Threat map: no data** (greyed out): data request 2. |
| Layer: wet cells (time left) | ✅ | Stronger blue = more wet time left. Exact in a finished episode (the file shows when the cell dries). In a live episode the end is not known yet: full strength, and the readout says so. Data request 3. |
| Layers: firebreaks, roads, sectors, unit paths | ✅ | Each a switch. Unit paths = every unit's recorded path so far (new). They work in 3D, 2D and the truth view. |
| Gap 1: put-out cells look different | ✅ | A cell with an `extinguish` event is drawn as dark wet ground, no ash, in 3D and 2D; its own colour in the truth view; "put out by water" in the cursor readout. |
| Gaps 2 and 3: hose during set-up, nozzle at the crew | ✅ | The hose is drawn truck → recorded crew position while the reason is `hose_setup` or `hose`, or the unit sprays. The jet starts at the recorded crew and lands on the recorded cell, only in a minute with a `spray` event. `JET_REACH_M` is gone. |
| Gap 5: hand crews show no "0 L" | ✅ | No water figure and no water bar for hand crews (labels, roster, ride card). |
| Gap 4: flame length in the HUD | ✅ | In the clock card over the map and in Incident → Weather. Older files: "no data in this file". |
| Gap 6: live start hour in the UI | ✅ | Live mode has a small form in the top bar: tile, commander, seed, **start hour**, Start. The hour is sent to `POST /api/live`. Deep link `?hour=`. A "Live" / "Replays" button switches mode. |
| Dev-server live bug (StrictMode double start) | ✅ | The start is deferred by one tick, so the first (thrown-away) mount never posts. One `POST /api/live` per page. |
| Honest speed label | ✅ | "1 s = N sim-min" beside the speed buttons. |
| North arrow turning with the camera | ✅ | Beside the scale bar. In the truth view north is always up. |
| Tile name | ✅ | On the clock card: place name and tile id. |

## Checks
### Truth check: PASS
`web/scripts/truth-check.mjs`, 3 demo episodes × 20 random frames (fixed seed 20261114).

| Episode | Frames | Cells checked | Truth view cells equal | 3D cells equal | 2D cells equal | Unit records | Truth dots within 1 cell | 3D units within 1 cell | 2D units within 1 cell | Largest distance (truth / 3D / 2D) |
|---|---|---|---|---|---|---|---|---|---|---|
| `chouf_01_r167c152k0_nearest_s13` | 20 | 737,280 | 100 % | 100 % | 100 % | 200 | 161 / 161 (39 off the picture) | 200 / 200 | 200 / 200 | 4.1 / 22.0 / 22.0 m |
| `akkar_01_r65c67k0_nearest_s8` | 20 | 737,280 | 100 % | 100 % | 100 % | 200 | 181 / 181 (19 off the picture) | 200 / 200 | 200 / 200 | 0.0 / 22.0 / 22.0 m |
| `bentael_01_r116c159k0_nearest_s7` | 20 | 737,280 | 100 % | 100 % | 100 % | 200 | 169 / 169 (31 off the picture) | 200 / 200 | 200 / 200 | 0.0 / 22.0 / 22.0 m |

How to read it, plainly:
- **What it compares.** A Python script (`scripts/viewer_truth_reference.py`) plays the same three demo episodes again in
  memory and writes what the simulator recorded at 20 random frames. The browser check then asks the viewer, which
  shows the committed episode files, what it drew. So a pass says two things: the committed file equals a fresh
  simulator run, and the viewer draws it as it is.
- **Truth view cells** are read from the screen: the pixel in the middle of every cell is decoded back to a state.
- **3D and 2D cells** are not read from pixels (flames, trees and lighting cover the ground). The check reads the data
  the terrain uploads to the GPU: the per-cell overlay (wet, firebreak, put-out) and the fire times its shader uses.
  This proves the scene is fed the right cells; it does not prove every pixel on screen.
- **Units:** the truth view dot and the 3D / 2D scene object, turned back into metres, against the recorded x, y. The
  22 m is a parked helicopter drawn beside the other two (see "What the check found").
- **"Off the picture":** helicopters at the helibase or the dip site, outside the truth view's frame. They are drawn as a
  ring on the edge with the words "(off the picture)", not at a made-up place. They are checked in 3D and 2D.
- **Not counted:** 180 drone records. The demo episodes record 3 drones that are switched off; the viewer has hidden
  them since sim-v1. Data request 5.

### What the check found (and was fixed)
- Helicopters parked at one recorded point were drawn 45 m and 90 m to one side of it. Now 22 m apart and centred on
  the point, so every one is within a cell (30 m).

### FPS: PASS (budget ≥ 45 replay, ≥ 30 live, default quality Medium)
`web/scripts/fps-table.mjs`: playing at 5×, 8 s to settle, then frames counted for 10 s.

| View | FPS | p95 frame (ms) | Draw calls |
|---|---|---|---|
| Replay 3D, Medium (default) | 132 | 13.2 | 211 |
| Replay 3D, Low | 96 | 21.3 | 152 |
| Replay 3D, High | 76 | 22.9 | 232 |
| Replay 2D map, Medium | 65 | 28.2 | 752 |
| Replay truth view, Medium | 75 | 27.8 | 196 |
| Replay 3D + truth inset, Medium | 114 | 13.5 | 203 |
| Replay 3D heat layer, Medium | 91 | 18.4 | 209 |
| Replay 3D paths + sectors, Medium | 88 | 17.7 | 218 |
| Live, production build, Medium | 106 | 23.8 | – |
| Live, dev server (StrictMode), Medium | 49 | 60.8 | – |

GPU reported by the page: NVIDIA GeForce RTX 4050 Laptop GPU. The numbers move between runs (an earlier run of the same
table gave 153 for 3D Medium and 86 for Low; Low measured below Medium both times, which is run order and heat, not the
quality setting). All rows are above the budget in every run. While the truth view covers the 3D view, the 3D scene
still renders underneath; that is where its cost comes from.

### Other checks
| Check | Result |
|---|---|
| Console errors | 0 in the truth check (12 page loads), the fps table (8), the 12 screenshots and both live runs |
| Live mode, dev server | works: 1 `POST /api/live`, clock starts at the asked 09:00, frames arrive, 0 errors |
| Live mode, production build | works: the same |
| Existing browser tests (`smoke`, `format-v2`, `direction`) | 8 / 8 pass (wind from W → 93.6°, slope to NE → 28.4°) |
| `npm run build` (type check + build) | OK |
| `check_architecture.py`, `check_contract_sync.py`, `check_component_docs.py`, ruff | all OK |
| `git diff` on `src/`, `configs/` | empty |

## Screenshots (this folder, Chouf, nearest flames, quality High, RTX 4050)
| File | Shows |
|---|---|
| `01-3d.jpg`, `02-2d.jpg`, `03-truth.jpg` | the same minute (T+2:00) in the three views; the truth view with unit paths and sectors |
| `04-heat-3d.jpg`, `05-arrival-2d.jpg` | the heat layer and the fire-arrival layer |
| `06-paths-sectors-3d.jpg` | unit paths and the sector grid in 3D |
| `07-hose-setup.jpg` | an engine during hose set-up |
| `08-put-out-2d.jpg` | put-out cells (dark) inside the burned area (orange), T+3:20 |
| `09-hand-crew.jpg` | a hand crew: no water figure |
| `10-truth-light.jpg` | truth view with the light theme |
| `11-truth-inset.jpg` | the small truth view beside the 3D view |
| `12-layers-off.jpg` | roads, wet cells and firebreaks switched off |
| `13-live-dev.jpg`, `14-live-preview.jpg` | live mode on the dev server and on the production build |

The screenshots carry the `?perf=1` line at the top (fps, GPU); it covers the tile name on the clock card.

## Open issues
1. **The hose is hard to see.** It is a one-pixel line on the ground, as before; in `07-hose-setup.jpg` it is barely
   visible. A thicker hose belongs to V3 (units and motion). I did not confirm the hose by eye, only by the code path.
2. **Long spray distances.** The recorded crew stands 30–54 m from the cell it sprays. The drawn jet is made fast enough
   to land on the recorded cell, which is faster than a real handline. Noted for the simulator team in `DATA_REQUESTS.md`.
3. **3D and 2D cells are checked at the data level, not by pixels** (see above). The V5 final check compares screenshot
   pairs.
4. **Drones are hidden** when the episode says they are off, in the truth view too. V3 prepares drones.
5. **Heat and threat layers need data** that is not recorded (requests 1 and 2).
6. **The truth check reference is a fresh simulator run, not the file read directly.** The check script was first written
   to read the episode files itself; that was refused by the project's guard on reading episode files, so it uses the
   in-memory replay instead. The file is still what the viewer shows.
7. **Live form:** the policy list is written in the viewer (nearest, line ahead, random, do nothing); the live server
   has no route that lists its policies. The full live panel is V5.
8. **Site copy** (`vite build --mode site`) was not rebuilt or re-shot in this batch; the Live button is hidden there.
9. **Not done from the skills table:** the design-critique, accessibility-review and motion skills were not run in V1
   (no new motion; the new controls reuse the existing switch, radio and button styles). `modern-web-guidance` was
   consulted but its search tool failed to start on this machine (a path with a space).

## Decisions added (PROJECT.md §16, proposed)
D174 truth view and truth check · D175 layers from recorded data only, "no data" otherwise · D176 put-out cells, hose
and jet from the recorded crew, no water for hand crews, flame length in the HUD · D177 aircraft at one point stay
within a cell · D178 live start form, one start per page, speed label, north arrow, tile name.

## How to run the checks again
```
uv run python scripts/viewer_truth_reference.py ref.json          # repo root, about 2 min
cd web && npm run build && npm run preview -- --port 4173          # leave running
node scripts/truth-check.mjs ../docs/audit/viewer/v1 ../ref.json
node scripts/fps-table.mjs ../docs/audit/viewer/v1
uv run python -m src.server.live                                   # repo root, for the live rows
BASE_URL=http://localhost:4173 node scripts/live-check.mjs ../docs/audit/viewer/v1 14-live-preview
```

## Tracker log line
2026-11-14 · Charbel + Claude · Work · Viewer V1 "truth and layers" on `viewer/v1-truth` (stacked on
`integration/cleanup-merge`): truth view (raw cells, recorded unit dots, events on their cell) + truth check PASS
(3 episodes × 20 frames: 100 % of 2.21 M cells in truth / 3D / 2D, all units within 1 cell, 0 console errors); layers
(heat, fire arrival, wet time left, firebreaks, roads, sectors, unit paths); gaps closed (put-out cells, hose at the
recorded crew, no "0 L" for hand crews, flame length, live start hour, dev live bug); fps 65–132 replay, 106 live
(budget 45 / 30, RTX 4050). Threat map and per-cell heat are not recorded: `docs/audit/viewer/DATA_REQUESTS.md`.
D174–D178 proposed. Tasks: viewer gaps 1–6 of 2026-11-10 done.
