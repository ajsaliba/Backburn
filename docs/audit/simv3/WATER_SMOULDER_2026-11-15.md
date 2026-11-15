# Water and smoulder fix (D182–D184), before and after (2026-11-15)

Branch `fix/water-smoulder` from `integration/cleanup-merge`. The code commit is `8814a5c`; "before" is the branch point
`2e579f8`, whose simulator code is identical to the one audited in `AUDIT_WATER_2026-11-15.md`. Machine: i7-13650HX
laptop with RTX 4050, 8 worker processes, measured 2026-11-15.

## What changed

| ID | Change | Where |
|---|---|---|
| D182 | When the target changes on arrival, the helicopter flies to the new cell before dropping, with no second re-check. | `src/units/helicopter.py` (`_advance`) |
| D183 | A burning cell next to a WET cell keeps smouldering for it only within its fuel's allowance past its flaming time: grass 10, shrub 30, forest 60, village 60 min 🔴. This applies to the wet rule only; the slow-front rule keeps 120. **Architecture change:** `FireGrid(…, smoulder_min=)`, lock rewritten with D183. | `src/fire/spread.py` (`_burn_out`), `src/env/wildfire_env.py`, `configs/fire.yaml` `wet.smoulder_allowance_min` |
| D184 | Wet time = 90 × min(1, effective L / 350) 🔴, adding up to 90. A 350 L drop wets for 90 min, a 200 L hose minute for 51.4 min. The fade over the last 30 min is kept. The engine's wet-line plan uses the same numbers. | `src/fire/spread.py` (`apply_water`, `_wet_minutes`), `src/units/engine.py` (`_wet_line_cells`), `configs/fire.yaml` `wet.full_wet_L` |

## Before and after: the 5 episodes behind the screenshots (nearest)

The same seeds, hours and true-north windows as the demo files. The water audit script
(`water_2026-11-15/audit_water.py`) was run on both versions. "Wetted → burned later" counts distinct cells that got
water while unburned and later burned.

| Fire | Burned ha | Value lost | Water L | Wetted → burned later | of which fading / dried | Put out | Escaped | Crews caught |
|---|---|---|---|---|---|---|---|---|
| Chouf s13 | 330.1 → 336.8 | 1,480 → 1,538 | 65,700 → 63,700 | 73 / 99 (74 %) → 44 / 77 (57 %) | 47 / 26 → 26 / 18 | 28 → 31 | no → no | 1 → 0 |
| Akkar s8 | 804.3 → 889.7 | 6,428 → 7,139 | 38,100 → 34,000 | 18 / 66 (27 %) → 12 / 51 (24 %) | 18 / 0 → 6 / 6 | 0 → 0 | yes → yes (162 min) | 1 → 1 |
| Bank 28 s13 | 303.3 → 302.3 | 12,146 → 12,055 | 28,200 → 27,200 | 40 / 67 (60 %) → 45 / 62 (73 %) | 29 / 11 → 29 / 16 | 6 → 8 | yes → yes | 0 → 0 |
| Bentael s7 (val tile) | 33.8 → 37.1 | 207 → 206 | 84,500 → 93,700 | 76 / 130 (58 %) → 55 / 99 (56 %) | 19 / 57 → 23 / 32 | 9 → 24 | no → no | 0 → 0 |
| Bank 42 s29 (Qaraoun) | 69.8 → 49.4 | 2,205 → 1,243 | 210,500 → 204,000 | 200 / 281 (71 %) → 84 / 228 (37 %) | 95 / 105 → 41 / 43 | 24 → 38 | no → no | 0 → 0 |

- **Ignitions while fully wet:** 0 before and after, in all 25 audited episodes.
- **Helicopter drops (D182):** after the fix, 0 of 849 drops were made away from the target cell's centre, and the
  water landed at most 42.6 m away (the 12 m aiming error). Before, one drop of 970 landed 152 m away.
- **20 val scenarios from the audit** (10 Bentael, 5 Akkar, 5 Chouf):
  - wetted cells that burned later: 308 of 1,069 (29 %) before, 252 of 740 (34 %) after;
  - burned area summed: 2,224.6 → 2,205.4 ha;
  - crews caught after: 1.

## Before and after: the controllability gate (3 policies × 60 val scenarios)

- **Runs:** before `experiments/20261115-1420_eval_val_gate` (commit `2e579f8`); after
  `experiments/20261115-1436_eval_val_gate` (commit `8814a5c`).
- **Medium fires:** the same 30 in both runs, because they are picked with do-nothing, which uses no water.

**The 30 medium fires** (gate verdict: line_ahead must contain 40–95 %):

| Policy | Contained | Escaped | Fires out | Burned ha | Crews caught / episode |
|---|---|---|---|---|---|
| do-nothing | 0 % → 0 % | 27 % → 27 % | 0 % → 0 % | 168.6 → 168.6 | 0 → 0 |
| nearest | **17 % → 10 %** | 27 % → 27 % | 13 % → 10 % | 140.1 → 146.5 | 0.20 → 0.13 |
| line_ahead | **17 % → 10 %** | 23 % → 27 % | 13 % → 10 % | 144.8 → 151.8 | 0.13 → 0.13 |

**All 60 scenarios:**

| Policy | Contained | Escaped | Fires out | Burned ha (mean) | Crews caught (total) |
|---|---|---|---|---|---|
| do-nothing | 4 → 4 | 23 → 23 | 0 → 0 | 146.5 → 146.5 | 0 → 0 |
| nearest | 14 → 14 | 23 → 23 | 8 → 11 | 129.9 → 133.6 | 6 → 6 |
| line_ahead | 14 → 13 | 22 → 23 | 8 → 10 | 129.7 → 138.2 | 6 → 7 |

- **Do-nothing is identical**, as it must be: it uses no water.
- **Containment changed on 4 scenarios:**
  - val_bentael_01_09 and _10 are now contained; with nearest, burned area 4.6 → 1.3 ha and 11.0 → 8.5 ha;
  - val_bentael_01_25 and _33 are no longer contained; with nearest, burned area 4.6 → 30.6 ha and 1.8 → 15.8 ha;
  - line_ahead shows the same pattern, without _10.
- **The gate still STOPs:** line_ahead contains 10 % of medium fires, below 40 %.

**Which change does it?** The same gate was run with D184 switched off (`--config fire.wet.full_wet_L=0.001`: any water
wets for 90 min, and the engine plans with 60 min fully wet as before), so only D182 and D183 act. Run:
`experiments/20261115-1439_eval_val_full_wet_L0001_gate`.

| Policy | Medium contained | All 60: contained / out / escaped | Burned ha (60) | Crews caught (60) |
|---|---|---|---|---|
| nearest, before | 17 % | 14 / 8 / 23 | 129.9 | 6 |
| nearest, D182 + D183 | 17 % | **15** / 10 / 23 | 131.1 | 6 |
| nearest, D182 + D183 + D184 | 10 % | 14 / 11 / 23 | 133.6 | 6 |
| line_ahead, before | 17 % | 14 / 8 / 22 | 129.7 | 6 |
| line_ahead, D182 + D183 | 17 % | 14 / 11 / 23 | 130.5 | 9 |
| line_ahead, D182 + D183 + D184 | 10 % | 13 / 10 / 23 | 138.2 | 7 |

- **D183 (smoulder by fuel) helps a little.** More fires go out (8 → 10–11), and nearest contains one more fire
  (val_bentael_01_09).
- **D184 (wet time by litres) causes the losses.**
  - val_bentael_01_25 and _33 are contained without D184 and not with it.
  - The cause is engine water: a 200 L hose minute wets for 51 min instead of 90, and the wet-line plan shrinks with it.
  - The helicopter water is unchanged: 350 L effective still gives 90 min.
- **line_ahead with D182 + D183 has 9 crews caught** instead of 6 (3 more in 60 episodes). I did not look into it.

## Tests

**Full suite, slow tests included**, at `8814a5c`: 445 passed, **2 failed** of 447, in about 400 s.

- **`test_component_docs`:** it failed because this report did not exist yet when the suite ran (the BACKLOG links
  to it). It is fixed by this commit.
- **`test_crew_dither.py::test_bank_28_crews_do_not_dither_and_are_not_caught` FAILS, a real regression.** The test
  uses bank_28, seed 13, 09:00, nearest, fleet 3·4·3·3. I replayed it with each change switched off:

  | Variant | Dithering minutes | Engine crews caught | Episode ends |
  |---|---|---|---|
  | before (D182 only = neither D183 nor D184) | 0 | 0 | 290 min |
  | D182 + D183 | 1 (engine_4, minute 88, hose set-up) | 0 | 290 min |
  | D182 + D184 | 1 (engine_1, minute 82, hose set-up) | **2** (engine_2, engine_4) | 233 min (escape) |
  | D182 + D183 + D184 (this commit) | 1 (engine_1, minute 82) | **2** | 233 min |

  - **D184 causes the 2 caught crews and the earlier escape.**
  - **Both D183 and D184 produce the single dithering minute.** In it, a crew walking its hose out goes back and forth
    between two nozzles as the cell states change.
  - **Likely cause of the caught crews (not proven):** the arrival map that crews use for safety (`src/env/threat.py`)
    adds a wet cell's whole `wet_left` as delay. But the fire can enter the cell during the last 30 min, while it fades.
    With D184 a hose-wetted cell has 51 min left, so the map promises 51 min while the fire can enter after about 21.
    Before D184 the same 30 min error sat on top of 90 min.
  - **What I did:** I did not change the test or any unit script.

**Physics-acceptance and control tests:** pass.

- the wet-band tests: holds in grass and shrub, delays forest within bounds, and the fade formula where it applies;
- the D1 wet-ring mechanism, now tested with the flat 120 allowance;
- the D1 revised burn-out;
- put-out holds; no reignition over 50 seeded fires; no hidden spread in 20 episodes;
- line rings; the Rothermel / Anderson suite.

**New tests:**
- the helicopter re-target test, which fails on the old code ("dropped from (1215, 1215) on (44, 41)");
- wet time by litres (350 / 200 / 100 / 1,000 L, adding up to 90).

**Other checks:**
- ruff clean;
- architecture check OK, with the lock rewritten for D183 (only the `FireGrid.__init__` line and the decision id
  changed);
- contract sync OK.

**Speed** (`scripts/benchmark.py`, same laptop, 2026-11-15):
- fire-only: 1,565 steps/s, target ≥ 1,000: met;
- full env: 13.0 decisions/s, target ≥ 30 at W 192: not met, as before (12.6 on 2026-11-12, batch 1 report §18), so
  no regression;
- 10 workers: 42.6 slowest-worker / 51.1 busy-worker.

## Not done, and points for the team

- **Engine wet lines are weaker with D184.**
  - One 200 L hose minute wets a cell for 51 min, and it is fully wet for only about 21 min. The engine sprays each
    wet-line cell once, then moves to the next.
  - So the G3 wet line now covers cells the fire reaches 13–21 min ahead, instead of 13–60.
  - Your rule "repeated sprays add up to 90" holds in the physics, but the engine script does not top a cell up.
  - Topping up, about 2 hose minutes per cell, would be a unit-script change, so the team should decide.
- **The fade is counted on time left (30 min), not as a third of each cell's own wet time.** A 51 min wetting is fully
  wet for 21 min, then fades for 30.
- **Put-out cells are not counted in `value_lost`** (audit A3). Unchanged; the team should decide.
- **The demo episodes in `web/public/data` are not re-recorded.** That belongs to Part 2 (viewer), after your OK.
- **The slow-front rule** (`max_front_wait_min` 120) is unchanged, as you chose.
