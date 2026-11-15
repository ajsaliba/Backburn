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

## Round 2: the two causes of the D184 losses fixed, one at a time (2026-11-15)

Charbel: keep D182, D183 and D184, and fix both causes.

- **Fix 1 (D185), the arrival / threat map:** a wet cell's delay is the fully wet part plus the progress lost during
  the fade, `max(wet_left - F, 0) + min(wet_left, F)^2 / 2F` with F = 30 min. Before, the map counted the whole wet
  time. Commit `9307f00`; `WildfireEnv._wet_delay_min`, passed to `threat_map`, signatures unchanged.
- **Fix 2 (D186), the engine wet line:** the crew keeps spraying the wet-line cell it started until it holds a full
  wetting (2 hose minutes = 90 min), then moves to the next cell. The wet-line window is back to 13–60 min. Commit
  `3f203a4`; `Engine._wet_line_top_up`.

**Verdict: STOP. Both stop conditions are met.**

- **The bank_28 crew test still fails after both fixes:** 0 dithering minutes now, but 1 engine crew is caught
  (`AssertionError: ['engine_3']`).
- **Medium containment stays at 10 %**, below the 17 % of D182 + D183 alone.
- **Next step:** the team decides whether to drop D184.

### Gate: 60 val scenarios, 30 medium (picked with do-nothing, the same 30 in every run)

| nearest | before | D182 + D183 | + D184 | + fix 1 | + fix 2 |
|---|---|---|---|---|---|
| medium contained | 17 % (5/30) | 17 % (5/30) | 10 % (3/30) | 10 % (3/30) | 10 % (3/30) |
| medium burned ha | 140.1 | 138.8 | 146.5 | 148.0 | 145.6 |
| all 60: contained / out / escaped | 14 / 8 / 23 | 15 / 10 / 23 | 14 / 11 / 23 | 14 / 10 / 23 | 13 / 9 / 23 |
| all 60: burned ha | 129.9 | 131.1 | 133.6 | 134.3 | 138.7 |
| all 60: crews caught | 6 | 6 | 6 | 5 | 7 |

| line_ahead | before | D182 + D183 | + D184 | + fix 1 | + fix 2 |
|---|---|---|---|---|---|
| medium contained | 17 % | 17 % | 10 % | 10 % | 10 % |
| medium burned ha | 144.8 | 144.7 | 151.8 | 155.7 | 147.0 |
| all 60: contained / out / escaped | 14 / 8 / 22 | 14 / 11 / 23 | 13 / 10 / 23 | 13 / 10 / 23 | 12 / 9 / 24 |
| all 60: burned ha | 129.7 | 130.5 | 138.2 | 140.2 | 135.7 |
| all 60: crews caught | 6 | 9 | 7 | 8 | 7 |

- **Do-nothing** is the same in all five runs: 0 % contained, 168.6 ha on the medium fires.
- **Runs:** `experiments/20261115-1420` (before), `-1439_..._full_wet_L0001` (D182 + D183: D184 off by override at
  `8814a5c`), `-1436` (+ D184, `8814a5c`), `-1539` (+ fix 1, `9307f00`) and `-1542` (+ fix 2, `3f203a4`), all
  `_eval_val_gate`.

### The 5 screenshot fires (nearest; burned ha · how it ends · crews caught · wetted cells that burned later)

| Fire | before | D182 + D183 | + D184 | + fix 1 | + fix 2 |
|---|---|---|---|---|---|
| Chouf | 330.1 · 6 h · 1 · 74 % | 333.6 · 6 h · 0 · 55 % | 336.8 · 6 h · 0 · 57 % | 337.9 · 6 h · 0 · 59 % | 334.0 · 6 h · 0 · 59 % |
| Akkar | 804.3 · escaped 160 min · 1 · 27 % | 845.5 · escaped 163 · 1 · 18 % | 889.7 · escaped 162 · 1 · 24 % | 889.7 · escaped 162 · 1 · 24 % | 824.3 · escaped 161 · 0 · 12 % |
| Bank 28 | 303.3 · escaped 223 · 0 · 60 % | 300.4 · escaped 223 · 0 · 44 % | 302.3 · escaped 223 · 0 · 73 % | 302.3 · escaped 223 · 0 · 71 % | 300.2 · escaped 223 · **1** · 55 % |
| Bentael | 33.8 · 6 h · 0 · 58 % | 27.8 · 6 h · 0 · 45 % | 37.1 · 6 h · 0 · 56 % | 36.5 · 6 h · 0 · 48 % | 29.4 · 6 h · 0 · 38 % |
| Qaraoun | 69.8 · 6 h · 0 · 71 % | **12.4 · out at 263 min** · 0 · 5 % | 49.4 · 6 h · 0 · 37 % | 46.4 · 6 h · 0 · 41 % | 46.0 · 6 h · 0 · 41 % |

These use the demo fleet. The bank_28 test uses the bigger 3·4·3·3 fleet: there, + fix 2 catches 1 crew (engine_3)
where D182 + D183 caught none.

### What the fixes did and did not do

- **Fix 1 is a real safety correction** but changed almost nothing measurable.
  - On bank_28 (3·4·3·3) the whole episode was identical to + D184: the same 2 crews caught, the same escape at
    minute 233.
  - The two crews were caught walking on foot for 14 minutes (one to refill, one retreating) 1–2 cells from burning
    cells, while the escaping fire ran over them. No wet cell was involved.
  - So the arrival map's wet error was not the cause of those catches. The cause is crew routing under a fire that
    D184 made different. I did not change crew routing.
- **Fix 2 removed the dithering and one catch on bank_28 (2 → 1), and helped the demo fires.**
  - Akkar −65 ha and 0 caught; Bentael −7 ha; fewer wetted cells burn later.
  - It did not bring medium containment back. Gate: nearest contained 14 → 13 of 60, line_ahead 13 → 12.
- **D184's main effect stays.** With D182 + D183 alone, Qaraoun goes out at 263 min with 12.4 ha. With D184 it burns
  6 h and 46–49 ha.
  - A Qaraoun helicopter drop still wets for 90 min, so D184 acts there through the engines' hose water.
  - The pre-wet ahead of the target (`_hose_pick`, the target itself) still gets one hose minute (51 min). Fix 2 tops
    up only wet-line cells, as you asked.

### Tests at `3f203a4`

- `test_crew_dither.py::test_bank_28_crews_do_not_dither_and_are_not_caught` fails (engine_3 caught). The test was
  not changed.
- The wet-line test is back to its original form: fix 2 restores the 60 min window.
- The new top-up test passes: same cell twice, then the next cell.
- The fire, units and control tests that were run pass.
- I did not rerun the full suite after round 2, because the stop condition was met first.

## Round 3: D184 and D186 dropped (2026-11-15)

Charbel: drop D184 and D186, keep D182, D183, D185. Reverted with forward commits, no history rewrite:
`ca3df84` (git revert of the D186 commit `3f203a4`) and `bc4b4d8` (the D184 part of `8814a5c` by hand, since that
commit also holds D182 and D183). Any water wets a cell for 90 min again. §16: D184, D186 ❌ rejected; D182, D183, D185
✅ team.

### Gate at `bc4b4d8` (`experiments/20261115-1555_eval_val_gate`)

| | before | D182 + D183 (D184 off by override) | **D182 + D183 + D185 (now)** |
|---|---|---|---|
| nearest, medium contained | 17 % | 17 % | **17 % (5/30)** |
| nearest, medium burned ha | 140.1 | 138.8 | 138.5 |
| nearest, all 60: contained / out / escaped | 14 / 8 / 23 | 15 / 10 / 23 | 15 / 10 / 23 |
| nearest, all 60: crews caught | 6 | 6 | 4 |
| line_ahead, medium contained | 17 % | 17 % | **17 % (5/30)** |
| line_ahead, medium burned ha | 144.8 | 144.7 | 143.0 |
| line_ahead, all 60: contained / out / escaped | 14 / 8 / 22 | 14 / 11 / 23 | 14 / 11 / 23 |
| line_ahead, all 60: crews caught | 6 | 9 | 8 |

Do-nothing unchanged (0 %, 168.6 ha). The gate verdict itself is unchanged: line_ahead holds 17 % < 40 % of the medium
fires (too hard), as before the water fix.

### Full suite at `bc4b4d8`: 442 passed, **1 failed**, 3 xfailed (271 s, slow tests included)

- Physics-acceptance (`test_spread_physics.py`, `test_fire_sanity.py`, `test_rothermel.py`, `test_realism.py`) and the
  control tests (`test_containment.py`: wet band holds in grass and shrub, only delays forest) pass.
- **`test_bank_28_crews_do_not_dither_and_are_not_caught` FAILS on its dither assertion:** 1 dithering minute
  (engine_4, minute 87, walking its hose out between two nozzles). **0 crews caught** (replayed without the assert),
  run to minute 290. This is the minute round 1 attributed to **D183** (row "D182 + D183": engine_4, minute 88, 0
  caught). D184 caused the caught crews; with it gone they are gone. The test was not changed.
- **STOP:** the team decides how to treat the D183 dither minute (fix the hose-nozzle choice in `Engine`, or accept
  one reversal pair as a decision). Part 2 (viewer) not started.

## Round 4: engine nozzle hysteresis (D187) for the bank_28 dither minute (2026-11-15)

Charbel: fix the hose-nozzle choice with hysteresis (time box 30 min); the bank_28 test must pass unchanged and the gate
stay at 17 %.

- **Cause (traced minute by minute):** engine_4 was laying hose to pre-wet the attack target (69, 96) from nozzle
  (68, 95) (minutes 85–86, set-up 1 min left). At minute 87 a burning cell (66, 98) came within hose reach and
  "direct attack first" moved the hose to a new nozzle (66, 97); at minute 88 that cell was no longer a candidate and
  the crew walked back. The old nozzle was safe the whole time.
- **Fix (D187, `Engine._hose_pick` / `_hose_keep`, private):** keep the current cell + nozzle while the cell is still
  worth spraying (burning with flames < 2.4 m, or unburned to pre-wet), in hose reach and the nozzle still safe
  (`_nozzle_for` gives it again). A new nozzle only for a cell ≥ 2 cells (60 m) 🔴 nearer the attack target
  (`units.crew.nozzle_switch_margin_cells`). A new cell sprayed from the same nozzle is taken freely.
- **Tests:** full suite 443 passed, 0 failed, 3 xfailed; `test_bank_28_crews_do_not_dither_and_are_not_caught`
  **passes, unchanged** (replay: 0 dither minutes, 0 caught, run to minute 301). New
  `test_crew_keeps_its_nozzle_unless_a_new_cell_is_clearly_better` passes.

| Gate (30 medium / all 60) | round 3 (`-1555`) | + D187 (`-1609`, `+dirty` = this commit's diff) |
|---|---|---|
| nearest, medium contained | 17 % | **17 %** |
| nearest, medium burned ha | 138.5 | 134.0 |
| nearest, all 60: contained / out / escaped | 15 / 10 / 23 | 15 / 11 / 23 |
| nearest, all 60: crews caught | 4 | **6** |
| line_ahead, medium contained | 17 % | **17 %** |
| line_ahead, medium burned ha | 143.0 | 141.5 |
| line_ahead, all 60: crews caught | 8 | 8 |

- **Changed episodes:** 5 of 120.
  - **nearest:** bentael_01_03 caught 1 → 0; _12 caught 0 → 1; _23 caught 0 → 2 with 426 → 323 ha.
  - **line_ahead:** _04 caught 1 → 0; _38 caught 0 → 1.
- **Not investigated (time box):** why val_bentael_01_23 now loses 2 crews. Backlog item for the team.
- bank_28 itself burns 617 ha instead of 577 (both escape).
