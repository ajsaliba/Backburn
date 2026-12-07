# STATUS — where we are (read this first after a context compaction)

**2026-12-07, second test use done (`work/2026-12-05`, local):** rules committed before the run (94fbea1). test-v2: L1 (final) −3.697 vs nearest −3.587, paired −0.110 (CI −0.477 … +0.256) = tie; +0.070 (CI +0.007 … +0.133) without `test_damour_test_27_v2`; L1 − lab PPO +0.212 (CI +0.100 … +0.324) beats; U1b best mean −3.437 (tie); R1 loses to nearest (−0.173). Hard test: every policy ties nearest. Baselines reproduced fire for fire. Deviations: LA(U1b) dropped on the hard test (team); 3 unfinished runs rerun in new folders (2 pool hangs, 1 laptop bluescreen 0x4E on a CPU-only run; ABANDONED.txt each). Master doc §5.3 filled; figures (training curves, reward terms val/test, val-v2 journey) in `docs/report/figures/`. Next: demo replays, pack, push docs to `results/2026-12-05`, live trained commanders, demo videos.

**2026-12-06, final push STEP 2 (`work/2026-12-05`, local, tag `lei-step2`):** PPO-LEI driver `experiments/20261206-1310_lei/lei.py` built and smoke-tested end to end (3 smoke rounds; fixes in the plan's update section: return-to-go bootstrap at the 6 h cut-off, 6 play workers, model_meta for distilled models). Waiting for the team's "go" on the pre-flight check; then `lei.py --round 1` (~5 h), stop after round 1 and after round 2, extension only after the round-2 go.

**2026-12-06, final push STEP 0 + 1 (`work/2026-12-05`, local):** plan `docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md` (D238 Monday test plan with fallback lookahead(R1), D239 PPO-LEI with gates and STOP rules, D240 learner device; all proposed). Speed (`experiments/20261206-1215_speed_profile/`): CPU learner 14.4 decisions/s at 8 or 10 envs (half the time is the PPO update), 16.4 at 12 envs but ~0.6 GB RAM left; CUDA learner 30.2 (update 83 s → 8.5 s per rollout). `finetune.learner_device` cpu | cuda | auto; after an unfinished CUDA attempt the supervisor continues on the CPU. Next: PPO-LEI build + smoke round, pre-flight check, wait for go.

**2026-12-06, sweep R2 done, sweep closed (`work/2026-12-05`, local):** R2 = fine-tune from PPO best `full_3366240`, anchored to it (β 0.05, lr 1e-4, ent 0.005), 259 k decisions in 5.0 active h on CPU. R2 −1.273 on val-v2 = its start (+0.003, only 8 of 60 fires differ); the lookahead with R2's critic −1.031 = the Phase 3.1 lookahead, −0.10 vs lookahead(R1) (CI −0.17 … −0.03). R3 skipped. **Final commander chosen on val: lookahead(R1), −0.929** (+0.16 vs nearest, CI crosses 0; +0.04 without `val_akkar_01_06_v2`, which alone gives +7.0). Run: Windows Update restarted the PC at 03:39 (planned, not a crash), resumed from 112,640; paused at 243,200; finished by the 5 h limit. D237 accepted. Backup of docs + code pushed to `results/2026-12-05` (6f297db). **Next: team OK on `docs/audit/fine_tuning/NEXT_STEPS.md`** (D238 final = lookahead(R1), one labelled test-v2 run, demo replays, report/slides). Reports `docs/audit/fine_tuning/SWEEP_R2.md`, `NEXT_STEPS.md`.

**2026-12-06, sweep R1 done (`work/2026-12-05`, local):** R1 = fine-tune from the DAgger clone, anchored to it (D237), 261 k decisions in 4.8 h. R1 alone −1.202 on val-v2: +0.03 over its start (tie), −0.12 vs nearest (CI −0.20 … −0.04, worse). The lookahead with R1's actor + critic is the best commander so far, −0.929: +0.35 vs PPO best (CI +0.11 … +0.59), +0.10 vs the Phase 3.1 lookahead (CI +0.02 … +0.17), +0.16 vs nearest (CI −0.08 … +0.39, tie); it picks line_ahead 45 % of the time. The GPU crashed 3 of 4 attempts (2 dying env workers, 1 PC reboot); finished on CPU; resume worked. **Next: R2, waiting for the OK** (CPU recommended). Report `docs/audit/fine_tuning/SWEEP_R1.md`.

**2026-12-05, fine-tune Phase 3 (lookahead, clone, crash-safe fine-tune; `work/2026-12-05`, local):** lookahead commander −1.025 on val-v2: ties nearest (+0.06, CI −0.19 … +0.31), beats PPO best (+0.25, CI +0.02 … +0.48), 1.8 s/decision (D234). Doctrine = nearest (+0.0008; village rule never fires on val-v2, D233). DAgger clone of nearest −1.236: +0.20 over the run's clone (CI +0.04 … +0.36), still −0.15 below nearest, so below the −1.2 bar (D236); 3.2c skipped. Fine-tune mode with 30-min checkpoints, resume and a supervisor (D235), crash test passed on CPU (killed at 2,560 → resumed → 15,360; a false restart after a shutdown crash found and fixed). The laptop bluescreens under PPO on its GPU (3×, PCIe WHEA errors): fine-tune here only on CPU (14–15 decisions/s). **Next: 3.4 overnight sweep R1–R3 from `full_3366240`, waiting for the go** (laptop CPU ~21 h, training PC ~12 h est.). Report `docs/audit/fine_tuning/PHASE3_2026-12-05_lookahead_clone_finetune.md`.

**2026-12-05, fine-tune Phase 2 (hidden-bug checks):** no bug. Masks reach `predict()` on every path (0 masked picks, the unmasked arg-max is never forbidden); training and evaluation observations are identical bit for bit; stochastic play is not better (−0.11, CI −0.31 … +0.09). The gap starts at the BC clone: rebuilt exactly (same 238 episodes), it scores −1.437 on val-v2 vs nearest −1.085 (paired −0.35, CI −0.55 … −0.15); PPO gained +0.16 over it. The clone copies modes 100 % but follows only 7.6 % of nearest's sector moves (keep bonus +4 hides a network that gets the sector right 55 % without it; more epochs or no bonus do not play better). Phase 3 recommendation: anchor to the start model, not the clone. Phase 4 crash-safety plan added to the plan. Report `docs/audit/fine_tuning/PHASE2_2026-12-05_hidden_bug_checks.md`.

**2026-12-05, fine-tune plan (Phase 1 of the fine-tune session):** findings documented and the plan written (`docs/audit/PLAN_FINETUNE_2026-12-05.md`, D230 plan · D231 `ppo_lookahead` · D232 second-test-use rule, all proposed); report notes got the results row, the paper framing and limitations L-RL1–6. The validation report, its tables/plots and the four evaluation scripts are on branch `results/2026-12-05` (from `origin/main`, pushed for review; no experiments, checkpoints, zips or replays). Next: Phase 2 hidden-bug checks (masks, deterministic vs stochastic, train vs eval observation, BC-only score), no training.

**2026-12-05, training validated (`work/2026-12-05` = main `aab49e1` + `phase5/rules`, local, not pushed):** one 72 h run arrived (seed 1, Antonios' PC, sim-v3 `2e1cadb` + `decisions_per_s 24` from its calibration; 6.22 M decisions, 69 h, all stages; `experiments/20261125-1532_commander`; delivered files in `Training/`, gitignored). Evaluated in a worktree at `2e1cadb`. Critic learns (EV 0.97), no collapse; learning stops after ~2–3 M decisions. Best checkpoint on val-v2 = `full_3366240` (−1.276; final −1.326; nearest −1.085; do-nothing −2.645). **Final test, once:** test-v2 PPO best −3.909 vs nearest −3.587 (paired −0.32 ✔ worse), line_ahead −3.573, do-nothing −4.409 (+0.50 ✔ better); hard test dominated by escapes (PPO best −56.4, nearest −53.2). Behaviour flags: 7–15 % of drops > 150 m from flames, few re-orders (7–10 %), few head-side orders in strong wind, misses easy engine kills. Seed 0 missing; checkpoints 4.37 M / 4.87 M corrupt in transfer; trained model not in live mode (architecture decision); 8 validation replays in a separate commit (viewer-truth CI would fail on them). Report `docs/audit/TRAINING_VALIDATION_2026-12-05.md`.

**2026-11-24, Phase 5 + sim-v3 (`phase5/rules`, pushed with tags `sim-v3` and `test-set-v2`, not merged):** D216–D225 accepted, D226 proposed. Contract v3 = the Phase 5 reward terms (D221); escape penalty also ≥ 3 × the burn-on estimate, so escaping is never cheaper than burning on (hard v1 val 16/23 → 0/23, D225); measured reward scale, val-v2 evaluations + health flags, loader refuses other contracts (D223); abstract MDP: Q-learning −1.55, value iteration −1.91 on val-v2 vs nearest −1.09, do-nothing −2.65 (D224); KL penalty towards the BC policy (β 0.5 → 0 over 20 %) and entropy 0.002 → 0.0005 (D226); `sim_version` 3, tag `sim-v3`. 30-min learnability (`experiments/20261124-1620_commander_learnability`): explained variance 0.65 → 0.93, PPO −0.51 vs nearest −0.45 on 12 val-v2 fires (not yet better than its teacher). Tests 474 passed, 2 xfailed. Open: `budget.decisions_per_s` (75 planned, this PC measured 33.1) from the slower PC × 0.95, then the two 72 h runs. Report `docs/audit/simv3/PHASE5_REPORT.md` §1–§3.

**2026-11-12, architecture lock (`refactor/training-slot`, local, not committed):** D169. The architecture after D168 is frozen in `docs/system/architecture.lock.json` (per component: registry entry, public interface, names it imports from other components; 6 old private imports in scripts allowed). `check_architecture.py` compares code and lock (`--component`, `--file`, `--write-lock --decision`). GitHub: `architecture.yml` (17 component checks + whole system), PR rule (decision + label `architecture-change`). Claude: guard asks before architecture edits, edit hook checks the component, Stop/SubagentStop gate, skills `/architecture-guard` and `/architecture-change`. Mutation test: a new public function, a changed signature, a new cross-component import, a private import from a script and a registry edit were all caught. Tests: 430 passed, 0 skipped, 3 xfailed (full run 2026-11-12); ruff clean; architecture and component-docs checks OK. On GitHub (2026-11-12): merged as #54; label `architecture-change` created and applied; CI fix #55 (docs check and gitignored folders); `main` protected (PR required; Team rules, Title + description, Architecture / * required).

**2026-11-12, training slot (`refactor/training-slot`, from `perf/system-design-pass`, local, not committed):** D168. All training code removed on request (RELAY `relay.py` / `relay_batch.py` / `compact_obs.py`, `features.py`, `policy.py`, `ppo_smoke.py`, `ppo_throughput_check.py`, `relay_barrier.py`, their tests; code in `ef67fee`). COMMANDER stays as the one training component, `planned: true`, owning `src/agents/` (docstring only) with its allowed imports declared; the architecture check fails once that folder holds code while still planned. `LOADERS` empty (one line plugs a trained model in, tested with a fake loader); `src/parallel.py` → AFTERBURNER; acceptance training rows NOT RUN; SB3 truncation test → library-free. Dead code removed: `effective_wind_ft_min`, `burning_mask`, `direct_min`/`indirect_min`, `WildfireEnv._seed`. Tests: 395 passed, 0 skipped, 3 xfailed (full run 2026-11-12 + rerun of the 3 tests fixed after it); ruff clean; contract sync, architecture and component-docs checks OK. Next: team review of D168 with D158–D167; the training component follows `docs/system/EXTENDING.md` §4.

**2026-11-12, architecture pass (`perf/system-design-pass`, local, not committed):** D163 unit registry + unit
capabilities (no `isinstance` / `if type` in the env, observation, recorder, `run_set`), D164 one policy interface and
registry (`src/policies.py`; a trained model plays through `get_policy("ppo:<path>")`), D165 dependency rule checked by
a test (`depends_on` in `components.yaml`, `scripts/check_architecture.py`; 2 import cycles removed), D166 logistics
placement in `src/env/logistics.py` (env 721 → 605 lines). No behaviour change: 9 episode fingerprints (masks, actions,
observations, rewards, info, recorded frames) byte-identical before/after. D167 cleanup: mock env, `measure_demo_fires.py`,
`scenario.tiles_split`, `save_map_json` and the second policy lookup removed; living docs checked for stale paths
(23 fixed). Tests 398 passed, 3 skipped, 3 xfailed (pytest summary, 2026-11-12); ruff clean; contract sync OK. Guide: `docs/system/EXTENDING.md`. Web viewer and site untouched. Next: team review of D163–D166;
try one real checkpoint through `ppo:<path>` on the RTX laptop (PyTorch is not installed on this machine).

**2026-11-11, system design pass (`perf/system-design-pass`, from `chore/remove-unreal`, local):** D158 exact route memo
(identical fingerprints, −6/−9 % per decision), D159 RELAY batched workers + per-process tile cache (lockstep model
+22 % at the same RAM), D160 18 named components with plain + technical docs (`docs/system/`), skills `/component-docs`
`/system-design`. Tests 381 passed + new memo/RELAY/doc tests. Next: confirm D159 with `ppo_smoke.py --workers 10
--envs-per-worker 4 --n-steps 128` on the RTX laptop; merge `chore/remove-unreal` first (D157).

**2026-11-08, latest:** `main` has #49 (D139, D140: fleet 3 · 4 · 3 · 3). `feat/site-ops-console` (on top of it, not yet committed): website and viewer design D141–D144, demo episodes re-recorded with the current simulator and site facts updated (D145).

**2026-11-08, Step 2b (`fix/engagement-doctrine`, PR to `main`):** doctrine and hand crews built, tests green. 0 crews caught on the 4 demo fires; 7 on 30 validation scenarios (4 on `main`, same rate per crew). Env about 18 % slower (interleaved). D139 and D140 wait for Charbel: see `batch1_report_2026-11-12.md` §8.
**2026-11-08 later, Batch 1 after Charbel's review:** D135 ✅. Step 0 speed: cause = env reset (`window_roads` loop, #46) → `perf/reset-speed` (`e2c2774`, `bdf65a1`, D137, from main): 21.7 → 31.9 decisions/s (interleaved A/B). Step 2 final on `fix/hose-final` (`a4908be` … `e7ea390`, from `fix/water-control`, D136): 90 m straight hose, 3 min set-up, crew recorded at the nozzle, 5 + 3 safety fixes, 0 crews caught, but engine effectiveness down ~6× (decision open, report §4). Tests 325/13/3/0. Plans updated on `docs/realism-plan-2026-11-08` (`d39bdfb`). Nothing pushed. Next: Steps 3–7 (tomorrow).
**2026-11-08, simv3 Batch 1:** Step 1 water control DONE on `fix/water-control` (local; D135 ✅ accepted by Charbel 2026-11-08, merge-ready once pushed); Step 2 hose-on-foot WIP on `fix/hose-reach` (`44775ff`, do not merge, lowers effectiveness); Steps 3–7 not started; Step 0 push blocked. Report `docs/audit/simv3/batch1_report_2026-11-12.md`. Decision needed on Step 2. Speed: main 22.8 dec/s (< 30).
**2026-11-08:** `main` `92bf81f` has #45 (4d/4e), #46 (D121 several fires, D122 episode format v2 = 4g, live mode D124, viewer
D125–D132), #47 (D133). Tests 318 passed · 13 skipped · 3 xfailed. Realism + viewer check and the PLAN: `docs/audit/simv2/realism_check_2026-11-08.md`
(viewer = replay of Python's recordings, exact to 0.01 ha; demo maps rotated by map variation; default speed "5×" = 300×
real time; water only delays: put-out cells come back as fuel after 30 min; the nearest baseline never cuts line; hose
reach 90–127 m). Freeze Nov 6–7 missed → ~Nov 14–15. Vendored design skills in `.claude/skills/` (D134 proposed).
Branch `docs/realism-plan-2026-11-08` (local, not pushed).

**Updated:** 2026-10-30 (PLAN UNTIL TRAINING; **window 192**, **freeze Nov 6 (hard)** (team 2026-10-29), then training)
**Branches:** main `9c528ed` has Phases 0–2, speed (#28), tiles384 (merge `235741e`) and Antonios' `feat/viewer-roads`
(merge `3389bbd`, D93–D97, `web-viewer-v1.1.0`). Team 2026-10-29: merges into main **only through PRs**. **Current:
`feat/simv2-phase4`** (from main; pushed 2026-10-29 with OK up to the D100 acceptance; 4b commits local). **Tags:** `test-set-v1`, `sim-v1`, D65 tags incl.
`python-sim-v2.0.0-alpha.2` (pushed 2026-10-29), `web-viewer-v1.1.0`, **`python-sim-v2.0.0-alpha.3` NOT TAGGED** (checked 2026-11-03: the tag was never created; LATEST back to alpha.2) (2026-10-30: release PR `chore/release-python-sim-v2.0.0-alpha.3` brings `feat/simv2-phase4` into main, Phase 4a–4c, `config_hash 2d7e4bfa5d95`, LATEST; tag the PR merge commit after merging).
**Roles (team 2026-10-29):** Phase 4 simulation = Charbel (Python); viewer = Antonios (`web/`, the demo viewer, D98).
The viewer draws only Python's recorded paths.
**Plan order:** 1b ✅ → S ✅ → 2 ✅ → speed + 384 tiles ✅ → 4a design ✅ (D100 team) → 4b geography ✅ (D101 ✅ team 2026-10-30) → **4c unit types + 13 slots ✅ (D102 proposed, review)** → 4d–4h units →
5 calibration → 6 freeze (**Nov 6**) → 7 web viewer on format v2 (Antonios, in parallel).
**2026-11-03 Phase 4d + 4e minimum on `feat/simv2-phase4d` (from main `298a7f3`, LOCAL, not pushed):** engines on roads only, crews on foot, fleet 3 · 4 · 0 · 3 (D119 proposed); statuses WAITING/REFUELING/CAUGHT, orders persist, interception (D120 proposed). Tests 311/13/3/0, config_hash `3d89e1804f6c`, 1 env 38.8 dec/s at W 192. Report `docs/audit/simv2/phase4_progress.md` §3–5. Next (on OK): 4f–4h, Phase 5.
**Delivery 2026-10-30 (team decisions D103–D107, `PROJECT.md` §16):** D102 accepted; fleet fixed 3 heli · 4 engines (crew on foot) · 3 drones (hand-crew slots absent; code default switches in 4d); escape = terminated + penalty, sturdier rule (Phase 5); Phase 5 average spring/summer/fall day, medium difficulty, loophole tests; interception a must; drones follow the fire front; 4e–4h minimum, freeze Nov 1–2 (max Nov 6). All 65 tiles + road caches committed (53 MB). `START_HERE.md` at the root, `docs/audit/simv2/VIEWER_V2_GUIDE.md` for Antonios. 4d drafts committed as WIP (not imported). Branch pushed.
**Tests:** 316 = 300 passed · 13 skipped (C++ parity, D59) · 3 strict xfail (L/B > 4) · ruff clean (2026-10-30, after 4c).
**4c (2026-10-30, `docs/audit/simv2/phase4_progress.md`):** types heli · engine · handcrew · drone, 13 fixed slots 3·4·3·3, absent slots masked to sector 0 + no-op, fleet per episode (`--fleet` / set / sampler / default 2·2·0·2), hand crew script (straight walking until 4d); 9 extra sourced dip sites (all 18 far tiles closer, 11 now ≤ 30 km); bank road caches downloading in the background (`data/roads/fetch_progress.log`). `config_hash 2d7e4bfa5d95`. **Next: 4d movement** (drafts `src/units/engine.py`, `roaddrive.py` uncommitted, not imported).
**Contract v2**, W 192, 384² tiles, `config_hash 084ed190e279` (4b; main `63acfd439b69`). **4b (2026-10-30, `docs/audit/simv2/phase4b.md`):** road-cache frame check + road layer + road graph, nearest real helibase, real dip sites, roadside water points; nearest-flames now saves less (paired value −125 vs −529) → acceptance row "nearest beats do-nothing" 62 % FAIL; 18 bank tiles have no dip within 30 km; 59 bank road caches pending (needs OK, 1–3 h). Acceptance 2026-10-29 (= run 4): 10 PASS · 2 ACC. EXC. ·
1 FAIL (train 67 / val 40 %); 1 env 55.6 dec/s, PPO 93.3 (`experiments/20261029-2135_acceptance_W192`).
**Verification 2026-10-29 (open items):** web viewer reads only contract v1 / 128 × 128 (all demo episodes are sim-v1,
Oct 17); `data/roads/*.json` caches are in the old 256² frame (1.92 km offset; fix in 4b); helicopter refuel shows
REFILLING; Phase 4 not started before today.

## SIMV2_BRIEF / plan until training
- [x] Phase 0, Phase 1 (merged), Phase 1b, Phase S (`docs/audit/simv2/phase0/1/1b/S.md`); sync report committed.
- [x] Team 2026-10-22: Phase S accepted; speed tuning inside Phase 2, no Numba yet; D71 stays proposed; §15 300 target is
  measured with the PPO smoke test.
- [x] **Phase 2** (`docs/audit/simv2/phase2.md`): contract v2 (window W config, agent grid W/2 pooled 2×2, 8×8 sectors of
  W/8); **escape** = burning border cell → terminated + C_escape 10,000 (🔴), escape rate a main metric; second fires keep
  20 cells from the border; val tiles rebuilt at 384²; DEM-failure guard; `scenario_from_record`; speed switches.
  Edge reach (do-nothing, 6 h): 128 53 % · 160 42 % · 192 40 % · 256 35 % (no size ≤ 20 %).
  PPO speed (compact obs, 4 threads, 14 workers, n_steps 512): **128/64 136.3 dec/s · 192/96 74.9** (100k at 128: 130.7).
  Env 1 process: 69.0 (128) / 41.8 (192, ❌ ≥ 50). Numba fire+crews est.: 128 → 165–186, 192 → 89–99.
  Baselines with escape (val, 128): escape 53 / 52 / 47 % do-nothing / random / nearest.
- [x] **Team decisions on phase2.md §5 (Charbel, 2026-10-22, evening):** AIM for window 192/96 (obs 96×96, 2×2 max-pool),
  6 h episodes; FINAL pick after a Numba speed step tomorrow (192/96 if PPO training ≥ 100 dec/s, else 128/64). Numba
  approved for that step ONLY. D77 speed defaults: yes. Web viewer contract stays v1: yes. D73: OK until Phase 6.
  C_escape placeholder until Phase 5. **Freeze moves to Oct 29.** → logged in PROJECT.md §16 (✅ team) + docs.
- [x] **Phase 2 close-out (2026-10-22 evening):** `docs/audit/simv2/ACCEPTANCE.md` + `scripts/acceptance.py`; run 1 at W 192
  (commit `f564896`, 7.6 min): **9 PASS / 5 FAIL** — FAIL: every direction 0.947 (was reported rounded as 0.95), L/B 1.28
  (FM4 5 m/s), train vs val do-nothing escape 63 / 40 % (val on training tiles 65 %, Bentael 28 %), 1 env 31.5, PPO 83.5.
  SIMV2_BRIEF revised (Numba + window pick; Phase 4 Python, one owner; Phase 5 escape band k = 1/3/5, labels, C_escape;
  freeze Oct 29). Docs audit (list in the PR description). §16: team rows ✅, D78 acceptance, 0.947 correction.
  Pushed `feat/simv2-phase2`; Charbel opens the PR (on top of `fix/simv2-physics-close`).
- [x] **2026-10-24 verification:** origin/main `4f09f20` has all our work + Antonios' CI/site PRs; no Phase 4, baselines 4–5
  or MDP anywhere; D59 intact. Acceptance at W 128 on main: 9 PASS / 5 FAIL (speed passes, difficulty fails).
- [x] **Team decisions 2026-10-24:** window 192/96, 6 h; §15 budget at 192 = PPO ≥ 75, 1 env ≥ 30 (training time accepted);
  D78 accepted; 0.947 and L/B 1.28 = accepted grid-limit exceptions; D79–D85 accepted (D80 = build fix, web contract v1);
  freeze Oct 31 – Nov 1; Phases 3, 4b only if time. Logged in PROJECT.md §16.
- [x] **Speed step (`feat/simv2-speed`, 2026-10-24; report `docs/audit/simv2/speed.md`):** window 192 default (D89); optional Numba for the fire front + truck route
  (D86, extra `speed`, identical on 5 long val fires: `scripts/check_accel.py`); fixed tie rule for equal routes (D87, changed
  0/341 routes); threat map on the pooled grid (D88, measured alone: `scripts/compare_threat.py`). 3 alternating runs each:
  1 env 41.2 → 53.1 (Numba); PPO 74.6 → 75.7 (Numba, noise) → 92.3 (+ pooled threat). **Acceptance run 3 (W 192, `1c0d515`):
  11 PASS · 2 ACCEPTED EXCEPTION · 1 FAIL** (train vs val escape 63 / 40 %); 1 env 59.9, PPO 93.3.
- [ ] **Open before the freeze (team):** (a) frozen test tiles 256² → 54/60 test fires cannot replay at W 192 (strict xfail);
  (b) training bank tiles 256² → every training fire starts in the central 65 × 65 cells; both need the 384² rebuild
  (Phase 2 §5 item 5; needs data downloads + hold-out re-screening → ask first). **Team 2026-10-25: D86–D88 accepted; push approved; tag approved (local; pushing
  it needs OK); 384² rebuild now (`feat/simv2-tiles384`).** Site `site/shared/content.ts` says W2 "done" (baselines 4–5 / MDP not
  started) and W3 from Oct 26 (Antonios' area, not edited).
- [x] **384² tiles (`feat/simv2-tiles384`, 2026-10-25; report `docs/audit/simv2/tiles384.md`):** bank + test tiles rebuilt,
  central 256² read on its own grid = **62/62 identical** to the old tiles (D90; water points near the old edge moved,
  all explained); hold-out: 5 bank tiles would be < 3 km at 384² → 4 × 336², bank_22 256² (D91); sources downloaded
  once (233 MB, `data/raw/sources/`); all 60 test fires fit W 192 (strict xfail → test); 53/60 training fires start
  outside the old 65 × 65 box. **Acceptance run 4: 11 PASS · 2 ACC. EXC. · 1 FAIL (train 67 vs val 40 %)** — the gap is
  the val tile mix (Bentael 28 %, val on Chouf/Akkar 65 %), not the sampler. Team: D90, D91, the row, val tiles, tag push.
- [ ] **NEXT (needs a separate OK):** Phase 4 → 5 → 6 (freeze Oct 31 – Nov 1). `sim_version` stays 1 until Phase 6.
- Traps: benchmarks need AC power and interleaved runs (back-to-back drift 15–25 %); separate worktree + venv per version;
  `git_commit()` "+dirty" counts every tracked/untracked change outside experiments/ → don't edit files during runs;
  float32 rollouts ≥ 14 × 512 at 96² run out of memory (use --compact-obs); `uv sync --extra gis --extra rl --extra speed` together (without `speed` Numba is uninstalled);
  heredocs with quotes break in the Bash tool → write scripts to files.

## REALISM_BRIEF (2026-10-16)
- [x] **Part A** report `docs/audit/2026-10-16-realism.md` (commits ff79153 code · 249abac report · 1fc6b35 runs):
  no direction/convention bug (sim-v1 valid) · strong-wind fires ≈ 3× too narrow (grid, L3) · islands = slow villages
  ringed by smouldering cells · 43 % of do-nothing val fires reach the window edge (B5 > 20 %) · decisions matter in
  ~65 % of val scenarios · REFILL/REFUEL status bug confirmed (L4, needs contract v2).
- [ ] **Part B** (B1–B6 + proposed B7 16-neighbour spread, B8 smoulder cap, B9 dip sites, REFUELING status):
  NOT STARTED — Charbel decides on Part A's numbers first. Contract v2 via `/contract-change`.
- Part C (viewer, commit 485b662):
  - [x] draw-call target dropped · true size + icons beyond ~1 km + halo + scale bar · trees/houses 1:1 (forest kept dense)
  - [x] drones hidden in panel/labels (already by 38df04a; verified in after screens) · label declutter (+N merge, never over HUD)
  - [x] assumed dip site: label + smooth shore + water shader
  - [x] V5 continuous fire (fire-time texture, flaming/smouldering/burned, flames only while flaming); V5 extras open
        (drop curtain, fading wet patch, growing firebreak strip)
  - [x] V9 FrameSource seam · V8 direction check (data + screen, `web/tests/direction.spec.ts`)
  - [ ] V4 ground (10 m WorldCover blend, seam) · V6 villages · V7 unit animation (after B4 roads) · tree LOD/impostors
  - [ ] known flake: smoke.spec "flying N,E,S,W" edge-stop check fails ~1/3 (also before Part C)
- Measured after Part C: ≈ 100 FPS High, p95 ≤ 16 ms (RTX **3050** laptop, Antonios's machine — the "before" numbers
  were Charbel's RTX 4050; re-measure there).

## Traps learned this round
- Playwright's cached Chromium (1234) ≠ the build @playwright/test 1.61.1 wants (1228): use `PW_CHANNEL=chrome`.
- `new_run_dir` fails if two runs start in the same minute with the same name (exist_ok=False) — don't silence output.
- Commit code AND report/data before the final audit runs, or commit.txt says +dirty.

## Previous round (FIX_BRIEF / VIEWER_BRIEF)

## Commits this round (oldest → newest)
cd05b99 briefs · 7421578 Playwright MCP · 3679312 work log · e60d3e0 hook warns w/o uv · 2b53f8d drei 9.122 ·
7b276c5 **Phase 2 physics** · e0565b3 **CUDA torch** · 309c2d4 **Phase 3 env** · 70672c2 log ·
1cbf82e **Phases 4–5 maps + frozen sets** (tag test-set-v1) · ffd0eb2 **eval harness** · (this file)

## Checklist (REVIEW_ROUND2.md order of work — scope: environment + scripts only, NO learning this round)
- [x] Phases 0–5 + eval harness (see commits above)
- [x] R1 speed-ups committed (c11b2fa, bit-identical)
- [x] R2 D1 wet delays (a079195) + crew escape fixes D15/D16 (670b96e) + training start hours 75 % day (06bad28)
- [x] R3 Courant 1.0 / 4 sub-steps adopted (724c2b3) — identical errors, measured
- [~] R4 Numba HELD BACK: fixed benchmark meets all budgets in NumPy (6347677): fire 1,052 · env 87.7 · 10 workers 372.8
      → revisit only if the PPO throughput check < 300 dec/s (CLAUDE.md: Numba only if a benchmark proves it's needed)
- [x] physics-reviewer on D1 + crews: COMMIT; follow-ups applied (3324f7a: embers only from flaming cells)
- [x] R5 truncation + NaN tests (65a3db8)
- [x] R6 crown text, accepted rows, L2, coverage levels (56a445e) — fuel-model → coverage-level table still unverified
- [x] R7 Phase 6: ROS stats (bfc2198) · val baselines + sensitivity (87ee994) · PPO throughput 98.2 dec/s incl. learning,
      927 MiB GPU (6598e15, BLAS fix) · sim-v1 tagged (d1b2f72) · viewer samples (5737de1)
- [x] Phase 7 (FIX_BRIEF) measured + presets (4bf17a0) — superseded by docs/audit/VIEWER_BRIEF.md
- VIEWER_BRIEF (replaces FIX_BRIEF 7–8):
  - [x] V1 "crash" = North-up sign bug (f5a169a) · camera areas + context-loss note + browser tests (67beb28)
  - [x] V2 RTX: tests/report use Chromium --force_high_performance_gpu; GPU name in ?perf=1; BEFORE screens + RTX
        numbers (fe9a504): High 152 FPS / 208 calls / 5.4 M tris (FPS target met, calls not)
  - [~] V7 drones hidden · V8 compass mirror fix + wind dial turns + km/h (38df04a) — rest of V7/V8 open
  - [ ] V5 continuous fire (NEXT; frames every sim-minute → arrival field from frames, no format change)
  - [ ] V4 ground (10 m WorldCover blend, detail textures, seam, outer DEM to 15 km) · V6 villages
  - [ ] V3 draw calls ≤ 150 + tree LOD/impostors (+ full-detail trees near camera), BVH hover, heap over 3 replays
  - [ ] V7 unit animation · V8 direction check (W wind → fire east; slope → upslope) · V9 FrameSource
  - [ ] AFTER screens (node web/scripts/viewer-report.mjs after) + report
- [ ] FIX_BRIEF Phase 9 docs sync · Phase 10 baselines 4–5 only
- [ ] Environment completion report docs/audit/2026-10-15-round2.md → STOP and wait
- [x] Pushed 2026-10-15: origin/work + tags test-set-v1, sim-v1 (main untouched)
Open for the team: per-fuel smoulder cap (D17) · proposed rows D15/D16, Courant 1.0, embers · ~old D2–D14 list

## Key measured numbers (2026-10-14, i7-13650HX / RTX 4050)
- Planar spread vs Rothermel: head & back within ±1 % (before: 4.2× head, 4–5× back at no wind); no-wind area 0.900 πR².
- Crown FM10 very dry 10 m/s = 27.7 m/min (≈ 8× sheltered surface run; 3.34× FM10 at 0.4·U20).
- D4 effect on nearest-flames (20 seeds, train tiles): value lost +19 %, burned +51 %, fires out 12→6/20.
- Old audit numbers (before fixes): fire 1,276–1,323 steps/s, env 68.4 dec/s, 10 workers 329 dec/s — must be re-measured.

## Open questions for the team (also in PROJECT.md §16 as 🟡 proposed)
1. Crown rule: keep literal Rothermel 1991 (≈ 8× surface) or `ros_factor` ≈ 1.5 (3–4× surface)?
2. WET cells now stop a fire for good (drops much stronger) — keep 30 min wet duration?
3. Per-direction progress, burn-out rule, fuel-from-landcover, heli turnout 5–10 min, Ehden centre + cedar box,
   bank polygon, scenario-set details — accept / reject each.

## Traps learned (don't repeat)
- `uv` is NOT on Claude Code's PATH this session (installed after start): use `.venv/Scripts/python.exe`, run ruff by hand
  (`-m ruff format` AND `-m ruff check`). Restart Claude Code to fix PATH and load the Playwright MCP.
- PostgreSQL sets PROJ_LIB/GDAL_DATA globally → handled in `build_tile.use_bundled_proj_data()`.
- Python `write_text` on Windows writes CRLF → always pass `newline="\n"`.
- The guard hook denies any Bash line with a write command (`rm/cp/mv/sed -i/>`) next to `configs/test_set.yaml` or
  `val_set.yaml`, even inside a commit message → write commit messages to a file and use `git commit -F`.
- Brief rule: ask before > 5 min runs or > 1 GB downloads; one commit per item where files allow it.
- Never write code containing "
" through sed or a bash heredoc → the escape becomes a real newline (happened twice).
- Chromium throttles an occluded window to 1 FPS: Playwright FPS is indicative only; counts (calls, triangles) are reliable.
- Run parallel workers with src/parallel.single_threaded_workers() (OpenBLAS commit memory on Windows).
- Browser tests: `cd web && npx playwright test` (production build, RTX flag, ~1 min). Report: `node scripts/viewer-report.mjs <label>`
  with `npm run preview -- --port 4173` running.
- The server does not pick the GPU — the browser does (Windows Graphics + NVIDIA panel for Chrome; check ?perf=1 overlay).
