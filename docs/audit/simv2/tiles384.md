# SIM-V2 "tiles 384": training bank and test tiles rebuilt at 384² with an identical centre (2026-10-25)

**Branch:** `feat/simv2-tiles384` (from `feat/simv2-speed` @ `18c5caa`) · **Machine:** i7-13650HX / RTX 4050 Laptop, Windows 11,
AC power, "Best performance" · **Contract:** v2, unchanged · **Tests:** 215 = 199 passed / 13 skipped / 3 strict xfail
**`config_hash`:** `63acfd439b69` (tiles.yaml `tile_cells` 384 + `centre_cells` 256; was `3723aa4705e9`) · `sim_version` still 1
**Verdict:** 62 / 62 rebuilt tiles have a central 256² identical to the old tile; all 60 v1 test fires now fit a 192
window; acceptance at W 192 = **11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL** (train vs val escape 67 / 40 %). The FAIL is
**not** caused by where training fires start: it comes from the validation set's tile mix (§3.5).

## 1. Task (Charbel, 2026-10-25)
D86–D88 accepted; push `feat/simv2-speed` and tag `python-sim-v2.0.0-alpha.2` approved (tag pushed only after a separate
OK). Then, on a new branch: rebuild the training bank and the test tiles at 384² (same centres, same real data,
deterministic), with a cell-for-cell **realism check** of the central 256², a re-check of the **3 km hold-out**, no
regeneration of the frozen scenario sets (D73), a check that the test tiles fit a 192 window around every v1 test fire,
acceptance at W 192, and 3 images of training fires. Downloads approved if < 1 GB.

## 2. What was done
1. **Identical centre by construction (D90).** A plain 384² build does *not* reproduce the old tile: rebuilding
   `damour_test` at 384² changed 62,262 elevation cells (up to 1.46 m) and 147 land-cover cells inside the old 256². The
   cause is GDAL's reprojection, which interpolates the coordinate transform along each row of the *target* grid, so a
   wider grid samples slightly different source positions. A rebuild at 256² with the current code reproduced the old
   tile exactly. So `build_tile` now reads the central `centre_cells` (256) on their own 256-cell grid, exactly as in v1,
   and the outer ring from the 384-cell grid (`_read_layer`). Everything derived per cell (fuel, value, canopy, cedar)
   follows; water points / dip sites are computed on the whole new tile.
2. **Same centres.** `build_tile_bank.py` picking (steps 1–4) now always uses the v1 size (`centre_cells`), and
   `--build` rebuilds the tiles listed in `configs/tile_bank.yaml` without re-picking. Re-running the pick gives the same
   60 centres (458 candidates, `tile_bank.yaml` unchanged).
3. **Hold-out re-check (D91).** With every tile at 384², five bank tiles come closer than 3 km to a held-out tile:
   `bank_04` 2.46, `bank_07` 2.41, `bank_14` 2.51, `bank_15` 2.50 km (Horsh Ehden, test) and `bank_22` 1.25 km (Bentael,
   val). Rule: a bank tile is built at the largest size (steps of 16, 384 down to 256) that keeps 3 km from every held-out
   tile at its built size → `bank_04/07/14/15` at **336²**, `bank_22` stays **256²**. Result (`--check-holdout`): all 65
   training tiles (60 bank + Chouf + Akkar) ≥ 3 km; closest `bank_07` 3.13 km.
4. **Downloads.** Per-tile HTTP reads of the source COGs re-fetch blocks for every tile (~50 MB per tile → ~3 GB for the
   bank; GDAL's block cache did not help across tiles). I stopped after 7 tiles, asked, and switched to downloading the
   **6 whole source files once (233.2 MB: 4 Copernicus DEM + 2 WorldCover, sizes from HTTP HEAD)** into
   `data/raw/sources/` (gitignored, `scripts/fetch_tile_sources.py`); `build_tile` opens the local copy when present.
   Proof that nothing changes: bank_00, bank_04 and damour_test built from the local files equal the HTTP-built ones in
   every layer. The whole bank then built in ~17 s. *Honest note:* my running total used Windows' machine-wide byte
   counter, which also counts other programs (it rose 1.7 GB during the 233 MB download), so the HTTP reads before the
   switch are not measured precisely (7 tiles + a 3-build probe, likely a few hundred MB).
5. **Tests.** The strict xfail `test_every_test_scenario_fits_the_default_window` XPASSed (strict → failure) once the
   test tiles were rebuilt; it is replaced by `test_every_frozen_scenario_fits_the_default_window[test|val]` (passes).
6. **Tools:** `scripts/check_tile_centres.py` (realism check), `scripts/fetch_tile_sources.py`,
   `scripts/diag_train_val.py` (inputs next to outcomes for the train/val row), `scripts/figure_tiles384.py`.

## 3. Numbers
### 3.1 Realism check: central 256² vs the old tile (`experiments/20261025-1053_check_tile_centres`, commit `c67c141`, clean)
Raw layers compared cell for cell: elevation, land cover, fuel, value, canopy, villages (built-up cells), cedar reserves,
water cells. Old tiles: backup of the 256² tiles in `data/cache/tiles256/` (bank tiles are gitignored; test tiles = git).

| Tiles | New size | Raw layers | Result |
|---|---|---|---|
| `damour_test`, `horsh_ehden_test` | 384² | identical | **PASS** (2/2) |
| 55 bank tiles | 384² | identical | **PASS** |
| `bank_04`, `bank_07`, `bank_14`, `bank_15` | 336² | identical | **PASS** |
| `bank_22` | 256² (unchanged size) | identical | **PASS** |
| **Total** | | | **62 / 62 PASS** |

Per tile (all PASS): bank_00–bank_59, damour_test, horsh_ehden_test; the per-tile table is in the run's `results.json`.
**Derived layers:** helicopter dip sites identical everywhere. Crew water points differ in **464 cells over 54 tiles**
(0–28 per tile, up to 110 cells from the old edge). **Every one is explained** (0 unexplained): it is the new hydrant
of a village that crosses the old 256² edge (now whole, so its centre moved), the old hydrant of a village the old edge
cut, or a cell of a water body crossing the old edge. That is the 384² tile being *more* faithful, not a shift.
The validation tiles were not touched (rebuilt in Phase 2 without this rule: 164–171 land-cover cells differ from v1).

### 3.2 Hold-out (3 km between every training tile and every held-out tile, held-out tiles as 384² squares)
| | All bank tiles at 384² | With D91 sizes |
|---|---|---|
| Training tiles ≥ 3 km | 60 / 65 | **65 / 65** |
| Closest | bank_22 – Bentael 1.25 km | bank_07 – Horsh Ehden 3.13 km |
| Bank sizes | 60 × 384² | 55 × 384², 4 × 336², 1 × 256² |

### 3.3 Frozen sets fit the 192 window
60 / 60 v1 test fires and 60 / 60 val fires replay at W 192 (`scenario_from_spec`, the 64-cell shift of D73). Before:
54 / 60 test fires did not fit. The frozen files `configs/test_set.yaml`, `configs/val_set.yaml` are unchanged.

### 3.4 Where training fires start (`docs/audit/simv2/tiles384_training_starts.png`, `.json`)
A training fire's first ignition must leave room for a centred 192 window: on a 256² tile that is the central
**65 × 65** cells (6 % of the tile), on a 384² tile **193 × 193** (25 %), on 336² 145 × 145. Of the 60 acceptance
training seeds, **53 start outside the old 65 × 65 box** (impossible before). The figure shows three of them (the first
seeds on a 384² tile that start outside the old box; map variation off so the window lines up): bank_36 (Bekaa edge,
11.2 m/s, very dry, escaped through its second fire), bank_46 (11.2 m/s, moderate, 173 ha, escaped), bank_09 (8.1 m/s,
very dry, 309 ha, escaped), with 400 start points drawn by the sampler's own weights.

![training starts](tiles384_training_starts.png)

### 3.5 Acceptance run 4 (`experiments/20261025-1053_acceptance_W192`, commit `c67c141`, clean, 6.6 min)
| Group | Check | Target | Run 3 (256² tiles) | **Run 4 (384² tiles)** | Verdict |
|---|---|---|---|---|---|
| physics | Every direction | ≥ 0.95 | 0.947 | 0.947 | ACCEPTED EXCEPTION |
| physics | Phase 0 lean | ±15° | 10.9° | 10.9° | PASS |
| physics | L/B (U ≤ 5 m/s) | 1 ± 0.25 | 1.28 | 1.28 | ACCEPTED EXCEPTION |
| physics | ROS cap | ≤ 120 | 120.0 | 120.0 | PASS |
| physics | Smoulder | ≤ 120 min | 111.4 | 111.4 | PASS |
| difficulty | Do-nothing escape (val) | 35–55 % | 40 % | 40 % | PASS |
| difficulty | Nearest escape (val) | 15–35 % | 33 % | 33 % | PASS |
| difficulty | Nearest beats do-nothing | ≥ 70 % | 77 % | 77 % | PASS |
| difficulty | Train mix ≈ val | \|Δ\| ≤ 10 pts | 63 vs 40 % | **67 vs 40 %** | **FAIL** |
| speed | 1 env | ≥ 30 | 59.9 | 62.9 | PASS |
| speed | PPO training | ≥ 75 | 93.3 | 107.7 | PASS |
| pipeline | Masked actions · reload · tests | | 0 · identical · 197/13/4 | 0 · identical · 199/13/3 | PASS |

The val rows are unchanged (val tiles untouched). Speed differences are laptop state, not tiles (single runs).

**Why train vs val still fails** (`scripts/diag_train_val.py`, `experiments/20261025-1101_diag_train_val`):

| Group (do-nothing, 6 h) | n | Escape | Wind m/s | Very dry / dry / moderate | Alarm min | 2nd fire |
|---|---|---|---|---|---|---|
| Validation, all | 60 | **40 %** | 7.9 | 35 / 40 / 25 % | 15.3 | 32 % |
| — on Bentael (held-out region) | 40 | **28 %** | 7.8 | 30 / 45 / 25 % | 15.4 | 33 % |
| — on Chouf + Akkar (training region) | 20 | **65 %** | 8.2 | 45 / 30 / 25 % | 15.1 | 30 % |
| Training, all (sampled) | 60 | **67 %** | 8.2 | 43 / 30 / 27 % | 15.1 | 28 % |

The scenario inputs are matched (wind, moisture, alarm, second fire within a few points). The difference is the
terrain: two thirds of the validation fires are on one held-out tile (Bentael), where fires escape far less; validation
fires on training-region tiles escape about as often as training fires (65 vs 67 %, but only n = 20, so a 95 % interval
of roughly ±20 points). The same holds per condition: very dry 88 % (train) vs 62 % (val), dry 72 % vs 33 %. Moving the
start positions did not close the gap (63 → 67 %, inside the noise of 60 fires).

**What I would change (team decision, not done):**
1. **Do not tune the training sampler toward Bentael.** That would fit training to the validation tile.
2. **Phase 6 (sets regenerated anyway, D73): build the validation set from several held-out regions**, so validation
   represents Lebanon rather than one coastal valley. Needs new held-out tiles (and the hold-out rule for the bank).
3. **Until then, report the row both ways:** train vs val-on-training-region (2 pts, PASS but small n) and Bentael
   separately as "the held-out region is easier", instead of hiding the FAIL.
4. Phase 5 should know that training fires are harder than validation (do-nothing escape 67 %): the escape band and
   C_escape calibration will be judged on validation, while PPO trains on the harder mix.

## 4. Tests
215 = **199 passed**, 13 skipped (frozen C++ parity, D59), 3 strict xfail (L/B > 4 grid limit, D68). Ruff clean.
Changed: the test-set strict xfail → `test_every_frozen_scenario_fits_the_default_window[test]` and `[val]`.

## 5. Problems found
1. 🔴 **Plain 384² builds change the centre** (GDAL row interpolation, §2.1) → fixed by reading the centre on its own grid.
2. 🔴 **Five bank tiles would break the 3 km hold-out at 384²** → D91 sizes (4 × 336², 1 × 256²). bank_22 keeps the old
   65 × 65 start region.
3. **Per-tile HTTP reads were wasteful** (~50 MB per tile) → whole source files once (233 MB). My download total before the
   switch is uncertain (machine-wide counter).
4. **Train vs val still FAIL** → validation tile mix, not the sampler (§3.5).
5. **Wider tiles reach beyond the Lebanon polygon.** Picking required only the central 128² window to be inside the
   polygon; a training window near a 384² tile edge can now include land just across a border or more sea. The terrain
   is still real (same WorldCover / DEM). Not measured per tile; noted for the team.

## 6. Decisions (PROJECT.md §16)
| Row | What | Status |
|---|---|---|
| Team 2026-10-25 | D86–D88 accepted; push speed branch; tag alpha.2 (local, push needs OK); rebuild now | ✅ team |
| D90 | 384² tiles whose central 256² is read on its own grid (identical to v1); sources downloaded once | 🟡 proposed |
| D91 | bank tile size = largest (≤ 384, steps of 16) that keeps 3 km from the held-out tiles | 🟡 proposed |
| D89 (a), (b) | test tiles / training start region at W 192 | resolved by D90 |

**For the team:** (1) accept D90, D91? (2) train vs val row: report both ways now, multi-region validation set at Phase 6?
(3) validation tiles: rebuild them with the D90 rule too (would make their centre identical to v1 and change val
numbers slightly), or leave them as built in Phase 2? (4) push the alpha.2 tag?

## 7. Docs
STATUS, WORKLOG, JOURNAL, REPORT_NOTES, PROJECT.md §16 (+ D89 note), ACCEPTANCE.md (run 4), SIMV2_BRIEF (Phase 6 test
tiles, Phase 2 §5 item), how-maps-work, how-env-works, assumptions, implementation-decisions, README, CLAUDE.md, map-tiles
skill — see the PR description for the per-doc list.

## 8. Git
`02d26a3` builder + bank sizes + test tiles + tests · `c67c141` check explains water points · `e4995cd` runs + diag
script · `77d8156` figure + diag run · docs commit. Pushed with OK; Charbel opens the PR into `main` after
`feat/simv2-speed` is merged (this branch contains it).
