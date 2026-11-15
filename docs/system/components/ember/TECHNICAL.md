# EMBER — technical reference

`src/fire/` · owner **A** · decisions D1, D4, D67, D68, D70, D135, S2 · validated vs Anderson (1982), FM10 ≈ 7.9 ch/h ·
checked against `perf/system-design-pass` on 2026-11-11. Deep dive with equations: [`docs/how-fire-works.md`](../../../how-fire-works.md).

## Responsibilities
**Does:** Rothermel (1972) + Albini (1976) rate of spread per fuel model × moisture class × load; directional ROS
field (16 directions, Anderson L/B ellipse, caps); the arrival-time accumulator spread; burn-out and smoulder rule;
spotting; crown proxy; wet cells, firebreaks, extinguishing; fireline intensity / flame length.
**Does not:** import `src.units` or `src.env` (layer rule); decide anything about units; compute the threat map (ARENA).

## Code map
| File | Role |
|---|---|
| `rothermel.py` | `FuelModel`, `rothermel()`, `ros_m_per_min()` (imperial internally, m/min out) |
| `ros_field.py` | `RosTable` (pre-computed per fuel × moisture × load), `directional_ros()` → `ros[16, H, W]` |
| `moisture.py` | moisture class at the hour (afternoon −1 class, night +1) |
| `terrain.py` | slope + upslope bearing, 16-neighbourhood, knight in-between cells |
| `spread.py` | `FireGrid`: state, `step()`, `ignite`, `apply_water`, `make_firebreak`, `fireline_intensity`, `is_out` |

## Interfaces
| Call | Inputs → outputs | Caller |
|---|---|---|
| `FireGrid(...)` | static layers of the window, `RosTable`, config; per cell `extinguish_L`, `edge_burn_cap` and (D183) `smoulder_min`, the minutes a cell may smoulder for a WET neighbour by fuel | ARENA `_setup_world` |
| `set_conditions(ros, ...)` | new `ros[16,H,W]` after wind walk / moisture change | ARENA `_update_conditions` |
| `step(dt_min=1.0) -> StepResult` | sub-steps (Courant ≤ 1, ≤ 4); returns newly burning / burned cells | ARENA `_physics_minute` |
| `apply_water(r, c, litres/minutes)` · `make_firebreak(r, c)` | unit effects | VANGUARD via `WorldContext.fire` |
| `state: u8[H,W]`, `ros`, `wet_left`, `edge_progress`, `burn_age` | read-only views | ARENA (obs, threat), VANGUARD (safety) |
| `fireline_intensity(rows, cols)` | kW/m (Byram) | ARENA info, VANGUARD doctrine (D139) |

## Diagrams
```mermaid
flowchart TB
  subgraph EMBER["EMBER (src/fire)"]
    R["rothermel.py<br/>R0, φw, φs"] --> T["ros_field.RosTable<br/>(fuel × moisture × load)"]
    T --> D["directional_ros()<br/>ros[16,H,W]"]
    M["moisture.py"] --> D
    TR["terrain.py<br/>slope, upslope"] --> D
    D --> G["FireGrid.step()<br/>accumulator · burn-out · spotting"]
  end
  AB["AFTERBURNER front_update (Numba)"] -.-> G
  G --> OUT["state, wet_left, edge_progress"]
```
The ROS field is rebuilt only when wind or moisture changes (wind walk every 15 min); `step()` runs every minute.

```mermaid
stateDiagram-v2
  [*] --> UNBURNED
  UNBURNED --> BURNING: max edge progress ≥ 1 (or spot / ignition)
  UNBURNED --> WET: water
  WET --> UNBURNED: dries out (wet_left = 0)
  WET --> BURNING: front pushes through a drying cell (wet_fade)
  UNBURNED --> FIREBREAK: crew cuts line
  BURNING --> BURNED: flaming time over and no front still on its way
  BURNING --> BURNED: put out by water (D135, stays out)
  NONFUEL --> NONFUEL
```
Cell life cycle. NONFUEL (water, rock, road, bare) never changes.

## Data and state
Per episode: one `FireGrid` (arrays of W × W, ×16 for directional progress). Per process: nothing shared.

## Performance
- Budget (PROJECT.md §15): fire only ≥ 1,000 physics steps/s; measured 1,017 at W 128 (2026-10-22, i7-13650HX).
- In the full env (2026-11-11, W 192, nearest, cProfile, after D158): `FireGrid.step` ≈ 8 ms per decision
  (5 minutes) and `directional_ros` ≈ 12 ms per rebuild (70 rebuilds / 200 decisions): ~10 % of a decision together.
- Re-measure: `uv run python scripts/benchmark.py --window 192`.

## Configuration
`configs/fire.yaml`: fuel models, moisture classes + day cycle, `spread.*` (neighbours 16, caps, noise σ 0.15,
`max_front_wait_min`), `spotting.*`, `crown.*` (🔴 thresholds), `wet.*` (duration, fade, `full_wet_L` = litres for the full wet time D184, `smoulder_allowance_min` by fuel D183, `extinguish_L`), `fireline.*`.

## Tests
`tests/test_rothermel.py`, `test_spread_physics.py`, `test_fire_sanity.py`, `test_smoulder_rule.py`,
`test_wind_walk.py`, `test_accel.py` (Numba = NumPy); `/physics-acceptance` skill; `physics-reviewer` agent.

## Change recipe
Physics change → tests above + `physics-reviewer` · `docs/how-fire-works.md` · §16 row · `sim_version + 1` ·
re-run baselines · if `spread.py` loops change, update the Numba kernel in AFTERBURNER and `scripts/check_accel.py`.

## Known limits and next steps
L/B > 4 fires slightly too wide on the 16-direction grid (D68, 3 strict xfail); diagonal staircase roads leak
through diagonal moves (accepted); spotting is statistical.
