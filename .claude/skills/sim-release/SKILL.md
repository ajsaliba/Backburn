---
name: sim-release
description: Freeze a new simulator version (sim-vN) — bump sim_version, record the config hash, regenerate the frozen test/validation sets only when justified, re-run baselines, benchmarks and the realism audit, write release notes and tag. Use when all physics/env changes for a version are merged and the team says "freeze", or when someone asks how to release sim-v2.
---

# Simulator release (sim-vN)

Last release: `sim-v1` (2026-10-15, `config_hash 018aa74ef341`, notes `docs/log/RELEASE-sim-v1.md`).
**Ask the human before:** regenerating the frozen sets, changing the CI frozen-set tag, pushing tags.

## Preconditions (stop if one fails)
- Every change for this version is merged into `main` through PRs; CI is green on `main`.
- Acceptance tests green (`/physics-acceptance`) and **every row of `scripts/acceptance.py` PASS** at the picked window
  (`docs/audit/simv2/ACCEPTANCE.md`), or a team-accepted exception in §16.
- The §16 rows for every change in this version exist.

## Steps
1. **Version:** set `sim_version: N` in `configs/sim.yaml` (update its comment: what this version contains).
   Hash: `uv run python -c "from src.config import load_config, config_hash; print(config_hash(load_config()))"`.
2. **Frozen sets: only if the contract, the window, the fleet or the scenario fields changed.**
   - Allowed only because **no model has been trained, tuned or evaluated on the current test set**. Write that in a §16 row.
   - The guard hook and `make_scenario_set.py` refuse to overwrite a frozen file. The human must approve the regeneration
     (`uv run python scripts/make_scenario_set.py --set test` / `--set val` after unfreezing as they direct).
   - Update `scripts/ci_pr_checks.py` to compare against the **new** tag `test-set-vN`.
   - Keep the old tag; never delete history.
3. **Re-measure on the validation set** (never the test set), each into `experiments/` with config + seed + commit:
   - `uv run python -m src.eval.run_set --set val` (all Python baselines);
   - `uv run python scripts/benchmark.py` (budgets: fire ≥ 1,000 steps/s · env ≥ 50 · 10 workers ≥ 300);
   - `uv run python scripts/ros_stats.py`;
   - `/realism-audit` steps 2–5.
4. **Viewers:** `uv run python scripts/export_ue_scenarios.py --seeds 0 1 2 3 4` and regenerate the web sample runs
   (`scripts/make_sample_episode.py`, training/validation tiles only).
5. **Release notes** `docs/log/RELEASE-sim-vN.md`, same layout as v1:
   - what changed vs the previous version, and why;
   - every number before → after (shape ratio, edge reach, fires out, value lost, speed);
   - known limitations.
6. Docs: `ARCHITECTURE.md` §6–7 (version, numbers), `USER_GUIDE.md` if commands changed, `JOURNAL.md` entry,
   `REPORT_NOTES.md` (validation + results rows).
7. PR `chore/release-sim-vN` (also add `docs/releases/python-sim-vN.0.0.md`, update the table in `docs/releases/README.md`,
   `docs/releases/LATEST` and the README "Current version") → merge → tag the merge commit: `git tag sim-vN` +
   `git tag -a python-sim-vN.0.0 -m "<title>"` (+ `test-set-vN` if regenerated); `release-notes.yml` publishes the Release.
   Follow `/release-notes` for the notes template, the version tables, `CHANGELOG.md` and the matching **project**
   version (`project-v<contract>.0.0` when the contract changed, else the next MINOR). History is append-only (`/project-history`).
   **Ask before** `git push origin sim-vN test-set-vN`.

## Never
- mix results from different `sim_version`s / `config_hash`es in one table;
- open the test set (`--final`) as part of a release.
