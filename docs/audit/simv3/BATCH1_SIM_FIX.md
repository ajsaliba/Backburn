# Batch 1: simulator fixes (physics + units + data stream) · Nov 9–12

**From:** Charbel + claude.ai planner · **For:** Claude Code · **Base:** `main` 92bf81f
**Read first:** `docs/audit/realism_check_2026-11-08.md`, `PROJECT.md` §5 and §16, `CLAUDE.md`.

## Rules
- One branch per step (names below). Commit locally. **Do not push** until Charbel says OK. PRs merge with "Create a merge commit".
- Every new number is set in a config file, with a 🔴 and a source or "assumption" in `docs/assumptions.md`.
- Don't change the observation or action spaces. If the episode format has to change, bump the version on both sides (Python and viewer) and ask first.
- Run the `physics-acceptance` skill before and after the physics steps, and put the before/after table in the report.
- Plain, short language in docs and in the report.

## Step 0: push the docs branch
- Push `docs/realism-plan-2026-11-08` (0e9b3a4) and open a PR. Log D134 (vendored skills) as ✅ team in §16.

## Step 1: water fix, so water really controls the fire (`fix/water-control`)
The goal is a fire that is realistic but controllable: once we put a cell out or wet it, the fire must not spread through it.
1. **Put-out cell → BURNED, permanently.** A BURNING cell that gets `water_applied ≥ extinguish_L[fuel]` becomes `BURNED`. Its fuel counts as used up and it can never ignite again. Keep a flag/event `extinguished` so the viewer and the metrics can tell it apart from a cell that burned out. Remove the old put-out → WET → UNBURNED path.
   *Decision 2026-11-08 (Charbel):* the flag is a new event type `extinguish`, appended to `EVENT_TYPES` (contract
   v2 amendment, no format bump, like `escape`). **Implication:** the viewer must be fixed to read it (logged in
   `BATCH2_VIEWER.md`, "Note from Batch 1").
2. **Wetting an UNBURNED cell is temporary but stronger.**
   - `wet_minutes` = 90 🔴 (sensitivity 45/135).
   - The ignition chance fades in linearly over the last third: no ignition while fully wet, then normal chance at the end.
   - Keep the D1 smoulder rule (a burning cell next to a WET cell doesn't burn out while it waits).
3. **Spotting:** an ember landing on a BURNED or currently WET cell does nothing.
4. **Report:** the share of wetted cells that burn later, and the share of put-out cells that reignite (must be 0), before and after.

## Step 2: hose reach + crew realism (`fix/hose-reach`)
- Hose reach = 1 cell (30 m) 🔴 from the crew's own cell (it was 3 cells, 90–127 m). Config value.
- The crew must stand on a passable, non-burning cell next to the target. Check that the CAUGHT and retreat rules still fire.

## Step 3: baseline 4 `line_ahead` (`feat/baseline-line-ahead`)
- This is not a new action. It's a rule policy that uses the existing **LINE** mode: it sends crews to cut a firebreak ahead of the head fire (downwind, upslope), at the distance the threat/arrival map says they can finish before the fire arrives (plus a safety margin 🔴). Helicopters put out or wet the flanks next to the line.
- Same interface as the other baselines. It is also the teacher for the BC warm start.
- Report its results next to do-nothing and nearest-flames (≥ 30 seeds on the val tile).

## Step 4: control tests (`test/containment`): the core check that water and lines hold
Add these to the acceptance suite, with noise off unless stated:
1. **Put-out holds:** extinguish every cell of a small fire. The fire is out, and burned area doesn't change for the next 6 h.
2. **No reignition:** across 50 seeded episodes with water, 0 put-out cells ever turn BURNING again.
3. **Wet band delays:** a wet band ahead of a head fire stops it for ≥ `wet_minutes − 10 %`. After that it may cross, and the test prints by how much.
4. **Line holds:** a complete LINE ring around a fire with no spotting: it doesn't escape and burned area is bounded by the ring. With spotting on, report the escape rate (expected small, not 0).
5. **Water + line together** (the realistic tactic): crews cut a line, helicopters put out the flanks. The fire is contained before the 6 h end in ≥ X % of seeds. Print X; don't tune to pass.
6. **No hidden spread:** at every step, a cell only becomes BURNING if a neighbour within reach was BURNING (or an ember landed). Check this on 20 episodes.

## Step 5: station-in-fire fix + scenario sanity (`fix/scenario-station`)
- No ignition inside the ignition-free zone (🔴 radius) around a crew station, helibase or dip site. Re-sample if it does.
- Check that every scenario has at least one reachable road path from a station to the fire area. If not, log it and re-sample.

## Step 6: data stream: recorded and live must match (`fix/episode-checker`)
- **Episode checker** script (`python -m src.tools.check_episode <file>`), run in CI on the sample episodes. It must check:
  - the header has the tile id, real-north orientation (rotation/mirror flags), window, scale, real-time minutes per frame, contract + format version;
  - every unit at every frame has position, status, order, target, water/fuel and a reason code, and its path is continuous (no jumps bigger than its max speed);
  - the frame fire diffs replay to the same final grid as the sim;
  - every drop/spray event names its exact cell and litres, and there's a matching cell change;
  - the ending (escape / contained / 6 h) matches the sim.
- **Live = replay:** run the same seed in live mode and record it. The two streams must be identical frame by frame. Add a test.
- **Demo episodes:** record the demo set with map rotation/mirroring **off**, true north up.
- **Speed label data:** put `sim_minutes_per_frame` in the header so the viewer shows honest speeds.

## Step 7: quick learnability check (no long training)
- 30–60 min MaskablePPO smoke run on the training tiles. Is the reward going up, and does the agent beat do-nothing? Report only; no tuning.
- Determinism: same seed → same episode file (hash).
- Speed: steps/sec before and after Batch 1 (it must not drop more than 20 %).

## Not in this batch (scheduled later)
- **Phase 5** (escape rule k cells ≥ 10 min, scaled escape penalty, average-day weather, loophole tests): Nov 13–14, after Batch 1 merges.
- **Sim freeze** `sim-v2`: ~Nov 15. Training Nov 16–29. Demo Dec 3.
- Drones (4f): after the demo, unless there's time left.

## Report back (one file: `docs/audit/batch1_report_2026-11-12.md`)
- A table: each step → done / partly / not done, with the branch, commit and test names.
- The physics-acceptance table before/after.
- The water numbers (Step 1.4), the control-test results (Step 4), the baseline table (Step 3), the smoke-run curve (Step 7).
- Every new 🔴 number with its config path.
- Anything you think is still unrealistic, honestly.
