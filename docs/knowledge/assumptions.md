# Assumptions register (CLAUDE.md rule 4)

Every number the simulator uses that is not a physical constant. 🟡 = published source, approximate
for Lebanon · 🔴 = our assumption → include in the sensitivity analysis. The value lives in the config
file shown; change it there, never in code.

## Fire (`configs/fire.yaml`)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Fuel models | Anderson FM1, FM2, FM4, FM6, FM9, FM10 | 🟡 | Anderson (1982) GTR-INT-122 |
| WorldCover → fuel | tree→FM10 · shrub→FM4 · grass→FM1 · crop→FM1 · built-up→FM9 | 🟡/🔴 | FM4 (chaparral) is the usual analogue of Mediterranean maquis; FM9 for village gardens is ours (D-M1) |
| Moisture classes | D1L1 / D2L2 / D3L3 (+ extreme 2/3/4 %, humid D4L4) | 🟡 | Scott & Burgan (2005) GTR-153 |
| Daily cycle | afternoon 12–18 h drier, night 20–06 h wetter | 🔴 | simplification of diurnal RH cycle |
| Wind adjustment factor | 0.2 forest / village · 0.36 grass · 0.55 maquis | 🟡 | Andrews (2012) RMRS-GTR-266 |
| Flaming time per cell | grass 2 · shrub 8 · forest 20 · village 30 min | 🔴 | PROJECT.md §5.8 (village ours) |
| Crossing-time cap | 60 min | 🔴 | D2 |
| Max L/B ratio | 8 | 🔴 | common cap in FARSITE-type models |
| Wet duration k | 30 min | 🔴 | §5.8 |
| Spotting | > 6 m/s, 0.004 /cell/min at 12 m/s, 2–5 cells, σ 0.7 cells sideways | 🔴 | §5.3 "small probability" |

## Units (`configs/units.yaml`)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Bucket | 700 L | 🟡 | news/interviews (Huey II, AB 212) |
| Fill time | 1.5 min | 🟡 | industry |
| Helicopter speed | 2 km/min | 🔴 | check Huey II spec |
| Drop time over target | 0.5 min | 🔴 | |
| Coverage | 1 L/m² → 1 cell per drop | 🟡 | §5.8 |
| Drop error σ / drift | 12 m / 3 m per m/s | 🔴 | |
| Endurance / refuel / reserve | 120 / 20 / 10 min | 🔴 | §5.8 |
| Night grounding | 18:00–06:00 | 🟡 | §5.8 simplified |
| Helibase distance | 12 km | 🔴 | |
| Truck tank | 1,500 L | 🔴 | light wildland engine |
| Water per wetted cell | 200 L, 1 cell/min | 🔴 | §5.8 |
| Hose reach | 3 cells (90 m) | 🔴 | hose lay from the truck |
| Crew refill | travel + 10 min | 🔴 | §5.8 |
| Walk / drive speed | 3 / 15 km/h × Tobler slope factor | 🔴 | §5.8; Tobler (1993) hiking function |
| Line production | grass 4 · shrub 1.5 · forest 2 · village 1 m/min | 🔴 | order of magnitude of NWCG hand-crew tables — replace with the table values |
| Safety | retreat if fire ≤ 2 cells, until ≥ 5 cells | 🔴 | §5.4 |
| Drone | 10 m/s · 7×7 cells · 30 min + 10 min swap | 🔴 | §5.8 |

## Scenario (`configs/scenario.yaml`) and reward (`configs/reward.yaml`)
| Parameter | Value | Conf. |
|---|---|---|
| Wind speed | 2–12 m/s | 🔴 |
| Wind direction | 60 % from 250° ± 30° (sea breeze) · 40 % from 90° ± 35° (easterly) | 🔴 |
| Hot dry wind (Oct 2019-like) | 20 %: 8–12 m/s from the east, very dry | 🔴 |
| Moisture probabilities | 0.3 / 0.4 / 0.3 | 🔴 |
| Dispatch delay | 15–30 min | 🔴 §5.7 |
| Dip-site distance | 5–15 km (unless a real sea/reservoir is in the window) | 🔴 §5.7 |
| Value weights | village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3 | 🔴 §5.2 |
| V_norm | 10 | 🔴 |
