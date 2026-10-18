# How CI works (GitHub Actions)

Every workflow lives in `.github/workflows/`. GitHub runs them on its own Ubuntu machines. Its results appear
as the checks on each pull request, and as runs in the repository's **Actions** tab. Decision D58
(`docs/knowledge/implementation-decisions.md`).

## Why we have it

Until now our team rules (frozen test set, contract changes logged, experiments reproducible) were only
checked by the Claude Code hooks on *our own* laptops. Those hooks do nothing for a commit made from a plain
terminal. CI runs the same checks on every pull request, for both of us, so `main` stays green and the rules
hold no matter who pushes.

## The workflows

| File | When | What it does | A red ❌ means |
|---|---|---|---|
| `ci.yml` | every PR into `main`, every push to `main` (not for docs-only changes) | `uv sync --locked` → `ruff check` → `scripts/check_contract_sync.py` → `scripts/build_ue_core.py` (compile only) → `pytest` | lint error, `uv.lock` out of date, Python/TS contract mismatch, the frozen sim-v1 C++ core no longer compiles with g++ `-Werror`, or a pytest failure (C++ parity tests and self-tests are not run since 2026-10-18, D59) |
| `web.yml` | PRs/pushes touching `web/` or `src/contract.py` | `npm ci` → `tsc --noEmit` → `vite build`; uploads `viewer-dist` (the static viewer) as a downloadable artifact | a TypeScript error or a broken build |
| `pr-checks.yml` | every PR | runs `scripts/ci_pr_checks.py` (below) | a hard team rule is broken |
| `label.yml` + `.github/labeler.yml` | every PR | adds area labels (`area: fire`, `area: viewer`, `contract`, …) from the changed paths | — |
| `weekly.yml` | Mondays 07:00 Beirut, or by hand (Actions → Weekly health → Run workflow) | speed benchmark + baselines 1–3 on the **validation** set; numbers go into the run summary, the run folder into an artifact | the simulator crashed or got very slow |
| `release.yml` | pushing a tag `v*` (e.g. `v0.3.0`) | runs the tests, builds the viewer, creates a GitHub Release with notes from the merged PRs + the viewer zip | tests or build failed, so no release is made |
| `release-notes.yml` | a change under `docs/releases/` pushed to `main` or a `chore/release*` branch, or by hand | creates or updates one GitHub Release per `docs/releases/<tag>.md` whose tag exists (title = the file's first line); `docs/releases/LATEST` names the "Latest" one. Simulator version tags (`python-sim-v*`, `web-viewer-v*`, `unreal-wildfiresim-v*`, `unreal-wildfire-v*`) never start with `v`, so they do not trigger `release.yml` | `gh` refused a release (the log names the tag) |
| `stale.yml` | daily | reminder on PRs idle 5 days (closed after 14 more); issues labelled `stale` after 21 days, never closed. Label `keep` exempts | — |
| `.github/dependabot.yml` | monthly | one PR bumping the versions of the actions used above. Python/npm packages are *not* auto-bumped (pinned on purpose) | — |

## The team-rule check (`scripts/ci_pr_checks.py`)

It compares the PR branch with `main` (`git diff main...HEAD`, three dots = only what *this branch* changed).

**Errors** (block the PR):

1. `configs/test_set.yaml` or `configs/val_set.yaml` differs from the tag `test-set-v1` (rule 2).
2. `src/contract.py` or `web/src/contract.ts` changed but `PROJECT.md` did not (rule 1, `/contract-change`).
3. A new or changed `experiments/<run_id>/` folder is missing `config.yaml`, `seed.txt` or `commit.txt` (rule 3).

**Warnings** (yellow notes, never blocking): branch name not `feat/ fix/ chore/ contract/ exp/`; more than ~400
changed lines (lockfiles, experiments, data and figures not counted); a `configs/*.yaml` change without a
`PROJECT.md` §16 row (rule 7); a module changed without its `docs/how-<module>-works.md`.

Run it yourself before pushing:

```sh
uv run python scripts/ci_pr_checks.py --base origin/main
```

## Running the CI steps locally

```sh
uv sync --locked
uv run ruff check .
uv run python scripts/check_contract_sync.py
uv run python scripts/build_ue_core.py      # compile check only (WildfireCore frozen at sim-v1)
uv run pytest -q
npm --prefix web run typecheck && npm --prefix web run build
```

## What CI deliberately does not do

- **PPO smoke test:** on Linux `uv` would download the CUDA build of PyTorch (several GB), so `tests/test_env.py`
  skips it in CI. Run it on a laptop with `uv sync --extra rl`.
- **Playwright viewer tests:** they need the laptop GPU and a visible browser window (`web/playwright.config.ts`).
- **Benchmark budgets:** `weekly.yml` runs on a 4-vCPU GitHub machine, not on our laptops. Its numbers show a
  week-to-week trend only. The PROJECT.md §15 budgets are measured and reported on the laptops.
- **The test set** is never evaluated in CI. `weekly.yml` uses `--set val` only.
- **Training.** CI never trains. Experiments run on the laptops (`/experiment-run`).

## Recommended GitHub settings (one-time, by the repo owner)

Settings → Branches → add a rule for `main`: *Require a pull request* + *Require status checks to pass* →
select **Lint + tests (Python 3.11)** and **Team rules**. `main` then can't be broken by a direct push or a red PR.
