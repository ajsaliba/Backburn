# V2 audit, Part 2: viewer (2026-11-15)

Branch `viewer/v2c-terrain` (`fix/water-smoulder` merged in, `5fde22c`). Machine: i7-13650HX laptop, RTX 4050.
Decisions: D188, D189, D190 (all 🟡 proposed, `PROJECT.md` §16).

## What was asked and what was done

| Item | Done | Commit |
|---|---|---|
| Merge the water fix, re-record the 5 demo fires (nearest) | ✅ | `5fde22c`, `715d35f` |
| 1. Data → drawing audit: every cell, drop and jet drawn where and when the episode records it | ✅ GPU draw check, 0 cells wrong | `8dff6fe`, `00cd7ad` |
| 2. Trees: zoom-out blur, forest +20–30 % | ✅ haze starts beyond the point looked at; +25 % trees, full models to 600 / 900 m | `00cd7ad` |
| 3. Houses burn and blacken with their cell; put-out houses roofless; site spacing | ✅ scene check | `dbb42ac` |
| 4. Tile names, profiles, picker grouped by region and type | ✅ 65/65 named | `aa9914e` |
| Charbel's notes b–d | ✅ b, c fixed; d measured | this commit |

## 1. Drawing = data (D188)
`web/scripts/draw-check.mjs` renders the terrain from straight above with the real shader in check mode and compares
each cell's core with the episode, at whole frames and half-way between frames:
burn, glow and overlay wrong = **0** on all 5 fires; drops hover 0.5 min (`drop_min`) over the point (456 drops);
jets leave the recorded nozzle and land within 2.1 m of the recorded cell (216 sampled).
The smooth front is kept (squares were tried and rejected) but bounded to ±1.5 min of each cell's own minutes.

## 2–3. Trees and houses
- Zoom-out blur: the haze started 6–14 km from the camera, so zoomed out it washed the whole map. It now starts just
  beyond the point looked at.
- Forest 30 trees per full-canopy cell (was 24); full models to 600 m (Medium) / 900 m (High).
- fps, Chouf replay: Medium 65 (≥ 60 kept), High 20, Low 95. Before Part 2: 87 / 34 / 113.
- Put-out houses roofless and blackened; walls blacken exactly when their cell burns (scene check counts early / late).
- Station kept 22 m from every water-point tank (a tank stood inside it on Chouf and Akkar); hydrants beside their tank.

## 4. Tile names (D189)
`scripts/tile_profiles.py` (OpenStreetMap, ODbL): nearest place, caza (admin_level 5), governorate (level 4), land
cover %, elevation range, villages, type. All 65 tiles named. The viewer's Live panel lists the 63 train + val tiles
grouped by governorate · type; the 2 test tiles are never listed. Metadata only: the do-nothing hash is unchanged
(`e872e73c…`, bentael_01 s7, bank_28 s13, chouf_01 s13, hour 10).

| Type (🔴 rules) | train | val | test |
|---|---|---|---|
| farmland + scrub | 35 | 0 | 0 |
| forest + villages | 22 | 1 | 1 |
| reserve / forest | 5 | 0 | 1 |

bank_38's centre falls in Syria (Qudsaiya, Rif Dimashq) according to OSM; kept as found.

![tile picker](tile-picker.png)

## Charbel's notes (D190)
- **(b) station road:** the station now faces a drivable road (it could snap to a footpath, or slide past a road's
  end). Road ends less than 20 m 🔴 short of another drivable road are joined (Chouf 46, Bentael 89; 2–3 % of ends):
  there the simulator's 30 m road raster is continuous and its trucks drive through. Gaps of 20–60 m are mostly real
  dead ends and stay.
- **(c) floating station:** each station stands on a levelled pad (20 m 🔴), like the helibase.
- **(d) ash first, trees later: the simulator, not the viewer.** Chouf: 217 interior cells (178 tree) ignite a
  median 32 min (p90 100, max 221) after a neighbour has burned out; Bentael 60 (41 tree, median 42 min); Akkar 16.
  Grass runs, burns out and turns to ash; the slower timber cell catches later. The viewer draws both on their
  recorded minutes (draw check). Whether this is physics to keep is a team decision.
- **(e) flat orange square:** not found (no lone burning cell in the 3 demo fires, no orange site model). Needs the
  link of the frame (`?run=…&t=…`).
- **(a) fire edges:** later phase, as agreed.
- **Houses the fire goes around (asked last): the simulator, not the viewer.** House cells are built-up land cover,
  village fuel FM8 (burnable, low spread, D6). Built-up cells with at least 5 of their 8 neighbours burned: Chouf 25,
  none of them ever ignites in 6 h (3 were wetted); Akkar 84 never ignite, 9 do (median 6 min after the first
  neighbour). The grass around burns out before the slow village front crosses the cell: the same mechanism as (d).
  The viewer blackens a house exactly when its cell burns (scene check: 0 early, 0 late). Whether villages should
  burn more (embers on houses, a faster village fuel) is a physics decision for the team.
- **Every change applies to every tile and episode:** viewer code reads any map; recorded episodes only change when
  re-recorded. The 4 do-nothing demo fires still dated from before the water fix: re-recorded now (same tile, seed,
  hour). The two synthetic direction checks are left as recorded (D183 changes when cells burn out, not the direction
  measured; `scripts/realism_audit.py direction` re-records them).

## Checks after the last change
Same build, RTX 4050:
- truth check: 100 % of cells (3 fires × 20 frames × 3 views), units within 1 cell, 0 console errors: PASS
- draw check: 0 cells wrong on 5 fires, drops hover 0.5 min, jets land within 1.1 m: PASS
- scene check: 0 overlapping houses, 0 leaves on burned cells, 0 walls blackened early or late, 0 site overlaps: PASS
- **fps: not judged, for later.** Medium 49, Low 105, High 15; the pre-Part-2 build measured right after it: Medium 53
  (87 this morning). The laptop had been under load for hours without a restart, so both are low; re-measure both
  builds after a restart.
