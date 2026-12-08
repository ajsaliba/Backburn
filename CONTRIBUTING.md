# Contributing to Wildfire Containment RL

Thank you for your interest in this project. Wildfire Containment RL is a course project (COE550, Lebanese American
University, Fall 2026) by **Antonios Saliba** and **Charbel Chaaya**. An RL **commander** learns to send helicopters,
engine crews, hand crews and drones to contain a simulated wildfire on real Lebanese terrain, and is tested against
dispatch rules and an optimization baseline on maps, fires and winds it never trained on.

The project is graded, and the two of us must be able to explain every line in front of the instructor. So:
- **Everyone** is welcome to open issues: bugs, questions, realism problems in the physics or the data, ideas.
- **Code changes** come from the two team members. A pull request from outside the team may be declined, or
  rewritten by us with credit. Open an issue first and we will say whether a PR makes sense.

## Table of contents
- [Architecture overview](#architecture-overview)
- [Getting started](#getting-started)
- [Development setup](#development-setup)
- [Complete one change](#complete-one-change)
- [Verify the changed path](#verify-the-changed-path)
- [CI workflows](#ci-workflows)
- [How to contribute](#how-to-contribute)
- [Pull request process](#pull-request-process)
- [AI-assisted development](#ai-assisted-development)
- [Coding standards](#coding-standards)
- [Working with the contract](#working-with-the-contract)
- [Generated files](#generated-files)
- [Adding map tiles](#adding-map-tiles)
- [Adding a baseline or a policy](#adding-a-baseline-or-a-policy)
- [Changing a number or the physics](#changing-a-number-or-the-physics)
- [Versions and releases](#versions-and-releases)
- [Reporting bugs](#reporting-bugs)
- [Feature requests](#feature-requests)
- [Security](#security)
- [Code of Conduct](#code-of-conduct)
- [Licence](#licence)

## Architecture overview
The Python simulator is the core. It reads real terrain (Copernicus DEM, ESA WorldCover, OpenStreetMap roads) for
30 m cells, spreads fire with the Rothermel (1972) model, moves scripted units, and wraps it all in a Gymnasium
environment that the commander (PPO) learns on. Episodes are recorded to files that the web viewer replays in 2.5D.
Before writing code, read [`START_HERE.md`](START_HERE.md) (where the project stands) and the section of
[`PROJECT.md`](PROJECT.md) you will touch (the full spec, plan and decision log; it is long).

### Key technologies
| Technology | Purpose |
|---|---|
| Python 3.11 + [`uv`](https://docs.astral.sh/uv/) | simulator, environment, baselines, evaluation, scripts |
| NumPy / SciPy (+ optional Numba) | fire physics and routing; Numba kernels give identical results, only faster (D86) |
| Gymnasium | the environment API (`env.step` → `obs, reward, terminated, truncated, info`) |
| Stable-Baselines3 + sb3-contrib (MaskablePPO), PyTorch (CUDA), TensorBoard | training the commander |
| rasterio | building map tiles from public rasters (extra `gis`) |
| pytest · ruff | tests (`tests/`) · lint and import order |
| React + TypeScript + Tailwind (Vite), Three.js via React Three Fiber + drei | the 2.5D replay viewer (`web/`) |
| Playwright | browser tests of the viewer (`web/tests/`) |
| React + Express + Cloudflare Workers | the descriptive project website (`site/`) |
| Docker, Kubernetes (kustomize), GitHub Packages | container images of the simulator, viewer and site (D113) |
| GitHub Actions | CI, integration, PR rules, releases, weekly health |

### Tracks
One repository holds two version lines, each with its own tags and notes in [`docs/releases/`](docs/releases/README.md):

| Track | Where | Status |
|---|---|---|
| Python simulator | `src/`, `configs/` | **active**: the only simulator used for results |
| Web viewer | `web/` | active; reads episode files of contract v1 (newer episodes are normalised) |

### Directory structure
| Directory | Purpose |
|---|---|
| `src/contract.py` | the frozen contract: constants, cell states, channel order, unit modes, action shape, `CONTRACT_VERSION` |
| `src/fire/` | Rothermel table, moisture cycle, directional spread field, `FireGrid` spread and spotting |
| `src/mapprep/` | real tiles, synthetic maps, map variation, roads and real places |
| `src/units/` | helicopter, engine, hand crew and drone **scripts** on a shared movement base; terrain and road routing |
| `src/env/` | `WildfireEnv`, fleet per episode, scenarios, threat map, observation, reward, recorder |
| `src/baselines/` | dispatch-rule baselines (do-nothing, random, nearest-flames, ...) |
| `src/eval/` | evaluation harness on the frozen sets (confidence intervals), realism probes |
| `configs/` | **every tunable number** (`fire.yaml`, `units.yaml`, `scenario.yaml`, `reward.yaml`, `tiles.yaml`, ...) and the frozen scenario sets |
| `data/` | built map tiles and road caches (committed); raw rasters stay in `data/raw/` (ignored) |
| `experiments/` | one folder per run: config, seed, commit, results |
| `tests/` | pytest suite, including the simulator sanity tests of `PROJECT.md` §15 |
| `scripts/` | benchmarks, acceptance table, episode recording and checks, CI checks, tile tools |
| `web/` | the replay viewer (see `web/CLAUDE.md`) |
| `site/` | the project website (see `site/CLAUDE.md`, `docs/how-site-works.md`) |
| `docker/` · `deploy/k8s/` · `compose.yaml` | container images and cluster files (`docs/how-containers-work.md`) |
| `docs/` | how each module works, user guide, architecture, assumptions, decisions, releases, logs |
| `.github/` | workflows, PR template, issue templates, Dependabot, labeler |
| `.claude/` | Claude Code skills, subagents and hooks used by the team |

Every directory is described in [`REPOSITORY.md` › Repository layout](REPOSITORY.md#repository-layout). Each module has a
plain-language guide in `docs/how-<module>-works.md`, indexed in [`docs/knowledge/README.md`](docs/knowledge/README.md).

## Getting started
**Team members** clone the repository directly:
```sh
git clone https://github.com/ajsaliba/Wildfire-Multi-Agent.git
cd Wildfire-Multi-Agent
```
**Others** fork it on GitHub, clone the fork, and add this repository as `upstream` to stay current:
```sh
git clone https://github.com/<your-username>/Wildfire-Multi-Agent.git
cd Wildfire-Multi-Agent
git remote add upstream https://github.com/ajsaliba/Wildfire-Multi-Agent.git
```
Then create a branch from the current `main` (`origin/main` for the team, `upstream/main` for a fork):
```sh
git fetch origin
git switch -c feat/<topic> origin/main
```
Branch prefixes the CI expects: `feat/` · `fix/` · `chore/` · `contract/vN-<topic>` · `exp/`. Others get a warning.

## Development setup
Python 3.11 through `uv`, and Node.js 22 (the version CI uses) for the viewer and the site. The map tiles and road
caches come with the repository (D107), so nothing has to be downloaded to run the simulator.

```sh
# Python: run ONE uv sync with every extra you need (each sync removes extras you did not list)
uv sync --extra rl --extra gis --extra speed   # core + PyTorch/SB3/TensorBoard + rasterio + Numba
npm --prefix web ci                             # viewer
npm --prefix site ci                            # website (only if you work on site/)
make hooks                                      # once per clone: git hooks in .githooks/ (= git config core.hooksPath .githooks)

# Checks (CI runs the same ones); `make verify` runs lint + check + test in one go
uv run ruff check .
uv run python scripts/check_unicode_safety.py
uv run python scripts/check_contract_sync.py
uv run python scripts/check_architecture.py
uv run pytest -q
npm --prefix web run typecheck

# Run things
uv run python scripts/make_sample_episode.py --policy nearest --seed 0 --split val   # record an episode
npm --prefix web run dev                       # viewer at http://localhost:5173
npm --prefix site run dev                      # website at http://localhost:5174 (API :3001)
uv run python -m src.eval.run_set --set val --policies do_nothing random nearest      # evaluate → experiments/
```
- **GPU (training only):** PyTorch comes from the CUDA 13.0 wheels and needs an NVIDIA driver that supports CUDA ≥ 13.0.
  Check with `uv run python -c "import torch; print(torch.cuda.is_available())"`.
- **Without Numba:** set `WILDFIRE_NUMBA=0`; results are identical, only slower.
- **No setup at all:** the container images run the simulator and the site with Docker
  (see [`REPOSITORY.md` › Run with Docker or Kubernetes](REPOSITORY.md#run-with-docker-or-kubernetes-no-setup)).
- **Windows:** scripts that use `SubprocVecEnv` need an `if __name__ == "__main__":` guard.
- **No API keys or `.env`** are needed to run, test or build anything locally. The Cloudflare token for the site deploy
  lives only in the repository's GitHub secrets.

Every command, with its options, is in [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) §5. If a setup step fails, see its
§8 Troubleshooting.

### Git hooks

`make hooks` turns on two git hooks (`.githooks/`, D250, World Monitor's husky hooks for this repo):

- **pre-commit:** refuses a commit onto a branch whose PR is already merged or closed; refuses invisible or
  direction-changing Unicode in the staged files; runs ruff on the staged Python files.
- **pre-push:** refuses a branch that shares no history with `main` or is more than 20 commits ahead of it (a sign it
  was cut from a stale local `main`; override with `WILDFIRE_ALLOW_LONG_BRANCH=1`); runs the contract-sync and
  architecture checks.

They need Python 3.11+ (`uv sync` first, or set `WILDFIRE_PYTHON`). A green hook proves only these local checks;
the PR's CI still decides. Without GNU `make` (plain Windows), run `git config core.hooksPath .githooks`.

### Before you start a change
Run `git status --short --branch`. Start new work on a fresh branch from the current `main`; continue existing PR
work on that PR's branch. Do not start a second branch or PR for something that already has one.

## Complete one change
1. **Say what the change should do** before editing: the command or action, and the expected result. One sentence is
   enough for a small fix; for larger work, list acceptance criteria, what is out of scope, and the files you expect
   to touch.
2. **Find only the path you need.** Start from the code map in [`CLAUDE.md`](CLAUDE.md) and the module's
   `docs/how-<module>-works.md`. Read the callers and the existing tests before adding anything new.
3. **Reproduce the current behaviour** and, for physics or speed, measure it (see
   [Changing a number or the physics](#changing-a-number-or-the-physics)).
4. **Make the smallest complete change** that fixes the cause. Reuse the existing patterns. Add a test when the
   existing tests cannot show that the new behaviour is right.
5. **Verify the same action and result.** A timeout, a skipped job or a missing prerequisite is not a pass.
   Measure before and after for every speed claim, and report the date and machine.
6. **Record your decisions.** Every new assumption, changed number or changed behaviour gets a `proposed` row in
   `PROJECT.md` §16 and detail in [`docs/knowledge/implementation-decisions.md`](docs/knowledge/implementation-decisions.md),
   in the same PR. If the code and `PROJECT.md` disagree, stop and ask.
7. **Update the docs** that describe what you changed (`how-*-works.md`, `USER_GUIDE`, `ARCHITECTURE`, `START_HERE`,
   READMEs, nested `CLAUDE.md`, skills, screenshots), in the same PR (skill `/docs-sync`).
8. **Deliver** the PR with the evidence, and say what you did not verify. Stop when the agreed scope is done.

## Verify the changed path
Run the focused checks first and the heavy ones one after another.

| You changed | Run |
|---|---|
| anything in Python | `uv run ruff check .` · `uv run pytest -q` |
| anything in `src/` or `scripts/`, or `docs/system/components.yaml` | `uv run python scripts/check_architecture.py` (whole system; `--component <id>` for one); a failure means the change must fit the architecture (`/architecture-guard`), not the lock |
| `src/fire/`, `src/units/`, fire or unit configs | the above + `scripts/diag_fire_direction.py` before/after · `scripts/benchmark.py` · `/physics-acceptance` skill · `physics-reviewer` subagent |
| the whole simulator before a release | `uv run python scripts/acceptance.py --window 192` (PASS/FAIL table, ~8 min) |
| `src/contract.py`, the recorder, the observation | `scripts/check_contract_sync.py` · `scripts/make_sample_episode.py` then `scripts/check_episode.py` · `contract-guardian` subagent |
| training code | `src/agents/` (COMMANDER, D207), entry `scripts/train_commander.py`, settings `configs/training.yaml`; `docs/how-training-works.md` |
| `web/` | `npm --prefix web run typecheck` · `npm --prefix web run build` · `cd web && npx playwright test` |
| `site/` | `npm --prefix site run typecheck` · `npm --prefix site test` · `npm --prefix site run build` |
| `docker/`, `deploy/`, `compose.yaml` | `docker compose up --build` and open the site and viewer |
| `.github/workflows/` | the Workflow lint job runs on the PR; add or update the workflow's row in `docs/how-ci-works.md` |
| any Markdown file | the Lint workflow's Markdown ratchet: `python .github/scripts/markdown_ratchet.py` (no new MD012/MD022/MD032 blank-line violations in files you touch) |

The speed budgets (`PROJECT.md` §15) are: fire alone ≥ 1,000 physics steps/s; at window 192 the full env ≥ 30
decisions/s per process and PPO training ≥ 75 decisions/s.

Before handing a change over, run `git diff --check` and `git status --short`, and report the commands you ran,
their results, and what remains unverified.

## CI workflows
All of these are in [`.github/workflows/`](.github/workflows/) and explained in
[`docs/how-ci-works.md`](docs/how-ci-works.md).

| Workflow | When | What |
|---|---|---|
| CI | every PR into `main` and push to `main` (not docs-only) | ruff, contract sync, pytest |
| Integration | PRs touching the simulator or viewer | records an episode, checks its format, viewer browser tests |
| PR checks | every PR | **fails** if the frozen sets differ from their tag, the contract changed without a §16 row, or an experiment folder lacks config/seed/commit; warns on PR size, branch name, a config without a §16 row, a module without its `how-*-works.md` |
| PR format | every PR | title `type(scope): summary` and the template sections filled in |
| Site · Deploy site | PRs and pushes touching `site/` or `web/` | site build and tests; a preview deploy on PRs, production on merge |
| Containers | PRs and pushes | builds the three images, runs them in a kind cluster, publishes on `main` |
| Security audit | dependency file changes | `uv.lock` and npm lockfile audits |
| Workflow lint | workflow file changes | checks the workflow files |
| Viewer truth check | PRs with the label `truth-check` (~1 h); pushes to `main` | the viewer draws three committed episodes exactly as recorded (add the label for `web/`, recorder or episode-format changes) |
| Lint | every PR and push to `main` | unicode safety on every tracked file; on PRs, no new Markdown blank-line violations (D250) |
| CodeQL | daily, by hand | static security analysis of Python, TypeScript and the workflows; results under Security → Code scanning |
| CI health | Mondays | one rolling issue per failing-main, flaky or slowed-down workflow (label `ci-health`) |
| Contributor trust | PRs from outside contributors | an informational `trust:<verdict>` label (api.brin.sh) |
| Claude review | the label `claude-review` on a PR | an AI review with the repository's review skill (needs the `ANTHROPIC_API_KEY` secret) |
| Release notes | notes file changes on `main` | publishes `docs/releases/<tag>.md` as a GitHub Release |
| Weekly health | Mondays 04:00 UTC | baselines on validation scenarios + benchmark on fresh `main` |

Pull requests from forks run without secrets, so the site preview deploy is skipped for them.

## How to contribute
### Contributions we welcome
- **Bug reports** with the command, seed and commit that show the problem
- **Realism reviews** of the physics and the unit numbers: every assumed number is flagged 🔴/🟡 in
  [`docs/knowledge/assumptions.md`](docs/knowledge/assumptions.md); sources that confirm or correct one are very useful
- **Lebanese wildfire knowledge:** real fire seasons, fuels, helibases, water points, response times
- **Documentation fixes:** unclear explanations, broken links, typos
- **Viewer feedback:** what is hard to read or understand in a replay

### What we are especially looking for
- Published values for the 🔴 assumptions (bucket sizes, line-building rates, travel speeds, turnaround times)
- Data sources for Lebanese fire history that could check the simulator's realism
- Ideas for fair baselines that a real dispatcher would use

## Pull request process
1. **One change per PR**, under about 400 changed lines (lockfiles, data and experiments not counted); split
   bigger work. Check that no PR already exists for it, and push fixes to the existing PR's branch.
2. **Follow [Complete one change](#complete-one-change).** Fill the template
   ([`.github/pull_request_template.md`](.github/pull_request_template.md)): **What**, **Why** (tracker task id, issue
   with `Closes #12`, or `PROJECT.md` §16 row), **How it was tested** (commands and numbers), and the checklist.
3. **Bring the branch up to date** with `main` before pushing, rerun the affected checks after resolving conflicts,
   and never skip hooks with `--no-verify`. Never push to `main` directly.
4. **Open the PR into `main`** with `git push -u origin HEAD`, then on github.com or with `gh pr create --base main`.
5. **CI must be green**, and the yellow warnings should be fixed too.
6. **UI changes carry screenshots** of the changed viewer or site in the PR description (desktop, and mobile for the
   site), uploaded into the description, never pushed to a branch ([`AGENTS.md`](AGENTS.md#include-ui-evidence-in-pull-requests)).
7. **Stacked PRs:** a PR may target another open feature branch. Once that parent merges, retarget the child to
   `main` before merging it, or its commits never reach `main`.

### PR title convention
`type(scope): summary`, at most 72 characters, no final period. Types: `feat` `fix` `perf` `refactor` `test` `docs`
`build` `ci` `chore` `results` `revert`. The title becomes the commit message on `main` when the PR is squash-merged.
```
feat(fire): 16 spread directions
fix(containers): simulator Job fits on a 2-vCPU runner (D115)
docs: README + site README for the new UI, /docs-sync skill (D114)
perf(env): pooled threat map (D88)
results(eval): baselines 1-3 on the validation set
```

### Review process
- Every PR is reviewed by the **other teammate**, normally within 24 h, before it is merged.
- Files whose change is a team decision (contract, architecture lock, frozen sets, the CI gates, licence) have a code
  owner ([`.github/CODEOWNERS`](.github/CODEOWNERS)) who is asked for a review automatically.
- An optional AI review: add the label `claude-review` (workflow `claude-review.yml`). It is advice; the checks and a
  human decide.
- Asking for changes is normal and collaborative.
- Tags (`sim-vN`, `test-set-vN`, version tags) are created only through the `/sim-release` skill and the rules in
  [`docs/releases/README.md`](docs/releases/README.md).

## AI-assisted development
We use [Claude Code](https://claude.com/claude-code) heavily, and the repository is set up for any agent:
[`AGENTS.md`](AGENTS.md) is the tool-neutral entry point (read by Codex, Gemini, Cursor, Copilot, …: how to start
safely, where each kind of change lives and how it is verified), [`CLAUDE.md`](CLAUDE.md) holds the full rules and the
code map, [`docs/solutions/`](docs/solutions/) the problems already solved once, `.claude/skills/` the team workflows (`/feature-branch`,
`/contract-change`, `/docs-sync`, `/physics-acceptance`, ...), `.claude/agents/` the subagents (`test-runner`,
`physics-reviewer`, `contract-guardian`, `module-explainer`) and `.claude/settings.json` the hooks (they block
reading large rasters, editing the frozen test set, and they lint after every edit). Commits made with Claude carry a
`Co-Authored-By` trailer. You may use any AI tool.

The bar is the same however the code was written. **You are responsible for understanding, and being able to
explain, every line you submit**: this is a graded course project and we defend it in front of the instructor.
Review AI output before committing it; treat the tool as a collaborator, not a replacement for your judgement.

## Coding standards
### Python
- Python 3.11, type hints, short functions with docstrings that say **what and why**.
- NumPy first; Numba only where a benchmark proved it is needed, and it must give identical results (`scripts/check_accel.py`).
- **No magic numbers:** every tunable or assumed number lives in `configs/*.yaml`, flagged 🔴 (a guess) or 🟡
  (sourced but uncertain) and listed in `docs/knowledge/assumptions.md`.
- **Seeds:** every random call goes through a seeded `np.random.Generator`.
- **Units are scripts.** Only the commander learns; do not add learning to units.
- `uv run ruff check .` must pass (rules `E F W I B UP NPY`).

### TypeScript (`web/`, `site/`)
- React + TypeScript + Tailwind (Vite). Avoid `any`; use proper types or `unknown` with a type guard.
- In the viewer, keep per-frame simulation data in refs and `useFrame`, not in React state.
- The site's text lives in `site/shared/content.ts`, its API rules in `site/shared/api.ts`.

### General
- Follow the style of the surrounding code; keep it simple and readable, no clever tricks.
- **Experiments are reproducible:** every run saves its config YAML, seed and git commit in `experiments/<run_id>/`.
- **Results are honest:** never report an RL result without the baselines next to it, and report small or negative results.
- **No large files in git:** raw rasters, checkpoints, `node_modules/`, build output and `.env` stay out.

## Working with the contract
The contract is the agreement between the simulator, the trainer and the viewers: observation shapes and channel
order, unit slots and modes, the action shape, the reward terms and the episode file format. It lives in
[`src/contract.py`](src/contract.py) (`CONTRACT_VERSION = 2`) and is described in `PROJECT.md` §5 and §10.2.

- **Frozen** means the shapes, channel order, slots, modes, reward terms and episode format. The **numbers** (reward
  weights, speeds, ...) live in `configs/*.yaml` and may be tuned, with a §16 row for each change.
- Change the contract only through the `/contract-change` skill, with **both team members**: a `PROJECT.md` §16
  row, `CONTRACT_VERSION + 1`, regenerated episode files. Every trained model becomes invalid.
- The web viewer (`web/src/contract.ts`) stays at v1;
  `scripts/check_contract_sync.py` compares it against the v1 values. CI runs it on every PR.

## Generated files
These files are committed but produced by scripts. Never edit them by hand; rerun the script instead.

| Files | Made by |
|---|---|
| `web/public/data/` (demo episodes and maps for the viewer) | `scripts/make_sample_episode.py` |
| `configs/test_set.yaml`, `configs/val_set.yaml` | `scripts/make_scenario_set.py`, **frozen** (tag `test-set-v1`): never edit or regenerate |
| `data/maps/`, `data/roads/` | `src/mapprep/build_tile.py`, `scripts/build_tile_bank.py`, `scripts/fetch_tile_roads.py` |
| `docs/figures/screens/` (viewer) | `web/scripts/docs-shots.mjs` |
| `docs/figures/screens/site-*`, `site/client/public/images/` | `web/scripts/site-shots.mjs` |
| `site/client/public/video/hero-fire.webm` | `web/scripts/site-hero-video.mjs` |
| `docs/audit/simv2/ACCEPTANCE.md` | `scripts/acceptance.py` |

## Adding map tiles
Tiles are 30 m grids built from public data (the `/map-tiles` skill has the details):
1. Add the tile to `configs/tiles.yaml` (or the bank in `configs/tile_bank.yaml`) with its centre and its split.
2. Build it with `uv run python -m src.mapprep.build_tile --tile <id>` (needs `--extra gis`) and fetch its roads
   with `scripts/fetch_tile_roads.py <id>`.
3. Check it with `pytest tests/test_maps.py` and a preview figure.
4. **Never** add a tile to the test split after the test set was frozen, and never train or tune on test tiles.

Data source requirements: freely accessible, with a licence that allows redistribution (as Copernicus DEM, ESA
WorldCover CC BY 4.0 and OpenStreetMap ODbL do), credited in [`REPOSITORY.md` › License and data](REPOSITORY.md#license-and-data).

## Adding a baseline or a policy
1. Add it next to the existing baselines in `src/baselines/` with the same signature,
   `policy(obs, mask, fleet, rng) -> action`, and pick only actions the mask allows.
2. Register it: `@register("name")` on the function (`src/policies.py`) and, for a new module, one import line in
   `src/baselines/__init__.py`. The evaluation harness, the live server and the recording scripts find it by name
   (D164). Add a test.
3. Evaluate on the **validation** set: `uv run python -m src.eval.run_set --set val --policies <name> nearest`.
   Read the paired differences and the confidence intervals, not single episodes.
4. The **test** set (`--set test --final`) is used once, for the final report.

## Changing a number or the physics
- **A number:** edit `configs/*.yaml`, update `docs/knowledge/assumptions.md`, add a `PROJECT.md` §16 row. If it
  changes the physics, bump `sim_version` in `configs/sim.yaml`, rerun the baselines and regenerate the viewer episodes.
- **The physics:** Python only (`src/fire/`, `src/units/`, `src/env/`). Measure before and after
  (`scripts/diag_fire_direction.py all --label before|after`, `scripts/benchmark.py`), follow `/physics-acceptance`,
  ask the `physics-reviewer` subagent, update `docs/how-<module>-works.md`. The fire model is the in-house Rothermel
  (1972), validated against Anderson (1982).

## Versions and releases
Each track has its own tags (`python-sim-vX.Y.Z`, `web-viewer-vX.Y.Z`), each with a notes file in `docs/releases/`. To use an older version, check out its tag,
for example `git checkout python-sim-v1.0.0`. The rules are in [`docs/releases/README.md`](docs/releases/README.md).

## Reporting bugs
Open an issue with the **Bug report** form ([new issue](https://github.com/ajsaliba/Wildfire-Multi-Agent/issues/new/choose)); its
fields ask for the following. A doubt about physical realism has its own **Realism report** form.
- **What you ran:** the command, config overrides, seed, tile, and the git commit (`git rev-parse --short HEAD`)
- **Expected and actual behaviour:** with numbers where you have them (burned ha, decisions/s, ...)
- **Error output:** the full traceback or the browser console messages
- **Screenshots** for the viewer or the site
- **Environment:** OS, CPU/GPU, Python and Node versions, and whether Numba was on

## Feature requests
Open an issue with the **Feature request** form, which asks for:
- **The problem** it solves
- **Your proposal**, in as much detail as you can
- **Alternatives** you considered
- **Who benefits**, and whether it fits the project's scope (`PROJECT.md` §8) and deadline

## Security
Do not report vulnerabilities in a public issue. See [SECURITY.md](SECURITY.md) for how to report one privately.

## Code of Conduct
This project follows its [Code of Conduct](CODE_OF_CONDUCT.md) (Contributor Covenant 2.1). By taking part you agree
to uphold it. Report unacceptable behaviour privately to the maintainers, as the Code of Conduct describes.

## Licence
The code is © 2026 Antonios Saliba under the [GNU AGPL-3.0](LICENSE). By contributing you agree that your contribution is
released under the same licence. Map data keeps its own licence; see [`REPOSITORY.md` › License and data](REPOSITORY.md#license-and-data).

Thank you for helping make the simulator more realistic and the results more trustworthy.
