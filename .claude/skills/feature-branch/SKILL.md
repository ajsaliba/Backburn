---
name: feature-branch
description: Git and GitHub workflow for the team — one branch per feature off main, small PRs (~400 lines) reviewed by the other teammate within 24 h, issues on the GitHub Projects board, commit message style. Use before starting any new piece of work, when committing, or when opening a PR.
---

# Branch-per-feature workflow (PROJECT.md §11)

1. Start from fresh `main`: `git switch main && git pull && git switch -c <type>/<topic>`
   - types: `feat/` new capability · `fix/` bug · `chore/` tooling/docs · `contract/vN-<topic>` contract change · `exp/` experiment-only
2. Commit small and often; message = imperative summary line + *why* in the body.
   End every commit with the attribution trailer configured for Claude Code.
3. Before pushing: `uv run pytest -q` (via the `test-runner` subagent) and, if `web/` changed,
   `npm --prefix web run typecheck`.
4. Push + PR: `git push -u origin HEAD` then
   `gh pr create --fill --base main` and add `Closes #<issue>` so the Projects board updates itself.
   Ask the human before pushing — PRs are visible to the teammate.
5. Keep PRs under ~400 changed lines (excluding generated files and lockfiles); split otherwise.
6. Never commit `data/raw/`, checkpoints, `node_modules/`, `.env`.
7. Every PR that changes behaviour updates the matching `docs/how-<module>-works.md`.
