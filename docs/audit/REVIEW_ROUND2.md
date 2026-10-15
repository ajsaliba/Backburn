# Review of the round-2 progress report (2026-10-15)

**From:** Charbel + claude.ai review chat · **For:** Claude Code · **Covers:** `docs/audit/2026-10-15-progress-report.md`

**Overall:** good work. The physics now matches the published model. The claims I could check on paper hold, and the evidence
is solid (tests, exact before/after comparisons, reviewer loop). There's one modelling change to make before `sim-v1`
(wet cells, D1 below). Everything else is accepted. **Numba approved**, with conditions.

## Decisions
| # | Topic | Decision |
|---|---|---|
| D1 | **Wet cells** | Change it. Water should **delay** a fire, not stop it permanently. Today the burning cell next to a wet line burns out before the wet expires, so a helicopter water line becomes a permanent barrier. Real crews use water to cool and slow the fire; the line that holds is cut by crews (LINE). Left as is, the agent will learn to paint unrealistic water lines and crews become pointless. **Rule:** a BURNING cell does not burn out while any neighbour is WET (it smoulders). The WET cell's progress stays at 0 until the wet expires, then builds again from 0. So water buys time ≈ wet remaining + d/ROS. The hard cap (flaming + 360 min) still applies. Keep 30 min (🔴, sensitivity 15/45). FIREBREAK stays the permanent barrier (spotting can still jump it). Re-measure the D4 effect on nearest-flames after this change. |
| D2 | **Crown factor** | Keep the published rule (3.34 × FM10 at 0.4·U20). The "3–4×" in the brief was **our error**: 3.34× is relative to FM10 at that wind, not to the sheltered surface run, so ≈ 8× the sheltered surface fire is correct. Fix the test text and comment. |
| D3 | **Water amounts (D4)** | Keep 350 / 700 effective L (≈ 0.39 / 0.78 L/m² ≈ USFS coverage levels 1 and 2) for v1. Note that Lebanese pine with a maquis understory is closer to coverage level 3–4, so ours is the optimistic end. Flag 🔴 and add a sensitivity run at 1,050 / 1,400 L. Verify the coverage-level table against the USFS aerial drop guides and cite it in `assumptions.md`. |
| D4 | **Smaller proposed rows** | **Accept all** and log them as ✅ team in §16: per-direction progress, the burn-out rule (as amended by D1), fuel from land cover at load, helicopter turnout 5–10 min, the Ehden centre + cedar box (approximate; stays as frozen, documented as approximate), the Lebanon polygon, the scenario-set details, and "old seeds no longer replay old episodes" (regenerate the sample runs in Phase 6). |
| D5 | **Speed** | **Option A, Numba, approved** for the spread sub-step only, under the conditions below. Commit the 3 verified speed-ups first as their own commit. |

## Answers to the 9 claims (report §11)
1. **Octagon area: correct.** The 8-neighbour octile-distance ball is a regular octagon with circumradius R, so area 2√2R² = 0.9003πR².
   For the report, though, the *physical* target is a circle: say that the grid gives a ~10 % smaller no-wind area and fronts up to ~7.6 % slower at
   22.5° off-axis (apothem = R·cos 22.5°), and that the per-cell noise smooths this. Log it as limitation **L2 (grid anisotropy)**.
2. **Per-direction max = minimum travel time on the graph: correct** for static ROS, and the lead carry-over removes the sub-step
   rounding. With ROS changing over time, the accumulator integrates ∫ROS dt / d along each edge, which is *better* than static MTT.
   One small bias: ROS is taken at the **target** cell only. At fuel edges (grass → forest) the slowdown starts half a cell early.
   The exact fix is travel time = d/2·(1/ROS_src + 1/ROS_tgt). **Don't change it now**; record it in L2.
3. **Courant: correct.** 120 / (0.5 × 30) = 8, and using 30 m (not 42.4 m) is the conservative choice. **But test one thing:** with the lead
   carry-over, Courant 1.0 may already keep the accuracy. Run the planar, octagon and slow-front tests at Courant 1.0. If every error
   stays ≤ 3 %, adopt it (about half the sub-steps, a free ~2× on top of Numba) and log a §16 row. If not, keep 0.5. Decide from the measurement, not by assumption.
4. **Crown numbers: correct reading.** Rothermel (1991): active crown ROS = 3.34 × FM10 ROS with the midflame wind = 0.4 × 20-ft wind, and
   U20 = U10 / 1.15. 27.7 m/min at U10 = 10 m/s is plausible for a crown run.
5. **Reward scale: sensible.** Returns are roughly in [−80, 0], and SB3 PPO normalizes advantages by default. γ = 0.99 over ≤ 72 decisions is fine.
   Keep `VecNormalize(norm_reward=True)` only as a fallback, if the value loss turns out unstable in W3. A trapped crew is rare (auto-retreat), so this
   penalty will rarely be seen; that's acceptable, because the script enforces crew safety anyway.
6. **Truncation: correct**, because the 6 h limit is a training convenience and the real fire keeps going (Pardo et al., 2018, "Time Limits in RL").
   This holds on one condition, so add two tests: (a) the observation contains **no elapsed-episode-time or time-remaining feature** (time of day and minutes to dark
   are fine, since they're real-world quantities); (b) after `DummyVecEnv`, the 6 h step has `info["TimeLimit.truncated"] == True`, so SB3's
   `collect_rollouts` actually bootstraps.
7. **∞ weights: equivalent.** Dijkstra never improves a distance through an ∞ edge and never pushes such a node onto the heap, so distances and
   predecessors match edge removal. **Real risk:** NaN weights (`0 × inf`). Build the weights with `np.where`, never by multiplying, and add
   `assert not np.isnan(weights).any()` in debug/tests.
8. **Hold-out: enough for "unseen locations in Lebanon"**, with no shared pixels. It does not support "unseen landscape types", since similar biomes appear
   in training. Word the claim that way. There are only **2 test regions**, so report the results **per region** too, because the CI over 60
   scenarios understates between-region variance.
9. **Water figures:** see D3.

## Numba conditions
1. First check that Numba supports **NumPy 2.4.x**. If it doesn't, **stop and ask**; don't silently downgrade NumPy or re-lock.
2. `@njit(cache=True, fastmath=False)`, loops in a fixed order, float32 arithmetic matching the NumPy reference.
3. Keep the NumPy path as the reference behind `fire.engine: numpy | numba` (default numba) and add an equality test.
   Aim for bit-identical. If that's impossible, require identical cell states and ignition times within 1e-6 min, and explain why.
4. Benchmarks exclude the first-call compile. Check that the cache works with `SubprocVecEnv` on Windows (spawn).
5. Log a `proposed` §16 row (new dependency, justified by the benchmark, as `CLAUDE.md` allows). Then measure the **10-worker aggregate**
   (budget ≥ 300 decisions/s).

## Order of work
1. Commit speed-ups 1–3 (separate commit).
2. D1 wet-cell rule + tests + re-measure the D4 effect.
3. The Courant 1.0 trial (claim 3).
4. Numba (conditions above).
5. Truncation and NaN tests (claims 6–7).
6. Crown test text (D2), L2 limitation, §16 rows (D4), coverage-level citation (D3).
7. Continue Phase 6 → tag `sim-v1` → Phases 7–9 → Phase 10 (**rule baselines 4–5 only**) → environment completion report → **STOP and wait**.
   No learning algorithms in this round (no abstract MDP, value iteration, Q-learning or PPO training). They come in a later brief.

## Charbel will
- Push `work` and the tag himself: `git push -u origin work` then `git push origin test-set-v1` (later also `sim-v1`).
- Restart Claude Code before Phase 7 (`uv` on PATH, Playwright MCP loads).
