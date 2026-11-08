# Python simulator v2.0.0-alpha.5: engagement doctrine, flame length, hand crews on the roads

**Tag:** `python-sim-v2.0.0-alpha.5` on the merge commit of the PR that adds this file · **Date:** 2026-11-08 ·
**Track:** Python simulator · **`sim_version`:** still 1 · **`config_hash`:** `b6fb7887086c` (W 192)

An *alpha* of sim-v2. The simulator is not frozen: the freeze is planned for about Nov 15, after Steps 3–7 and Phase 5.
Results are told apart by `config_hash`.

## Changes since v2.0.0-alpha.4
**Engagement doctrine (D139, proposed, #49).** The fire model now computes a per-cell fireline intensity and flame length
(Byram 1959). The unit scripts read them; spread is unchanged. All numbers are 🔴 in `configs/units.yaml`:
- direct attack only on flames under 2.4 m (engines, helicopters) or 1.2 m (hand crews);
- truck stand-off of max(1 cell, 4 × the longest flame within 3 cells), replacing the fixed 2 cells for parking;
- park only with an open road out, hose reach 120 m (was 90), roadside-only hose work at wind of 6 m/s or more;
- safety rules for a truck and its crew when the fire closes in.

**Fleet 3 · 4 · 3 · 3 (D140, proposed, #49).** Three hand crews fill the slots D103 left empty. A hand crew's transport drives
on the roads and the crew walks in and cuts line, with no tank. Modes LINE, RETREAT, HOLD. The observation and action
shapes do not change.

`info` gains `flame_length_max_m` and `fireline_intensity_max_kW_m`. The episode format does not change.

## Numbers (i7-13650HX laptop, 2026-11-08; `batch1_report_2026-11-12.md` §8)
Area burned with the nearest-flames baseline, in hectares, with engine sprays, cells put out and crews caught:

| Fire | alpha.4 | This version, same fires (3·4·0·3) | This version, new fleet (3·4·3·3) | Do-nothing ha (old / new fleet) |
|---|---|---|---|---|
| chouf_01 | 336.9 · 81 · 7 · 0 | 339.6 · 155 · 52 · 0 | 329.1 · 152 · 38 · 0 | 352.5 / 352.5 |
| akkar_01 | 510.2 · 29 · 1 · 0 | 618.1 · 12 · 0 · 0 | 572.8 · 13 · 0 · 0 | 614.4 / 741.9 |
| bank_28 | 285.6 · 49 · 2 · 0 | 282.4 · 63 · 13 · 0 | 284.1 · 76 · 6 · 0 | 290.6 / 290.6 |
| bentael_01 | 40.9 · 67 · 4 · 0 | 35.1 · 114 · 16 · 0 | 31.9 · 94 · 11 · 0 | 48.5 / 49.1 |

| Nearest flames, first 30 validation scenarios | Fleet | Crews caught | Mean burned |
|---|---|---|---|
| before #49 (`3462c00`) | 3·4·0·3 | 4 | 104.3 ha |
| this version | 3·4·3·3 | 7 (5 engine, 2 hand crew) | 103.4 ha |

Flame length is within 7 % of Anderson (1982) on all 7 fuel models. The full env is about 18 % slower than before #49 in
interleaved runs, inside the 20 % limit, with 3 more units.

## Known limitations
- **Crews caught are 0 on the 4 demo fires, not on every fire.** Per crew sent the rate is the same as before, 3.3 %, mostly in
  high wind.
- `nearest` still never anchors or cuts line, so burned area barely moves except on Bentael. Akkar got worse on the same fires
  (510 → 618 ha) because its wind is above the roadside limit.
- The ≥ 30 decisions/s budget was not shown: the laptop was throttled that day. Measure it again with Step 7.
- A fleet's turnout draws come from the scenario's random stream, so Akkar and Bentael get slightly different fires than with
  3 · 4 · 0 · 3.
- D139 and D140 are proposed; D140 replaces the fleet the team chose in D103.
- The acceptance table (`scripts/acceptance.py`) and the PPO speed test were not re-run for this alpha.

Reports: `docs/audit/simv3/batch1_report_2026-11-12.md` §8 · decisions D139, D140 in `PROJECT.md` §16.

**Compare:** [`python-sim-v2.0.0-alpha.4...python-sim-v2.0.0-alpha.5`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.4...python-sim-v2.0.0-alpha.5)
