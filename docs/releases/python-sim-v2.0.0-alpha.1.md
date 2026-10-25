# Python simulator v2.0.0-alpha.1: SIM-V2 Phase 1 (16 spread directions, wind walk) · current version

**Tag:** `python-sim-v2.0.0-alpha.1` · **Date:** 2026-10-18 · **Commit:** `f58c362` (PR #11) · **Track:** Python simulator
**`sim_version`:** still 1 (the sim-v2 freeze is SIMV2_BRIEF Phase 6) · **`config_hash`:** `bbab7d2615a6`

**This is the current version of the simulator.** It is an *alpha* of sim-v2: the physics changed, but sim-v2 is not
frozen yet. Its results are told apart from sim-v1 by `config_hash`. Never mix them in one table. When the team freezes
sim-v2 with `/sim-release`, it becomes `python-sim-v2.0.0` + the marker tag `sim-v2`.

## Changes since v1.1.0
**Phase 0 and decision D59** (PR #10)
- The "wrong-way" fire on `chouf_01` seed 3 was **not a bug**: the 23° slope beat a light 2.9 m/s wind. Rothermel predicts
  11°; the measured lean was 13–18°.
- **D59 (team): Python is the only simulator.** Python does all physics, training, testing and evaluation. The Unreal
  C++ core is frozen at sim-v1 and is now for visualization only.

**Phase 1 physics** (PR #11, `77ef749`)
- **S2: 16 spread directions.** The 8 grid neighbours plus 8 knight moves (26.6° / 63.4°). A knight move needs fuel in
  both cells it passes between, so fire never jumps a 1-cell firebreak, road or wet strip. The threat map uses the same
  16 edges.
- **S9: wind walk.** The wind wanders around its sampled mean (an Ornstein–Uhlenbeck process stepped every 15 min,
  τ 60 min, σ 15° / 15 %) with its own seeded generator. The 1-h forecast is the *expected* wind.
- **S10: per-fuel smoulder cap** (mechanism only). Every fuel stays at 360 min, because shorter caps stopped ordinary
  slow fronts.
- **Speed:** behaviour-neutral NumPy rewrites. With `neighbours: 8` the code reproduces sim-v1 bit for bit.
- `scripts/diag_fire_direction.py` measures lean, L/B vs Anderson, the 16 direction rates and edge reach. A
  before/after pair is in `experiments/20261018-*_diag_fire_direction_*`.

## Before → after (2026-10-18, i7-13650HX)
| Measure | sim-v1 (8 dir.) | this version | Target |
|---|---|---|---|
| Slowest compass direction / ellipse rate | 0.59 | **0.95** (exactly 0.947; corrected 2026-10-22) | ≥ 0.80 ✅ |
| L/B vs Anderson, FM1 at 10 m/s | 2.85 | 1.71 | ±25 % ❌ (grid limit, `xfail` tests) |
| No-wind fire area / circle | 0.900 | 0.94 | ±5 % ✅ |
| Window-edge reach, validation, do-nothing | 43 % | 48 % | ≤ 20 % (Phase 2) |
| Fire only | 1,032 steps/s | 1,077–1,084 | ≥ 1,000 ✅ |
| Full env, 1 process | 78.7 dec/s | 53.9–61.1 | ≥ 50 ✅ |
| 10 workers aggregate | 393.7 dec/s | **213** | ≥ 300 ❌ |

## Known limitations
- **The 10-worker training throughput is below the 300 decisions/s budget.** It needs work before PPO training.
- Very elongated fires (L/B > 4) are still too narrow. A grid can't fix this.
- Villages can still be ringed by smouldering cells for hours (open question for the team).
- 179 tests collected. The C++ parity tests are skipped (D59).

Full report: [`docs/audit/simv2/phase1.md`](https://github.com/ajsaliba/Wildfire-Multi-Agent/blob/main/docs/audit/simv2/phase1.md) ·
decisions D59–D64 in `PROJECT.md` §16.

**Compare:** [`python-sim-v1.1.0...python-sim-v2.0.0-alpha.1`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v1.1.0...python-sim-v2.0.0-alpha.1)
