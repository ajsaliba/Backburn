# Implementation decisions (where the spec was silent, ambiguous or needed a numerical fix)

Each item is a **proposal** until both teammates agree; then copy it to `PROJECT.md` §16 as ✅ team.
None of these change the frozen contract's shapes, enums, channels, action space or reward terms.

| ID | Area | Decision | Why | Config switch |
|---|---|---|---|---|
| D1 | Fire | Rothermel table computed with our own NumPy implementation (`src/fire/rothermel.py`) instead of `pyretechnics` | Every line readable and explainable; no compiled dependency on Windows; validated within 8 % of Anderson (1982) by `tests/test_rothermel.py`. `pyretechnics` can still be used as an extra cross-check | – |
| D2 | Fire | Cell residence time = flaming time (§5.8) + time for the front to cross 30 m at the cell's mean ROS (cap 60 min) | With 2 min for grass, slow fires die out by chance in a 30 m CA (~9 % ignition chance per neighbour) | `fire.spread.add_crossing_time` |
| D3 | Fire | Up to 6 sub-steps per physics minute (ROS·Δt/d ≤ 0.5) | Otherwise spread is capped at 1 cell/min = 30 m/min; wind-driven grass runs faster | `fire.spread.max_substeps` |
| D4 | Fire | Water on a BURNING cell extinguishes it (→ WET for k min) | §5.4 drops "on the fire"; spec only said WET resists ignition | `fire.wet.extinguish_burning` |
| D5 | Fire | Spotting only from shrub/forest/village cells | Grass embers burn out before landing | `fire.spotting.source_categories` |
| D6 | Maps | Built-up (village) cells are **burnable** (FM9 "village gardens", value 100) although §5.2 lists built-up as non-fuel | Otherwise villages can never be lost and the value-100 reward term would never fire; Lebanese villages are houses among gardens and pines | `tiles.landcover.50.fuel` (set `null` for non-fuel) |
| D7 | Maps | Crew water points = water bodies + one hydrant/tanker point per village ≥ 6 cells | §5.2 mentions hydrants and tanker meeting points but no data source exists | `tiles.village_min_cells` |
| D8 | Maps | Tiles are 256×256 cells; each episode crops a 128×128 window centred on the ignition (= the spec's "random crop") | Contract: window centred on the fire | `tiles.tile_cells` |
| D9 | Env | Status vector has 85 floats (13 global + 12 per slot × 6), not "~40" | The per-slot fields listed in §5.5 need 12 numbers per slot | – |
| D10 | Env | Value is counted when a cell becomes BURNED; cells still burning at the 6 h limit are counted at truncation | Extinguished cells are not lost; truncation must not hide damage | `reward.count_burning_at_truncation` |
| D11 | Units | Helicopter HOLD = return to base and stand down (no flight cost); REFILL = fill then wait landed at the sector | §5.4 lists the modes but not their exact meaning; this makes flight-minute cost a real trade-off | – |
| D12 | Units | Crew staging point 1.5 km upwind of the ignition; helibase 12 km off-map in a random direction | Spec silent; upwind staging is standard practice | `units.crew.staging_distance_cells`, `units.helicopter.base_distance_km` |
| D13 | Units | Crews never move into the 2-cell safety zone; ATTACK works from a cell exactly at hose reach (3 cells) | Prevents trucks driving through the fire; matches "auto-retreat within 2 cells" | `units.crew.hose_reach_cells` |
| D14 | Env | Crews caught by fire are out for the rest of the episode (masked to RETREAT) | Realistic consequence; the −10 is counted once per crew | – |
| D15 | Units | Crew auto-retreat goes to the safest of `escape_directions` (16) points `retreat_clearance + 1` cells away: paths crossing a burning cell are rejected, the end point farthest from any fire wins; the old "straight away from the nearest burning cell" is only the fallback | 2026-10-15 testing: 4 crews caught in 20 nearest-flames episodes, all after retreating ONTO an already-burning cell of another part of the fire. After the fix: 1 (then 0 with D16). Test `test_crew_never_retreats_into_another_part_of_the_fire` | `units.crew.escape_directions` |
| D16 | Units | The escape point may lie **outside** the 128×128 window (the terrain continues; off-window cells never burn) | The last caught crew was cornered on the window edge: its clipped escape point was its own cell. Crews already drive off-window (off-map stations). Test `test_crew_cornered_at_the_window_edge_escapes_off_the_window` | – |
| L1 | Limitation | No crown fire: timber (FM10) under canopy spreads ≤ ~3 m/min even in strong wind, so forest fires are often caught by initial attack while grass/maquis fires escape | Spec §5.3 puts crown fire out of scope; state it in the report | – |
