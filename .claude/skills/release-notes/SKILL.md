---
name: release-notes
description: Cut a version of the project and write its release notes. Covers every track (project-v*, python-sim-v*, web-viewer-v*), picking the version number, collecting docs/releases/UNRELEASED.md, the notes template, tagging the right commit, the version tables in docs/releases/README.md and CHANGELOG.md, LATEST, and the publish workflow. Use when a milestone or PR set is merged and the team wants a version, when someone asks "what changed since vX", "make a release", "tag this", "write the release notes", or when UNRELEASED.md has grown long. For a simulator FREEZE (sim_version bump) use /sim-release first, then this.
---

# Release notes and versions

The version history is **append-only**. Load `/project-history` before touching any tag or notes file. This skill
only ever **adds** to the history: a new notes file, a new tag, new table rows.

## 1. Which track, which number
| Track | Tag | Bump |
|---|---|---|
| Project (whole repo) | `project-vX.Y.Z` | **MAJOR** = contract version (`CONTRACT_VERSION`; v1 → 1.x, v2 → 2.x, v3 → 3.x). **MINOR** = a milestone merged into `main` (a part added or removed, a batch or phase done). **PATCH** = docs, CI or fixes with no behaviour change |
| Python simulator | `python-sim-vX.Y.Z` | MAJOR = `sim_version` (`configs/sim.yaml`). Before a freeze, `vN.0.0-alpha.K`. The freeze (`/sim-release`) makes `vN.0.0` + `sim-vN`. MINOR = tools around the same physics. PATCH = fixes with no effect on results |
| Web viewer (+ website) | `web-viewer-vX.Y.Z` | MAJOR = the episode format it reads. MINOR = features or a new look. PATCH = fixes |

- Every component release also gets a project release, or joins the next one. A project version names the component
  versions it contains.
- Retired tracks (`unreal-*`, D157) get no new versions.
- The current versions are in the "Current versions" table of `docs/releases/README.md`. Check the newest tags with
  `git tag -l '<prefix>*' --sort=-v:refname | head`.

## 2. Collect what changed
1. `docs/releases/UNRELEASED.md` is the list every PR adds to (`/docs-sync` step 5). Start from it.
2. Check it against git, so nothing is missing:
   `git log --first-parent --format='%ad %h %s' --date=short <previous-tag>..<commit>`, the PR descriptions
   (`gh pr view <n>`), and the `PROJECT.md` §16 rows (D-numbers) of the period.
3. For a simulator version, record `sim_version` and `config_hash`:
   `uv run python -c "from src.config import load_config, config_hash; c=load_config(); print(config_hash(c))"`.
   For a past commit, run it in a `git worktree` of that commit with the project's `.venv` Python.

## 3. Write `docs/releases/<tag>.md`
Plain words, short sentences, decision ids in brackets, numbers with their units. Template:

```markdown
# <Track name> vX.Y.Z: <what this version is, in a few words>

**Tag:** `<tag>` on <short sha> (<which merge / PR>) · **Date:** YYYY-MM-DD · **Track:** <track> ·
<simulator: **`sim_version`:** N · **`config_hash`:** `…`> <project: **Contract:** vN>

<One paragraph: what this version is for, and what did NOT change.>

## Changes since <previous version>
- **<Change> (Dnnn, #PR).** What changed, why, and the effect.

## Numbers
<before → after, with date + machine for any benchmark; baselines next to any RL number (hard rule 2)>

## Known limits
- <what is still missing or wrong — honest (hard rule 5)>

**Compare:** [`<prev>...<tag>`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/<prev>...<tag>)
```

The first line becomes the GitHub Release title, so keep "current version" and other status words out of it (they go
stale). Status belongs in the README table.

## 4. Update the indexes (living files, may be edited)
- `docs/releases/README.md`: a row in "All versions" (oldest first) and the "Current versions" table.
- `CHANGELOG.md`: project versions only. Add one line **at the top**; never edit the lines below.
- `docs/releases/LATEST`: the tag GitHub shows as "Latest". This is normally the newest `project-v*` tag.
- `docs/releases/UNRELEASED.md`: move the released bullets into the notes and leave `*(nothing yet)*`.
- Docs that name the current version: `README.md` (current version), `START_HERE.md`, `site/shared/content.ts`
  (versions), `docs/log/WORKLOG.md` (one line). Run `/docs-sync`.

## 5. Tag and publish
1. Merge the PR first. Tag the **merge commit on `main`** (`git log --first-parent origin/main`), so the tag is on
   `main`'s history.
2. `git tag -a <tag> -m "<title from the notes>" <commit>`. When tagging a past commit after the fact, give the tag the
   version's own date and say so in the message:
   `GIT_COMMITTER_DATE="<commit date>" git tag -a <tag> -m "<title> (tagged YYYY-MM-DD)" <commit>`.
3. Ask the team, then `git push origin <tag>`.
   - `python-sim-v*` and `web-viewer-v*` tags also **publish container images** to GHCR (`containers.yml`, D113).
   - `project-v*` tags publish no images.
4. `release-notes.yml` creates or updates the GitHub Release from the notes file when `docs/releases/**` reaches `main`
   or a `chore/release*` branch. You can also run it by hand from the Actions tab. A notes file whose tag is not
   pushed is skipped with a warning.

## Never
- Never move, delete or re-create a tag. A wrong tag stays, and a new version fixes it (`/project-history`).
- Never rewrite a released notes file. Append an `## Update YYYY-MM-DD` section at its end.
- Never tag a commit that is not on `main` (a feature branch tag is lost after a squash).
- Never put an RL result in notes without the baselines next to it (hard rule 2).
