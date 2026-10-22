# Sync and verification report: 2026-10-21

**By:** Claude Code for Charbel · **Machine:** i7-13650HX / RTX 4050 / 16 GB, Windows 11 · **Mode:** verification only
(no code changes, no commits, no push, nothing deleted). **State:** kept local on 2026-10-21; committed
2026-10-22 as the verification record (content unchanged; it describes the repo as it was on 2026-10-21).
**Checked:** `origin/main` @ `5038707` (in a separate worktree) and local `feat/simv2-phase1` @ `c22181e`.

---

## 0. Local work protected

| Check | Result |
|---|---|
| Uncommitted changes | **none** (clean tree on `feat/simv2-phase1`, no stash) |
| Local branches | `main` 806e4b3 · `work` 967bf11 · `chore/simv2-phase0` aea7a87 · `feat/simv2-phase1` c22181e. Each one equals its `origin/` branch (no unpushed commits) |
| Were the SIM-V2 branches pushed? | **Yes**, both on origin (pushed 2026-10-18). **Both are also merged into `main`:** PR #10 `Chore/simv2 phase0` (e8eb03c, real merge commit) and PR #11 `Feat/simv2 phase1` (f58c362, merge commit, parents e8eb03c + c22181e, adds no changes of its own). Antonios merged them on 2026-10-18 at 21:19 and 21:23 |
| Worktree used | `git worktree add --detach <scratchpad>/wt-main origin/main`; the gitignored `data/maps/bank_*` were copied in (17 MB) so the tests see the same tiles. Your branches were **not** merged or changed. Local `main` is **behind origin/main by 23**; it was left alone as you asked |

## 1. Import

`git fetch --all --prune`. New: `origin/main` 806e4b3 → **5038707** (+23). New branches: `chore/ci-workflows`, `chore/release-notes`,
`copilot/fix-lint-tests-python-3-11`. **15 new tags** from Antonios (D65): `python-sim-v0.1.0 … v1.1.0`, **`python-sim-v2.0.0-alpha.1`
(= f58c362, current)**, `web-viewer-v0.1.0 … v1.0.1`, `unreal-wildfiresim-v1.0.0/v1.1.0/v1.1.1`, `unreal-wildfire-v1.0.0`.
`sim-v1` and `test-set-v1` are unchanged.

## 2. Branches

`gh` is not installed and the repo is private (the public API returns 404), so the PR column comes from the merge-commit subjects.

| Branch | Last commit | Author | Date | behind / ahead of origin/main | Merged | PR | Class |
|---|---|---|---|---|---|---|---|
| origin/main | 5038707 | Antonios | 10-18 | 0 / 0 | – | – | **active (trunk)** |
| main (local) | 806e4b3 | Antonios | 10-17 | 23 / 0 | yes | – | active, **needs `git pull --ff-only`** |
| feat/simv2-phase1 (local + origin) | c22181e | charbel | 10-18 | 14 / 0 | yes | #11 | merged, safe to delete |
| chore/simv2-phase0 (local + origin) | aea7a87 | charbel | 10-18 | 17 / 0 | yes | #10 | merged, safe to delete |
| work (local + origin) | 967bf11 | Antonios | 10-16 | 51 / 0 | yes | (earlier "Work" PR) | merged, safe to delete |
| origin/chore/ci-workflows | 734dc92 | Antonios | 10-18 | 10 / **1** | **no** | – | **unknown**: see below |
| origin/copilot/fix-lint-tests-python-3-11 | ccada3c | copilot bot | 10-18 | 1 / 0 | yes | #15 | merged, safe to delete |
| origin/chore/release-notes | 142d401 | Antonios | 10-18 | 11 / 0 | yes | #13 | merged, safe to delete |
| origin/chore/github-actions | 45bbf29 | Antonios | 10-17 | 26 / 0 | yes | #? | merged, safe to delete |
| origin/feat/unreal-wildfire-copy | 5a8f910 | Antonios | 10-17 | 28 / 0 | yes | | merged, safe to delete |
| origin/fix/unreal-visuals | b4120d4 | Antonios | 10-17 | 29 / 0 | yes | | merged, safe to delete |
| origin/feat/unreal-sim | 379b2fc | Antonios | 10-16 | 41 / 0 | yes | | merged, safe to delete |
| origin/docs/unreal-setup-guide | de129f6 | Antonios | 10-16 | 40 / 0 | yes | | merged, safe to delete |
| origin/docs/refresh-docs | 450cf98 | Antonios | 10-16 | 48 / 0 | yes | | merged, safe to delete |
| origin/feat/viewer-realism | aaa4fae | Antonios | 10-13 | 106 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/viewer-3d | 642ec90 | Antonios | 10-13 | 115 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/gym-env | 99d831c | Antonios | 10-13 | 116 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/units | 5c89f96 | Antonios | 10-13 | 117 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/map-pipeline | 54f4815 | Antonios | 10-13 | 118 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/fire-engine | a840ed1 | Antonios | 10-13 | 119 / 0 | yes | | stale + merged, safe to delete |
| origin/feat/contract-and-configs | 0805858 | Antonios | 10-13 | 120 / 0 | yes | | stale + merged, safe to delete |
| origin/chore/claude-knowledge | 5757d34 | Antonios | 10-13 | 121 / 0 | yes | | stale + merged, safe to delete |

**Why there are so many:** each W1 feature had its own branch (contract, fire, maps, units, env, viewer). Then came the
Unreal/docs/CI branches and the bot branches (Dependabot, Copilot). GitHub only deletes a branch after its PR is merged
when the repo setting *"Automatically delete head branches"* is on, and it is off here. So every merged branch stayed
on the remote. **None of them holds unmerged work except `chore/ci-workflows`.**

**`chore/ci-workflows` (1 commit, 734dc92):** it adds `fetch-depth: 0` + `fetch-tags: true` to the test job's checkout in
`ci.yml`. `main` got only `fetch-tags: true` (via the Copilot PR #15). Without the full history, `git diff test-set-v1 HEAD`
in `tests/test_ci_pr_checks.py` may still fail on CI. **Ask Antonios** whether CI on `main` is green since #15. If it is,
close the branch. If not, merge it.

**Proposed cleanup (nothing done):**
1. Local: `git checkout main && git pull --ff-only`, then `git branch -d chore/simv2-phase0 feat/simv2-phase1 work`.
2. Remote (whoever owns the repo settings): delete the 19 merged branches above (all but `main` and `chore/ci-workflows`),
   then turn on *Settings › General › Automatically delete head branches*.
3. `chore/ci-workflows`: merge or close after checking CI (see above).
4. The scratch worktree: `git worktree remove <scratchpad>/wt-main` once you've read this report.

## 3. Antonios's work since 2026-10-18

There are 9 commits, all on 2026-10-18 between 21:19 and 22:14. **No commits from anyone since 2026-10-19.**
**None touches `src/`, `configs/`, `tests/` (except a new CI test) or `unreal/`.**

| Area | Commits | What it does | D59 (Python = physics, Unreal = display) | Config hash |
|---|---|---|---|---|
| **Merges (physics)** | e8eb03c (#10), f58c362 (#11) | Merged our Phase 0 + D59 docs and Phase 1 physics into `main` exactly as pushed (merge commits, no edits) | ✅ (it is our work) | **bbab7d2615a6** (same as our branch) |
| **CI** | 479e2f4 / 438a767 (#14), ccada3c / 5038707 (#15), 734dc92 (unmerged) | Fixed the viewer `npm ci` (Vite 8 vs `@vitejs/plugin-react`), the labeler on Dependabot PRs (`pull_request_target`). New `integration.yml`: the **Python** simulator records an episode → viewer production build → headless Chromium plays it. New `pr-format.yml` + `scripts/ci_pr_format.py` + `tests/test_ci_pr_format.py` (3 tests) + PR template. Removed `web.yml`, `release.yml`, `stale.yml`. Checkout fetches tags. D66 🟡 | ✅ the integration test runs the Python sim → viewer, nothing in C++ | unchanged |
| **Docs / releases** | 142d401 / 908a16d (#13) | `docs/releases/` (one notes file per tag, `LATEST`), README rewritten for the current version, CLAUDE.md "Versions" line + code-map row, §16 row D65 🟡. Python sim **v2.0.0-alpha.1** = Phase 1 (`sim_version` still 1); Unreal port v1.1.1 = D59 docs only | ✅ (`unreal-wildfiresim-v1.1.1` notes say no C++ changed) | unchanged |
| **Web deps** | cbf791e, 5378fd5, f635e73 (#12) | Dependabot: removes `postcss-selector-parser` from the lockfile (dev-only advisory) | n/a (viewer frozen; this is maintenance) | unchanged |
| Physics / env / units / configs / Unreal | none | – | – | – |

**Did he answer the 4 open decisions?** **No.** The §16 row "Open questions from Phase 1 (team)" is still 🟡 **open**, and
D60–D64 are still 🟡 proposed. They are now merged into `main` with the proposed numbers, so the merge counts as
*implicit acceptance of the code*, but not of the numbers. Status of each:

| Decision | Status | Where |
|---|---|---|
| (a) Throughput 213 < 300 dec/s | **open** | §16 open row, option list there |
| (b) Long-fire width (L/B > 4 too narrow) | **open** (3 strict-xfail tests) | §16 open row |
| (c) Village smoulder rings (target-fuel cap) | **open** | §16 open row |
| (d) Episode length | **already decided: stays 6 h** (REALISM_BRIEF **B5**, with edge reach as the metric; fix = window, not length). Not re-opened anywhere | `docs/audit/REALISM_BRIEF.md` B5, `src/contract.py` (72 decisions, frozen) |

## 4. Validation of `origin/main` (= newest branch with Phase 1)

`origin/main` **contains all of Phase 1** (merge-base with `feat/simv2-phase1` = c22181e; phase1 is 0 ahead). So `main` *is*
the newest branch with Phase 1, and it lacks nothing. Compared with our branch it adds only CI, release docs, README and web
lockfile changes (41 files, no `src/` / `configs/`).

| Check | origin/main (worktree, fresh `uv sync`) | feat/simv2-phase1 (local `.venv`) |
|---|---|---|
| `uv sync` | OK (core extras only) | – |
| `ruff check .` | **All checks passed** | clean |
| `ruff format --check .` | 8 files would be reformatted (`.claude/hooks/*.py` ×3, `scripts/realism_audit.py`, `tests/test_ue_core.py`, 3 markdown files). Cosmetic: CI runs only `ruff check` | same 8 |
| Contract sync | **in sync (v1)** | in sync |
| pytest | **166 passed · 14 skipped · 3 xfailed · 0 failed** (29 s) | **163 passed · 13 skipped · 3 xfailed** (33 s) |
| Why the counts differ | +3 = `tests/test_ci_pr_format.py`; +1 skip = `stable_baselines3` not installed in the fresh venv (no `rl` extra) | – |
| Skips | 13 C++ parity (D59) + 1 SB3 | 13 C++ parity |
| xfails | FM1-10, FM4-5, FM4-10 L/B (the 16-direction grid can't reach L/B > ~4; team decision pending) | same |
| `sim_version` / config hash | **1 / bbab7d2615a6** | **1 / bbab7d2615a6** |
| Benchmark (2026-10-21, i7-13650HX, 2 runs) | fire **1,093 / 1,128** steps/s ✅ (≥ 1,000) · env **62.1 / 61.9** dec/s ✅ (≥ 50) | (same code) |
| 10-worker throughput | **not run: waiting for your OK** (≈ 1–2 min). Last measured 213 dec/s ❌ on 2026-10-18 | – |

**Verdict:** `main` works and is up to date (it is the trunk, and our Phase 1 is in it). Your **local** `main` is 23 commits
behind and should be fast-forwarded before the next branch.

## 5. Unreal

| Item | Finding |
|---|---|
| Engine | **Unreal Engine 5.8.3** (`5.8.3-58210709`), Epic Launcher install at **`G:\Doom's Day protocol\UE_5.8`** (+ Quixel Bridge, Fab plugins). `UnrealEditor.exe` present. `scripts/run_unreal.py where` finds it through the launcher list ✅ |
| C++ toolchain | **Missing.** `C:\Program Files (x86)\Microsoft Visual Studio\18` is an empty folder, `vswhere` finds no instance, there is no MSVC, and no Windows 10/11 SDK. Only the .NET SDK 6.0.424 is present. **The C++ projects cannot compile until Visual Studio is installed** |
| Disk | C: **22 GB free** (VS + SDK need about 10–20 GB on C: even if the IDE goes elsewhere: tight) · G: 130 GB free |
| Path risk | The engine path has a space **and an apostrophe** (`Doom's`). UBT copes with spaces, and `run_unreal.py` passes arguments as a list. An apostrophe can still break some batch/shader-tool command lines. If the first build fails on path parsing, move the engine to e.g. `G:\UE_5.8` (Launcher › Library › Move; > 1 GB, ask first) |
| Project to open | **`unreal/WildfireSim/WildfireSim.uproject`**: `EngineAssociation "5.8"` matches this install. One game module `WildfireSim`. Plugins: `ProceduralMeshComponent` (engine) + **`WildfireCore`** (in-project C++ plugin, the frozen sim-v1 physics). Per D59/S1 it is the base for the Phase 7 viewer; today its Demo mode still runs the frozen sim-v1 C++ physics (display only) |
| Not this one | `unreal/Wildfire/Wildfire.uproject` (standalone): `EngineAssociation` is a **GUID** from Antonios's machine, so it will ask you to pick an engine version, and picking one **rewrites the .uproject** (don't commit that). It needs SunPosition, GeoReferencing, Niagara, GeometryScripting, ModelingTools, PythonScript, EditorScriptingUtilities (all engine plugins). Its physics is retired (S1); Phase 7 only reuses its view code |

**Exact steps (don't run yet; steps 1–2 are large downloads, so they're yours to start):**
1. Install **Visual Studio 2022 Community 17.14+** (the README also allows 2026). In the installer choose the workload
   **"Game development with C++"** and, under *Individual components*: **MSVC v143 (≥ 14.38)**, **Windows 11 SDK 10.0.22621
   or newer**, **.NET Framework 4.8 SDK / .NET 8 runtime**. Expect about 10–20 GB and 30–60 min. (*Build Tools for VS* with the same
   components also works.)
2. Reboot, then check: `uv run python scripts/run_unreal.py where`.
3. Close the browser and other heavy apps (16 GB RAM; Antonios's first build ran with 1 parallel compile because of RAM),
   then: `uv run python scripts/run_unreal.py build`. This compiles `WildfireSimEditor` Development Win64.
   **First build ≈ 15–25 min** (it was 14.5 min on 2026-10-17 on Antonios's laptop).
4. `uv run python scripts/run_unreal.py game --windowed --speed 10`: Demo mode. **The first launch compiles shaders (10–30 min)**;
   later launches take seconds.
5. Optional: `uv run python scripts/run_unreal.py editor` (opens the project in the editor).
6. Record the build time, warnings and fps in `docs/log/STATUS.md` (README §6 checklist: Bridge check, `package`).

## 6. Progress vs `docs/audit/SIMV2_BRIEF.md`

| Phase | Status | Notes |
|---|---|---|
| 0 Diagnose "wrong-way" fire | ✅ done | verdict (a): slope beats a light wind. Merged (#10) |
| 1 All directions + width (S2, S9, S10) | ✅ done, with 2 accepted gaps | every ray ≥ 0.95 of ellipse ✅, Phase 0 regression ✅, wind walk ✅, physics review ✅. **Gaps:** L/B > 4 (3 xfail); S10 is mechanism only, so the acceptance item "villages no longer ringed" is **not met**. Merged (#11) |
| 2 Bigger window by measurement | ⬜ not started | waits for the team decisions; needs **contract v2** (`MAP_CELLS` 128 is frozen) |
| 3 Roads, real water, helibases | ⬜ not started | OSM extract (< 1 GB for Lebanon), water list, airbases |
| 4 Fleet slots, statuses, order persistence (contract v2) | ⬜ not started | includes Q1 `order_changed` and L4 status bugs |
| 4b Sensors + drones | ⬜ not started | drones are still `enabled: false` |
| 5 Difficulty calibration | ⬜ not started | |
| 6 Freeze sim-v2 | ⬜ not started | `python-sim-v2.0.0-alpha.1` tag exists as a pre-freeze marker only |
| 7 One Unreal viewer (replay + live) | ⬜ not started | UE now installed; VS missing (§5) |

**Remaining PHYSICS items:**

| # | Item | What's needed | Effort | Today? |
|---|---|---|---|---|
| P1 | **Village (and grass) smoulder rings** | Team picks the rule (proposed: cap keyed on the TARGET cell's fuel, e.g. "a source stops waiting for a village target after X min") → implement in `spread.py` + a `fire.yaml` number + a test ("no village cell BURNING > X min after its last spreading neighbour") + a diag before/after. **New evidence (§7):** at 360 min, 626 cells are still BURNING in the Phase 0 run, and **1,265** in the village run, **including 189 grass cells**, so it is not only villages | 3–4 h | ✅ if the team decides the rule this morning |
| P2 | **Throughput 213 → ≥ 300 dec/s** | First re-measure the 10-worker number (needs your OK). Cheapest options, in order: float32 ROS field (2–3 h, behaviour-neutral within rounding); wind-walk update 30 min (config, 10 min, but a new number and a hash change); threat map every other decision (1 h, changes obs timing, needs a §16 row); Numba spread step (0.5–1 day, allowed now that a benchmark misses) | 2 h – 1 day | ✅ measurement + float32 |
| P3 | **L/B > 4 too narrow** | Either accept it as a stated limitation (30 min of docs: §16 ✅, limitation L3 updated, xfail reason text), or a lattice correction / 24–32 directions (1–2 days, risky, slows the sim further) | 0.5 h / 1–2 days | ✅ (accept) |
| P4 | **Edge reach 48 % (target ≤ 20 %)** | Phase 2 window measurement for 128/160/192/256 (measurement script ~3–4 h), then the window change + pooling = contract v2 (1–2 days) | 3–4 h + 1–2 days | measurement only |
| P5 | Spotting range max 5 cells (150 m) | Mediterranean pine fires spot hundreds of metres to > 1 km in extreme wind. Consider `max_cells` ~ 15–30 for crown cells (🔴, a number change + test) | 2 h | possible, needs team OK |
| P6 | Fires don't go out by themselves | With a 360-min edge cap a do-nothing fire is almost never "out" before 6 h, so `terminated` is rare. This follows from P1 | (with P1) | (with P1) |
| P7 | Train/val scenario mismatch | Training samples 1 fire, no wind shift, 75 % day starts. **Validation has 19/60 two-fire specs, 11/60 wind shifts, 31/60 night starts.** Turn on `n_fires` 2 / `shift.enabled` per the roadmap (W4) or report it as a deliberate generalisation test | 1 h config + §16 row | ✅ (decision) |
| – | Episode length | decided (6 h, B5) | – | – |

## 7. Visual check (current Python physics, `config_hash bbab7d2615a6`)

Files in `docs/audit/simv2/` (left: hillshade + 20 m contours; right: fuel; north up). Each shows the burned area at 60/180/360 min,
cells still BURNING at 360 min (magenta), the wind-to arrow at the start (solid) and at 360 min after the walk (dotted),
the 7×7 upslope arrow, and units at 360 min. Numbers in `sync1021_visual.json`. Script: `<scratchpad>/sync1021/visual.py`.

| Image | Run | Wind / moisture | Burned ha 60 / 180 / 360 | Village cells burned | BURNING at 360 | Reading |
|---|---|---|---|---|---|---|
| `sync1021_phase0_chouf_01_s3.png` | Phase 0 replay, do-nothing | 2.9 m/s to 334°, dry, φw 4.2 vs φs 4.8 | 5 / 58 / **179** | 0 / 1 / 16 | 626 | Leans between wind and upslope as in Phase 0, now visibly wider (16 directions). The walk moved the wind to 329° / 4.0 m/s by 360 min |
| `sync1021_strong_wind_val_bentael_01_03_{do_nothing,nearest}.png` | strongest-wind val run that spreads | 11.9 m/s to 66°, dry | do-nothing 2 / 189 / **487** · nearest 0.6 / 156 / **475** | 23 / 15 | 478 / 466 | Head runs downwind (ENE) and swings north with the walk (to 41°, 12.7 m/s); fills the NE quadrant to the window edge. Nearest-flames barely matters (−2 %) |
| `sync1021_village_val_bentael_01_18_{do_nothing,nearest}.png` | val run with the most village cells burned (2 ignitions) | 11.2 m/s to 290°, very dry, grass (φw 87) | 135 / 780 / **1,128** · nearest 134 / 787 / 1,133 | **1,219** / 1,213 | **1,265** (727 forest, 299 village, 189 grass, 50 shrub) | Fast grass run WNW from both ignitions, then the whole window; 36 % of the border burned. Nearest-flames changes nothing. The magenta band shows the smoulder ring problem (P1), including grass |

Side finding: the **actual** strongest-wind val run (`val_bentael_01_26`, 12.0 m/s, very dry) burns only 46 ha in 6 h under do-nothing,
and **nearest-flames puts it out at 38 min**. Strong wind alone does not make a hard fire; the ignition's fuel and terrain matter.

## 8. Environment inventory (before training)

### 8.1 Observation grid `float32[14,128,128]` (contract v1, frozen)
| Ch | Name | Content / scaling | Note |
|---|---|---|---|
| 0 | burning | 1 if BURNING | includes long-smouldering edge cells (P1) |
| 1 | burned | 1 if BURNED | |
| 2 | wet | remaining wet time / 30 min | |
| 3 | firebreak | 1 if FIREBREAK | |
| 4 | non-fuel | static | |
| 5 | spread potential | max ROS over 16 directions / 30 m/min, clip 1, only on UNBURNED/WET | |
| 6 | elevation | min–max in the window | |
| 7 | slope | tan θ clipped to 1 | |
| 8 | value | log1p(value)/log1p(100) | |
| 9 | threat | estimated arrival time, 0–1, higher = sooner (16-edge Dijkstra) | |
| 10–12 | heli / crew / drone positions | 1 at the unit's cell (on map, not injured) | drones never drawn (disabled) |
| 13 | seen mask | all 1 (full observability, v1) | `sensed` mode not built (Phase 4b) |

### 8.2 Status vector `vec` (13 + 12 × 6 = **85** floats, clipped to ±5)
| Fields | Scaling |
|---|---|
| time_sin, time_cos | hour/24 on the circle |
| night | 1 during 18:00–06:00 (helicopter night hours) |
| min_to_dark | minutes until 18:00 / 720, 0 at night |
| wind_speed, wind_dir_sin, wind_dir_cos | m/s / 15; **current** wind incl. the walk (meteorological "from") |
| forecast_speed, forecast_dir_sin/cos | 1-h forecast = expected wind (walk offset × e^(−60/τ)) + noise σ 1 m/s / 15° |
| moisture one-hot | very_dry / dry / moderate (episode class; the daily cycle is not encoded) |
| per slot: available, x, y | x, y = metres / 3,840, clipped [−2, 3] (off-map bases allowed) |
| per slot: status one-hot (5) | IDLE · TRAVELING · WORKING · REFILLING · GROUNDED |
| per slot: water, fuel_or_battery | fractions 0–1 |
| per slot: sector, mode | current order / 63, / (n_modes − 1) |

### 8.3 Actions and masks
| Slot (v1 fleet) | Choices | Mask |
|---|---|---|
| heli ×2 | sector 0–63 × {DROP, REFILL, HOLD} | **night → HOLD only**; sectors never masked |
| crew ×2 | sector 0–63 × {LINE, ATTACK, REFILL, RETREAT} | **injured (caught) → RETREAT only** |
| drone ×2 | sector 0–63 × {SCAN, HOLD, RETURN} | **`drone.enabled: false` → RETURN only** (v1) |
| nvec | `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]` | flat bool mask for MaskablePPO; a masked mode sent by a baseline falls back to the unit's default |

### 8.4 Unit statuses and scripts (units are scripts; only the commander learns)
| Unit | Script behaviour | Automatic | Known issues |
|---|---|---|---|
| Helicopter | DROP: fly to sector, pick target, 700 L drop (aimed upwind for drift), refill at dip site, repeat. REFILL: fill and wait landed in the sector. HOLD: back to base, landed | refuel at base when fuel < time-to-base + 10 min (120 min endurance, 20 min refuel); grounded 18–06 | refuelling shows `REFILLING` (L4); no `WAITING` |
| Crew (engine + 15–20 people) | LINE: cut a firebreak along the sector edge facing the fire at the fuel's line rate. ATTACK: 200 L/min on the nearest burning/edge cell within 3-cell hose reach. REFILL: nearest water point, 10 min. RETREAT: to staging | safety retreat if fire ≤ 2 cells until ≥ 5 cells away (16 escape directions); Dijkstra truck routing over land cover (no roads); walks ≤ 6 cells; works at night | caught crew shows `GROUNDED` (L4); `order_changed` never resets → a repeated order re-plans (Q1) |
| Drone | SCAN lawnmower, HOLD hover, RETURN | battery swap 10 min; flies at night | **disabled in v1** |

### 8.5 Reward (`configs/reward.yaml`, terms frozen)
`r = −(Σ value(newly burned) + C_crew·crews_caught + c_fly·heli_flight_min − B_out·[fire out]) / V_norm`, γ 0.99.
| Term | Value | Unit | Flag |
|---|---|---|---|
| V_norm | 1,000 | value units | 🔴 |
| value weights | village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3 | per cell | 🔴 draft |
| c_fly | 1 | per heli flight minute | 🔴 |
| C_crew | 5,000 | per crew caught | 🔴 |
| B_out | 500 | once, fire out before 6 h | 🔴 |
| count_burning_at_truncation | false (D10): critic bootstraps; reported as `burning_at_cutoff_ha`, `value_at_risk_at_cutoff` | – | team |

Value is counted when a cell **ignites** (`newly_burned`), not when it burns out.

### 8.6 Episode rules
| Rule | Value |
|---|---|
| Physics step / decision | 1 min / every 5 min |
| `terminated` | only when no cell is BURNING (`fire.is_out()`). Rare without suppression because of the 360-min edge cap (P1/P6) |
| `truncated` | at 360 min (72 decisions), never together with terminated |
| Reset | train: sampled scenario; val/test: frozen spec (`configs/val_set.yaml`, `test_set.yaml`, tag `test-set-v1`) |

### 8.7 Config parameters (current values, `config_hash bbab7d2615a6`)
🟡 = published source, approximate · 🔴 = our assumption · – = definition/geometry.

**`fire.yaml`**
| Parameter | Value | Unit | Source | Flag |
|---|---|---|---|---|
| Fuel models | FM1 grass, FM2 timber-grass, FM4 maquis, FM6 garrigue, FM8 village, FM9 spare, FM10 timber (loads, SAV, depth, Mx per Anderson 1982) | tons/ac, 1/ft, ft, % | Anderson 1982 | 🟡 (FM8 as village 🔴) |
| Rothermel constants | ρp 32, h 8,000, ST 0.0555, Se 0.010, SAV10h 109, SAV100h 30 | lb/ft³, BTU/lb, –, –, 1/ft | Rothermel 1972, Albini 1976 | 🟡 |
| max_length_to_breadth | 8.0 | – | ours | 🔴 |
| load_multipliers | 0.7 / 0.85 / 1.0 / 1.15 / 1.3 | × | ours (table bins) | – |
| wind_adjustment | FM1 0.36 · FM2 0.2 · FM4 0.55 · FM6 0.44 · FM8 0.2 · FM9 0.2 · FM10 0.2 | × 10-m wind | Andrews 2012 (FM8 🔴) | 🟡 |
| burn_minutes | grass 2 · shrub 8 · forest 20 · village 30 | min | ours | 🔴 |
| moisture_classes | extreme D(2,3,4)/L60 · very_dry (3,4,5)/60 · dry (6,7,8)/90 · moderate (9,10,11)/120 · humid (12,13,14)/150 | % | Scott & Burgan 2005 (extreme 🔴) | 🟡 |
| daily_cycle | afternoon 12–18 one class drier · night 20–06 one class wetter | h | ours | 🔴 |
| max_courant / max_substeps | 1.0 / 4 | – | measured 2026-10-15 | – |
| active_radius_cells | 2 | cells | ours | – |
| **neighbours** | **16** | – | Finney 2002 geometry; via rule ours | 🟡/🔴 |
| **max_edge_burn_min** | grass 360 · shrub 360 · forest 360 · village 360 | min | sim-v1; per-fuel mechanism S10 | 🔴 |
| ros_norm_m_min | 30 | m/min | obs scaling | – |
| ros_noise_sigma | 0.15 | lognormal σ | ours | 🔴 |
| caps | tan θ ≤ 1.0 · ROS ≤ 120 | –, m/min | ours (Q5) | 🔴 |
| crown | forest cells, class ≤ very_dry, wind ≥ 7 m/s, 3.34 × FM10 at 0.4 × U20, U20 = U10/1.15, spot ×2 | – | Rothermel 1991, Lawson & Armitage 2008 (thresholds 🔴) | 🟡/🔴 |
| wet | 30 min, extinguish BURNING, effective L: grass 350 · shrub/forest/village 700 | min, L | ours (D4) | 🔴 |
| spotting | wind ≥ 6 m/s, p 0.004 /cell/min at 12 m/s, 2–5 cells downwind, lateral σ 0.7, sources shrub/forest/village | m/s, –, cells | ours | 🔴 |

**`units.yaml`**
| Parameter | Value | Unit | Flag |
|---|---|---|---|
| fleet | heli, heli, crew, crew, drone, drone | slots | contract |
| heli bucket / fill / speed / drop | 700 / 1.5 / 2.0 / 0.5 | L, min, km/min, min | 🟡 / 🟡 / 🔴 / 🔴 |
| heli coverage / aim σ / drift | 1.0 / 12 / 3.0 | L/m², m, m per m/s | 🟡 / 🔴 / 🔴 |
| heli endurance / refuel / reserve | 120 / 20 / 10 | min | 🔴 |
| heli night_hours | 18–06 | h | 🟡 |
| heli base distance / turnout / delivery eff. | 8–25 / 5–10 / 0.5 | km, min, – | 🔴 |
| crew tank / spray / cells per min / eff. | 1,500 / 200 / 1 / 1.0 | L, L/min, –, – | 🔴 |
| crew turnout / station_min_cells / offmap station | 5–10 / 6 / 5.0 | min, cells, km | 🔴 |
| crew hose reach / fill / walk / drive | 3 / 10 / 3.0 / 15.0 | cells, min, km/h, km/h | 🔴 |
| crew safety / clearance / escape dirs | 2 / 5 / 16 | cells, cells, – | §5.4 / 🔴 / – |
| line rate | grass 4.0 · shrub 1.5 · forest 2.0 · village 1.0 | m/min | 🟡/🔴 |
| max_walk_cells | 6 | cells | 🔴 |
| routing | max grade 0.35 · village core 8 nbrs · speed factor tree 0.35 shrub 0.5 grass 1.0 crop 0.9 built 0.6 bare 0.8 snow 0.2 water/wetland 0 | –, × | 🔴 |
| staging / offmap water point | 50 cells upwind / 3.0 km | cells, km | 🔴 |
| drone speed / footprint / endurance / swap / enabled | 10 / 7×7 / 30 / 10 / **false** | m/s, cells, min, min | 🔴 |

**`scenario.yaml`** (training sampling)
| Parameter | Value | Unit | Flag |
|---|---|---|---|
| ignition n_fires | **1** | – | v1 (val set has 2-fire specs) |
| near_value_boost / radius | 4.0 / 1,000 | ×, m | 🔴 |
| use_fire_history / min_separation | true / 20 | –, cells | – |
| window | 128 | cells | contract |
| variation | rotate/flip, load σ 0.10, canopy σ 0.05, smooth 4, terrain × 0.85–1.15, noise 5 m | – | 🔴 |
| wind speed | 2–12 uniform | m/s | 🔴 |
| wind directions | 60 % from 250° ± 30, 40 % from 90° ± 35 | deg | 🔴 |
| hot_dry_wind | p 0.2, 8–12 m/s, from 90° ± 20, very_dry | – | 🔴 |
| forecast noise | 1.0 / 15 | m/s, deg | 🔴 |
| **wind walk** | on, every 15 min, τ 60, σ 15° / 15 % | min, deg, – | 🔴 |
| wind shift | **disabled** (60–300 min, 45–135°) | – | v2 (W4) |
| moisture probs | very_dry 0.3 · dry 0.4 · moderate 0.3 | – | 🔴 |
| start hours | 75 % in 08–18, rest uniform | h | 🔴 team |
| alarm delay / dip distance | 10–20 / 5–15 (real sea/reservoir preferred) | min, km | 🔴 |
| partial_observability | false | – | v1 |

**`reward.yaml`**: see 8.5. **`sim.yaml`**: `sim_version 1`. **`tiles.yaml`**: EPSG:32636, tile 256 cells, WorldCover → fuel
(tree FM10, shrub FM4, grass FM1, crop FM1, built FM8, rest non-fuel), value weights (🔴), village_min_cells 6, water_point_min_cells 2,
dip_site_min_cells 30 (🔴), tiles chouf_01/akkar_01 (train), bentael_01 (val), damour_test/horsh_ehden_test (test), cedar boxes (🔴).
Every row above with its source and confidence is also in `docs/knowledge/assumptions.md`, which is **up to date** (see §9).

### 8.8 Unrealistic or missing vs real firefighting
| # | Issue | Why it matters | Planned in |
|---|---|---|---|
| U1 | Cells stay BURNING up to 6 h at the fire edge (grass too) | obs ch. 0 overstates live flame; fires rarely "out"; crews avoid phantom flames | P1 (open decision) |
| U2 | Full observability; drones disabled | real commanders see only reports and drone feeds | Phase 4b (S11) |
| U3 | No roads: trucks route over land cover | a Lebanese engine stays on roads/tracks; access time is the real constraint | Phase 3 (S6) |
| U4 | Dip sites, helibases and water points at random distances unless the tile has sea/reservoir | real dip distance sets the helicopter cycle | Phase 3 (S7) |
| U5 | Spotting ≤ 150 m | Mediterranean pine/crown fires spot hundreds of m to > 1 km; long-range spotting drives escapes | P5 (proposal) |
| U6 | Villages = low-spread FM8 fuel, no ember/house-to-house ignition | WUI losses in Lebanon (Oct 2019) were ember-driven | limitation (state it) |
| U7 | Training: 1 fire, no wind shift, mostly day; validation: 32 % two fires, 18 % shifts, 52 % night | the val score measures generalisation, not tuning | P7 decision |
| U8 | Status bugs (refuel = REFILLING, caught = GROUNDED); repeated orders re-plan (Q1) | misleading obs and wasted crew time | Phase 4 (S5, S8) |
| U9 | Crew = 15–20 people per engine | generous for Lebanese Civil Defense; line rates assume it | sensitivity ÷4 (planned) |
| U10 | No fixed-wing tankers, no crew shifts/fatigue, no retardant | 2019/2021 fires used foreign Canadairs; out of scope, but state it | report limitation |
| U11 | L/B > 4 fires too narrow | strong-wind grass fires look too fat-headed | P3 |
| U12 | Edge reach 48 % | the agent cannot see/act on half the damage | Phase 2 (P4) |
| ✅ | Night grounding of helicopters, crew safety retreat, alarm + turnout delays, Rothermel validated, crown proxy, wet decay, wind walk | realistic and defended | – |

## 9. Docs that no longer match the code (listed only; nothing fixed)

| Doc | What is stale |
|---|---|
| `docs/log/STATUS.md` | header says branches "local, not pushed"; no mention of PR #10/#11 merged, D65 tags/releases, D66 CI; "no CMake/VS/UE on Charbel's laptop" → UE 5.8.3 now installed (VS still missing); test counts now 166/14/3 on main |
| `PROJECT.md` §5.3 | **spread rule still says `p = 1 − exp(−ROS·Δt/d)`, 8 neighbours**: wrong since Fix A (2026-10-14) and Phase 1; the wind bullet doesn't mention the walk |
| `PROJECT.md` §8/L2 (line ~292) | L2 describes the octagon (8-neighbour) grid; now a 16-gon (0.972 area) |
| `PROJECT.md` §15 | speed lines show 2026-10-13/14 numbers (1,100–1,180; ≈ 64); 10-worker line unticked with no current number (213, 10-18) |
| `PROJECT.md` §16 | D60–D64 still 🟡 proposed though merged; open-questions row open; D65/D66 🟡; D21 row says "UE-side code not yet compiled", but it was built 2026-10-17 |
| `docs/ARCHITECTURE.md` | line 95 "8 neighbours"; line 153 test count 135; nothing on wind walk / per-fuel cap / versions |
| `docs/USER_GUIDE.md` | no 16 directions, wind walk, `config_hash`/versions (D65); Unreal prerequisites fine |
| `docs/how-env-works.md` | speed numbers 87.7–95.9 / 415.5 dec/s (now 54–62 / 213) |
| `docs/how-unreal-works.md` | line 111 "ellipse to 8 neighbours" is right for the frozen C++, but it doesn't say Python now uses 16 |
| `docs/REPORT_NOTES.md` | lines 53/95/108/144/147: octagon and "8-neighbour, ≈ 3× too narrow" Q&A answers are outdated |
| `docs/knowledge/implementation-decisions.md` | L2/L3 limitations still describe the 8-neighbour grid (no Phase 1 update) |
| `README.md` | "pytest suite (179 tests)", but main collects 183 |
| `src/fire/CLAUDE.md`, `src/env/CLAUDE.md` | no mention of 16 directions, per-fuel cap or wind walk |
| `docs/unreal-setup-guide.md`, `unreal/README.md` | still written for a laptop without UE; fine as history, but this laptop's state (UE yes, VS no) isn't recorded |
| ✅ up to date | `docs/knowledge/assumptions.md`, `docs/how-fire-works.md`, `docs/audit/simv2/phase1.md`, `docs/releases/*`, CLAUDE.md |

---

## 15-line summary for claude.ai

1. Verification only, 2026-10-21: no code changes, no commits, nothing deleted. Local tree was clean; both SIM-V2 branches were pushed.
2. Antonios **merged PR #10 (Phase 0 + D59) and PR #11 (Phase 1) into main** on 10-18 unchanged; tagged it `python-sim-v2.0.0-alpha.1`.
3. His other 10-18 work is CI (Python→viewer integration test, PR-format check), release notes/tags (D65/D66 🟡), Dependabot. No physics, no Unreal C++, no config change → D59 respected, config hash still `bbab7d2615a6`.
4. **None of the open decisions was answered**: throughput, L/B > 4 width, village smoulder rings are still 🟡 open; episode length was already settled at 6 h (B5).
5. origin/main = newest branch with Phase 1 (lacks nothing). ruff check clean, contract in sync, **166 passed / 14 skipped / 3 xfail / 0 failed**.
6. Benchmarks 2026-10-21 i7-13650HX: fire 1,093–1,128 steps/s ✅, env 62 dec/s ✅; 10-worker run awaiting OK (was 213 < 300 ❌).
7. 23 branches: 21 merged and safe to delete (auto-delete is off), 1 unmerged (`chore/ci-workflows`: fetch-depth 0, ask Antonios), local main 23 behind.
8. Unreal 5.8.3 is installed (`G:\Doom's Day protocol\UE_5.8`, apostrophe in path = small risk) but **no Visual Studio/MSVC/Windows SDK**, so nothing compiles yet; C: has 22 GB free.
9. Steps: install VS 2022 17.14 "Game development with C++" + MSVC v143 + Win11 SDK → `run_unreal.py build` (~15–25 min) → `game --windowed` (first shader compile 10–30 min). Open `unreal/WildfireSim/WildfireSim.uproject`.
10. SIMV2_BRIEF: Phase 0 ✅, Phase 1 ✅ (gaps: L/B > 4 xfail, villages still ringed), Phases 2–7 not started; Phase 2 needs contract v2.
11. New images (16-direction physics): Phase 0 chouf_01 s3 179 ha; strong wind val_bentael_01_03 487 ha; village val_bentael_01_18 1,128 ha / 1,219 village cells.
12. Smoulder problem is bigger than villages: 1,265 cells still BURNING at 6 h in the village run, incl. 189 grass cells; 626 in the Phase 0 run.
13. Nearest-flames barely changes the strong-wind/village outcomes (±2 %); the strongest-wind val fire (01_26) is put out at 38 min, so wind alone ≠ hard.
14. Train/val mismatch: training = 1 fire, no shifts, 75 % day; val = 32 % two fires, 18 % shifts, 52 % night. Also open: spotting ≤ 150 m, no roads/real water, full observability, status bugs.
15. Doable today: decide + implement target-fuel smoulder cap (3–4 h), re-measure 10 workers + float32 ROS, accept L/B > 4 as a limitation, docs sync (list in §9); report `docs/audit/2026-10-21-sync-report.md`.
