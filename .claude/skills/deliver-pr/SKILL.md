---
name: deliver-pr
description: Finish every implementation task end to end - once the change is built and tested, add, commit and push it, open the PR into main, wait for the GitHub Actions checks, fix whatever fails until all are green, then tell the person who opened the PR that it is ready for review. Use always at the end of any task that changed files in this repo, without being asked, and when the user says "ship it", "push this", "open a PR" or "watch the checks".
---

# Deliver a change: commit → push → PR → green checks → notify

Standing instruction from Antonios (2026-12-24, D266): when an implementation is done and tested, deliver it without
asking first. It covers committing, pushing a feature branch, opening or updating its PR, and fixing its checks.
**It does not cover merging.** Merge only when the user asks for it in the current task.

Do not deliver when: the user said not to, the task was only a question or a plan, or local tests fail.

## 1. Before the commit
1. `/docs-sync` done; the tests for the changed parts pass (`AGENTS.md` "Verify"; run independent checks in parallel).
2. On a branch from `/feature-branch` (`feat/`, `fix/`, `chore/`…), never `main`. `git fetch` and check that `main` has not moved in a way that conflicts.
3. `git status` and `git diff`: stage **only this task's files, by name** (no `git add -A`: the working tree may hold
   someone else's work). No secrets, build output, raw data or checkpoints.

## 2. Commit, push, PR
1. Commit: `type(scope): summary` + why, ending with the configured attribution trailer. Never `--no-verify`.
2. `git push -u origin HEAD`. Never force push.
3. Reuse the branch's open PR (`gh pr view`), otherwise `gh pr create --base main` with a title of at most 72 characters and
   the What / Why / How it was tested sections of `.github/pull_request_template.md`. Test the text first:
   `uv run python scripts/ci_pr_format.py --title "…" --body-file <file>`.

## 3. Wait for the checks
- Run in the background, so the session is woken when it ends: `gh pr checks <n> --watch --interval 30`.
  Checks take a moment to register after a push: "no checks reported" means wait and retry, not success.
- A result counts only for the commit you pushed: `gh pr view <n> --json headRefOid` must equal `git rev-parse HEAD`.
- `--watch` exiting 0 does not prove success. Read every result: `gh pr view <n> --json statusCheckRollup`.
- Green = every check passed or was skipped on purpose. Pending, cancelled or missing is not green.

## 4. When a check fails
1. Read the log: `gh run view <run-id> --log-failed`. Find the cause and reproduce it locally when possible.
2. Fix the cause, rerun the local tests, commit, push, and go back to step 3.
3. Rerun a job without a change (`gh run rerun <run-id> --failed`) only when the log shows an outside fault (network,
   runner), and say so in the report.
4. Never make a check pass by weakening it: no deleted or skipped tests, looser limits, edits to the frozen sets or the
   architecture lock, or approval labels (`architecture-change`, `history-correction` are human decisions).
5. **Stop and ask** when the fix needs one of those, a secret, billing or a repository setting, when it leaves the task's
   scope, or when the same check still fails after three different fixes. Report the check, the cause and what was tried.

## 5. All green: notify and finish
1. Find who opened the PR: `gh pr view <n> --json author,url,headRefOid`.
2. Post **one** comment per green head commit, mentioning that login:
   `gh pr comment <n> --body "@<login> All checks passed on <short sha>. This PR is ready for review."`
   GitHub sends no notification for your own mention, and Claude acts through the user's account. So when the author is
   the signed-in user (`gh api user --jq .login`), also use the `PushNotification` tool if it is available.
3. If the PR is a draft: `gh pr ready <n>`.
4. Final message to the user: PR link, what changed, checks passed, anything fixed on the way, warnings left. Then stop.

If the user asked for the merge in this task: merge only after step 3 is green on the head commit, with
`gh pr merge <n> --merge --match-head-commit <sha>` (no `--admin`), then watch the workflows on `main` (a `site/`,
`web/` or `fleet-ui/` change deploys the site) and check the live result.
