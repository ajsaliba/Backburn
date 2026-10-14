# Assumptions register (CLAUDE.md rule 4)

Every number the simulator uses that is not a physical constant. 🟡 = published source, approximate
for Lebanon · 🔴 = our assumption → include in the sensitivity analysis. The value lives in the config
file shown; change it there, never in code.

## Fire (`configs/fire.yaml`)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Fuel models | Anderson FM1, FM2, FM4, FM6, FM8, FM9, FM10 | 🟡 | Anderson (1982) GTR-INT-122 |
| WorldCover → fuel | tree→FM10 · shrub→FM4 · grass→FM1 · crop→FM1 · built-up→**FM8** (since 2026-10-14; was FM9) | 🟡/🔴 | FM4 (chaparral) is the usual analogue of Mediterranean maquis; FM8 closed timber litter = burnable but low-spread village/urban interface (team decision) |
| Moisture classes | D1L1 / D2L2 / D3L3 (+ extreme 2/3/4 %, humid D4L4) | 🟡 | Scott & Burgan (2005) GTR-153 |
| Daily cycle | afternoon 12–18 h drier, night 20–06 h wetter | 🔴 | simplification of diurnal RH cycle |
| Wind adjustment factor | 0.2 forest / village (FM8, FM9, FM10) · 0.36 grass · 0.55 maquis · 0.44 garrigue | 🟡/🔴 | Andrews (2012) RMRS-GTR-266; FM8 village 0.2 is ours (houses shelter like a canopy) |
| Flaming time per cell | grass 2 · shrub 8 · forest 20 · village 30 min | 🔴 | PROJECT.md §5.8 (village ours) |
| Spread rule | deterministic arrival-time accumulator, one front per incoming direction, ignite at progress 1 | – | Fix A (team 2026-10-14); per-direction fronts proposed 2026-10-14 |
| Burn-out | flaming time, then keep burning while an UNBURNED neighbour is still being reached; cap `max_edge_burn_min` 360 min after flaming | 🔴 | D2 amended 2026-10-14 (proposed): fronts slower than 30 m per 6 h stop |
| Per-cell ROS noise | lognormal, median 1, σ = 0.15, once per episode | 🔴 | team 2026-10-14; avoids identical octagon fronts |
| Sub-steps | adaptive, Courant ≤ 0.5, max 8 per minute, "active" = within 2 cells of fire | – | team 2026-10-14 (Q5) |
| Slope cap | tan θ ≤ 1.0 (45°) in the slope factor | 🔴 | team 2026-10-14 (Q5); Rothermel's lab slopes were gentle |
| ROS cap | 120 m/min (head capped before the ellipse) | 🔴 | team 2026-10-14 (Q5); Cruz & Alexander rule of thumb ≈ 10–20 % of the 10-m wind |
| Crown-fire proxy | forest cells, current moisture ≤ very dry, 10-m wind ≥ 7 m/s → head ≥ 3.34 × FM10 ROS at midflame 0.4 × U20 (U20 = U10 / 1.15); spotting × 2 | 🟡/🔴 | Rothermel (1991) INT-438 (3.34, 0.4 🟡); thresholds and ×2 ours 🔴; 10-m→20-ft factor 1.15 (Lawson & Armitage 2008) 🟡 |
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
| Truck routing speed factor | grass 1 · crop 0.9 · bare 0.8 · built 0.6 · shrub 0.5 · forest 0.35 · snow 0.2 · water/wetland 0 (impassable) | 🔴 | forest tracks / maquis are slow; only the village *edge* streets are drivable (`crew.routing`) |
| Max drivable grade | 35 % (≈19°) on a 30 m step | 🔴 | 4×4 wildland engines manage ~30–40 % off-road; the 30 m DEM already smooths the steepest bits |
| Village core | built-up cell with 8 built-up neighbours → no truck | 🔴 | old Lebanese village cores have lanes narrower than an engine (~2.5 m) |
| Crew walks from the parked truck | ≤ 6 cells (180 m) | 🔴 | beyond that the order can't be carried out and the crew waits |
| Line production | grass 4 · shrub 1.5 · forest 2 · village 1 m/min | 🔴 | order of magnitude of NWCG hand-crew tables — replace with the table values |
| Safety | retreat if fire ≤ 2 cells, until ≥ 5 cells | 🔴 | §5.4 |
| Drone | 10 m/s · 7×7 cells · 30 min + 10 min swap | 🔴 | §5.8 |

## Viewer flight rules (`web/src/lib/tracks.ts`, visual only — the physics has no altitude)
| Parameter | Helicopter | Drone | Conf. | Reasoning |
|---|---|---|---|---|
| Cruise height above ground | 150 m | 90 m | 🔴 | typical transit height for firefighting helicopters / small UAS |
| Minimum height (terrain ahead) | 60 m | 40 m | 🔴 | clears the next 30 s of terrain |
| Clearance above burning terrain (smoke column) | 110 m | 70 m | 🔴 | flames + hot gases; higher fire ⇒ higher flight |
| Drop height above target | 35 m | — | 🟡 | Bambi-bucket drops are made ~30–50 m above the canopy |
| Hover above water while filling | 18 m | — | 🟡 | bucket on a ~15 m long line |
| Climb / descent rate | 7.5 / 6 m/s | 5 / 4 m/s | 🔴 | |
| Max bank | 29° | 20° | 🔴 | coordinated turn: tan(bank) = v·ω/g |
| Reservoir radius / depth | 260 m / 14 m | | 🔴 | drawn at the scenario's off-map dip site |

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
