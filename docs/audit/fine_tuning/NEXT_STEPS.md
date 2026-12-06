# Next steps after the fine-tune sweep (2026-12-06)

**For:** Charbel and Antonios, before the final test run, the demo and the report. **State:** sweep R1 (D237) and R2
done, R3 skipped (brief 2026-12-06). Everything below was chosen on val-v2 only; the test sets have not been touched
since the first test run of 2026-12-05. Nothing in this file is run yet: each step waits for the team's OK.
Reports: [`SWEEP_R1.md`](SWEEP_R1.md), [`SWEEP_R2.md`](SWEEP_R2.md), Phase 3
[`PHASE3_2026-12-05_lookahead_clone_finetune.md`](PHASE3_2026-12-05_lookahead_clone_finetune.md).

## 0. Where we stand (val-v2, 60 fires, paired 95 % t-intervals)

| commander | val-v2 mean | vs nearest | vs PPO best |
|---|---|---|---|
| **lookahead(R1)**: R1's actor + critic, 4 candidates, 2 intervals | **−0.929** | +0.156 (−0.080 … +0.392) tie | +0.347 (+0.108 … +0.585) ✔ |
| lookahead(full_3366240), Phase 3.1 | −1.025 | +0.060 (−0.189 … +0.309) tie | +0.251 (+0.022 … +0.481) ✔ |
| lookahead(R2) | −1.031 | +0.054 (−0.195 … +0.302) tie | +0.245 (+0.012 … +0.478) ✔ |
| nearest (rule) | −1.085 | | |
| line_ahead (rule) | −1.177 | | |
| R1 (fine-tuned from the DAgger clone) | −1.202 | −0.117 (−0.195 … −0.038) ✔ worse | +0.074 tie |
| DAgger clone `fit3_keep4` | −1.236 | −0.15 ✔ worse | |
| R2 (fine-tuned from PPO best) | −1.273 | −0.188 (−0.453 … +0.076) tie | +0.003: the same policy |
| PPO best `full_3366240` (72 h run) | −1.276 | −0.19 | |
| do-nothing | −2.645 | | |

**One fire carries most of the lead over nearest.** On `val_akkar_01_06_v2` (windy) the lookahead(R1) contains the
fire (1.1 ha, −0.04) where nearest loses it (191 ha, −7.05): +7.0 on one fire = +0.12 of the +0.156 mean. Without
that fire: lookahead(R1) − nearest **+0.040 (−0.002 … +0.081)**, − PPO best +0.306 (+0.078 … +0.534),
− lookahead(R2) +0.104 (+0.035 … +0.174). The report must say this.

## 1. The final lookahead: lookahead(R1)

**Rule (fixed before any test run, D232):** the final lookahead is the lookahead variant with the highest val-v2 mean,
kept only if it is better than the runner-up with a paired 95 % CI above zero; otherwise the Phase 3.1 one (fewer
choices made on val).

**Result:** lookahead(R1) −0.929; runner-up lookahead(full_3366240) −1.025; paired +0.095 (+0.019 … +0.172), also
without the outlier fire (+0.098, +0.020 … +0.176). **Final = lookahead(R1)**: actor + critic from
`experiments/20261205-1818_finetune_R1/model.zip` (sha256 to be written into the test run's folder), candidates
PPO deterministic, PPO sampled, nearest, line_ahead, 2 decision intervals, r₁ + γr₂ + γ²V(s₂), script
`experiments/20261206-0016_sweep_R1_lookahead_val_v2/lookahead.py`. Cost: 2.7 s per decision (CPU, 8 workers).
Proposed as **D238** when the team accepts this file.

## 2. The single labelled test-v2 run (second test use, D232)

**What:** one run on test-v2 (60 fires: 28 calm, 18 windy, 14 full), once, all policies in the same run folder:

| policy | why |
|---|---|
| **lookahead(R1)** | the final commander (§1) |
| R1, R2 | the fine-tuned policies alone (honest: they do not beat nearest on val) |
| PPO best `full_3366240` | also in the first test run: must reproduce −3.909 exactly (deterministic play), a check that nothing changed |
| nearest, line_ahead, do-nothing | the baselines; must reproduce the first run's −3.587, −3.573, −4.409 |

The hard v1 test is not re-run (escapes dominate it; it would add a third test use for no new question).

**How (new folders, nothing overwritten):**
1. Commit this file + the D238 row first, so the choice is on record before the run.
2. `experiments/<stamp>_test2_v2/`: `validate_training.py --set test_v2 --final --workers 8 --policies do_nothing nearest line_ahead "R1=ppo:<R1 model.zip>" "R2=ppo:<R2 model.zip>" "ppo_full_3366240=ppo:<full_3366240.zip>"`
   (~6 min).
3. `experiments/<stamp>_test2_v2_lookahead/`: a copy of the R1 lookahead script whose only change is accepting
   `--set test_v2` behind a `--final` flag (the script refuses test sets today); `--model <R1 model.zip>`
   (~25–35 min on CPU: test-v2 fires run longer).
4. Pairs with 95 % CIs (all 60 and by band) vs nearest, PPO best and line_ahead, with `analyze.py` `pair()`;
   also without the single largest fire, as on val.
5. `docs/audit/fine_tuning/TEST2_2026-12-<dd>.md`, titled **"Second test use (after fine-tuning, chosen on val)"**,
   shown **next to** the first test result (`TRAINING_VALIDATION_2026-12-05.md` §5), never instead of it.

**Reading rules, written now:** lookahead(R1) "beats nearest on test" only if its paired CI is above zero; a tie is
reported as a tie; if it loses, that is the result. Whatever comes out, the 72 h PPO result (below nearest) stays the
first and main RL result; the lookahead is "planning on top of the learned critic", not a better learned policy.

## 3. Demo replays (viewer)

**What:** the same val-v2 fires (the viewer never shows test fires), each played by **lookahead(R1), nearest and PPO
best**, true north (`variation: none`, D171), start at **09:00** (`--hour 9`), so the three can be shown one after
the other. Proposed fires (from the val-v2 differences; one win, one typical, one honest loss):

| fire | band | why | val-v2 return LA(R1) / nearest / PPO |
|---|---|---|---|
| `val_akkar_01_06_v2` | windy | the big win: lookahead contains it, nearest loses 191 ha | −0.04 / −7.05 / −2.81 |
| `val_bentael_01_03_v2` | calm | clear win on a small fire (7.8 vs 16 ha) | −1.00 / −1.70 / −1.85 |
| `val_chouf_01_09_v2` | full | typical: a tie (already recorded for nearest and PPO in `90f3a74`) | +0.03 vs nearest |
| `val_bentael_01_28_v2` | full | the lookahead's worst fire vs nearest (honest) | −1.78 / −1.45 / −1.82 |

**How:**
1. nearest + PPO best: `scripts/record_validation_replays.py --set val_v2 --hour 9 --scenarios … --policies nearest
   "ppo_best=ppo:<full_3366240.zip>" --web web` (as for the 8 replays of `90f3a74`).
2. lookahead(R1): the lookahead has its own episode loop (a policy never sees the env, D231), so a recorder copy of
   the script in a new experiments folder plays with `WildfireEnv(record=True)` and writes the file through
   CHRONICLE's public `save_recording(env, out_dir, run_id)`; no new public name, no architecture change.
3. **09:00 changes the fire** (val-v2 fires keep their own start hour), so the replays' outcomes can differ from the
   val numbers above. Record all four first, then show the outcome each replay actually has, and say "09:00
   illustration, scores from val-v2" on the slide.
4. Keep them in a **separate local commit** like `90f3a74`: the viewer-truth CI job replays every run of `index.json`
   by a registered policy name, and model-based runs are not registered. Not pushed.

## 4. What goes in the report and slides

**Main results table** (val-v2 and test-v2 side by side; test-v2 = first use + labelled second use): do-nothing,
nearest, line_ahead, MDP (Q-learning, value iteration), PPO best, PPO final, R1, R2, lookahead(R1), with paired
95 % CIs against nearest. Never an RL number without the baselines next to it (rule 2).

**The story, in order:**
1. The 72 h PPO run learns (critic explained variance 0.97, beats do-nothing by a wide margin) but stays below its
   teacher nearest (val-v2 −1.28 vs −1.09; test-v2 −3.91 vs −3.59).
2. Diagnosis (Phase 1–2): no bug; the gap starts at the BC clone (it follows 7.6 % of nearest's sector moves), the
   BC-KL anchor ended early, late updates froze.
3. Fixes tried: a better clone (DAgger, +0.20 over the run's clone, still −0.15 below nearest); fine-tuning from the
   clone (R1, +0.03) and from PPO best (R2, +0.003): **more PPO did not close the gap**.
4. What worked: **planning with the learned critic** (lookahead): +0.35 over PPO best; with R1's critic it ties
   nearest (+0.16, CI −0.08 … +0.39; +0.04 without one fire). The useful product of fine-tuning was the critic.
5. Test-v2 second use (§2), labelled.

**Figures:** training curves of the 72 h run; val-v2 bar chart with CIs (table above); per-band differences
(calm / windy / full); lookahead's chosen-candidate shares (R1: line_ahead 45 %, PPO 43 %; Phase 3.1: PPO 93 %);
one replay sequence (§3), with the 09:00 note.

**Limitations to state:** one training seed (seed 0 not delivered); val-v2 reused for many choices (selection risk:
why §2 exists); the lookahead's lead over nearest rests largely on one fire; the lookahead costs 2.7 s per decision
(fine for 5-minute decisions, not for training) and needs a copy of the simulator, i.e. a perfect model of the fire;
crash safety: the laptop GPU bluescreens under PPO, all fine-tunes ran on CPU; units are scripts, only the commander
learns.

**Slides (suggested 6):** problem + environment · baselines · PPO result (honest: below nearest) · diagnosis ·
lookahead (how it works, one diagram) · results table + replay.

## 5. Order and time

| step | time | needs |
|---|---|---|
| accept this file (D238: final = lookahead(R1), test rule) | — | team OK |
| §2 test-v2 labelled run + TEST2 report | ~1 h | OK on §1 and the rule, committed first |
| §3 demo replays (4 fires × 3 commanders) | ~1 h | OK; local commit only |
| §4 report + slides | | after §2 |

## Update 2026-12-06 (afternoon): final push
The brief of 2026-12-06 adds a final push before Monday 08:00: PPO-LEI (PPO + lookahead expert iteration) with written
gates, then the final pick and ONE labelled test-v2 run on Monday. The order of work and the rules are now in
[`PLAN_FINAL_PUSH_2026-12-06.md`](PLAN_FINAL_PUSH_2026-12-06.md) (D238, D239, D240 proposed). This file's §1 choice,
**lookahead(R1)**, is the fallback there; its §2 test run and §3 demo replays are unchanged and come after the final
pick.
