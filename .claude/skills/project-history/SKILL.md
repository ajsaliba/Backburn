---
name: project-history
description: The rules that protect the project's history (D227) — tags, release notes, the decision log, the journal and work log, audit reports, experiment folders and main's commits are append-only, never deleted, moved or rewritten. Use BEFORE any git operation on tags or main (tag, push, rebase, reset, revert, amend), before editing or deleting anything under docs/releases/, docs/log/, docs/JOURNAL.md, docs/audit/, experiments/ or a PROJECT.md §16 row, when a hook or the "PR checks / Team rules" check reports a history problem, and when someone asks to "clean up", "fix", "rename", "re-tag" or "remove" old versions, notes or log entries.
---

# Project history is append-only (D227)

**Rule:** nobody changes the project's history. You may only **add on top of it**: a new version, a new notes
section, a new log line, a new decision row that supersedes an old one. This holds for people and for Claude.

## What counts as history
| History | Where | Allowed |
|---|---|---|
| Commits on `main` | git | new commits only. Undo with `git revert` (a new commit). Never rebase, reset, amend or force-push `main` |
| Tags | `project-v*`, `python-sim-v*`, `web-viewer-v*`, `unreal-*`, `sim-v*`, `test-set-v*`, `archive/*`, `backup/*` | new tags only. Never delete, move (`-f`) or re-create a tag |
| GitHub Releases | one per tag | created or updated by `release-notes.yml` from the notes. Never deleted |
| Released notes | `docs/releases/<tag>.md` once its tag exists, `docs/releases/retired/` | append an `## Update YYYY-MM-DD` section at the end. Never edit or delete existing lines |
| Decision log | `PROJECT.md` §16 rows | new rows. In an old row, only the **status** cell may change (proposed → accepted / rejected / superseded by Dnnn). A changed decision is a **new row** that names the old one |
| Journal + work log | `docs/JOURNAL.md`, `docs/log/WORKLOG.md` | new lines at the end. Never edit or remove a line |
| Records | `docs/audit/**`, `experiments/<run_id>/**` | new files and appended updates. A report can still be edited while its batch is open (the hook asks first). Never delete a record |
| Frozen sets | `configs/{test,val}_set.yaml`, `configs/{test,val}_v2_set.yaml` | never changed. A new set gets a new version and tag (hard rule 2) |

**Living files** describe the present and are edited freely, as long as they say what is true now: `README.md`,
`START_HERE.md`, `CHANGELOG.md` (add at the top, never remove lines), `docs/releases/README.md`,
`docs/releases/UNRELEASED.md`, `docs/releases/LATEST`, `docs/how-*-works.md`, component docs, skills.

## How to correct a mistake without rewriting history
- **A released notes file is wrong:** append `## Update YYYY-MM-DD` with the correction and the reason. Example:
  `python-sim-v3.0.0.md` ("now merged into main by #60").
- **A tag is on the wrong commit:** leave it. Make the next version (usually a PATCH) on the right commit and explain
  it in that version's notes.
- **A decision changed:** add a §16 row "Dnnn supersedes Dmmm" and mark the old row's status "superseded by Dnnn".
- **A commit on `main` is bad:** `git revert <sha>` in a PR. Never reset or force-push.
- **A part is removed** (as Unreal was, D157): delete the code, but keep its tags, Releases and notes. Notes move to
  `docs/releases/retired/`.
- **A real correction is unavoidable** (for example a secret committed into a notes file): ask the team. The PR then
  needs the label **`history-correction`**, applied by a human, and a §16 row that explains it. Remove only what must
  go, and record what was removed and why.

## Enforcement
- **Claude hook** (`.claude/hooks/guard.py`, rule 5):
  - An Edit or Write to released notes, the journal or the work log that removes text is denied. Rewriting a record
    asks first.
  - Shell commands that delete or move tags, force-push `main` or tags, delete Releases, run `filter-branch` /
    `filter-repo`, or remove or move history files are denied.
- **CI** (`scripts/ci_pr_checks.py`, check "PR checks / Team rules"):
  - A PR that deletes or moves a history file, or removes lines from released notes, `JOURNAL.md` or `WORKLOG.md`,
    fails unless a human added the `history-correction` label.
  - Removing lines from records is a warning.
- **GitHub** (repo owner): a ruleset can protect tags (`*`: no deletion, no update) and `main` (no force push, no
  deletion). This is the only guard that also binds people who skip the hooks. See `docs/how-ci-works.md`.

## Never, even when asked casually
- "Clean up the old tags / releases": no. Explain this rule. Old versions are documentation of the project.
- "Fix the typo in the v1.0.0 notes": append an update. Do not edit the line.
- "Squash / rebase main to tidy the history": no.
- "Remove that log entry": no. Append a correcting line instead.

If someone insists, stop and tell the humans this needs a team decision (`PROJECT.md` §16) and the
`history-correction` label. It is not Claude's call.
