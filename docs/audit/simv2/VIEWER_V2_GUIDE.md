# Viewer v2 guide (for Antonios)

**Written:** 2026-10-30 · **Branch to build against:** `feat/simv2-phase4` · **Spec:** `docs/audit/simv2/phase4_design.md` §4
(episode format v2) · **Decisions:** D98 (web viewer = the demo, Unreal frozen; the viewer draws only Python's recorded paths),
D102 (13 unit slots), D103 (fixed fleet: 3 helicopters · 4 engines with their crews on foot · 3 drones), D104 (escape ending),
D106 (drones follow the fire front), D107 (data in git). All in `PROJECT.md` §16.

## Goal
The viewer plays episodes from **today's simulator** (contract v2, 192 × 192 window on 384² tiles) and shows **exactly what Python
simulated**. All your visual work (roads, houses, wells, tanks, water, models) stays. What changes is where the data comes from.

## Data: comes with the repo (just `git pull`)
- **Tiles:** all 65 in `data/maps/<tile_id>/` (`meta.json` + `static.npz`), committed since 2026-10-30. Most are 384² cells
  (11.52 km); a few bank tiles are smaller (D91: `bank_04/07/14/15` 336², `bank_22` 256²). **The viewer does not read these
  directly:** Python writes the window it needs as `web/public/data/maps/<map_id>.json` (`src/env/recorder.py`, `save_map_json`),
  sized `window_cells` × `window_cells`.
- **Roads:** all 65 tiles in `data/roads/<tile_id>.json.gz` (OpenStreetMap, gzipped JSON with `crs`, origin and coverage, in the
  tile's 384² frame; the old 256²-frame caches were 1.92 km off). Python already cuts them to the window and writes them into the
  map file in episode metres (`roads`, the optional D93 field in `web/src/lib/data.ts`; `scripts/make_sample_episode.py` →
  `add_roads_to_map_file` in `src/mapprep/roads.py`). The viewer must not load the cache itself.
- **Places** (helibases, dip sites, roadside water points, stations, staging): written by Python in the episode header (`places`).
  Off-map ones have coordinates outside the window (negative or > window size).
- Attribution to show in the viewer's credits: © OpenStreetMap contributors (ODbL 1.0) · Copernicus DEM GLO-30 (© DLR e.V.,
  © Airbus Defence and Space, provided under COPERNICUS by the EU and ESA) · ESA WorldCover 2021 (CC BY 4.0).

## What is wrong today (checked 2026-10-30 against `main`)
1. Only contract v1 and 128 × 128 maps are accepted: `MAP_CELLS = 128` in `web/src/contract.ts`, the version + size checks in
   `web/src/App.tsx` (lines ~100–105: "This episode uses contract v2, the viewer expects v1" / "map is not 128×128"),
   `components/SectorGrid.tsx`, `components/Terrain.tsx` (texture size), comments in `lib/terrain.ts`.
2. The demo plays only the sim-v1 recordings in `web/public/data/runs/` (128 window, 256² tiles).
3. The viewer re-routes trucks with its own A* (`web/src/lib/tracks.ts`: `DEFAULT_ROUTING`, `MAX_ROAD_KMH = 70`). This can show
   things the simulation never did.

## What to change (checklist)
- [x] Accept `contract_version: 2` and `format_version: 2` (today's files have `contract_version` 2 and no `format_version`
      yet; it arrives with 4g). Read window size (`header.map.window_cells`, 192), cell size (30 m),
      tile size, origin (`window_origin_rc`, `origin_utm_m`, `crs`), tile id and config hash **from the episode header**.
      No hard-coded 128 or 256 anywhere (`cellIndex` = `row * window_cells + col`).
- [x] Sectors: 8 × 8, each `window_cells / 8` = 24 cells (720 m) at window 192.
- [x] Terrain + land cover from the episode's map file (192 × 192 at window 192).
- [x] Roads, helicopter bases, dip sites, roadside water points: read them from the map file / episode header. Don't compute them.
- [x] Units: draw each unit **only** from its recorded `path` per minute (straight segments at constant speed inside the minute;
      aircraft get a viewer-only altitude). **Delete the viewer's own truck routing** (A* in `lib/tracks.ts`).
- [x] Unit types (`fleet` in the header, D103): `heli` ×3, `engine` ×4, `drone` ×3. Hand-crew slots exist in the contract but are
      always absent (never in `fleet`). Python's type names: `UNIT_TYPE_NAMES` in `src/contract.py`.
- [x] **Engines with their crew on foot (D103):** the truck stays on roads; its crew walks out to cut line. Each engine frame has
      `crew` = `{x, y, on_foot, path}` while the crew is out (`null` while aboard: draw them at the truck). Draw the crew as its own
      small group with its own path; the line it cuts arrives as `line_cut` events (cells become FIREBREAK).
- [x] **Drones follow the fire front (D106):** visible scouts over the burning edge of their sector (mostly the head), going back
      for battery swaps. Nothing special in the viewer: draw their `path`; `fuel` = battery minutes. They don't change what the
      agent sees, so no "seen" overlay is needed.
- [x] Statuses: the 9 v2 names from `header.statuses` (`idle, waiting, traveling, working, refilling, refueling, retreating,
      grounded, caught`) as labels/colours. Take the list from the header, not from code: today's recorder still writes the 5 v1
      statuses (`UNIT_STATUS_NAMES` in `src/contract.py`: idle, traveling, working, refilling, grounded); the 9 come with Phase 4e.
- [x] Decision log panel: on decision minutes `frame.decision.units[]` has, for every unit, its order, whether it is new, target,
      ETA and a short reason code ("intercept", "refuel", "retreat: fire 2 cells").
- [x] **Episode ending banner** from `ending.reason`: `fire_out` · `escaped` (with `t` and `escape_cells`; D104: escape ends the
      episode, decided by a sturdier rule, several border cells burning ≥ 10 min, numbers in Phase 5) · `time_limit` (6 h).
- [x] Keep the old v1 demo episodes playable only if easy; otherwise drop them (they show a simulator we no longer have).

**Done 2026-10-30 (D108, D109, branch `feat/viewer-v2-maps`).** The viewer reads today's files and the full format v2
through one loader (`web/src/lib/episode.ts`); the v2-only fields are exercised by `web/tests/format-v2.spec.ts`, which
upgrades a committed episode to format v2 in the test. **Not done:** unit motion stays the viewer's own (truck routing,
aircraft curves and heights, parking, offsets): drawing only recorded / straight paths broke the look and was reverted
(2026-10-30, user's request); crews on foot are not drawn. The old v1 demo episodes were dropped (D108).

**Done 2026-11-03 (D122, branch `contract/v2-episode-format`).** Python writes format v2 (Phase 4g): per-minute
`path` for every unit, `crew` with the crew's walk, `reason`, `decision`, `ending`, per-fire `fires` (D121). The viewer's
truck router (A\* on the road graph, D111) and the crew-on-foot guess are deleted: trucks follow the recorded road cells
laid onto the drawn road (nearest drivable point ≤ 22 m), aircraft a Catmull-Rom curve through the recorded points, crews
their recorded walk. The smooth timing inside a minute (D111) stays; positions at every minute are the file's. Several
fires: a label per fire + a Fires list. Demo data re-recorded.

## How to check it is right
1. Load one new episode. Python: `uv run python scripts/make_sample_episode.py --policy nearest --seed 7 --tile bank_28` writes
   `web/public/data/runs/<run>.json.gz` + `maps/<map_id>.json` + `runs/index.json`. Until Phase 4g it writes the current format
   (contract v2, window 192, 5 statuses, no `crew`, no `decision`); the full v2 fields come with 4g. `--fleet 3,4,0,3` gives the
   fixed fleet before 4d makes it the default.
2. Compare a few unit positions at given minutes with the episode file: they must match exactly.
3. Trucks must stay on the drawn roads: true in the simulation since Phase 4d (D119, 0 off-road minutes in the audit).
   Since 4d engine frames carry `crew` = `{x, y, on_foot}` (no `path` yet, 4g) and the header lists `statuses`
   (8 names since 4e: the v1 five + `waiting`, `refueling`, `caught`).
4. No console errors; FPS on the NVIDIA GPU is fine to check at the end.

## Rules
- Work on your own branch (e.g. `feat/viewer-v2`, from `main` or from `feat/simv2-phase4` for the data + spec), PR into `main`,
  "Create a merge commit". Nobody pushes to `main` directly. CI must be green.
- The viewer never simulates: no fire spread, no unit decisions, no routing.
- Log your decisions in `PROJECT.md` §16 and a line in `docs/log/WORKLOG.md`.
