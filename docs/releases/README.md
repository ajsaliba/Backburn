# Versions and release notes

Every simulator in this repo has its own version line. Each version has an annotated git tag on `main`, a notes file
in this folder (`<tag>.md`), and a GitHub Release made from that file
by [`.github/workflows/release-notes.yml`](../../.github/workflows/release-notes.yml).

## Current versions (2026-11-08)
| Track | What | Current version | Status |
|---|---|---|---|
| **Python simulator** | `src/`, `configs/`: fire physics, maps, units, Gymnasium env, baselines, evaluation | [`python-sim-v2.0.0-alpha.5`](python-sim-v2.0.0-alpha.5.md) ⭐ "Latest" on GitHub | The only simulator used for results (D59). sim-v2 not frozen yet (freeze ~Nov 15) |
| **Web viewer** | `web/`: 2.5D React Three Fiber replay viewer (also served by the website at `/simulator/`) | [`web-viewer-v2.1.0`](web-viewer-v2.1.0.md) | active |
| **Unreal port** | `unreal/WildfireSim/`, `unreal/core_build/`, `src/ue_bridge/`: sim-v1 C++ core + UE 5.8 view | [`unreal-wildfiresim-v1.1.1`](unreal-wildfiresim-v1.1.1.md) | frozen (D59 physics; D98 2026-10-29: the web viewer is the demo viewer) |
| **Standalone Unreal** | `unreal/Wildfire/`: fresh C++ build of the spec | [`unreal-wildfire-v1.0.0`](unreal-wildfire-v1.0.0.md) | final; its physics is retired (D59) |

## All versions
| Date | Python simulator | Web viewer | Unreal port | Standalone Unreal |
|---|---|---|---|---|
| 2026-10-13 | [v0.1.0](python-sim-v0.1.0.md) first complete simulator | [v0.1.0](web-viewer-v0.1.0.md) first replay viewer · [v0.2.0](web-viewer-v0.2.0.md) unit motion, logistics, new UI | | |
| 2026-10-14 | [v0.2.0](python-sim-v0.2.0.md) corrected physics, tile bank, frozen sets | | | |
| 2026-10-15 | [v1.0.0](python-sim-v1.0.0.md) **sim-v1 frozen** | [v0.3.0](web-viewer-v0.3.0.md) perf presets, camera + compass fixes | | |
| 2026-10-16 | [v1.1.0](python-sim-v1.1.0.md) sensitivity runs, realism diagnostics | [v1.0.0](web-viewer-v1.0.0.md) true size, continuous fire | [v1.0.0](unreal-wildfiresim-v1.0.0.md) C++ port + UE project | |
| 2026-10-17 | | [v1.0.1](web-viewer-v1.0.1.md) build tools | [v1.1.0](unreal-wildfiresim-v1.1.0.md) first build, objects as data | [v1.0.0](unreal-wildfire-v1.0.0.md) fresh build, 16 tests |
| 2026-10-18 | [v2.0.0-alpha.1](python-sim-v2.0.0-alpha.1.md) 16 directions, wind walk | | [v1.1.1](unreal-wildfiresim-v1.1.1.md) frozen (D59) | |
| 2026-10-22 | [v2.0.0-alpha.2](python-sim-v2.0.0-alpha.2.md) contract v2, escape, smoulder rule (tag pushed 2026-10-29) | | | |
| 2026-10-27 | | [v1.1.0](web-viewer-v1.1.0.md) roads, detailed world, realistic water, on the website | | |
| 2026-10-30 | [v2.0.0-alpha.3](python-sim-v2.0.0-alpha.3.md) real geography, four unit types, 13 slots (tag pushed 2026-11-08) | | | |
| 2026-11-03 | | [v2.0.0](web-viewer-v2.0.0.md) episode format v2, real-terrain demos, simulator console (tag pushed 2026-11-08) | | |
| 2026-11-08 | [v2.0.0-alpha.4](python-sim-v2.0.0-alpha.4.md) roads and crews on foot, several fires, episode format v2, water and hose fixes | | | |
| 2026-11-08 | [v2.0.0-alpha.5](python-sim-v2.0.0-alpha.5.md) engagement doctrine, flame length, hand crews on the roads | [v2.1.0](web-viewer-v2.1.0.md) new interface shared with the website, re-recorded demos, hand crews | | |

## Rules
- **Tag names:** `python-sim-vX.Y.Z`, `web-viewer-vX.Y.Z`, `unreal-wildfiresim-vX.Y.Z`, `unreal-wildfire-vX.Y.Z`
  ([semantic versioning](https://semver.org/)). The prefix names the track, so the four lines never mix.
- **Python simulator, major = `sim_version`.** `python-sim-v1.x` is sim-v1 (`config_hash 018aa74ef341`). A physics
  change before a freeze is a pre-release `vN.0.0-alpha.K`. The freeze with `/sim-release` makes `python-sim-vN.0.0` and
  the marker tag `sim-vN` on the same commit. Minor = new tools around the same physics; patch = fixes with no effect on
  results.
- **The marker tags stay:** `sim-v1` (= `python-sim-v1.0.0`) and `test-set-v1` (the frozen evaluation sets) are
  referenced by CI and the skills.
- **Making a release:**
  1. Add `docs/releases/<tag>.md` (first line `# <title>`, then what changed and why, numbers before → after, known
     limits, compare link).
  2. Tag the merge commit on `main` (`git tag -a <tag> -m "<title>" <commit>`) and push the tag (ask the team first).
  3. Update this table, and `LATEST` if the new version should be GitHub's "Latest".
  4. Merge the PR. The workflow creates or updates the Releases. It can also be run by hand from the Actions tab.
- **Container images follow the tags (D113):** pushing `python-sim-vX.Y.Z` publishes `ghcr.io/ajsaliba/wildfire-sim:X.Y.Z`,
  pushing `web-viewer-vX.Y.Z` publishes `wildfire-viewer:X.Y.Z` and `wildfire-site:X.Y.Z` (`containers.yml`, after the
  images pass the Kubernetes test). Every push to `main` moves `:latest`. Guide: `docs/how-containers-work.md`.
