# Assumptions register (CLAUDE.md rule 4)

Every number the simulator uses that is not a physical constant. 🟡 = published source, approximate
for Lebanon · 🔴 = our assumption → include in the sensitivity analysis. The value lives in the config
file shown; change it there, never in code.

## Fire (`configs/fire.yaml`)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Fuel models | Anderson FM1, FM2, FM4, FM6, FM8, FM9, FM10 | 🟡 | Anderson (1982) GTR-INT-122 |
| Flame length | L = 0.0775 · I^0.46 (L in m, I in kW/m), I = I_R · (384/σ) · R; R = the speed of the cell's own part of the front (`fire.fireline.*`) | 🟡 | Byram (1959); flaming residence time, Anderson (1969); within 7 % of Anderson (1982) flame lengths for all 7 fuel models (`tests/test_engagement.py`) |
| WorldCover → fuel | tree→FM10 · shrub→FM4 · grass→FM1 · crop→FM1 · built-up→**FM8** (since 2026-10-14; was FM9) | 🟡/🔴 | FM4 (chaparral) is the usual analogue of Mediterranean maquis; FM8 closed timber litter = burnable but low-spread village/urban interface (team decision) |
| Moisture classes | D1L1 / D2L2 / D3L3 (+ extreme 2/3/4 %, humid D4L4) | 🟡 | Scott & Burgan (2005) GTR-153 |
| Daily cycle | afternoon 12–18 h drier, night 20–06 h wetter | 🔴 | simplification of diurnal RH cycle |
| Wind adjustment factor | 0.2 forest / village (FM8, FM9, FM10) · 0.36 grass · 0.55 maquis · 0.44 garrigue | 🟡/🔴 | Andrews (2012) RMRS-GTR-266; FM8 village 0.2 is ours (houses shelter like a canopy) |
| Flaming time per cell | grass 2 · shrub 8 · forest 20 · village 30 min | 🔴 | PROJECT.md §5.8 (village ours) |
| Spread rule | deterministic arrival-time accumulator, one front per incoming direction, ignite at progress 1; **16 directions** = 8 grid + 8 knight neighbours (`spread.neighbours: 16`); a knight move needs fuel (UNBURNED/BURNING) in the 2 cells it passes between | – / 🔴 | Fix A (team 2026-10-14); per-direction fronts proposed 2026-10-14; 16 neighbours = SIM-V2 S2 (team 2026-10-18), via rule ours (keeps 1-cell lines/roads/wet strips as barriers) |
| Burn-out | flaming time, then keep burning while an UNBURNED neighbour (incl. a knight target) is still being reached; cap `max_edge_burn_min` after flaming, **per fuel since S10: grass 360 · shrub 360 · forest 360 · village 360 min** (sim-v1 values) | 🔴 | D2 amended 2026-10-14; S10 mechanism 2026-10-18. Shorter caps stop ordinary slow fronts (the wait is set by the NEXT cell): FM6/FM10 backing need up to 385/424 min per 30 m; grass at 180 stopped grass→forest entry when backing (1–4 m/s) or downhill (10–20°) in 4–130 of 144 edge cells (physics review 2026-10-18). Numbers wait for a team decision (target-fuel cap proposed) |
| Smoulder rule X (target fuel) | a front keeps its source burning only if it arrives ≤ **120 min** after the source's flaming time (`spread.max_front_wait_min`) | 🔴 | team 2026-10-21 (D67). Evidence: validation sweep X = 60/120/240 (`experiments/*_diag_smoulder_*`, `docs/audit/simv2/phase1b.md`): 120 cuts cells still burning at 6 h by 63 %, keeps villages burning under strong wind, burned area −4 %. No field source: a modelling choice for how long heavy fuel at a fire edge keeps a slow front alive |
| Per-cell ROS noise | lognormal, median 1, σ = 0.15, once per episode | 🔴 | team 2026-10-14; avoids identical octagon fronts |
| Sub-steps | adaptive, Courant ≤ 1.0, max 4 per minute, "active" = within 2 cells of fire | – | team 2026-10-14 (Q5: 0.5 / 8); 1.0 / 4 measured equally accurate 2026-10-15 (REVIEW_ROUND2 claim 3, §16) |
| Slope cap | tan θ ≤ 1.0 (45°) in the slope factor | 🔴 | team 2026-10-14 (Q5); Rothermel's lab slopes were gentle |
| ROS cap | 120 m/min (head capped before the ellipse) | 🔴 | team 2026-10-14 (Q5); Cruz & Alexander rule of thumb ≈ 10–20 % of the 10-m wind |
| Crown-fire proxy | forest cells, current moisture ≤ very dry, 10-m wind ≥ 7 m/s → head ≥ 3.34 × FM10 ROS at midflame 0.4 × U20 (U20 = U10 / 1.15); spotting × 2 | 🟡/🔴 | Rothermel (1991) INT-438 (3.34, 0.4 🟡); thresholds and ×2 ours 🔴; 10-m→20-ft factor 1.15 (Lawson & Armitage 2008) 🟡 |
| Max L/B ratio | 8 | 🔴 | common cap in FARSITE-type models. **Grid limit (2026-10-18):** with 16 directions the burned shape matches Anderson's L/B within ±25 % up to L/B ≈ 3 (FM1 5 m/s: 1.02×); above ~4 it stays too narrow (FM4 5 m/s 1.28×, FM1 10 m/s 1.71×, FM4 10 m/s 2.63×) — `scripts/diag_fire_direction.py` |
| Wet duration k | **90 min** (was 30; `fire.wet.duration_min`) · fade-in over the last **1/3** (`fire.wet.fade_fraction`) | 🔴 assumption | D135 (Batch 1, 2026-11-08): pre-wetting **delays** (D1: cells next to a WET cell smoulder until it dries); the spread into a drying cell rises linearly 0 → full over the last third. Sensitivity 45 / 135 min. Plain water (no retardant), Mediterranean summer; no published per-cell persistence used |
| Smoulder allowance next to water (D183) | minutes past the flaming time a cell may smoulder for a WET neighbour: grass **10**, shrub/maquis **30**, forest **60**, village **60** (`fire.wet.smoulder_allowance_min`) | 🔴 | **Origin:** the order of magnitude follows the Rothermel / Anderson (1969) residence time (grass flames < 1 min, shrub a few, timber litter and duff much longer, so heavier fuel smoulders longer) + our assumption for the numbers. Replaces the flat 120 min (D67) in the wet rule only |
| Put-out cell | a BURNING cell that received `extinguish_L` effective litres → **BURNED for good** + `extinguish` event | 🔴 assumption | D135: knocked-down fuel counts as consumed (no re-ignition of the same cell; a real mop-up would also stop it). Before: → WET → fuel again after 30 min |
| Training start hour | 1/3 in 07:00–16:00, rest uniform over 16:00–07:00 (53 % outside 06–18) | 🔴 | team 2026-10-21 (D69): matches the frozen sets' day / dusk / night thirds (val 52 % outside 06–18). Was 75 % in 08–18 (team 2026-10-15) |
| Crew escape directions | 16 directions checked, `retreat_clearance + 1` cells away | 🔴 | ours (2026-10-15, D15); escape is a straight line at truck speed that ignores impassable cells and wind (limitation) |
| Threat map grid | `scenario.threat.pool: 2`: 60 m blocks; block ROS = mean over cells with ROS > 0, wet delay = smallest among cells that can still burn | 🔴 | ours (2026-10-24, D88): the agent sees 60 m anyway; measured: mean difference 0.09 vs the 30 m map, same escape verdict on 60/60 val fires |
| Effective water to put out a burning cell (D4) | grass 350 · shrub 700 · forest 700 · village 700 L | 🔴 | team 2026-10-14 (Q6); kept for v1 (REVIEW_ROUND2 D3). **Check against USFS coverage levels:** coverage level N = N US gal per 100 ft² (NWCG glossary, "coverage level"; levels 1–6, > 6 for heavy fuels) = N × 0.407 L/m² = N × 367 L per 900 m² cell → ours ≈ CL 1 (grass) and CL 2 (others), the optimistic end: Lebanese pine with maquis understory is likely CL 3–4 (review estimate; the fuel-model → coverage-level table in the NWCG Incident Response Pocket Guide, PMS 461, is **not yet verified** — USFS drop-test PDFs could not be downloaded). Sensitivity run planned at 1,050 / 1,400 L (≈ CL 3 / 4) |
| Spotting | > 6 m/s, 0.004 /cell/min at 12 m/s, 2–5 cells (surface) / **2–20 cells (crown cells, 600 m)**, σ 0.7 cells sideways | 🔴 | §5.3 "small probability"; only cells still in their flaming time throw embers (2026-10-15); crown range team 2026-10-21 (D70), order of magnitude from crown-fire spotting reports |

## Units (`configs/units.yaml`)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Bucket | 700 L | 🟡 | news/interviews (Huey II, AB 212) |
| Fill time | 1.5 min | 🟡 | industry |
| Helicopter speed | ~~2 km/min~~ → 150 / 185 km/h (D219, see Phase 5 rules) | 🔴 | check Huey II spec |
| Drop time over target | 0.5 min | 🔴 | |
| Coverage | 1 L/m² → 1 cell per drop | 🟡 | §5.8 |
| Drop error σ / drift | 12 m / 3 m per m/s | 🔴 | |
| Endurance / refuel / reserve | 120 / 20 / 10 min | 🔴 | §5.8 |
| Night grounding | 18:00–06:00 | 🟡 | §5.8 simplified |
| Helibase | real tiles: nearest of Beirut / Rayak / Hamat / Kleyate Air Base, true bearing + distance; synthetic maps: 8–25 km, random bearing | 🟡 / 🔴 | D101 (Wikipedia coordinates; squadron lists disagree) |
| Off-map dip sites | sea (nearest OSM coastline vertex), Lake Qaraoun (1,190 ha, near shore = centre moved by √(area/π)), Chabrouh dam point | 🟡 | D101 (Wikipedia, GlobalSecurity) |
| Dip size rule | window water body ≥ 30 cells holding a 3 × 3 all-water block | 🔴 | D101 |
| Engine road speeds | major 40 · minor 25 · track 15 km/h, no slope factor | 🔴 | D101 (same as the viewer's D93) |
| Water point on the road | nearest drivable road cell within 30 m | 🔴 | D101 (D95 rule) |
| Helicopter turnout | 15–30 min after the alarm (was 5–10) | 🔴 | D100 §3, in since 4d (D119): military crews not on standby |
| Default fleet | 3 heli · 4 engines · 0 hand crews · 3 drones in 13 slots 3 · 4 · 3 · 3; also the override of every episode (replaces the frozen sets' 2 · 2 · 2) | 🟡 | D103, D119 |
| Engine crew walk limit | ≤ 500 m (straight) from the parked truck | 🔴 | D119 |
| No stacking | parks ≥ 2 cells apart, ATTACK targets ≥ 4 cells apart | 🔴 | D119 |
| Road gaps | pieces ≤ 2 empty cells apart are joined | 🔴 | D119 (OSM rasterisation breaks) |
| Off-map engine leg | straight, 40 km/h | 🔴 | D119 (roads outside the window not loaded) |
| Engine refill | 3 min hook-up + tank / 500 L/min (= 9 min for 3,000 L) | 🔴 | D100 §3, D119 |
| Interception | target = unburned sector cell the fire reaches soonest after the unit's ETA; ties 5 min; engine ETA = straight distance at 20 km/h + 2 min set-up | 🔴 | D120 |
| Arrival safety | crews on foot and trucks leave a cell the fire reaches within 10 min | 🔴 | D120 |
| Fleet sampler (training) | heli 1–3 · engine 1–4 · hand crew 0–3 · drone 0–3, uniform; off by default | 🔴 | D102 |
| Hand crew | **8 people** (`units.handcrew.crew_size`; 7–10; G1 gate also at 5 / 12), hand tools, no water; turnout 10–20 min; walk 3 km/h × Tobler × land-cover walk factor (tree 0.6 · shrub 0.4 · grass 1 · crop 0.9 · built 1 · bare 0.8 · snow 0.4 · water/wetland 0); no step steeper than 100 %; line rate = per-person rate × crew size (D148) | 🔴 | D102 (walking used from 4d) |
| Extra dip sites | 9 named OSM reservoirs/lakes in Lebanon that hold a 3 × 3 block (Mseilha, Nahr el Moussa, Marj el Khail, Brissa, Taanayel, Birket Jabbour, Al Awali, Bnashi, Zaarour); seasonal level unknown | 🟡/🔴 | team 2026-10-30, `scripts/fetch_dip_sites.py` |
| Helicopter delivery efficiency | 0.5 (drift + canopy interception) → 350 effective L per drop | 🔴 | team 2026-10-14 (D4) |
| One crew | one engine + **5 people** (`units.crew.crew_size`; 4–6) | 🔴 | **Lebanese context**: a Civil Defence truck crew (Charbel 2026-11-10, G1, D148); was ~15–20 people (team 2026-10-14, Q6) |
| Truck tank | 3,000 L (was 1,500) | 🟡 | D100 §3, in since 4d (D119) |
| Hose spray | 200 L per minute on one target cell, delivery efficiency 1.0 (a forest cell takes ~4 min / 700–800 L) | 🔴 | §5.8; D4 team 2026-10-14 |
| Civil Defense station | nearest village ≥ 6 built-up cells in the tile (384² since D90; else off-map 5 km); turnout 5–10 min | 🔴 | team 2026-10-14 |
| Hose reach | **120 m straight line**, truck cell centre → sprayed cell centre (`units.crew.hose_reach_m`; was 90 in D136); v1 rule without roads: 3 cells Chebyshev (`hose_reach_cells`) | 🔴 | D139, handoff 2026-11-08: progressive hose lay; real lays run 100–300 m |
| Direct attack limit | flames < **2.4 m** for engines and helicopters, < **1.2 m** for hand crews (`direct_attack_max_flame_m`). Above: wet ahead or cut line only | 🔴 | D139; NWCG Fireline Handbook / Fire Behavior Field Reference Guide hauling chart: < 4 ft hand tools direct, 4–8 ft equipment, > 8 ft indirect |
| Truck stand-off | max(**1 cell**, **4 ×** the longest flame within **3 cells**), rounded up to whole cells (`units.crew.standoff.*`) | 🟡 factor / 🔴 rest | D139; NWCG Incident Response Pocket Guide: safety-zone separation ≈ 4 × flame height (Butler & Cohen 1998) |
| Roadside-only hose work | at wind ≥ **6 m/s** the crew stays at the truck (`units.crew.roadside_only_wind_mps`) | 🔴 | D139; embers and fast flanks can cut off a crew on a hose lay |
| Hand crew | 3 per episode; transport on roads, walks ≤ 500 m, no water, same per-person line rate as engine crews, 8 people | 🔴 | D140, handoff 2026-11-08 |
| Hose set-up | **3 min** per new nozzle position, walking the hose out included (`units.crew.hose_setup_min`, was `setup_min` 2 in the ETA only) | 🔴 | D136 |
| Nozzle switch margin (D187) | **2 cells (60 m)** nearer the attack target before the crew moves its hose to a new nozzle (`units.crew.nozzle_switch_margin_cells`) | 🔴 | **Origin:** our assumption: a new nozzle costs a 3 min set-up, so a switch must gain clearly; 2 cells removes the bank_28 back-and-forth and keeps the gate at 17 % (2026-11-15) |
| Viewer drop hover (D188) | **0.5 min** over the target before the water leaves (`web/src/lib/tracks.ts` `DROP_MIN`) | 🔴 | **Origin:** mirror of `configs/units.yaml` `heli.drop_min` (not in the episode file: `docs/audit/viewer/DATA_REQUESTS.md` #6); change both together |
| Viewer front slack + overlay band (D188) | smooth front's blended times within **1.5 min** of the cell's recorded minutes (`Terrain.tsx` `FRONT_SLACK`); overlay colours blend **0.2 cell** each side of an edge (`OVERLAY_BAND`) | 🔴 | **Origin:** our choice by eye (Charbel 2026-11-15: smooth, blended look) inside the draw check's tolerance (cell core, ±3 min) |
| Viewer forest density (D188) | **30** trees per full-canopy cell (was 24, + 25 %), budgets + 25 %; full tree models to **600 m** Medium / **900 m** High (was 380 / 600) | 🔴 | **Origin:** Charbel 2026-11-15 (+20–30 %, more detail while the default view stays ≥ 60 fps: Medium 65 fps, RTX 4050) |
| Tile type rules (D189) | reserve / forest: tree ≥ **50 %** and built-up < **5 %** (or any cedar cell); forest + villages: tree ≥ **15 %** and built-up ≥ **2 %**; else farmland + scrub. Place name only within **1.5 ×** half a tile of the centre (`scripts/tile_profiles.py` `TYPE_RULES`) | 🔴 | **Origin:** by eye, so each type holds several tiles (the first try, tree ≥ 30 % and built-up < 2 %, put only Chouf in reserve / forest: every 11.5 km tile has villages). Labels only, the simulator never reads them |
| Viewer bucket pendulum (D191) | line **10.7 m** hook → bucket centre, bucket **80 kg** empty + the recorded water, drag area **1.5 m²**, damping **12 %** of critical, still air (`web/src/lib/tracks.ts` `BUCKET`) | 🔴 | **Origin:** 700–1,000 L Bambi buckets weigh ~50–100 kg with the line; a ~1.4 m bell has Cd ≈ 1. Gives ~51° trail empty / ~7° full at 33 m/s, period 6.6 s. Visual only |
| Viewer crew file + line strip (D191) | crew in single file **2.4 / 4.5 / 6.3 m** behind the lead (hand crew: 8 drawn of ~20, to 12.9 m), stride **1.4 m**; LINE strip **1.2 m** scraped inside a **3 m** cleared band; "at the cell" = within **25 m** of its centre; a crew recorded within **5 m** of the truck's centre stands in a row **5.5 m** out from it (`Units.tsx` `FILE_M`, `AT_TRUCK_M`, `SIDE_M`, `UnitModels.tsx` `STRIDE_M`, `FireLines.tsx`) | 🔴 | **Origin:** hand lines are scraped 0.6–1.2 m to mineral soil with fuel cleared beside them; ~2 m between walking firefighters. Visual only: the cell state is the record |
| Viewer unit model sizes (D192) | helicopter airframe **×1.13** of the file (Bell 212 / Huey II: 12.9 m long, 4.4 m tall), main rotor **14.6 m**, tail rotor **2.6 m**; army truck **×1.08** (6.6 m); firefighter as modelled (1.83 m) (`web/src/lib/unitAssets.ts`) | 🔴 viewer: Bell 212 published dimensions, configs/units.yaml "Huey II / AB 212" |
| Viewer firefighter motion (D192) | Walk clip **1.4 m** per cycle; dig stroke **1.6 s** (lift 65 %, chop 15 %); dig / hose poses (spine **0.3–0.55 rad**, arms **0.9–1.9 rad**); **2** on the hose, the others wait; poses not updated beyond **700 m**; crew drawn on the tailgate line within **7 m** of the truck (`UnitModels.tsx`, `Units.tsx`) | 🔴 viewer look |
| Viewer helibase (D192) | pads **22 m** apart (rotor 14.6 m + 7.4 m), decks **15 m** square, **0.3 m** high, **12** green edge lights each; turned to frame 0's wind; parked within **80 m**, blend to **600 m**, turn into the wind below **30 m** AGL; hangar **26 × 26 × 10.6 m**, bowser **≈ 2,700 L**, water tank **6 × 4.5 m**, floodlights **16 m**, access road **6 m × 320 m** (`lib/helibase.ts`, `Logistics.tsx`) | 🔴 viewer |
| Viewer truck parking (D193) | trucks stacked on one recorded point: three lanes **4 m** apart, rows **10 m** deep (`Units.tsx` `PARK_LANE_M`, `PARK_ROW_M`) | 🔴 viewer |
| Viewer fire light (D193) | orange point light at the fire: **12 %** of its strength in full sun, full at night, reach **900 m** (was 2.6 km at full strength day and night) (`web/src/components/Fire.tsx`) | 🔴 viewer look |
| Viewer fire look (D195) | cell shapes: B-spline over 3x3 cells, warp <= ~0.3 cell, core 0.2 cell exact; heat band cooling 1.5 + 0.35 x flaming min; grass 7 flames/cell (1.6 m), shrub 4 (5 m), crown flames 1.9 x trunk; embers 6 per emitter, <= 2400; plumes <= 5, base 28 m, thin below 1.5 km; steam 1 sim-min; fire light 1500 at night; scraped-cell halo 38 %; parcels 45 % contrast (`web/src/components/Terrain.tsx`, `Fire.tsx`, `web/src/lib/patch.ts`) | 🔴 viewer look |
| Viewer unit timing (D195) | trapezoid speed profile inside a minute, 25 % of the minute to change speed at each end (peak <= 1.33 x the minute's mean) (`web/src/lib/tracks.ts`) | 🔴 viewer look |
| Viewer road joins + station pad (D190) | road ends < **20 m** from another drivable road are joined (`web/src/lib/roads.ts` `JOIN_M`); each station on a levelled pad of **20 m** radius, blended back to the terrain by 48 m (`web/src/lib/terrain.ts` `STATION_PAD_M`) | 🔴 | **Origin:** 20 m = within the same or the next 30 m cell, where the simulator's road raster is continuous; ends 20–60 m away are mostly real dead ends (measured on Chouf and Bentael). Pad: water tower 14.3 m from the centre + its size, road 16 m in front. Visual only |
| Nozzle | the crew stands next to the sprayed cell (stream ≈ one cell), not burning, in the black or ≥ 10 min from the fire by the local estimate | 🔴 | D136 |
| Crew refill | travel + 10 min | 🔴 | §5.8 |
| Walk / drive speed | 3 / 15 km/h × Tobler slope factor | 🔴 | §5.8; Tobler (1993) hiking function |
| Truck routing speed factor | grass 1 · crop 0.9 · bare 0.8 · built 0.6 · shrub 0.5 · forest 0.35 · snow 0.2 · water/wetland 0 (impassable) | 🔴 | forest tracks / maquis are slow; only the village *edge* streets are drivable (`crew.routing`) |
| Max drivable grade | 35 % (≈19°) on a 30 m step | 🔴 | 4×4 wildland engines manage ~30–40 % off-road; the 30 m DEM already smooths the steepest bits |
| Village core | built-up cell with 8 built-up neighbours → no truck | 🔴 | old Lebanese village cores have lanes narrower than an engine (~2.5 m) |
| Crew walks from the parked truck | ≤ 6 cells (180 m) without a road layer (v1 terrain driving); 500 m on roads (D119) | 🔴 | beyond that the order can't be carried out and the crew waits |
| Line production | **per-person rate × crew size**: 0.0704 m/min per person in grass, shrub and forest (engine crew of 5 → 0.35 m/min, 85 min per 30 m cell; hand crew of 8 → 0.56 m/min, 53 min per cell); village 0.05 per person (no table) | 🟡 grass/shrub/forest · 🔴 village · 🔴 crew sizes (Lebanese context) | G1 (D148): NWCG *Fire Line Production Rate Tables* (2021, the tables of PMS 210 *Wildland Fire Incident Management Field Guide*, from San Dimas Tech Tip 1151-1805P *Fireline Production Rates*, 2011): sustained rate of a 20-person Type II crew, **indirect** line, 4.2 ch/h (range 2.7–5.7) in fuel models 1–6 and 8–10 alike; ÷ 20 = 0.21 ch/h = 0.0704 m/min per person (1 ch = 20.117 m). Type II, not Type I (hotshots): Lebanese crews are not specialised line crews; indirect, not direct: LINE cuts line ahead of the fire. NWCG's per-person *initial-action* table is not used ("do not use these rates to estimate sustained line construction"). Was grass 4 · shrub 1.5 · forest 2 · village 1 m/min per crew |
| Safety | retreat if fire ≤ 2 cells, until ≥ 5 cells | 🔴 | §5.4 |
| Drone | 10 m/s · 7×7 cells · 30 min + 10 min swap | 🔴 | §5.8 |

## Learning (`configs/training.yaml`, D207; numbers are starting points until a run measures them)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Algorithm | MaskablePPO (sb3-contrib), γ = 0.99 (contract `GAMMA`) | – | discrete factored action (26 dims) + masks; PROJECT.md §6 |
| Network (`SectorCNN`) | conv 3×3 (32) → conv k = s = 12 at W 192 (64) → 8×8 → linear 256; vec → 64; heads pi [256], vf [256] | 🔴 | one feature cell per action sector; small so it trains fast |
| Workers | `n_envs: auto` = logical CPUs − 2 (`reserve_cpus`), at most 12 (`max_envs`); a fixed number pins it | 🔴 | the learner + OS need ~2 cores; memory caps it on 16 GB: 12 on the 20-thread i7-13650HX, 10 on a 12-thread laptop |
| Rollout | n_steps 256 × n_envs (12 → 3,072 decisions per update) (≈ 1.6 GB float32 obs), batch 512, 4 epochs | 🔴 | memory on 16 GB; the removed code ran out of memory with float32 at 14 × 512 |
| PPO | lr 3e-4 (1e-4 after BC), decaying linearly over the whole run to 10 % (`lr_final_fraction`), GAE λ 0.95, clip 0.2, entropy 0.005, vf 0.5, grad-norm 0.5, target KL 0.15 (joint over 26 dims ≈ 0.006 per dim; 0.03 stopped every update in its first epoch, D211) | 🔴 | SB3 defaults; entropy halved because it is summed over 26 dims; smaller lr so PPO does not wipe the cloned policy |
| Behaviour cloning | teacher `nearest`, 12,000 decisions (uint8 grid ≈ 1.5 GB), 8 epochs, batch 256, lr 3e-4, value weight 0.5 | 🔴 | `nearest` caught the fewest crews of the rules on val (0.10 vs 0.13 per episode, 2026-11-15) |
| Run budget | 72 h wall clock (`budget.hours`) × 75 decisions/s (`budget.decisions_per_s`, measure on the training machine) = 19.44 M decisions ≈ 480k episodes; stop at 72 h (`stop_at_hours`) | 🟡 / 🔴 | team 2026-11-20: three days, day and night; 75 = §15 floor at W 192; mean episode 36 decisions (`full`) / 47 (`calm`) (D210) |
| Curriculum | calm 10 % (wind 2–6 m/s, no hot-dry wind, no shift, wetter, daytime) → windy 20 % (2–9 m/s, hot-dry 0.1, day 0.6, fleet sampler) → full 70 % (scenario.yaml + fleet sampler) of the budget's decisions | 🔴 | 38 % of val fires escape whatever the rules do; such fires early on add only noise. Most of a long run on the real mix; ≈ 45 % of episode time at night (D210) |
| Training logs | `logging`: INFO files, one episode block per episode per worker, no per-decision lines, simulator modules at WARNING, 50 MB × 4 rotated files per log | 🟡 | ~1 KB per episode block → ~40 MB per worker over 72 h (D213) |
| Checkpoints | every 500k decisions (one model.zip = 45.6 MB) | 🟡 | ~39 files ≈ 1.8 GB over 72 h; 50k would write ~17.7 GB (D210) |
| Reward | the env's own (`configs/reward.yaml`), no shaping; the learner sees it × `ppo.reward_scale` 0.05 | 🟡 | a positive constant keeps the best policy; brings the teacher's return-to-go (std 19.3, worst −49 on train tiles, 2026-11-20) to ~±1 for the critic (D208) |
| Keep-order bonus start | `network.keep_bonus_init` 4.0 (logit bonus at each unit's current sector, learned per slot) | 🟡 | BC on 1,200 synthetic samples: start 0 / 2 / 4 / 6 → 13 / 79 / 92 / 100 % of the teacher's kept sectors repeated; 6 never moves a kept unit (2026-11-20) (D209) |
| BC early stopping | `bc.holdout_fraction` 0.1 of the samples (last episodes) held out; best epoch of at most 8 kept | 🟡 | held-out loss lowest at epoch 3, then rising with flat agreement (1,200 samples, 2026-11-20) (D208) |
| Actor / critic CNN | separate (`share_features_extractor: false`), head activation ReLU (`activation_fn`) | 🟡 | shared CNN: critic gradient ~1,000× the actor's; tanh heads saturated (actor gradient 0 at its CNN) (D208) |
| Run checks (`checks`) | reload compares 5 real decisions; stage k's envs seeded with seed + 1000·k | – | bookkeeping, not physics; stride keeps the stages' scenario streams apart |

## Window and escape (contract v2, SIM-V2 Phase 2)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Window W (`scenario.window.cells`) | **192 (5.76 km)** since 2026-10-24 (was 128, 3.84 km) | 🟡 | edge reach 53 / 40 % (do-nothing, 6 h) at 128 / 192; team 2026-10-24 (D89): 192, training time accepted, budget at 192 PPO ≥ 75, 1 env ≥ 30 dec/s (replaces the 2026-10-22 rule "192 only if PPO ≥ 100", D75). Measured after the speed step: PPO 88.9–94.0, 1 env 59.9 |
| Tile size (`tiles.tile_cells`) | **384² (11.52 km)** since 2026-10-25 (v1: 256²); central 256² identical to v1 (`centre_cells`, D90); bank tiles near a held-out tile 336² or 256² (D91) | 🟡 | a 192 window must move inside the tile: start region 193 × 193 cells on 384² (65 × 65 on 256²) |
| Agent grid pooling | 2 × 2 (60 m pixels), max for burning/wet/threat/positions | 🟡 | contract v2; a single burning cell stays visible |
| Escape penalty C_escape (`reward.yaml escape_penalty`) | 10,000 value units | 🔴 | placeholder: do-nothing fires lost ~19,000 more value in a 256- than in a 128-cell window; now ≈ 10× the mean in-window loss at W 128 → Phase 5 calibrates |
| Border margin for extra fires (`ignition.border_margin_cells`) | 20 cells (600 m) | 🔴 | = min separation between fires; avoids instant escapes |
| Acceptance: train ≈ val tolerance (`scripts/acceptance.py`) | do-nothing escape within 10 points, 60 sampled training fires | 🔴 | ours (D78); the team set "≈", not the number |
| Acceptance: "nearest beats do-nothing" | higher episode return on the same fire; ties not counted | 🟡 | ours (D78); the return is what the agent optimises |

## Viewer flight rules (`web/src/lib/tracks.ts`, visual only — the physics has no altitude)
| Parameter | Helicopter | Drone | Conf. | Reasoning |
|---|---|---|---|---|
| Cruise height above ground | 150 m | 90 m | 🔴 | typical transit height for firefighting helicopters / small UAS |
| Minimum height (terrain ahead) | 60 m | 40 m | 🔴 | clears the next 30 s of terrain |
| Clearance above burning terrain (smoke column) | 110 m | 70 m | 🔴 | flames + hot gases; higher fire ⇒ higher flight |
| Drop height above target | 35 m | — | 🟡 | Bambi-bucket drops are made ~30–50 m above the canopy |
| Hover above water while filling | 12 m (origin; bucket bottom 1.5 m under water) | — | 🟡 | bucket on a ~10 m long line; was 18 m, bucket never reached the water (D125) |
| Climb / descent rate | 7.5 / 6 m/s | 5 / 4 m/s | 🔴 | |
| Max bank | 29° | 20° | 🔴 | coordinated turn: tan(bank) = v·ω/g |
| Reservoir radius / depth | 260 m / 14 m | | 🔴 | drawn at the scenario's off-map dip site |

## Viewer dip-site water (`web/src/lib/waterSim.ts`, D125 — visual only)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Wave patch | 160 m, 384² cells (0.42 m), dt 1/60 s, ≤ 4 steps/frame | – | CFL c·dt/dx = 0.1 (stable < 0.7) |
| Wave speed | c = √(gλ/2π), λ = 4 m → 2.5 m/s | 🟡 | deep-water phase speed of a bucket/rotor ripple; one speed (no dispersion) |
| Damping | 0.15 /s open water, + 4 /s sponge over the outer 12 % | 🔴 | ripples gone ~10 s after the helicopter leaves; no reflections off the patch edge |
| Helicopter mass (thrust) | 4,500 kg | 🟡 | AB 212 / Huey II class with crew, fuel, full 700 L bucket |
| Rotor diameter | 14.6 m | 🟢 | Bell 212 |
| Wake spreading | +0.1 m radius per m of height | 🟡 | round turbulent jet spreading rate |
| Wash fade with height | full below 2 D, none above 4 D | 🔴 | |
| Gusts in the wash | ± 60 %, 3 m eddies, 1.5 Hz | 🔴 | look only |
| Spray threshold | wall jet > 11 m/s | 🟡 | Beaufort 6: whitecaps start |
| Breaking threshold | heightfield slope > 0.3 | 🟡 | steep waves break near ka ≈ 0.3–0.4 |
| Bucket | radius 0.95 m, height 1.8 m, solid of its outer size | 🔴 | the model's size; water flowing in over the rim is ignored |

## Strong-wind doctrine (D153; `configs/units.yaml` `crew.strong_wind`, shared by hand crews)

| Parameter | Value | Conf. | Origin | Source / reasoning |
|---|---|---|---|---|
| Stand-down wind | ≥ 9 m/s (10-m wind) | 🔴 | US reference + assumption | team 2026-11-10: standard doctrine (LACES: escape routes and safety zones; stand down when fire behaviour is extreme, NWCG IRPG). The 9 m/s is our number, not a published threshold |
| Stand-down distance | no work on foot within 5 cells (150 m) of a burning cell | 🔴 | assumption | team 2026-11-10; crews stay with their transport, an engine works only its roadside wet line |

## Road-path check (Step 5, D155; `configs/scenario.yaml` `road_path_check`)

| Parameter | Value | Conf. | Origin | Source / reasoning |
|---|---|---|---|---|
| Road reach | a road piece joined to the station's road must come within 1 km of the ignition (training sampler only) | 🔴 | assumption | team 2026-11-10; 2 × the crews' 500 m walk limit, so a truck can at least get near |

## Escape rule (G5, D152; `configs/scenario.yaml` `escape`)

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Border cells | ≥ 3 border cells burned (put-out excluded) | 🔴 | HANDOFF_2026-11-03 Phase 5 via the gate review: one cell touching the border is not a lost fire |
| Hold time | the first ≥ 10 min ago, a border cell still burning | 🔴 | same source: a border fire put out within 10 min is held, not escaped |

## Crew safety (G4, D151; `configs/units.yaml` `crew.station_alarm`, `crew.ember_safety`, shared by hand crews)

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Station alarm | fire within 10 cells (300 m) of the station → the crew leaves after 2 min | 🔴 | a fire that close to a staffed station is seen at once; before, crews sat out the full delay and were cut off |
| Ember wind | ≥ 6 m/s | 🔴 | = `fire.spotting.wind_threshold_mps`: no embers below it |
| Ember zone | downwind of a burning cell, ≤ its spotting reach (5 cells, crown 20) + 1, ≤ 2 cells off the axis | 🔴 | the fire's own spotting numbers; 2 ≈ 3 × the 0.7-cell lateral scatter |
| Walk back | straight flat walk × 1.5 to the truck, added to `retreat_arrival_min` | 🔴 | terrain and detours; a crew must be able to get back before the fire arrives |
| Ignition-free zone (training sampler) | 90 m around the station | 🔴 | the station cell + neighbours; wider moves training fires away from the val/test mix (val median 387 m) |

## Engine indirect work (G3, D150; `configs/units.yaml` `crew.indirect_work`)

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| When | wind ≥ 6 m/s (roadside only) or flames ≥ 2.4 m within hose reach | 🔴 | the D139 limits: no direct attack there, so indirect work (NWCG: wet line / line from a road when direct attack is unsafe) |
| Wet line cells | unburned, in hose reach, fire due between 13 min (set-up 3 + retreat 10) and 60 min (fully wet part of the 90 min wetting) | 🔴 | wetting a cell the fire reaches after it has dried does nothing |
| Roadside cut margin | the cut is finished ≥ 20 min before the fire | 🔴 | = the anchored-line margin |

## Anchored line (G2, D149; `configs/units.yaml` `crew.anchored_line`, shared by hand crews)

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Safety margin | finish each cell ≥ 20 min before the fire reaches it | 🔴 | = 2 × `retreat_arrival_min`, as `line_ahead` |
| Isochrone step / max | every 10 min, up to 300 min | 🔴 | farther than 5 h of spread is not reached in a 6 h episode |
| Tie-in connector | ≤ 8 cells (240 m) to an anchor | 🔴 | a crew ties into the black or rock nearby, not km away |
| Anchors | burned, firebreak, non-fuel cells; **not** OSM roads | 🔴 | the fire grid has no road barrier: a line tied to a road cell would leak |
| Travel speed for choosing T | 20 km/h straight line | 🔴 | = `intercept_drive_kmh` |

## Baseline `line_ahead` and the evaluation rules (`configs/baselines.yaml`, D146; policy numbers, not simulator)
Set 2026-11-10 before the first run; not tuned on results.

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Head direction horizon | 60 min of the arrival map | 🔴 | one hour of spread shows where the head goes (wind + slope) |
| "Ahead" cone | ±60° of the head direction | 🔴 | a line across the head; wider is flank work |
| Line lead time | travel 30 + first cut 30 + safety margin 20 = 80 min before the fire reaches the line sector | 🔴 | NWCG Fireline Handbook: indirect line far enough ahead to finish before the fire arrives; hand-line rates when set (1.5–4 m/min per crew) gave 2–4 cells in 30 min (since D148 one cell takes 53 min; not re-tuned: policy number); margin = 2 × `retreat_arrival_min` |
| Max lead | 300 min | 🔴 | a line farther away is not reached within the 6 h episode |
| Keep a line | while the fire is ≥ 15 min from its sector | 🔴 | crews finish a line instead of restarting every 5 min |
| Helicopters on the head | 2 of 3 | 🔴 | water on the head slows it; the third on the fire nearest the line |
| Contained | not escaped and ≤ 1 ha growth in the last hour (or out) | 🔴 | ≈ 11 cells: a held perimeter may creep into a pocket, a free front grows far more |
| Medium scenarios (gate) | middle 30 of the val scenarios that do not go out alone, ranked by do-nothing difficulty (escape above any non-escape, earlier escape harder; else burned ha) | 🔴 | handoff "30 medium val seeds"; chosen with do-nothing only, so it cannot favour a policy |

## Baseline `doctrine` (`configs/baselines.yaml` `doctrine`, D233; policy numbers, not simulator)
Set 2026-12-05 before the first run; not tuned on results.

| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Village block | VALUE channel > 0.75 (village weight 45 → 0.83, cedar 15 → 0.60) | 🔴 | same cut as `training.yaml mdp.village_value_min` (D224) |
| Village reach | fire arrival ≤ 30 min (threat map) | 🔴 | Charbel's Phase 3 brief: "within the fire's 30-min reach"; on val-v2 never met (arrival ≤ 60 min covers ≤ 0.4 % of blocks) |
| New fire | a separate 8-connected footprint (burning + burned) other than the largest that still burns | 🔴 | a spot fire or second ignition is its own footprint; front segments of one fire are not |

## Fine-tune mode (`configs/training.yaml` `finetune`, D235; Phase 3, 2026-12-05)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Stage played | `full` of the source run | 🔴 | the distribution val-v2 / test-v2 measure (D230 had planned calm + windy; changed because val-v2 is mostly `full`-like days) |
| Decisions per variant | ~~350,000~~ → 260,000 (D237) | 🔴 | sweep brief 2026-12-05: ~260 k or ~5 h, whichever comes first |
| Time limit per variant | 5 active hours over all attempts (D237) | 🔴 | sweep brief; pauses and crash downtime do not count |
| R1 start + anchor | the DAgger clone `fit3_keep4` (D236, −1.236 on val-v2) (D237) | 🔴 | sweep brief; R2, R3 start from `full_3366240` |
| Constant lr / entropy / β | R1 1e-4 / 0.002 / 0.1 · R2 1e-4 / 0.005 / 0.05 · R3 5e-5 / 0.001 / 0.2 | 🔴 | Charbel's Phase 3.4 brief; constant because the 72 h run froze once lr and entropy had decayed (D230) |
| Checkpoint | every 30 active minutes, at a rollout start | 🔴 | brief: lose ≤ 30 min to a crash; one zip = 46 MB, ~8 per variant, never deleted |
| Supervisor | 30 s wait, ≤ 5 restarts, give up on 2 crashes within 10 min | 🔴 | brief; an intermittent crash (FireGrid._spotting access violation) is retried, a crash loop is not |

## Scenario (`configs/scenario.yaml`) and reward (`configs/reward.yaml`)
| Parameter | Value | Conf. |
|---|---|---|
| Wind speed | ~~2–12 m/s~~ → mean 0.8–4.44 m/s (D217, see Phase 5 rules) | 🔴 |
| Wind direction | 60 % from 250° ± 30° (sea breeze) · 40 % from 90° ± 35° (easterly) | 🔴 |
| Hot dry wind (Oct 2019-like) | 20 %: 8–12 m/s from the east, very dry | 🔴 |
| Wind walk (S9, team 2026-10-18) | Ornstein–Uhlenbeck around the mean wind: update every **15 min**, correlation time **60 min**, long-run std **15°** direction / **15 %** speed; own seeded generator; 1-h forecast = expected wind (offset × e^(−60/τ)) + forecast noise. Numbers ours: stations report 10-min means; direction swings of tens of degrees per hour are common; 15 min (not 10) because each change rebuilds the ROS field (7 ms) | 🔴 |
| Moisture probabilities | 0.3 / 0.4 / 0.3 | 🔴 |
| Alarm delay (replaces dispatch delay, counted once) | 10–20 min from ignition | 🔴 team 2026-10-14 |
| Tile bank | 60 tiles, 4 km stride, ≥ 6 km apart, central window ≥ 35 % burnable / ≥ 1 asset cell / ≤ 30 % water, ≥ 3 km from test/val tiles | 🔴 team 2026-10-14 (spacing ours) |
| Lebanon border for the bank | hand-drawn 21-vertex polygon, ±~2 km | 🔴 ours |
| Horsh Ehden cedar box | lat 34.295–34.325, lon 35.955–35.995, ≥ 1,400 m | 🔴 ours (approximate reserve outline) |
| Test-set second fire | starts 0 / 10 / 20 min after the first | 🔴 ours |
| Training wind shift (second fire: none since D161, one fire per map) | P(wind shift) 0.18, ±45–135° at 60–300 min, new speed = old + N(0, 2 m/s) | 🔴 | team 2026-10-21 (D69) = validation-set rates (19/60, 11/60); recipe copied from `scripts/make_scenario_set.py` |
| Dip-site distance | 5–15 km (unless a real sea/reservoir is in the window) | 🔴 §5.7 |
| Value weights | ~~village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3~~ → 45 · 15 · 10 · 8 · 2 · 1 (D216) | 🔴 §5.2 |
| Reward (single divisor) | V_norm 1,000 · C_crew 5,000 · c_fly 1 / heli-min · B_out 500 (value units) | 🔴 team 2026-10-14 (Q2) |
| Still-burning cells at cutoff | not in the training reward; reported as eval metrics | – team 2026-10-14 (Q7, D10) |

## Phase 5 rules (2026-11-24, D214–D219; PHASE5_DECISIONS + AUDIT_SPEED_2026-11-24)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Interception wait limit (D214) | **20 min**; given up at once when the fire is due > **30 min** later (`units.crew.progress.intercept_wait_max_min`, `intercept_eta_max_min`) | 🔴 | **Origin:** Charbel's Phase 5 brief; AUDIT_SPEED §G (engines waited up to 302 min) |
| Give-up time (D214) | a given-up target / water point avoided, staging held **30 min** (`give_up_min`) | 🔴 | **Origin:** our assumption: = the ETA limit, long enough for the fire to move on |
| Failed routes to staging (D214) | **3** in a row (`route_failures_to_staging`) | 🔴 | **Origin:** our assumption (one retry per neighbouring target) |
| Stuck next to fire (D214) | no move, no work for **3 min** with a burning cell ≤ **3 cells** → retreat (`stuck_near_fire_min`, `near_fire_cells`) | 🔴 | **Origin:** Charbel's brief (3 min); 3 cells = safety radius 2 + 1 |
| Stuck anywhere (D214) | **15 min** → re-plan; twice → staging (`stuck_replan_min`) | 🔴 | **Origin:** Charbel's brief (15 min) |
| Boarding ends the minute (D214) | **true**, unless escaping (`board_ends_minute`) | 🔴 | **Origin:** our assumption: stowing a hose or tools takes about a minute; keeps the crew's recorded path a walk |
| 20-ft wind conversion for the WAF (D215) | 10-m wind / **1.15** (`fire.wind_adjustment_reference.wind_10m_to_20ft`) | 🟡 | **Origin:** Lawson & Armitage (2008); BehavePlus applies the WAF to the 20-ft wind (Andrews 2012); same number as `crown.wind_10m_to_20ft` |
| Land values (D216) | village **45** · cedar/reserve **15** · cropland **10** · pine/oak forest **8** · shrub **2** · grass **1** (`tiles.value_weights`) | 🔴 | **Origin:** PHASE5_DECISIONS (Charbel + planner 2026-11-16) |
| Crew caught (D216) | **45** value units (`reward.phase5.crew_caught_penalty`) | 🔴 | **Origin:** PHASE5_DECISIONS (≈ one village cell) |
| Put-out fraction (D216) | **0.5** of the cell's value (`put_out_fraction`) | 🔴 | **Origin:** PHASE5_DECISIONS |
| Village exposure (D216) | **10 %** of its value per 10 min with a burning neighbour (`village_exposure_per_10min`) | 🔴 | **Origin:** PHASE5_DECISIONS |
| Burning-cell cost (D216) | **0.02** per burning cell-minute (`burning_cell_min_cost`) | 🔴 | **Origin:** our number for PHASE5_DECISIONS' "small": a 200-cell front costs 4 / min, far below the value it burns |
| Flight cost (D216) | **0.5** per helicopter flight minute (`reward.phase5.heli_flight_min_cost`) | 🔴 | **Origin:** our number for "a useful drop is worth more than its trip": a 15-min trip (7.5) < one forest cell (8) |
| Fire-out bonus (D216) | **40** (`fire_out_bonus`) | 🔴 | **Origin:** PHASE5_DECISIONS (≈ 5 forest cells) |
| Escape penalty (D216) | max(Σ value × threat over unburned cells, **2** × value lost so far) (`escape_burned_factor`) | 🔴 | **Origin:** PHASE5_DECISIONS; the threat map (6 h horizon) as the fire's projected path |
| Escape burn-on factor (D225) | escape penalty ≥ **3** × Σ value of unburned cells the fire reaches before 6 h (`escape_burn_on_factor`) | 🔴 | **Origin:** Charbel's brief 2026-11-24 ("burn-on estimate × 1.5"); 1.5 left 4 / 23 hard v1 val fires cheaper to escape (the estimate ignores village exposure, spotting, wind shifts), 3 → 0 / 23 (PHASE5_REPORT §3). Chosen on the v1 val set at your request |
| KL penalty towards BC (D226) | β0 **0.5**, annealed to 0 over the first **20 %** of the planned decisions (`ppo.bc_kl_coef`, `bc_kl_anneal_fraction`) | 🔴 | **Origin:** Charbel's brief 2026-11-24, after the 30-min learnability run (policy drifted from the clone) |
| Entropy schedule (D226) | **0.002 → 0.0005** linear over the run (`ppo.ent_coef`, `ent_coef_final`; was 0.005 → 0.001, D223) | 🔴 | **Origin:** Charbel's brief 2026-11-24; entropy rose 4.6 → 5.2 in the 30-min run |
| Training wind (D217) | mean **0.8–4.44 m/s** (≤ 20 km/h with the drift); stages ≤ **2.22** / **3.33** m/s (≤ 10 / 15 km/h) | 🔴 | **Origin:** PHASE5_DECISIONS (easy → medium, no extremes) |
| Wind drift (D217) | direction σ **25°** within a smooth ±**30–45°** (per episode); speed σ **25 %** in [**−60 %**, **+25 %**] (`scenario.wind.walk`) | 🔴 | **Origin:** PHASE5_DECISIONS (slow drift, lulls, ±30–45°, no flip); the bounds are ours |
| Stage-1 start bias (D217) | grass, shrub × **4** (`ignition.fuel_bias`, stage `calm`) | 🔴 | **Origin:** our number for PHASE5_DECISIONS' "biased to grass/shrub" |
| Map groups (D217) | forest ≥ **20 %** of the tile; forest + villages when built-up ≥ **6 %**; drawn **50 / 30 / 20 %** (`scenario.map_groups`) | 🔴 | **Origin:** PHASE5_DECISIONS (shares); thresholds by measurement so each group holds tiles (12 · 15 · 34 of 61); at 30 % only one tile was "forest" |
| Seasons (D217) | spring **25 %** (dry 30 · moderate 70) · summer **50 %** (very dry 30 · dry 50 · moderate 20) · fall **25 %** (very dry 20 · dry 50 · moderate 30) (`scenario.seasons`) | 🔴 | **Origin:** PHASE5_DECISIONS (shares); the moisture mixes are ours |
| val-v2 / test-v2 wind (D218) | mean **0.8–4.44 m/s**, seed **20261124** | 🔴 | **Origin:** = the training range (D217) |
| Helicopter speeds (D219) | **150 km/h** bucket slung, **185 km/h** to the helibase (`units.helicopter.speed_bucket_kmh`, `speed_clean_kmh`) | 🔴 | **Origin:** PHASE5_DECISIONS (~185 without, ~150 with the bucket); which legs fly slung is our rule |
| Reward scale target (D223) | std of the scaled return-to-go **1.0**, measured on stage-1 teacher rollouts (`ppo.reward_scale: auto`, `reward_target_std`); probe **2,000** decisions when BC is off | 🔴 | **Origin:** Charbel's follow-up brief ("returns ≈ ±1"); PPO's value loss is tuned for O(1) targets |
| Entropy bonus schedule (D223) | **0.005 → 0.001** linear over the run (`ppo.ent_coef`, `ent_coef_final`) | 🔴 | **Origin:** our assumption: explore early, commit late; 0.005 kept as start (summed over 26 dims) |
| Evaluation during training (D223) | **12** val-v2 entries every **25,000** decisions vs nearest / do-nothing (`evaluation`) | 🔴 | **Origin:** our assumption: ~1 min per evaluation, ~5 per 30-min run |
| Health flags (D223) | **5** updates in a row; explained variance < **0**; entropy < **25 %** of its start; KL < **1e-4** or > **3 ×** target_kl; no eval gain > **0.02** in **3** evals; eval drop > **50 %** of the nearest–do-nothing gap (`health`) | 🔴 | **Origin:** our assumption (usual PPO failure signs) |
| Abstract MDP bands (D224) | fire **1 / 5 / 20 / 80 ha** · wind **2 / 3.5 m/s** · fire→village **300 / 1,000 m** (village block = VALUE > **0.75**) · free units **1 / 4** · dusk **< 120 min** to dark (`mdp`) | 🔴 | **Origin:** Charbel's brief (the five features); edges our assumption, chosen to split the val-v2 fires |
| Abstract MDP learning (D224) | **5** strategies; model **480** random-strategy episodes; Q-learning **10 × 48** episodes, α **0.1**, ε **1.0 → 0.05** (`mdp`) | 🔴 | **Origin:** our assumption (fits ~10 min on 12 workers) |

## FLEETWATCH (`configs/fleet.yaml`, D228; operating choices, not physics)

| Quantity | Value | Where | Confidence |
|---|---|---|---|
| Link port / LOOKOUT port | 8790 / 8791 (BEACON has 8765) | `link.port`, `ui.port` | 🟡 any free port |
| Heartbeat | 5 s (~1.3 KB per PC per hub) | `sentry.heartbeat_s` | 🟡 |
| Offline after | 20 s (4 missed heartbeats) | `hub.offline_after_s` | 🟡 |
| Reconnect wait | 1 s doubling to 30 s | `sentry.reconnect_min_s`, `reconnect_max_s` | 🟡 |
| Stop grace before kill | 60 s | `sentry.stop_grace_s` | 🟡 |
| GPU sample interval | 15 s (nvidia-smi ~73 ms) | `sentry.gpu_every_s` | 🟡 |
| Log lines kept / sent | 500 / 200 | `sentry.log_buffer_lines`, `log_reply_lines` | 🟡 |
| LOOKOUT push interval | ≥ 0.5 s | `ui.push_min_interval_s` | 🟡 |
| Largest message | 1 MiB | `link.max_frame_bytes` | 🟡 |
| Pause file re-check (COMMANDER) | 5 s; the deadline always re-reads (D229) | `configs/training.yaml` `budget.pause_recheck_s` | 🟡 |

## Viewer (visual only — the physics never sees these; 2026-10-16, REALISM_BRIEF Part C)
| Parameter | Value | Conf. | Source / reasoning |
|---|---|---|---|
| Drawing scale | 1:1 for trees, houses, units, logistics | – | brief: "trees and houses are never inflated" |
| Trees per full-canopy cell | 24 (× canopy fraction) | 🔴 | 900 m² × canopy / ≈ 38 m² mean true-size crown |
| Unit icon | 26 px heli / 22 px engine, fades in 0.8–1.3 km from the camera | 🔴 | brief: "constant-size icon beyond ~1 km" |
| Flame height | forest 14 · maquis 7 · grass/crop 2.5 · village 7 m (× 0.55–1.45) | 🔴 | surface flames 0.5–10 m, torching into ~12 m crowns |
| Flaming minutes (viewer mirror) | grass/crop 2 · shrub 8 · forest 20 · village 30 | 🔴 | mirror of `fire.burn_minutes` (`web/src/lib/fireTiming.ts`) |
| Helicopter model (D127) | ≈ 13 m fuselage + boom, 14 m rotor, blade droop 4° at rest | 🔴 | medium utility helicopter (`UnitModels.tsx`) |
| Engine model (D127) | 8.6 × 2.5 × 3.1 m, wheel radius 0.55 m, wheelbase 5 m, steer lock 0.6 rad | 🔴 | 4×4 wildland engine (`UnitModels.tsx`, `Units.tsx`) |
| Rotor downwash dust (D127) | below 35 m above ground, rings 14 → 60 m | 🔴 | ~2.5 rotor diameters (`UnitFx.tsx`) |
| Engine dust (D127) | on dirt tracks / off-road above 1.5 m per real second | 🔴 | look only (`UnitFx.tsx`) |
| Rooftops (D127) | 1–3 water tanks per flat roof (75 % black), solar heater on 55 %, balcony per upper floor (3.1 m storeys) | 🔴 | typical Lebanese village roofs (`Vegetation.tsx`) |
| Road surfaces (D127) | main road: centre dash 3 m every 12 m, 0.2 m edge lines; shoulders 1.0 m (main) / 0.5 m (street) | 🔴 | `Roads.tsx` |
| Relief shading (D128) | radii 30/90/240 m (weights 0.45/0.35/0.2), strength 1.7, light 0.62–1.12 | 🔴 | look only (`lib/patch.ts`) |
| Bush dots (D128) | 1 candidate / 6 m; maquis 50 %, grass 12 %, bare 6 %, crops 4 %; Ø 2–4.8 m | 🔴 | look only (`lib/patch.ts`) |
| Fire history (D128) | isochrone every 60 min; lines ≥ 250 m and ≥ 15 % of the longest; new ignition ≥ 150 m from earlier cells; peaks: top within 360 m, ≥ 80 m rise, ≤ 5 | 🔴 | `FireHistory.tsx` |
| Sensor view (D129) | FOV 28°, every 4th frame, 7 km far plane, IR = brightness → ironbow | 🔴 | look only (`SensorView.tsx`) |
| Ride cameras (D129) | chase: heli 38 m behind / 12 m up, engine 20 / 7, drone 8 / 3 | 🔴 | look only (`CameraRig.tsx`) |
| 2D map (D130) | contours 20 m (heavy 100 m), 1 km grid, NW hillshade | 🔴 | map convention (`lib/mapMode.ts`) |
| Wind streamlines (D131) | 60× the recorded wind speed, 320 streaks, 25 m above ground | 🔴 | readability (`WindFlow.tsx`) |
| Vehicle sky reflection (D127) | rebuilt 6 times between night and full day | 🔴 | finer steps are not visible in a reflection (`lib/vehicleLook.ts`) |
| Ash fade | char → grey over 120 min | 🔴 | look only |
| Assumed dip-site lake | 260 m radius, 14 m basin | 🔴 | look only; position from scenario `dip_distance_km` |
| Bucket drop (D96) | 700 L released over 1.6 s at 15 m/s; 70 % core vt 26–38 m/s, 30 % mist vt 3–5 m/s; bucket 11.5 m below the helicopter | 🔴 | look only; Bambi buckets empty in ~1.5–3 s, a coherent mass falls close to freely |
| Hose stream (D96) | nozzle ≤ 22 m from the fire, 24 m/s, 1.2 m high | 🔴 | 1½" line at ~5 bar reaches ~25–30 m |
| Reservoir water (D96) | waves λ 1–9 m, slope ∝ wind; absorption 0.45/0.11/0.07 per m (R/G/B) | 🟡/🔴 | deep-water dispersion and Beer–Lambert are physics; the coefficients are typical clear-lake values |
| Water-point placement (D95) | roadside within 30 m of the sim point, 6 m footprint, ring 0.5 m from the road edge | 🔴 | look only; hydrants / village tanks stand where an engine pulls up |
| Outer forest canopy (D94) | 0.45–0.9 from broad noise | 🔴 | map files carry canopy only inside the window (`lib/patch.ts`) |
| Outer detail radius / trees (D94) | High 2,400 m / 20,000 per chunk · Medium 2,000 / 10,000 · Low 2,000 / 3,000 | – | measured 2026-10-27, RTX 3050 laptop: High stays ≥ 47 FPS (`lib/quality.ts`) |
| Road widths (D93) | main 7 · street 4.5 · track 3.2 · footpath 1.2 m | 🔴 | typical Lebanese mountain roads; OSM has no widths here (`web/src/lib/roads.ts`) |
| Recorded truck point onto the drawn road (D122) | nearest drivable OSM point ≤ 22 m | 🔴 | half the diagonal of the sim's 30 m road cell, so the road crossing that cell is always found (`ROAD_SNAP_M` in `web/src/lib/tracks.ts`); replaces the D111 truck router (road speeds, 70 km/h route limit, 40 km/h comfort speed, 300 m road access, 15 m snap, 800 m park), deleted |
| Aircraft curve density (D122) | one curve point per 100 m of recorded path | – | look only (`CURVE_STEP_M`); the curve passes every recorded point |
| Truck axles / convoy gap (D111) | ±3 m from the centre · 14 m between stacked trucks | 🔴 | 9 m engine (`AXLE_M`, `SPREAD_M.crew`) |
| Aircraft at one recorded point (D177) | 22 m apart, centred on the point | 🔴 | 17 m rotor + 5 m; three side by side stay within one cell (30 m) of the record (`SPREAD_M.heli`) |
| Heat layer cooling time (D175) | 30 min after a cell burns out | 🔴 | look only: how long burned ground stays warm-coloured (`HEAT_COOL_MIN`); not a temperature |
| Viewer HUD sizes and motion (D179) | top bar 48 px, transport bar 52 px, rail 60 px, console panel 344 px, charts drawer 172 px, edge gap 12 px; type scale 11 / 12 / 13 / 15 / 18 / 22 / 28 px; panel in 220 ms, out 150 ms | `web/src/tokens.css` | 🔴 chosen by eye on screenshots at 1600 × 900 and 1280 × 720 (V1.5); no user test |
| Viewer ground materials (D180) | texture tiles 6.5 m / 31 m + 43 m / 170 m; near tile fades 70–520 m, mid 700–4,200 m; border shift ±38 m and ±9 m; outcrops from slope 0.10, bare rock from slope 0.45; palette `GROUND_TONE`; material mix per cover `COVER_MATERIAL` | `web/src/lib/groundMaterial.ts`, `web/src/lib/patch.ts` | 🔴 chosen by eye on Chouf screenshots (V2c); look only. Land cover is 30 m: borders, fields, terraces and outcrops are drawn, not data |
| Viewer camera floor and label zoom (D180) | camera ≥ 12 m above the highest ground within 24 m; labels shown closer than 1,200 m or within 56 px of the pointer; relief ×1 default, max ×1.5 | `web/src/components/CameraRig.tsx`, `LabelDeclutter.tsx`, `App.tsx` | 🔴 look only |
| Viewer trees (D181) | 24 trees per cell at canopy 1; budgets 40,000 / 130,000 / 200,000 (Low / Medium / High); stone pine 30 % of the pines; lean ≤ 5°; sunk 0.35 m; shadow disc opacity 0.5; cedars above 1,500 m | `web/src/components/Vegetation.tsx`, `web/src/lib/quality.ts` | 🔴 look only; species come from land cover and fuel model, not from a species map |
| Viewer houses (D181) | five kinds with shares 15 / 20 / 30 / 20 / 15 %; floor 3.2 m; 1–3 houses per built cell; gap 1.5 m; garden wall 3 m out, on 60 % of the houses alone in a cell; site model sizes (hydrant 0.9 m, mast 10 m, tower 11 m, station 14 m wide) | `web/src/components/Vegetation.tsx`, `web/src/lib/treeModels.ts` | 🔴 look only; the map file has a built-up class per 30 m cell, no building footprints |
| Hose jet speed (D176) | 24 m/s, raised up to 90 m/s to reach the recorded cell | 🔴 | the recorded crew stands 30–54 m from the sprayed cell, farther than a 24 m/s jet carries (`JET_SPEED`, `JET_SPEED_MAX`); `JET_REACH_M` removed |
| Stop-and-turn rule (D111) | a turn sharper than 90° between two minutes = speed 0 there | 🔴 | `STOP_TURN_COS` |
| Clearances (D93) | trees 1.5 m · house centre 7 m from the road edge; houses within 25 m face the street | 🔴 | look only |
| Viewer tree chunk size | 32 cells (960 m) | `web/src/lib/treeChunks.ts` `CHUNK_CELLS` | 🔴 perf: culling granularity vs draw calls (D199) |
| Viewer far-tree distance | 1,400 m | `web/src/lib/treeChunks.ts` `FAR_TREE_M` | 🔴 visual: a crown is a few pixels there (D199) |
| Viewer sun step for shadows | 0.05 h (3 sim-min) | `web/src/lib/shadowCache.ts` `SUN_STEP_H` | 🔴 visual (D199) |
| Viewer shadow box snap | 50 m | `web/src/lib/shadowCache.ts` `SHADOW_SNAP_M` | 🔴 (D199) |
| Viewer idle before render-on-demand | 2.5 s | `web/src/components/RenderPump.tsx` `IDLE_MS` | 🔴 (D199) |
| Viewer flame-wall segments | ≤ 6,000 | `web/src/components/Fire.tsx` `MAX_WALL` | 🔴 visual (D199) |
| Viewer console and surfaces (D202) | rail **72 px**, panel **360 px**, large **600 px**, grid **8 px**; nav pill sage **16 %**, hover **8 %**; indicator spring ζ **0.72**, settles **≈ 460 ms** (4 % overshoot); section cross-fade **180 ms**; card blur **12 px**; grain **5 %**; spread-check head tolerance **45 m** (1.5 cells) | 🔴 viewer look | `web/src/tokens.css`, `index.css`, `web/scripts/spread-check.mjs` |
