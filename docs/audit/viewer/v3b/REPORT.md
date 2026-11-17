# V3b: real models, the helibase (2026-11-15)

Branch `viewer/v3-motion` (after V3, `801d5d3`). Decision: D192 (🟡 proposed, `PROJECT.md` §16). Machine: i7-13650HX
laptop, RTX 4050. Viewer only: no `src/`, `configs/` or contract change.

## What was asked and what was done

| Item | Done | How |
|---|---|---|
| Rules: vetted GLB models allowed; debug tools dev-only | ✅ | `web/CLAUDE.md` Rules + the viewer-dev skill: a model file is allowed when its licence lets the file sit in the repo (CC0, or CC BY 4.0 with the credit line), true size, low-poly, with a row in `web/ASSETS.md` (credit + every change made in code). `?dist=`, `crews()`, `events()` and the new `heliSpeeds()` exist only in the dev server or a `VITE_VIEWER_DEBUG=1` build (`lib/debug.ts`); the truth / draw / scene checks use only probe calls every build has |
| Firefighters: Polyfork firefighter, walk / work / idle synced to the record, single file + hose kept | ✅ | `firefighter-b13b36` (31 bones, clips Idle, Walk, Run). **Walk** is set from the metres each figure has walked along the recorded walk (1.4 m per cycle): no sliding at 16×, still when paused. **The file has no work clip**: work is a pose added in code on six bones: **digging** (bent over, tool lifted slowly, chopped down, the crew out of step) when the minute's recorded reason is `cut_line`; **hose** (two figures holding it in front; the others wait) on `spray` / `hose`; **idle** otherwise. Single file, hose along the walk, shelters, alarms: unchanged. Engine crews in the tan coat (Civil Defence), hand crews repainted olive (army) |
| Crew vehicle: realistic Lebanese crew carrier, crews in and out at the back | ✅ | Polyfork **military cargo truck** (`military-cargo-truck-652f66`, ×1.08 = 6.6 m, a 2½-ton army truck, olive). Chosen over the pickups (`ranger-pickup-truck-97057d`, `pickup-truck-a34bf2`): a hand crew is ~20 people (D140), a crew-cab pickup seats 5; an open cargo bed carries them and shows them climbing in and out (🔴 look: an army-style truck, as asked). Six wheels turn with the distance driven, the front pair steers. Near the truck (7 m) each firefighter is drawn on the line from the **tailgate** (the engine: its rear step) to its recorded point |
| Helicopter: Polyfork helicopter, rotors turning, bucket kept; side-by-side ours vs Polyfork | ✅ | `helicopter-9d1986` ×1.13 = a Bell 212 / Huey II fuselage (12.9 m, 4.4 m tall; `configs/units.yaml` says "Huey II / AB 212"); its rotor is a light helicopter's (8 m), so the rotor alone is scaled to the real 14.6 m, the tail rotor to 2.6 m. Lebanese Air Force olive / sand instead of the civil blue. Rotor and tail rotor turn (blur disc when fast), nav lights, beacon, strobe. Bucket, line and pendulum unchanged. Pictures below |
| Speed check (read-only) | ✅ | Below. Nothing in the simulator changed |
| Helibase: hardstand, 3 marked pads, hangar, fuel bowser, windsock, water tank, access road, lights; one helicopter per pad into the wind, taking off / landing on its pad; no overlaps | ✅ (road: not connected) | Concrete hardstand on the levelled ground, turned to the episode's first-minute wind. Three 15 m landing decks (`rooftop-helipad-deck-24e53c`, flattened) with the pad marking (`helipad-marking-decal-e697dd`: the file is one quarter, four mirrored copies make it) and 12 green edge lights each, in a row **across the wind, 22 m apart** (rotor 14.6 m + 7.4 m). The middle deck is on the recorded base point, so a parked helicopter is ≤ 22 m from its record (truth check rule: one cell). Each helicopter has its own deck: drawn on it within 80 m of the base, faded out by 600 m, and it turns into the wind in the last 30 m of the descent (pedal turn) and back on the climb. Behind the row (downwind, out of the take-off path): hangar (`vehicle-depot-hangar-6adb80`, 26 × 26 × 10.6 m), fuel bowser (`water-bowser-f6768c` painted white: Polyfork has no fuel tanker), steel water tank (built here); beside it the windsock (`windsock-d5df79`, turns to the recorded wind) and the weather mast; two floodlight masts (`floodlight-mast-4482be`). **Access road**: 6 m, out of the back of the hardstand. Every helibase is 8–30 km outside the episode window and the map's roads stop at the window, so it **cannot be joined to the recorded network**; it ends in the open (`DATA_REQUESTS.md` #7) |

## Skills used
| Skill | Where |
|---|---|
| `emil-design-eng` | every motion still answers a recorded state: walk ↔ metres walked, dig ↔ `cut_line`, hose ↔ `spray` / `hose`, pedal turn ↔ the last 30 m of a recorded landing; work rhythm on playback time (still when paused), no decorative motion |
| `improve-animations` | audit of the new rig: the Walk clip carried the hips forward (the figure would drift off the record) → removed in the clip; a skinned mesh re-posed every frame while paused → skipped when nothing changed; bucket pendulum and file timing kept |
| `animation-performance` | one draw call per figure (nine skinned parts merged), geometries shared, poses not updated beyond 700 m or while nothing changes, no allocation per frame (shared Euler / quaternion) |
| `frontend-design` + `impeccable` | the helibase as a composed place (row across the wind, support area downwind, lights), the paint choices (Lebanese Air Force, army olive, Civil Defence tan); no HUD change in this batch |
| `realism-audit` | the helicopter speed check (drawn track vs config vs a real Bell 212), true sizes (Bell 212, army truck), pad spacing vs the rotor |
| `webapp-testing` | the final check pass only (truth, draw, scene, fps, screenshots) |

## Helicopter: ours vs Polyfork

| | Ours (primitives, V3) | Polyfork (V3b) |
|---|---|---|
| mid (90 m) | ![](heli-ours-mid.jpg) | ![](heli-polyfork-mid.jpg) |
| close (28 m) | ![](heli-ours-close.jpg) | ![](heli-polyfork-close.jpg) |

Same frame (Chouf minute 40, Heli 2 on its way to a drop at 150 m). Ours was a yellow lathe-turned body with a 14 m
four-blade rotor; the Polyfork airframe has a real cabin, doors, windows, engine deck and skids, in the Lebanese Air
Force's two-tone. Both carry the same bucket on the same line.

## Speed check (read-only, Chouf + Akkar demo episodes, 6 helicopters)

Drawn speed = the viewer's track over 6 sim-seconds, phases from the drawn height and the recorded status
(`window.__viewer.heliSpeeds()`, debug builds).

| Phase | Drawn median | Drawn p90 | Config (`configs/units.yaml`) | Real reference |
|---|---|---|---|---|
| Cruise (> 80 m above ground, level) | 75 km/h (many slow loiters at height in this class) | 126 km/h | `speed_km_per_min: 2.0` = **120 km/h** 🔴 ("≈120 km/h loaded cruise, check Huey II spec") | Bell 212 cruise **100 kt = 186 km/h**, Vne 120 kt = 223 km/h ([Bell 212](https://wikipedia.com/wiki/Bell_212), from the BHT-212IFR-FM-1 flight manual). With a slung bucket the bucket's own airspeed limit applies (Bambi Bucket manual; the number was not found in the sources read) |
| Climb | 120 km/h, **5.1 m/s** up | 134 km/h | — (viewer climb cap 7.5 m/s, `tracks.ts`) | not checked |
| Descent | 120 km/h | 130 km/h | — | — |
| Drop hover | **0 km/h** | 43 km/h (entry / exit) | `drop_min: 0.5` → **101 of 101** drops hover 0.50 min | — |
| Dip hover (refilling) | **0 km/h** | 0 km/h | `fill_min: 1.5` → recorded refill runs of **1 min (46)** and **2 min (54)** (1-minute steps) | — |
| Recorded travel (`path`, status traveling) | **120 km/h** (Chouf), 98–105 km/h (Akkar, turns) | 120 km/h | 120 km/h | — |

Findings (report only, nothing changed):
- The simulator flies exactly its configured 120 km/h. That is about 65 % of a Bell 212's clean cruise (186 km/h); as
  the config's own comment says, it stands for a loaded flight with a bucket and needs the Huey II / bucket figure to be
  confirmed (🔴).
- The **drawn** speed has short spikes to ~300 km/h (max 322 km/h in climb, 304 km/h in cruise): the viewer's timing
  catches up after a hold or a sharp turn inside one minute. The record itself never exceeds 120 km/h. Worth a later
  viewer fix (cap the drawn speed, spread the catch-up over more of the minute); not changed here (report only).
- Drop and dip hovers are still (0 km/h) for their recorded time.

## Check (one pass at the end)
- Truth check (3 fires × 20 frames × 3 views): **100 %** of cells; units **200 / 200** within 1 cell per fire (largest
  **22 m**: the parked helicopters on their decks, and the aircraft side by side); 0 console errors: **PASS**.
- Draw check (5 fires): **0** cells wrong; drops hover **0.5 min**, move 0 m; jets leave the recorded nozzle (0 m) and
  land ≤ **2.1 m** from the recorded cell; 0 console errors: **PASS**.
- Scene check (Chouf, Qaraoun): **0** overlapping houses; **0** overlaps among the site models (Chouf: 86, the helibase's
  decks, hangar, bowser, tank, windsock, weather mast and floodlights included); burned cells: 0 leaves, 0 roofs; each
  parked rotor (14.6 m) lies inside its 15 m deck: **PASS**.
- Crews (debug probe `crews()`): the drawn lead is on the recorded walk (0.0 m) away from the truck; within 7 m of the
  truck it is on the tailgate line (≤ 6.3 m from the record).
- FPS (RTX 4050 laptop, Chouf minute 100, fire view, 2026-11-16): **Medium 51–58**, Low 66–67, High 19, 2D 66–67, truth
  view 52, truth inset 56, heat 53, paths + sectors 55. (V3: Medium 35–36.) The first Medium sample of a fresh browser
  read 1 fps (shader compile, as in V3); the table was re-run after a warm-up page.
- Screenshots on High; the side-by-side helicopter frames are the same deep link before / after.

## Screenshots
- `crew-walking.jpg`: Akkar minute 128.7, hand crew 2 (army) walks in single file from its truck; hand crew 3's crew on
  its line strip.
- `crew-hose.jpg`: Chouf minute 29, Engine 1's crew beside the truck facing its target on the hose.
- `crew-truck.jpg`: Akkar minute 129, the army truck and its crew on the cut line.
- `helibase.jpg`: Beirut Air Base (Chouf episode), three helicopters each on its deck facing into the wind, hangar,
  water tank, fuel bowser, windsock, weather mast, floodlights.
- `heli-*-mid.jpg`, `heli-*-close.jpg`: the side-by-side above. `drop.jpg`: Heli 1 at its drop (Chouf minute 46).

## Open
- The access road is not joined to any road: no recorded road reaches the helibase (`DATA_REQUESTS.md` #7).
- Work poses are made in code (no work clip in the file); a Blender pass could add real dig / hose clips.
- Drawn helicopter speed spikes (above).
- `review-animations` can only be started by the user (`/review-animations`).
