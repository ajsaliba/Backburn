# How the units work (`src/units/`)

**Purpose.** The commander only says *where* (sector 0–63) and *what* (mode). The unit scripts turn that
into realistic behaviour with real travel, fill, refuel and work times. Units never learn (decision 2026-10-11).

Every physics minute the env calls `unit.tick(ctx)`. A tick has a **1-minute time budget**; each phase
(flying, filling, dropping, cutting, spraying, swapping) spends part of it, so a refill cycle takes exactly
`2·d/v + fill + drop` minutes (tested). Positions are metres from the window's top-left corner; the
helibase and far dip sites are off-map points.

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
amount, so only the random error (σ = 12 m) remains. 700 L at 1 L/m² ≈ one 900 m² cell.
**Costs:** every airborne minute counts in `flight_min` (reward −0.001/min) and burns fuel.

## Engine crew (`crew.py`) — truck with 1,500 L, 3–5 people
| Mode | Behaviour |
|---|---|
| LINE | Plan the 16 cells of the sector edge that faces the fire's centroid; walk along it cutting a firebreak at the fuel's line rate (grass 4 · shrub 1.5 · forest 2 m/min); skip cells that can't be cut |
| ATTACK | Drive to a stand-off point at hose reach (3 cells) from the nearest burning cell of the sector; spray 1 cell/min at 200 L each (extinguishes it → WET); auto-refill when the tank is empty |
| REFILL | Drive to the nearest water point (village hydrant, reservoir), fill for 10 min, wait there |
| RETREAT | Drive back to the staging point (placed 1.5 km upwind of the ignition) |

**Safety (always on):** if any burning cell is within 2 cells, the crew moves directly away until the fire is
≥ 5 cells away, then resumes. If the cell under the crew still ignites, the crew is **caught**: −10 reward,
event `caught`, crew out for the rest of the episode.
**Speed:** truck 15 km/h when > 3 cells away, walking 3 km/h near the work, both × Tobler's slope factor
`exp(−3.5·|s + 0.05|) / exp(−0.175)` (s = slope along the direction of travel).

## Drone (`drone.py`) — 10 m/s, 7×7-cell camera footprint, 30 min battery
SCAN flies serpentine lanes 7 cells apart over the sector and loops; HOLD hovers over the sector centre;
RETURN lands at staging. It flies in 3-cell hops and marks every footprint it passes in `revealed`
(used for the seen mask in v2). Battery swap (10 min) when the remaining battery < time home + 2 min.
Flies at night (thermal).

## Masks (in the env)
Helicopters at night → only HOLD. Caught crews → only RETREAT. Disabled drones → only RETURN.

## Questions the instructor may ask
1. *Why scripts and not learning per unit?* Hierarchical control: the commander learns allocation; scripts make
   each order debuggable and keep the action space at 64 × modes per unit.
2. *Where does refill timing enter the decision?* The status vector shows water/fuel fractions and statuses, so
   the commander can learn that a helicopter just sent to refill is unavailable for ~8 min.
3. *Can a crew be trapped?* Yes, by fast wind-driven spread or spotting: the safety rule can be outrun, and that
   costs −10.
