# SIMV2_BRIEF Phase 0 — "the fire went the wrong way" (chouf_01 · do_nothing · seed 3)

**Date:** 2026-10-18 · **Code:** `main` @ `806e4b3` (sim-v1, config_hash `018aa74ef341`, contract v1) · **Machine:** i7-13650HX / RTX 4050
**Scope:** measurement only, no simulator or config change. Numbers: [`phase0_results.json`](phase0_results.json) · Image: [`phase0_chouf_01_r10c24k1_do_nothing_s3.png`](phase0_chouf_01_r10c24k1_do_nothing_s3.png)

## Verdict: (a) the physics is correct: the slope beats a light wind
The wind arrow pointed to 333.5° (NNW, 26.5° west of north) and the fire leaned NNE to NE (13–54°). So it ran 40–80° to the **right of the arrow**
and **uphill**, which is what Charbel saw. That is what Rothermel predicts here:
- At the ignition, the slope factor (φs = 4.8) is about **twice** the wind factor (φw = 2.5).
- Added as vectors, they point to **11°**.
- The fire's measured lean is 13–18° at 30, 60 and 360 min.

The other three explanations were checked and ruled out:
- **(b) Viewer/HUD bug:** ruled out. The arrow is drawn at `dir + 180` (blows-to) inside a dial that turns with the camera.
  The browser test `web/tests/direction.spec.ts` passes on this laptop (screen direction 88.8° for 90° expected, 39.0° for 45°).
- **(d) Bug in the C++ port (`WildfireCore`):** ruled out. The headless C++ run of the same episode gives **0 differing cells** at every snapshot.
- **(c) Bug in `unreal/Wildfire`:** not run (Unreal Engine 5.8 isn't installed on this laptop). A code review found the same conventions as Python
  (`WindTo = from + 180`, `upslope = atan2(dz_east, dz_north)` with rows growing south, wind and slope added as x-east/y-north vectors).
  Its physics is being retired under S1 anyway.

## The run
Scenario:
- Wind 2.94 m/s from 153.5° (blows **to 333.5°**), dry, start 13:52, no wind shift, spotting enabled but inactive (wind below its 6 m/s threshold).
- Ignition at window cell (63, 64), a **FM1 grass** cell in a grass strip running NNE up a 23° slope (tan 0.43). Timber (FM10) lies on both sides.
- Map variation rotated the tile by 90° (`k_rot90 = 1`). The physics and the viewer both use the window's own north.

## 1. Lean angle vs the downwind and upslope bearings
At the ignition (7 × 7 cells around it): **φw = 2.50**, **φs = 4.82**, upslope bearing **29°**. The single cell gives φw 4.54, φs 4.30, upslope 54°.
A 21 × 21 box gives φs 6.0, upslope 40°.

| t (min) | burned (ha) | lean | lean − downwind (333.5°) | lean − upslope (29°) | ROS field over the burned area |
|---|---|---|---|---|---|
| 30 | 2.3 | 13° | +40° | −16° | 12° |
| 60 | 3.8 | 18° | +45° | −11° | 11° |
| 120 | 18.5 | 54° | +81° | +25° | 25° |
| 180 | 43.7 | 44° | +70° | +14° | 25° |
| 360 | 148.2 | 18° | +45° | −11° | 14° |

Between 120 and 180 min the head ran up an east-side grass slope (see the image), then turned back north.

## 2. Head / flank / back distances (farthest burned cell on each grid ray from the ignition)
| t | N | NE | E | SE | S | SW | W | NW | head | flanks | back |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 60 min | 210 | 127 | 60 | 85 | 30 | 0 | 0 | 42 | N 210 m (3.5 m/min) | E 60 / W 0 m | S 30 m (0.5 m/min) |
| 180 min | 270 | 806 | 570 | 212 | 150 | 85 | 30 | 255 | NE 806 m (4.5 m/min) | SE 212 / NW 255 m (1.2–1.4 m/min) | SW 85 m (0.5 m/min) |
| 360 min | 1890* | 806 | 660 | 339 | 210 | 127 | 180 | 382 | N ≥ 1890 m | E 660 / W 180 m | S 210 m |

\* The fire reached the north edge of the 128-cell window at 291 min, so the 360-min head is cut short by the window (relevant to Phase 2).

**Does the fire spread in every direction?** Yes, but at very different rates:
- **Head:** about 10–30 m/min in grass.
- **Flanks and back in timber:** 0.2–0.4 m/min, so one 30 m cell every 75–150 min. That is why the fire looks "forward only" in the first hour.
- **16-sector check:** the number of sectors (±11.25°) with no burned cell falls from 7 of 16 at 60 min, to 1 at 180 min, to **0 at 360 min**.
- **Fuel:** 71 % of the burned cells are grass, although grass is only 28.5 % of the window. The fire follows the grass corridors.
- **The ignition cell's own ellipse** (m/min, N…NW): 10.8, 6.6, 2.3, 1.3, 1.1, 1.1, 1.6, 3.5. Head/back = 10, so a long, narrow shape is expected even without the grid.

## 3. The same run in three simulators
| | 60 min | 180 min | 360 min | cells different from the recorded run |
|---|---|---|---|---|
| Recorded episode (web viewer) | 3.78 ha, 18° | 43.74 ha, 44° | 148.23 ha, 18° | — |
| Python, re-run now | identical | identical | identical | 0 |
| `WildfireCore` (C++ headless) | identical | identical | identical | 0 (also 0 with spotting off) |
| `unreal/Wildfire` (standalone) | not run: needs UE 5.8 | | | code review only |

The C++ core was built here with MSYS2 g++ 15.1 using the CMake file's flags (CMake isn't installed). With that build, the C++ self-tests pass
(56/56) and `tests/test_ue_core.py` passes 13/13.

## 4. The other sample runs (recorded lean, compared with the direction Rothermel expects at the ignition)
| run | wind, blows to | upslope | φw / φs | expected | lean 60 / 180 / 360 min |
|---|---|---|---|---|---|
| chouf_01 s3 (do-nothing / nearest) | 2.9 m/s → 334° | 29° | 2.5 / 4.8 | 11° | 18 / 44 / 18° · 18 / 48 / 17° |
| akkar_01 s7 (both) | 5.0 m/s → 220° | 309° | 14.9 / 1.3 | 225° | 221 / 226 / 233° · 222 / 227 / 233° |
| bank_28 s7 (both) | 5.0 m/s → 220° | 287° | 14.1 / 0.06 | 221° | 222 / 220 / 223° · 222 / 220 / 224° |
| bentael_01 s7 (both, val) | 5.0 m/s → 220° | 202° | 9.4 / 1.7 | 218° | 224 / 237 / 240° · 226 / 239 / 244° |
| synthetic, wind from W | 10 m/s → 90° | flat | — | 90° | 89.9° |
| synthetic, slope up to NE | calm | 45° | — | 45° | 44.7 / 47.3° |

- **Lean vs expected:** on every run, the lean is within about 7° of the expected direction at 30–60 min. Later it drifts with the terrain and fuel further out.
- **Python vs C++ differences:** do-nothing runs are identical in C++. The nearest-flames runs differ by 5–40 cells, because Python and C++ draw the helicopter
  aim noise with different random generators (known; the parity tests switch it off).

## What it means for the brief
- **No physics change is needed** to fix this run's direction.
- The "forward only" look is fuel (a fast grass strip inside slow timber) plus a steep slope.
- S2 (16 neighbours) targets the separate strong-wind width problem from the realism audit, not this run.
- Phase 1's "every direction ≥ 80 % of the ellipse rate" test is the right guard.
- **Possible past confusion:** before `38df04a` (2026-10-15), the compass was mirrored and the wind dial didn't turn with the camera. On a rotated camera, the arrow could mislead. That is fixed on `main`.
