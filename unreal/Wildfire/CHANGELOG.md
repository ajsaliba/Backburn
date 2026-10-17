# Changelog — Unreal wildfire simulator

Newest first. Decision ids (Dxx) refer to [`docs/DECISIONS.md`](docs/DECISIONS.md); all are **proposed** until
both teammates agree, then copied to the course repo's `PROJECT.md` §16. Nothing here changes contract v1.

## 2026-10-17 (evening) — view pass: the world beyond the tile, night, camera

Physics, observation, reward and the 16 automation tests are unchanged (all still pass).

* **Hills beyond the tile reach 12 km (was 6 km)** and units, markers and the camera stand on that drawn surface
  (`FWildfireViewFrame::SurfaceZ`). Before, helicopters flying to the helibase or a dip site (5–25 km out) crossed a
  void or flew through hills. (D53)
* **Natural ground out there:** a maquis / garrigue / limestone mosaic (125 m grid) replaces the flat sand colour,
  and the terrain material adds shrub-clump and rock detail (60, 26, 11 m) that fades out 4 km from the camera. (D53)
* **Night is visible.** Auto-exposure range set on the command camera (EV100 −3 … 16) with a −2 EV night bias that
  follows daylight. Before, the template level's post-process volume clamped exposure and the night view was black. (D54)
* **Sharp camera:** no motion blur; following a unit locks the camera on it (no lag), at most 400 m away; new
  `-WildfireFollow=1..6` start switch. (D55)
* **Performance:** bushes cast no shadows; the virtual-shadow-map overflow message is hidden. (D56)
* **Tools:** `Tools/build_assets.py` now updates existing assets in place, so it can be re-run (it failed on the
  second run before). `-WildfireShots` runs ignore keyboard and mouse, so automated visual checks are repeatable. (D57)
* **Docs:** README rewritten as a full setup and run guide (every switch); this changelog; decisions D53–D57.
* **Copy on GitHub:** the source is copied into the course repo at `unreal/Wildfire/` (no build output, no tile
  binaries: they are regenerated from the repo's `data/maps`).

## 2026-10-17 — `48613f6` crew safety, bridge fix, view quality

* Crews: per-minute 30-min arrival field, time-aware truck routing, safety zones in the black, safe line walks:
  1 crew caught in 200 crew-episodes (an ember on the truck). (D48, D49)
* Bridge: the connection thread is deleted before its socket (access violation on reconnect fixed);
  10 parallel envs = 854 decisions/s aggregate.
* View: fire glow follows daylight (MPC `FireGlow`), blended land-cover colours, 6 km skirt, no depth of field,
  SunPosition elevation +180° fix. (D50–D52)

## 2026-10-17 — `0ba9f97` the Unreal viewer

* Terrain, instanced vegetation that burns, pooled flames/smoke/fire lights, AB 212 / 4×4 engine / quadcopter,
  orbit camera, Slate HUD, real sun position; materials and level built by `Tools/build_assets.py`. (D44–D47)
* Crew safety (LCES) first version; 5 real tiles exported with splits from the course repo's `configs/tiles.yaml`.

## 2026-10-17 — `a91dec9` the simulation module

* `WildfireSim`: Rothermel fire grid (exact per-cell coefficients), unit scripts, Gymnasium-style env with the
  contract-v1 observation / action / reward, baselines 1–5, localhost TCP bridge for Python, episode recorder,
  training and evaluation commandlets, 15 automation tests (Anderson 1982 within 9.6 %, crown 27.7 m/min,
  helicopter cycle 4.00 min). (D30–D43)

## 2026-10-17 — `a5a0c84` project created

* Simulation Blank template from the UE 5.8 project browser.
