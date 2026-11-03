# Python simulator v2.0.0-alpha.3: SIM-V2 Phase 4a-4c (real geography, four unit types, 13 slots)

**Tag:** `python-sim-v2.0.0-alpha.3`, planned on the merge commit of the release PR into `main` (`4683d75`, #31), which brings in `feat/simv2-phase4`. **Not created yet** (checked 2026-11-03); until it is, `LATEST` stays `python-sim-v2.0.0-alpha.2` ·
**Date:** 2026-10-30 · **Track:** Python simulator · **`sim_version`:** still 1 · **`config_hash`:** `2d7e4bfa5d95` (W 192)

An *alpha* of sim-v2: the geography and the fleet changed, sim-v2 is not frozen (freeze Nov 1–2, at the latest Nov 6).
Results are told apart by `config_hash`.

## Changes since v2.0.0-alpha.2
**Speed step + 384² tiles** (already on `main` before this merge, now part of a tagged version): window 192 is the
default (D89), optional Numba for the fire front and truck routes (D86), tie rule for equal routes (D87), threat map on
the pooled grid (D88), every tile 384² with the central 256² identical to v1 (D90).

**Phase 4a: design** (D100, accepted 2026-10-29): geography, unit types, movement, statuses, drones, episode format v2.
Team decisions D98 (the web viewer is the demo viewer, Unreal frozen) and D99 (fleet max 3 · 4 · 3 · 3).

**Phase 4b: real geography** (D101, accepted 2026-10-30)
- Road caches carry their frame (CRS, origin, coverage) and are refetched when they do not cover the tile. The old
  caches were in the 256² frame, 1,920 m off. All 65 tiles now have a road cache.
- Road layer `TileMap.road_class` and a road graph (40 / 25 / 15 km/h by class 🔴, burning cells block the road).
- Real places on real tiles: the nearest of four real helibases (off-map at the true bearing), real dip sites (window
  water with a 3 × 3 water block, the sea, Qaraoun, Chabrouh and 9 more named OSM lakes), crew water points on the
  nearest road cell. Switch: `scenario.real_geography.enabled`.

**Phase 4c: unit types and 13 slots** (D102, accepted 2026-10-30)
- Contract v2 amended (CONTRACT_VERSION stays 2): types heli · engine · hand crew · drone (`CREW` = alias of ENGINE);
  13 fixed slots 3 · 4 · 3 · 3; an absent slot is masked to sector 0 + its no-op mode.
- Fleet per episode: `--fleet h,e,c,d` → set entry → optional fleet sampler → default 2 · 2 · 0 · 2 (the v1 fleet, so
  earlier seeds replay).
- Hand crew script (cuts a line, retreats, holds; walks straight until 4d).

**Delivery decisions D103-D107** (team 2026-10-30): fleet fixed at 3 heli · 4 engines · 3 drones; escape stays
terminated + penalty; Phase 5 calibration targets; drones follow the fire front; 4e-4h minimum before the freeze.

## Numbers (i7-13650HX + RTX 4050)
| Measure | alpha.2 (W 128) | this version (W 192) |
|---|---|---|
| Action space | 12 dims, 404 logits | 26 dims, 875 logits |
| `vec` length | 85 | 169 |
| Median nearest dip site, 65 tiles | random rule | 11.8 km (was 17.7 before the 9 OSM lakes) |
| Tiles with no dip within 30 km | – | 7 of 65 (max 45.7 km) |
| Nearest-flames vs do-nothing, paired value saved | – | −125 (was −529 before 4b, so nearest-flames now saves less) |
| Full env, 1 process / PPO training (acceptance 2026-10-29) | 69.0–71.4 / 130.8–136.3 | 55.6 / 93.3 dec/s (budget at W 192: ≥ 30 / ≥ 75) |
| Tests | 202 | 316 = 300 passed · 13 skipped · 3 strict xfail |

Acceptance 2026-10-29 (W 192): 10 PASS · 2 accepted exceptions · 1 FAIL (train vs val escape 67 / 40 %).
After 4b the row "nearest-flames beats do-nothing" is 62 %, a FAIL (`phase4b.md`).

## Known limitations
- Units still move as in v1. Engines on the road graph and hand crews on foot come in 4d; 4e-4h follow.
- Baselines were not re-run after the 9 extra dip sites (4h re-runs them with the new units).
- 7 bank tiles have no dip site within 30 km. Small lakes may be low in late summer (🔴).
- The web viewer still reads contract v1 only (viewer on format v2 = Phase 7, `VIEWER_V2_GUIDE.md`).
- `src/units/engine.py` and `roaddrive.py` are 4d drafts, committed but not imported.

Reports: `docs/audit/simv2/phase4_design.md`, `phase4b.md`, `phase4_progress.md` · decisions D98-D107 in `PROJECT.md` §16.

**Compare:** [`python-sim-v2.0.0-alpha.2...python-sim-v2.0.0-alpha.3`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.2...python-sim-v2.0.0-alpha.3)
