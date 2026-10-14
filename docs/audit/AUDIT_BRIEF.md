# AUDIT BRIEF — Wildfire Containment RL (for Claude Code)

**Date:** 2026-10-14 · **Requested by:** Charbel (role A/B: see tracker) · **Repo:** `Wildfire-Multi-Agent`

## Goal
Verify, **without rewriting**, that the code matches the spec, runs on this Windows laptop, and is
correct (logic, units, equations, visuals). Produce one report the team and the claude.ai chat can review
**before any new code is written**. You are a reviewer this round, not a builder.

## Ground rules
1. Work on a new branch: `chore/audit-2026-10-14`. Never commit to `main`. One commit per item.
2. **Allowed edits in this pass (only these):**
   - a. Replace repo-root `PROJECT.md` and `CLAUDE.md` with the versions Charbel provides (2026-10-14).
   - b. Align nested docs/tooling to them: nested `CLAUDE.md` files, `.claude/skills/*`, `.claude/agents/*`,
     `docs/knowledge/*`, README. Fix stale references (non-existent files such as `src/fire/fuel_models.py`,
     `src/experiments.py`, `tests/test_recorder.py`), the perf budget (per-env ≥ 50 decisions/s replaces 80),
     and the FM10 number (≈ 7.9 ch/h at Anderson reference conditions, not 11).
   - c. `configs/reward.yaml`: set V_norm 1000, C_crew 5000, c_fly 1 per heli-minute, B_out 500 **only if**
     the reward code already implements the `PROJECT.md` §5.6 formula. If it doesn't, change nothing and report.
   - d. Older `PROJECT.md` / `CLAUDE.md` copies **outside** the repo: rename to `OLD_PROJECT.md` /
     `OLD_CLAUDE.md` (don't delete), so nobody edits them by mistake.
3. **Not allowed:** changing `src/` logic, tests, `web/src` code, the contract, or the test set. If you find a
   bug, write it in the report with file:line, evidence and a proposed fix. Don't fix it.
4. **Running code:** install dependencies, run the test suite, and run short smoke checks (benchmark ≤ 2 min,
   one sample episode, viewer dev server + production build). **No training.** Ask before anything that takes
   more than 5 minutes.
5. Every claim in the report cites evidence: `file:line`, a test name, a command + its output, or a number you
   measured (with date + machine). If you didn't verify something, say "not verified" instead of guessing.
6. Use the repo's subagents where they fit: `test-runner`, `physics-reviewer`, `contract-guardian`,
   `module-explainer`.

## Phase 0: Read
- `CLAUDE.md` (new version), then `PROJECT.md` §5 (whole), §7, §10, §11, §15, §16 in full.
  This audit needs them all.
- `docs/knowledge/README.md`, `docs/knowledge/assumptions.md`, `docs/knowledge/implementation-decisions.md`.

## Phase 1: Setup on this laptop (Windows · i7-13650HX · RTX 4050 · 16 GB)
- Python 3.14 is installed; the project pins 3.11. Use `uv` (install it if missing) and `uv python install 3.11`.
- `uv sync`, then `uv sync --extra gis`, then `uv sync --extra rl`. Record every failure (e.g. rasterio/GDAL wheels).
- Check PyTorch sees the GPU: `uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"`.
  If it's the CPU build, report the exact install command needed for the CUDA build. Don't change the lockfile without asking.
- Web: Node LTS present? `npm ci` and `npm run build` in `web/`. Record warnings and errors.
- `gh` CLI missing: note it only. Not required.
- Output: a table `component | command | result | fix needed`.

## Phase 2: Tests and smoke runs
- `uv run pytest -q` through `test-runner`. README says 47 tests: report passed / failed / skipped and any mismatch.
- `scripts/benchmark.py`: fire-only physics steps/s and full-env decisions/s (single process). If quick, also
  aggregate decisions/s with ~10 `SubprocVecEnv` workers (budget ≥ 300).
- Generate one sample episode and load it in the viewer (`npm run dev`).

## Phase 3: Engine review (read the code; check the math)
For each item: **OK / Issue / Not verified**, with evidence.
1. **Rothermel (1972):** reaction intensity, propagating flux ratio ξ, wind factor φw = C·(β/β_op)^(−E)·U^B,
   slope factor φs = 5.275·β^(−0.3)·tan²θ, moisture damping η_M and mineral damping η_s, heat sink, final
   R = I_R·ξ·(1+φw+φs)/(ρ_b·ε·Q_ig). Check **units** end to end (Rothermel uses ft, lb, Btu, min;
   1 ch/h = 0.3353 m/min; FM10 7.9 ch/h ≈ 2.65 m/min). Check the max-wind limit.
2. **Wind height:** is the sampled 10-m wind converted to midflame wind (wind adjustment factor)? Which value, where?
3. **Direction:** how ROS varies with direction (ellipse or cosine model). Backing ROS ≪ head ROS? Flanks sensible?
   Slope component uses upslope vs spread direction correctly (sign, aspect)?
4. **Spread rule** `p = 1 − exp(−ROS·Δt/d)`, with d = 30 m orthogonal and 42.4 m diagonal.
   **Key check:** with 1-min steps and 30-m cells, the CA can move at most one cell per step (≈ 30–42 m/min).
   Fast grass fires under strong wind can exceed that. Is there sub-stepping or a cap, and how often is it hit?
   Report the max ROS in the table and the fraction of cases above 30 m/min.
5. Moisture scenarios + daily cycle: mapping matches §5.3? Night slower, afternoon faster (test exists?).
6. Burn duration per fuel; BURNING → BURNED; WET timer _k_; FIREBREAK; NONFUEL; village cells burnable (D6) with low spread.
7. Spotting: distance, probability, wind dependence; can jump firebreaks.
8. Crown-fire proxy: not implemented yet (accepted for W3). Just confirm it's absent and where it would plug in.
9. **Threat map:** algorithm (Dijkstra / fast marching on directional ROS?), correctness on a simple case, cost per decision.
10. **Map variation:** when the map is rotated or flipped, are wind direction **and** slope/aspect transformed
    consistently? Is slope recomputed after terrain warp? Seeded?
11. **Real tile orientation:** north up, no mirroring. For a coastal Chouf/Damour tile, the sea must be on the **west**.
    Check pixel orientation from DEM to array to viewer.
12. **Units:** travel times, helicopter refill cycle (2·d/v + fill + drop), fuel endurance + refuel, night grounding,
    crew LINE rate (NWCG chains/h converted to cells/min), crew ATTACK water use (≈ 200 L/cell) and tank refill,
    crew auto-retreat, drone slots masked in v1.
13. **Reward:** matches the new §5.6 formula exactly? Value units, single V_norm? Do-nothing episode return now ≈ −79?
14. **Termination vs truncation:** at the 6 h limit with fire burning, `truncated=True, terminated=False`.
    `terminated=True` only when nothing burns. (PPO bootstrapping depends on this.)
15. **Observation:** 14 channels in contract order, float32, normalized ranges; `vec` dimension = `VEC_DIM`;
    action `nvec` = `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]`; action masks correct (night DROP masked, drone slots masked).
16. **Determinism:** same seed gives an identical episode (test exists). Any unseeded randomness?
17. **Recorder:** output matches §10.2 (positions in meters, sparse diffs, cell index = row·128 + col, `contract_version`).
18. **Baselines 1–3:** do they use the same interface and masks as the agent?

## Phase 4: Viewer review
1. `web/src/contract.ts` matches `src/contract.py` (version, enums, channel indices, modes).
2. Coordinates: meters → world units, axis convention, row/col orientation. Same north-up check as Phase 3.11.
   Is vertical exaggeration applied and labeled?
3. Fire states and colors match §9. Units interpolate smoothly. Drop events shown.
4. **Performance:** FPS on the sample episode (Chrome DevTools or r3f-perf/stats), draw calls, instance counts,
   React re-renders per frame (should be ~0: per-frame data in refs/`useFrame`), memory growth over 3 replays.
5. **Inventory only, no changes** (these are next round's work): is triplanar texturing used? DEM resolution and
   source in the viewer? Trees: `InstancedMesh`? LOD? count? Building model and scale (real house ≈ 10–15 m vs
   30 m cell)? Unit model scales (helicopter ≈ 17 m, truck ≈ 8 m, drone ≈ 1 m) and any exaggeration for visibility.

## Phase 5: Code-base health
- Structure vs `PROJECT.md` §14. Unused modules, dead code, unused dependencies in `pyproject.toml` / `package.json`.
- Magic numbers in code that should be in `configs/`. Duplicated logic. Missing docstrings on core functions.
- Hooks in `.claude/settings.json`: do they still match the new docs?

## Phase 6: Real project status (verify from code, not from docs)
For every tracker task below, give **Done / Partial / Not started / Re-scoped**, with evidence (file, test or commit).

| id | owner | task |
|---|---|---|
| w1-03 | Both | Repo setup: folders, CLAUDE.md, pinned requirements, contract.py / contract.ts |
| w1-04 | A | Map tiles from NASA FIRMS history; download DEM + WorldCover |
| w1-05 | A | Map pipeline: first Chouf tile → static.npz + meta.json |
| w1-06 | A | Fire engine v0: spread with wind + slope on the real tile |
| w1-07 | A | Matplotlib top-down debug animation |
| w1-08 | B | Mock environment + sample episode file committed |
| w1-09 | B | Viewer skeleton: React + TS + Tailwind + R3F terrain and trees from mock data |
| w1-10 | B | Baselines 1–3 on the mock env |
| w2-01 | A | Rothermel spread-rate table + daily moisture cycle (in-house, D1) |
| w2-02 | A | Unit scripts: helicopter (drop, refill, refuel) + engine crew (line, water attack, refill, retreat) |
| w2-03 | A | Gymnasium env API + episode recorder |
| w2-04 | A | Sanity tests pass (§15) + speed benchmark |
| w2-05 | A | Spread check vs reference values (re-scoped from pyretechnics to Anderson 1982) |
| w2-06 | B | Abstract sector MDP + value iteration |
| w2-07 | B | Baselines 4–5 (head-fire first, protect assets first) |
| w2-08 | B | Viewer plays real episodes: fire states, units moving, water drops |
| w2-09 | Both | Freeze simulator + held-out test set |
| w2-10 | A | Value map: villages, cedar reserves, farms, forest + water points |
| w2-11 | A | Map variation generator (crop, rotate/flip, noise, warp, seeded) |
| w3-02 | A | Threat map |
| w3-03 | A | Night grounding + helicopter fuel/refuel |
| w4-03 | A | Spotting + noisy wind forecast + mid-episode wind shift |
| w5-03 | A | 2 simultaneous fires |
| other | — | Anything implemented that has no task: list it |

## Phase 7: Decisions D2–D14
For each one in `docs/knowledge/implementation-decisions.md`: one-line summary · does it contradict `PROJECT.md`? ·
recommendation (accept / reject / discuss) · impact if rejected. Don't change anything; the team decides.

## Deliverable
Write **`docs/audit/2026-10-14-audit.md`** (≤ ~400 lines) on the branch, with:
1. **Summary:** overall health in 5 lines and the top 5 issues, ranked by risk to the project.
2. Setup results (Phase 1 table).
3. Tests + benchmarks (numbers, date, machine).
4. Spec-conformance matrix: each §5 item → file/function → OK / Issue / Missing.
5. Engine findings (Phase 3, items 1–18).
6. Viewer findings (Phase 4) incl. FPS / draw calls / re-renders + the secondary inventory.
7. Code-base health (Phase 5).
8. Status table (Phase 6).
9. Decisions D2–D14 (Phase 7).
10. **Proposed fixes, ranked:** severity (blocker / major / minor) · effort (S/M/L) · owner (A/B) · what to change. No code.
11. Questions for the team.

Then print, in the chat:
- (a) the summary section;
- (b) a tracker update list: `task id → status` and a draft work-log entry
  (`date · role · type · what · why/result`);
- (c) the list of files you edited in this pass.

Charbel will bring the report to the claude.ai chat for review **before any fix is coded**.
