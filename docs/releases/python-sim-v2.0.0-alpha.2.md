# Python simulator v2.0.0-alpha.2: SIM-V2 Phases 1b, S and 2 (contract v2, escape, smoulder rule)

**Tag:** `python-sim-v2.0.0-alpha.2` (on `146bb02`, the merge of PR #19; created 2026-10-25 with team OK, pushed only after a separate OK) ·
**Date:** 2026-10-22 · **Track:** Python simulator · **`sim_version`:** still 1 · **`config_hash`:** `adeb891a7c70` (W 128)

An *alpha* of sim-v2: physics and the contract changed, sim-v2 is not frozen. Results are told apart by `config_hash`.

## Changes since v2.0.0-alpha.1
**Phase 1b** (physics close-out, 2026-10-21/22)
- **Target-fuel smoulder rule (D67):** a front keeps its source burning only if it arrives at most X = 120 min after the
  source's flaming time. Cells still burning at 6 h −63 %; burned area −4 %. Side effect accepted (L5).
- **Training mix = validation mix (D69):** second fire (32 %) and wind shift (18 %) at the frozen sets' rates; start hours
  1/3 in 07–16.
- **Crown spotting range (D70):** crown cells throw embers up to 20 cells (600 m).
- float32 directional ROS (behaviour-neutral speed-up).

**Phase S** (PPO smoke test, D71): MaskablePPO end to end with `GridVecExtractor`; 0 masked actions, checkpoint reload
identical, validation evaluation next to baselines 1–3. A pipeline check, not a result.

**Phase 2** (contract v2, D72–D77)
- **Contract v2:** physics window W × W from `scenario.window.cells` (128 here); agent grid W/2 pooled 2 × 2; 8 × 8
  sectors of W/8. The web viewer and the C++ core stay at v1.
- **Escape (D74):** a burning window-border cell ends the episode (`terminated`, `info["escaped"]`, C_escape 10,000
  placeholder). Escape rate is a main metric.
- Validation tiles rebuilt at 384² around the same centres (D73); second fires keep 20 cells from the border (D76).
- Speed switches (D77): compact observations, 4 learner threads, 14 workers, n_steps 512.
- `scripts/acceptance.py` + `docs/audit/simv2/ACCEPTANCE.md` (D78).

## Numbers (i7-13650HX + RTX 4050)
| Measure | alpha.1 | this version (W 128) | W 192 (same code) |
|---|---|---|---|
| Slowest compass direction / ellipse rate | 0.947 | 0.947 | 0.947 |
| Do-nothing / nearest-flames escape, validation | – | 53 % / 47 % | 40 % / 33 % |
| Full env, 1 process | 53.9–61.1 dec/s | 69.0–71.4 | 31.5–41.8 |
| PPO training incl. learning (smoke test) | – | 130.8–136.3 | 74.9–83.5 |
| Tests | 179 collected | 202 (186 / 13 skipped / 3 xfail) | |

Acceptance runs: W 192 2026-10-22 9 PASS / 5 FAIL · W 128 2026-10-24 9 PASS / 5 FAIL (`ACCEPTANCE.md`).

## Known limitations
- Training throughput is below the 300 decisions/s target (team set a lower budget at W 192 on 2026-10-24, D89).
- Every direction 0.947 and L/B 1.28 (FM4 5 m/s) are grid limits (accepted exceptions since 2026-10-24).
- The training mix escapes more often than validation (63 % vs 40 % at W 192): Phase 5.
- The frozen test set replays only at W 128 (256² test tiles).

Reports: `docs/audit/simv2/phase1b.md`, `phaseS.md`, `phase2.md` · decisions D67–D78 in `PROJECT.md` §16.

**Compare:** [`python-sim-v2.0.0-alpha.1...python-sim-v2.0.0-alpha.2`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.1...python-sim-v2.0.0-alpha.2)
