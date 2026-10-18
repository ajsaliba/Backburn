---
name: physics-acceptance
description: Write and run the standard acceptance tests that prove the wildfire physics is realistic — planar-front speed, no-wind shape, every-direction spread, fire shape vs the Anderson (1983) ellipse, wind/slope direction, crown ratio, caps, water/firebreak, sensors. Use whenever a physics or sensor feature is added or changed, when someone doubts the fire's speed, shape or direction, and before tagging a simulator version.
---

# Physics acceptance tests

Tests live in `tests/test_spread_physics.py` (spread/shape), `tests/test_fire_sanity.py` (§15 sanity),
`tests/test_rothermel.py` (equations), `tests/test_realism.py` (direction conventions). Helpers: `tests/fire_helpers.py`,
`src/eval/realism.py` (lean angle, wind/slope factors, replay from recorded frames).

## Rules
1. **Isolate the effect:** a synthetic uniform map (`map_source="synthetic"` or the helper grid), one fuel model, set
   moisture, per-cell ROS noise σ = 0 and spotting off, unless the test is *about* noise or spotting.
2. **Compare with the published model, not with the old code.** The expected value is computed from Rothermel /
   Anderson inside the test (or taken from `RosTable`), never copied from a previous run.
3. **Assert with numbers in the message:** `assert abs(err) < tol, f"head {measured:.2f} vs {expected:.2f} m/min"`.
4. **Tolerances are fixed and justified** in a comment. Never loosen one to make a test pass without a §16 row.
5. Long tests get `@pytest.mark.slow`. Every physics feature ships with at least one acceptance test.
6. Measure from **recorded frames** when the claim is about what the viewer shows (direction, islands).
7. Report the measured numbers in the PR and in `docs/log/WORKLOG.md` with date + machine.

## The standard set (sim-v2 targets)
| Test | Setup | Pass when |
|---|---|---|
| Planar front head/back | line ignition, FM1/FM4/FM10 × wind 0/4/8/12 m/s, flat | head and back speed within ±5 % of Rothermel |
| No-wind shape | point ignition, flat, no wind | area vs the grid's reference polygon (16-gon for 16 neighbours) within ±3 %; vs πR² reported |
| **Every direction spreads** | point ignition, wind 2/5/10 m/s, flat | the front advances in all 16 directions at ≥ 80 % of the ellipse rate for that direction (backing and flanking included) |
| **Shape vs Anderson L/B** | point ignition, FM1 + FM4, wind 2/5/10 m/s, 60 min | burned length/width within ±25 % of L/B = 0.936 e^(0.2566 U) + 0.461 e^(−0.1548 U) − 0.397 (U = midflame mph, capped as in code) |
| Direction, wind only | flat, 10 m/s **from** W | lean 90° ± 15° (east), data **and** screen |
| Direction, slope only | no wind, 15° slope rising NE | lean 45° ± 15° |
| Wind vs slope | light wind against a slope | lean follows the larger of φw and φs (report both) |
| Slow fronts don't stall | FM8 village, FM10 no wind | front keeps advancing for 60 min |
| Crown proxy | conifer, very dry, U10 10 m/s | head = 3.34 × FM10 at 0.4·U20 (27.7 m/min) |
| Caps | extreme slope + wind | no ROS > 120 m/min; sub-steps ≤ limit |
| Water / firebreak | wet ring / firebreak ring | wet delays by wet time + d/ROS (±2 min); firebreak stops (spotting off) |
| Smoulder cap | per fuel | a cell stops burning after its fuel's cap |
| Sensors (sensed mode) | drone over a burning cell | revealed within 1 minute; an unseen cell is never shown |

## Then
Run the whole suite (`test-runner`), and if this closes a realism item, re-run `/realism-audit`. There is no C++ port step:
`WildfireCore` is frozen at sim-v1 (decision 2026-10-18, §16 D59).
