# 📓 Project Journal: Wildfire Containment RL

> **What this file is:** the human-readable story of the project. One entry per work session or milestone: **what** we did,
> **when**, **who**, **why**, **how**, and the **evidence**. It feeds the final report's *Method*, *Challenges* and *Timeline* sections.
>
> **What it is not:** it doesn't replace the other logs. It links to them.
> | Need | Look in |
> |---|---|
> | Every design decision (accepted / proposed) | `PROJECT.md` §16 (the official decision log) |
> | Commit-level detail written by Claude Code | `docs/log/WORKLOG.md` |
> | Where we stopped + next step (handoff) | `docs/log/STATUS.md` |
> | Audits and review rounds | `docs/audit/` |
> | Every assumed number (🔴) | `docs/knowledge/assumptions.md` |
> | Material for the final report | `docs/REPORT_NOTES.md` |

> [!IMPORTANT]
> **Rules**
> 1. **Append at the bottom**, oldest first. Never rewrite an old entry. If something was wrong, add a new entry that corrects it.
> 2. Write it **the same day**, in 5 minutes. Short is fine; missing is not.
> 3. Every claim points to evidence: a commit, test name, number (with date + machine) or file.
> 4. Mark anything not checked as **(not verified)**.
> 5. A decision gets a **§16 row too**. The journal only links to it.

---

## Entry template (copy, paste at the bottom, fill in)

```markdown
### YYYY-MM-DD · <short title>
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel / Antonios / Claude Code / claude.ai | Build · Fix · Decision · Audit · Learning · Roadblock | `abc1234`, tag | w2-04 |

- **What:** one or two sentences, the result, not the effort.
- **Why:** the problem or goal behind it.
- **How:** the method in plain words (algorithm, tool, rule).
- **Evidence:** tests / numbers / files (date + machine for numbers).
- **Decisions:** §16 rows added (accepted / proposed), or "none".
- **For the report:** which section this belongs to (Method · Environment · Validation · Results · Challenges · Limitations) + one line.
- **Next:** the very next step.
```

---

## Timeline

### 2026-09-29 · Project chosen: wildfire containment
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Both | Decision | — | w0-01, w0-02 |

- **What:** chose RL wildfire containment with three resource types (helicopters, engine crews, drones) on Lebanese terrain.
- **Why:** an optimization problem the instructor favours, visual for a demo, and relevant to Lebanon (Oct 2019 Chouf/Damour fires).
- **How:** compared ~60 candidate ideas; did a literature review (2024–2026) and a simulator/data survey.
- **Evidence:** research report; PROJECT.md §3–4.
- **Decisions:** §16 (2026-09-29): wildfire chosen; a fast Rothermel grid for training, a heavier sim only for validation.
- **For the report:** Introduction / Motivation.
- **Next:** proposal.

### 2026-10-06 · Proposal submitted
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Both | Build | — | w0-03 |

- **What:** 2-page proposal sent to Dr. Trad.
- **Evidence:** `docs/` proposal PDF.
- **For the report:** Introduction (problem statement as approved).

### 2026-10-11 · Plan and scope fixed (PROJECT.md v2)
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Both + claude.ai | Decision | — | w0-04 |

- **What:** 6-week plan + MoSCoW scope; sector-level commands; units are scripts and only the commander learns; DP/Q-learning on an abstract sector MDP; web 2.5D viewer instead of Unity.
- **Why:** deadline (build done Nov 22); the cell grid is too large for tabular methods; scripted units are debuggable.
- **Decisions:** §16 rows dated 2026-10-11.
- **For the report:** Method (hierarchical / options view; abstract MDP).

### 2026-10-13 · Contract v1 frozen + repo set up
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Both | Build · Decision | (initial commits) | w1-01, w1-02, w1-03, w1-09, w1-10 |

- **What:** the environment contract was frozen: 128×128 window of 30 m cells, 64 sectors, 14-channel observation, MultiDiscrete actions, 6 h episodes. The repo has `contract.py` / `contract.ts`, a mock env, a viewer skeleton and baselines 1–3.
- **Why:** contract-first, so both teammates build against the same interface.
- **Decisions:** §16 (2026-10-13): priorities from v1, crews with water tanks, map variation, cedar reserves, phased fleet.
- **For the report:** Environment (MDP definition).

### 2026-10-14 · Docs realigned + reward decided + verification audit
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + Claude Code + claude.ai | Audit · Decision | `5700994`, `7363fee` | — |

- **What:** fixed contradictions in PROJECT.md. Decided the reward: one divisor, V_norm 1000, C_crew 5000, c_fly 1/min, B_out 500, and truncation at 6 h. Accepted the crown-fire proxy, in-house Rothermel (D1) and burnable villages (D6). Ran a full audit.
- **Why:** docs and code had drifted; the reward scale made the crew penalty invisible.
- **Evidence:** `docs/audit/2026-10-14-audit.md`. 52/52 tests passed, but the **spread was ~4× too fast** (backing 4–5×), the reward code didn't match the spec, and PyTorch was CPU-only.
- **Decisions:** answers to the 8 audit questions (Fix A spread, single-divisor reward, CUDA, test set in `configs/`, slope/ROS caps, 2 drops for forest, no cutoff count in the reward). **One shared branch `work`.**
- **For the report:** Validation (how we found the spread bug), Challenges.

### 2026-10-15 · Fix round 2: physics fixed, test set frozen
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Claude Code (on Charbel's laptop) | Fix · Build | `7b276c5` … `ffd0eb2`, tag `test-set-v1` | w2-01, w2-02, w2-04, w2-05, w2-09 |

- **What:**
  - New spread engine: per-direction arrival-time accumulator.
  - Reward rewritten; water rule (grass 1 drop, forest 2); units start from bases after an alarm delay.
  - 60-tile Lebanon map bank with geographic hold-out.
  - Test (60) and validation (60) sets frozen.
  - CUDA PyTorch working.
- **Why:** the audit's blockers had to be fixed before anything is trained on the simulator.
- **How:** a cell ignites when the fastest single neighbour path reaches it (minimum travel time). Adaptive sub-steps; caps of tan θ ≤ 1 and 120 m/min.
- **Evidence:** front speed **within ±1 %** of Rothermel (was 4×); point-fire area 0.900πR² vs 0.9003 theory; 100 tests.
- **For the report:** Environment → Fire model; Validation.

### 2026-10-15 · Review round 2 + simulator frozen (`sim-v1`)
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Claude Code + claude.ai review | Fix · Audit | `c11b2fa`, `a079195`, `670b96e`, `57cf1d0`, tag `sim-v1` | w2-03, w3-05 |

- **What:**
  - Water now **delays** fire instead of stopping it.
  - Crew escape bug fixed (crews caught 4 → 0).
  - 75 % daytime starts; Courant 1.0; embers only from flaming cells.
  - Simulator frozen.
- **Evidence:** fire 1,120 steps/s, env 96 decisions/s, 10 workers 415/s (all budgets met, no Numba). Nearest-flames beats do-nothing in **97 %** of validation scenarios. PPO throughput 98 decisions/s **including learning**, so one 2 M-decision run ≈ 5.7 h.
- **Learned:** the amount of water needed per cell is the most sensitive assumption (at 3× water, nearest-flames' benefit halves).
- **For the report:** Results (baselines), Limitations (water assumption), Challenges (Windows BLAS memory crash).

### 2026-10-15 · Viewer: "crash" fixed, RTX measured
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Claude Code | Fix | `f5a169a` … | w2-08 |

- **What:**
  - The "crash" was a North-up sign error (the camera turned away from north and shook).
  - The compass needle was mirrored.
  - Drones are now hidden; wind shows in km/h.
- **Evidence:** on the RTX 4050 the viewer runs at 131–240 FPS (target 60); browser tests 3/3. The earlier 1–2 FPS came from Chrome running on the Intel iGPU.
- **For the report:** Visualization; Challenges (GPU selection on laptops).

### 2026-10-15 · Realism check proposed before training
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + claude.ai | Decision (proposed) | `REALISM_BRIEF.md` | — |

- **What:** measure before training:
  - fire direction end to end;
  - why patches stay unburned;
  - a difficulty profile;
  - a unit-movement and scale audit.

  Then a possible `sim-v2`: up to 3 helicopters and 4 crews, a calibrated easy/medium/hard mix, slow wind changes, OpenStreetMap roads for trucks, episodes kept at 6 h.
- **Why:** Charbel's concern that fires spread against the wind or too fast, that units move unrealistically, and that the task may be unsolvable with 2 crews.
- **Decisions:** all proposed; waiting for the Part A numbers.

### 2026-10-15 · `work` merged into `main` (PR #1)
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel (push) · Antonios (merge) | Build | PR #1 `8330119` (23:29) | — |

- **What:** all of fix round 2, review round 2, sim-v1 and the viewer fixes landed on `main` through a reviewed pull request.
- **Why:** `main` gets milestone merges only.
- **Evidence:** tags `test-set-v1`, `sim-v1` on origin.

### 2026-10-16 · Realism audit Part A: measurements only
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Claude Code (commits in Antonios's name) | Audit | `ff79153`, `249abac`, `1fc6b35`, PR #2 | — |

- **What:** end-to-end fire-direction check, unburned islands, difficulty profile, unit and scale audit (`docs/audit/2026-10-16-realism.md`).
- **Evidence:**
  - **No wind/slope direction bug.** Wind from W → lean 89.9° (data) and 90.4° (screen); 95 % of 60 validation fires lean as predicted.
  - Islands = slow FM8 villages ringed by smouldering cells.
  - Decisions change the outcome in ~65 % of validation scenarios.
- **Problems found (not fixed, they need `sim-v2`):**
  - strong-wind fires ~3× too narrow (8-neighbour grid);
  - **43 % of do-nothing fires reach the window edge** within 6 h;
  - REFUELING shown as REFILLING;
  - trucks drive cross-country (no roads), and the Civil Defense station is a median 0.4 km from the ignition.
- **Decisions:** Part B (B1–B9) waits for Charbel.
- **For the report:** Validation (direction check), Limitations (L3 narrow fires, window size).

### 2026-10-16 · Docs refresh, MIT license, sim-v1 release notes
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Antonios | Build | `c5c32b3`, `450cf98`, PRs #3–#4 | — |

- **What:** docs refreshed from `main` with viewer screenshots; MIT `LICENSE`; `docs/log/RELEASE-sim-v1.md`.

### 2026-10-16 · Unreal Engine 5.8: C++ port of sim-v1 + Python bridge (`unreal/WildfireSim`)
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Antonios + Claude Code | Build | `cae2bb4`, `61340c2`, `8ea5cd5`, `de129f6`, PR #5 | — |

- **What:**
  - The sim-v1 physics, units and env were ported **line by line** to pure C++ (`WildfireCore/Private/Core`), compiled inside a UE 5.8 plugin **and** standalone (`unreal/core_build`).
  - `src/ue_bridge.UnrealWildfireEnv` drives it from Python (headless subprocess or TCP 7777).
  - Step-by-step setup guide added.
- **Why:** to watch the validated simulator in 3D and run it faster, without a second physics.
- **How:** NumPy's dtype rules copied exactly; Python still samples every scenario and exports it as JSON; looks are separate from physics.
- **Evidence:** **13 parity tests: 0 differing cells over 15 whole episodes** (random draws off); C++ 130–384 vs Python 37–80 decisions/s (i5-13420H).
- **Decisions:** D21–D25 (proposed). Q1: crews re-plan every decision (`order_changed` never reset), copied on purpose.
- **For the report:** Tools (Unreal visualisation), Validation (parity).

### 2026-10-17 · Unreal first build + data-driven visuals
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Antonios + Claude Code | Build · Fix | `8bf865e`, `b4120d4` (branch `fix/unreal-visuals`) | — |

- **What:**
  - First UE 5.8 build: 0 errors / 0 warnings, 14.5 min.
  - The washed-out scene fixed (exposure −2 EV, linear vertex colours).
  - Every object's look (4 tree species, maquis, 2 house types, AB 212 + bucket, 4×4 engine, drone, fire) moved into `Content/Visuals/objects.json`.
  - Terrain drawn 4 × 4 finer than the cells.
  - The VisibleSim reference added as a submodule, then untracked (GPL: we copy the design, not the code).
- **Evidence:** ~65 fps at 1600×900 (RTX 4050); `tests/test_ue_visuals.py` (7).
- **Decisions:** D26–D29 (proposed).

### 2026-10-17 · Standalone Unreal simulator copied in (`unreal/Wildfire`)
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Antonios + Claude Code | Build | `5a8f910`, PR #7 (19:25) | — |

- **What:** a **fresh** C++ simulator built from PROJECT.md §5 in its own UE project. It has its own physics, env, baselines 1–5, TCP training server, evaluation commandlet, 16 automation tests, and a rich view (real sun position, 12 km hills, instanced vegetation, Ctrl+click ignition).
- **Evidence:** 780 decisions/s (854 with 10 clients); 70–97 fps on an RTX 3050.
- **⚠️ Audit note (2026-10-17):** **not parity-tested against Python**. Its spread keeps one shared progress value per cell (the rule we rejected on 10-14), and it has no front-speed test. Several rules differ (clock starts at the alarm, empty bucket at start, wind limit, LCES crew rules). → **Viewing and demos only** until it passes the Python physics tests and a validation-set parity check.
- **Decisions:** D30–D57 (proposed, in `unreal/Wildfire/docs/DECISIONS.md`).

### 2026-10-17 · GitHub Actions CI
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Antonios | Build | `45bbf29`, PRs #8–#9 | — |

- **What:**
  - Every PR into `main` runs lint, the contract sync, the C++ core build + self-tests and the full pytest suite, plus a viewer build.
  - A team-rule check **fails the PR** if the frozen sets change, the contract changes without a §16 row, or an experiment folder lacks config/seed/commit.
  - There are also weekly health runs, releases on `v*` tags and Dependabot for actions.
- **Why:** the rules were only enforced by local Claude hooks before.
- **Decisions:** D58 (proposed). **Branch practice is now feature branches + PRs into `main`** (replaces the single-`work`-branch rule; write it down in §11).
- **For the report:** Process.

### 2026-10-17 · Unreal role confirmed + full repo audit + documentation
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + claude.ai | Decision · Audit | `main` @ `806e4b3` (read-only) | — |

- **What:** confirmed Unreal = **visualization** (watch the agent and units, live demo), never the physics authority. Audited `main`.
- **Evidence:**
  - config hash still `018aa74ef341` (= sim-v1);
  - no commit touched `src/fire|units|env`;
  - 133 / 135 Python tests pass on an independent run (1 skipped: SB3 missing; 1 needs the git tag);
  - lint clean, contract in sync.
- **Findings:** see `docs/audit/2026-10-17-repo-audit.md` (standalone simulator untested, 3 viewers, Part B pending, `order_changed`, docs drift, ~20 proposed §16 rows).
- **Docs added:** `ARCHITECTURE.md`, `USER_GUIDE.md`, `JOURNAL.md`, `REPORT_NOTES.md`, docs map.
- **Next:**
  1. Team decides on the standalone simulator's role and Part B (`sim-v2`).
  2. Accept/reject the proposed §16 rows.
  3. Write the learning brief.

### 2026-10-18 · SIM-V2 Phase 0: "the fire went the wrong way" diagnosed
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + Claude Code | Audit | `839ad2a` (report), `7e5aebd` (skills) | — |

- **What:** the web-viewer fire that ran "right of the wind arrow and uphill" (chouf_01 · seed 3 · do-nothing) is **correct physics**:
  the slope beat a light wind. No simulator change.
- **Why:** Charbel doubted the fire direction; SIMV2_BRIEF Phase 0 asks for a diagnosis before any physics change.
- **How:** replayed the recorded frames; re-ran the episode in Python and in the C++ core (headless); measured the lean
  (ignition → burned centroid), φw/φs over 7 × 7 cells at the ignition, and the spread distance in 8 grid rays and 16 sectors;
  compared with Rothermel's wind + slope vector sum; checked the viewer arrow code and ran the browser direction test.
- **Evidence (2026-10-18, i7-13650HX):**
  - φw 2.50 / φs 4.82 → vector sum 11°; lean 13° / 18° / 54° / 44° / 18° at 30 / 60 / 120 / 180 / 360 min;
  - head N 210 m at 60 min, NE 806 m at 180 min; back 30 / 85 m; empty sectors 7 → 1 → 0 of 16;
  - recorded = Python re-run = C++ core: 0 differing cells; browser test 88.8° / 39.0° on screen (expected 90° / 45°);
  - 8 real-tile sample runs: lean within ~7° of the expected direction at 30–60 min;
  - the ignition is a grass strip inside timber (grass head 10–30 m/min, timber flanks 0.2–0.4 m/min) → "forward only" look;
  - the fire reaches the 128-cell window edge at 291 min.
  - `unreal/Wildfire` **not run** (no Unreal Engine on this laptop): same conventions by code review only (not verified by a run).
- **Decisions:** none (measurement only).
- **For the report:** Validation (wind vs slope on real terrain) + Defence Q&A "Why did the fire go right of the wind arrow?".
- **Next:** Phase 1 (16 neighbours, per-fuel smoulder cap, wind random walk).

### 2026-10-18 · Decision: Python is the only simulator; Unreal is demo/visualization only
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + Antonios (decision), Claude Code (docs) | Decision | branch `chore/simv2-phase0` | — |

- **What:** Python does ALL physics, training, testing and evaluation. Unreal (and its C++) is for demo and visualization only:
  it replays Python episode files (format v2) and, for the live demo, draws frames that Python (env + model) streams over the
  existing TCP bridge. `WildfireCore` is frozen at sim-v1: no more ports.
- **Why:** sim-v2 changes many things (16-neighbour spread, roads, sensors, contract v2). Porting each one to C++ with exact parity
  would roughly double the physics work before the Nov 22 deadline, for a viewer. One implementation is one thing to test and defend.
- **How:** `tests/test_ue_core.py` skipped ("WildfireCore frozen at sim-v1, decision 2026-10-18"); CI keeps only a compile check of
  the C++ core (no parity, no self-tests, which read the current configs); `/parity-port` marked legacy; SIMV2_BRIEF rule 1, S1,
  Phases 1/4/4b/7, ARCHITECTURE, USER_GUIDE, CLAUDE.md, nested CLAUDE.md files, skills and agents updated. Docs map files moved
  from `docs/audit/` to `docs/`.
- **Evidence:** PROJECT.md §16 row D59 (✅ team); `docs/knowledge/implementation-decisions.md` D59.
- **Decisions:** D59 ✅ team (both students).
- **For the report:** Tools & process + Challenges ("two physics implementations could drift" → froze the copy).
- **Next:** Phase 1 on `feat/simv2-phase1`, Python only.

### 2026-10-18 · SIM-V2 Phase 1: 16-direction spread, wind walk, smoulder-cap mechanism
| Who | Type | Commits / tags | Tracker tasks |
|---|---|---|---|
| Charbel + Claude Code (+ physics-reviewer) | Build · Fix | `f181edc` (diag script), `77ef749` (physics), docs commit | — |

- **What:** S2 16 spread directions, S9 wind random walk, S10 per-fuel smoulder cap (mechanism; values unchanged). Python only (D59).
- **Why:** sim-v1 fires were up to 2.85× too narrow and some directions spread at 59 % of their Rothermel rate.
- **How:** knight moves with a via-cell barrier rule; NumPy speed rewrites proven behaviour-neutral (8-direction mode = sim-v1 bit
  for bit); OU wind process with its own generator; before/after with `scripts/diag_fire_direction.py`.
- **Evidence (2026-10-18, i7-13650HX):** every compass ray ≥ 0.95 of its ellipse rate (was 0.59); L/B ratio FM1 5 m/s 1.21 → 1.02,
  FM1 10 m/s 2.85 → 1.71, FM4 5 m/s 2.02 → 1.28, FM4 10 m/s 2.63 → 2.63; Phase 0 lean at 60 min 21° vs 11° expected (±15 ✓), empty
  sectors at 180 min 1 → 0; edge reach 43 % → 48 %; fire 1,032 → 1,080 steps/s, env 78.7 → 54–61, 10 workers 394 → **213 (< 300)**.
  Tests 163 passed · 3 xfail · 13 skipped (parity).
- **What went wrong and was caught:** a fire box 1 cell too small halved a knight-bearing head (new test); a 90/180-min grass cap
  stopped grass→forest spread (planar test, then the physics reviewer on slopes) → all caps back to 360; the reviewer's thinner-band
  rule broke the 16-gon (area test) → reverted, cost documented.
- **Decisions:** §16 rows D60–D64 (proposed) + open questions (target-fuel cap, L/B > 4, throughput).
- **For the report:** Environment (16 directions, wind walk) · Validation (L/B and direction tables) · Challenges (three caught bugs) · Limitations (L/B > 4).
- **Next:** team decisions on the open questions, then Phase 2 (window size by edge reach).

### 2026-10-21/22 · SIM-V2 Phase 1b: closing the physics before training
- **Problem:** after Phase 1, cells at the fire edge stayed "burning" for up to 6 h next to slow fuel (1,265 cells in a
  village run, including grass), long fires were still too narrow, training scenarios differed from the validation mix,
  embers flew at most 150 m, and the 10-worker speed was below 300 decisions/s.
- **What we did:** a target-fuel smoulder rule. A cell stays lit only for a front that arrives within X minutes of the end
  of its flaming time. We measured X = 60/120/240 on the validation set and the team picked 120: 63 % fewer phantom flames,
  villages still burn, burned area −4 %. Float32 for the 16-direction ROS step (+9 % single env). The L/B > 4 limit is
  accepted and stated. Training now samples second fires, wind shifts and night starts at the validation rates. Crown
  fires spot up to 600 m.
- **What went wrong first:** counting X "from now" let a cell chain one front after another for 340 min. A test caught
  it. Benchmarks on battery were 3× slow. Our first before/after benchmark accidentally ran edited code.
- **Learned:** measure the thing training does. The benchmark divides by the slowest worker, but training workers never
  wait (324 vs 282 decisions/s on the same run). New random draws must not move the old ones (own generator), or recorded
  scenarios stop replaying.
- **Evidence:** `docs/audit/simv2/phase1b.md`, `experiments/2026102*_diag_smoulder_*`, `…_diag_fire_direction_*_f32`.

### 2026-10-22 · SIM-V2 Phase S: PPO smoke test
- **What:** a first MaskablePPO run (100k decisions, 10 workers, GPU) to prove the training pipeline end to end before
  the environment is frozen. Not a result.
- **Why:** if masks, logging, checkpoints or evaluation are broken, we want to know now, not in the first overnight run.
  It also gives the only speed number that matters: decisions per second while learning.
- **How:** a small CNN reads the 14×128×128 map down to the 8×8 sector grid (SB3's default would flatten it into a
  15 M-parameter MLP). A wrapper counts masked actions before the env could silently replace them. The trained model
  is evaluated on the validation set next to baselines 1–3 through the normal harness. Then a timing breakdown.
- **Evidence:** `docs/audit/simv2/phaseS.md`, `experiments/20261022-0945_ppo_smoke`, `…-1009_eval_val_ppo_smoke`.
  0 masked actions, identical reload, value function learns (explained variance 0.01 → 0.86), PPO = do-nothing on val
  (expected after 100k). **73.5 decisions/s → 2 M decisions ≈ 7.6 h**, 4× below the 300 budget.
- **Learned:** the pool benchmark (279–342) does not predict training. In `SubprocVecEnv` all workers step in lock-step
  and wait for the slowest fire, observations cross pipes, and the forward pass and update don't overlap with stepping
  (17 s + 11 s + 9 s per 2,560 decisions).
- **Decisions:** team 2026-10-22: benchmark prints both numbers, the smoke test decides, no Numba; timber backing
  abandonment accepted (L5). Open: how to handle 7.6 h per 2 M (phaseS.md §5; recommended PPO-side speed work first).
- **Next:** Phase 2 (simulation window), then re-measure training speed.

### 2026-10-22 · SIM-V2 Phase 2: bigger area, escape rule, training speed
- **What:** measured how big the simulated window must be, decoupled the physics window from what the agent sees
  (contract v2: W × W window, 2 × 2 pooled grid, 8 × 8 sectors of W/8), added the escape rule, and tuned PPO speed.
- **Why:** half of the validation fires reached the 3.84 km window edge, where cells stop burning, so losses outside were
  free; and training at 73.5 decisions/s was too slow.
- **How:** an edge-reach sweep over 128–256 cells on the frozen val set (tiles rebuilt at 384² around the same centres);
  interleaved 20k PPO runs; a per-part profiler; baselines re-measured with escape.
- **Evidence:** `docs/audit/simv2/phase2.md`, `experiments/20261022-1115_diag_window_phase2_sweep`, `…ppo_smoke_p2_*`,
  `…eval_val_cells{128,192}`, `…1338_ppo_smoke_p2_final_W128`. No window ≤ 256 kept edge reach ≤ 20 % (35 % at 256).
  128/64 trains at 136 decisions/s (2 M ≈ 4.1 h), 192/96 at 75. Escape rate: 53 % do-nothing, 47 % nearest (128).
- **Decisions:** team: window/obs as config, pick by speed (192 only if ≥ 100 dec/s) → 128/64 by the rule (pick pending);
  escape = terminated + C_escape (10,000 placeholder). Proposed: v1 mirrors frozen, 384² val tiles, border margin, speed settings.
- **Learned:** wind-driven runners outrun any window we can afford, so the task has to be framed (initial attack); a silent
  "no data = sea" fallback built a flat tile; back-to-back laptop runs drift 15–25 %, only interleaved comparisons count.
- **Next:** the team picks the window; then Phase 4 (fleet/statuses) on top of contract v2.

### 2026-10-22 · Phase 2 close-out: acceptance table, brief revised
- **What:** one script that says PASS/FAIL for every sim-v2 requirement (physics, difficulty, speed, pipeline), run once
  at the window we aim for (192); the brief updated with the team's decisions; every doc checked.
- **Why:** "is sim-v2 ready?" needs one answer the team can re-run, not numbers spread over phase reports.
- **How:** `scripts/acceptance.py` re-uses the existing diagnostics; difficulty on the 60 validation fires + 60 sampled
  training fires; a 20k PPO smoke run for speed, masks and reload; the full test suite.
- **Evidence:** `docs/audit/simv2/ACCEPTANCE.md`, `experiments/20261022-1627_acceptance_W192`: 9 PASS / 5 FAIL.
- **Decisions:** team: aim 192/96, pick after a Numba step; Numba for that step only; freeze Oct 29; Phase 5 adds a
  sturdier escape rule, labelled scenario mix and C_escape calibration. Proposed: how each target is measured (D78).
- **Learned:** compare raw numbers with targets: "≥ 0.95" had been a rounded 0.947 for four days. The training mix is
  harder than validation mostly because the held-out Bentael tile is easier (28 % vs 65 % escape), not because of the sampler.
- **Next:** Numba + window pick (needs OK), then Phase 4.

### 2026-10-24 · Speed step: window 192, optional Numba, threat map on the pooled grid
- **What:** verified what Antonios merged; the team picked window 192 and a speed budget for it; made the env faster without
  changing what it computes (Numba), and the threat map cheaper by computing it at the resolution the agent sees.
- **Why:** 192 is the only window where the difficulty targets pass, but it trained at 75–84 decisions/s.
- **How:** `src/accel.py` (compiled fire front + truck Dijkstra, NumPy fallback), a fixed tie rule for equal routes,
  `scenario.threat.pool: 2`; proof by `scripts/check_accel.py` (5 long val fires identical minute by minute) and
  `scripts/compare_threat.py`; 3 alternating PPO and 1-env runs per setting on AC + "Best performance".
- **Evidence:** PPO 74.6 → 75.7 (Numba) → 92.3 (+ pooled threat); 1 env 41.2 → 53.1 → 59.9; acceptance run 3: 11 PASS ·
  2 ACCEPTED EXCEPTION · 1 FAIL (`docs/audit/simv2/ACCEPTANCE.md` §4).
- **Decisions:** team: 192, budget 75 / 30, exceptions, D78, D79–D85, freeze Oct 31 – Nov 1. Proposed: D86–D88.
- **Learned:** Numba sped up the env by 29 % but not training: at obs 96 the learner is the bottleneck. A smaller graph
  is not faster if building its inputs costs as much. Changing the window quietly shrank where training fires can start.
- **Next:** team to schedule the 384² tile rebuild (test + bank); Phase 4 (needs OK).

### 2026-10-25 · Tiles at 384² with an identical centre; why train and validation differ
- **What:** rebuilt the 60 training tiles and the 2 test tiles at 384² around the same centres, so a 192 window can move;
  checked cell for cell that the old 256² is unchanged; re-checked the 3 km hold-out; re-ran acceptance.
- **Why:** at 256² every training fire started in the central 65 × 65 cells and 54/60 test fires could not replay at 192.
- **How:** the centre is read on its own 256 grid (D90), bank tiles too close to a held-out tile are built smaller (D91),
  the six source files downloaded once (233 MB); `scripts/check_tile_centres.py`, `scripts/diag_train_val.py`.
- **Evidence:** 62/62 tiles identical in every raw layer; 65/65 training tiles ≥ 3 km; 60/60 test fires fit; 53/60
  training fires start outside the old box; acceptance run 4: 11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL (67 vs 40 %).
- **Decisions:** team: D86–D88 accepted, push, tag (local). Proposed: D90, D91.
- **Learned:** "same place, bigger frame" is not automatic: the reprojection depends on the frame. A FAIL can be in
  the yardstick: the validation set is two-thirds one easy region.
- **Next:** team: D90/D91, how to measure train vs val, val tiles, tag push; then Phase 4 (needs OK).

### 2026-10-27 · Antonios: the web viewer gets real roads, a detailed world and realistic water
- **What:** OpenStreetMap roads drawn in the viewer, the land around the window drawn like the window, water tanks at the
  roadside, wave/particle water, the viewer served by the project website (D93–D97, proposed); `web-viewer-v1.1.0`.
- **Why:** the demo should look like Lebanon, and the website should show the simulator.
- **Evidence:** release notes `docs/releases/web-viewer-v1.1.0.md` (47–84 FPS on an RTX 3050 laptop, High).
- **Learned (found 2026-10-29):** everything is visual; the viewer still plays only sim-v1 episodes, and it re-routes
  trucks on roads the simulator does not have — the picture can disagree with the simulation.

### 2026-10-29 · Verification, team decisions, Phase 4 design
- **What:** verified main after Antonios' merges; team decisions; started `feat/simv2-phase4` with housekeeping and a
  2-page design for realistic units.
- **Why:** freeze is close and Phase 4 had not started; the viewer could not play the current simulator.
- **Evidence:** pytest 274/13/3; acceptance unchanged from run 4; browser: "uses contract v2, the viewer expects v1";
  unit audit (no teleporting, refuel shows REFILLING, crews walk through impassable cells, synthetic dips up to 11.4 km).
- **Decisions:** ✅ team: web viewer = demo viewer, Unreal frozen (D98); fleet 3·4·3·3 (D99); freeze Nov 6; PR-only
  merges; alpha.2 pushed. Proposed: Phase 4 design (D100).
- **Learned:** a cache keyed only by name silently survives a change of frame (roads stayed in the 256² frame).
- **Next:** team review of `phase4_design.md`, then 4b (geography in the sim).

### 2026-10-30 · Phase 4b: real roads, bases and dip sites in the simulator
- **What:** OSM road layer in the sim (with a frame check on the caches), a road graph, the nearest real Air Force
  base, real dip sites (sea, Qaraoun, Chabrouh, window water), water points on the road.
- **Why:** random bases and dips are not defensible; the road caches were in the wrong frame (1.92 km) and too small.
- **How:** `roads.fit_roads_to_tile`, `places.py`, `roadgraph.py`; switch `real_geography.enabled`.
- **Evidence:** 18 new tests, 292 passed; per-tile table (`phase4b.md`): Bentael → Hamat 17 km / sea 4 km, Chouf →
  Beirut 20 km / Qaraoun 12 km; 18 bank tiles > 30 km from any dip. Baselines on val: nearest-flames paired value
  saved 529 → 125; acceptance row 77 → 62 % (FAIL).
- **Decisions:** proposed D101; team: the 70 % row, extra dip sites, bank road downloads.
- **Learned:** realism costs the scripted response a lot: water and bases are far in much of Lebanon.
- **Next:** team review; then 4c (unit types, 13 slots).

### 2026-10-30 · Phase 4c: four unit types in 13 fixed slots
- **What:** helicopter · engine · hand crew · drone in 13 slots (3 · 4 · 3 · 3); an episode's fleet fills some of them;
  absent slots masked to one no-op action; fleet sampler for training, `--fleet` for hand-picked runs. Plus 9 extra
  sourced dip sites.
- **Why:** D99 fleet; one policy must work for every fleet size, so the action shape is fixed.
- **How:** `contract.FLEET_SLOTS`, `src/env/fleet.py`, `env.slot_units`, `src/units/handcrew.py`.
- **Evidence:** `tests/test_fleet.py` checks all 320 fleets; garbage actions in absent slots change nothing; 300 passed.
  Dip sites: all 18 far tiles closer, 11 now within 30 km.
- **Decisions:** proposed D102.
- **Learned:** a variable number of random draws shifts every later draw: give optional parts their own streams.
- **Next:** 4d movement (engines on roads, hand crews walking, helicopter dip choice).

### 2026-10-30 · Delivery: team decisions, data in git, viewer guide
- **What:** recorded D103–D107 (fixed fleet with crews on foot, escape ending, Phase 5 direction, interception a must and
  drones as front-following scouts, data in git); committed all tiles and road caches; START_HERE.md + viewer guide.
- **Why:** both teammates (and the viewer) need the same data and one entry point before the freeze.
- **How:** `.gitignore` exceptions removed; guides checked line by line against `web/src`, `src/env/recorder.py`, `src/contract.py`.
- **Evidence:** 53.4 MB data, largest file 0.67 MB (no LFS needed); full pytest green.
- **Learned:** the guide had promised fields (`crew`, 9 statuses, `format_version`) that the recorder does not write yet; it now
  says which arrive with 4e/4g.
- **Next:** 4d movement (on OK).

### 2026-11-03 · Phase 4d + 4e minimum: engines on roads, crews on foot, interception
- **What:** engines drive only on OSM roads and their crews walk out to cut line; no stacking; fleet 3 · 4 · 0 · 3; three new
  statuses; repeated orders keep their job; helicopters and engines aim where the fire will be on arrival.
- **Why:** D100/D103/D106. Trucks crossing forest at 13 km/h and four engines on one path were the two most visible
  unrealistic behaviours of the 2026-11-03 verification.
- **How:** road graph + route re-plan; walk router (passable cells, Tobler); claims shared between engines; arrival map =
  (1 − threat) × 360 min.
- **Evidence:** 3 val fires × 2 policies: 0 off-road truck minutes, 0 crew minutes on impassable cells, 0 stacked parked engines,
  0 speed-cap violations; drops ahead of the front 98 %; val eval nearest vs do-nothing value lost −507 [−908, −137].
- **Learned:** (1) a flag that is never reset (`order_changed`) silently turned "keep doing it" into "start over"; (2) OSM
  roads rasterised to 30 m break into pieces, so a truck could not reach half the window; (3) with interception the 2-cell
  safety rule is too short: arrival time is the better trigger; (4) per-minute Python loops over ~1,000 water points cost
  half the speed.
- **Next:** 4f–4h and Phase 5 on OK; open: engines caught at stations that lie inside the early fire (frozen val stations).

## 2026-11-08: realism check, viewer connection, plan
- **What:** checked whether the viewer shows the real simulator, and how realistic fire, water and units are; wrote the plan
  to the freeze (`docs/audit/simv2/realism_check_2026-11-08.md`).
- **Found:**
  - the viewer is a faithful replay of Python (the "JavaScript physics" is a cosmetic water-ripple model);
  - "too fast" is mostly the playback speed ("5×" = 300× real time);
  - the maps look wrong because the demo episodes use training-time rotation/flip, and only the 5.76 km window is real;
  - **water only delays the fire:** a cell put out by water gets its full fuel back after 30 min, 64–95 % of wetted cells
    burn later, and the nearest baseline never cuts line;
  - the hose reaches 90–127 m from the truck.
- **Learned:** separate "what Python computed" from "what the viewer adds" before judging realism: a truth view and an
  automatic viewer ↔ Python check come first (P0).
- **Next:** team decisions on water (put-out cells stay out, longer/fading wet, containment targets), hose model,
  `line_ahead` baseline, demo recorded with variation off; new freeze ~Nov 14–15; Unreal stays frozen.
