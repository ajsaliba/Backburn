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
| `integration.yml` | PRs/pushes touching `src/`, `configs/`, `data/maps/`, `web/`, the recorder or the lockfiles; or by hand with a tile / seed / policy | **simulator ↔ viewer:** records an episode with the current Python simulator (`make_sample_episode.py`, training tile) → `npm ci` + `npm run build` (includes `tsc --noEmit`) → headless Chromium with software WebGL plays it (`web/tests/ci/integration.spec.ts`). Uploads **`viewer-current-sim`**: the built viewer with that episode (unzip, `npx serve .`, watch the branch's simulator) | the recorder, the episode/map format, the contract mirror, the TypeScript or the scene broke: the episode does not load or play (trace + screenshot in the `playwright-trace` artifact) |
| `pr-checks.yml` | every PR | runs `scripts/ci_pr_checks.py` (below) | a hard team rule is broken |
| `pr-format.yml` | every PR, again when its title or description is edited | runs `scripts/ci_pr_format.py`: title `type(scope): summary` (it becomes the squash commit on `main`), description fills **What / Why / How it was tested** from `.github/pull_request_template.md` | fix the title or description on GitHub; the check re-runs by itself |
| `label.yml` + `.github/labeler.yml` | every PR (`pull_request_target`, so Dependabot PRs get labels too; it never runs PR code) | adds area labels (`area: fire`, `area: viewer`, `contract`, …) from the changed paths | — |
| `weekly.yml` | Mondays 07:00 Beirut, or by hand (Actions → Weekly health → Run workflow) | speed benchmark + baselines 1–3 on the **validation** set; numbers go into the run summary, the run folder into an artifact | the simulator crashed or got very slow |
| `release-notes.yml` | a change under `docs/releases/` pushed to `main` or a `chore/release*` branch, or by hand | creates or updates one GitHub Release per `docs/releases/<tag>.md` whose tag exists (title = the file's first line); `docs/releases/LATEST` names the "Latest" one | `gh` refused a release (the log names the tag) |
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

**Removed 2026-10-18 (D66):** `web.yml` (its typecheck + build is the first half of `integration.yml`), `release.yml`
(whole-project `v*` releases were never used; versions are per simulator in `docs/releases/`, and the built viewer is
the `viewer-current-sim` artifact), `stale.yml` (two people and a tracker: auto-closing PRs risked losing work).

## The PR format check (`scripts/ci_pr_format.py`)

- **Title** `type(scope): summary`, at most 72 characters, no final period. Types: `feat fix perf refactor test docs build
  ci chore results revert`; scope optional, lower case (`fire`, `env`, `viewer`, `ci`, …). Example:
  `feat(fire): 16 spread directions`. GitHub's default title (the branch name, e.g. "Feat/simv2 phase1") fails.
- **Description** with the three sections of the template, each with text (the template's hints are HTML comments
  and don't count). Dependabot PRs are checked on the title only.

```sh
uv run python scripts/ci_pr_format.py --title "feat(fire): 16 spread directions" --body-file body.md
```

## Running the CI steps locally

```sh
uv sync --locked
uv run ruff check .
uv run python scripts/check_contract_sync.py
uv run python scripts/build_ue_core.py      # compile check only (WildfireCore frozen at sim-v1)
uv run pytest -q
npm --prefix web run typecheck && npm --prefix web run build
uv run python scripts/make_sample_episode.py --policy nearest --seed 3 --tile chouf_01   # integration: record…
npm --prefix web run build && PW_CHANNEL=chrome npm --prefix web run test:ci             # …and play it headless
git restore web/public/data                                                             # drop the recorded run
```

## What CI deliberately does not do

- **PPO smoke test:** on Linux `uv` would download the CUDA build of PyTorch (several GB), so `tests/test_env.py`
  skips it in CI. Run it on a laptop with `uv sync --extra rl`.
- **The laptop Playwright tests** (`web/tests/*.spec.ts`: GPU, North-up, flight limits, direction): they need the laptop GPU
  and a visible window (`web/playwright.config.ts`). CI runs only `web/tests/ci/` with software WebGL.
- **Benchmark budgets:** `weekly.yml` runs on a 4-vCPU GitHub machine, not on our laptops. Its numbers show a
  week-to-week trend only. The PROJECT.md §15 budgets are measured and reported on the laptops.
- **The test set** is never evaluated in CI. `weekly.yml` uses `--set val` only.
- **Training.** CI never trains. Experiments run on the laptops (`/experiment-run`).

## Recommended GitHub settings (one-time, by the repo owner)

Settings → Branches → add a rule for `main`: *Require a pull request* + *Require status checks to pass* →
select **Lint + tests (Python 3.11)**, **Team rules**, **Title + description** and **Simulator episode plays in the viewer**. `main` then can't be broken by a direct push or a red PR.
