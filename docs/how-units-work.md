# How the units work (`src/units/`)

**Purpose.** The commander only says *where* (sector 0–63) and *what* (mode). The unit scripts turn that
into realistic behaviour with real travel, fill, refuel and work times. Units never learn (decision 2026-10-11).

Every physics minute the env calls `unit.tick(ctx)`. A tick has a **1-minute time budget**; each phase
(flying, filling, dropping, cutting, spraying, swapping) spends part of it, so a refill cycle takes exactly
`2·d/v + fill + drop` minutes (tested). Positions are metres from the window's top-left corner; the
helibase and far dip sites are off-map points: on real tiles the nearest real Air Force base and the real dip
sites (sea, Qaraoun, Chabrouh, window water ≥ 3 × 3 cells; Phase 4b, D101, `src/mapprep/places.py`).

## Helicopter (`helicopter.py`) — 700 L bucket, 2 km/min, ~2 h endurance
```
            ┌──────── night (18–06) / low fuel / HOLD ────────► base ─► refuel 20 min (if < 50 %, or overnight) ─► landed
order DROP ─┤ bucket empty ─► fly to dip ─► fill 1.5 min ─┐
            └ bucket full ──► fly to sector ─► choose target ─► drop 0.5 min ─► (empty) ─┘
order REFILL ─► fill, then wait landed at the sector (no flight cost)
```
**Target choice (on arrival):** most-threatened asset = unburned cell with max value × threat → the burning
cell of the sector nearest to it → aim one cell *ahead of the front* toward the asset (if unburned), else at
the burning cell. **Drift:** water drifts downwind 3 m per m/s of wind; the script aims upwind by the same
amount, so only the random error (σ = 12 m) remains. 700 L at 1 L/m² ≈ one 900 m² cell. **Re-check on arrival (D182):** if the target changed, the helicopter flies to the new cell first and drops on it (before, it dropped from where it stood: once in 970 drops, 152 m off). The drop takes `drop_min` (0.5 min) over the target; the water lands at the end of it, and the helicopter flies on with the rest of the minute.
**Costs:** every airborne minute counts in `flight_min` (reward −0.001/min) and burns fuel.

**Known bug (realism audit A4.2, 2026-10-16):** refuelling at the helibase reports the same `refilling` status as
filling the bucket at the dip site, so a helicopter on the pad with a full bucket shows "Refilling". The status is a
one-hot block of the observation and a field of the episode file, so the fix (a separate REFUELING status) is a
contract change, proposed with B1 (contract v2). A caught crew also reports `grounded`.

## Engine (`engine.py`, Phase 4d/4e, D119/D120) — truck on roads only, its crew on foot
On a real tile with a road layer every engine is an `Engine` (a `Crew` subclass). **The truck is always on a road cell:** it drives the quickest route over the OSM road graph (`roadgraph.py`: road cells, class speeds 40 / 25 / 15 km/h, gaps ≤ 2 cells bridged), planned once per goal and planned again when a cell on it gets within the fire's safety radius (`roaddrive.py`). It parks at the reachable road cell nearest to where it wants to be.
- **ATTACK** = hose from the parked truck (D136, Batch 1 Step 2): the target comes from **interception** (the unburned cell of the sector the fire reaches soonest but not before the truck can get there: arrival map ≥ straight distance / 20 km/h + 3 min set-up). The truck parks on a road cell whose centre is within **120 m in a straight line** of the target (D139: a circle, a progressive hose lay). Parked, it first sprays a burning cell within that circle (put out what burns, those the current nozzle already covers first), else pre-wets the target. The **crew stands at the nozzle**: the truck's own cell if the sprayed cell is next to it, else a cell next to the sprayed one (not burning, passable, in the black or not due to burn within 10 min by the local estimate). A **new nozzle position costs 3 min** (walking the hose out through the black included) before the first spray; the same nozzle keeps spraying its neighbours without a new set-up. The truck does not leave while the hose is out. The episode records the crew there (`crew` on foot, reason `hose_setup` / `hose`), so the hose is the line truck → crew. With no road within reach it waits (WAITING) at the nearest reachable road cell.
- **LINE** = the crew gets off and **walks** (passable cells only: land-cover walk factor × Tobler, never steeper than 100 %, never through fire) to the sector edge that faces the fire, cuts it at the hand-line rate and walks back when the next cell is more than 500 m from the truck. Cells the fire reaches before the crew can cut them are skipped.
- **Safety:** a crew on foot leaves when fire is within 2 cells **or** will reach its cell within 10 min. "Will reach" is the earlier of the 60 m arrival map and a **local estimate from the fire physics** (`WorldContext.local_arrival_min`: distance to the nearest burning cell / the rate of spread into the cell in that direction, plus the progress fronts already made; computed in the fire's box + 40 cells, `local_arrival_margin_cells`). A hose crew may work next to a slow flank (only "will reach" moves it) and stays put in the black. Back to the truck by a safe way when there is one (through the black or away from the flames), else by the normal walk (never through fire): **the truck never drives off without its crew** (it waits, or comes to the crew). A crew standing next to its threatened truck gets in and drives out by road. While the hose is out it **regroups early** when the fire could reach the truck before the crew is back + 10 min. A truck with its crew aboard drives to the nearest road cell ≥ 5 cells from the fire **that it can still reach by an open road** (burning cells closed); if no such cell is reachable, to the reachable road cell **farthest from the fire**; with no road open at all, the crew shelters in an adjacent black cell. A crew gets off only in a minute in which it has not boarded and the truck has not driven yet, and a minute in which it boards and rides on ends its `crew.path` in the truck (`on_foot: false`): the record never shows a ride as a walk.
- **Engagement doctrine (D139, Step 2b):** direct attack (a hose stream, or a crew one cell away) only on flames shorter than **2.4 m**; on hotter cells the crew wets ahead or cuts line (the hauling chart). The truck's **stand-off follows the flames**: max(1 cell, 4 × the longest flame within 3 cells), the NWCG safety-zone rule, so a slow flank can be worked from the next cell, and it parks only where a road out is still open. It leaves when that road is closing, and a truck driving past the fire keeps the wider 2-cell zone. From **6 m/s of wind** the crew stays at the truck. A threatened truck drives towards its crew only when that brings it closer and the road trip is quicker than the crew's walk; otherwise it waits. A crew cut off from its truck waits in the black. A truck with its crew aboard and no road out shelters in the black at the end of the road; with no black next to it, **the crew leaves the truck and walks** (people before equipment) and keeps clear of that truck while it is cut off or threatened. A line crew regroups as soon as its transport is threatened, and a refill trip only goes to a water point that is safe to reach. Flame length comes from the fire physics (`docs/how-fire-works.md`).
- **No stacking:** engines share their park / target / line cells (`ctx.claims`): parks ≥ 2 cells apart, ATTACK targets ≥ 4 apart, two crews on one line start from opposite ends, one truck per hydrant when there is a choice.
- Statuses (4e): `waiting`, `caught` (and the helicopters' `refueling`) join the v1 five.
Without a road layer (synthetic maps) the engine behaves as the v1 crew below.

**Route memo (D158, 2026-11-11).** Every route question (`GroundRouter.route` for walking and off-road driving,
`RoadGraph.route` for roads) is answered from `src/units/route_memo.py` when the same start cell, goal and closed cells
were asked before in this episode; a search that had to explore the whole window also leaves its distance map, so other
goals from the same start need no new search. Measured on 200 decisions (W 192, nearest): 59 % of the questions were
repeats (typically a crew asking every minute for a way to a cell behind the fire); terrain searches 1,061 → 255. The
answers are exactly those of a fresh search (whole-episode fingerprints identical); `WILDFIRE_ROUTE_CACHE=0` turns it off.
Component view: [WAYFINDER](system/components/wayfinder/TECHNICAL.md).

## Engine crew, v1 rules (`crew.py`) — truck with a tank (3,000 L since D119), 3–5 people
| Mode | Behaviour |
|---|---|
| Strong wind (D153) | At ≥ 9 m/s nobody works on foot within 5 cells of the fire: LINE skips those cells, the walk out goes round them, a crew there away from its transport retreats, there is no roadside cut (an engine still wets a line from the truck), and a transport with nothing to do there pulls out to 6 cells |
| No back-and-forth (D154) | A walk route is kept until a cell on it becomes unsafe. A retreat (or a call back to a threatened truck) ends at the truck. A crew that walked away from a cut-off truck stays apart until the truck is safe; a crew far from its truck (walk back > 10 min) gets the truck driven towards it |
| Safety on foot (G4, D151) | A crew on foot retreats when the fire is due within `retreat_arrival_min` + its walk back to the truck, or when it stands in the ember zone (wind ≥ 6 m/s, downwind of burning cells within their spotting reach); LINE and the nozzle avoid those cells. A crew still at its station leaves 2 min after the fire comes within 300 m |
| ATTACK, direct attack barred (G3, D150) | Wind ≥ 6 m/s or flames ≥ 2.4 m in hose reach: wet a line (cells the fire reaches within the 60 min full-wet time, soonest first; nozzle at the truck in strong wind), else cut line beside the parked truck |
| Nozzle hysteresis (D187) | A crew on the hose keeps its current cell + nozzle while the cell is still worth spraying (burning with short flames, or unburned to pre-wet), in hose reach and the nozzle still safe. It moves the hose to a new nozzle only for a cell `nozzle_switch_margin_cells` = 2 cells (60 m) 🔴 nearer the attack target; a new cell from the same nozzle is free. Stops the back-and-forth between two nozzles (bank_28, engine_4, minute 87) |
| LINE | **With roads + arrival map (G2, D149):** cut an anchored line along a fire isochrone in the sector (`src/units/anchored_line.py`: first T the crew can finish with a 20 min margin, start at an anchor, tie into burned / non-fuel); otherwise (v1): plan the 16 cells of the sector edge that faces the fire's centroid; walk along it cutting a firebreak at the crew's line rate (per-person rate × crew size, D148: 0.0704 m/min per person, engine crew of 5 → 0.35 m/min); skip cells that can't be cut |
| ATTACK | Drive to a stand-off point at hose reach (3 cells) from the nearest burning cell of the sector; spray 1 cell/min at 200 L each (enough water puts it out → BURNED for good, D135); auto-refill when the tank is empty |
| REFILL | Drive to the nearest water point (village hydrant, reservoir), fill for 10 min, wait there |
| RETREAT | Drive back to the staging point (placed 1.5 km upwind of the ignition) |

**Safety (always on):** if any burning cell is within 2 cells, the crew moves directly away until the fire is
≥ 5 cells away, then resumes. If the cell under the crew still ignites, the crew is **caught**: −10 reward,
event `caught`, crew out for the rest of the episode.
**Speed:** truck 15 km/h when > 3 cells away, walking 3 km/h near the work, both × Tobler's slope factor
`exp(−3.5·|s + 0.05|) / exp(−0.175)` (s = slope along the direction of travel).

**Routing (`pathing.py`).** The truck does not drive in a straight line: it follows the quickest route over
cells a fire engine can actually cross. Each step to a neighbouring cell (8 directions) costs
`length / (land-cover factor × Tobler(grade))`, so forest (×0.35) and maquis (×0.5) are slow and grass is fast.
A step is **impassable** if the target cell is water/wetland, a **village core** (a built-up cell whose 8
neighbours are all built-up: lanes too narrow for the engine — it can use the streets at the village edge),
**burning**, or steeper than **35 %**; a diagonal step is refused if either cell beside it is impassable (no
squeezing past a corner). All steps are precomputed once per episode as a graph and SciPy's Dijkstra finds the
route (Dijkstra = A* without a heuristic; the pure-Python A* we tried first was ~40× too slow for training).
**Equal routes (D87):** on flat ground several routes cost exactly the same; the route is read back from the goal by a
fixed rule (step to the neighbour u with dist[u] + cost = dist[cell] exactly, the lowest cell index if several do), so it
does not depend on the order inside Dijkstra's heap. **Optional Numba (D86):** with the `speed` extra the search is a
compiled Dijkstra that stops once the goal is reached (SciPy's searches the whole map); same distances, same rule → same
route (`tests/test_accel.py`). The route is re-planned only when the goal cell changes or fire now blocks it. If the goal can't be reached by
truck, the truck parks at the closest reachable cell and the crew walks the last ≤ 6 cells; further than that the
crew waits (the order was impossible). Staging and water points are moved to the nearest drivable cell when the
episode starts. Worked example: to reach a point 1.2 km east across a long lake, the truck drives round the end
of the lake (≈1.9 km) — at 15 km/h on grass that is ~7.5 min instead of ~5 min straight through the water.
Numbers: `configs/units.yaml → crew.routing` (all 🔴). Cost: the env runs at ~64 instead of ~89 decisions/s.
Tests: `tests/test_pathing.py`.

## Hand crew (`handcrew.py`, D102, D140) — ~20 people with hand tools, no water, brought by road
| Mode | Behaviour |
|---|---|
| LINE | (Where the line goes: the anchored isochrone line of G2, D149.) The transport drives on the roads and parks within 500 m of the work; the crew walks in, cuts a firebreak along the sector edge that faces the fire at the crew's line rate (per-person rate × `crew_size` 8 = 0.56 m/min, 53 min per 30 m cell, D148). It cuts no cell next to flames of 1.2 m or more |
| RETREAT | Back in the transport, drive to the staging point (default before the first order) |
| HOLD | Stay where it is |

`HandCrew` extends `Engine`, so the road driving, walking and safety rules are the engine's. Without a road layer (synthetic maps) it walks straight at 3 km/h × Tobler. Turnout 10–20 min (🔴).
In v2 the engine crew is the type `engine` (`UnitType.CREW` is kept as an alias); engines and hand crews are both
drawn in observation channel 11.

## Drone (`drone.py`) — 10 m/s, 7×7-cell camera footprint, 30 min battery
SCAN flies serpentine lanes 7 cells apart over the sector and loops; HOLD hovers over the sector centre;
RETURN lands at staging. It flies in 3-cell hops and marks every footprint it passes in `revealed`
(used for the seen mask in v2). Battery swap (10 min) when the remaining battery < time home + 2 min.
Flies at night (thermal).

## What every unit records (Phase 4g, D122) — `base.py`
The episode file (format v2) shows what each unit did, minute by minute, so the viewer never has to guess:
- **`path`**: `Unit.trail` holds the points the unit moved through in the current physics minute. The env calls
  `start_minute()` before each tick (the path starts where the unit stands); every move ends with `mark()` (in
  `move_towards`, and where a truck is put on the target point of its park cell); when the safety zone undoes a move,
  `back_to(old, n)` puts the unit back and cuts the path to what it had before. A truck's path is the road cells it
  drove through, a helicopter's the straight flight with its turning points. `path()` closes it at the unit's position.
- **`crew`** (engines): `crew_trail` is the crew's walk the same way (it starts at the truck when the crew gets off, and
  keeps the walk back in the minute the crew boards, recorded with `on_foot: false`). The last metres to the truck are walked too, at walking speed (D133): a crew within 1.5 cells of the truck no longer jumps onto it, it boards when it reaches it, a minute later if needed.
- **`reason` + `target`** (`report(t_min)`): a short code of what the script is doing, read from the unit's own state
  (nothing is decided there) — `turnout` before the unit is dispatched; helicopters `intercept` / `attack_front`
  (where the target came from), `no_target`, `drop`, `fill_bucket`, `bucket_empty`, `refill`, `refuel`, `low_fuel`,
  `night`, `hold`, `standby`, `to_sector`; engines and crews `to_line`, `cut_line`, `to_attack`, `intercept`, `spray`,
  `crew_walking`, `held_by_fire`, `hose_setup` / `hose` (D136: the crew at the nozzle, the hose runs from the truck's
  x, y to `crew` x, y), `refill`, `to_refill`, `retreat` (safety), `to_staging` (RETREAT order), `caught`;
  otherwise the status name. `target` = the point it aims at (helicopter: the drop / dip / base point; engine: the
  ATTACK target cell, the water point of a refill trip, the next line cell). Helicopters also give `eta_min` (straight
  distance at cruise speed); ground units leave it null (their route is not a straight line).

## How the env uses a unit without knowing its type (D163) — `registry.py`, `base.py`
`registry.py` holds one table, `UNIT_CLASSES`: unit type → the class that scripts it. The env calls
`build_unit(type, slot, n, units_cfg, leave_min, homes)`; each class reads its own section of `configs/units.yaml`
(`config_key`) and starts at its own home point (`home`: the station or the helibase). After that the env never asks
"is this a helicopter?". It asks every unit the same questions, and the base class `Unit` gives the neutral answer:
`allowed_modes(night)` (all modes), `check_caught(ctx)` (False), `revealed` (None), `airborne_min` (0),
`fuel_left_min()` (None), `disabled` (False). A type overrides only what is special about it: the helicopter is
grounded at night and counts flight minutes, a crew can be caught, the drone reveals cells and can be switched off.
**Why:** adding a unit type used to mean editing the env, the observation, the recorder and the evaluation. Now it is
the type's own file and one line in the table (`docs/system/EXTENDING.md` §3). `check_registry()` (a test) fails if the
contract's types and modes and the scripts disagree.

## Masks (in the env)
Helicopters at night → only HOLD. Caught crews → only RETREAT. Disabled drones → only RETURN.

## Questions the instructor may ask
1. *Why scripts and not learning per unit?* Hierarchical control: the commander learns allocation; scripts make
   each order debuggable and keep the action space at 64 × modes per unit.
2. *Where does refill timing enter the decision?* The status vector shows water/fuel fractions and statuses, so
   the commander can learn that a helicopter just sent to refill is unavailable for ~8 min.
3. *Why did routing make the `nearest` baseline worse (seed 8: 207 → 229 ha)?* Engines now lose time on
   detours around villages, water and steep ground — closer to reality, and a reason for the commander to learn
   *which* crew to send, not only where.
4. *Can a crew be trapped?* Yes, by fast wind-driven spread or spotting: the safety rule can be outrun, and that
   costs −10.

## Phase 5 (2026-11-24): units that stop making progress (D214), helicopter speeds (D219)

The 2026-11-24 audit found engines parked for hours: waiting for a creeping fire that never arrived, or "driving" to a
water point no open road reached. Rules added (all numbers in `configs/units.yaml` `crew.progress`, shared by hand crews):
- an interception wait ends after 20 min, or at once if the fire is due at the target more than 30 min later; the engine
  then works the nearest flames it can reach (interception off for 30 min);
- a target or water point no road reaches is given up for 30 min and the next one is tried; three failures in a row,
  or every water point given up → wait at staging (reasons `to_staging` / `staging`);
- a unit with a work order that does not move and does not work: 3 min next to the fire → it retreats (the normal safety
  rules take it out through the black / by road); 15 min anywhere → it re-plans; a second time → staging;
- boarding takes the rest of the minute (stowing the hose / tools) unless the crew is escaping, so the recorded crew path
  of that minute is a walk (before, it included the ride and the viewer showed people running at truck speed); a truck
  that drove to fetch its crew only has the rest of its own minute (it used to get a full second minute).
Helicopters fly 150 km/h with the bucket slung (to the fire, between fire and dip) and 185 km/h on legs back to the
helibase (was one 120 km/h).
