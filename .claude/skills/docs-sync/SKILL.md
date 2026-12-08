---
name: docs-sync
description: Keep every Markdown document in sync with the code after ANY change — not only README.md but every concerned .md file (docs/how-*-works.md, USER_GUIDE, ARCHITECTURE, START_HERE, knowledge/, releases/, nested CLAUDE.md files, site/README.md, skills, logs). Use before every commit or PR, after any change to code, configs, UI, commands, versions, screenshots or decisions, and whenever the user says "update the docs", "update the README" or "document this".
---

# Docs sync: every concerned Markdown file, every change

**Rule (CLAUDE.md hard rule 9):** a change is not done until every Markdown file that describes the changed thing says
the same as the code. Updating only `README.md` is not enough. Do it in the **same branch and PR** as the change.

## 1. List what changed
`git diff --stat origin/main...HEAD` plus `git status --short`. Write down the *facts* that changed: names, files,
commands, ports, numbers, UI elements, screenshots, versions, decisions (D-numbers), behaviour.

## 2. Find every file that mentions them
Search all tracked Markdown for each fact (old name, file name, number, D-number, command):
```
rg -n --glob '*.md' --glob '!**/node_modules/**' -e '<old fact>' -e '<file name>' .
```
Then walk this map: change in → files to check.

| Change in | Check these Markdown files |
|---|---|
| any | `REPOSITORY.md` (current version table, status, part table, **repository layout**, commands) · `README.md` (landing page: support status, quick start, results, only when they change) · `START_HERE.md` · `docs/README.md` (doc map) |
| `src/fire/` · `configs/fire.yaml` | `docs/how-fire-works.md` · `src/fire/CLAUDE.md` · `docs/knowledge/assumptions.md` · `docs/knowledge/README.md` |
| `src/units/` · `configs/units.yaml` | `docs/how-units-work.md` · `src/units/CLAUDE.md` · `docs/knowledge/assumptions.md` |
| `src/env/` · `src/contract.py` · reward | `docs/how-env-works.md` · `src/env/CLAUDE.md` · `PROJECT.md` §5/§10 (contract: `/contract-change`) · `CLAUDE.md` contract block |
| `src/mapprep/` · `data/` | `docs/how-maps-work.md` · `docs/knowledge/README.md` |
| `src/eval/` · `src/baselines/` · results | `docs/how-eval-works.md` · `README.md` baseline table · `docs/REPORT_NOTES.md` · `site/shared/content.ts` (numbers) |
| `web/` (viewer, UI, episodes) | `docs/how-viewer-works.md` (interface, controls, screenshots) · `web/CLAUDE.md` · `README.md` "The web viewer" + screenshots · `docs/USER_GUIDE.md` §5.2 · `site/README.md` + site images if the look changed |
| `site/` | `site/README.md` · `site/CLAUDE.md` · `docs/how-site-works.md` · `.claude/skills/site-dev/SKILL.md` |
| `.github/` · CI | `docs/how-ci-works.md` · `README.md` `.github/` row |
| `docker/` · `deploy/` · `compose.yaml` | `docs/how-containers-work.md` · `.claude/skills/containers/SKILL.md` · `README.md` Docker section |
| `scripts/` | `README.md` scripts table + Run block · `docs/USER_GUIDE.md` commands · `CLAUDE.md` code map |
| a new module, library or language | `docs/ARCHITECTURE.md` · `CLAUDE.md` code map · `docs/knowledge/README.md` · `docs/system/components.yaml` (assign it to a component) |
| any code under a component's `paths` | that component's `docs/system/components/<id>/README.md` + `TECHNICAL.md` (`/component-docs`); communication or process changes → `docs/system/SYSTEM_DESIGN.md` (`/system-design`); run `scripts/check_component_docs.py` |
| a new command or workflow | `docs/USER_GUIDE.md` Part B |
| a decision / changed number | `PROJECT.md` §16 row (`proposed`) · `docs/knowledge/implementation-decisions.md` · `docs/knowledge/assumptions.md` |
| a version / tag | `/release-notes`: `docs/releases/<tag>.md` + both tables in `docs/releases/README.md` · `CHANGELOG.md` (project versions) · `LATEST` · `README.md` current version · `site/shared/content.ts` |
| **every PR** | `docs/releases/UNRELEASED.md`: one bullet under its track (step 5 below) |
| a skill, agent or hook | `CLAUDE.md` tooling list · `README.md` `.claude/` row · `.claude/skills/session-ritual/SKILL.md` if it changes the ritual |
| screenshots | every file that embeds them (search the image name) and their captions: the picture and its words must agree |

## 3. Update them
- Fix the fact where it is stated; don't add a second copy. If a file says "checked against `main` @ <commit> on
  <date>", refresh that line only when you really re-checked the whole file.
- Captions, alt text and dates must match the new screenshots (wind, time, tile, seed).
- Never edit history (D227, `/project-history`): old `PROJECT.md` §16 rows (only their status cell may change),
  `docs/JOURNAL.md` entries, `docs/log/WORKLOG.md` lines, `docs/audit/` reports, `experiments/` and released
  `docs/releases/<tag>.md` notes stay as written. Append instead, for example an `## Update YYYY-MM-DD` section. The
  guard hook and the PR check enforce this.
- Frozen things stay frozen (test sets, the contract v1 mirror).
- `docs/log/WORKLOG.md`: append one line for the change (date · who · type · what · result).

## 4. Check before committing
1. Re-run the search from step 2 for every *old* fact: no hits left outside history files.
2. Links: every `](path)` you added points to a file that exists.
3. List the Markdown files you updated in the commit message body and in the PR's "How it was tested" section.

## 5. Add the change to the next release
Append one bullet to `docs/releases/UNRELEASED.md` under its track (Project / Python simulator / Web viewer):
`- **<what changed>** (#PR, Dnnn): <one line on the effect>`. The PR check warns when code changed without it.
`/release-notes` turns these bullets into the next version's notes. For a check of the whole repo rather than one
change, use `/docs-audit`.
