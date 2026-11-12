# WAYFINDER — technical reference

`src/units/{pathing,roadgraph,route_memo,grid}.py` · owner **A** (`roaddrive.py` moved to VANGUARD, D165: it moves a unit) · decisions D87 (canonical route), D100,
D101, D123, **D158 (route memo, this pass)** · switch `WILDFIRE_ROUTE_CACHE=0` · checked against
`perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** terrain graph for off-road trucks (`crew.routing`) and for walking (`crew.walking`), road graph for trucks
on roads, quickest route with closed cells, closest reachable cell when the goal is cut off, road-line geometry
(anchors on the OSM polyline), road driving along a route, connected road pieces (`open_pieces`), exact memo of
earlier answers.
**Does not:** decide where a unit wants to go (VANGUARD); know about orders or safety rules.

## Code map
| File | Role |
|---|---|
| `pathing.py` | `GroundRouter`: 8-connected terrain graph built once per episode (CSR + reverse CSR), `route(start, goal, blocked)`, canonical path-back (D87), `nearest_passable`, `step_speed` |
| `roadgraph.py` | `RoadGraph`: road cells (major / minor / track), class speeds, `route`, `minutes_from`, `open_pieces`, anchors (`set_geometry`, `between`) |
| `route_memo.py` | `RouteMemo`, `mask_key`, `enabled()` (D158) |
| `grid.py` | `cell_index` (plain-Python clip, D158) |

## Interfaces
| Call | Contract | Caller |
|---|---|---|
| `GroundRouter(elevation, landcover, cfg)` | built per episode by ARENA: `router` (driving), `walk_router` (walking) | ARENA `_setup_world` |
| `GroundRouter.route(start_xy, goal_xy, blocked: bool[H,W] \| None) -> (waypoints, reaches_goal)` | waypoints = cell centres after the start; last = exact goal point if reached | `crew.py`, `engine.py` `_walk` |
| `RoadGraph(road_class, speed_kmh, bridge_gap_cells)` | built per episode if the tile has roads | ARENA |
| `RoadGraph.route(start_rc, goal_rc, blocked) -> (cells, park_rc)` | park = goal if reachable, else nearest reachable road cell | VANGUARD `roaddrive.py` |
| `RoadGraph.open_pieces(closed) -> int[H,W]` | connected road pieces without closed cells | `WorldContext.road_escape` |
| env `WILDFIRE_ROUTE_CACHE` | `"0"` disables the memo | tests, checks |

## Diagrams
```mermaid
flowchart TB
  Q["route(start, goal, closed)"] --> S{"start cell == goal cell?"}
  S -->|yes| G["[goal], True"]
  S -->|no| K["key = bytes(closed mask)"]
  K --> H{"answer stored for (start, goal point)?"}
  H -->|yes| RET["copy of stored answer"]
  H -->|no| C{"complete distance map stored for start?"}
  C -->|yes| PB["read route back (canonical rule)"]
  C -->|no| DJ["Dijkstra (Numba: stops at goal; SciPy: full)"]
  DJ --> F{"explored every reachable cell?"}
  F -->|yes| SC["store complete map"] --> PB
  F -->|no| PB
  PB --> ST["store answer"] --> RET2["waypoints, reached"]
```
The memo never changes an answer: a key is the exact mask bytes, and a complete distance map is exact everywhere.

```mermaid
classDiagram
  class GroundRouter {
    +factor: f32[H,W]
    +_csr_indptr, _csr_indices, _csr_cost
    +_in_ptr, _in_src, _in_cost
    +memo: RouteMemo
    +route(start, goal, blocked)
    -_distances(b, s, g)
    -_path_back(dist, b, s, end)
  }
  class RoadGraph {
    +speed: f64[H,W]
    +graph: csr_matrix
    +memo: RouteMemo
    +route(start, goal, blocked)
    +open_pieces(closed)
  }
  class RouteMemo {
    +max_masks = 6
    +answer(mask, start, goal)
    +store_answer(...)
    +complete_distances(mask, start)
    +store_complete(...)
  }
  GroundRouter *-- RouteMemo
  RoadGraph *-- RouteMemo
```
One memo per router per episode; both graphs are fixed after construction, so entries never go stale.

## Data and state
Per episode: the graphs (terrain CSR ≈ 290 k edges at W 192) and their memos. The memo keeps the last 6 closed masks
(the fire moves every minute, older masks never come back); each mask holds answers and complete distance maps
(`float64[W²]` ≈ 295 KB each). Typical size: a few MB per router.

## Performance
**Diagnosis** (2026-11-11, W 192, nearest-flames, 200 decisions, i7-13650HX, Numba on):
1,172 route questions; **690 (59 %) exact repeats**; **71 % with an unreachable goal** (full-window search, ~9.6 ms
each) vs 0.4 ms for a reachable one; route search ≈ 25 % of the whole env step.

**Result of D158** (route memo + `cell_index`):
| Measure | before | after | method |
|---|---|---|---|
| 16 train episodes, nearest (586 decisions) | 81.8 ms/decision | 74.2 ms (−9 %) | fingerprint script below |
| 16 train episodes, line_ahead (584 decisions) | 58.0 ms | 54.3 ms (−6 %) | same |
| route-heavy sample (200 decisions): terrain Dijkstra runs | 1,061 | 255 (−76 %) | exact count, memo off/on alternated in one process |
| same sample: road Dijkstra runs | 680 | 624 (−8 %) | exact count |
| same sample: CPU time per decision (warm pair) | 113.3 ms | 58.0 ms (≈ 2×) | `time.process_time`, same process |
| results | sha256 `e19eab2b…` / `593ef922…` | identical | obs, reward, info, masks, recorded frames |
Separate-process wall-clock timings on this laptop swung by up to 2× between identical runs (browser load, power
states), so the route-heavy sample is reported as exact search counts plus CPU time from alternating runs in one
process. Mixed-set noise ≈ ±3 %. The gain depends on how often crews re-plan around a front the goal is behind.

**Fingerprint method** (use it for every "faster, same result" change): run the same seeds with the old code (a
`git worktree` of the base commit) and the new code, hash `obs["grid"]`, `obs["vec"]`, reward, `json.dumps(info,
sort_keys=True)`, `action_masks()` and the recorder's frames into one sha256, and compare. Also run with
`WILDFIRE_ROUTE_CACHE=0` to show the memo itself changes nothing.

## Configuration
`configs/units.yaml`: `crew.routing` (speed factors, `max_grade`, `village_core_neighbours`), `crew.walking`,
`roads.speed_kmh`, `roads.bridge_gap_cells`, `roads.offmap_speed_kmh`. `MAX_MASKS = 6` is a code constant (memory
bound, not a physical number).

## Tests
`tests/test_route_memo.py` (memo on = memo off on ties, water, village, walls of fire, repeats; copies; bounded size;
`cell_index` = `np.clip`), `tests/test_pathing.py`, `tests/test_roads.py`, `tests/test_road_line.py`,
`tests/test_accel.py::test_routes_identical`.

## Change recipe
- Graph construction changes → the memo is per router, nothing to do; never mutate a graph after construction
  (if you must, create a new `RouteMemo`).
- New route question type → key it by everything the answer depends on (start cell, exact goal point if the answer
  contains it, closed mask).
- Any change → fingerprint check above; `docs/how-units-work.md` routing section.

## Known limits and next steps
`open_pieces` (SciPy connected components on the road graph, every minute a truck is near the fire) is now the main
WAYFINDER cost (≈ 2 ms, once per minute). Its closed mask (burning + arrival ≤ limit) changes every minute, so a memo
would rarely hit; a cheaper option is a union-find restricted to the fire's box. A* would cut reachable searches further but changes
which equal-cost route is chosen unless the canonical rule is preserved, so it was not done.
