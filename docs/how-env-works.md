# How the environment works (`src/env/`)

**Purpose.** Wrap fire + map + units into one standard Gymnasium environment (`WildfireEnv`) that MaskablePPO,
the baselines and the evaluation harness all call the same way: `reset → (step, action_masks)* → done`.

```
configs/*.yaml ─► load_config ─► WildfireEnv(split, map_source, record)
                                    │
reset(seed, options) ───────────────┤ options["spec"]  → scenario_from_spec  (frozen test/val entry, nothing sampled)
                                    │ else             → sample_scenario     (training: tile, ignition, weather, bases)
                                    │ options["start_hour"] → same scenario, clock fixed (D126; not with "spec")
                                    ▼
                         _setup_world: FireGrid + ROS field · staging · helibase · station · dip sites · water points
                                       · 6 unit scripts waiting at their bases · threat map · static obs channels
step(action) ─► orders (masked → default mode) ─► 5 × _physics_minute ─► truncation check
                                                     │  weather → units.tick → fire.step → crews caught?
                                                     │  → value lost → delayed ignitions → belief → frame
               ─► threat map ─► forecast ─► reward ─► obs {grid, vec} + info      (masks: env.action_masks())
```

## 0. The fleet: 13 fixed slots (Phase 4c, D102) — `src/env/fleet.py`
The action always has 13 slots, grouped by type: heli ×3 · engine ×4 · hand crew ×3 · drone ×3 (`contract.FLEET_LAYOUT`,
fleet max D99). An episode's **fleet** says how many of each are really there and fills the first slots of each group
(`env.slot_units`: the unit or None; `env.units`: present units only). Where the fleet comes from, first match wins:
`--fleet h,e,c,d` (= `units.fleet_override`) → a set entry's `fleet` (v1 sets: 2 · 2 · 2) → `scenario.fleet_sampler`
(training; off by default) → `units.fleet`. **Since D140 `units.fleet_override` defaults to "3,4,3,3"**,
so every episode, also on the frozen sets (whose entries say 2 · 2 · 2), gets 3 helicopters · 4 engines · 3 hand crews · 3
drones; set `units.fleet_override: null` to use a set's own fleet. An **absent slot** is masked to sector 0 + one no-op mode
(heli HOLD · engine RETREAT · hand crew RETREAT · drone RETURN), its 15 status values (8 statuses since 4e) are 0 and its
action is ignored.
Why a fixed shape: one policy can then train and be tested on every fleet size. Turnout times are drawn per present
unit; a sampled fleet uses its own random streams so the rest of the scenario does not depend on it.

## 1. One step = one decision = 5 physics minutes — `wildfire_env.py`
1. **Orders.** For each present unit read `(sector, mode)` of its slot from the flat action (`action[2·slot]`,
   `action[2·slot+1]`); absent slots are skipped.
   If the mode is masked (a baseline may send one anyway), the unit's `default_mode()` is used instead.
2. **Five physics minutes** (`DECISION_EVERY_MIN = 5`), each one:
   - `_update_conditions`: the moisture class follows the daily cycle, a scheduled wind shift may fire, and every
     15 min the wind walk (S9) moves the wind a little; any change rebuilds the ROS field.
     The 8-direction ROS field is rebuilt **only when** one of them changes (it is the expensive part).
   - every unit `tick(ctx, 1 min)` (moves, drops, sprays, cuts line, refills);
   - `fire.step(1 min)`; spot fires become `spot` events;
   - `check_caught` for each crew → `crews_caught += 1`;
   - `value_lost += Σ value of cells that became BURNED this minute` (a cell put out by water is not lost);
   - `t += 1`; a delayed ignition (second/third fire of a scenario) is lit when `t == t0`;
   - belief update (v2 only) and, if recording, one frame.
   The loop stops early if no cell is burning **and** no ignition is still pending.
3. **End flags.** `terminated` = fire out (no BURNING cell, no pending ignition) **or escaped** (contract v2; since G5, D152: the
   fire holds the window border, ≥ 3 border cells burned (put-out excluded), the first ≥ 10 min ago, a border cell
   still burning; checked every physics minute; the loop stops that minute, adds an `escape` event and
   `info["escaped"] = True`; see §6 for the penalty). `truncated` = `not terminated and
   t ≥ 360`. On truncation the still-burning cells are stored as `burning_at_cutoff_ha` / `value_at_risk_at_cutoff`
   (evaluation only, decision D10); they enter the reward only if `count_burning_at_truncation: true` (it is false).
4. Threat map, noisy forecast, reward, observation, info.

*Why truncation and not termination at 6 h:* SB3 then bootstraps from the critic, so the agent still pays for the
losses an unfinished fire will cause. This is only valid if the agent cannot see how much episode time is left
(Pardo et al. 2018): the observation has time of day but **no episode clock**
(`test_observation_has_no_episode_clock`). `test_six_hour_limit_reaches_sb3_as_a_truncation` checks that SB3's
`DummyVecEnv` receives `info["TimeLimit.truncated"] = True` after exactly 72 decisions.

## 2. Scenario sampling — `scenario.py` (`PROJECT.md` §5.7)
Everything is drawn from the episode's `np_random`, so a seed reproduces the episode (`test_same_seed_gives_identical_episode`).

| Step | What the code does | Numbers (`configs/`) |
|---|---|---|
| Tile | uniform over the env's split (`load_tiles`, ATLAS `src/mapprep/catalog.py`); split comes from `tiles.yaml`/`tile_bank.yaml`, not `meta.json` | procedural tiles if none are built |
| Fuel | `refresh_fuel` rebuilds fuel from land cover at load time, so adding a fuel model never shifts stored indices | – |
| Ignition | burnable cell × fire-history density, ×4 within 1 km of a cell with value ≥ 20, ×0.25 *on* such a cell ("next to, not inside"); must be ≥ 64 cells from the tile edge | `near_value_boost 4.0` 🔴 |
| Window | W×W crop centred on the ignition → ignition at cell (W/2, W/2); W = `window.cells` (128 or 192, contract v2) | `window.cells` |
| Variation | training only: rot90 × flip + fuel/canopy/terrain noise; the ignition and the wind bearing turn with the map | `variation.*` 🔴 |
| Number of fires | **exactly one per map** (D161, supersedes D121): the ignition above, lit at minute 0; no second fire is sampled. Only the frozen v1 sets hold two-fire entries (second fire 0 / 10 / 20 min later, ≥ 20 cells from the first and from the border, written by `scripts/make_scenario_set.py`); the env replays them as stored | `min_separation_cells`, `border_margin_cells` (set generator only) |
| Wind | 20 %: hot dry easterly 8–12 m/s, 90° ± 20°, forces `very_dry`; else 2–12 m/s, 60 % from 250° ± 30°, 40 % from 90° ± 35° | 🔴 |
| Wind walk (S9, 2026-10-18) | the sampled wind is the MEAN; around it an Ornstein–Uhlenbeck walk (exact AR(1) step every 15 min, ρ = e^(−15/60)) with long-run std 15° in direction and 15 % in speed; own generator seeded from the episode seed (same seed → same wind, no other draw moves); a scheduled shift moves the mean | `wind.walk.*` 🔴 |
| Moisture | very dry / dry / moderate = 0.3 / 0.4 / 0.3 | 🔴 |
| Start hour | `sample_start_hour`: 75 % uniform in 08:00–18:00, 25 % uniform in 18:00–08:00 (wraps midnight) | `day_prob 0.75` 🔴 |
| Alarm | integer minutes from ignition until dispatch; counted once | `alarm_delay_min [10, 20]` 🔴 |
| Turnout | per slot, integer minutes after the alarm | heli `[5, 10]` · crew `[5, 10]` 🔴 |
| Helibase | real tiles: nearest real Air Force base at its true bearing/distance (D101, 🟡); synthetic: 8–25 km, random bearing | 🔴/🟡 |
| Station | centre of the nearest built-up cluster ≥ 6 cells in the tile (384² since D90); none → off-map 5 km away | 🔴 |
| Dip sites | real tiles (D101): window water with a 3 × 3 all-water block + sea (OSM coast), Qaraoun, Chabrouh; synthetic: window water, else one point 5–15 km away | 🟡/🔴 |
| Water points | on the nearest drivable OSM road cell within 30 m (D101, D95 rule), else the nearest passable cell | 🔴 |

*Why day-weighted start hours (06bad28, team 2026-10-15):* helicopters are grounded 18:00–06:00, so uniform 0–24 h
starts gave about half the training episodes without air support. The frozen sets keep their own day/dusk/night mix.

*Why bases instead of patrols (team 2026-10-14):* in reality nobody is pre-positioned over a fire. Each unit
waits at its base until `alarm + turnout[slot]`, then travels for real (helicopters straight, trucks along
`GroundRouter` paths). This replaced the old flat "dispatch delay 15–30 min".

*Training ignitions are re-drawn (Step 5)* when they fall within 90 m of the station (D151) or when no road piece joins
the station's road to a road cell within 1 km of the ignition (D155, `scenario.road_path_check`, logged at INFO; about
8 % of draws). The frozen sets keep their ignitions. For the report only, `scenario.diagnostics.dispatch_at_ignition`
(D156, default off) lets every unit leave at minute 0.

**Frozen scenario sets.** `configs/test_set.yaml` and `configs/val_set.yaml` (60 scenarios each) store
**explicit** scenarios: tile, window centre, ignitions `[row, col, t0]`, start hour, wind, optional wind shift,
moisture, helibase, station, alarm, per-slot turnout, dip distance, `sim_seed`. Replay with
`WildfireEnv(split=...).reset(seed=e["sim_seed"], options={"spec": e})`. `scenario_from_spec` samples nothing, so a
later change to the sampler can never change a frozen set. A train env refuses a test/val tile (`ValueError`).

**Worked example**, `test_damour_test_00` (`configs/test_set.yaml`): start hour 9.45 (decimal = 09:27), wind 4.04 m/s from 96.4°,
moderate, alarm 18 min, turnout `[7, 10, 10, 6, ...]`, helibase 23.22 km. Heli 1 leaves at 18 + 7 = 25 min and
flies 23.22 km / 2 km/min ≈ 11.6 min to the window centre (= the ignition), so it is over the fire at
≈ minute 37, during decision 8. Crew 2 leaves first (18 + 6 = 24 min) but drives a routed path. In `vec`:
time sin, cos = sin, cos(141.75°) = 0.619, −0.785 · minutes to dark = (18 − 9.45) · 60 / 720 = 0.71 ·
wind 4.04 / 15 = 0.269, sin, cos(96.4°) = 0.994, −0.111.

**One fire per map (D161).** A sampled scenario has one ignition, lit at minute 0. The env still accepts the list of
ignitions and start minutes a frozen spec stores (`ignition_times`): a later ignition is lit at its minute, the episode
ends as escaped if any burning cell reaches the border, and as fire-out only when nothing burns and no ignition is still
to come. There is no per-fire bookkeeping (`fires.py` and `info["fires"]` were removed in #46).

**Logistics points** (`_setup_world`): staging = 50 cells (1.5 km) **upwind** of the ignition (of the first one in a frozen
two-fire spec, 🔴), clipped into
the map and snapped to a drivable cell (crew RETREAT target, drone home). Water points = real ones of the window,
else one point 3 km further upwind of staging.

**True north (D171):** `reset(options={"true_north": True})` keeps the map's real orientation: the rot90 / mirror is still
drawn (so the fuel, canopy and terrain noise and every later draw are the same) and then dropped. The demo episodes and
the live server use it; training does not (rotation is there to make the agent learn general tactics, not one map).

## 3. Observation — `observation.py` (contract, `PROJECT.md` §5.5)
`grid` float32[14, W/2, W/2], every channel in 0–1 (contract v2). Each channel is built on the W × W window, then
pooled in 2 × 2 blocks (`Pooler`: reshape [W, W] → [W/2, 2, W/2, 2]): burning, wet, threat and the unit positions take
the block **max** (one burning cell stays visible), the rest the block **mean**. W is a multiple of 16, so a block never
straddles two sectors. Static channels are pooled once at reset. Example: one burning cell at (5, 7) → block (2, 3) = 1 in
channel 0, but 0.25 in channel 1 if that cell were BURNED.

| # | Channel | How it is computed |
|---|---|---|
| 0 / 1 / 3 | burning / burned / firebreak | 0/1 from the cell state |
| 2 | wet | `wet_left / 30 min` on WET cells |
| 4 | non-fuel | `~burnable` (static) |
| 5 | spread potential | `max over 8 directions of ROS / 30 m/min`, clipped, only on UNBURNED/WET cells |
| 6 | elevation | min–max in the window (static) |
| 7 | slope | `tan(slope)` clipped to 1 (static) |
| 8 | value | `log1p(value) / log1p(100)` → village = 1, forest ≈ 0.15 (static) |
| 9 | threat | see §4 |
| 10–12 | heli / crew / drone positions | 1 in the unit's cell if on-map and not injured; disabled drones never drawn |
| 13 | seen mask | all 1 in v1 |

`vec` float32[13 + 12 × 13 = **169**] (v1: 13 + 12 × 6 = 85), clipped to [−5, 5]:
- **13 global:** time sin, cos (`2π·hour/24`) · night flag · minutes to dark / 720 (0 at night, capped 1) · wind
  speed / 15 · wind-from sin, cos · forecast speed / 15 · forecast sin, cos · moisture one-hot (very_dry, dry, moderate).
- **12 per slot** (all zeros for an absent slot): available · x / 3840 · y / 3840 (clipped −2…3, so off-map bases still show) · status one-hot
  (idle, traveling, working, refilling, grounded) · water fraction · fuel/battery fraction · order sector / 63 · order mode / (n_modes − 1).

**`scenario.obs_mode` (D170):** `full` (default) = the grid shows the true fire; `drone` = only cells under a drone or
within 3 cells of a crew are updated, elsewhere the last seen state, and channel 13 marks what is seen now. Same shape in
both modes, so the same network works on either.

The spec only says "VEC_DIM in `src/contract.py`"; 85 is what the per-slot list needs (decision D9).
The forecast is the EXPECTED wind 1 h ahead — the mean wind (including a scheduled shift) plus the walk's current
offset decayed by e^(−60/τ) = 0.37, since the walk drifts back to the mean — plus noise N(0, 1 m/s), N(0, 15°) 🔴.

## 4. Threat map — `threat.py`
Earliest arrival time of the fire at every cell, as a shortest path on the grid graph with the engine's 16 spread
directions (8 grid + 8 knight edges; a knight edge needs fuel in the two cells it passes between, as in the engine):

    edge i→j weight = d_ij / ROS_ij  (+ wet_left_j)     [m / (m/min) = min]      d = 30, 42.4 or 67.1 m
    threat = clip(1 − arrival_min / 360, 0, 1)            (1 = burning now, 0 = not within 6 h)

Only UNBURNED/WET cells can receive fire; firebreak, burned and non-fuel cells cut paths. Solved by
`scipy.sparse.csgraph.dijkstra` from all burning cells at once with `limit=360`. *Why d/ROS:* it is exactly the time the
spread engine's accumulator needs to cross that edge. *Perf:* the edge structure is built once per grid shape and
cached (`_grid_graph`); each call refills only the weights, direction by direction on 2-D array slices (0.4 ms for
262,000 edges, 2026-10-18; gathering edge by edge took 1.6–7 ms). Helicopter targeting and the commander both
use it. In v2 it is computed from the belief, not the true state.

**On the pooled grid (D88, 2026-10-24, `scenario.threat.pool: 2`, default).** The agent sees the threat at 60 m anyway, so
it is computed on 2 × 2 blocks: a block burns if one of its cells burns; it can receive fire if one is UNBURNED or WET;
its wet delay is the smallest wet time left among those (0 if one is dry); its ROS per direction is the mean over its
cells with ROS > 0 (cached until the wind walk replaces the ROS field); edges are 60, 84.9 or 134.2 m. The 60 m map is
repeated back to 30 m for the helicopter script. Worked example: uniform fuel at 2 m/min, fire on the left edge → the
block 10 blocks away is reached after 10 × 60 / 2 = 300 min (the 30 m map gives 285–300 min for its 4 cells). Measured
on 60 val fires: mean difference 0.09 vs the old max-pooled 30 m map, same escape verdict on every fire, 5.7 → 2.9 ms
per call (`scripts/compare_threat.py`). `pool: 1` restores the Phase 2 map.

**Arrival map for the units (Phase 4e, D120).** The units read the threat map back as minutes:
`arrival = (1 − threat) × 360` (inf where threat is 0), minus the minutes since the decision that computed it
(`WildfireEnv._arrival_now`, `WorldContext.arrival_min`). Helicopters and engines aim at the unburned cell of their sector
the fire reaches soonest but not before they can get there (interception); crews and trucks leave a cell the fire reaches
within `crew.retreat_arrival_min` (10 min 🔴). It is refreshed with the threat map at every decision (5 min), so it lags by
up to 5 min.

**Roads and walking (Phase 4d, D119).** On a real tile with a road layer, `reset` builds the window's road graph
(`RoadGraph`, gaps ≤ `roads.bridge_gap_cells` joined) and the crews' walk router (`GroundRouter` with `crew.walking`), snaps
the station and staging to the main road piece and every water point to its nearest road cell (`engine_water_points`),
and keeps `claims` (each engine's park / target / line cell) across minutes so engines do not stack. Synthetic maps have
no road layer: engines then drive the v1 way.

## 4b. Logistics points — `logistics.py` (D166)
`place_logistics(window, scenario, cfg, wind_from_deg, rng)` decides, once per episode, where things are: staging
(upwind of the fire), the station, the helibase, the dip sites, the water points, the road graph and the two routers.
It returns a `Logistics` record; the env copies its fields (`env.staging`, `env.roads`, …) and passes them to the units
in the `WorldContext`. It was the middle of `_setup_world`; the lines and their order are unchanged, so each random
draw happens at the same point and the same seed still gives the same episode.

## 5. Masks — `WildfireEnv.action_masks()`
Since D163 the env does not hold the per-type rules: each unit answers `allowed_modes(night)` (helicopter: HOLD only
at night; a caught crew: RETREAT only; a disabled drone: RETURN only) and the env puts the answers side by side. An
absent slot still gets sector 0 + its no-op mode from the contract.

Flat boolean vector of length `sum(nvec)` = 6 × 64 + (3+3+4+4+3+3) = **404**, the format sb3-contrib expects.
Sectors are always allowed. Modes: helicopter at night → HOLD only · injured crew → RETREAT only · drones while
`drone.enabled: false` (v1) → RETURN only. *Why mask:* the agent never wastes samples learning that a
night drop does nothing (`test_drop_is_masked_at_night`, `test_drones_are_masked_to_a_single_option_in_v1`).

## 6. Reward — `reward.py` (contract terms, numbers in `configs/reward.yaml`, `PROJECT.md` §5.6)

> **Current reward = Phase 5 (D216, contract v3, D221).** This section describes the contract-v2 reward
> (`scheme: contract_v2`, kept for comparison) with the land values of its time (village 100 · cedar 50 · farm 20 ·
> forest 1 · shrub 0.5 · grass 0.3). The current values are village 45 · cedar 15 · farm 10 · forest 8 · shrub 2 ·
> grass 1, and the Phase 5 terms are listed in [Phase 5 changes](#phase-5-changes-2026-11-24-reward-scenarios-evaluation-sets) below.

    r = −( Δvalue_lost + C_crew·Δcrews_caught + c_fly·Δheli_flight_min − B_out·[fire out] + C_escape·[escaped] ) / V_norm

| Term | Config key | Value | Unit |
|---|---|---|---|
| V_norm | `value_norm` | 1,000 | value units (1 = one forest cell) |
| C_crew | `crew_caught_penalty` | 5,000 | value units per crew (= 50 village cells) |
| c_fly | `heli_flight_min_cost` | 1 | value units per helicopter airborne minute |
| B_out | `fire_out_bonus` | 500 | value units, once, when the fire is out (not on an escape) |
| C_escape | `escape_penalty` | 10,000 🔴 | value units, once, when the fire escapes (contract v2; placeholder, Phase 5) |

Δ = change during this decision. `info["reward_terms"]` holds the four terms already divided by V_norm.
*Why one divisor:* every term is in the same currency, so their ratios are explicit (crew ≫ village 100 > cedar 50
> farm 20 > forest 1). *Why outcomes only:* a reward for drops or line length would be farmed.

**Worked example** (one decision): 3 forest cells (3 × 1), 1 farm cell (20) and 2 grass cells (2 × 0.3) burn out;
both helicopters fly the whole 5 min; no crew caught; fire still burning.
`loss = 3 + 20 + 0.6 + 1·10 = 33.6` → `r = −33.6 / 1000 = −0.0336`
(terms: value −0.0236, flight −0.010). If instead the last burning cell goes out this decision with 0.5 value lost
and 10 flight min: `r = −(0.5 + 10 − 500) / 1000 = +0.4895`. A crew caught alone gives −5.0. A do-nothing
episode sums to about −79 (`PROJECT.md` §5.6).

## 7. Info keys — `_info()`
Contract: `burned_ha` (BURNING + BURNED cells × 0.09 ha) · `value_lost` (cumulative) · `water_used_L` ·
`flight_min` (heli airborne, cumulative) · `crew_min` · `fire_out` · `units` (per slot: frame dict + `fuel` +
`available`). Extra: `crews_caught` · `burning_at_cutoff_ha` · `value_at_risk_at_cutoff` (0 until truncation) ·
`crown_cells` (cells currently in the crown-fire proxy) · `sim_version` · `t_min` · `reward_terms` (`{}` after reset) ·
`decision` (D122: the last decision log, None after reset).
The extras were added for the realism audit and eval tables (ff79153); they do not change the contract.

## 8. Recorder — `recorder.py` → viewer (episode format v2, `PROJECT.md` §10.2, D122)
`WildfireEnv(record=True)` keeps an `EpisodeRecorder`; everything about the file lives in CHRONICLE (`recorder.py`, D162):
the env only calls `start_recording` at reset, `record_minute` each minute and `episode_ending` at the end, and
`save_recording(env, dir, run_id)` writes two files:
- `runs/<run_id>.json.gz`: `{"format_version": 2, "contract_version": 2, "header", "frames", "ending"}` (key lists
  `EPISODE_*` in `src/contract.py`; spec `docs/audit/simv2/phase4_design.md` §4). CHRONICLE builds the header
  (`episode_header(env)`): `run_id, policy, seed, sim_version, config_hash, git_commit`, `map` (tile, window size, origin on
  the tile in cells and in UTM metres before any rotation, CRS, rotation/flip), `start_hour, frame_min 1,
  decision_every_min 5, max_min 360`, `weather` (wind, moisture, wind shift), `fleet` (id, type, slot), `places`
  (helibases with names, every dip site with names for the real off-map ones, water points, station, staging),
  `statuses`, and the v1 keys `map_id` + `config` (scenario, fleet, slots, bases).
  **One frame per physics minute** (frame 0 at reset): `t`, `fire` = only cells that changed, as `[row·W + col,
  "STATE"]` (frame 0 lists the ignitions relative to the static map), `units`, `events` (`drop, spray, firebreak,
  spot, ignite` (with `fire`), `caught, wind_shift, escape, extinguish` (water put a BURNING cell out: it stays BURNED for
  good, D135)), `wind {speed, dir}`, `metrics {burned_ha, value_lost,
  water_used_L, flight_min, hour, flame_length_max_m}` (flame length added D172, key list in `scripts/check_episode.py`; the longest
  Byram flame on the front that minute), `fires` (per fire: `id, started, burning_cells, burned_ha, out`).
  **Each unit** (`unit_entry(env, unit)`): `id, type, x, y, status, order, water_L, fuel` (helicopter fuel / drone battery
  minutes, null for ground units), `reason` + `target` (`unit.report`, see `how-units-work.md`), **`path`** = the points
  it moved through in the minute that ends at this frame (starts at the previous frame's position, ends at `x, y`), and
  for engines **`crew`** = `{x, y, on_foot, path}` while the crew walks (null while aboard).
  **Decision minutes** (`step`): the frame of the minute the orders are given gets `decision {k, t, units: [{id, order,
  new_order, masked, reason, target, eta_min}]}`; `reason / target / eta_min` are filled after the first physics
  minute, once every unit has acted on its order. `info["decision"]` holds the same dict.
  **`ending`** (last step): `t, reason` (`escaped` if the fire reached the border, `time_limit` at 6 h, else
  `fire_out`), `escape_cells` (burning border cells), `burned_ha, value_lost, crews_caught, fires`.
- `maps/<map_id>.json`: static layers (elevation, landcover, fuel, canopy, value, water_point, dip_site) as flat
  row-major lists + meta incl. staging, heli_base, dip sites, water points, the real places' names.
*Why sparse diffs:* a 6 h episode is 361 frames; full 192² grids each frame would be tens of MB. A v2 file with paths is
~70 KB gzipped (3 fires, 6 h, nearest-flames).
*Why a recorded path:* one position per minute is not enough to draw a truck on a winding road or a helicopter that
turns at the dip site; with the path the viewer draws what the unit did and never routes it (D98).
`test_recorder_frames_rebuild_the_final_state` replays the diffs and compares with the final grid, and runs
`scripts/check_episode.py` (the format v2 check of the integration CI) on the file. Since Step 6 (D173) the checker also
replays the whole episode: paths continuous, only legal cell changes, every new WET / FIREBREAK / extinguished cell
explained by a drop / spray / firebreak / extinguish event that minute, ending consistent with the fire; CI runs it on
every committed demo episode (`--all --true-north`). `tests/test_live.py` checks live = replay (same seed, hour and
policy → identical frames).
Inspect a run with `uv run --no-sync python scripts/inspect_artifact.py <file>` (do not open it directly).

## 9. Debug view — `debug_view.py`
Day-1 fallback viewer (§9): runs one episode with a baseline policy and saves a matplotlib GIF (land cover ×
hillshade, fire states on top, ▲ heli, ■ crew, ● drone). Also `env.render()` with `render_mode="rgb_array"`.

    uv run python -m src.env.debug_view --policy nearest --seed 3      # → docs/figures/debug_nearest_s3.gif

![nearest-flames, seed 3](figures/debug_nearest_s3.gif)

## Speed
**2026-11-11 (system design pass, D158/D159, i7-13650HX, W 192, 16 mixed training episodes each):** 74.2 ms per decision
with nearest-flames (13.5 /s; 81.8 ms before the route memo) and 54.3 ms with line_ahead (18.4 /s; was 58.0). The Batch 1
unit doctrine made the env ~3× slower than on 2026-10-24, so training is env-bound again. `load_tiles` (ATLAS, `src/mapprep/catalog.py`) now loads the
tiles once per process and config and shares them between envs (~98 MB per extra env instead of ~312 MB), which makes
several envs per worker process practical for the future training code (the RELAY transport that used it was removed,
D168). Time split and the communication map:
[`docs/system/SYSTEM_DESIGN.md`](system/SYSTEM_DESIGN.md) §5–§7.

Benchmark 2026-10-15 (i7-13650HX laptop, 60 frozen val scenarios, nearest-flames;
`docs/audit/2026-10-15-progress-report-2.md`): full env 87.7–95.9 decisions/s single process (budget ≥ 50) ·
415.5 decisions/s with 10 workers (budget ≥ 300) — sim-v1. **Now (16 directions, 2026-10-22):** 70.5–75.6 decisions/s single process, 10 workers 282 ± 35 by `benchmark.py` (total ÷ slowest worker), 324 counted per busy worker (`benchmark.py` prints both numbers since 2026-10-22).
**Real training** (PPO smoke test, 2026-10-22, removed since D168, `docs/audit/simv2/phaseS.md`): **73.5 decisions/s incl. learning** with 10 `SubprocVecEnv` workers (2 M decisions ≈ 7.6 h). Per 2,560 decisions: env stepping ~17 s — through
`SubprocVecEnv` the env alone gives 153 decisions/s, because all workers step in lock-step and wait for the slowest fire, and 10 observations of 917 KB cross the pipes every step — policy forward ~11 s, PPO update ~9 s.

**Phase 2 (contract v2, 2026-10-22, escape on):** one process 69.0 dec/s at W 128, 41.8 at W 192 (budget ≥ 50 ❌);
per decision 14.2 ms (W 128) / 24.5 ms (W 192): crews 3.4 / 5.8 (routing 2.0 / 4.4), threat map 3.0 / 6.2, fire step
3.0 / 3.3, ROS rebuild 2.1 / 4.4, observation 1.1 / 2.3 (`scripts/profile_env.py`). PPO training (compact obs, 4 learner
threads, 14 workers, n_steps 512): **136 dec/s at W 128 / obs 64**, 75 at W 192 / obs 96 — env-bound.

**Speed step (W 192, 2026-10-24, 3 alternating runs each, i7-13650HX + RTX 4050, AC, "Best performance"):** optional Numba
for the fire front and the truck route (D86): 1 env 41.2 → 53.1 dec/s; + threat map on the pooled grid (D88): final
acceptance run 59.9. PPO training: 74.6 → 75.7 with Numba (within noise) → 92.3 with the pooled threat map; final 93.3
(2 M ≈ 6.0 h). At obs 96 the learner (CNN forward + PPO update), not the env, now sets the training speed.

## Assumptions
All flagged numbers, sources and confidence: [`knowledge/assumptions.md`](knowledge/assumptions.md)
(section "Scenario and reward"). In this module: every row marked 🔴 above, plus night 18:00–06:00 🟡.

## Questions the instructor may ask
1. *Is it an MDP?* v1 observes the full fire state, unit states, weather and time of day; the hidden remainder
   (RNG state, sub-cell positions, the true future wind) makes it near-Markov. `scenario.obs_mode: drone` (D170;
   fire known only under drones and within 3 cells of crews) is explicitly a POMDP.
2. *Why decide every 5 min, not every minute?* Orders are temporally extended (units keep executing them), so there
   are 72 decisions instead of 360 → easier credit assignment; γ = 0.99 per decision ≈ an 8 h horizon.
3. *Why does reaching the border END the episode (terminated) with a penalty?* The task is initial attack. Cells outside
   the window never burn, so without a penalty a fire pushed out of the window would cost nothing and the agent could
   learn that. Escape = initial attack failed; C_escape stands for what the fire burns afterwards (placeholder, Phase 5).
3b. *Why is the 6 h limit `truncated`, and can the agent exploit it?* `terminated` would tell PPO that losses after
   the cutoff are free. The agent cannot see elapsed episode time, so bootstrapping is valid (tested).
4. *Can the agent farm reward?* No activity terms exist; only losses, flight cost, crew safety and the fire-out bonus.
5. *How do you avoid overfitting to maps and weather?* Random tile, rotation/flip with the wind turned to match,
   fuel/terrain noise, wide weather draws; tested on held-out tiles in frozen explicit sets never used in training.

## Phase 5 changes (2026-11-24): reward, scenarios, evaluation sets

- **Reward (D216, `configs/reward.yaml` `scheme: phase5`).** Land values village 45 · cedar/reserve 15 · cropland 10 ·
  pine/oak 8 · shrub 2 · grass 1 (`configs/tiles.yaml`; the tiles keep their build-time values and the value layer is
  re-derived at load). Per decision: −(value of cells burned out + ½ the value of cells water put out + village exposure
  (10 % of a village cell's value per 10 min while a neighbour burns) + 0.02 per burning cell-minute + 0.5 per
  helicopter flight minute + 45 per crew caught − 40 if the fire is out + escape) / 1,000. Escape ends the episode with
  −max(value in the fire's projected path = Σ value × threat over unburned cells, 2 × the value lost so far, 3 × the burn-on estimate = Σ value of the unburned cells the fire reaches before the 6 h limit, D225). The 6 h limit
  is a truncation. `scheme: contract_v2` gives the old reward back. The bookkeeping is `WildfireEnv._p5_*`.
- **Scenarios (D217).** Mean wind 0.8–4.44 m/s (≤ 20 km/h with the drift); curriculum stages ≤ 10 / ≤ 15 km/h in
  `configs/training.yaml`; no hot-dry easterly, no single wind shift: the wind drifts (direction within ±30–45°, speed
  from 40 % to 125 % of the mean). Stage 1 starts fires on grass / shrub 4× more often. Maps are drawn by group (forest
  50 % · forest + villages 30 % · farmland + scrub 20 %), seasons 25 / 50 / 25 % set the dryness, bank_38 is out.
- **Sets (D218).** `configs/val_v2_set.yaml` / `test_v2_set.yaml`: the v1 scenarios on "average days" (one fire, mean wind
  ≤ 20 km/h, no shift, no very-dry day). The v1 sets stay frozen as the hard sets. `scripts/reward_ranking.py` checks that
  the reward orders the baselines as expected (on val-v2).

- **Contract v3 (D221, 2026-11-24).** The Phase 5 reward terms are now the contract: `REWARD_TERMS` in `src/contract.py`
  (value_lost · village_exposure · burning_cells · heli_flight_min · crew_caught · fire_out_bonus · escape) and
  `CONTRACT_VERSION = 3`, also in episode headers. `info["reward_terms"]` has exactly these keys. Nothing else changed.
