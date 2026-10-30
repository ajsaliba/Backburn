# Phase 4 progress (4c onwards)

Design: `phase4_design.md` (D100, accepted 2026-10-29). Earlier steps: `phase4b.md` (D101, accepted 2026-10-30).
Branch `feat/simv2-phase4` · machine i7-13650HX + RTX 4050 laptop.

## 0. Follow-ups of 4b (team 2026-10-30)

- **Extra dip sites (sourced only).** `scripts/fetch_dip_sites.py` asks OpenStreetMap for every *named* still-water body
  inside Lebanon's boundary (reservoir, lake, pond) and keeps those that hold a 3 × 3 block of 30 m cells, the same
  bucket rule as water inside the window. 23 named bodies, 11 pass; two are Qaraoun and Chabrouh (already listed), so
  **9 new sites** went into `configs/scenario.yaml`, each with its OSM link: Mseilha, Nahr el Moussa, Marj el Khail,
  Brissa, Taanayel, Birket Jabbour, Al Awali, Bnashi, Zaarour. Chabrouh gets its OSM area (37.9 ha) for the near-shore
  rule. About 1,400 *unnamed* still-water bodies were left out (no name, as the team asked); many are likely hill
  lakes, so they are an option for the team. Seasonal level is unknown: small lakes may be low in late summer (🔴).
- **Effect** (`experiments/20261030-0723_phase4b_geography` vs `…0007…`): **all 18 far tiles get a closer dip**;
  **11 are now ≤ 30 km**, 7 remain > 30 km (max 45.7 km, bank_24). Median nearest dip over 65 tiles: 17.7 → 11.8 km.
  akkar_01 25.5 → 7.0 km (Marj el Khail); horsh_ehden_test 17.9 → 8.3 km (Bnashi); bentael, chouf, damour unchanged.
  Baselines were not re-run for this change (4h re-runs them with the new units).
- **Bank road caches:** download approved; ✅ done 2026-10-30. All 59 bank tiles fetched (paused once on request,
  resumed), 0 failures, so **65 of 65 tiles** now have an OSM road cache, 10.9 MB gzipped in `data/roads/` (gitignored).
  It took 7,006 s for the 46 tiles after the resume: most took about 1 min, some Overpass calls 7–16 min. The 6 earlier
  caches passed the frame check (`scripts/fetch_tile_roads.py`, log `data/roads/fetch_progress.log`).
- D101 marked accepted in `PROJECT.md` §16.

## 1. Phase 4c: unit types, 13 slots, masks, fleet sampler, `--fleet` (D102, accepted 2026-10-30)

**What changed**
- **Contract v2 amended** (CONTRACT_VERSION stays 2, as D100 planned; the frozen web viewer / C++ stay at v1, the sync
  check compares the v1 type list): `UnitType` HELI · ENGINE · HANDCREW · DRONE (`CREW` = alias of ENGINE, the v1 name);
  `HandCrewMode` LINE · RETREAT · HOLD; engine modes = the v1 crew modes (LINE becomes hose lay in 4d).
- **13 fixed slots** heli ×3 · engine ×4 · hand crew ×3 · drone ×3: `ACTION_NVEC` 26 dims, 875 logits (was 12 / 404);
  `vec` 13 + 12 × 13 = 169 (was 85). Grid unchanged (engines and hand crews share channel 11).
- **Absent slot:** sector mask only sector 0, mode mask only its no-op (heli HOLD · engine RETREAT · hand crew RETREAT ·
  drone RETURN; MaskablePPO needs one allowed choice per dimension), status block all zeros (`available` = 0), action
  ignored by `step`.
- **Fleet per episode** (`src/env/fleet.py`), first match wins: `--fleet h,e,c,d` (= `units.fleet_override`, so worker
  processes and the run's config_hash get it) → a set entry's `fleet` (the frozen v1 sets say 2 · 2 · 2) →
  `scenario.fleet_sampler` (off by default; heli 1–3 · engine 1–4 · hand crew 0–3 · drone 0–3 🔴) → `units.fleet`
  = **2 · 2 · 0 · 2** (the v1 fleet; with it every scenario draw is the v1 draw, so earlier seeds replay).
  A sampled fleet and its turnouts come from their own seeded streams, so wind, hour, ignitions do not depend on the
  fleet drawn. A hand-picked fleet on a set entry draws turnouts from its own stream.
- **Hand crew script** (`src/units/handcrew.py`): LINE cuts the line like the v1 crew, RETREAT to staging, HOLD; same
  safety rule; no water. 4c: walks straight with Tobler (the road transport and on-foot router are 4d). New numbers in
  `units.handcrew` (turnout 10–20 min, walk 3 km/h, walk factors by land cover, max walk grade 100 %; all 🔴).
- `--fleet` on `make_sample_episode.py`, `src/eval/run_set.py`, `ppo_smoke.py`, `benchmark.py`. Acceptance and the
  realism audit keep the default fleet (they measure the default).
- Recorder header: `fleet` (counts) + `slots` (id, type, slot per present unit); `info["fleet"]` = "2,2,0,2".

**Main test** (design §5: "nvec and masks correct for every fleet size, incl. hand-picked; absent slots never act"),
`tests/test_fleet.py` (8 tests):
- all **320** fleets (0–3 · 0–4 · 0–3 · 0–3): nvec fixed, vec 169, present slots free, absent slots masked to sector 0
  + no-op, `len(env.units)` = fleet size (0–13 units all seen);
- **absent slots never act**: random (even masked) actions in the absent slots of a 1 · 1 · 1 · 0 fleet give the same
  fire, unit positions and rewards as zeros, 12 decisions;
- absent status blocks all zero; default fleet = 2 · 2 · 0 · 2 with uids heli_1, heli_2, engine_1, engine_2, drone_1,
  drone_2; sampler deterministic, in range, rest of the scenario unchanged; a val entry keeps its fleet and
  `units.fleet_override` 3,4,3,3 replaces it (13 units, turnouts after the alarm).
- Found while testing: with the sampler on, the number of turnout draws changed the later draws (start hour, alarm);
  fixed by the separate streams above.
- Four old tests assumed 6 slots (masks zipped with units, turnout by slot index, a hand-written 12-number action, the
  frozen Unreal catalog vs the v2 type names) and were updated.

**Full suite:** 316 tests = **300 passed · 13 skipped (C++ parity) · 3 strict xfail · 0 failed** (3 min 22 s) · ruff clean · contract sync OK · `config_hash 2d7e4bfa5d95` (the extra dip sites + the fleet config).

**Not in 4c:** movement per type (4d: engines on roads, hand crews walking, helicopters' dip choice), the 9 statuses
and orders persisting (4e), episode format v2 (4g). The D100 §3 numbers (engine tank 3,000 L, refill 3 min + 500 L/min,
helicopter turnout 15–30 min) come with 4d, where the engines change.

## 2. Delivery 2026-10-30 (no simulation code changed)
- Team decisions recorded in `PROJECT.md` §16: D102 accepted, D103 fixed fleet 3 heli · 4 engines (crew on foot) · 3 drones
  (hand-crew slots absent; `units.fleet` switches from 2 · 2 · 0 · 2 in 4d), D104 escape ending, D105 Phase 5 direction,
  D106 interception a must + drones following the front + 4e–4h minimum, D107 data in git. Design doc updated (§1 note,
  §4 `crew` field for engines, cut list).
- Data in git: 60 bank tiles + 59 road caches added → all 65 tiles and 65 road caches tracked, 53.4 MB, largest file 0.67 MB.
- `START_HERE.md` (repo root) and `VIEWER_V2_GUIDE.md` committed after checking every path and field against the code.
- 4d drafts `src/units/engine.py`, `roaddrive.py` committed with a WIP header; nothing imports them.
