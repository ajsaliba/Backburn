# Python simulator v2.0.0-alpha.4: roads and crews on foot, several fires, episode format v2, water and hose fixes

**Tag:** `python-sim-v2.0.0-alpha.4` on `5628bf8` (#48) · **Date:** 2026-11-08 · **Track:** Python simulator ·
**`sim_version`:** still 1 · **`config_hash`:** `57678750f604` (W 192)

An *alpha* of sim-v2. The simulator is not frozen: the freeze is planned for about Nov 15, after Steps 2b–7 and Phase 5.
Results are told apart by `config_hash`.

## Changes since v2.0.0-alpha.3
**Phase 4d and 4e (D119, D120).** Engines drive only on the OpenStreetMap road graph and their crews work on foot. Fleet
3 helicopters · 4 engines · 0 hand crews · 3 drones. Orders persist, engines aim where the fire will be when they arrive,
and units report `WAITING`, `REFUELING` and `CAUGHT` (`vec` 169 → 208, `CONTRACT_VERSION` stays 2).

**Several fires in one episode (D121)** with per-fire tracking.

**Episode format v2 written by Python (D122).** Per-minute unit paths, crew walks, reasons, decision log, per-fire state
and the ending. Fixed start hour for the demo episodes (D126). Crews walk the last metres to the truck (D133).

**Batch 1 of the simv3 plan:**
- **Water controls the fire (D135, accepted).** A BURNING cell put out by water becomes BURNED for good and records an
  `extinguish` event. Pre-wetting lasts 90 min 🔴 and fades in over the last third 🔴. `EVENT_TYPES` gains `extinguish`;
  the format version stays 2.
- **Honest hose and crew safety (D136, proposed).** 90 m straight-line reach from the parked truck 🔴, 3 min set-up per new
  nozzle position 🔴, crew recorded at the nozzle, and 8 safety fixes.
- **Faster reset (D137, proposed).** Roads are clipped with NumPy and cached per tile. Same episode hash.

## Numbers (i7-13650HX laptop, 2026-11-08)
| Measure | Before | After |
|---|---|---|
| Env reset (profiled) | 1.33 s | 0.36 s |
| Full env, W 192, 1 worker, measured before the hose changes | 21.7 decisions/s | 31.9 decisions/s (one of two passes was 29.3) |
| Put-out cells that reignited | 89–100 % | 0 % |
| Crews caught, 4 demo fires, nearest-flames | 3 (before the last 3 safety fixes) | 0 |
| Engine sprays, Chouf | 493 (water fix only) | 81 |

Area burned with the nearest-flames baseline, in hectares:

| Fire | Before Batch 1 | Water fix only | This version | Do-nothing |
|---|---|---|---|---|
| chouf_01 | 310 | 167 | 337 | 353 |
| akkar_01 | 417 | 186 | 510, escapes at 147 min | 614, escapes at 139 min |
| bank_28 | 721 | 639 | 286, escapes at 217 min | escapes at 217 min |
| bentael_01 | 34 | 22 | 41 | 49 |

Tests on this code: 318 passed · 21 skipped · 3 xfailed · 0 failed without the optional Numba and RL extras (the
branch authors measured 325 passed · 13 skipped · 3 xfailed on `fix/hose-final`).

## Known limitations
- **Engines are about 6× weaker at direct attack.** The truck's fixed 2-cell stand-off leaves only 4 cells to spray inside
  the 90 m circle. Step 2b (engagement doctrine) addresses this; until then, results from this version undervalue engines.
- `nearest` never cuts line, and bank_28 and akkar_01 still escape with it.
- The acceptance table (`scripts/acceptance.py`) and the PPO speed test were not re-run for this alpha.
- Laptop speed drifts up to ±50 % between runs, so only interleaved runs can be compared.
- The web viewer does not draw `extinguish` or the hose yet (Batch 2).
- CI's lint step is red at this commit because of vendored third-party files only. D138 fixes that after the tag.

Reports: `docs/audit/simv3/batch1_report_2026-11-12.md`, `HANDOFF_2026-11-08.md` · decisions D119–D137 in `PROJECT.md` §16.

**Compare:** [`python-sim-v2.0.0-alpha.3...python-sim-v2.0.0-alpha.4`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.3...python-sim-v2.0.0-alpha.4)
