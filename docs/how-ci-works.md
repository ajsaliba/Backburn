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
| `ci.yml` | every PR into `main`, every push to `main` (not for docs-only changes) | `uv sync --locked` → `ruff check` → `scripts/check_contract_sync.py` → `pytest` → `scripts/check_episode.py --all --true-north` ("Sample episodes", D173) | lint error, a committed demo episode that breaks the episode format or its replay rules, `uv.lock` out of date, Python/TS contract mismatch, or a pytest failure |
| `integration.yml` | PRs/pushes touching `src/`, `configs/`, `data/maps/`, `web/`, the recorder or the lockfiles; or by hand with a tile / seed / policy | two jobs (D79). **`simulator-episode`:** records an episode with the current Python simulator (`make_sample_episode.py`, training tile) and checks the file with `scripts/check_episode.py` (contract version, keys, cell indices and states, event types, map layers); uploads **`episode-current-sim`** (episode + map). **`viewer`:** `npm ci` + `npm run build` (includes `tsc --noEmit`) → headless Chromium with software WebGL loads the committed demo episode `chouf_01_r167c152k0_nearest_s13` with the full scene (no page or console error), then checks that the replay moves with the frame-step keys (`.` one sim-minute forward, `,` one back: the T+h:mm clock must change; D204: software WebGL draws the full V6 scene at ~0.1–0.2 frames/s, measured 2026-11-17 on a runner and with SwiftShader on the RTX 4050 laptop, and the playhead moves only on drawn frames, so waiting for playback failed even with the decorative layers off) (`web/tests/ci/integration.spec.ts`); uploads **`viewer-build`** (unzip, `npx serve .`). **`viewer-truth`** (D193, CI sample D203): replays 3 committed episodes (Chouf nearest-flames, Bentael nearest-flames, the synthetic west-wind check) in the simulator, 5 frames each (`scripts/viewer_truth_reference.py --frames 5 --runs …`), and runs the truth check on the built viewer in headless Chromium with the decorative layers off (`web/scripts/truth-check.mjs`, `TRUTH_CI=1`; those layers never touch the cells or units it reads). Every episode × 20 frames took > 90 min under software WebGL and never finished; the full check runs on a GPU. Since D250 this job lives in its own workflow, **`viewer-truth.yml`** (row below) (`web/CLAUDE.md`, "Truth first"). Pass: 100 % of cells as recorded and every unit within one cell, else the job fails (report in the step summary, `truth-check` artifact). Why two (now three) jobs: since contract v2 the simulator records v2 and the frozen web viewer reads only v1 (D72) | simulator job: the recorder or the episode format broke (one `::error` line per problem). Viewer job: a dependency, the TypeScript or the scene broke the frozen viewer (trace + screenshot in the `playwright-trace` artifact) |
| `pr-checks.yml` | every PR; again when a label is added or removed | runs `scripts/ci_pr_checks.py` (below) | a hard team rule is broken |
| **`architecture.yml`** | every PR into `main`, every push to `main`, by hand (no path filter) | the architecture guard (D169, section below): **one check per component** (`Architecture / <id>`, a matrix built from `docs/system/components.yaml`) and **`Architecture / whole system`**, all with `scripts/check_architecture.py` (+ `check_component_docs.py`) | the code drifted from the locked architecture: a component's imports, public interface or communication differ from `docs/system/architecture.lock.json`, or its docs are missing. Fix the code (`/architecture-guard`), never the lock |
| `pr-format.yml` | every PR, again when its title or description is edited | runs `scripts/ci_pr_format.py`: title `type(scope): summary` (it becomes the squash commit on `main`), description fills **What / Why / How it was tested** from `.github/pull_request_template.md` | fix the title or description on GitHub; the check re-runs by itself |
| `label.yml` + `.github/labeler.yml` | every same-repository PR (`pull_request` since D251: GitHub blocks `pull_request_target` in public repos by default, and every run had ended in `startup_failure`; Dependabot and fork PRs get a read-only token, so they are skipped — Dependabot labels its own PRs `dependencies`) | adds area labels (`area: fire`, `area: viewer`, `contract`, …) from the changed paths | — |
| `weekly.yml` | Mondays 07:00 Beirut, or by hand (Actions → Weekly health → Run workflow) | speed benchmark + baselines 1–3 on the **validation** set; numbers go into the run summary, the run folder into an artifact | the simulator crashed or got very slow |
| `release-notes.yml` | a change under `docs/releases/` pushed to `main` or a `chore/release*` branch, or by hand | creates or updates one GitHub Release per `docs/releases/<tag>.md` whose tag exists, for every track (`project-v*`, `python-sim-v*`, `web-viewer-v*`; title = the file's first line). It skips `README.md`, `UNRELEASED.md` and the `retired/` folder. `docs/releases/LATEST` names the "Latest" one (`/release-notes`, D227) | `gh` refused a release (the log names the tag) |
| `site.yml` | PRs/pushes touching `site/` or the workflow; by hand | the project website (D83): `npm ci` → `npm run typecheck` → `npm test` (API + content tests) → `npm run build` → starts the built server and calls `/api/health`, `/api/content`, `/` → `npm run cf:check` (the Cloudflare Worker bundles; dry run, no account needed); uploads **`site-build`** | the log names the step; run the same `npm` script in `site/` (`docs/how-site-works.md`) |
| `fleet.yml` | PRs/pushes touching `src/fleet/`, `fleet-ui/`, `configs/fleet.yaml`, `src/config.py`, the fleet tests, `scripts/fleet_demo.py`, the FLEETWATCH launchers or the workflow; by hand | FLEETWATCH (D228): Python tests on **Ubuntu and Windows** (pause / stop use different OS APIs), LOOKOUT typecheck + `npm test` + build (artifact `lookout-dist`), then an end-to-end smoke: `scripts/fleet_demo.py` must show 3 running PCs, serve the page, pause and resume `chouf` through the API and refuse a POST without `X-Fleet-UI` | a handshake, process-tree, API or page failure: the step name says which (`docs/how-fleet-works.md`) |
| `deploy-site.yml` | PRs into `main` touching `site/` (opened, updated, reopened); merges into `main` touching `site/`; by hand | Cloudflare Workers (D84). **preview** (PRs): tests → `npm run cf:preview -- pr-<n>` → the PR gets a comment with its own preview URL (edited on each push). **production** (merge/manual): tests → `npm run cf:deploy`, URL in the run summary and the `production` environment. Needs repository secrets `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`; without them (or on fork PRs) it prints a notice and passes | Cloudflare refused the upload: token expired, missing "Workers Scripts: Edit", or wrong account id. Fix the secret, re-run |
| `security.yml` | PRs/pushes changing `uv.lock`, `pyproject.toml` or the viewer's or site's `package*.json`; Mondays 08:00 Beirut; by hand | `pip-audit` on the Python packages pinned in `uv.lock` (core deps, as CI installs them) and `npm audit --audit-level=high` on `web/package-lock.json` (D81) and `site/package-lock.json` (D83) | a pinned package has a known vulnerability: the log names package, version, advisory and the first fixed version. Bump that package, run the tests, add a §16 row |
| `containers.yml` | PRs/pushes touching `docker/`, `deploy/k8s/`, `src/`, `configs/`, `data/`, `scripts/`, `web/`, `site/` or the lockfiles; pushes to `main` and `chore/containers*`; tags `python-sim-v*` / `web-viewer-v*`; by hand | container images (D113, `docs/how-containers-work.md`). **build:** the three images (`docker/sim.Dockerfile`, `viewer.Dockerfile`, `site.Dockerfile`), saved as artifacts. **kubernetes:** a kind cluster, `kubectl apply -k deploy/k8s/overlays/local`, site + viewer must be ready and answer, the simulator Job must record a valid episode. **publish** (not on PRs): the tested image files pushed to GitHub Packages `ghcr.io/ajsaliba/wildfire-{sim,viewer,site}` with tags `latest`/`main` (main), `sha-` + short commit, the branch name, the version of a tag | build: the Dockerfile fails (same with `docker build` locally). kubernetes: a pod never got ready or the Job failed (last step prints `describe` + logs). publish: the package does not give this repo "Write" access |
| `workflow-lint.yml` | PRs changing `.github/workflows/`, `labeler.yml` or `dependabot.yml` | `actionlint` (+ `shellcheck` on every `run:` script) on all workflow files | a workflow file is wrong (bad key, expression, action input, or a shell mistake): the log shows file:line |
| **`viewer-truth.yml`** (D250) | **PRs: only with the label `truth-check`** (adding it starts the run; while it stays, every push re-runs it); pushes to `main` touching `src/`, `configs/`, `data/maps/`, `web/`, `scripts/viewer_truth_reference.py`, `uv.lock`; by hand | the viewer truth check described in the `integration.yml` row, as **three parallel jobs** `Viewer truth check: <run>` (one per CI-sample episode, 120-min limit each, artifact `truth-check-<run>`). One episode takes ~52 min under software WebGL (measured 2026-12-07 on a runner), so the three in one 90-min job were cancelled on every run; and an hour-long check on every PR held merges up, hence the label. Add the label for changes to `web/`, the recorder or the episode format | a cell or unit differs from the recording: the step summary and the artifact name the episode, frame and view |
| **`lint.yml`** (D250) | every PR into `main`, every push to `main`, by hand | **`Unicode safety`:** `scripts/check_unicode_safety.py` on every tracked text file (no bidirectional-control or zero-width character: the "Trojan Source" attack). **`Markdown (no new violations)`** (PRs only): `.github/scripts/markdown_ratchet.py` lints each changed `.md` file on the base commit and on the PR with markdownlint's three blank-line rules (MD012, MD022, MD032, `.markdownlint-cli2.jsonc`, World Monitor's set) and fails if a file's count went up. The ~1,860 old violations stay until someone touches the file (many are in append-only history files) | unicode: the log names file:line:col and the character; delete it. markdown: the log shows `before → after` per file; `npx markdownlint-cli2@0.18.1 --fix <file>` fixes all three rules |
| **`codeql.yml`** (D250, D254) | daily 03:23 UTC, by hand | GitHub CodeQL on `python`, `javascript-typescript` and `actions` (tests, vendored skills, data and builds skipped). Free while the repository is public: results appear under **Security → Code scanning**, not as a PR check, like World Monitor. While it is private, code scanning is off, so the run skips the upload and keeps the results as a `codeql-sarif-<language>` artifact (14 days) | the analysis itself crashed (rare); findings never make the run red |
| **`ci-health.yml`** (D250) | Mondays 08:17 Beirut, by hand | `.github/scripts/check_ci_health.py` reads two weeks of runs of the merge-gating workflows and keeps **one rolling issue per finding**, label `ci-health`: `CI health (failing-main): <workflow>` (newest run on `main` failed), `(flaky)` (passed only after a re-run this week), `(slowdown)` (median run on `main` > 1.5× last week and > 2 min). A finding that disappears closes its issue. `--dry-run` prints them locally | `gh` was refused (token or API outage) |
| **`contributor-trust.yml`** + **`contributor-trust-label.yml`** (D250, two stages since D251) | a PR opened or reopened by someone who is not a member or collaborator | stage 1 (`pull_request`, read-only, no checkout) saves only the PR number as an artifact; stage 2 (`workflow_run`, runs from `main`) accepts only a number from it, reads the author and association again from the API, asks api.brin.sh for the verdict and adds the informational label `trust:safe` / `caution` / `suspicious` / `dangerous`; any failure → no label. Nothing gates on the label. Two stages because `pull_request_target` is blocked in public repos and a fork PR's own token cannot label | stage 2: the artifact was not a plain number (the log says so) |
| **`claude-review.yml`** (D250) | the label **`claude-review`** added to a PR (re-add to review a new push); same-repository PRs only | Claude Code (`anthropics/claude-code-action`) reviews the PR with `.claude/skills/review-wildfire-change/SKILL.md` and posts inline comments + one summary. Read-only tools only (`Read`, `Grep`, `Glob`, `gh pr view/diff/comment`); the PR's own `.claude/settings.json` and hooks are not loaded (`--setting-sources user`). Our stand-in for World Monitor's CodeRabbit / Greptile / Strix reviewers. Needs the secret **`ANTHROPIC_API_KEY`** | the secret is missing (first step says so, before any spend), or the API refused the call |
| `.github/dependabot.yml` | actions + base images monthly; Python + npm weekly, **security only** | one grouped PR a month bumping the actions above (it keeps the SHA pins and their `# vX.Y.Z` comments up to date) and one for the container base images in `docker/` (D113). Python (`uv.lock`) and npm (`web/`, `site/`, `fleet-ui/`) get **no** routine bumps (`open-pull-requests-limit: 0`, pinned on purpose) but do get a PR for each security advisory (D250; needs "Dependabot security updates" on in Settings → Code security) | — |
| `.github/CODEOWNERS` (D250) | every PR | asks `@ajsaliba` to review a change to a team-decision file: the contract, the architecture registry and lock, the frozen sets, `.github/`, the CI rule scripts, the Claude hooks, `.githooks/`, `LICENSE`, `AGENTS.md`, `CLAUDE.md`. Blocking only if branch protection turns on "Require review from Code Owners" (off today) | — |

### Workflow conventions (D250, World Monitor's)

- **Every third-party action is pinned to a full commit SHA** with the version as a comment
  (`uses: actions/checkout@3d3c42e… # v7.0.1`). A tag can be moved to other code by whoever controls the action's
  repository; a SHA cannot. Dependabot updates both the SHA and the comment.
- **Least privilege:** `permissions: contents: read` (or `{}`) at the top, more only on the job that needs it.
- **Concurrency on every workflow:** a new push to a PR cancels that PR's older run; runs on `main`, scheduled scans
  and deploys are never cancelled midway. A workflow whose jobs have their own `concurrency:` (`deploy-site.yml`) has
  no workflow-level group: a workflow group with the same name as a job group deadlocks and fails the job before it
  starts ([`docs/solutions/ci-cd/concurrency-group-deadlock.md`](solutions/ci-cd/concurrency-group-deadlock.md)).
- **Scheduled jobs run only in this repository** (`if: github.event_name != 'schedule' || github.repository ==
  'ajsaliba/Wildfire-Multi-Agent'`), so a fork's copy of a cron never spends its owner's minutes.
- **Every job has `timeout-minutes`**, so a hung step cannot hold a runner for GitHub's 6-hour default.
- **User text never goes into a `run:` script through `${{ }}`**: branch names, titles and labels arrive as `env:`.
- **A new or changed workflow gets its row in the table above** in the same PR.

### Local git hooks (`.githooks/`, D250)

`make hooks` (= `git config core.hooksPath .githooks`) turns on the same first line of defence on your laptop, for
commits made from any terminal, not only from Claude Code: **pre-commit** refuses commits onto a branch whose PR is
merged or closed, invisible Unicode in staged files, and ruff errors in staged Python; **pre-push** refuses orphan
branches and branches > 20 commits ahead of `main` (`WILDFIRE_ALLOW_LONG_BRANCH=1` overrides), then runs the
contract-sync and architecture checks. Details: `CONTRIBUTING.md` › Git hooks.

## The team-rule check (`scripts/ci_pr_checks.py`)

It compares the PR branch with `main` (`git diff main...HEAD`, three dots = only what *this branch* changed).

**Errors** (block the PR):

1. `configs/test_set.yaml` or `configs/val_set.yaml` differs from the tag `test-set-v1` (rule 2).
2. `src/contract.py` or `web/src/contract.ts` changed but `PROJECT.md` did not (rule 1, `/contract-change`).
3. A new or changed `experiments/<run_id>/` folder is missing `config.yaml`, `seed.txt` or `commit.txt` (rule 3).
4. `docs/system/components.yaml` or `docs/system/architecture.lock.json` changed without a `PROJECT.md` change naming
   the lock's newest decision, the registry changed without the lock being regenerated, or the PR lacks the label
   **`architecture-change`** (added by a human after the team agreed; D169, `/architecture-change`). Adding or removing
   a label re-runs the check.
5. **The history was rewritten (D227, `/project-history`).** This is an error when a history file was deleted or moved,
   or when lines were removed from:
   - a released notes file (`docs/releases/<tag>.md` whose tag exists, or `docs/releases/retired/`);
   - `docs/JOURNAL.md` or `docs/log/WORKLOG.md`.

   Adding lines is always fine; corrections go in an appended `## Update YYYY-MM-DD` section. A real correction needs
   the label **`history-correction`**, added by a human after the team agreed. The label turns these errors into
   warnings.

**Warnings** (yellow notes, never blocking): branch name not `feat/ fix/ chore/ contract/ exp/`; more than ~400
changed lines (lockfiles, experiments, data and figures not counted); a `configs/*.yaml` change without a
`PROJECT.md` §16 row (rule 7); a module changed without its `docs/how-<module>-works.md`; lines removed from an
existing `docs/audit/` report or `experiments/` file (D227: records grow by dated updates); code changed without a line
in `docs/releases/UNRELEASED.md` (D227: every PR lists its change for the next release).

Run it yourself before pushing:

```sh
uv run python scripts/ci_pr_checks.py --base origin/main
```

**Removed 2026-10-18 (D66):** `web.yml` (its typecheck + build is the first half of `integration.yml`), `release.yml`
(whole-project `v*` releases were never used; versions are per simulator in `docs/releases/`, and the built viewer is
the `viewer-build` artifact of `integration.yml`), `stale.yml` (two people and a tracker: auto-closing PRs risked losing work).

## The PR format check (`scripts/ci_pr_format.py`)

- **Title** `type(scope): summary`, at most 72 characters, no final period. Types: `feat fix perf refactor test docs build
  ci chore results revert`; scope optional, lower case (`fire`, `env`, `viewer`, `ci`, …). Example:
  `feat(fire): 16 spread directions`. GitHub's default title (the branch name, e.g. "Feat/simv2 phase1") fails.
- **Description** with the three sections of the template, each with text (the template's hints are HTML comments
  and don't count). Dependabot PRs are checked on the title format only: no length limit (its generated titles reach 89+ characters and the bot cannot shorten them, D82).

```sh
uv run python scripts/ci_pr_format.py --title "feat(fire): 16 spread directions" --body-file body.md
```

## Running the CI steps locally

```sh
uv sync --locked
uv run ruff check .                         # whole repo except the vendored .claude/skills/webapp-testing (D138)
uv run python scripts/check_contract_sync.py
uv run pytest -q
uv run python scripts/make_sample_episode.py --policy nearest --seed 3 --tile chouf_01   # integration, simulator job:
uv run python scripts/check_episode.py                                                  #   record + check the file
git restore web/public/data && git clean -fd web/public/data                            #   drop the recorded run
npm --prefix web ci && npm --prefix web run build                                       # integration, viewer job:
uv run python scripts/check_episode.py --all --true-north   # what CI step "Sample episodes" runs (D173)
RUN_ID=chouf_01_r167c152k0_nearest_s13 PW_CHANNEL=chrome npm --prefix web run test:ci      #   play a demo episode headless
uv run python scripts/viewer_truth_reference.py ref.json --frames 5 --runs chouf_01_r167c152k0_nearest_s13 bentael_01_r116c159k0_nearest_s7 synthetic_wind_from_w_do_nothing_s0
(cd web && TRUTH_CI=1 node scripts/truth-check.mjs truth-out ../ref.json)                 #   the CI truth sample (preview on 4173)
uv export --locked --no-hashes --no-emit-project --no-dev -o req.txt                    # security audit
uvx --from pip-audit==2.10.1 pip-audit --strict --disable-pip --no-deps -r req.txt --ignore-vuln CVE-2026-137940 --ignore-vuln GHSA-rr9w-vmjp-9cg9  # D256
npm --prefix web audit --audit-level=high
```

## What CI deliberately does not do

- **The learning library:** CI installs no extras, so `tests/test_agents.py` (COMMANDER, D207) skips itself
  (`pytest.importorskip("torch")`) and nothing else imports PyTorch or Stable-Baselines3. Keep it that way: on Linux
  `uv` would download the CUDA build of PyTorch (several GB). Run those tests locally after `uv sync --extra rl`.
- **The laptop Playwright tests** (`web/tests/*.spec.ts`: GPU, North-up, flight limits, direction): they need the laptop GPU
  and a visible window (`web/playwright.config.ts`). CI runs only `web/tests/ci/` with software WebGL.
- **Benchmark budgets:** `weekly.yml` runs on a 4-vCPU GitHub machine, not on our laptops. Its numbers show a
  week-to-week trend only. The PROJECT.md §15 budgets are measured and reported on the laptops.
- **The test set** is never evaluated in CI. `weekly.yml` uses `--set val` only.
- **Training.** CI never trains. Experiments run on the laptops (`/experiment-run`).

## The architecture guard (`architecture.yml`, D169)

The architecture is locked in two files: `docs/system/components.yaml` (components, one responsibility each, who may
import whom) and `docs/system/architecture.lock.json` (generated from the code: each component's public interface and
every name it imports from another component). `scripts/check_architecture.py` reads the code with `ast` and compares.

| Check | Runs | Fails when |
|---|---|---|
| `Architecture / <component>` (one per component, 21 today) | `check_architecture.py --component <id>` | this component imports a component outside its `depends_on`; adds, removes or re-shapes a public name (function parameters, class bases, public methods and attributes, constants); starts or stops using a name of another component, or another component starts or stops using one of its names; a private `_name` of it is imported from outside; its registry entry changed; its two docs are missing or stale |
| `Architecture / whole system` | `check_architecture.py` + `check_component_docs.py` | any of the above anywhere, a dependency cycle, a module no component owns, a component added or removed |

Private names (leading underscore) are free: that is where normal changes go. The lock changes only on purpose:
`uv run python scripts/check_architecture.py --write-lock --decision Dnnn` (refuses an id not in `PROJECT.md`), a
§16 row, and the human-applied PR label (team rule 4 above). The same checks run in `pytest`
(`tests/test_architecture.py`, `tests/test_architecture_lock.py`) and in Claude's hooks (after each Python edit, and
before Claude may end a turn). Limit: the TypeScript of the viewer and the site is not parsed; their link to Python is
the contract mirror (`check_contract_sync.py`) and the episode check (`integration.yml`).

The label must exist once in the repository: `gh label create architecture-change --description "Approved change to the
locked system architecture (D169)"`.

## History protection (D227)

The project history is append-only (`/project-history`, `CLAUDE.md` hard rule 11). Three layers protect it:

| Layer | What it stops | Who it binds |
|---|---|---|
| `.claude/hooks/guard.py` rule 5 | Claude deleting or moving tags, force-pushing `main` or tags, deleting Releases, rewriting history files | Claude Code sessions |
| `scripts/ci_pr_checks.py` error 5 (**Team rules**, a required check) | a PR that deletes history files or removes lines from released notes / logs, unless labelled `history-correction` | every PR |
| GitHub branch protection on `main` (below) | direct pushes to `main` | everyone |

**Not yet applied (repo owner's call): a tag ruleset.** It stops anyone deleting or moving a tag, even outside Claude
and outside PRs:
```sh
gh api -X POST repos/ajsaliba/Wildfire-Multi-Agent/rulesets --input - <<'JSON'
{"name": "Protect tags", "target": "tag", "enforcement": "active",
 "conditions": {"ref_name": {"include": ["~ALL"], "exclude": []}},
 "rules": [{"type": "deletion"}, {"type": "update"}, {"type": "non_fast_forward"}]}
JSON
```
After this, a tag can still be created but not changed or deleted. Branch protection on `main` already blocks force
pushes for everyone except admins.

## GitHub settings: branch protection on `main` (applied 2026-11-12, D169)

Also on `main` since 2026-12-08 (D251): the ruleset **Protect Main Branch** (deletion and force push refused, no
bypass, so it binds admins too; it had an empty branch list and protected nothing before), Dependabot alerts and
security updates, and private vulnerability reporting. "Require review from Code Owners" stays off: with one
collaborator, who owns every listed file, it would only force admin overrides on the owner's own PRs.

`main` accepts changes only through a pull request (no approval count required: two people, and every PR is still
reviewed by the other teammate by team rule), and only when these checks are green:
**Team rules**, **Title + description**, **Architecture / whole system**, every **Architecture / &lt;component&gt;**
check (17 today) and, since 2026-12-08 (D251), **Unicode safety** (`lint.yml`, no path filter). They run on every PR, whatever it changes. Admins can still override in an emergency.

**Deliberately not required:** **Lint + tests (Python 3.11)**, **Simulator records a valid episode** and **Frozen v1
viewer builds and plays an episode**. Their workflows have path filters (`ci.yml` skips docs-only PRs, `integration.yml`
runs only for simulator/viewer paths), and a required check that never starts leaves the PR waiting forever. They still
run and show red on every PR they apply to: do not merge a red PR. To make them required, first give those workflows a
job that always reports (for example, run on every PR and skip the steps when no relevant file changed).

A new component's `Architecture / <id>` check is not required until it is added here:
`gh api -X POST repos/ajsaliba/Wildfire-Multi-Agent/branches/main/protection/required_status_checks/contexts -f "contexts[]=Architecture / <id>"`.
Optionally add `docs/system/components.yaml` and `docs/system/architecture.lock.json` to a `CODEOWNERS` file so both
teammates must review an architecture change.
This matters: the Tailwind 4 break (D80) reached `main` through a merged Dependabot PR.
