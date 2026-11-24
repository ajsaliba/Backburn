---
name: docs-audit
description: Whole-repository documentation health pass — find and fix every stale fact, broken link, missing doc, outdated version table and undocumented change across all Markdown files, component docs, skills and the website text. Use before a release (/release-notes), at the start of a week, after several PRs were merged, after a big refactor, when someone asks to "check / refresh / reorganise all the docs", "is the documentation up to date", or when /docs-sync was skipped. /docs-sync covers one change; this covers the whole repo.
---

# Documentation audit (the whole repo)

`/docs-sync` keeps the docs right for **one** change. This skill checks **everything**, in five passes. It edits
living files only: history files are append-only (`/project-history`).

## Pass 1: automated checks (all must pass)
```
uv run python scripts/check_component_docs.py      # component docs name real paths
uv run python scripts/check_architecture.py        # registry, lock and code agree
uv run python scripts/check_contract_sync.py       # contract v3 on both sides
uv run python scripts/ci_pr_checks.py --base origin/main   # team rules, history rule, UNRELEASED reminder
```

## Pass 2: versions and history
1. Every tag of a live track has a notes file, and every notes file has a tag (or is a draft for the next version):
   `git tag -l 'project-v*' 'python-sim-v*' 'web-viewer-v*'` against `ls docs/releases/`.
2. `docs/releases/README.md` lists every version (oldest first). Its "Current versions" table names the newest tag of
   each track. `CHANGELOG.md` lists every `project-v*` tag (newest first). `LATEST` is the newest project tag.
3. `docs/releases/UNRELEASED.md` covers every PR merged since the newest project tag:
   `git log --first-parent --oneline <newest project tag>..origin/main`.
   If it has grown long, propose a release (`/release-notes`).
4. Every D-number in code comments and docs exists in `PROJECT.md` §16:
   `rg -o 'D[0-9]{3}' -g '*.md' -g '*.py' | sort -u` against the §16 rows.

## Pass 3: facts that go stale
Search all tracked Markdown for each fact below and compare it with the code or config. Leave out `node_modules`,
`docs/audit/`, `experiments/`, the journal, the work log and released notes.
`rg -n -g '*.md' -g '!**/node_modules/**' '<fact>'`
- **Versions:** "current version", `sim_version`, `CONTRACT_VERSION`, `config_hash`, the newest tags.
- **Numbers from configs:** value weights (`configs/tiles.yaml`), reward terms (`configs/reward.yaml`), fleet, window W,
  speeds (`configs/units.yaml`), budgets (`PROJECT.md` §15).
- **Counts:** components (`docs/system/components.yaml`), tests, tiles (train / val / test, excluded), scenarios per
  set.
- **Paths and commands:** every `` `path` `` and `uv run …` in the docs exists (`ls`, `--help`).
- **Status words:** "planned", "not yet", "TODO", "coming". Is it done now?
- **Screenshots:** every image link exists, and its caption matches the picture (tile, wind, time).

## Pass 4: coverage (is anything undocumented?)
- Every module in `src/` and every script is in the `CLAUDE.md` code map, the `README.md` layout table and
  `docs/knowledge/README.md`.
- Every component in `components.yaml` has `docs/system/components/<id>/README.md` + `TECHNICAL.md` (`/component-docs`).
- Every `docs/how-*-works.md` describes the current behaviour of its module (`module-explainer` subagent for a rewrite).
- Every new config key is in `docs/knowledge/assumptions.md` with its 🔴 / 🟡 flag.
- Every skill named in `CLAUDE.md` exists in `.claude/skills/`, and every skill folder is named in `CLAUDE.md`.
- `docs/README.md` (the doc map) links every top-level doc.

## Pass 5: structure
- One fact in one place. Where two files state the same number, make one of them link to the other.
- Each doc starts with what it is for and who it is for. Plain language for README files, detail in the technical docs.
- Links are relative and work on GitHub. Headings make a readable outline.

## Output
Fix what you can in one `chore/docs-audit-YYYY-MM-DD` branch. Add one line to `docs/releases/UNRELEASED.md` (Project)
and one to `docs/log/WORKLOG.md`. List anything you could not fix in the PR description, with file:line.
