# Versions and release notes

This folder is the project's version history. Every version has an annotated git tag, a notes file `<tag>.md` here,
and a GitHub Release made from that file by
[`.github/workflows/release-notes.yml`](../../.github/workflows/release-notes.yml).

The history is **append-only** (D227, skill `/project-history`). Tags, released notes and log entries are never deleted,
moved or rewritten; corrections are added on top. To cut a version, use the skill `/release-notes`. Changes that are
merged but not released yet are listed in [`UNRELEASED.md`](UNRELEASED.md).

## Tracks
| Track | Tag | Covers | Version rule |
|---|---|---|---|
| **Project** | `project-vX.Y.Z` | The whole repository: every part, docs, CI, tooling | MAJOR = contract version · MINOR = a milestone merged into `main` · PATCH = docs / CI / fixes with no behaviour change |
| **Python simulator** | `python-sim-vX.Y.Z` | `src/`, `configs/`: physics, maps, units, env, baselines, evaluation, training | MAJOR = `sim_version`; pre-releases `vN.0.0-alpha.K` before a freeze; `/sim-release` makes `vN.0.0` + `sim-vN` |
| **Web viewer** (+ website) | `web-viewer-vX.Y.Z` | `web/` (also served by `site/` at `/simulator/`) | MAJOR = episode format the viewer reads; MINOR = features; PATCH = fixes |
| Unreal Engine (**retired**, D157) | `unreal-wildfiresim-v*`, `unreal-wildfire-v*` | The removed `unreal/` projects | Closed. Notes kept in [`retired/`](retired/README.md) |

**Marker tags:**
- `sim-v1` = `python-sim-v1.0.0` and `sim-v3` = `python-sim-v3.0.0` mark the frozen simulators.
- `test-set-v1` and `test-set-v2` mark the frozen evaluation sets.

CI and the skills read these marker tags. **Archive tags** `archive/*` and `backup/*` keep rejected or parked work
reachable. They are not versions.

## Current versions (2026-11-25)
| Track | Current version | Status |
|---|---|---|
| Project | [`project-v3.0.1`](project-v3.0.1.md) ⭐ "Latest" on GitHub | contract v3 · sim-v3 · the two 72 h training runs (seeds 0, 1) |
| Python simulator | [`python-sim-v3.0.0`](python-sim-v3.0.0.md) = `sim-v3` | frozen 2026-11-24 · next: `python-sim-v3.1.0` (training speed setting) |
| Web viewer | [`web-viewer-v2.4.0`](web-viewer-v2.4.0.md) | reads episodes of contract v1–v3 |

## All versions, oldest first
Each project version lists the component versions it contains. The *Tagged* column shows when the tag was made, if
that was later than the commit.

| Date | Project | Python simulator | Web viewer | Other tags | Tagged |
|---|---|---|---|---|---|
| 2026-10-09 | *(repository created, `634ddb8`)* | | | | |
| 2026-10-13 | [v0.1.0](project-v0.1.0.md) plan, contract v1, tooling · [v1.0.0](project-v1.0.0.md) first complete system | [v0.1.0](python-sim-v0.1.0.md) first complete simulator | [v0.1.0](web-viewer-v0.1.0.md) first replay viewer · [v0.2.0](web-viewer-v0.2.0.md) unit motion, logistics, new UI | | project: 2026-11-25 · others: 2026-10-18 |
| 2026-10-14 | | [v0.2.0](python-sim-v0.2.0.md) corrected physics, tile bank, frozen sets | | `test-set-v1` | |
| 2026-10-15 | [v1.1.0](project-v1.1.0.md) sim-v1 frozen, tile bank, frozen sets | [v1.0.0](python-sim-v1.0.0.md) **sim-v1 frozen** | [v0.3.0](web-viewer-v0.3.0.md) perf presets, camera + compass fixes | `sim-v1` | project: 2026-11-25 · others: 2026-10-18 |
| 2026-10-16 | [v1.2.0](project-v1.2.0.md) validation results, true-size viewer | [v1.1.0](python-sim-v1.1.0.md) sensitivity runs, realism diagnostics | [v1.0.0](web-viewer-v1.0.0.md) true size, continuous fire | [unreal-wildfiresim v1.0.0](retired/unreal-wildfiresim-v1.0.0.md) | project: 2026-11-25 · others: 2026-10-18 |
| 2026-10-17 | [v1.3.0](project-v1.3.0.md) Unreal port, CI | | [v1.0.1](web-viewer-v1.0.1.md) build tools | [unreal-wildfiresim v1.1.0](retired/unreal-wildfiresim-v1.1.0.md) · [unreal-wildfire v1.0.0](retired/unreal-wildfire-v1.0.0.md) | project: 2026-11-25 · others: 2026-10-18 |
| 2026-10-18 | [v1.4.0](project-v1.4.0.md) SIM-V2 begins, release notes | [v2.0.0-alpha.1](python-sim-v2.0.0-alpha.1.md) 16 directions, wind walk | | [unreal-wildfiresim v1.1.1](retired/unreal-wildfiresim-v1.1.1.md) | project: 2026-11-25 |
| 2026-10-22 | [**v2.0.0**](project-v2.0.0.md) contract v2, website | [v2.0.0-alpha.2](python-sim-v2.0.0-alpha.2.md) contract v2, escape, smoulder rule | | | project: 2026-11-25 · alpha.2: 2026-10-25 |
| 2026-10-27 | [v2.1.0](project-v2.1.0.md) speed, 384² tiles, viewer roads | | [v1.1.0](web-viewer-v1.1.0.md) roads, detailed world, realistic water, on the website | | project: 2026-11-25 |
| 2026-10-30 | | [v2.0.0-alpha.3](python-sim-v2.0.0-alpha.3.md) real geography, four unit types, 13 slots | | | 2026-11-08 |
| 2026-10-31 | [v2.2.0](project-v2.2.0.md) geography, containers, community files | | | | project: 2026-11-25 |
| 2026-11-03 | [v2.3.0](project-v2.3.0.md) engines on roads, episode format v2 | | [**v2.0.0**](web-viewer-v2.0.0.md) episode format v2, real-terrain demos, console | | project: 2026-11-25 · viewer: 2026-11-08 |
| 2026-11-08 | [v2.4.0](project-v2.4.0.md) Batch 1, doctrine, ops-console site | [v2.0.0-alpha.4](python-sim-v2.0.0-alpha.4.md) roads and crews on foot, water and hose fixes · [v2.0.0-alpha.5](python-sim-v2.0.0-alpha.5.md) engagement doctrine | [v2.1.0](web-viewer-v2.1.0.md) new interface, hand crews | | project: 2026-11-25 |
| 2026-11-12 | [v2.5.0](project-v2.5.0.md) gate, baseline 4, Unreal removed, architecture lock | [v2.0.0-alpha.6](python-sim-v2.0.0-alpha.6.md) Batch 1 gate fixes, line_ahead, named components | | | 2026-11-25 |
| 2026-11-17 | [v2.6.0](project-v2.6.0.md) Batch 2, viewer V1–V6b, Fireline look | [v2.0.0-alpha.7](python-sim-v2.0.0-alpha.7.md) water fixes, true north | [v2.2.0](web-viewer-v2.2.0.md) truth view, live mode, fire look · [v2.3.0](web-viewer-v2.3.0.md) Fireline look, one font | | 2026-11-25 |
| 2026-11-21 | [v2.7.0](project-v2.7.0.md) COMMANDER | [v2.0.0-alpha.8](python-sim-v2.0.0-alpha.8.md) training component | | | 2026-11-25 |
| 2026-11-24 | [**v3.0.0**](project-v3.0.0.md) contract v3, sim-v3 | [**v3.0.0**](python-sim-v3.0.0.md) **sim-v3 frozen** | [v2.4.0](web-viewer-v2.4.0.md) contract v3 episodes, slow playback | `sim-v3` · `test-set-v2` | viewer + project: 2026-11-25 |
| 2026-11-25 | [v3.0.1](project-v3.0.1.md) Phase 5 docs on `main` | | | | |

## Making a release (short form; full steps in `/release-notes`)
1. Collect the entries of [`UNRELEASED.md`](UNRELEASED.md) for the version.
2. Write `docs/releases/<tag>.md` from the template in the skill. The first line is `# <title>`; then come the tag and
   commit, what changed and why (with decision ids), numbers before → after, known limits, and a compare link.
3. Tag the merge commit on `main`: `git tag -a <tag> -m "<title>" <commit>`. Ask the team before pushing.
4. Add a row to the tables above. Update `LATEST` if the version should be GitHub's "Latest", and move the released
   entries out of `UNRELEASED.md`.
5. The workflow publishes the Release when the notes reach `main` (or a `chore/release*` branch).
- **Container images follow the component tags (D113):**
  - pushing `python-sim-vX.Y.Z` publishes `ghcr.io/ajsaliba/wildfire-sim:X.Y.Z`;
  - pushing `web-viewer-vX.Y.Z` publishes `wildfire-viewer:X.Y.Z` and `wildfire-site:X.Y.Z`;
  - `project-v*` tags publish no image.

  See `docs/how-containers-work.md`.
