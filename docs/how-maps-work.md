# How maps work (`src/mapprep/`, `scripts/build_tile_bank.py`, `scripts/make_scenario_set.py`)

**Purpose.** Turn two public satellite datasets into the static layers the fire engine, units and viewer need,
for many real Lebanese tiles, and keep the test regions geographically separate from everything the agent trains on.

```
configs/tiles.yaml (named tiles: train / val / test)      configs/tile_bank.yaml (bank rules + 60 generated centres)
        │                                                          │ scripts/build_tile_bank.py
        │                                                          │  1 candidate grid (4 km) inside a Lebanon polygon
        │                                                          │  2 coarse 120 m WorldCover screening
        │                                                          │  3 drop tiles < 3 km from test/val tiles
        │                                                          │  4 seeded greedy pick, centres ≥ 6 km apart
        ▼                                                          ▼ --build
build_tile.build_tile(tile_id)   — windowed HTTP reads of Cloud-Optimised GeoTIFFs, mosaicked over every source tile
   ├─ Copernicus DEM GLO-30  (1° tiles) ──bilinear──► elevation    (UTM 36N, 30 m, 256×256 = 7.68 km)
   └─ ESA WorldCover 2021    (3° tiles) ──mode──────► land cover ─► fuel · value · canopy · water points · dip sites
                                                       + cedar boxes (tree cells ≥ 1,400 m) → cedar value
        ▼
data/maps/<tile>/static.npz + meta.json                                     preview.py → docs/figures/tile_<id>.png
        ▼  load_tiles(split) (src/mapprep/catalog.py; skips tile_bank.yaml `excluded`, D217)
        ▼  refresh_fuel(): fuel AND value re-derived from land cover with current configs (value since D216)
   ┌────────────── training ──────────────┐            ┌──────── evaluation (frozen) ────────┐
   sample_scenario: W² window centred on the            scenario_from_spec: window, ignitions, wind, bases
   ignition → variation.vary (rot90/flip + wind,        read from configs/test_set.yaml / val_set.yaml,
   fuel-load, canopy, terrain noise) → WildfireEnv      variation "none" → WildfireEnv
```

## 1. Building one tile — `build_tile.py`
| Function | What | Why |
|---|---|---|
| `use_bundled_proj_data()` | Points `PROJ_DATA`/`GDAL_DATA` at the copies inside the rasterio wheel (this process only). | A PostgreSQL install on one laptop set a global `PROJ_LIB` that broke rasterio (§16, 2026-10-14). |
| `_target_grid` | Affine transform of a 256×256 grid of 30 m cells centred on the tile's lat/lon, in EPSG:32636. | UTM gives square metre cells; 30 m = DEM resolution = contract cell size. |
| `_source_urls` | Every 1° DEM tile and 3° WorldCover tile the grid touches. | A tile can straddle a source-tile edge. |
| `_read_reprojected` | Reads only the needed window (+4 source pixels margin) of one COG and reprojects it. Missing cells stay `nodata` (NaN for elevation, 0 for land cover). | A few MB per tile instead of whole rasters; NaN keeps "missing" apart from a real sea-level 0 m. |
| `_read_mosaic` | Fills the grid from each source tile in turn; a source tile that doesn't exist (open sea for the DEM) is skipped. | Bug fix 2026-10-14: Horsh Ehden crosses lon 36°, and the old one-tile read turned 38 % of it into fake sea. |
| `_cedar_mask` | Tree cells inside a configured lat/lon box and above `min_elev_m`. | No public cedar map; the box marks the reserve as a high-value asset. |
| `water_layers` | Crew water points and helicopter dip sites from WorldCover water bodies and village centroids. | Units need refill locations that come from the map. |
| `build_tile` | Runs the steps above and returns a `TileMap`. After mosaicking, leftover NaN elevation → 0 m and land-cover 0 → water (80). | Anything no source covers at this latitude is open sea. |
| `summarize` | One-line land-cover shares, elevation range, cedar / water counts. | Quick check printed after each build. |

**Resampling choice.** Elevation is bilinear (a smooth surface). Land cover uses **mode** (most common 10 m class
in each 30 m cell), since averaging class codes like 10 and 30 would give 20 = shrub, which is meaningless.

## 2. Land cover → simulation layers (`configs/tiles.yaml`, `synthetic.landcover_to_layers`)
| WorldCover | Fuel model | Value class (weight) | Canopy |
|---|---|---|---|
| 10 tree | FM10 timber litter + understory | forest 8 (cedar **15** inside a cedar box) | 0.6 |
| 20 shrubland | FM4 chaparral (≈ maquis) | shrub 2 | 0.15 |
| 30 grassland | FM1 short grass | grass 1 | 0 |
| 40 cropland | FM1 | farm 10 | 0.05 |
| 50 built-up | **FM8** closed timber litter (burnable, low spread; D6, FM8 since 2026-10-14, was FM9) | village 45 | 0.1 |
| 60 bare · 70 snow · 80 water · 90 wetland · 95 mangrove · 100 moss | non-fuel (`fuel = −1`) | – | 0 |

The value weights are the Phase 5 numbers (D216, `docs/audit/simv3/PHASE5_DECISIONS.md`, 🔴). The tiles were built
in October with the old weights (village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3). Those weights
are kept in `tiles.yaml` as `value_weights_built` so `refresh_fuel` can still find the cedar cells (next paragraph).

- **Water points** = every water body of ≥ 2 cells, plus one hydrant/tanker point at the centre of mass of every
  village of ≥ 6 built-up cells (🔴: we assume villages have hydrants).
- **Dip sites** = water bodies of ≥ 30 cells = 30 × 900 m² = 2.7 ha (sea, large reservoirs) (🔴). If the window
  has none, the env places one off-map 5–15 km away (`scenario.yaml dip_site_distance_km`, 🔴).
- **Canopy** is a fixed fraction per class (the §5.2 fallback; Hansen tree cover was not added). In v1 it only
  sets how many trees the viewer draws; the fire physics does not read it.
- **Fire history** is all ones. FIRMS weighting was skipped (no `FIRMS_MAP_KEY`, §16 row 2026-10-14), so
  `use_fire_history: true` in `scenario.yaml` currently has no effect.

**`refresh_fuel` (in `src/mapprep/catalog.py`, moved from `src/env/scenario.py` by D162; §16 2026-10-14, accepted).** A tile stores fuel as an *index* into
the fuel-model list of the day it was built. `bentael_01/meta.json` still lists
`[FM1, FM2, FM4, FM6, FM9, FM10]` (no FM8), so index 4 meant FM9 then and means FM8 now. Land cover is the raw data,
so every tile's fuel is rebuilt from it whenever a tile is loaded.

**The value layer is rebuilt too (D216).** Phase 5 changed the land values, so `refresh_fuel` also rebuilds `value`
from land cover with the current `value_weights`. Cedar is not a land-cover class. It is a tree cell inside a cedar box,
and the box test needs elevation and coordinates, which happens only at build time. So the function first marks the
cedar cells, which are the cells holding the build-time cedar value (`value_weights_built.cedar` = 50) or the current
one (15). Next it rebuilds the layer from land cover. Last it puts the current cedar value back on those cells.
Accepting either cedar value makes the function **idempotent**: calling it twice on the same tile gives the same layer.
`canopy` still keeps its build-time numbers (see "Known gaps").

## 3. The tile container — `tilemap.py`
`TileMap` holds nine `[H, W]` layers: `elevation` (m, float32), `fuel` (int8, −1 = non-fuel), `landcover` (uint8),
`canopy` (0–1), `value`, `load_mult` (1.0 = standard fuel load), `water_point`, `dip_site`, `fire_history`, plus `meta`.
- `crop(row0, col0, size)`: a W×W window (contract v2: W = `scenario.window.cells`, 128 or 192); raises if it leaves the
  tile, so a window never has blank edges.
- **384² tiles (Phase 2, D73; all tiles since 2026-10-25, D90):** `tiles.tile_cells: 384`. v1 specs/recordings replay
  with a coordinate shift of (384 − 256)/2 = 64 cells. **Identical centre:** `build_tile` reads the central
  `centre_cells` (256) on their own 256-cell grid, the ring on the 384 grid. Why: GDAL's reprojection interpolates the
  coordinate transform along each row of the target grid, so the same cell read on a wider grid comes out slightly
  different (damour_test plain 384²: 62,262 elevation cells up to 1.46 m and 147 land-cover cells changed). With the
  rule, all 62 rebuilt tiles (bank + test) equal the old 256² tiles cell for cell in every raw layer
  (`scripts/check_tile_centres.py`); only crew water points near the old edge move, because villages and lakes the old
  edge cut are now whole. The val tiles (`bentael_01`, `chouf_01`, `akkar_01`) were rebuilt in Phase 2 *before* this
  rule: their inner 256² differs from v1 by resampling (elevation 0.2–0.3 m mean, 0.25 % land-cover cells).
- **Source files once:** `scripts/fetch_tile_sources.py` downloads the 6 whole COGs that cover every tile (233 MB) to
  `data/raw/sources/`; `build_tile` opens them instead of the URL (same pixels, same tiles). Reading over HTTP per tile
  re-fetched ~50 MB per tile.
- **Failed downloads:** `build_tile` treats "no DEM tile" as open sea; a failed download looked the same and built Bentael
  as a flat 0 m tile once. It now raises if no land cell got an elevation.
- `transformed(k, flip)`: `np.rot90` k times counter-clockwise, then optional left-right flip, on every layer.
- `save` / `load`: `static.npz` (compressed layers) + `meta.json` (name, split at build time, centre, CRS,
  transform, source URLs, cedar cell count, build date, fuel keys).

## 4. Named tiles and the tile bank
**Named tiles (`configs/tiles.yaml`).** Built 2026-10-13/14; stats from `summarize` at build time.

| Tile | Split | Elevation | Land cover | Notes |
|---|---|---|---|---|
| `chouf_01` | train | 318–1,661 m | tree 54 %, grass 26 %, shrub 12 %, built 8 % | 265 cedar cells (Shouf reserve box) |
| `akkar_01` | train | 389–1,125 m | tree 62 %, grass 20 % | |
| `bentael_01` | **val** (since 2026-10-14) | 0–1,007 m | tree 69 %, built 13 % | sea in a corner → dip site |
| `damour_test` | **test** | 0–719 m | tree 55 %, shrub 14 %, water 5 % | Oct 2019 fires; sea = dip site |
| `horsh_ehden_test` | **test** | (not recorded here) | centre-window forest 58 % | crosses lon 36° (2 DEM + 2 WorldCover tiles); 2,619 cedar cells; centre moved 2 km NW from the brief's 34.30 N 35.99 E to raise forest from 35 % |

![Chouf training tile: hillshade, land cover, value](figures/tile_chouf_01.png)
![Damour test tile (held out)](figures/tile_damour_test.png)

**Tile bank (`scripts/build_tile_bank.py`, `configs/tile_bank.yaml`, §16 2026-10-14, accepted).** Three
hand-picked training tiles would let the agent memorise one region, so the bank slides a 256² tile over Lebanon
(steps 1–4 always use this v1 size, `tiles.centre_cells`, so re-running them gives the same 60 centres):
1. `pick_tiles`: candidate centres every 4 km on the UTM grid. The centre and all four corners of the central
   128² window must lie inside a hand-drawn 21-vertex Lebanon polygon (±~2 km, 🔴), so no Syrian or Israeli land enters.
2. `screening_landcover` + `window_stats`: a coarse 120 m WorldCover mosaic read from COG overviews (a few MB for
   the whole country). Keep a centre if its central window is ≥ 35 % burnable, has ≥ 1 village/farm cell and is
   ≤ 30 % water (🔴).
3. `heldout_squares` + `square_gap_m`: drop a candidate if its 256² square comes within 3 km of any test or val tile.
4. Seeded greedy pick (seed 20261014): shuffle the survivors and accept each one ≥ 6 km from all accepted centres
   (🔴), up to 60. Ids `bank_00…bank_59` are sorted north→south, then west→east, so they are stable.
5. `--build`: build every tile listed in `tile_bank.yaml` (no re-pick) at 30 m with `build_tile`, re-check the same
   criteria on the central 128² of the real data, save only tiles that pass. `.npz` files are gitignored; the config
   makes the bank reproducible. **Size (D91):** 384², or the largest size in steps of 16 that keeps 3 km from every
   held-out tile at its 384² size: `bank_04/07/14/15` are 336², `bank_22` 256² (at 384² they came 1.25–2.51 km from
   Horsh Ehden / Bentael). `--check-holdout` prints every training tile's size and gap (closest 3.13 km).

All bank tiles are `train`. They have **no cedar boxes**, so cedar value appears in training only on `chouf_01`.

**Excluded bank tiles (D217).** `tile_bank.yaml` `excluded: [bank_38]` lists tiles that are built and listed but never
used. `load_tiles` skips them before reading `meta.json`. `bank_38` is centred at 36.02° E, east of the Anti-Lebanon
crest, so its window lies in Syria (`docs/audit/simv3/PHASE5_DECISIONS.md`). The tile stays listed and built, so the
seeded pick still gives the same 60 centres and no re-pick is needed. Training therefore uses 61 tiles: 59 bank
tiles + `chouf_01` + `akkar_01`.

**Which split a tile belongs to: `tile_split()`.** `configs/tiles.yaml` first, then the bank (always train),
then `meta.json`. The config wins, so a stale `meta.json` (e.g. `bentael_01` still says `train`) can't leak a val
tile into training (§16 2026-10-14). If no tiles are built, `load_tiles` falls back to four procedural `tile_cells` maps
(seeds 0–3 for train, 10,000–10,003 otherwise).

## 5. Frozen evaluation sets — `scripts/make_scenario_set.py`
Each entry stores **every** number the env needs (tile, window centre, ignitions with start minute, wind, wind
shift, moisture, fleet, helibase, station, alarm delay, turnouts, dip distance, `sim_seed`), not just a seed, so a later
change to the sampler cannot silently change the test set. Both files have `frozen: true`; the script refuses to
overwrite them and a hook blocks edits.
- **Test (60):** Damour–Mechref 30 + Horsh Ehden 30; per tile 10 two-fire (second fire at 0/10/20 min, 🔴),
  5 with a wind shift, start hours cycling day/dusk/night, every second scenario ignites within 1 km of a village or farm.
- **Val (60):** Bentael 40 + Chouf 10 + Akkar 10 (§16 2026-10-14). Use it for tuning and early stopping only.
- `ignition_masks`: burnable cells whose centred window fits in the tile, not inside a village/farm, split near/far
  at 1 km. Cedar is not counted as an "asset" here (it is protected value, not a settlement).

**Phase 5 sets val-v2 / test-v2 (D218, tag `test-set-v2`, `scripts/make_scenario_set_v2.py`).** The v1 sets stay
as the "hard" sets: winds up to 43 km/h, a hot-dry easterly, wind shifts and two-fire scenarios. Phase 5 trains on easy
to medium days, so it needs sets of the same kind to measure progress. Each v2 scenario is its v1 scenario with the
same id + `_v2`, tile, window, first ignition, start hour, fleet, bases, delays and `sim_seed`, changed in four ways:
one fire only (the second ignition is dropped); a new mean wind speed drawn uniformly from `scenario.wind.speed_mps`
with seed 20261124 (≤ 20 km/h including the drift; direction kept); no single wind shift (the scenario drift replaces
it); `very_dry` becomes `dry`. The script only reads the v1 files. `configs/val_v2_set.yaml` and
`configs/test_v2_set.yaml` are `frozen: true`, the script refuses to overwrite them and the guard hook blocks edits.
Nobody evaluates on test-v2 before the final report.

## 6. Per-episode variation — `variation.py` (training scenarios only)
| Function | What | Why |
|---|---|---|
| `vary` | Random `k ∈ {0..3}`, flip ∈ {no, yes}; then fuel-load, canopy and terrain noise. Returns `(tile, k, flip)`. | Stops the agent learning "north is uphill here". |
| `rotate_bearing(b, k, flip)` | `b' = (b − 90°·k) mod 360`, then `b' = (360° − b') mod 360` if flipped. | `np.rot90` turns the map counter-clockwise; wind must turn with it or physics breaks. |
| `transform_point(x, y, k, flip, S)` | Each quarter turn: `(x, y) → (y, S − x)`; flip: `x → S − x` (metres, S = 3,840 m). | Moves the Civil Defense station with the map. |
| `_smooth_noise` | Gaussian-filtered white noise, rescaled to std 1. | Smooth patches look like real fuel/terrain variation; per-cell noise would look like static. |

Equations (all from `configs/scenario.yaml`):
- Fuel load: `load_mult = 1 · exp(σ_f · z)`, σ_f = 0.10 (🔴), z smoothed over 4 cells. ±1 std → ×0.905 … ×1.105.
  Rothermel then changes ROS through the bulk density / packing ratio.
- Canopy: `canopy = clip(canopy + 0.05 · z, 0, 1)` (🔴), viewer only.
- Terrain: `elev' = mean + (elev − mean) · s + 5 m · z₂`, s ~ U(0.85, 1.15) (🔴), z₂ smoothed over 128/8 = 16 cells.
- Not varied: land cover, value, water points, dip sites.

**True north (D171, 2026-11-14).** The viewer's demo and live episodes must show the real place the right way up, so
`env.reset(options={"true_north": True})` sets `variation.true_north` on a copy of the config. `vary` still draws `k`
and `flip` (so the fuel, canopy and terrain noise that follow are the same random numbers), then drops them: only the
orientation changes, north stays up. Training never sets it (no key in `configs/scenario.yaml`), so training episodes
keep the random turns. `scripts/check_episode.py --true-north` refuses a demo episode that was turned.

Tested in `tests/test_maps.py`: a slope rising east rises north after one rotation; `transform_point` matches
`np.rot90`/`fliplr`; real tiles are north-up and not mirrored; variation leaves land-cover counts unchanged.

## 7. Synthetic maps and preview
- `uniform_map(size, code, slope, bearing)`: one land-cover class on a plane, `elev = 500 m + tan(slope)·30 m` per
  cell along the upslope bearing. Used by the §15 sanity tests.
- `procedural_map(size, seed)`: `elev = 900 + 250·n(size/6) + 60·n(size/20) + 8·n(2)` m; forest on upper wet slopes,
  grass/crops low, bare above 92 % of the range, villages as discs, one reservoir in the lowest area. Stored as
  seed + parameters, not data (decision 2026-10-11).
- `preview.render`: three panels, hillshade (light from 315°, 45° altitude), land cover over hillshade with water
  points, and `log1p(value)`.

## 7b. Roads — `roads.py` (simulator + viewer; D93, D101)
`fetch_tile_roads` downloads every OpenStreetMap way tagged `highway=*` around a tile once (Overpass API; servers
that answer first) and caches it gzipped in `data/roads/<tile>.json.gz` as polylines in the tile's own metres (x east,
y south of its top-left corner); four classes: main road, street, track, footpath. Latitude/longitude → UTM is Snyder
(1987) eq. 8-9/8-10, written out so the core environment needs no pyproj (`tests/test_roads.py` checks it within 1 m).

**Frame check (D101).** A cache records its CRS, origin and the area it covers (`covers_m`). `load_tile_roads` uses
it for a tile only if it covers that tile in the same CRS, and translates the polylines exactly into the tile's
frame (same UTM grid); otherwise the cache is fetched again. Why: the first caches (D93) were made from the 256²
viewer maps, 1,920 m (64 cells) off the 384² frame, and did not reach the outer ring; nothing checked it, so a new
recording would have drawn its roads 1.9 km off. `tests/test_geography.py` tests the check.

**Road layer.** `road_class_grid` rasterises the polylines on the tile's 30 m cells (sampled every 7.5 m, best
class per cell) into `TileMap.road_class` (0 none, 1 major, 2 minor, 3 track, 4 path), attached when the env loads
its tiles (`attach_roads`, read once per tile per process and kept: D137); it is cropped and turned with the window like every layer. `src/units/roadgraph.py`
turns the drivable classes into a graph (engines drive on it from Phase 4d). For the viewer, `window_roads` cuts the
polylines to an episode window and `scripts/add_viewer_roads.py` writes them into the map file.
Commands: `scripts/fetch_tile_roads.py` (bank-tile caches stay local, like the bank tiles). Data © OpenStreetMap
contributors, ODbL 1.0.

### 7c. Real places — `places.py` (D101)
On real tiles (`scenario.real_geography.enabled`): the helibase is the nearest of four Lebanese Air Force bases
(`units.yaml` helicopter.bases), off-map at its true bearing and distance; dip sites are the window's water bodies
that hold a 3 × 3 all-water block, plus the sea (nearest OSM coastline vertex, `data/geo/coastline_lb.json`), Lake
Qaraoun (centre moved to its near shore by √(area/π)) and Chabrouh; crew water points move to the nearest drivable
road cell within 30 m. All positions turn with the map (rot90/flip). Per-tile table: `scripts/phase4b_geography.py`
→ `docs/audit/simv2/phase4b.md`.

### 7d. Tile names and profiles — `scripts/tile_profiles.py` (D189, metadata only)
The viewer never shows a raw tile id (D194). `scripts/tile_profiles.py` gives every bank tile a name and a profile from
OpenStreetMap: the nearest place (city, town, village or hamlet) to the tile centre, the caza and governorate whose
boundary contains the centre, the land-cover shares and elevation range of the built tile, and a type by simple rules
(reserve / forest · forest + villages · farmland + scrub, 🔴). Nothing is guessed: an empty answer stays empty. It
writes `data/maps/tile_profiles.json` (all tiles) and the viewer's `web/public/data/tiles.json` (train + val only: test
tiles are never listed). OSM answers are cached in `data/geo/`. The simulator never reads either file.

## 8. Worked example: test scenario `test_damour_test_00` (from `configs/test_set.yaml`)
1. **Tile.** `damour_test`, centre 33.715 N 35.480 E, 384 × 30 m = 11.52 km square in UTM 36N (v1: 256, its central 256² unchanged).
2. **Window.** `window_center = [127, 82]` (tile row, col) → origin = (127 − 64, 82 − 64) = **(63, 18)**. The
   window covers tile rows 63–190, cols 18–145. `crop` succeeds because 18 + 128 = 146 ≤ 256.
3. **Ignition.** `[64, 64, 0]`: the window centre, starting at minute 0. `near_asset: true`, so this cell is within
   1 km of a village or farm cell.
4. **Station.** `[2085.0, 1995.0]` m from the window's top-left → col 2085/30 − 0.5 = 69, row 1995/30 − 0.5 = 66,
   i.e. tile cell (129, 87): √(2² + 5²) ≈ 5.4 cells ≈ 160 m from the fire. Crews start almost on top of it.
5. **Helicopters.** Helibase 23.22 km at bearing 217.4° (SW), off-map. Dip distance 11.57 km.
6. **Weather.** 4.04 m/s wind from 96.4° (an easterly), moisture `moderate`, start 09:45, alarm after 18 min.
7. **Variation.** `none`: k = 0, no flip, no noise, so the map is the real Damour terrain, north-up.

Same step as a **training** draw with k = 1, flip = yes: wind from 250° → 250 − 90 = 160° → 360 − 160 = **200°**.
A station at (2085, 1995) m → (1995, 3840 − 2085 = 1755) → flip → **(1845, 1755)** m.

Geographic hold-out check for `bank_04` (34.4414 N 35.9585 E) against Horsh Ehden (34.315 N 35.975 E):
north-south ≈ 0.126° × 111 km ≈ 14.0 km, east-west ≈ 1.5 km. Gap between the two 7.68 km squares:
`dy = 14.0 − 3.84 − 3.84 ≈ 6.4 km`, `dx = max(0, 1.5 − 7.68) = 0` → 6.4 km ≥ 3 km, kept.

## 9. Assumptions
All numbers with sources and confidence: [`knowledge/assumptions.md`](knowledge/assumptions.md).

| Assumption | Value | Conf. | Where |
|---|---|---|---|
| Value weights (D216) | village 45 · cedar 15 · farm 10 · forest 8 · shrub 2 · grass 1 | 🔴 | `tiles.yaml` |
| Excluded bank tiles (D217) | `bank_38` (window in Syria) | – | `tile_bank.yaml excluded` |
| WorldCover → fuel model | table in §2 (no public Lebanese fuel map) | 🟡 | `tiles.yaml` |
| Hydrant at every village ≥ 6 cells | – | 🔴 | `tiles.yaml village_min_cells` |
| Dip site = water body ≥ 30 cells (2.7 ha) | – | 🔴 | `tiles.yaml dip_site_min_cells` |
| Cedar boxes (Shouf, Horsh Ehden), ≥ 1,400 m | approximate outlines | 🔴 | `tiles.yaml cedar_boxes` |
| Canopy fixed per class | 0.6 / 0.15 / 0 / 0.05 / 0.1 | 🔴 | `tiles.yaml` |
| Lebanon polygon | 21 vertices, ±~2 km | 🔴 | `tile_bank.yaml` |
| Bank rules | 4 km stride, ≥ 6 km apart, ≥ 35 % burnable, ≥ 1 asset, ≤ 30 % water, ≥ 3 km hold-out | 🔴 | `tile_bank.yaml` |
| Variation sizes | fuel σ 0.10, canopy σ 0.05, terrain ×0.85–1.15, ±5 m | 🔴 | `scenario.yaml` |

## 10. Known gaps (true as of this refresh)
- **`canopy` is baked in at build time.** `refresh_fuel` rebuilds `fuel` and `value` (D216), not `canopy`. Changing
  the canopy fractions in `tiles.yaml` has no effect on built tiles until they are rebuilt; only the viewer reads canopy.
- **Cedar cells are found by their stored value.** If `value_weights_built` is removed, or a tile is rebuilt with a
  different cedar weight without updating it, `refresh_fuel` no longer finds the cedar cells and they fall back to the
  forest weight.
- **Variation guard reads `meta.json`.** `sample_scenario` skips variation only when `tile.meta["split"] == "test"`,
  not via `tile_split()`. Evaluation uses frozen specs (no variation), so current results are unaffected.
- **Bank tiles are not in git.** On a fresh clone `data/maps/` has only the five named tiles and training uses
  `chouf_01` + `akkar_01` only. Run `scripts/fetch_tile_sources.py` then `scripts/build_tile_bank.py --build` first.
- **Start region depends on tile and window size.** A training fire needs room for a centred W window: (tile − W + 1)²
  cells, i.e. 193² on 384², 145² on 336², 65² on 256² at W 192.

## Commands
```
uv sync --extra gis
uv run python -m src.mapprep.build_tile --tile chouf_01      # or --all (named tiles)
uv run python scripts/fetch_tile_sources.py                  # the 6 source files once (233 MB, data/raw/sources/)
uv run python scripts/build_tile_bank.py                     # screen + pick → configs/tile_bank.yaml (same 60 centres)
uv run python scripts/build_tile_bank.py --build             # build the 60 listed bank tiles (~20 s from local files)
uv run python scripts/build_tile_bank.py --check-holdout     # size + gap to the held-out tiles, per training tile
uv run python scripts/check_tile_centres.py --old <backup> --all   # central 256² identical to the old tiles?
uv run python -m src.mapprep.preview --tile chouf_01         # → docs/figures/tile_chouf_01.png
uv run python scripts/tile_profiles.py [--refresh]            # tile names + profiles from OSM (D189)
uv run --no-sync python scripts/inspect_artifact.py data/maps/chouf_01/static.npz
```

## Questions the instructor may ask
1. *Why WorldCover and not a fuel map?* No Lebanese fire-behaviour fuel map is public (limitation §8.1). WorldCover
   is global, 10 m, and its classes map to standard Anderson fuel models.
2. *How do you know the agent isn't memorising the training map?* Three layers: 60 bank tiles across Lebanon;
   rotation, flip and noise per episode; and test regions (Damour, Horsh Ehden) that no training tile comes within
   3 km of, evaluated on a frozen, explicit scenario file.
3. *Why store explicit scenarios instead of seeds?* A seed only reproduces a scenario while the sampler code stays
   the same. Explicit numbers keep the test set identical after any code change.
4. *Why rotate the wind with the map?* Otherwise a fire that should run uphill with the wind would see the wind
   blowing across the slope, which is a different physical situation. The test checks that a slope rising east
   rises north after one rotation.
5. *Why rebuild fuel at load time?* Fuel is stored as a list index; adding FM8 shifted the indices. Rebuilding
   from raw land cover makes every tile follow the current config.
