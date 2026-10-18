---
name: feature-branch
description: Git and GitHub workflow for the team — one short-lived branch per change off main, a PR into main that CI must pass (lint, contract sync, C++ core compile check, pytest, team-rule check), reviewed by the other teammate. Use before starting any new piece of work, when committing, pushing or opening a PR.
---

# Branch → PR → CI → review (how the team works since 2026-10-17)

1. **Start from fresh `main`:** `git switch main && git pull && git switch -c <prefix>/<topic>`
   - prefixes the CI expects: `feat/` · `fix/` · `chore/` · `contract/vN-<topic>` · `exp/` (others get a warning)
2. **Commit small and often:** an imperative summary line, then *why* in the body. End every commit with the configured attribution trailer.
3. **Physics or env change?** Python only, with its tests (`/physics-acceptance`). No C++ port: `WildfireCore` is frozen at sim-v1 (decision 2026-10-18, §16 D59): Python is the only simulator, no C++ port.
4. **Before pushing,** run locally (via `test-runner`):
   - `uv run ruff check .`
   - `uv run python scripts/check_contract_sync.py`
   - `uv run pytest -q`
   - if `web/` changed: `npm --prefix web run typecheck`
5. **Push + PR:** ask the human first. Then `git push -u origin HEAD` and open the PR into `main`, either on github.com (the `gh` CLI
   is not installed on Charbel's laptop) or with `gh pr create --fill --base main` where it exists.
   Put "Closes #<issue>" if there is one, plus the test numbers.
6. **CI must be green** (`ci.yml`, `integration.yml`, `pr-checks.yml`, `pr-format.yml`). PR title `type(scope): summary`
   and the template's What / Why / How it was tested filled in (`scripts/ci_pr_format.py`). `pr-checks` **fails** if:
   - the frozen sets differ from their tag;
   - the contract changed without a `PROJECT.md` row;
   - an experiment folder lacks config/seed/commit.

   Yellow warnings (PR size, branch name, config without a §16 row, module without its `how-*-works.md`) should be fixed too.
7. **Review:** the other teammate reviews within 24 h. Keep PRs under ~400 changed lines (lockfiles, data, experiments not counted); split otherwise.
8. **Never** commit `data/raw/`, bank tiles, checkpoints, `node_modules/`, build output or `.env`. Never push to `main` directly.
   Tags (`sim-vN`, `test-set-vN`) only through `/sim-release`. Version tags (`python-sim-v*`, `web-viewer-v*`,
   `unreal-wildfiresim-v*`, `unreal-wildfire-v*`) follow `docs/releases/README.md`, always with a notes file.
9. Every PR that changes behaviour updates its `docs/how-<module>-works.md` (+ `ARCHITECTURE.md` / `USER_GUIDE.md` if layers or commands changed).
