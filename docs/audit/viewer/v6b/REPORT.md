# Viewer V6b: console in three sizes, glass-lite surfaces, one grid, an honest spread path (2026-11-16)

Branch `viewer/v6b-ui` (from `viewer/v6-ui`; V6 D198–D201 accepted). Decision D202 (proposed, PROJECT.md §16).
Skills used on purpose: **design:design-critique** before ([critique-before.md](critique-before.md)) and after
([critique-after.md](critique-after.md)); **design-skills:interaction-design** for the console's state machine (below);
**frontend-design** for the surface recipe and the grid; **impeccable** (polish + craft floor) for the refinement pass;
**emil-design-eng** for timing and easing (ease-out 220 / 150 ms, press scale 0.97, blur only on small cards, nothing from
scale 0); **improve-animations** (quick audit: the narrowing clip was faster than the cards beside it → both 220 ms; the
chevron used Tailwind's default curve → the project's ease-out).

## 1. Console: Rail ↔ Panel ↔ Large, never hidden
Before: "Hide the console" left no visible control ([before-hidden-console.jpg](before-hidden-console.jpg)). Now:

| Event | Rail | Panel / Large (section X open) |
|---|---|---|
| click section Y | open Y at the last open size | switch to Y, same size (cross-fade) |
| click the open section X | — | fold to Rail |
| chevron (bottom of the rail) | open at the last open size | fold to Rail |
| `]` / `[` | Panel / — | Panel → Large / Large → Panel → Rail |
| header ↔ / ✕ | — | Panel ↔ Large / fold to Rail |
| reload | the remembered size + section (localStorage; a deep link `?console=` or `?panel=0` wins) | same |

Large (600 px): Command shows the four numbers in a row, the damage chart and the units as a table (unit · status ·
order · reason now · fuel · water); Incident shows both fact sheets side by side with the damage and spread charts;
Layers uses two columns.

![rail dark](console-rail-dark.jpg) ![panel dark](console-panel-dark.jpg) ![large dark](console-large-dark.jpg)
![rail light](console-rail-light.jpg) ![panel light](console-panel-light.jpg) ![large light](console-large-light.jpg)

## 2. Active indicator, 3. transitions
One indicator for the whole rail: a full-width sage pill (16 %) with a 3 px accent bar on the rail's edge, moved by
`transform` on a CSS `linear()` spring (ζ 0.72, ≈ 460 ms, 4 % overshoot). Hover: a faint sage tint; focus: a 2 px ring
outside the item. The panel slides and fades in 220 ms; Panel ↔ Large changes the width once and reveals / hides the
difference with a clip-path (no re-layout per frame); sections cross-fade in 180 ms and each keeps its own scroll.
Reduced motion: all of it instant.

![indicator gliding](nav-indicator-gliding.jpg) ![indicator](nav-indicator.jpg) ![hover nav](hover-nav.jpg) ![hover card](hover-card.jpg)

## 4. Surfaces, 5. alignment
`surface` (rail, panel, charts drawer, transport bar, plates): Forest Pine → deep pine (Morning Mist in light), soft
light from the top-left, a 1 px top highlight, a fine 5 % grain, a soft shadow, no blur. Status cards: the same forest a
little see-through, a light sheen, a 12 px backdrop blur (the only blur over the map), a 2 px hover lift with a brighter
border, sparklines with a soft glow. Grid measured in the browser (1600 × 900): rail x 8–80, panel x 88 (Panel 448,
Large 688), first status card 8 px after the console; rail, panel and cards all start at y 56 (bar 48 + 8); radii 20
(surfaces) and 16 (plates, pill). The top bar's mark is centred over the rail (x 44) and its name starts at x 88, the
panel's edge. The panel never covers the status cards: they move aside (in Large at 1600 px they wrap to two rows).

## 6. The orange line through the fire ("Wind from the west")
It is the Fire history layer's **spread path**, not the flame wall. On "Wind from the west" it matched the data (the
head 2.49 km due east of the ignition at T+1 h, downwind of the 272° wind). But its rule (a line from head to head) could
draw what the data does not show: on Chouf nearest the farthest point jumps from the east lobe to the south-west one
between hours 5 and 6, and the line crossed 3.9 km of burned ground the fire never ran over. Now:
- the head of each hour is the burned cell farthest from the ignition, read from the recorded cells (spot fires and a
  fire on the window's edge count; isochrone lines cannot be traced along the edge, which had put Akkar's head 602 m off);
- each arrow starts on the PREVIOUS hour's isochrone (its point nearest the new head), so every arrow is an advance the
  perimeters show; an hour whose head did not move a cell further out (a stall) draws no arrow;
- `scripts/viewer_truth_reference.py` now also writes the simulator's own hourly heads; `web/scripts/spread-check.mjs`
  compares them with what the viewer draws (`window.__viewer.spreadPath()`).

![spread west](spread-wind-west.jpg) ![spread chouf](spread-chouf.jpg)

## Final check (once, RTX 4050 laptop)
| Check | Result |
|---|---|
| Truth check, all 11 episodes × 20 frames | PASS: 100 % cells (truth, 3D, 2D), units within one cell, 0 console errors |
| Draw check (GPU pixels) | 0 cells wrong (burn, glow, overlay), drops and sprays 0 wrong, 0 console errors |
| Spread check, all 11 episodes | PASS: every drawn hourly head = the simulator's (0 m), no arrow pointing inward, 0 console errors (it failed 4 runs, then 1, before the two fixes above) |
| Console behaviour (browser) | `]` → Large (600 px), `[ [` → Rail; reload → the remembered size; 0 console errors |
| FPS (Chouf nearest, fire view, fps-table) | Low 89 · Medium 88 · High 35 (V6: Low 114 · Medium 88 · High 35: the card blur costs nothing measurable at Medium / High) |

## Open
- In Large at 1600 px the status cards wrap to two rows (by design: they never sit under the panel).
- Hand-crew orders truncate in the Large table ("Cut line · S…"); the full order is in the cell's tooltip.
