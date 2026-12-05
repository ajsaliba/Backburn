# Fine-tune Phase 1, 2026-12-05: document the findings and push them for review

**Plan:** [`../PLAN_FINETUNE_2026-12-05.md`](../PLAN_FINETUNE_2026-12-05.md) (D230–D232, proposed).
**Source report:** [`../TRAINING_VALIDATION_2026-12-05.md`](../TRAINING_VALIDATION_2026-12-05.md), unchanged.
**Machine:** i7-13650HX, 16 GB (Charbel's laptop). No training and no evaluation was run in this phase.

## 1. What was done

| step | result |
|---|---|
| Validation report | `docs/audit/TRAINING_VALIDATION_2026-12-05.md` carried over unchanged ("as is") |
| Plan | `docs/audit/PLAN_FINETUNE_2026-12-05.md`: diagnosis (§1), phases 2–4 (§2), honest-reporting rule (§3), what it does not do (§4), risks (§5) |
| Decisions | `PROJECT.md` §16 rows **D230** (fine-tune plan), **D231** (`ppo_lookahead`), **D232** (second test use rule), all 🟡 proposed; matching rows in `docs/knowledge/implementation-decisions.md` |
| Report notes | `docs/REPORT_NOTES.md`: §0 story results sentence, §7 rows "RL vs baselines, 72 h run" + "Training curves", **paper framing** paragraph, figure status; §9 limitations **L-RL1–L-RL6**; "Claims we must NOT make" + "RL beats the dispatch rules" |
| Logs | `START_HERE.md` §6 fine-tune bullet, `docs/log/STATUS.md` entry, `docs/log/WORKLOG.md` line, `docs/BACKLOG.md` phase items, `docs/releases/UNRELEASED.md` line (and the replay line reworded: the replays stay local) |
| Local commit | `09394c3` on `work/2026-12-05` (not pushed) |
| Results branch | `results/2026-12-05` from `origin/main` (`aab49e1`), created **without** an upstream (so a plain push can never go to `main`); it holds only the files listed in §2 |

## 2. What is on `results/2026-12-05` (and what is not)

**On it**, compared with `origin/main`:
- `docs/audit/TRAINING_VALIDATION_2026-12-05.md`, `docs/audit/PLAN_FINETUNE_2026-12-05.md`, this folder;
- `docs/audit/training_validation_2026-12-05/`: 17 files (tables `.md` + `.json` for val-v2, val, test-v2, test; the
  return plots; the checkpoint curve; the training curves `.png` + `.json`);
- `scripts/training_curves.py`, `scripts/validate_training.py`, `scripts/validation_report.py`,
  `scripts/record_validation_replays.py`;
- the doc updates: `PROJECT.md` (3 rows), `START_HERE.md`, `docs/BACKLOG.md`, `docs/REPORT_NOTES.md`,
  `docs/knowledge/implementation-decisions.md`, `docs/log/STATUS.md`, `docs/log/WORKLOG.md`,
  `docs/releases/UNRELEASED.md`.

Checked: the tree equals `work/2026-12-05` everywhere except `.gitignore` (the `Training/` and worker-log ignore lines
stay local), `experiments/` and `web/public/data/` (`git diff --cached --stat work/2026-12-05`).

**Not on it** (as asked): `experiments/` (the imported run, the validation folders), checkpoints, zips, `Training/`,
the replay commit `90f3a74` (8 runs + maps + `index.json`), and the `.gitignore` change. The branch `work/2026-12-05`
itself is not pushed.

**One known mismatch, left as is:** the validation report §7 says the 8 replays "are in
`web/public/data/runs/index.json`". That is true on `work/2026-12-05`, not on the results branch. The report was
carried over unchanged on purpose. `UNRELEASED.md` and the PR description say the replays stay local.

## 3. Checks on `results/2026-12-05`

| check | result |
|---|---|
| `uv run ruff check .` | PASS (all checks passed) |
| `scripts/check_contract_sync.py` | PASS (v3, both sides agree) |
| `scripts/check_architecture.py` | PASS (dependency rule + lock) |
| `scripts/check_component_docs.py` | PASS once this folder existed (before it, 2 problems: `START_HERE.md` and `docs/BACKLOG.md` name `docs/audit/fine_tuning/`) |
| `uv run pytest -q` | **run 1: crashed** (see §3.1) · **run 2: 516 passed, 2 xfailed, exit 0** |

### 3.1 The crash in test run 1, reported, not hidden
- Run 1 of the full suite stopped at ~85 % with `Windows fatal exception: access violation`. The crash was in
  `src/fire/spread.py:563` (`FireGrid._spotting`, `self.rng.random(rows.size)`), called from
  `tests/test_spread_physics.py::test_only_crown_cells_spot_far`. A TensorBoard writer thread from an earlier test was
  alive in the same process.
- Rerun on its own, `tests/test_spread_physics.py` passed 3 of 3 times. The full suite, run again, passed (516 passed,
  2 xfailed).
- **This branch changes nothing under `src/` or `tests/`**: the code is `origin/main`'s. So the crash is an
  intermittent native crash on `main` itself, most likely memory or thread state left behind by earlier tests in the
  same process, not a logic error.
- Not investigated further in this phase. It is noted in `docs/BACKLOG.md` so a CI run that shows it is not a
  surprise.
- Outputs: the scratchpad files `pytest_results_branch.txt` (run 1) and `pytest_results_branch_2.txt` (run 2), not
  committed.

## 4. Next (Phase 2, waits for the team's OK)
Hidden-bug checks on `full_3366240`, val-v2 60 fires, sim-v3 worktree: masks at `predict()`, deterministic vs 3
stochastic samples (paired, CI), training vs evaluation observation on the same fire and minute, BC-only score. No
training. A fix may touch evaluation code only.
