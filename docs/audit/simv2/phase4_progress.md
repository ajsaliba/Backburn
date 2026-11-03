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

## 3. Phase 4d: engines on roads, crews on foot, fleet 3 · 4 · 0 · 3 (2026-11-03, branch `feat/simv2-phase4d`)

**What changed**
- **Engines drive only on the road graph** (`src/units/engine.py` `Engine`, `src/units/roaddrive.py`, `src/units/roadgraph.py`;
  the 4d drafts, now used). Quickest road route (Dijkstra, class speeds 40 / 25 / 15 km/h 🔴), planned once per goal and
  planned again when a cell on it gets blocked. Blocked = cells within the safety radius of the fire (a truck does not drive
  past flames); when escaping, only burning cells. A truck parks at the reachable road cell nearest to its target.
  Outside the window it drives a straight leg at `roads.offmap_speed_kmh` 40 🔴 to the nearest road cell on the window border.
- **ATTACK** = hose from the road: park on a reachable road cell within `hose_reach_cells` (3) of the target, outside the
  safety zone; with none, wait at the reachable road cell nearest to the target.
- **LINE** = the crew gets off and **walks** (new walk router: `crew.walking`, the hand-crew walk factors, max grade 100 %,
  × Tobler) over passable cells only, cuts at the v1 hand-line rates, and walks back when the next cell is more than
  `max_walk_m` 500 m 🔴 from the truck. The truck then moves to a closer park cell. Any other order brings the crew back first.
  Crew safety: on foot within 2 cells of the fire → walk to the truck if it is safe, else the safest clear direction
  (always routed over passable cells). Caught = the people's cell burns (on foot, or the truck while aboard).
  Episode frames: engines get `crew` = `{x, y, on_foot}` while on foot, `null` aboard (phase4_design §4; `path` comes in 4g).
- **No stacking:** every engine claims its truck cell, its park cell, its ATTACK target and its line cell (`ctx.claims`, kept
  by the env across minutes). No park within `park_gap_cells` 2 🔴 of another engine. No ATTACK target within
  `target_gap_cells` 4 🔴 of another's. A crew whose line overlaps another's starts from the other end. When two trucks share a
  spot, the higher-numbered one moves. One truck per hydrant when there is a choice.
- **Not stuck on impassable village cells:** station and staging snap to the nearest cell of the main road piece; engine
  water points snap to their nearest road cell; an engine only uses water points on its own piece of the network.
- **Road pieces:** rasterising OSM onto 30 m cells leaves short breaks. chouf_01's window had 13 pieces, the two largest
  3,716 and 2,539 cells. Gaps of up to `roads.bridge_gap_cells` 2 🔴 empty cells are joined. After that, the main piece holds
  61–99 % of the road cells on the val windows. Roads that only meet outside the window are not modelled (🔴, the
  engine waits at the nearest reachable cell).
- **D100 §3 numbers (accepted 2026-10-29) now in:** engine tank 3,000 L 🟡, refill 3 min hook-up + tank / 500 L/min (= 9 min) 🔴,
  helicopter turnout 15–30 min 🔴.
- **Default fleet 3 · 4 · 0 · 3 (D103):** `units.fleet` and `units.fleet_override: "3,4,0,3"`, so the frozen sets' v1 fleets
  (2 · 2 · 2) are replaced too; `--fleet` still wins.
- **Orders persist (fix pulled forward from 4e):** `Unit.set_order` left `order_changed` True for ever after the first change,
  so every later decision threw the job away (a repeated LINE started over). Now it is True only for the call that changes
  the order.

**Main test** (design §5: 0 engine minutes off the road graph, 0 impassable cells crossed, no speed above its cap),
`tests/test_engine_roads.py` (6 tests):
- road route on a toy L-road: parks at the nearest reachable cell, burning cell blocks it (parks before it); gap bridging;
- val_bentael_01_07, nearest-flames, 2 h: every on-map engine minute on a road cell, ≤ 40 km/h, no two parked engines on one cell;
- same fire, engines held on LINE, 6 h: trucks on roads, crews on foot only on walkable cells, ≤ walk cap per minute,
  line cells cut; refill = 9 min for 3,000 L.

**Audit, 3 val fires** (`val_bentael_01_07`, `val_bentael_01_03`, `val_chouf_01_00`; scratch script, not committed):

| Policy | Engine minutes off road | Crew minutes on impassable cells | Stacked parked engines | Over speed cap | Crews caught |
|---|---|---|---|---|---|
| nearest-flames (ATTACK) | 0 | 0 (crews stay aboard) | 0 | 0 | 0 |
| nearest + engines LINE | 0 | 0 | 0 | 0 | 4 + 1 (escaping fire 01_03, 6 h fire 01_07) |

Seen, left for 4e: on LINE, crews spend most minutes walking and retreating (225 of about 1,400 engine minutes were safety
retreats in the 6 h fire; 4 cells cut). The line is the sector edge facing the fire, often next to the flames. 4e's
interception skips cells the fire reaches before the crew can cut them.

**Full suite:** 324 tests = **305 passed · 13 skipped · 3 xfailed · 0 failed** (1 min 58 s) · ruff clean · contract sync OK ·
`config_hash 79cc108afa41`.
Not in 4d: hand crews' road transport (no hand crews in the D103 fleet), drones (4f), `path` per minute (4g).

## 4. Phase 4e (minimum): statuses, orders persist, interception (2026-11-03)

**What changed**
- **Statuses** (contract v2 amendment, `CONTRACT_VERSION` stays 2 as for 4c; the frozen viewer / C++ keep the 5 v1 names, the
  sync check compares `UNIT_STATUS_NAMES_V1`). Three statuses are appended after the 5 v1 ones, so the v1 order is a prefix:
  `WAITING` (an order it cannot carry out now: no road within hose reach, held back by the safety zone, nothing to drop on yet),
  `REFUELING` (helicopter at its base; was shown as REFILLING), `CAUGHT` (crew caught; was shown as GROUNDED, the
  helicopters' night status). `vec` per slot 12 → 15 fields, 169 → 208 in total. The episode header now lists `statuses`
  (phase4_design §4), which the viewer already reads. RETREATING (in D100's list of 9) is not in the minimum.
- **Orders persist:** the `order_changed` fix (§3). A repeated order keeps its job; only a different order re-plans.
- **Interception** (D106), from the arrival map: minutes until the fire reaches each cell = (1 − threat) × 360, read from the
  last decision's threat map minus the minutes since (`ctx.arrival_min`).
  - Helicopters (DROP): among the sector's unburned cells that the fire reaches no sooner than the helicopter can drop
    (flight, via the dip site if empty, + drop time), the one it reaches soonest; within `intercept_tie_min` 5 🔴 of that, the
    most valuable, then the nearest. Re-picked every minute on the way. With no such cell, the v1 rule.
  - Engines (ATTACK): the same rule with an ETA of straight distance at `intercept_drive_kmh` 20 🔴 + `setup_min` 2 🔴, away
    from other engines' targets, nearest to the truck among equal cells. The target is kept while it still qualifies. Parked
    within hose reach, the hose first hits a burning cell of the sector within reach (direct attack), else pre-wets the target.
  - Engines (LINE): skip line cells the fire reaches before the crew could walk there, cut and get clear
    (+ `retreat_arrival_min` 10 🔴).
- **Arrival safety** (needed once engines aim ahead of the front): crews on foot and trucks also retreat when the fire will
  reach their cell within `retreat_arrival_min`. Trucks never park on such a cell, and escape to a cell clear of it. The v1
  2-cell rule alone is too short for a fire up to 4 cells/min.

**Main test** (design §5), `tests/test_units_4e.py` (6 tests): a full helicopter cycle (low fuel) shows TRAVELING,
REFILLING, a drop and REFUELING at base; a DROP order with no fire shows WAITING; a caught crew shows CAUGHT and stays so;
a repeated LINE keeps its line (only finished cells leave it), a new order re-plans; the helicopter's and the engine's
targets are unburned cells on the fire's side with arrival ≥ ETA (helicopter: within the tie window, so just ahead). The
engine then parks on the road and sprays.

**Audit, same 3 val fires:**

| Policy | Off road | Crew on impassable | Stacked | Over cap | Crews caught | Drops on unburned cells ahead of the front |
|---|---|---|---|---|---|---|
| nearest-flames | 0 | 0 | 0 | 0 | 1 (escaping fire 01_03) | 35 / 36 · 4 / 4 (01_07 is a night fire: helicopters grounded) |
| nearest + engines LINE | 0 | 0 | 0 | 0 | 1 (01_03; was 4 + 1 in 4d) | 37 / 38 · 2 / 2 |

REFUELING is not seen in these 3 fires: the helicopters fly less than their 2 h endurance before an escape or the night.
The unit test covers it.

**Full suite:** 330 tests = **311 passed · 13 skipped · 3 xfailed · 0 failed** (1 min 46 s) · ruff clean · contract sync OK ·
`config_hash 3d89e1804f6c`.

## 5. End of 4d + 4e: audit, val eval, speed (2026-11-03)

**Unit audit** (`scripts/audit_units.py`; 3 val fires `val_bentael_01_07` (6 h, night start), `val_bentael_01_03` (escapes at
~170 min), `val_chouf_01_00` (escapes at ~60 min); default fleet 3 · 4 · 0 · 3; nearest-flames, and nearest with the engines
held on LINE to exercise the crews on foot):

| Check | nearest-flames | nearest + LINE |
|---|---|---|
| Truck minutes off the road graph (on the map) | **0** | **0** |
| Crew minutes on impassable cells | 0 (crews stay aboard on ATTACK) | **0** |
| Two parked / working engines on one cell | **0** | **0** |
| Minutes above a speed cap (heli 2 km/min, truck 40 km/h, crew 3 km/h × 1.2) | **0** | **0** |
| Engines caught | 1 (escaping fire 01_03) | 1 (01_03) |
| Drops on unburned cells ahead of the front (interception) | 37 / 38 · 4 / 4 | 37 / 38 · 2 / 2 |
| Helicopter statuses | idle → traveling → refilling (dip) → traveling → working (drop) → … | same |

REFUELING does not appear in these fires (the helicopters fly less than their 2 h endurance before the escape or the night).
`tests/test_units_4e.py` shows it on a full cycle with low fuel. Image: `figures/phase4de_paths_bentael_01_03.png` (trucks on
the grey road cells, crews on foot in orange, helicopters running to the off-map dip site).

**Val eval** (`experiments/20261103-1106_eval_val`, 60 fires, fleet 3 · 4 · 0 · 3 for all):

| Policy | Escaped | Value lost (mean, 95 % CI) | Burned ha | Fires out | Engines caught (60 fires) |
|---|---|---|---|---|---|
| do-nothing | 40 % | 2,508 [1,064, 4,829] | 124.0 | 0 % | 4 |
| random | 38 % | 2,466 [1,066, 4,704] | 122.5 | 0 % | 4 |
| nearest-flames | 35 % | 2,001 [648, 4,195] | 100.9 | 32 % | 7 |

Paired, nearest − do-nothing: return +0.77 [+0.12, +1.46] (better on 68 %), value lost **−507 [−908, −137]** (better on 72 %),
burned −23 ha [−38, −10], escapes −5 points [−10, 0]. Random − do-nothing: no real difference (return +0.05 [−0.21, +0.44]).
Before 4d (2026-11-03 verification, sets' v1 fleet 2 · 2 · 2): nearest − do-nothing value lost −155 [−534, +256], not
significant. Not one-to-one comparable (fleet and units changed together).
**Engines caught under do-nothing:** 4 engines in 2 fires (val_bentael_01_18, val_akkar_01_01). The frozen specs' station
lies inside the early fire, and the engines are caught in the first minute after their turnout. Not fixed (it is the scenario's
station placement, a 4h / Phase 5 item).

**Acceptance W 192** (`experiments/20261103-1110_acceptance_W192`, PPO row skipped): 6 PASS · 2 ACCEPTED EXCEPTION · 2 FAIL.
Do-nothing escape 40 % (PASS), nearest escape 35 % (PASS), **nearest beats do-nothing 68 %** (FAIL, target 70 %; was 63 %),
train 68 % vs val 40 % (FAIL, unchanged: the val tile mix, Phase 6). Physics rows unchanged.
(`experiments/20261103-1054_acceptance_W192` is the run before the speed fixes: 1 env 18.0 dec/s.)

**Speed** (i7-13650HX laptop, on AC, Windows power mode "Best performance" overlay; plan "Balanced" underneath):
`scripts/benchmark.py --workers 1 --window 192`: **full env 38.8 decisions/s** (budget ≥ 30 at W 192, D89), fire only 1,636
physics steps/s. Before the two speed fixes the 4e code ran 18.0 dec/s: the engine water point was re-chosen every minute
with a Python loop over all hydrants, and the nearest road cell was searched point by point for ~1,000 water points per
reset. This morning's 36.1 dec/s (pre-4d, 6-unit fleet) was measured in the same power mode, so this morning's note
blaming "Balanced" was wrong.
PPO training speed not measured (no run over 10 min without asking).

**Open after 4d/4e:** engines caught at stations inside the early fire (above); hand crews' road transport not built (no hand
crews in the D103 fleet); `crew` has no `path` and there is no decision log yet (4g); drones still disabled (4f).
