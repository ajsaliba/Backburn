# ARENA — technical reference

`src/env/{wildfire_env,scenario,logistics,fleet,threat,observation,reward,debug_view}.py` · owner **A** · contract v2
(PACT) · decisions D10, D69, D88, D100, D102, D104, D161 (one fire per map, supersedes D121), D122, D126, D137, D152, D155, D170 (obs mode), D171 (true north), D183 (smoulder allowance)
· D162 (one responsibility per component) · checked against `feat/viewer-v1-v6b` on 2026-11-17. Deep dive: [`docs/how-env-works.md`](../../../how-env-works.md).

## Responsibilities
**Does:** Gymnasium API (`reset`, `step`, `action_masks`); scenario sampling (training split only, one fire per map,
D161) and frozen-spec replay (incl. the frozen two-fire entries); world setup (fire grid, routers, roads, places, units); the decision loop; threat map; observation; reward;
info; termination (fire out / escape) and truncation (6 h); calling CHRONICLE's recording hooks when asked.
**Does not:** learn or run worker processes (COMMANDER), evaluate (VERDICT), draw (PANORAMA), format or
save recordings (CHRONICLE, D162), find or load tiles (ATLAS `src/mapprep/catalog.py`, D162), open config files (ALMANAC).

## Code map
| File | Role |
|---|---|
| `wildfire_env.py` | `WildfireEnv(gym.Env)`: `__init__`, `reset`, `_setup_world`, `step`, `_physics_minute`, `_observation`, `action_masks`, `_info`, recording hooks |
| `scenario.py` | `sample_scenario` (window, ignition, wind, moisture, start hour, alarm, bases over tiles ATLAS gives it), `scenario_from_spec` (tile via ATLAS `load_tile`), `WindWalk`, road-path check (D155) |
| `logistics.py` | `place_logistics(window, scenario, cfg, wind_from_deg, rng) -> Logistics` (D166): staging, station, helibase, dip sites, water points, road graph and routers; `on_road` |
| `fleet.py` | episode fleet over the 13 fixed slots (override → set → sampler → config) |
| `threat.py` | multi-source Dijkstra arrival time, horizon 360 min, on 2 × 2 blocks (D88) |
| `observation.py` | `Pooler` (2 × 2 max/mean), `static_channels`, `build_grid`, `build_vec` |
| `reward.py` | `decision_reward` (value units / V_norm) |
| `debug_view.py` | matplotlib top-down view (`render()`, debug GIF) |

## Interfaces
| Interface | Contract |
|---|---|
| `WildfireEnv(config_overrides, map_source, split, record, policy_name, render_mode, seed, fleet)` | `split="train"` can never open a val/test tile |
| `reset(seed, options={"spec"|"scenario"|"tile_id"|"start_hour"|"true_north"})` | → `obs, info`; `true_north` (D171): no rotation or mirror of the window, set on a config copy for ATLAS (demo and live episodes) |
| `step(action: int[26])` | → `obs, reward, terminated, truncated, info` |
| `observation_space` | `Dict(grid=Box(0,1,(14,W/2,W/2),f32), vec=Box(-5,5,(208,),f32))` |
| `action_space` · `action_masks()` | `MultiDiscrete(ACTION_NVEC)` · `bool[875]` |
| `info` keys | `burned_ha, value_lost, water_used_L, flight_min, crew_min, fire_out, escaped, units, crews_caught, fleet, crown_cells, sim_version, t_min, reward_terms, decision, fireline_intensity_max_kW_m, flame_length_max_m` (+ cutoff values at the end) |
| `flight_min()` | helicopter airborne minutes (reward, info; CHRONICLE reads it for frame metrics) |
| recording hooks | calls CHRONICLE's `start_recording`, `record_minute`, `recorder.decide`, `episode_ending` when `record=True`; saving is `save_recording(env, …)` in CHRONICLE |

## Diagrams
```mermaid
sequenceDiagram
  participant P as policy (DOCTRINE, or COMMANDER once it exists)
  participant E as WildfireEnv.step
  participant U as VANGUARD units
  participant W as WAYFINDER
  participant F as EMBER FireGrid
  participant R as CHRONICLE (if record)
  P->>E: action int[26] (sector, mode) × 13
  E->>E: masks → masked modes fall back to default; set_order
  loop 5 physics minutes
    E->>E: weather: moisture class, wind walk → ROS rebuild if changed
    E->>U: tick(ctx, 1 min) for each present unit
    U->>W: route questions (memo first, D158)
    U->>F: apply_water / make_firebreak
    E->>F: step(1 min)
    E->>E: losses, crews caught, escape check
    E->>R: frame (sparse cell diffs, units, events)
  end
  E->>E: threat map (Dijkstra on 60 m blocks) + forecast
  E->>E: reward, info, observation
  E-->>P: obs, reward, terminated, truncated, info
```
One decision. Everything inside the loop runs once per simulated minute.

```mermaid
stateDiagram-v2
  [*] --> Sampled: reset(seed) / reset(spec)
  Sampled --> Running: _setup_world (fire, routers, roads, units)
  Running --> Running: step (5 min)
  Running --> FireOut: no burning cell → terminated (+B_out)
  Running --> Escaped: border held by fire → terminated (−max(projected path value, 2 × lost, 3 × burn-on), D216/D225)
  Running --> TimeLimit: t ≥ 360 min → truncated (critic bootstraps)
  FireOut --> [*]
  Escaped --> [*]
  TimeLimit --> [*]
```
Episode life. Truncation is never termination, so PPO keeps valuing the losses after the 6 h cut.

```mermaid
pie title Time of 200 decisions incl. resets (2026-11-11, W 192, nearest, after D158, cProfile, 17.4 s)
  "Engine + hand-crew scripts" : 57.6
  "Fire step + ROS rebuild" : 16.8
  "Resets (7)" : 14.4
  "Threat map" : 4.7
  "Observation, info, reward" : 4.0
  "Helicopters, drones, bookkeeping" : 2.5
```
Ground-unit scripts dominate; the fire physics is a sixth; resets cost as much as the fire in this sample (one every ~29 decisions).

## Data and state
Per process: nothing of its own (tiles and road caches are ATLAS's caches, D137/D159). Per episode: scenario, window, `FireGrid`, routers + memos,
`RoadGraph`, units, static observation channels (pooled once), belief (partial view). Per decision: threat map,
forecast, decision log. Per minute: `WorldContext` caches.

## Performance
| Measure | Value | When / where |
|---|---|---|
| Budget at W 192 (D89) | full env ≥ 30 decisions/s per process | PROJECT.md §15 |
| Mixed train episodes, nearest | 74.2 ms/decision ≈ 13.5 /s (was 81.8) | 2026-11-11, i7-13650HX, 586 decisions |
| Mixed train episodes, line_ahead | 54.3 ms ≈ 18.4 /s (was 58.0) | same, 584 decisions |
| Reset | 0.36 s mean (6 resets) | same, cProfile sample |
| Observation build | 4.2 ms; info 1.1 ms; masks 0.1 ms | 2026-11-11, 120 decisions |
Below budget on this machine: episodes now have far more unit work (engines, hand crews, safety doctrine) than when the
budget was set. `scripts/benchmark.py --window 192` gives the comparable validation-set number.

## Configuration
`configs/scenario.yaml` (window, wind + walk, moisture, hours, alarm, variation, threat pool, real geography, fleet
sampler, `obs_mode`), `configs/reward.yaml`, plus everything EMBER/VANGUARD/WAYFINDER read.

Added 2026-11-15:
- `scenario.obs_mode` (D170) replaces `partial_observability`: `full` (true fire state, default, every result so far) or
  `drone` (fire known only under drones and within 3 cells of a crew; channel 13 = seen mask). Any other value is
  refused (`_drone_view`). The observation shape is the same in both modes.
- `fire.wet.smoulder_allowance_min` (D183, by fuel: grass 10 · shrub 30 · forest 60 · village 60 min) is turned into a
  per-cell array at reset and passed to EMBER as `FireGrid(..., smoulder_min=)`.
- Arrival / threat map: a WET cell now counts the fade-corrected delay (`_wet_delay_min`: fully wet part + f²/2F lost
  during the fade, D135), not the whole wet time. Before, a 51 min hose wetting promised 51 min while the fire could
  enter after 21.
- `_front_peak()` gives the front's peak fireline intensity and Byram flame length once per minute for `info` and the
  recording (D139, D172).

## Tests
`tests/test_env.py` (Gymnasium checker, same seed = same episode, test tiles refused, recorder rebuilds final state),
`test_fleet.py`, `test_scenario_sets.py`, `test_agents.py`; `/sanity-check` and `/env-dev` skills.

## Change recipe
Never name a unit class or test a unit's type here: ask the unit (`allowed_modes`, `check_caught`, `revealed`, …) and
create units with `build_unit` (D163, [`EXTENDING.md`](../../EXTENDING.md) §3). Placement of bases, water and roads →
`logistics.py`, keeping the order of the random draws. Shapes, channels, info keys, episode keys → `/contract-change`. Reward weights → `configs/reward.yaml` + §16. Any random
draw → `self.np_random` or its own seeded generator (D69). Keep `test_same_seed_gives_identical_episode` green.

## Known limits and next steps
Step cost is dominated by VANGUARD's per-minute safety analysis; resets (0.36 s ≈ 4–6 steps) stall every worker of a
lockstep vector env (see COMMANDER §Performance).
