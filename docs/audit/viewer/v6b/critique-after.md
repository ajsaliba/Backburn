# V6b design critique: AFTER (design:design-critique, 2026-11-16)

Screens: the final screenshots in this folder (three console sizes, dark and light; nav indicator; hover states).

## Overall impression
The frame around the map now reads as one system: four floating forest surfaces on one 8 px grid, one top edge, two
radii. The console can no longer be lost, and its widest size earns its place (a real resource table and the charts).

## Before → after
| Before finding | After | Status |
|---|---|---|
| 🔴 Hiding the console left no visible way back | The rail is never hidden; chevron at its bottom, `[` `]`, size remembered (reload keeps it) | ✅ fixed |
| 🟡 One width only; roster rows truncated | Large 600 px: 4 KPIs in a row, damage chart, a 6-column unit table; Incident and Layers in two columns | ✅ fixed |
| 🟡 Gooey blob clipped, not a "you are here" signal | Sage pill (16 %) + 3 px accent bar on the rail edge, spring glide; hover tint; outside focus ring | ✅ fixed |
| 🟢 Sections swapped instantly, scroll reset | 180 ms cross-fade, scroll kept per section | ✅ fixed |
| Edges, radii, top edges inconsistent | Measured: rail x 8–80, panel 88, first card +8 px after the panel; rail, panel and cards top = 56 px; radii 20 / 16 | ✅ fixed |
| Flat fills, no depth | Glass-lite: pine gradient + top-left light + 1 px highlight + fine grain + soft shadow; blur only on the status cards | ✅ fixed |

## Remaining (minor)
| Finding | Severity | Note |
|---|---|---|
| In Large at 1600 px the status cards wrap to two rows | 🟢 Minor | By design (the panel never covers a card; they move aside). Folding to Panel restores one row. |
| A rail tooltip can sit over the open panel's text | 🟢 Minor | Hover-only, 140 ms; acceptable. |
| Large table truncates "Cut line · S…" for hand crews | 🟢 Minor | Full order in the cell's tooltip (`title`). |

## Accessibility
- Rail labels 10.5 px Inter medium, ≥ 7:1 on the pine surface; active label in Sandstone ink.
- Every nav item 56 px tall; focus ring 2 px outside the item; reduced motion turns the glide, the fades and the clip
  reveal into instant changes.
