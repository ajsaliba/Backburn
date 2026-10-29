# Phase 4b: real geography in the simulator (D101, proposed)

**Date:** 2026-10-30 · **Branch:** `feat/simv2-phase4` · **Design:** `phase4_design.md` §1–2 (D100, accepted)
**Machine:** i7-13650HX + RTX 4050 laptop, AC · **config_hash** `084ed190e279`

## 1. What changed
- **Road caches with a frame check** (`src/mapprep/roads.py`). A cache records CRS, origin and the area it covers;
  it serves a tile only if it covers the tile in the same CRS (polylines translated exactly), otherwise it is
  downloaded again. Gzipped (`data/roads/<tile>.json.gz`). The old caches were in the 256² frame (1,920 m off) and
  stopped short of the 384² ring; all six in use were refetched (held-out tiles + `bank_28`).
- **Road layer** `TileMap.road_class` (0 none · 1 major · 2 minor · 3 track · 4 path), rasterised per tile when the
  env loads tiles (0.04 s per tile), cropped and turned with the window.
- **Road graph** (`src/units/roadgraph.py`): drivable cells (major/minor/track), 8-neighbour steps, class speeds
  40 / 25 / 15 km/h (🔴), blocked (burning) cells cut. Engines start using it in 4d.
- **Real places** (`src/mapprep/places.py`, real tiles only, `scenario.real_geography.enabled`):
  - helibase = nearest of Beirut / Rayak / Hamat / Kleyate Air Base, off-map at the true bearing and distance;
  - dip sites = window water holding a 3 × 3 all-water block, plus the sea (nearest OSM coastline vertex),
    Lake Qaraoun (near shore) and Chabrouh;
  - crew water points on the nearest drivable road cell within 30 m (the viewer's D95 rule, now in Python).
- Synthetic maps and `real_geography.enabled: false` keep the old random rules.

## 2. Main test (design §5): frame check + per-tile table
- `tests/test_geography.py` (18 tests): an old-frame cache is translated exactly (+1,920 m, +1,920 m); a cache that
  does not cover the tile, has unknown coverage at another origin, or another CRS is rejected; **all 5 committed
  tiles pass the frame check**; rasterising, road-graph times and blocked roads, roadside points, dip size rule,
  nearest base (Bentael → Hamat, Chouf → Beirut), off-map places turn with the map, env switch on/off.
- Full suite: **292 passed · 13 skipped (C++ parity) · 3 strict xfail · 0 failed**; ruff clean; contract sync OK.

**Per-tile table** (`experiments/20261030-0007_phase4b_geography`; W 192 window at the tile centre; reach = cells
within hose reach (3 cells) of a road cell reached in ≤ 30 min from the Civil Defense station):

| Tile | Split | Helibase (km) | Nearest dip (km) | Drivable road cells % | Served by road ≤ 30 min % |
|---|---|---|---|---|---|
| akkar_01 | train | Kleyate (23.9) | sea (25.5) | 19.5 | 68.2 |
| bank_28 | train | Rayak (14.5) | Chabrouh (27.9) | 18.7 | 69.3 |
| bentael_01 | val | Hamat (17.0) | sea (4.2) | 27.6 | 78.6 |
| chouf_01 | train | Beirut (20.2) | Qaraoun (12.1) | 23.6 | 56.7 |
| damour_test | test | Beirut (11.8) | sea (3.3) | 20.5 | 48.7 |
| horsh_ehden_test | test | Hamat (25.6) | sea (17.9) | 12.8 | 42.3 |

All 65 tiles (helibase and dip need no roads): helibase 3.7 / **33.7** / 82.4 km (min / median / max; Beirut 24,
Rayak 22, Kleyate 13, Hamat 6); nearest dip 0.5 / **17.7** / 60.0 km (sea 36, Chabrouh 15, Qaraoun 10, window water 4).
**18 bank tiles have no dip site within 30 km** (up to 60 km). The road columns of the other 59 bank tiles need their
road caches (not downloaded yet, see §4).

## 3. Effect on the baselines (val, 60 fires; `experiments/20261030-0011_eval_val_enabledtrue`, `…0012_…false`)

| Real geography | Nearest-flames escape | Paired value lost vs do-nothing | Burned ha saved | Nearest better (return) |
|---|---|---|---|---|
| off (old random base/dip) | 33 % | −529 [−950, −93] | 29.1 | 77 % |
| **on** | 35 % | −125 [−510, +294] | 12.4 | **62 %** |

Real bases and dips are farther than the old random ones on most fires (Chouf: Qaraoun 12 km, Beirut 20 km), so the
helicopters drop less often and the scripted response saves less. Acceptance at W 192 (`experiments/20261030-0009_acceptance_W192`,
PPO and tests rows skipped): physics rows unchanged; escape rates 40 % / 35 % PASS; **"nearest beats do-nothing
≥ 70 %" now FAILS (62 %)**; train vs val still FAIL (68 / 40 %); 1 env 57.1 dec/s. Do-nothing moves slightly
(value lost 2,508 vs 2,558) because the old rule drew a random dip bearing from the episode's random stream.

## 4. Decisions for the team
1. **D101** (proposed): accept the real geography as built.
2. **The 70 % row:** the units are now realistically far from water and bases. Options: (a) keep and treat it as
   Phase 5 calibration (engines on roads in 4d will change it again); (b) add smaller reservoirs / hill lakes to the
   dip list (the 18 tiles beyond 30 km suggest our list is short), with sources. Recommendation: (b) for the dip list
   with sourced sites, then (a).
3. **Bank-tile road caches:** 59 tiles left; Overpass took 1–9 min per tile (≈ 0.4 MB gz each, ~25 MB total, well
   under 1 GB) → **likely 1–3 h**, over the 10-minute rule. Needed before 4d (engines drive on roads; without a
   cache a training tile has no road layer). OK to run it in the background?

## 5. Not in 4b (next steps)
Engines on roads, hand crews walking (4d) · unit types / 13 slots (4c) · REFUELING label (4e) · episode format v2
`places` header (4g, `env.places` already holds the data).
