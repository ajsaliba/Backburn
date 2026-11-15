# V3: unit motion (2026-11-15)

Branch `viewer/v3-motion` (from `integration/batch2-2026-11-15`). Plan: `docs/audit/viewer/VIEWER_PLAN_2026-11-14.md` §V3.
Decision: D191 (🟡 proposed, `PROJECT.md` §16). Machine: i7-13650HX laptop, RTX 4050. Viewer only: no `src/`, `configs/`
or contract change.

## What was asked and what was done

| Item | Done | How |
|---|---|---|
| Helicopters: recorded path, climb/descend, dip, hover `drop_min` over the drop cell with water only then, rotor, bank | ✅ (path, altitude, dip, hover, rotor and bank were already there from V1/V2; checked again) | new: the **bucket on a damped pendulum** (lags on acceleration, trails behind when empty, hangs almost plumb when full from the recorded `water`, settles during the hover) |
| Engines: road path, heading along the road, park at the record, pitch/roll with the terrain | ✅ (already there) | unchanged; truth check: 200/200 records within 1 cell |
| Crews: get off, walk the recorded path, hose truck → nozzle, LINE strip growing cell by cell, RETREAT and CAUGHT | ✅ | **single file** on the recorded walk (lead exactly on the record, others behind on the same walk, step off one by one, close up to board, legs by metres walked); a crew recorded at the truck stands in a row beside it facing its target; **hose laid along the walked path**; **fire line** strip through each recorded cut cell, joined to its neighbours, growing to the recorded minute; **CAUGHT** = red beating ring at the truck and at the crew, fire shelters, red label, "Caught by the fire" in the card; **RETREAT** = amber ring + chevron + label |
| Hand crews | ✅ (fix) | were drawn as fire engines; now an olive crew carrier (no tank, no reel), 8 of ~20 people drawn |
| Drones: model + recorded path + target | ✅ code, ⚠ nothing to show | the recorded `target` is marked for drones and for the followed unit; **every demo episode has the drones off** (truth check: 180 drone records hidden), so no drone is on screen in this batch |
| Smooth between frames, never off the recorded path | ✅ | all new motion reads the recorded walk / path; truth check unchanged |
| Click a unit: order, status, reason code, path, follow camera | ✅ | unit card: order, status (caught / retreat in their colours), **Doing** = the recorded reason in words, telemetry, distance to the recorded target ("To sector" when none), **activity strip over the episode** with the playhead; route line + follow camera were there |

Also: `?dist=<m>` deep link for the follow distance (close-ups); `window.__viewer.crews()` and `.events()` in the probe.

## Skills used
| Skill | Where |
|---|---|
| `emil-design-eng` | every new motion answers a recorded state, none decorative; sim time, not wall time (scrub-safe); the card opens without animation (used many times) |
| `animation-performance` | pendulum integrated once per episode; fire line = one mesh per layer with a per-vertex reveal + one uniform (nothing rebuilt per frame); no React state or allocation per frame |
| `choreograph` | crew timeline: lead on the record, support figures overlap behind it with shrinking gaps (2.4 / 2.1 / 1.8 m), hose carried by the lead, truck static; boarding closes the file |
| `improve-animations` | audit of the unit motion: legs on the wall clock slid at 16× (fixed: stride from metres walked); caught beat ignored reduced motion (fixed) |
| `frontend-design` + `impeccable` | unit card (Operate mode, existing tokens, no nested cards, no eyebrow labels, tabular figures, legend only for the activities present); `impeccable context` launcher missing, project rules read directly |
| `webapp-testing` | final check only (truth, draw, screenshots, clip, fps) |
| `review-animations` | **not run**: it can only be started by the user (`/review-animations`) |

## Check (one pass at the end)
- Truth check (3 fires × 20 frames × 3 views): **100 %** of cells; units **200/200** within 1 cell per fire (largest 22 m,
  the aircraft side-by-side spread); 0 console errors: **PASS**.
- Draw check (5 fires): **0** cells wrong; drops hover **0.5 min**, move 0 m; jets leave the recorded nozzle (0 m) and land
  ≤ **2.1 m** from the recorded cell; 0 console errors: **PASS**.
- Crews (probe `crews()`): the drawn lead firefighter is the recorded crew point (Chouf minutes 28–30: 0 m for the crews
  standing, the walking ones on their recorded walk).
- FPS (RTX 4050, Chouf minute 100, fire view): **Medium 35–36**, Low 91, High 19, 2D 91, truth view 52, truth inset 59,
  heat 39, paths + sectors 26. The first Medium sample of a fresh browser read 1 fps (shader compile at start, gone on the
  next two runs). ≥ 30 asked: kept; the plan's 45 is not met (Part 2 measured Medium 49 on the same unrested laptop).
- Screenshots: `1-heli-bucket.jpg` (Heli 2 at 150 m, bucket on its line, card "Intercept"), `2-engine-crew-hose.jpg`
  (Engine 1 spraying from the road, crew beside the truck facing the target), `3-hand-crew-line.jpg` (Akkar: the line
  through two cut cells, a hand crew walking in single file from its carrier), `4-caught.jpg` (Akkar minute 112: the
  red ring on the caught crew, shelters under the burning canopy).
- Clip: 25 s, Heli 1 approaching and hovering for its drop (Chouf minute 45 →), recorded with Playwright (WebM 5 MB, kept
  out of git; not reviewed by eye).

## Open
- **3D models**: the plan lists polyfork.dev. Checked after the build (not used): free GLB under CC BY 4.0 (credit +
  changes stated) or their own licence; helicopter (generic utility, 4.4k tris, rigged rotors), fire engine (city
  pumper, 3.4k tris), **firefighter (3.9k tris, rigged, 3 animation clips)**, fire station; no crew carrier; the drone is
  a sci-fi "companion". Compression not stated. `web/CLAUDE.md` says units are built from primitives: changing that is
  the team's decision (see the report to Charbel).
- Drones: need an episode with drones on to show path and target (or a marked fixture).
- Caught crews deploy shelters where the record puts them, often under the canopy: seen from above only by the ring.
- `review-animations` pass by the user.
