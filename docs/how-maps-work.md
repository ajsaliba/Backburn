# How maps work (`src/mapprep/`)

**Purpose.** Turn public satellite data into the static layers the fire engine and the viewer need,
and vary them every episode so the commander can't memorise one map.

```
configs/tiles.yaml (centre lat/lon, split)
      │  build_tile.py  (windowed HTTP reads of two Cloud-Optimised GeoTIFFs → a few MB per tile)
      ├─ Copernicus DEM GLO-30  ──bilinear──►  elevation  (UTM 36N, 30 m, 256×256 = 7.7 km)
      └─ ESA WorldCover 2021    ──mode────►  land cover → fuel model, value, canopy, water/dip flags
                                              + cedar boxes (Shouf reserve) → value 50
      ▼
data/maps/<tile>/static.npz + meta.json   (≈ 270 KB, committed)       preview.py → docs/figures/
      ▼  per episode (src/env/scenario.py)
crop 128×128 window centred on the ignition → variation.py (rot90/flip + wind, fuel-load noise,
canopy noise, terrain exaggeration + bumps) → WildfireEnv
```

## Tiles built (2026-10-13)
| Tile | Split | Elevation | Land cover | Notes |
|---|---|---|---|---|
| `chouf_01` | train | 318–1,661 m | tree 54 %, grass 26 %, shrub 12 %, built 8 % | 265 cedar-reserve cells (value 50) |
| `bentael_01` | train | 0–1,007 m | tree 69 %, built 13 % | sea in the corner → dip sites |
| `akkar_01` | train | 389–1,125 m | tree 62 %, grass 20 % | |
| `damour_test` | **test (held out)** | 0–719 m | tree 55 %, shrub 14 %, water 5 % | Oct 2019 fires; sea = dip site. **Never train on it.** |

![Chouf](figures/tile_chouf_01.png)

## Land cover → simulation layers (`configs/tiles.yaml`)
| WorldCover | Fuel model | Value class | Default canopy |
|---|---|---|---|
| 10 tree | FM10 timber litter + understory | forest 1 (cedar 50 inside the reserve boxes above 1,400 m) | 0.6 |
| 20 shrubland | FM4 chaparral (≈ maquis) | shrub 0.5 | 0.15 |
| 30 grassland | FM1 short grass | grass 0.3 | 0 |
| 40 cropland | FM1 | farm 20 | 0.05 |
| 50 built-up | FM9 (village gardens, burnable) | village 100 | 0.1 |
| 60/70/80/90/95/100 | non-fuel | – | 0 |

**Water.** Crew water points = water bodies ≥ 2 cells + one hydrant/tanker point at the centre of every
village ≥ 6 cells (🔴). Helicopter dip sites = water bodies ≥ 30 cells (sea, large reservoirs). If a
window has no dip site, the env places one off-map at the scenario's 5–15 km distance.

**Canopy.** Fixed fraction per class (the spec's fallback); Hansen tree cover is a W1 Could.
**Fire history.** All ones for now; weighting ignitions by NASA FIRMS density is the W1 task
"confirm tiles with FIRMS" — add a `fire_history` layer in `build_tile.py`.

## Variation (`variation.py`)
`np.rot90` turns the map counter-clockwise, so a bearing b becomes b − 90°·k; a left-right flip turns
b into 360° − b. `rotate_bearing()` applies exactly this to the wind so physics stays consistent
(tested: a slope rising east rises north after one rotation). Fuel-load noise multiplies the fuel load
(log-normal, σ = 0.1, smoothed over 4 cells) — Rothermel then changes the ROS through the packing ratio.

## Synthetic maps (`synthetic.py`)
`uniform_map` (one fuel on a tilted plane) for the sanity tests, and `procedural_map(seed)` — ridges,
forest on upper slopes, grass/crops low, villages, a reservoir — used when no tiles are built.

## Commands
```
uv sync --extra gis
uv run python -m src.mapprep.build_tile --tile chouf_01     # or --all
uv run python -m src.mapprep.preview --tile chouf_01
uv run python scripts/inspect_artifact.py data/maps/chouf_01/static.npz
```

## Questions the instructor may ask
1. *Why WorldCover and not a fuel map?* No Lebanese fire-behaviour fuel map is public (stated limitation §8.1).
2. *Why 30 m?* Matches the DEM resolution and the cell size of the contract.
3. *How do you avoid overfitting to Chouf?* Random windows + rotation/flip + fuel/terrain noise, and evaluation on the
   held-out Damour tile.
