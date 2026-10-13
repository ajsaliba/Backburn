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
