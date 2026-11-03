# Phase 4a design: realistic units (for team review, no code yet)

**Date:** 2026-10-29 · **Owner:** Charbel (simulation) · **Viewer:** Antonios (reads §4) · **Freeze:** Nov 6 (hard)
**Status:** D100, **accepted by the team 2026-10-29** (🔴 numbers stay flagged for the sensitivity list; bucket 1,100 L = ablation). Builds on `PHASE4_GUIDE.md`, team decisions D98 (web viewer, draws only Python's paths) and
D99 (fleet max 3 · 4 · 3 · 3). Physics (`src/fire/`) is not touched.

> **Team update 2026-10-30 (D103–D106), overrides the rows below where they differ:**
> - **Fleet fixed** at 3 helicopters · 4 engines · 3 drones (D103). Each engine carries its crew: the truck stays on
>   roads, the crew walks out on foot (Tobler × walk factor, passable cells only) to cut line. The 13-slot contract stays;
>   the hand-crew slots are always absent. No fleet sampler in training.
> - **Interception is a MUST** for helicopters and engines (D106); removed from the cut list in §5.
> - **Drones** are visible scouts that follow the fire front in their sector (prefer the head), with battery swaps; no
>   interception; the observation does not change (D106).
> - **Escape** = `terminated` + a penalty scaled to the typical loss of an escaped fire, with a sturdier rule (several
>   burning border cells for ≥ 10 min); the 6 h limit stays `truncated` (D104, numbers in Phase 5).
> - 4e–4h at the minimum; freeze target Nov 1–2 (max Nov 6). Every new number goes in `configs/units.yaml`.

## 1. Decisions: what we will build

| Item | What we build |
|---|---|
| OSM roads in the sim + frame fix | `src/mapprep/roads.py` cache gains `crs` + `origin_e/n`; loading checks them against the tile's `transform` and translates (same UTM zone) or refetches, with a test. Roads are rasterised once per tile into a 30 m road graph (class per cell: main / street / track; footpaths walk-only). |
| Helicopter bases | Off-map base at the real bearing and distance from the window centre to the nearest base with helicopters (§2), replacing the random 8–25 km. |
| Dip sites | Map cells of permanent water ≥ 2 ha and ≥ 100 m across (🔴), plus the real off-map list (§2: sea, Qaraoun, Chabrouh) at their true bearing and distance. No more random dip point. |
| Water points (engines) | Python computes the roadside point of each village water point (the D95 rule: nearest drivable road within 30 m), so the viewer only draws it. |
| Unit types 3 · 4 · 3 · 3 | Contract v2 gains types `heli`, `engine`, `handcrew`, `drone`; 13 slots `[heli×3, engine×4, handcrew×3, drone×3]`. Modes: heli DROP/REFILL/HOLD; engine ATTACK/LINE(hose lay)/REFILL/RETREAT; hand crew LINE/RETREAT/HOLD; drone SCAN/HOLD/RETURN. Absent slots masked to one no-op action. Training samples the fleet per episode (`scenario.fleet_sampler`); a scenario field `fleet` + `--fleet 3,4,3,3` on every episode script picks it by hand. |
| Learning cost | Action head grows from 6 to 13 slots (~400 → ~880 logits). Mitigation: absent slots fully masked, curriculum starting from small fleets, and the factored per-slot head we already use; measured in the PPO smoke row. |
| Movement per type | Helicopter: cruise + fixed take-off/climb and dip times, refuel at its base. Engine: Dijkstra on the road graph only, parks at the nearest reachable road cell, hoses up to `hose_reach_cells`, re-routes when fire blocks a road cell. Hand crew: drives to the nearest road cell as a passenger of its own transport, then walks (Tobler × land-cover walk factor) over passable cells only. |
| Statuses | `IDLE, WAITING, TRAVELING, WORKING, REFILLING, REFUELING, RETREATING, GROUNDED (night), CAUGHT`; WAITING = an order it cannot do yet (blocked road, safety zone, night). |
| Orders persist + intercept | Same order = continue the current job; new order = re-plan. Engines, hand crews and helicopters pick their target inside the ordered sector from the threat/arrival map: the cell the fire reaches after ETA + setup time; re-target every minute; re-plan on: path blocked, tank empty, target burned, safety rule. |
| Drones | **Decided 2026-10-30 (D106): visible scouts that follow the fire front in their sector (prefer the head), battery swaps, observation unchanged.** Original text: **Recommended: visible scouts, scripted, until 4b.** They fly the ordered sector and show in the viewer, but they add nothing to the observation (full observability stays). The honest effect for the agent is zero. The other option, a light sensor model now (only cells seen by a drone are observed), is real partial observability: more work, it changes the learning problem, and it belongs to 4b. |

## 2. Real helicopter bases and dip sites (Lebanon)

| Kind | Name | Lat, Lon (°) | Source |
|---|---|---|---|
| Helibase | Beirut Air Base (Rafic Hariri airport, 12 Sqn UH-1H-II) | 33.8211, 35.4883 | [Wikipedia: Beirut Air Base](https://en.wikipedia.org/wiki/Beirut_Air_Base) |
| Helibase | Rayak Air Base (Bekaa) | 33.8522, 35.9903 | [Wikipedia: Rayak Air Base](https://en.wikipedia.org/wiki/Rayak_Air_Base) |
| Helibase | Wujah Al Hajar / Hamat Air Base | 34.2833, 35.7000 | [Wikipedia: Wujah Al Hajar Air Base](https://en.wikipedia.org/wiki/Wujah_Al_Hajar_Air_Base) |
| Helibase | René Mouawad / Kleyate Air Base (Akkar) | 34.5894, 36.0114 | [Wikipedia: Rene Mouawad Air Base](https://en.wikipedia.org/wiki/Rene_Mouawad_Air_Base) |
| Dip | Mediterranean coast (nearest coastline point to the fire) | computed per tile | [GlobalSecurity: Lebanese Air Force](https://www.globalsecurity.org/military/world/lebanon/airforce.htm) (buckets filled from the sea and inland water) |
| Dip | Lake Qaraoun (1,190 ha) | 33.5725, 35.6975 | [Wikipedia: Lake Qaraoun](https://en.wikipedia.org/wiki/Lake_Qaraoun) |
| Dip | Chabrouh reservoir (9 Mm³) | 34.0303, 35.8353 | [Wikipedia: Chabrouh Dam](https://en.wikipedia.org/wiki/Chabrouh_Dam) |

Squadron assignments differ between sources ([scramble.nl](https://www.scramble.nl/planning/orbats/lebanon/lebanese-air-force)),
so all four bases count as helicopter bases (🟡). Qaraoun was very low in the 2025 drought; it stays a dip site (🔴).
Bucket size disagrees too: 700 L in 2019 reports vs ~1,100 L (GlobalSecurity); we keep 700 L.

## 3. The five questionable unit numbers

| Number | Now | Proposed | Source |
|---|---|---|---|
| Helicopter turnout | 5–10 min | **15–30 min** | 🔴 Military crews are not on standby at the aircraft; no Lebanese figure found |
| Engine tank | 1,500 L | **3,000 L** | 🟡 Between the 1,000 L light units Lebanese NGOs fundraise for and the 7,500 L engines in the [FAO 2000 country report](https://www.fao.org/4/AD653E/ad653e66.htm) |
| Trucks in forest | 0.35 × 15 km/h off-road | **Engines on roads only:** main 40 · street 25 · track 15 km/h × Tobler; park ≤ 1 cell from the road; off-road 0 | 🔴 (same road speeds as the viewer's D93) |
| Engine refill | 10 min flat | **3 min hook-up + tank / 500 L/min** (= 9 min for 3,000 L) | 🔴 Weak village supply assumed |
| Helibase distance | random 8–25 km, random bearing | **Real bearing and distance to the nearest base in §2** | 🟡 §2 coordinates |

## 4. Episode format v2 (the single interface Python → web viewer)

Gzipped JSON, one frame per sim-minute; the map file (static layers) stays as in v1, plus `roads` written by Python in the
window frame. Positions are metres from the window's top-left corner (x east, y south); units may be outside the window
(off-map bases and dips). Cell index = `row * window_cells + col`.

```jsonc
{
  "format_version": 2, "contract_version": 2,
  "header": {
    "run_id": "bentael_01_nearest_s7", "policy": "nearest", "seed": 7,
    "sim_version": "2.0.0", "config_hash": "63acfd439b69", "git_commit": "abc1234",
    "map": { "map_id": "bentael_01_r116c159k2", "tile_id": "bentael_01", "split": "val",
             "window_cells": 192, "cell_m": 30.0, "tile_cells": 384, "window_origin_rc": [116, 159],
             "crs": "EPSG:32636", "origin_utm_m": [747080.6, 3782119.0], "k_rot90": 0, "flip": false },
    "start_hour": 13.5, "frame_min": 1, "decision_every_min": 5, "max_min": 360,
    "weather": { "wind_mps": 5.0, "wind_from_deg": 40.3, "moisture": "very_dry" },
    "fleet": [ { "id": "heli_1", "type": "heli", "slot": 0 }, { "id": "engine_1", "type": "engine", "slot": 3 } ],
    "places": {
      "helibases": [ { "name": "Beirut Air Base", "x": -21500.0, "y": 8400.0 } ],
      "dip_sites": [ { "name": "Mediterranean", "kind": "sea", "x": -3100.0, "y": 2900.0 } ],
      "water_points": [ { "x": 1250.0, "y": 3010.0, "roadside": true } ],
      "stations": [ { "x": 2955.0, "y": 2955.0 } ], "staging": { "x": 4120.0, "y": 2030.0 }
    },
    "statuses": ["idle","waiting","traveling","working","refilling","refueling","retreating","grounded","caught"]
  },
  "frames": [ {
    "t": 37,
    "fire": [[36961, "BURNING"], [36962, "WET"]],          // only cells that changed since the previous frame
    "units": [ {
      "id": "engine_1", "type": "engine", "x": 2310.4, "y": 2875.0,
      "status": "traveling", "order": [27, "ATTACK"], "target": [2400.0, 2790.0],
      "path": [[2190.0, 2905.0], [2250.0, 2890.0], [2310.4, 2875.0]], // what it drove this minute, along the road; ends at x, y
      "water_L": 3000.0, "fuel": null,                       // heli: fuel minutes; drone: battery minutes; ground: null
      "reason": "intercept",                                  // short code of what the script is doing now
      "crew": { "x": 2390.0, "y": 2800.0, "on_foot": true,    // engines only (D103): the truck's crew; null while aboard
                "path": [[2380.0, 2810.0], [2390.0, 2800.0]] }  // what the crew walked this minute; ends at crew x, y
    } ],
    "events": [ { "type": "drop", "unit": "heli_1", "x": 2400.0, "y": 2790.0, "litres": 700, "cells": [36961] } ],
    // event types: drop, spray, line_cut {cells}, spot_ignition {cell}, crew_caught {unit}, escape {cells}
    "decision": { "k": 7, "units": [
      { "id": "engine_1", "order": [27, "ATTACK"], "new_order": false, "masked": false,
        "reason": "intercept", "target": [2400.0, 2790.0], "eta_min": 4.5 } ] },  // only on decision minutes, every unit
    "wind": { "speed": 5.2, "dir": 41.0 },
    "metrics": { "burned_ha": 12.3, "value_lost": 210.0, "water_used_L": 4200, "flight_min": 52, "hour": 14.12 }
  } ],
  "ending": { "t": 92, "reason": "escaped",                  // fire_out | escaped | time_limit
              "escape_cells": [191, 383], "burned_ha": 410.2, "value_lost": 5800.0, "crews_caught": 0 }
}
```

`crew` (added 2026-10-30, D103): engines only; `null` (or `on_foot: false`) while the crew rides in the truck, so the
viewer draws the crew at the truck. A line cut on foot shows as `line_cut` events. Drones follow the fire front: the
viewer just draws their `path` like any other unit. Escape (D104): the `ending` with `reason: "escaped"` comes after the
sturdier rule (several border cells burning ≥ 10 min, numbers in Phase 5); `escape_cells` lists the border cells.

**Implemented 2026-11-03 (D122, Phase 4g; several fires D121).** Python writes this format (`src/env/recorder.py`,
`WildfireEnv._episode_header` / `_unit_entry` / `_ending`), `scripts/check_episode.py` checks it. Differences from the
sketch above: the header also keeps the v1 keys `map_id` and `config`, and adds `fires` (each fire's id, cell, x, y,
start minute); every frame has `fires` (each fire's `id, started, burning_cells, burned_ha, out`) and `ending` has them
too; `decision` also carries `t`; `statuses` lists the 8 contract names (no `retreating`: retreat is a reason, not a
status); event names stay the v1 names the viewer already reads (`firebreak`, `spot`, `caught`, `escape` with x, y);
aircraft paths are [x, y] (the viewer gives aircraft their height); `run_id` is set when the file is saved; `crew` is
also written for the walk back in the minute the crew boards (`on_foot: false`); `escape_cells` = every burning border
cell at the end (the sturdier escape rule is Phase 5).

Rules for the viewer: draw each unit along `path` (straight segments at constant speed inside the minute; aircraft get
viewer altitude only); never route a unit itself (D98). `decision` has an entry for every slot at every decision minute
(`info["decision"]` carries the same). `scripts/check_episode.py` gains a v2 schema check.

## 5. Build order and the main test per step

| Step | Build | Main test |
|---|---|---|
| 4b | Geography: road-cache frame check + road graph, real bases, dip rule + off-map list, roadside water points; per-tile table (dip km, base km, % of window reachable by road in 30 min) | A cache in a wrong frame is detected and fixed; per-tile table written |
| 4c | Unit types, 13 slots, masks, fleet sampler + `--fleet` (contract v2 amendment via `/contract-change`) | nvec and masks correct for every fleet size, incl. hand-picked; absent slots never act |
| 4d | Movement: helicopter cycle, engines on roads, hand crews walking | 0 engine minutes off the road graph (except parking); 0 impassable cells crossed; no speed above its cap |
| 4e | Statuses, orders persist, intercept, re-plan triggers | Full helicopter cycle shows REFUELING at base; caught crew shows CAUGHT; a repeated LINE keeps growing |
| 4f | Drones as visible scouts | Observation identical with and without drones (except their position channel) |
| 4g | Decision log + episode format v2 recorder | v2 schema check; an entry per unit per decision; each `path` ends at the unit's position |
| 4h | Realism table of every unit number, acceptance, baselines on val, 3 path images, docs | Physics rows unchanged; speed ≥ 30 / 75 dec/s; crews caught ≤ 1 per 200 crew-episodes |

**If late, cut in this order** (updated 2026-10-30, D106: interception is a must, no longer on this list): drones stay
off (4f) → WAITING folded into IDLE → engines hose lay simplified to spray-only. The road graph, unit types, statuses and format v2 are not cut: the
viewer depends on them.
