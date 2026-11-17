# Simulator audit: water, put-out cells, houses, drop timing (2026-11-15)

Read-only audit. No file in `src/` or `configs/` was changed. Asked by Charbel before the viewer fixes (Part B).

## How it was measured

- **Episodes (25, all nearest-flames):**
  - the 5 episodes behind the viewer screenshots: Chouf s13, Akkar s8, Bank 28 s13, Bentael s7 (the 4 demo fires) and
    Bank 42 s29 (Qaraoun);
  - 20 frozen **validation** scenarios from `configs/val_set.yaml`, the first 10 Bentael, 5 Akkar and 5 Chouf entries in
    file order. The val set has only these three tiles; the first 20 entries are all Bentael, so they were mixed.
- **No test tile was used.**
- **Method:** each episode was replayed in the simulator exactly as `scripts/make_sample_episode.py` (demo) and
  `src/eval/run_set.py` (val) play it. Logging was wrapped around `FireGrid.apply_water`, `FireGrid.step`,
  `Helicopter._advance` and `Helicopter._drop` from outside, without editing them. The script is
  `water_2026-11-15/audit_water.py`.
- **Check that the replay is faithful:** the 5 demo replays give the recorded burned area and water use exactly (Chouf
  330.12 ha, 65,700 L; Akkar 804.33 ha, 38,100 L; Bank 28 303.30 ha, 28,200 L; Bentael 33.75 ha, 84,500 L; Qaraoun
  69.84 ha, 210,500 L).
- **Setup:** sim_version 1, commit `31ed3eb`, Numba on. Run 2026-11-15 on the i7-13650HX laptop with 8 processes, about
  2 minutes.
- **Raw tables:** in `water_2026-11-15/`:
  - `a1_wet_then_burning.csv`: one row per cell that was wetted and later burned (715 rows);
  - `a4_water_records.csv`: every cell that received water (2,518 rows);
  - `a5_drops.csv`: every helicopter drop (970 rows).

## Verdicts

| Item | Verdict | In one line |
|---|---|---|
| A1 wet cells | **AS DESIGNED** | 0 ignitions while fully wet (out of 715 wetted cells that burned later). Every ignition of a wetted cell came in the fade window (65–89 min after the last wetting) or after it dried (≥ 90 min). |
| A2 put-out cells | **AS DESIGNED** | 0 of 163 put-out cells burned again or changed state. |
| A3 houses | **AS DESIGNED** (sim) + **VIEWER** (put-out house cells) | Built-up (FM8) cells do burn, slowly: 0–57 per episode. The viewer keeps the roof on a put-out house cell (2 cells in 25 episodes, 0 in the demo fires). |
| A4 water use | **AS DESIGNED** | Engines never sprayed a burned cell. 12 of 970 helicopter drops (1.2 %, 8,400 L delivered) landed on cells that had already burned, because of the 12 m aiming error next to the black. |
| A5 drop timing | **SIMULATOR BUG** (minor: 1 drop in 970) + **VIEWER** | The 30 s hover happens in the simulator, but the episode file does not show it. In one case a drop fell 152 m from the helicopter because the target was changed on arrival without flying to it. |

## A1: wet cells

**The rules in the code are the ones you named** (`configs/fire.yaml` `wet`, `src/fire/spread.py`):

- **Duration:** a wetted cell stays WET for 90 min (`duration_min`).
- **Fully wet:** for the first 60 min the spread into it is multiplied by `wet_fade` = 0, so no front advances into it
  (`spread.py:421-424`, `_update_fade` at `spread.py:569-581`).
- **Fading:** over the last 30 min (`fade_fraction` 0.333 × 90 = 29.97 min) the rate rises linearly from 0 to the
  full rate.
- **Embers:** they cannot light a WET cell at all, because `ignite` lights only UNBURNED cells (`spread.py:267`).
- **Dried:** at 90 min the cell is UNBURNED again (`_update_wet`, `spread.py:583-591`).
- **Numba path:** it uses the same multiplier (`src/accel.py:64`).

**Measured over the 25 episodes:** 1,712 cells were wetted; 715 of them burned later and 997 never did.

| Wet phase when the cell ignited | Cells | Minutes from the last wetting to ignition (min / median / max) | How it ignited |
|---|---|---|---|
| **fully wet (0–60 min)** | **0** | – | – |
| fading (60–90 min) | 346 | 65 / 76 / 89 | 309 neighbour spread, 37 spread next to a crown-fire cell, **0 embers** |
| expired (dried, ≥ 90 min) | 369 | 90 / 114 / 331 | 359 neighbour spread, 10 next to a crown-fire cell, 0 embers |

- **Ignitions while fully wet: 0.**
- **Who wetted the cells that burned later:**
  - engines only: 417;
  - helicopters only: 270;
  - both: 28.
- "Spread next to a crown-fire cell" means a burning crown-fire cell was within 2 cells. Crown fire changes only the
  speed of the front, not the wet rule.

**How much water makes a cell WET, and how many cells one drop or spray wets:**

- **Minimum litres: none.** Any amount of water on an UNBURNED cell makes it WET for the full 90 min
  (`apply_water`, `spread.py:304-308`; D135, "any amount pre-wets fuel").
- **One helicopter drop wets exactly one cell (900 m²) in every recorded drop:**
  - the number of cells is `round(700 L / 1.0 L/m² / 900 m²)` = 1 (`helicopter.py:181`);
  - the 5-cell drop pattern on `helicopter.py:185` only starts at a bucket of 1,350 L or more;
  - the cell receives 700 × 0.5 = **350 effective litres**, about 0.39 L/m².
- **One engine spray minute wets or cools exactly one cell** with 200 L (`water_per_cell_L`, efficiency 1.0,
  `engine.py:1187-1191`).
- **In the data:** 970 of 970 drops and 1,548 of 1,548 spray minutes touched one cell each.
- **Engine sprays on burning cells:** 485 of those minutes landed on a BURNING cell. The water there adds up until
  700 L, the put-out threshold, so a hose needs 4 minutes per cell.

**A realism note, not a bug:** "any amount wets for 90 min" means 350 L spread over 900 m² protects the cell as well as
a full coating would. If the team wants a threshold (for example about 1 L/m² for a full 60 min, less for a shorter
wet time), that is a new 🔴 number in `configs/fire.yaml` and a §16 row. I changed nothing.

## A2: put-out cells

- **A put-out cell is BURNED for good:** `apply_water` sets it to BURNED and `extinguished` (`spread.py:296-303`).
- **Nothing can light it again:**
  - spread only targets UNBURNED or drying WET cells (`spread.py:424`);
  - embers only light UNBURNED cells (`spread.py:267`).
- **Check:** after every physics minute of every episode, every cell in `extinguished` was tested for any state other
  than BURNED.
- **Result:** 163 cells were put out over the 25 episodes; **0 burned again or changed state.**

## A3: houses (FM8 built-up cells)

**In the simulator:**

- **They burn:** ESA class 50 (built-up) is fuel FM8, village value 100 (`configs/tiles.yaml:17`).
- **But slowly:** FM8 spreads at about 1.6 ch/h at Anderson's reference.
- **The viewer draws houses on exactly these cells:** land cover 50. In all 25 episodes every built-up cell is village
  fuel, with 0 mismatches.

| Episode | Minutes | Burned ha | Village cells that burned or were burning at the end | Their value | Village cells put out |
|---|---|---|---|---|---|
| Chouf s13 (screenshots) | 360 | 330.1 | 0 | 0 | 0 |
| Akkar s8 | 160 | 804.3 | 12 | 1,200 | 0 |
| Bank 28 s13 | 223 | 303.3 | 0 | 0 | 0 |
| Bentael s7 | 360 | 33.8 | 0 | 0 | 0 |
| Bank 42 s29 (Qaraoun) | 360 | 69.8 | 0 | 0 | 0 |
| 20 val scenarios | – | – | 0–57 (12 of 20 have some) | 200–5,700 | 2 (val_bentael_01_06) |

The full table per episode is in the appendix.

**Do houses drawn as intact sit on cells that are BURNED in the data?**

- **Burned-out cells:** no. The viewer removes the roof and blackens the house, and the scene check reads this back
  from the GPU: 0 roofs on burned cells (`docs/audit/viewer/v2c/scene-check.md`).
- **Put-out cells:** yes. These are BURNED in the data, but `styleFor` in `web/src/components/Vegetation.tsx:717-720`
  keeps their roof and walls, only scorched. That is a viewer choice from D176 ("put-out = dark wet ground"), and it
  does not match "BURNED for good, fuel used up".
- **How often:** 2 house cells in 25 episodes; none in the 5 screenshot episodes.
- **Verdict:** **VIEWER**, to fix in Part B (a house on a put-out cell also goes black and roofless).
- **Burning cells:** a house on a BURNING cell keeps its roof, scorched, and is drawn with embers. That is correct while
  the cell burns.

**A point for the team, not a bug:** the reward does not count the value of a put-out cell.

- **How it happens:**
  - `value_lost` adds the value of `newly_burned` cells after `fire.step` (`wildfire_env.py:417`);
  - a cell put out by water becomes BURNED before that step (`wildfire_env.py:398-410`), so it is never "newly burned";
  - `burned_ha` does count it (`wildfire_env.py:592`).
- **What it means:** a house put out loses no value; one that burns out loses 100. That is defensible ("the house was
  saved").
- **Size:** in these 25 episodes it is 450 value units over 163 cells, 214 of them in val_bentael_01_06. The 5 demo
  fires have no put-out house cells.
- **Decision:** whether D135 meant this is the team's call.

## A4: water use

The state of every cell that received water, before the water reached it, with its distance to the nearest BURNING
cell:

| Unit | Target state | Records | Effective litres | Distance to fire, median / max |
|---|---|---|---|---|
| engine | BURNING, at the edge (an unburned or wet neighbour) | 476 | 95,200 | 0 m |
| engine | BURNING, interior | 9 | 1,800 | 0 m |
| engine | UNBURNED (pre-wet ahead) | 1,063 | 212,600 | 120 / 1,802 m (p90 242 m, p99 417 m; 8 above 500 m) |
| helicopter | UNBURNED (pre-wet ahead) | 736 | 257,600 | 67 / 875 m |
| helicopter | WET already (re-wet) | 176 | 61,600 | 67 / 270 m |
| helicopter | BURNING, at the edge | 30 | 10,500 | 0 m |
| helicopter | **BURNED (burned out)** | **9** | 3,150 | 42 / 90 m |
| helicopter | **BURNED (put out)** | **3** | 1,050 | 30 / 67 m |
| helicopter | NONFUEL | 11 | 3,850 | 67 / 182 m |
| helicopter | FIREBREAK | 5 | 1,750 | 124 / 134 m |

**Water wasted on already-burned cells:**

- **Engines:** 0 sprays.
- **Helicopters:** 12 drops of 970 (1.2 %), 8,400 L delivered (4,200 L effective), in 6 of 25 episodes. The Chouf
  screenshot episode has 2 of its 61 drops (1,400 L).
- **Cause:** the script aims one cell ahead of the front. The landing point carries a random error σ = 12 m
  (`aim_error_sigma_m`); in these drops it averaged 14.5 m (95th percentile 29 m, maximum 43 m). So a drop aimed at
  an unburned cell next to the black sometimes lands in the black.
- **Verdict:** **AS DESIGNED** (a 🔴 realism number).

**Other non-useful water:**

- **On non-fuel or a firebreak:** 16 drops (1.6 %).
- **On a cell already wet:** 176 drops (18 %). This only extends the wet time back to 90 min.
- **Far pre-wets:** 8 engine pre-wets more than 500 m from the fire. A wet cell holds for 90 min, so these help only if
  the front covers that distance in time. This is the interception target rule (D120), not a bug; I did not check
  each case.

## A5: helicopter drop timing

**What the simulator does** (`helicopter.py:225-300`):

- the helicopter flies to the target cell's centre;
- it hovers there for `drop_min` = 0.5 min, the "dropping" phase;
- the water is applied at the **end** of the hover (`_drop`, `helicopter.py:237-240`);
- in the same minute it flies on, usually towards the dip site, with the time left.

**Measured on 970 drops:**

- **Duration:** every drop starts and ends inside one physics minute. The hover starts at median 0.02 min into the
  minute and ends 0.5 min later. No drop spans two minutes.
- **The frame of the drop minute:**
  - it holds the `drop` event: 970 of 970;
  - its end position is median **597 m** (p90 1,699 m) from the drop point;
  - its status at the end of the minute is "traveling" (749) or "refilling" (221), never "working".
- **The next frame:** the helicopter is median 2,433 m away.

**VIEWER:** the episode file cannot show the hover.

- **Why:** a unit's `path` is a polyline without times, and `mark()` skips a point when the unit did not move
  (`src/units/base.py:295-299`). So the 30 s stop is a single vertex in the path, with no time attached.
- **Where the drop point is:** the helicopter stands at the target cell's centre. The landing point is that centre plus
  the aiming error (median 14.5 m, maximum 43 m), except in the one bug case below.
- **What the viewer does today:** a viewer that moves the helicopter evenly along the path flies it through the drop
  point without stopping.
- **Proposed fix in the viewer, no format change:** hold the helicopter at the path vertex nearest the drop for 0.5 min,
  mirroring `units.yaml drop_min` as `fireTiming.ts` mirrors `fire.yaml`, and draw the water only in that half-minute.
- **Alternative:** add times to the path or the drop event. That is an episode-format change (`/contract-change`), so
  the team would decide.

**SIMULATOR BUG (minor):** the target is changed on arrival without flying to it.

- **The code:** `src/units/helicopter.py:291-296`. On arrival the script re-checks the target
  (`self.target_cell = self.choose_target(ctx)`, §5.4 "on arrival") and starts the drop at once. If the new target is a
  different cell, the helicopter does not move; the water is then aimed at the new cell from where it stands.
- **Seen once in 970 drops:** val_bentael_01_06, heli_2, minute 250.
  - The helicopter stood at (3345, 3015) m, the centre of cell (100, 111).
  - The re-checked target was cell (104, 112), 4 cells away.
  - The water landed at (3378, 3167), **152 m from the helicopter**.
  - The other 969 drops fell within 43 m.
- **Proposed fix (not applied):** after the re-check, start the drop only if the new target's centre is where the
  helicopter is; otherwise keep flying, and the next pass of the same minute's loop flies there.

```python
if self.order_mode == HeliMode.DROP:
    target = self.choose_target(ctx)  # re-check on arrival (§5.4 "on arrival")
    if target is not None and cell_center(*target) != (self.x, self.y):
        self.target_cell = target
        return budget  # a new target: fly on to it first (the loop in tick() spends the rest of the minute)
    self.target_cell = target
    if target is not None:
        self.phase, self.phase_left = "dropping", float(self.cfg["drop_min"])
        ...
```

- **What the fix changes:** a new number on 1 drop in 970, so the episodes change slightly. It needs the units tests
  (`test_helicopter_refill_cycle_time`), new demo episodes and a §16 row.

## What I did not check

- Hand crews: they do not use water.
- Drones.
- Night episodes: helicopters are grounded at night.
- The do-nothing baseline: it uses no water.
- The other 40 val scenarios.

## Appendix: per episode

Columns:

- **Wetted:** distinct cells wetted.
- **Full / Fading / Expired:** wetted cells that later ignited, by the wet phase at ignition.
- **Reburn:** put-out cells that burned again.
- **Put out:** cells put out.
- **Village ever / value:** village cells that burned or were burning at the end, and their value.
- **V. put out:** village cells put out.
- **Drops:** helicopter drops.
- **Drops on BURNED:** drops on already-burned cells.

| Episode | Min | Burned ha | Wetted | Full | Fading | Expired | Reburn | Put out | Village ever | Village value | V. put out | Drops | Drops on BURNED |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `chouf_01_nearest_s13` | 360 | 330.1 | 99 | 0 | 47 | 26 | 0 | 28 | 0 | 0 | 0 | 61 | 2 (1,400 L) |
| `akkar_01_nearest_s8` | 160 | 804.3 | 66 | 0 | 18 | 0 | 0 | 0 | 12 | 1200 | 0 | 45 | 0 (0 L) |
| `bank_28_nearest_s13` | 223 | 303.3 | 67 | 0 | 29 | 11 | 0 | 6 | 0 | 0 | 0 | 18 | 3 (2,100 L) |
| `bentael_01_nearest_s7` | 360 | 33.8 | 130 | 0 | 19 | 57 | 0 | 9 | 0 | 0 | 0 | 91 | 0 (0 L) |
| `bank_42_nearest_s29` | 360 | 69.8 | 281 | 0 | 95 | 105 | 0 | 24 | 0 | 0 | 0 | 259 | 0 (0 L) |
| `val_akkar_01_00` | 9 | 0.1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 (0 L) |
| `val_akkar_01_01` | 65 | 239.5 | 51 | 0 | 0 | 0 | 0 | 0 | 4 | 400 | 0 | 0 | 0 (0 L) |
| `val_akkar_01_02` | 192 | 475.6 | 70 | 0 | 5 | 1 | 0 | 2 | 57 | 5700 | 0 | 33 | 0 (0 L) |
| `val_akkar_01_03` | 117 | 254.2 | 71 | 0 | 6 | 6 | 0 | 2 | 36 | 3600 | 0 | 26 | 0 (0 L) |
| `val_akkar_01_04` | 360 | 66.1 | 38 | 0 | 2 | 18 | 0 | 6 | 0 | 0 | 0 | 0 | 0 (0 L) |
| `val_bentael_01_00` | 250 | 2.9 | 171 | 0 | 0 | 4 | 0 | 14 | 0 | 0 | 0 | 119 | 0 (0 L) |
| `val_bentael_01_01` | 360 | 21.5 | 6 | 0 | 0 | 2 | 0 | 0 | 2 | 200 | 0 | 0 | 0 (0 L) |
| `val_bentael_01_02` | 30 | 0.2 | 3 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 (0 L) |
| `val_bentael_01_03` | 176 | 303.5 | 38 | 0 | 12 | 4 | 0 | 0 | 3 | 300 | 0 | 39 | 0 (0 L) |
| `val_bentael_01_04` | 360 | 92.4 | 51 | 0 | 33 | 10 | 0 | 8 | 2 | 200 | 0 | 11 | 1 (700 L) |
| `val_bentael_01_05` | 360 | 35.5 | 8 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | 0 (0 L) |
| `val_bentael_01_06` | 360 | 49.0 | 132 | 0 | 12 | 42 | 0 | 24 | 27 | 2500 | 2 | 117 | 3 (2,100 L) |
| `val_bentael_01_07` | 360 | 95.1 | 38 | 0 | 4 | 19 | 0 | 1 | 17 | 1700 | 0 | 0 | 0 (0 L) |
| `val_bentael_01_08` | 360 | 8.7 | 50 | 0 | 3 | 18 | 0 | 7 | 0 | 0 | 0 | 27 | 0 (0 L) |
| `val_bentael_01_09` | 360 | 4.6 | 85 | 0 | 4 | 10 | 0 | 2 | 2 | 200 | 0 | 90 | 0 (0 L) |
| `val_chouf_01_00` | 70 | 181.6 | 38 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 (0 L) |
| `val_chouf_01_01` | 360 | 24.8 | 23 | 0 | 1 | 2 | 0 | 11 | 0 | 0 | 0 | 0 | 0 (0 L) |
| `val_chouf_01_02` | 360 | 49.2 | 47 | 0 | 8 | 23 | 0 | 0 | 47 | 4700 | 0 | 0 | 0 (0 L) |
| `val_chouf_01_03` | 194 | 198.6 | 62 | 0 | 30 | 5 | 0 | 9 | 0 | 0 | 0 | 26 | 2 (1,400 L) |
| `val_chouf_01_04` | 130 | 121.5 | 87 | 0 | 18 | 6 | 0 | 0 | 26 | 2600 | 0 | 3 | 1 (700 L) |
