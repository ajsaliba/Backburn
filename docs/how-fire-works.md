# How the fire engine works (`src/fire/`)

**Purpose.** Spread a surface fire over a 128×128 grid of 30 m cells, one sim-minute at a time,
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
5. ROS towards each of the 8 neighbours from the ellipse: `R(θ) = R_head (1−e)/(1−e·cos θ)`, `e = √(LB²−1)/LB`.

## 3. Spread rule — `spread.py`
Each physics minute an unburned cell with burning neighbours ignites with

    p = 1 − exp(−Σ_k ROS_k · Δt / d_k)        d_k = 30 m (side) or 42.4 m (diagonal)

i.e. the spec's `1 − exp(−ROS·Δt/d)` with the "no ignition" chances of several burning neighbours
multiplied. Two numerical details make it behave like a real fire:

- **Sub-steps.** A cell can only pass fire once per update, so a 60 m/min grass fire would be capped
  at 30 m/min. The minute is split into up to 6 sub-steps so that ROS·Δt/d ≤ 0.5.
- **Residence time = flaming time + crossing time.** A cell stays BURNING for the spec's flaming time
  (grass 2 · shrub 8 · forest 20 min) **plus** the time the front needs to cross 30 m at the cell's mean
  ROS (capped at 60 min). Without it, slow fires die out by bad luck (implementation decision D2).

Other rules: WET cells can't ignite for k = 30 min then dry back to UNBURNED; water on a BURNING cell
puts it out (→ WET); FIREBREAK and NONFUEL never ignite; **spotting** — above 6 m/s wind, each burning
shrub/forest/village cell throws an ember with a small probability per minute, landing 2–5 cells
downwind with sideways scatter; embers can jump firebreaks.

Only the bounding box of the fire (+1 cell) is computed: 1,100 physics steps/s on 128×128 with a
large fire (`scripts/benchmark.py`).

## 4. Moisture — `moisture.py`
Scott & Burgan (2005) standard scenarios as five classes, dry → wet: extreme · very dry (D1L1) ·
dry (D2L2) · moderate (D3L3) · humid (D4L4). An episode samples very dry / dry / moderate; from
12:00–18:00 the class is one step drier, from 20:00–06:00 one step wetter. Grass (M_x = 12 %) stops
spreading on humid nights — as it does in reality when humidity recovers.

## Realism audit (2026-10-16) — what was checked, what is known to be off
`docs/audit/2026-10-16-realism.md`. **Directions are right:** wind from the west pushes a flat fire due east,
a bare slope pushes it uphill, and 95 % of the 60 validation fires lean within ±60° of the direction the wind
and slope factors predict (`tests/test_realism.py`, `web/tests/direction.spec.ts`). **Known limits:**
- *Strong-wind fires are too narrow.* A fire can only leave a cell along 0°, 45° or 90° of its head direction,
  but a wind-driven ellipse (L/B up to 8) is widest only ~7° off its axis. Sideways growth is then at most
  R(45°)·sin 45° ≈ 1.3 m/min instead of ≈ 4.5 m/min for FM4 at 10 m/s: about 3× too narrow. Proposed fix (B7,
  needs the team): 16 neighbours (knight's moves at 26.6°) and/or the FBP length-to-breadth.
- *Villages smoulder for hours.* FM8 villages spread at < 1 m/min; the burn-out rule keeps the cells around them
  BURNING (smouldering) until that slow front arrives (open question D17: a per-fuel smoulder cap).
- *Head ROS* in grass/maquis is 1.2–2× the "10 % of wind speed" rule of thumb at 10 m/s (Cruz & Alexander 2019).

## Assumptions
All numbers with sources/confidence: [`knowledge/assumptions.md`](knowledge/assumptions.md).

## C++ / Unreal Engine mirror

The same fire physics also exists in C++ for the Unreal Engine 5.8 simulator: `WfFirePhysics.cpp` (Rothermel, ROS table, directional ROS, moisture, slope) and `WfFireGrid.cpp` (spread, burn-out, water, spotting) (under `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core`).
**Frozen at sim-v1 (decision 2026-10-18, D59): Python changes are no longer ported there and the parity test is skipped.**
It is a line-for-line port and `tests/test_ue_core.py` checks that whole episodes match the Python version cell by
cell. **A change here must be made there too** (then `uv run python scripts/build_ue_core.py --test` and
`uv run pytest tests/test_ue_core.py -q`). How it works: [`how-unreal-works.md`](how-unreal-works.md); how to run
it in Unreal: [`../unreal/README.md`](../unreal/README.md).

## Questions the instructor may ask
1. *Why not a deterministic front-tracking model?* The spec asks for a stochastic CA; randomness gives the
   commander uncertainty to plan under, and every operational CA (Cell2Fire, Alexandridis) does this.
2. *Is ROS correct?* Within 8 % of Anderson 1982 for all used models (table above, automated test).
3. *Why does weather only enter through moisture?* Rothermel has no temperature term; temperature and
   humidity matter because they set dead-fuel moisture (decision log 2026-10-11).
4. *What makes a firebreak fail?* Only spotting (strong wind) — tested in `test_fire_sanity.py`.
5. *How fast is it?* ≥ 1,000 physics steps/s on one CPU core; see the benchmark.
