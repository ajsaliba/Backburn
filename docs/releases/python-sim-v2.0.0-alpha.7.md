# Python simulator v2.0.0-alpha.7: Batch 2 water fixes, true-north demos, flame length in every frame

**Tag:** `python-sim-v2.0.0-alpha.7` on bfb793c (merge of #56 into `main`) · **Date:** 2026-11-17 ·
**Track:** Python simulator · **`sim_version`:** 1 · **`config_hash`:** `37c7ea64a124` (W 192) ·
**Tagged:** 2026-11-25, after the fact (D227)

The simulator side of #56. Steps 6–7 of Batch 1 were merged into the cleaned-up `main`, together with the Batch 2
water fixes. The rest of #56 is the viewer: see [`web-viewer-v2.2.0`](web-viewer-v2.2.0.md).

## Changes since v2.0.0-alpha.6
- **Observation mode (D170):** `scenario.obs_mode` is `full` or `drone` (partial observability through the drones'
  seen mask).
- **True north for demo and live episodes (D171):** `env.reset(options={"true_north": True})` keeps the map the right
  way up. Training keeps its random turns. `scripts/check_episode.py --true-north` refuses a turned demo.
- **Flame length in every recorded frame (D172).** Episode replay checks in CI (D173).
- **Batch 2 water fixes (Charbel + Claude):**
  - **D182:** a helicopter flies to a target that changed while it was on its way.
  - **D183, architecture change:** smoulder allowance next to water, by fuel (`FireGrid(smoulder_min=…)`).
  - **D185:** the arrival / threat map counts the fade of a wet cell.
  - **D187:** engine nozzle hysteresis.
  - **D184** (wet time by litres) and **D186** (engines top a wet-line cell up to full) were tried and reverted.

## Known limits
- `sim_version` is still 1: the sim-v2 freeze planned for about Nov 15 did not happen. The next freeze is sim-v3.
- No new baseline numbers were computed for this version.

**Compare:** [`python-sim-v2.0.0-alpha.6...python-sim-v2.0.0-alpha.7`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.6...python-sim-v2.0.0-alpha.7)
