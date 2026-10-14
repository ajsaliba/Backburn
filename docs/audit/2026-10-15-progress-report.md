# Progress report: Fix round 2, Phases 0–5 (+ the start of Phase 6)

**Project:** Wildfire Containment RL (COE550, LAU, Fall 2026). An RL commander dispatches helicopters, engine crews and
drones against a simulated wildfire on real Lebanese terrain.
**Prepared for:** an independent reviewer (Claude on claude.ai) who checks the claims, the physics and the reasoning
**without access to the repository**. Everything needed to judge each claim is written here.
**Prepared by:** Claude Code, working with Charbel Chaaya · **Date:** 2026-10-15
**Branch:** `work` (local only, not pushed) · **Base:** `main` @ `ca63e54` · **Tag:** `test-set-v1`
**Machine for all measurements:** Windows 11, i7-13650HX (6P+8E cores), RTX 4050 Laptop 6 GB, 16 GB RAM,
Python 3.11.17, NumPy 2.4.6, SciPy 1.17.1.
**Instructions followed:** `docs/audit/FIX_BRIEF.md` (Phases 0–10 + a final report), written after the round-1 audit
`docs/audit/2026-10-14-audit.md`.

---

## 0. How to use this report (for the reviewer)

1. §1 gives the starting point: what the round-1 audit found.
2. §2–§7 list each phase: **what** changed, **how**, and the **evidence** (commit, test, measured number).
3. §8 is the work in progress (speed), which is **not committed yet**.
4. §9 lists the open decisions; §10 the problems met and how they were solved.
5. **§11 lists the specific claims we most want checked**, with the reasoning written out so it can be verified on paper.

Status words: **done** = committed with tests passing · **in progress** = changed on disk, not committed ·
**proposed** = a design choice logged in `PROJECT.md` §16 that the other teammate has not accepted yet.

---

## 1. Starting point (round-1 audit, 2026-10-14, verification only)

The codebase was clean. 52/52 tests passed and the Rothermel equations were correct
(FM10 = 7.9 ch/h = 2.64 m/min at Anderson's reference conditions). The audit found five major problems:

| # | Problem | Severity |
|---|---|---|
| 1 | The cellular spread engine moved fires **4.2× faster than the Rothermel speed it computed with no wind**, and backing fire 4–5× too fast. It summed ignition "hazards" from all burning neighbours instead of following one travel time. | blocker |
| 2 | The reward code divided only the value term by `V_norm`, not the crew, flight and bonus terms, so it did not match the spec (§5.6). | blocker before training |
| 3 | Peak head ROS reached **316 m/min** (steep DEM slopes, no caps), and a silent sub-step limit broke the Courant ≤ 0.5 accuracy condition in 50 % of scenarios. | major |
| 4 | PyTorch installed as a **CPU** build. Also, `uv sync --extra rl` uninstalled the GIS packages (each `uv sync` is exact). | major |
| 5 | No frozen test set (and the protecting hook watched the wrong path); no MDP / evaluation code yet. | major (schedule) |

The team then wrote `FIX_BRIEF.md` with decisions Q1–Q8 and D4/D10. This round applies it.

---

## 2. Phase 0: workspace (done)

| What | How | Evidence |
|---|---|---|
| Work branch | Renamed `chore/audit-2026-10-14` → `work`. All work stays local until Charbel approves a push. | `git branch` |
| Briefs kept in the repo | `docs/audit/AUDIT_BRIEF.md`, `FIX_BRIEF.md` committed unchanged | commit `cd05b99` |
| Browser tool for viewer work | Playwright MCP server pinned at `@playwright/mcp@0.0.83` in `.mcp.json` (Charbel chose Playwright only). It loads after a Claude Code restart. | `7421578` |
| Chronological log | `docs/log/WORKLOG.md` (what / why / result / commit) and `docs/log/STATUS.md` (handoff) | `3679312`, `5b3f307` |
| Push | `git push -u origin work` was **blocked by Claude Code's permission system** (outward action). Not retried. **Nothing is on GitHub yet.** | – |

---

## 3. Phase 1: tooling (done)

| What | How | Evidence |
|---|---|---|
| GPU PyTorch | `pyproject.toml`: an explicit uv index `pytorch-cu130` (`https://download.pytorch.org/whl/cu130`) and `[tool.uv.sources] torch` pinned to it on Windows/Linux | `torch 2.14.1+cu130`, `torch.cuda.is_available() == True`, device "NVIDIA GeForce RTX 4050 Laptop GPU" (`e0565b3`) |
| Setup trap removed | The README now says **one** command: `uv sync --extra gis --extra rl`. Separate syncs remove each other's packages. | README |
| Lint hook no longer silent | `.claude/hooks/post_edit.py` reports when `uv` is missing instead of skipping silently | `e60d3e0` |
| npm security | `@react-three/drei` 9.114.0 → 9.122.0, so production `npm audit` advisories go from >0 to **0** | `2b53f8d` |

---

## 4. Phase 2: fire engine "sim-v1" (done). The most important change

### 4.1 The new spread rule: an arrival-time accumulator
Each UNBURNED cell keeps **8 progress values, one per incoming direction k**. Every sub-step of length `dt`:

```
progress_k(target) += ROS_k(source→target) / distance_k × (dt + lead(source))     if the source is BURNING
target ignites when max_k progress_k ≥ 1
```

- `distance_k` = 30 m (side neighbour) or 30·√2 m (diagonal).
- `lead` = the overshoot time carried over: a cell that ignites partway through a sub-step already has that much
  burning time, so it spreads on immediately (no loss of time at sub-step boundaries).
- **Why one value per direction (not one per cell):** with a single shared value, a slow diagonal push and a fast
  straight push add up, and point fires came out **29 % too large**. With separate values, the cell ignites at the time
  of the fastest single path. That is exactly the **minimum-travel-time** principle (Finney's FARSITE / MTT idea)
  restricted to an 8-neighbour grid.
- **Deterministic:** the old engine was a random hazard model. Randomness now comes only from a seeded per-cell
  lognormal factor on ROS (σ = 0.15, mean 1), drawn once per episode, plus spotting.

### 4.2 Accuracy controls
| Control | Value (configs/fire.yaml) | Why |
|---|---|---|
| Adaptive sub-steps | as many as needed so the fastest ROS near the fire moves ≤ 0.5 cell per sub-step (Courant ≤ 0.5), max 8 | Fronts must not skip cells |
| Slope cap | tan θ ≤ 1 (45°) | Rothermel's slope factor (φ_s ∝ tan²θ) explodes on DEM cliffs; the model is not valid there |
| Head-ROS cap | 120 m/min, applied **before** the elliptical spread shape | Keeps flank/back rates consistent with the capped head |
| Burn-out (dynamic) | A burning cell becomes BURNED once its flaming time is over **and** no UNBURNED neighbour is still being reached; hard cap flaming + 360 min | A fixed residence time either stalled slow fronts or (first try) kept cells burning ~6 h. Flagged by the physics reviewer. |

### 4.3 Crown-fire proxy (Rothermel 1991)
Conifer forest cells + moisture class "very dry" + 10-m wind ≥ 7 m/s → crown ROS = **3.34 × FM10 ROS computed at
0.4 × U20**, where U20 (20-ft wind) = U10 / 1.15. Spotting from crown cells ×2. Example in the tests: FM10, very dry,
U10 = 10 m/s → U20 = 8.70 m/s → midflame 3.48 m/s → **crown ROS = 27.7 m/min**.

### 4.4 Other
- **FM8** (closed timber litter) added for villages (built-up land is burnable but slow, decision D6). FM8 ROS at
  reference conditions = 1.6 ch/h (Anderson 1982), tested.
- The forest wind adjustment factor (WAF) for FM8 is 0.2.

### 4.5 Evidence
- **Planar front speed vs Rothermel: head and back within ±1 %** (before: 4.2× head, 4–5× back at no wind).
  `tests/test_spread_physics.py`, tolerance ±5 %.
- **No-wind point fire area = 0.900 π R²** vs theory 0.9003. The 8-neighbour minimum-travel-time shape is a regular
  octagon with vertices at distance R along axes and diagonals: area 2√2 R² = 0.9003 π R².
- Other tests: noise has mean 1 and σ 0.15 · slow fronts still advance · grass → forest slows · interior cells
  burn out · a wet ring stops a fire · crown = 27.67 m/min · caps hold · 1-D threat strip arrival = d / ROS.
- `physics-reviewer` subagent: the first verdict was **FIX FIRST** (residence time; cap order; wrong wind height for the crown
  rule). All three were fixed; the second verdict was **COMMIT**. Commit `7b276c5`.

---

## 5. Phase 3: environment (done, commit `309c2d4`)

| What | How | Evidence |
|---|---|---|
| **Reward, one divisor (Q2)** | `r = −(Σ value newly burned + C_crew·crews caught + c_fly·heli flight-min − B_out·[fire out]) / V_norm` with V_norm 1,000 · C_crew 5,000 · c_fly 1 per min · B_out 500 (`configs/reward.yaml`) | Test: one village cell (value 100) → −0.1; one trapped crew → −5; fire out → +0.5; 10 flight-min → −0.01 |
| **Cutoff metrics (D10)** | Cells still burning at the 6 h limit are **not** charged in the reward. The episode is `truncated`, so PPO bootstraps future losses. They are reported in `info` for evaluation. | `test_env.py` |
| **Effective water (D4)** | A burning cell goes out after **350 effective litres (grass) / 700 (all other fuels)**. Helicopter delivery efficiency 0.5 (700 L bucket → 350 effective), hose 1.0. So grass needs 1 drop and forest 2. Water is always spent, even when the cell does not go out. | `test_units.py`. Effect on the nearest-flames baseline (20 seeds, training tiles): value lost **+19 %**, area **+51 %**, fires put out **12 → 6 of 20** |
| Drones off in v1 | The drone slots stay in the contract, but every drone action is masked and the drone channel stays 0 | `test_env.py` |
| **Bases + alarm** | Helibase 8–25 km away; crews start at a Civil Defense station (snapped to drivable ground if on the map, else 5 km off-map); nobody moves before **alarm 10–20 min + turnout 5–10 min** | `configs/units.yaml`, `scenario.yaml`; `test_env.py` |
| Fuel from land cover at load | Tiles store fuel indices; adding FM8 would have silently shifted them, so fuel is re-derived from WorldCover at load | proposed §16 row |
| Wind shifts and two fires | A wind shift can change speed as well as direction (the forecast includes the new speed); a delayed second ignition is lit at its minute; the episode cannot end as "fire out" while an ignition is pending | `test_env.py` |

---

## 6. Phase 4: maps (done, commit `1cbf82e`)

| What | How | Evidence |
|---|---|---|
| **60 training tiles from all of Lebanon** | `scripts/build_tile_bank.py` screens candidate windows from Cloud-Optimized GeoTIFF overviews at 120 m (DEM + ESA WorldCover), keeps those inside a hand-drawn Lebanon polygon with enough fuel, then picks greedily with ≥ 6 km spacing. `--build` builds the 30 m tiles. | 458 candidates passed screening and the hold-out; 60 picked; all 60 built (5.4 min). The `.npz` tiles are gitignored and rebuild deterministically. |
| **Geographic hold-out** | No training tile within **3 km** of any test or validation region | Test over all 65 tiles |
| **New test tile: Horsh Ehden** | Centre 34.315 N 35.975 E (centre-window forest 58 %); approximate cedar-reserve box (lat 34.295–34.325, lon 35.955–35.995, elevation ≥ 1,400 m → 2,619 cells at value 50) | proposed §16 row (box is approximate, drawn before the freeze) |
| Bentael → validation | Split now comes from the configs, not from per-tile `meta.json` | `tiles.yaml` |
| **Bug fixed: tile builder** | It read only one DEM/WorldCover source tile per window; windows crossing a 1°/3° source edge got 0-filled "sea". Horsh Ehden (crosses lon 36°) had **38 % fake sea**. Now it mosaics every source tile. | `build_tile.py` |
| Bug fixed: PROJ data | A PostgreSQL install sets `PROJ_LIB` globally, which broke rasterio. The builder now points to rasterio's bundled PROJ/GDAL data. | `build_tile.use_bundled_proj_data()` |
| Not done | FIRMS fire-history weighting of ignitions (no API key) | – |

---

## 7. Phase 5: frozen evaluation sets (done, commit `1cbf82e`, tag `test-set-v1`) + evaluation harness (`ffd0eb2`)

| What | How | Evidence |
|---|---|---|
| **Test set** `configs/test_set.yaml` | 60 explicit scenarios (tile, seed, ignition cells and times, wind, wind shift, moisture, base positions, turnouts) on Damour + Horsh Ehden: **20 two-fire, 10 wind shifts, 30 near an asset**. `frozen: true`. | `test_scenario_sets.py` (composition, exact replay) |
| **Validation set** `configs/val_set.yaml` | 60 scenarios: 40 Bentael + 10 Chouf + 10 Akkar. `frozen: true`. | same |
| Exact replay | `env.reset(options={"spec": entry})` rebuilds that scenario exactly, and refuses a tile from a different split | test |
| Protection | A PreToolUse hook denies any edit tool or shell write (`>`, `rm`, `mv`, `cp`, `truncate`, `sed -i`) aimed at either file; `git add/commit/show` stay allowed. The scenario-set script refuses to overwrite a file marked `frozen`. | `tests/test_hooks.py` (13 cases) |
| Sim versioning | `configs/sim.yaml` (`sim_version: 1`) + a 12-char sha256 hash of all simulation configs, written into every episode header and `info` | `src/config.py` |
| **Evaluation harness** | `python -m src.eval.run_set --set val` runs every baseline on every scenario and writes per-episode CSVs, mean ± 95 % bootstrap CI, and a plot. The **test set needs `--final`**. `src/experiments.py` creates `experiments/<run_id>/` with config YAML + seed + git commit. | `test_eval.py` |

**Test count:** 52 at audit time → **100 passing** now. Ruff clean.

---

## 8. Phase 6, in progress: speed (NOT committed)

### 8.1 What the benchmark showed
Accuracy has a cost: the sub-step rule needs ~4–5 spread sub-steps per sim-minute in typical fires (5.3 in the
benchmark fire), each updating 8 directional values.

| Benchmark (2026-10-15, machine above) | Before Phase 2 | After Phase 2 | **Now (uncommitted)** | Budget (PROJECT.md §15) |
|---|---|---|---|---|
| Fire only, 128×128, wind-driven FM4 line fire, 300 min | ~1,300 steps/s | 170 | **355** | ≥ 1,000 ❌ |
| Full env, single process, nearest-flames | 68 decisions/s | 26 | **~32** (short, noisy run) | ≥ 50 ❌ |
| 10 parallel workers | 329 decisions/s | not measured yet | not measured yet | ≥ 300 |

Profile of a full env step after Phase 2: fire ≈ 46 %, threat map ≈ 18 %, crew routing ≈ 15 %.

### 8.2 Three speed-ups, all proven to give **bit-identical** results
1. **Spread sub-step** (`src/fire/spread.py`): only UNBURNED cells touching a burning cell can receive spread, so the
   step works on that front ring as index lists (not the whole fire box), and handles all 8 directions in one batched
   `[8, n]` array operation instead of a Python loop.
2. **Crew routing** (`src/units/pathing.py`): the sparse road graph is built once per episode in CSR order. For each route only
   the weights are copied, and edges touching fire are set to ∞, instead of deleting them and rebuilding/re-sorting the matrix.
   Dijkstra never relaxes an infinite edge, so this is equivalent to removing it.
3. **Threat map** (`src/env/threat.py`): same idea. The 8-neighbour grid graph structure is cached per grid shape;
   impossible edges get weight ∞.

**How "identical" was proven:** before editing, a script recorded 4 fire-only runs (different fuels, winds and seeds,
120 min, with a water drop) and 4 full env episodes (40 decisions, nearest-flames, crews + helicopters). After each change,
every array (cell states, all 8 progress layers, burn ages, leads, the observation grid, rewards, info) was compared with
`np.array_equal`. A second script ran old and new sub-steps side by side for 400 minutes and compared after every call.
- **Trap found and fixed:** the first version differed by ~1e-6 in burn ages, though every cell state matched.
  Cause: `NEIGHBOR_DIST_CELLS` is a float64 array, so `rate` is float64. The old code stored progress into a float32
  array and then compared the stored (rounded) value; the new code compared the unrounded float64. Fix: cast to float32
  before the ignition test. After the fix, all comparisons are exactly equal.
- The 100 tests pass with these changes.

### 8.3 Decision pending (Charbel)
Pure NumPy is near its limit: the remaining cost is per-call overhead of many small array operations. Options:
- **A (recommended): Numba** for the spread sub-step only. PROJECT.md §10 already lists the stack as
  "NumPy (+ Numba if too slow)", and CLAUDE.md allows it "only if a benchmark proves it's needed". Keep the NumPy
  version as the reference and prove equality the same way. A new dependency → proposed §16 row.
- B: relax accuracy (Courant 1.0, ≤ 4 sub-steps). About 2× faster, but brings back speed errors. Not recommended.
- C: accept slower training; measure the 10-worker aggregate first.

---

## 9. Open decisions for the team (all logged as proposed in PROJECT.md §16)

1. **Crown factor.** The brief's formula (3.34 × FM10 at 0.4·U20) gives a crown head ≈ **8×** our sheltered FM10 surface
   run (WAF 0.2), while the brief's test text expected "3–4×". The literature rule was kept. The ratio against FM10 at the
   **same open wind** is 3.34×, which is probably what the brief meant. Changing it is one config number.
2. **Wet duration.** WET cells now stop a fire for good: a burning cell next to only wet/burned cells burns out, so a wet line
   ahead of the front is a real barrier, not a delay. Drops are therefore stronger than before. Keep 30 min wet duration?
3. Accept or reject: per-direction progress, the burn-out rule, fuel from land cover at load, helicopter turnout 5–10 min,
   Ehden centre + cedar box, the Lebanon polygon, scenario-set details (second fire at 0/10/20 min, val composition),
   and "old seeds no longer replay old episodes" (sim-v1 starts a new seed history).

---

## 10. Problems met and how they were solved

| Problem | Cause | Solution |
|---|---|---|
| Point fires 29 % too big | One shared progress value per cell let different paths add up | One value per incoming direction (§4.1) |
| Cells burned ~6 h | Fixed residence time + a guard that kept edge cells alive | Dynamic burn-out rule (§4.2), reviewer re-check |
| Fake sea in Horsh Ehden | Builder read one source tile | Mosaic all source tiles |
| rasterio crashed | PostgreSQL's global `PROJ_LIB` | Use rasterio's bundled PROJ data |
| My own guard hook blocked my commit | The regex spanned newlines inside a commit message | Narrowed the regex + 13 tests; commit messages via file (`git commit -F`) |
| CRLF line endings | Python `write_text` on Windows | Always `newline="\n"` |
| Delayed ignition one minute late | Checked before the clock advanced | Check after `t += 1` |
| `uv` not visible to Claude Code | Installed after the session started | Use `.venv/Scripts/python.exe`; restart fixes it |
| Push blocked | Permission system (outward action) | Charbel pushes or allows it |
| Speed-up gave 1e-6 differences | float64 vs float32 comparison (§8.2) | Round before comparing |

---

## 11. Claims we most want checked (with the reasoning)

1. **Octagon area.** With isotropic speed on an 8-neighbour grid, minimum-travel-time spread reaches distance R along the
   4 axes and the 4 diagonals at the same time and is straight in between, so the burned shape is a regular octagon with
   circumradius R: area = 2√2 R² ≈ 2.828 R² = 0.9003 π R². We measure 0.900 π R². Is this the right reference shape?
2. **Per-direction accumulation = minimum travel time.** With the max over 8 directional accumulators (not a sum), a cell
   ignites when the fastest single neighbour path reaches it. Is anything lost compared with true MTT on the same graph
   (for example ROS changing over time while a front is partway across a cell)?
3. **Courant ≤ 0.5 with max 8 sub-steps.** With the 120 m/min cap and 30 m cells, the worst case needs
   120 / (0.5 × 30) = 8 sub-steps, so the cap and the limit agree. Correct?
4. **Crown numbers.** U10 = 10 m/s → U20 = 10 / 1.15 = 8.70 m/s → 0.4 × U20 = 3.48 m/s used as FM10 midflame wind →
   × 3.34 = 27.7 m/min. Is 0.4·U20 the right reading of Rothermel (1991)?
5. **Reward scale.** One village cell (100) = −0.1; one trapped crew = −5 (= 50 village cells); fire out = +0.5;
   10 helicopter minutes = −0.01. Are the relative magnitudes sensible for PPO (γ = 0.99, ≤ 72 decisions)?
6. **Truncation, not termination, at the 6 h limit** (cutoff losses left out of the reward, D10). Is bootstrapping the right
   treatment when the fire would keep burning after the limit?
7. **∞-weight equivalence** (§8.2 items 2–3). SciPy's `dijkstra` on a CSR matrix with `inf` weights gives the same
   distances as removing those edges. We verified it empirically (bit-identical episodes). Is there a case where predecessors
   or ties could differ?
8. **Hold-out.** 3 km between training tiles and test/validation regions, test tiles never used in training or tuning,
   test set needs `--final`. Is this enough to call results "generalisation to unseen terrain"?
9. **D4 water numbers.** 350/700 effective L to put out a 30 m cell (≈ 0.39/0.78 L/m²) with helicopter efficiency 0.5.
   Plausible against published drop-coverage levels?

---

## 12. What comes next (from FIX_BRIEF)

- **Phase 6 (rest):** speed decision (§8.3) · 10-worker benchmark · ROS statistics over 300 scenarios (max, p90,
  % at cap, % of steps using 8 sub-steps) · baselines 1–3 on the validation set with mean ± 95 % CI · GPU PPO smoke test
  (≤ 3 min, approved) · tag `sim-v1` · regenerate viewer sample episodes (≥ 4 tiles incl. a validation tile, no test tiles).
- **Phase 7:** viewer performance (Charbel sees 1–2 FPS): measure first (production build, which GPU Chrome uses, URL flags
  to switch features off one at a time), then presets, chunked trees, pooled flames; target ≥ 60 FPS on the RTX 4050.
- **Phase 8:** viewer feel + a Playwright smoke test. **Phase 9:** docs sync (stale numbers, README test count 47 → 100).
- **Phase 10:** rule baselines 4–5; abstract MDP solved with value iteration and Q-learning.
- **Final:** round-2 report `docs/audit/2026-10-15-round2.md`.

## 13. Commits this round (branch `work`, oldest first)

| Commit | What |
|---|---|
| `5700994` | Charbel's 2026-10-14 PROJECT.md / CLAUDE.md |
| `7363fee` | Round-1 audit report |
| `cd05b99` | Audit + fix briefs |
| `7421578` | Playwright MCP |
| `3679312` | Work log |
| `e60d3e0` | Hook warns without uv |
| `2b53f8d` | drei 9.122.0 (npm advisories 0) |
| `7b276c5` | **Phase 2 physics (sim-v1)** |
| `e0565b3` | **CUDA PyTorch**, one-command setup |
| `309c2d4` | **Phase 3 environment** |
| `70672c2` | Log |
| `1cbf82e` | **Phases 4–5 maps + frozen sets** (tag `test-set-v1`) |
| `ffd0eb2` | **Evaluation harness** |
| `5b3f307` | Handoff + log |
| *(uncommitted)* | Speed-ups in `spread.py`, `pathing.py`, `threat.py` (§8) |
