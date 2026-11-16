# V6b design critique: BEFORE (design:design-critique, 2026-11-16)

Screens: Chouf nearest T+1:40 (dark, Command panel open), the same with the nav retracted (`?nav=0`), Wind from the west T+1:00 (rail only).
Context: an operator watching a wildfire replay for minutes at a time (sovereign posture), on a 1600 × 900 laptop.

## Overall impression
The forest palette works and the fire owns the orange. Two things break trust in the frame around the map: collapsing
the console removes it completely with no visible way back, and the plates around the map do not share one grid
(rail flush to the window, panel flush to the rail, cards floating 12 px away, different corner radii).

## Usability
| Finding | Severity | Recommendation |
|---|---|---|
| "Hide the console" leaves no visible control (the handle is not on screen in `retracted.jpg`): the user must reload (H3 user control, H1 visibility) | 🔴 Critical | Never hide the rail: three sizes Rail 72 · Panel 360 · Large 600, a chevron always at the bottom of the rail, keys `[` `]`, size remembered |
| Only one panel width: the Command roster truncates its rows ("Drop · sector 36 · …") and the incident sheet has no room for its charts (H8, Fitts) | 🟡 Moderate | A Large size (~600 px) with more columns in the unit list and the charts in the Incident panel |
| Active nav item is a gooey blob clipped by the rail's padding; at rest it reads as a filled button, not as "you are here" (H1, Jakob) | 🟡 Moderate | A full-width soft pill (sage 14 %) + a 3 px accent bar on the left, gliding between items with a spring; hover a faint tint; a visible focus ring |
| Switching sections swaps content instantly and resets the scroll position (H6 recognition) | 🟢 Minor | Cross-fade the sections; keep the scroll position per tab |

## Visual hierarchy
- **What draws the eye first**: the fire and the big status numbers: correct.
- **Reading flow**: top bar → cards → map works, but the panel's flat dark block competes with the map as a second "page".
- **Emphasis**: the rail, panel, drawer and plates are flat fills with no depth cue, so the console reads as a hole in the scene rather than a surface above it.

## Consistency
| Element | Issue | Recommendation |
|---|---|---|
| Edges | rail and panel flush to the window and the top bar; cards at 12 px; view bar 12 px; the right plates 12 px | One 8 px grid: every surface 8 px from the window, 8 px between surfaces |
| Radii | cards 20, map tools 20, view bar 12, panel 0, rail 0, tooltips 8 | 20 for surfaces (rail, panel, cards, drawer), 16 for plates and the active pill, 12 for controls |
| Top edges | the panel starts under the top bar, the cards 8 px lower | Rail, panel and cards share one top edge (`bar + 8`) |
| Surfaces | flat `--bg` fill on the console, `--overlay` on the plates | One "glass-lite" surface: Pine → darker pine gradient, 1 px top highlight, subtle grain, soft shadow; blur only on the small status cards |

## Accessibility
- **Color contrast**: body text on `--bg` passes (≥ 7:1); the rail labels at 11 px in `--muted` pass AA.
- **Touch targets**: nav items 56 px high: good; the retract chevron 36 px: fine, but it vanishes.
- **Focus**: nav focus ring is inset and covered by the blob: make it an outside ring.

## What works well
- Orange only for fire and danger; the status numbers are big, tabular and calm.
- Panels open over the map without resizing the canvas.

## Priority recommendations
1. **Three console sizes, never hidden** (bug fix): it is the only way back today.
2. **One 8 px grid + one surface recipe**: rail, panel, cards and drawer share edges, gaps and radii.
3. **A clear "you are here" indicator** with a spring glide, and cross-faded sections that keep their scroll.
