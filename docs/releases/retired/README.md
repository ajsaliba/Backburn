# Retired tracks

Release notes of tracks that are closed. They are kept as history (D227), and no new version is ever added to a
retired track.

## Unreal Engine (closed 2026-11-11, D157)
The C++ port of sim-v1 and the Unreal Engine 5.8 viewers. The team froze them at sim-v1 as visualization only (D59) and
removed them from the repository in #52 (D157), when the web viewer became the only demo viewer. #52 deleted these four
notes files. D227 restored them here, byte for byte, from commit `d1892b1^`. Their tags and GitHub Releases were never
removed.

| Tag | Date | Notes |
|---|---|---|
| `unreal-wildfiresim-v1.0.0` | 2026-10-16 | [C++ port of sim-v1 + Unreal Engine 5.8 project](unreal-wildfiresim-v1.0.0.md) |
| `unreal-wildfiresim-v1.1.0` | 2026-10-17 | [first Unreal build, realistic view, objects as data, finer terrain](unreal-wildfiresim-v1.1.0.md) |
| `unreal-wildfire-v1.0.0` | 2026-10-17 | [standalone Unreal Wildfire: a fresh C++ build of the spec](unreal-wildfire-v1.0.0.md) |
| `unreal-wildfiresim-v1.1.1` | 2026-10-18 | [frozen at sim-v1, visualization only (D59)](unreal-wildfiresim-v1.1.1.md) |

The title lines still say "current version", as they did when they were written; none of them is current. The code
of these versions is reachable from their tags (`git checkout unreal-wildfiresim-v1.1.1`).
