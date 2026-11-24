# Audit: fire speed, unit speeds, drops, spot fires, islands, stuck units (2026-11-24)

Read-only audit on `work/2026-11-24` (= main `ee4eccb` + local docs). No code or config changed; each check ran once.
Machine: RTX 4050 laptop (i7-13650HX). The audit scripts were throwaway and stay outside the repo. They:

- played each fire with `nearest` (the policy the viewer demos use);
- recorded every minute;
- wrapped `FireGrid._spotting` on the instance only, to log crown vs surface embers.

**Fires:**
- the first 20 validation scenarios. Note: all 20 are on `bentael_01`, the only validation tile;
- the 4 demo fires: chouf_01 s13, akkar_01 s8, bank_28 s13 and bentael_01 s7, at their fixed start hours.

## A. Fire speed

### A1. Rate of spread vs an independent reference

The reference is **pyretechnics 2024.11.7** (Rothermel 1972 with the Albini / Anderson 13 models). It ran in an
isolated scratch venv on Python 3.12 from a prebuilt wheel, never in the project environment. Inputs:

- Moisture uses our classes: dry = D2L2 (6/7/8 %, live 90 %), moderate = D3L3 (9/10/11 %, live 120 %).
- Fuel load multiplier 1; no noise.
- Wind and slope point the same way.

| Fuel | Moisture | 0 km/h flat | 10 km/h flat | 20 km/h flat | 20 km/h + 20° | ours / ref, same midflame | ours / ref, BehavePlus wind |
|---|---|---|---|---|---|---|---|
| FM1 grass | dry | 1.4 | 7.1 | 25.3 | 32.9 | 0.91–1.00 | 1.00–1.31 |
| FM1 grass | moderate | 1.1 | 5.3 | 18.8 | 24.6 | 0.91–1.00 | 1.00–1.31 |
| FM4 maquis | dry | 1.5 | 16.6 | 41.8 | 47.3 | 0.93–1.00 | 1.00–1.21 |
| FM4 maquis | moderate | 1.1 | 12.5 | 31.6 | 35.8 | 0.93–1.00 | 1.00–1.21 |
| FM6 garrigue | dry | 0.6 | 5.4 | 12.7 | 14.9 | 0.93–1.00 | 1.00–1.19 |
| FM8 village | dry | 0.08 | 0.16 | 0.29 | 0.44 | 0.96–1.00 | 1.00–1.16 |
| FM10 forest | dry | 0.28 | 0.66 | 1.30 | 1.98 | 0.96–1.00 | 1.00–1.17 |

All values are in m/min and are our ROS. The full 60-case table was kept with the scratch outputs.

- **The equations match.** At the same midflame wind, our ROS equals pyretechnics within 0.3 % without slope. With
  wind and slope together it is 2–9 % lower. That gap is expected: we add φw + φs as vectors, while pyretechnics also
  applies its wind limit and combines them through the effective wind.
- 🔴 **Wind convention: our fires are 10–31 % faster than BehavePlus for the same weather.**
  - `ros_field.directional_ros` multiplies the **10 m** wind by the wind adjustment factor.
  - BehavePlus and the Anderson tables apply that factor to the **20 ft (6.1 m)** wind, which is the 10 m wind / 1.15.
    Our own crown proxy already uses that conversion (`crown.wind_10m_to_20ft`).
  - The gap is largest for grass in strong wind: +31 % at 20 km/h.
- **Crown proxy** (3.34 × FM10, Rothermel 1991), in m/min:

  | Moisture | 25 km/h | 30 km/h | 40 km/h | 50 km/h |
  |---|---|---|---|---|
  | very dry | 17.0 | 21.6 | 31.9 | 43.4 |
  | extreme | 18.2 | 23.2 | 34.3 | 46.6 |

  It is only active in forest, at very dry or extreme moisture, with wind ≥ 25 km/h (7 m/s).

### A2. Head-fire speed in episodes

The head is the farthest point of the fire area connected to the ignition, so spot fires count once they join it.
Speed = the fastest 30-minute advance of that head.

| Group | Head speed, max 30 min (m/min) | Above typical Mediterranean? |
|---|---|---|
| 20 val | 0–19 in 16 fires; **32.2** (val_12), **54.6** (val_19), **66.1** (val_03), **70.9** (val_18) | val_03, 18, 19 above 40 |
| demo | chouf 14.1 · bank_28 18.0 · bentael 12.6 · **akkar 46.8** | akkar above 40 |

What the four fires above 40 m/min have in common:
- all four are **forest crown runs**: 316–1,264 crown cells burning at the time, and 1,663–2,322 forest cells ignited
  in the 30 minutes;
- moisture **very dry or extreme**, which the afternoon drying of the daily cycle reaches from a "dry" start;
- wind **28–48 km/h**.

What drives it:
- **Not the ROS noise:** the mean noise factor at the head is 1.00–1.03.
- **Not the fuel load:** the load multiplier is 1.0. The val tile has no load variation.
- **Wind** feeds both the surface rate and the crown proxy. The val set has fires with wind up to 55 km/h; Phase 5
  planned ≤ 20 km/h.
- **Crown spotting does the rest.** The heads (55–71 m/min) are faster than the crown proxy itself at those winds
  (22–34 m/min). The front jumps forward because crown cells throw embers twice as often and up to 600 m away
  (`crown.spot_multiplier` 2, `spotting.crown_max_cells` 20). val_18 had 148 spot fires and akkar 231 (§E).

Context:
- Grass heads never exceeded about 19 m/min, and shrub-dominated heads (bank_28) 18 m/min. Both are inside the
  typical ranges (shrub 5–40, grass up to ~100).
- 55–71 m/min is the top end for Mediterranean pine crown fires; it is a run on extreme days, not a typical one.
- These runs carry about 25 % of their surface part from the wind convention above.

## B. Unit speeds (recorded paths vs config)

| Unit | Config | Measured | Verdict |
|---|---|---|---|
| Helicopter cruise | 2.0 km/min (120 km/h), loaded or empty | p50 = p95 = max = 2,000 m/min | Matches config. But it is one constant speed: no acceleration, and empty = loaded. Phase 5 wanted 185 km/h empty and 150 km/h with a bucket. |
| Helicopter hover | fill 1.5 min, drop 0.5 min | 411 hovering minutes in 18,522 helicopter-minutes | Plausible |
| Truck on major road | 40 km/h = 667 m/min | p50 330 · p95 667 · **1 minute at 1,014 m** | One recording glitch (chouf demo, engine_4, minute 125): the path goes back and forth within 20 m, so its length is 1,014 m while the truck barely moves. |
| Truck on minor road | 25 km/h = 417 | p50 359 · p95 539 · max 658 | Above 417 only in minutes that also cross a major road. The class is read at the end cell. Never above 667. |
| Truck on track | 15 km/h = 250 | p50 250 · p95 480 · max 614 | Same mixed-class effect; OK |
| Engine crew on foot | 3 km/h × Tobler (flat 50 m/min, peak 59.5) | 2,919 min · p50 23 · p95 47 · **max 58** | Within Tobler at every grade. Steep uphill (> 15 %): 15 against 12 predicted, i.e. inside one cell's grade error. |
| Hand crew on foot | same | 6,125 min · p50 23 · p95 47 · **36 minutes at 60–642 m/min** (13 fires) | ⚠ **Bug, probably in the recording.** In those minutes the hand crew is flagged on foot while it moves at truck speed, so the viewer shows people running at up to 38 km/h. |

## C. Helicopter drops

A drop counts as **on** the front when it lands within 1.5 cells (45 m) of a burning cell. It is **ahead** when the cell
is unburned and farther away, and **behind** when the cell had already burned.

| | Drops | On | Ahead | Behind | To nearest burning, p50 / p90 / max | To the head, p50 / p90 | Ahead and burned later |
|---|---|---|---|---|---|---|---|
| 20 val | 621 | 178 (29 %) | 440 (71 %) | 3 | 67 / 162 / 300 m | 247 / 2,095 m | 53 |
| 4 demo | 212 | 82 (39 %) | 127 (60 %) | 3 | 60 / 108 / 390 m | 574 / 1,525 m | 39 |

Per demo fire:
- chouf: 59 drops, p50 to the head 1,022 m;
- akkar: 42 drops, 209 m;
- bank_28: 18 drops, 1,217 m;
- bentael: 93 drops, 577 m.

**Distance from the flames:** the typical drop lands two cells (60 m) ahead of the nearest flames. That is the
script's "wet ahead" rule (D139) when flames are longer than 2.4 m. Hardly any drops are wasted on burned ground (6).

- **Too far ahead:** 75 val drops (12 %) land more than 150 m from any flame, as far as 300 m away. Of the 440 "ahead"
  drops only 53 were later reached by the fire.
- **Not aimed at the head:** the median drop is 250–1,200 m from the head. `nearest` sends helicopters to the
  **nearest flames**, so they work the flank and rear closest to their approach and seldom the head.

That is a policy choice, not a physics error. It is also the main reason drops rarely change the escape outcome on
fast fires.

## D. The two 72 h training runs

**Not on disk.** I searched for `*commander*.zip` and `model.zip` under the repo, the project folder and the user
profile. There are no results in `experiments/`, only the four smoke runs. Nothing to evaluate. Per the run plan, the
runs end on Mon 23 Nov around 21:00 and their zips are copied to the main PC afterwards.

## E. Spot fires

| Wind at the time | Fires (by start wind) | Spot fires | With a crown cell burning | Distance from the front, p50 / max |
|---|---|---|---|---|
| < 10 km/h | 3 | 0 | 0 | none |
| 10–20 km/h | 9 | 0 | 0 | none |
| > 20 km/h | 12 | **678** | 558 (82 %) | 67 m / 560 m |

Spot fires per fire:
- val_18: 148; val_03: 121; val_07: 38; val_15, 16 and 19: 31 each; val_12: 26; val_01: 13;
- akkar demo: **231**;
- the other 13 fires: none.

**Settings that drive them:**
- There is no spotting below 21.6 km/h (`spotting.wind_threshold_mps` 6). Above it the probability is
  `0.004 × (U − 6) / 6` per flaming source cell per minute.
- Grass throws no embers (`source_categories`).
- 82 % of spot fires come while crown cells burn. Crown cells throw twice as often (`crown.spot_multiplier` 2) and up
  to 20 cells (600 m) away instead of 5. The 560 m maximum is one of those long throws.

The counts are plausible for crown-fire days, but they are what turns a 34 m/min crown front into a 71 m/min head
(§A2).

## F. Unburned islands inside the final burned area

The burned area is closed with a 2-cell structuring element, the same rule as `src/eval/realism.island_reasons`. Each
hole is then labelled by its cells.

| Cause | Islands (24 fires) |
|---|---|
| Unburned village (FM8: slow, low spread by design, D6) | 386 |
| Unburned forest (slow fuel; the front went round it or had not arrived) | 270 |
| Non-fuel: rock / bare | 63 |
| Wet by a helicopter | 59 |
| Unburned grass | 47 |
| Wet by an engine | 38 |
| Unburned shrub | 24 |
| Non-fuel: road | 16 |
| Firebreak by a hand crew | 12 |
| Wet by engine + helicopter | 12 |
| Firebreak by an engine | 2 |

Islands per fire:
- 0–16 on small fires;
- 34–68 on val_04, 07, 15, 16 and 19;
- 100–153 on the large ones: val_12 100, val_18 153, chouf 101, akkar 105, bank_28 108.

About three-quarters of the islands (727 of 929) are slow fuel the fire went round: villages and dense forest at moderate moisture. Units
saved 123 islands (wet 109, firebreak 14).

## G. Stuck units

Definition: an engine or hand crew that has an order, is "traveling" or "waiting", and does not move (neither truck
nor crew) for 5 minutes or more.

**Result:** 230 runs and 8,690 unit-minutes (about 1.5 h per fire on average), in 21 of the 24 fires.

| Unit · status · reason | Runs | Minutes | Longest | Fires | Why |
|---|---|---|---|---|---|
| engine · waiting · "waiting" | 127 | 5,000 | 302 | 17 | **Interception wait that never ends** (see below) |
| engine · traveling · refill | 13 | 1,070 | 222 | 8 | **No route to the water point**, never re-planned (see below) |
| engine · traveling · intercept | 26 | 840 | 169 | 11 | Driving to an interception point it does not reach (`trip.reaches False`) |
| hand crew · traveling · to_line (in transport) | 11 | 448 | 159 | 8 | Transport has no reachable park cell |
| hand crew · traveling · retreat (on foot) | 21 | 441 | 107 | 4 | Cut off from the transport. D139 has the crew wait in the black. |
| engine · traveling · retreat (on foot) | 19 | 433 | 83 | 3 | Same, engine crews |
| engine · traveling · refill (on foot) | 6 | 218 | 60 | 5 | Crew waiting to board before the refill drive |
| engine · waiting · intercept | 3 | 202 | 135 | 3 | Interception, as row 1 |

Probed cases:
- **val_bentael_01_11** (1.7 ha forest fire, wind 3 m/s):
  - all 4 engines wait 203–302 minutes;
  - each is parked on a minor road 360 m from the fire, tank full, `intercepting True`, waiting for the fire to reach
    target cell (101, 96);
  - from the parking spot the hose reaches nothing (`_hose_pick` → none);
  - the fire, at 0.7 m/min mean, never arrives within 6 h, and nothing makes the engines give up the wait.
- **Demo bentael_01 s7, engine_1:**
  - tank empty, `refilling True`, status traveling (reason refill) from minute 135 to the end;
  - its road trip to the water point has `reaches False` and no route cells, so the truck never moves;
  - it never picks another water point or re-plans, and still reports `route_reaches True`.

**Classification:**
- blocked or missing route: refill and intercept, 2,110 min;
- interception wait loop: 5,202 min;
- waiting for its crew or cut off on foot: 1,092 min;
- "re-plan loop" in the sense of a unit going back and forth: none found. The problem is the opposite: units never
  re-plan.

## Summary of flags

1. 🔴 Our wind convention makes surface ROS 10–31 % faster than BehavePlus (the 10 m wind goes straight into the wind
   adjustment factor).
2. Four fires run their heads at 47–71 m/min: forest crown runs on very dry or extreme days with wind 28–48 km/h,
   pushed forward by crown spotting. The val set's winds (up to 55 km/h) are far above Phase 5's ≤ 20 km/h.
3. ⚠ Hand-crew minutes recorded as on foot at truck speed (36 minutes, 13 fires).
4. ⚠ Engines get stuck:
   - interception waits that never end (5,200 unit-min);
   - blocked refill or intercept routes that are never re-planned (2,100 unit-min).

   Together that is about 1.5 h of stuck units per fire.
5. Drops land about 60 m ahead of the nearest flames (intended), but rarely on the head. 12 % land more than 150 m from
   any flame.
6. Helicopters fly one constant 120 km/h whether loaded or empty.
7. The 72 h training runs are not on disk.
