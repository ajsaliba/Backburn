# How the fire engine works (`src/fire/`)

**Purpose.** Spread a surface fire over the W × W window of 30 m cells (W = 128 or 192, contract v2), one sim-minute at a time,
using the Rothermel (1972) model for speed and a probabilistic cellular rule for shape.

```
configs/fire.yaml ─► RosTable (once)                 R0[fuel, moisture class, load]  + wind/slope coefficients
                         │
wind, moisture class ───►│ directional_ros()  (on wind/moisture change)  ─► ros[8, H, W]  m/min
terrain slope/aspect ───►│
                         ▼
                     FireGrid.step(1 min) ─► states: UNBURNED BURNING BURNED WET FIREBREAK NONFUEL
                                    ▲ apply_water() (helicopters, crews) · make_firebreak() (crews)
```

## 1. Rothermel rate of spread — `rothermel.py`
Rothermel's model is an energy balance: **ROS = heat received by the fuel ahead / heat needed to ignite it**.

    R = I_R · ξ · (1 + φ_w + φ_s) / (ρ_b · ε · Q_ig)

| Symbol | Meaning | Unit |
|---|---|---|
| I_R | reaction intensity: heat released per area of fire front per minute | BTU/ft²/min |
| ξ | propagating flux ratio: share of that heat that reaches unburned fuel | – |
| φ_w, φ_s | wind and slope factors (tilt the flame towards new fuel) | – |
| ρ_b | bulk density of the fuel bed | lb/ft³ |
| ε | effective heating number (only the outer layer of thick fuel must heat) | – |
| Q_ig | heat of pre-ignition: heat to bring fuel + its water to ignition, 250 + 1116·M | BTU/lb |

The code follows the equations of Andrews (2018) RMRS-GTR-371 line by line, in the published
imperial units, and converts to m/min at the end (×0.3048). Moisture enters twice: it lowers I_R
(moisture damping η_M, zero at the moisture of extinction M_x) and raises Q_ig.

**Validation** (`tests/test_rothermel.py`): at 8 % dead moisture, 5 mi/h midflame wind, flat ground,
our ROS is within 8 % of Anderson's (1982) published table for every model we use:

| Model | Lebanese land cover | Ours (ch/h) | Anderson 1982 |
|---|---|---|---|
| FM1 short grass | grassland, cropland | 81 | 78 |
| FM2 timber + grass | (spare) | 32.5 | 35 |
| FM4 chaparral | maquis shrubland | 71 | 75 |
| FM6 dormant brush | (spare: garrigue) | 30 | 32 |
| FM9 hardwood litter | village gardens | 7.6 | 7.5 |
| FM10 timber + understory | pine/oak forest | 7.9 | 7.9 |

The small differences come from weighting size classes by surface area (Rothermel 1972) rather than
BEHAVE's later sub-class weights.

## 2. The lookup table and the directional field — `ros_field.py`
`RosTable` precomputes `R0` (no wind, no slope) for every (fuel model × moisture class × load
multiplier) — 6 × 5 × 5 numbers — plus each model's wind coefficients (C, B, E) and slope constant.
This is the spec's "lookup table" (§5.3); we compute it with our own code instead of `pyretechnics`
(see `docs/knowledge/implementation-decisions.md` D1).

Per cell, when wind or moisture changes:
1. **Midflame wind** = 10-m wind × wind adjustment factor (0.2 under forest canopy … 0.55 in tall shrub).
2. **φ_w = C·U^B·(β/β_op)^−E**, **φ_s = 5.275·β^−0.3·tan²θ**.
3. Add them **as vectors** (wind points downwind, slope points uphill) → head-fire direction and
   `R_head = R0 (1 + |φ_w + φ_s|)`.
4. Convert the combined factor back into an *effective wind speed* and get the fire's
   **length-to-breadth ratio** `LB = 0.936e^{0.2566U} + 0.461e^{−0.1548U} − 0.397` (Anderson 1983, U in mi/h).
5. ROS towards each of the **16 spread directions** (8 grid neighbours + 8 knight neighbours, next section) from the
   ellipse: `R(θ) = R_head (1−e)/(1−e·cos θ)`, `e = √(LB²−1)/LB`. This is the polar equation of an ellipse with the
   ignition at its rear focus, so a point fire grows into exactly that ellipse wherever the grid can follow it.

**How hot the front is (D139).** Unit scripts need the flame length, so `FireGrid.flame_length_m()` works it out for each burning cell. Byram's fireline intensity is `I = H·w·R`. Here `H·w` is the heat released per m² while the flaming front passes, `I_R · 384/σ` (Anderson 1969), and `R` is the speed of that cell's own part of the front: the fastest direction towards a neighbour that can still ignite. So a head cell gets a long flame and a flank cell a short one. Then `L = 0.0775 · I^0.46` (Byram 1959; L in m, I in kW/m). Worked example, FM10 at Anderson's reference conditions: R = 2.6 m/min, I = 604 kW/m, L = 1.47 m = 4.8 ft, the value in Anderson (1982). This changes nothing about how the fire spreads.

## 3. Spread rule — `spread.py`
**Arrival-time accumulator** (team decision 2026-10-14, replaced the old random rule that ran fronts 4× too fast).
Every UNBURNED cell keeps one progress value per incoming direction k. In every sub-step of length Δt each
burning neighbour pushes its own front towards the cell:

    progress_k += ROS_k · Δt / d_k        ignite when the largest progress_k reaches 1

so the front needs exactly d / ROS minutes from one cell centre to the next — Rothermel's speed — and the first
neighbour to arrive lights the cell (the minimum-travel-time model, Finney 2002).

**16 directions (SIM-V2 decision S2, 2026-10-18).** The 8 grid neighbours (d = 30 m or 42.4 m) plus 8 "knight"
neighbours, 2 cells along one axis and 1 along the other (d = 67.1 m, bearings 26.6° and 63.4° off an axis).
*Why:* with 8 directions a fire can only leave a cell at 0°, 45° or 90°; to go 26.6° off its head it must zig-zag,
which took 59–83 % of the time it should (measured) and made wind-driven fires 2–3× too narrow. With 16 every
compass ray runs at ≥ 95 % of its ellipse rate. *Barrier rule:* a knight move passes between two cells
(`terrain.knight_via`), so it is allowed only while both still carry fuel (UNBURNED or BURNING) — it can never jump a
1-cell firebreak, road, river or wet strip that the 8 grid moves could not cross (test
`test_knight_moves_do_not_jump_a_one_cell_line`). The engine looks 2 cells beyond the fire for targets (a 1-cell
margin silently dropped knight targets and slowed a fire running along a knight bearing to half speed — found and
fixed by a test the same day).

**What the grid still cannot do.** A no-wind fire is a 16-gon (0.972 of the circle's area; 8 neighbours: an octagon,
0.900). A very elongated fire (Anderson L/B above ~4, strong wind) stays too narrow, because its widest point is
less than 26.6° off the head and no grid direction points there:

| Point fire, flat, after its head runs 60 cells | FM1 2 m/s | FM1 5 | FM1 10 | FM4 2 | FM4 5 | FM4 10 |
|---|---|---|---|---|---|---|
| Anderson L/B of its ellipse | 1.38 | 2.48 | 7.13 | 1.68 | 4.32 | 8.00 |
| measured / Anderson, 8 neighbours (sim-v1) | 1.03 | 1.21 | 2.85 | 1.02 | 2.02 | 2.63 |
| measured / Anderson, 16 neighbours | 1.03 | 1.02 | 1.71 | 1.02 | 1.28 | 2.63 |

(`scripts/diag_fire_direction.py`, 2026-10-18; the three cases above 1.25 are `xfail` tests that document the limit.)

**Sub-steps.** The minute is split so the fastest ROS near the fire moves at most 1 cell (30 m) per sub-step
(Courant 1.0, ≤ 4 sub-steps with the 120 m/min cap). A cell that ignites part-way through a sub-step gives its
neighbours that head start ("lead"), so discrete sub-steps do not slow the front.

**Burn-out.** A BURNING cell becomes BURNED when its flaming time is over (grass 2 · shrub 8 · forest 20 · village
30 min) **and** no unburned neighbour is still being reached by its front **and** no WET neighbour (water delays,
team D1) — or at the latest `max_edge_burn_min` after its flaming time. That cap is **per fuel since S10**, still
360 min for every fuel. *Why not shorter:* the cell's wait is set by the speed into the NEXT cell, so a short cap also
stops ordinary slow fronts — shrub (FM6 backing up to 385 min per 30 m) and forest (up to 424) cannot go below 360, and
a 180-min grass cap stopped grass fires from entering forest when backing into it or burning downhill (physics review).
Ending the hours-long rings around villages needs a cap keyed on the *target* fuel instead (proposed, team to decide).
A source also keeps burning until its knight fronts arrive, so the burning band is ~60 % thicker than with 8 neighbours
(those cells are past flaming: no embers).

**Water, firebreaks, spotting.** Two different things (Batch 1, D135, 2026-11-08):
- **Putting a BURNING cell out** (it got its `extinguish_L` of effective water) is final: the cell becomes BURNED
  (its fuel counts as used up), is marked in `FireGrid.extinguished`, never ignites again, and the env writes an
  `extinguish` event (cell + unit). Before D135 it went WET and came back as fresh fuel 30 min later, so 89–100 % of
  put-out cells burned again.
- **Pre-wetting an UNBURNED cell** is temporary: any amount of water wets it for `wet.duration_min` = 90 min 🔴 (a
  helicopter drop and a 200 L hose minute alike). Wet time by litres (D184) was tried on 2026-11-15 and rejected: it cut
  the gate's medium containment from 17 % to 10 % (`docs/audit/simv3/WATER_SMOULDER_2026-11-15.md`).
  The fade is counted on the time left, as before: once less than the last `wet.fade_fraction` × 90 = 30 min is left
  (1/3 🔴), the spread rate into it fades in linearly from 0 to full (`FireGrid.wet_fade`, same maths in the Numba
  kernel); before that nothing enters (fully wet for the first 60 min). Then it is UNBURNED again.
- **A burning cell next to a WET one** still smoulders (D1), but only while it could still reach that cell — wet time
  left + d/ROS — within its flaming time + **its fuel's smoulder allowance** (`wet.smoulder_allowance_min`, D183,
  2026-11-15): grass 10 · shrub/maquis 30 · forest 60 · village 60 min 🔴 (was the flat `max_front_wait_min` 120 for
  every fuel). Otherwise it burns out and the wetted cell holds (`_burn_out`). *Why by fuel:* light fuel (grass) has a
  flaming residence time under a minute and nothing left to smoulder on, heavy litter and duff smoulder for an hour
  (Anderson 1969 residence time order of magnitude; the numbers are ours). Worked example: a grass cell lit 2 min ago
  (flaming 2 min) next to a cell wetted for 90 min, 30 m at 10 m/min: 2 + 90 + 3 − 2 = 93 > 10 → it burns out, the
  water holds. A forest cell, flaming 20 min, next to a cell with 30 min of water left, 30 m at 2 m/min: 20 + 30 + 15 −
  20 = 45 ≤ 60 → it smoulders and lights the cell once the water fades. So a full wet band **holds** a grass or shrub
  head fire and only **delays** a forest one (`tests/test_containment.py`). The slow-front rule (Phase 1b, D67) keeps
  the flat 120 min. The per-cell allowance reaches the grid as `FireGrid(…, smoulder_min=)`, built by the env from the
  fuel category (architecture change D183).
- Embers only light UNBURNED cells (`ignite`), never BURNED or WET ones.
Measured on the 4 demo fires with the nearest baseline (`docs/audit/simv3/batch1_report_2026-11-12.md`): put-out cells
that reignite 89–100 % → 0 %; pre-wetted cells that burn later 62–94 % → 8–80 % (Chouf 84 → 20 % with D1 revised).
FIREBREAK and NONFUEL never ignite. Above 6 m/s wind, burning shrub/forest/
village cells still in their flaming time throw embers 2–5 cells downwind (they can jump firebreaks).

**Speed.** Only the fire's bounding box (+2 cells) is computed, and only the "active" (direction, target) pairs with a
burning source — about 1 in 4 — get the arithmetic, using flat indices into the full arrays. Fire only, 128 × 128 with
a large fire: ~1,090 physics steps/s with 16 directions (≥ 1,000 budget; 2026-10-18, i7-13650HX). Set
`spread.neighbours: 8` and the old 360-min cap and the engine reproduces sim-v1 bit for bit (checked).
**Optional compiled loop (D86, 2026-10-24):** with the `speed` extra installed, the accumulator part of a sub-step runs
as one Numba loop (`src/accel.py: front_update`) instead of `FireGrid._front_numpy`. It repeats the NumPy arithmetic step
by step (float32 where NumPy stays float32, float64 where NumPy promotes), so the results are identical bit for bit
(`tests/test_accel.py`, `scripts/check_accel.py`). Fire only: ~1,010 → ~1,660 steps/s. `WILDFIRE_NUMBA=0` turns it off.

## 4. Moisture — `moisture.py`
Scott & Burgan (2005) standard scenarios as five classes, dry → wet: extreme · very dry (D1L1) ·
dry (D2L2) · moderate (D3L3) · humid (D4L4). An episode samples very dry / dry / moderate; from
12:00–18:00 the class is one step drier, from 20:00–06:00 one step wetter. Grass (M_x = 12 %) stops
spreading on humid nights — as it does in reality when humidity recovers.

## Realism audit (2026-10-16) — what was checked, what is known to be off
`docs/audit/2026-10-16-realism.md`. **Directions are right:** wind from the west pushes a flat fire due east,
a bare slope pushes it uphill, and 95 % of the 60 validation fires lean within ±60° of the direction the wind
and slope factors predict (`tests/test_realism.py`, `web/tests/direction.spec.ts`). **Known limits:**
- *Strong-wind fires are too narrow* — **partly fixed by S2 (16 neighbours, 2026-10-18)**: the shape now matches
  Anderson up to L/B ≈ 3; above ~4 it is still 1.3–2.6× too narrow (table in §3). Options for the team: accept and
  report it, more directions, or a lattice correction of the off-axis ROS.
- *Villages smoulder for hours* — still open: S10 added a per-fuel cap, but no fuel can safely go below 360 min; a
  target-fuel cap would end it (proposed). The viewers draw flames only while a cell is flaming.
- *Head ROS* in grass/maquis is 1.2–2× the "10 % of wind speed" rule of thumb at 10 m/s (Cruz & Alexander 2019).

## Assumptions
All numbers with sources/confidence: [`knowledge/assumptions.md`](knowledge/assumptions.md).

## Questions the instructor may ask
1. *Why not a deterministic front-tracking model?* The spec asks for a stochastic CA; randomness gives the
   commander uncertainty to plan under, and every operational CA (Cell2Fire, Alexandridis) does this.
2. *Is ROS correct?* Within 8 % of Anderson 1982 for all used models (table above, automated test).
3. *Why does weather only enter through moisture?* Rothermel has no temperature term; temperature and
   humidity matter because they set dead-fuel moisture (decision log 2026-10-11).
4. *What makes a firebreak fail?* Only spotting (strong wind) — tested in `test_fire_sanity.py`.
5. *How fast is it?* ≥ 1,000 physics steps/s on one CPU core; see the benchmark.
6. *Why 16 directions and not more?* 16 already makes every direction spread at ≥ 95 % of its Rothermel rate and
   fixes moderate wind shapes; each extra ring of directions costs speed (16 cost ~2× before optimisation) and
   still cannot follow the 7°-wide nose of an L/B 8 ellipse. We measured and report the remaining error.
7. *Can the knight move cross a fire line?* No: it needs fuel in both cells it passes between (tested).

## Phase 5 change: the wind adjustment factor uses the 20-ft wind (D215, 2026-11-24)

The wind adjustment factor (WAF) turns the wind measured high above the ground into the wind the flames feel
("midflame"). Published WAF tables (Andrews 2012, BehavePlus) are made for the wind at 20 ft (6.1 m). Our env holds the
10-m wind, and before Phase 5 it went straight into the WAF, so surface fires ran 10–31 % faster than BehavePlus. Now
`RosTable.waf` = WAF / 1.15 (`fire.wind_adjustment_reference.wind_10m_to_20ft`), i.e. midflame = WAF × (10-m wind / 1.15),
the same conversion the crown proxy already used. Example: FM1 grass, 10-m wind 5 m/s → 20-ft wind 4.35 m/s → midflame
0.36 × 4.35 = 1.57 m/s (was 1.80 m/s).
