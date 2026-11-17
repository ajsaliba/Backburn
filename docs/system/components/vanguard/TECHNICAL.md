# VANGUARD — technical reference

`src/units/{base,helicopter,engine,crew,handcrew,drone,anchored_line,registry,roaddrive}.py` · owner **A** · rule 6: scripts only, no
learning · decisions D100, D102, D103, D106, D119, D120, D136, D139, D140, D148–D154, D182, D187 · checked against
`feat/viewer-v1-v6b` on 2026-11-17. Deep dive: [`docs/how-units-work.md`](../../../how-units-work.md).

## Responsibilities
**Does:** turn one `(sector, mode)` order per unit into minute-by-minute behaviour with a 1-minute time budget per
tick (travel, fill, drop, spray, cut, walk, refuel); safety rules; interception (arrival map); record the per-minute
`path`, `reason`, `target` for the episode file.
**Does not:** import `src.env`; learn; plan routes itself (WAYFINDER does); change the world except through
`ctx.fire.apply_water()` / `make_firebreak()` and events.

## Code map
| File | Role |
|---|---|
| `base.py` | `Unit` (movement, budget, `set_order`, `mark`/`path`, `report`, `to_frame`), `WorldContext` (+ per-minute caches: `fire_gap`, `local_arrival_min`, `road_escape`, `standoff_cells`), `cell_of` |
| `helicopter.py` | phases landed / flying / filling / dropping / refueling; night grounding; interception target |
| `engine.py` | truck on roads (`roaddrive`) + crew on foot (`walk_router`); ATTACK hose (`hose_reach_m` 120 m since D139, 3 min set-up), LINE, REFILL, RETREAT; safety (D136, D151, D153) |
| `crew.py` | v1 engine crew rules (synthetic maps without roads) |
| `handcrew.py` | hand crew: LINE / RETREAT / HOLD, reuses the engine's walking + line code |
| `drone.py` | SCAN lawnmower, HOLD, RETURN; battery swaps; `revealed` mask |
| `anchored_line.py` | G2 anchored line on a fire isochrone (D149) |
| `registry.py` | **unit registry (D163):** `UNIT_CLASSES` (type → script), `build_unit`, `check_registry` (contract ↔ scripts) |
| `roaddrive.py` | `RoadTrip`: drive a vehicle along a road route at class speeds; re-route when a route cell burns; off-map legs (owned here since D165) |

## Interfaces
| Call | Contract | Caller |
|---|---|---|
| `unit.set_order(sector, mode)` | once per decision; `order_changed` flag | ARENA `step` |
| `build_unit(type, slot, n, units_cfg, leave_min, homes)` | the only way a unit is created (D163) | ARENA `_setup_world` |
| `unit.allowed_modes(night) -> bool[n_modes]` | all modes, or only the stand-down mode (`stand_down_only`) | ARENA masks |
| `unit.check_caught(ctx)` · `unit.revealed` · `unit.airborne_min` · `unit.fuel_left_min()` · `unit.disabled` | asked of ANY unit; the base class gives the neutral answer | ARENA, CHRONICLE |
| `Unit.ground_crew` · `Unit.fights_fire` · `Unit.config_key` · `Unit.home` | class facts read instead of `isinstance` | ARENA, VERDICT, registry |
| `unit.tick(ctx: WorldContext, dt_min=1.0)` | consumes ≤ 1 min of budget | ARENA `_physics_minute` |
| `unit.report(t_min) -> dict` | reason / target / ETA (read-only) | ARENA decision log |
| `unit.to_frame(mode_names) -> dict` | episode `units[]` entry incl. `path` | CHRONICLE, ARENA `info["units"]` |
| `WorldContext` | fire, terrain, threat, arrival, routers, roads, claims, rng | built by ARENA every minute |
| events (`ctx.events`) | types from `contract.EVENT_TYPES` | CHRONICLE frames |

## Diagrams
```mermaid
stateDiagram-v2
  [*] --> landed
  landed --> flying: DROP / REFILL order (daylight)
  flying --> filling: at dip site, bucket empty
  filling --> flying: bucket full (700 L)
  flying --> dropping: over target (interception)
  dropping --> flying: bucket empty → back to dip site
  flying --> refueling: fuel < trip home + reserve
  refueling --> landed: 20 min at base
  flying --> landed: HOLD or night (grounded)
```
Helicopter phases (`self.phase`); each phase spends part of the 1-minute budget, so cycle times are exact.

```mermaid
sequenceDiagram
  participant A as ARENA (minute loop)
  participant E as Engine.tick
  participant C as WorldContext caches
  participant W as WAYFINDER
  participant F as EMBER FireGrid
  A->>E: tick(ctx, 1 min)
  E->>C: local_arrival_min / road_escape / fire_gap (computed once per minute)
  alt crew must retreat
    E->>W: walk_router.route(crew → safe cell, closed=fire+arrival)
  else LINE order
    E->>W: plan anchored line, walk route to next cell
    E->>F: make_firebreak(r, c) when the cell is cut
  else ATTACK order
    E->>W: roads.route(truck → park cell, blocked=burning)
    E->>F: apply_water(r, c, litres)
  end
  E-->>A: path, status, events
```
One engine minute. The safety checks and route questions dominate the cost (see §Performance).

## Data and state
Per episode: unit objects (position, phase, tank, fuel, current order, planned route `walk_wps` / road cells).
Per minute: `WorldContext` caches. Shared between engines: `claims` (no two trucks on one park/target cell).

## Performance
2026-11-11, W 192, nearest-flames, 200 decisions, cProfile, i7-13650HX:
| | before D158 | after D158 |
|---|---|---|
| ms per decision (whole env, profiled) | 209.7 | 87.6 |
| `Engine.tick` share of the step | 79 % | 67 % |
| top unit costs after D158 | — | `_safety_retreat` 27 %, `road_escape`/`open_pieces` 16 %, `local_arrival_min` 10 % |
Re-measure with the profiling loop: reset a `WildfireEnv(split="train")`, play 200 decisions with
`get_policy("nearest")` from seed 11 (random seeds at episode ends) under `cProfile`, sort by `cumtime`.

## Configuration
`configs/units.yaml`: `helicopter.*` (700 L bucket, speeds, endurance, night hours, bases), `crew.*` (walk/drive speed,
safety radii, `direct_attack_max_flame_m`, hose reach and set-up, line rates), `handcrew.*`, `drone.*`, `roads.*`,
`fleet` / `fleet_override`; `crew.nozzle_switch_margin_cells` (2 cells, D187). All 🔴/🟡 in `docs/knowledge/assumptions.md`.

Behaviour notes added 2026-11-15:
- **Helicopter re-check on arrival (D182):** if `choose_target` picks a different cell on arrival, the helicopter first
  flies to the new cell, then drops on it. There is no second re-check, so it can't swing between two cells. Before, it
  dropped from where it stood.
- **Hose nozzle hysteresis (D187):** `Engine._hose_pick` keeps the current sprayed cell and nozzle (`_hose_cell`,
  `nozzle`) while `_hose_keep` holds: crew on foot, cell still BURNING with flames short enough for direct attack (or
  UNBURNED to pre-wet), within hose reach, nozzle still safe. It moves to a new nozzle only for a cell at least
  `nozzle_switch_margin_cells` nearer the attack target. A choice on the same nozzle is taken freely.

## Tests
`tests/test_units.py` (incl. `test_helicopter_refill_cycle_time`), `test_units_4e.py`, `test_engine_roads.py`,
`test_engine_hose.py`, `test_engagement.py`, `test_anchored_line.py`, `test_crew_dither.py`, `test_containment.py`;
`scripts/audit_units.py` (off-road, stacking, speed caps, interception).

## Change recipe
New unit type or mask rule → [`EXTENDING.md`](../../EXTENDING.md) §3 (its own file + one line in `registry.py`; never an
`isinstance` in a caller). New parameter → `configs/units.yaml` + `assumptions.md`; every position change ends with `self.mark()`; reasons only in
`report()`; `physics-reviewer` agent; `docs/how-units-work.md`; §16 row; `sim_version + 1`.

## Known limits and next steps
Cost is now dominated by the per-minute safety analysis (`road_escape` builds a connected-components graph every minute
a truck is near the fire; `_safety_retreat` searches escape routes). Candidates: compute `open_pieces` only around the
fire's box (its closed mask changes every minute, so a memo would rarely hit), and profile `_safety_retreat`'s escape search.
