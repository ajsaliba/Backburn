# Maps, window size and Numba: what changed (brief for the viewer side)

**Written:** 2026-10-25 · **For:** Antonios (web viewer) and his AI assistant · **Updated 2026-10-29:** the demo viewer is the web viewer (`web/`), Unreal is frozen (team, D98)
**Details:** `docs/audit/simv2/phase2.md`, `speed.md`, `tiles384.md`, `ACCEPTANCE.md`, `PROJECT.md` §16 (D72–D91)

## 1. What changed (all merged into `main`)
| Item | Before (sim-v1) | Now |
|---|---|---|
| Physics cell | 30 m | **30 m (unchanged)** |
| Simulated window | 128 × 128 cells (3.84 km) | **192 × 192 cells (5.76 km)**, set by `scenario.window.cells` in `configs/scenario.yaml` |
| What the agent sees | 14 × 128 × 128 | **96 × 96** (2 × 2 pooled; burning, wet, threat and unit positions max-pooled) |
| Command sectors | 8 × 8 of 16 cells (480 m) | **8 × 8 of 24 cells (720 m)** |
| Map tiles (stored terrain) | 256 × 256 | **384 × 384** for training (a few at 336², one at 256², D91), test and validation. The central 256² is identical to the old tiles, cell for cell (D90) |
| Episode end | fire out, or 6 h | fire out, **escape** (a burning border cell = fire escaped initial attack; `info["escaped"]`), or 6 h |
| Threat map | 30 m grid | computed on 60 m blocks (D88) |
| Contract | v1 | **Python v2.** The web viewer (`contract.ts`) and the C++ core (`WfContract.h`) **stay v1** (frozen, D59) |
| Speed | PPO ~74 dec/s at 192 | **~108 dec/s** (Numba + pooled threat map + bigger tiles) |

## 2. Numba: what it means for you
- Numba compiles two hot loops in Python (the fire front update and the truck route search). It is an **optional extra**:
  `uv sync --extra speed` (plus `--extra rl --extra gis` as usual). Off with `WILDFIRE_NUMBA=0`.
- **Results are identical** with and without it (proved minute by minute on 5 long fires; `scripts/check_accel.py`).
- **Nothing changes for the viewer.** Numba lives inside the Python simulator. The viewer still only reads what Python writes
  (episode files) or streams (live mode). No C++ change needed because of Numba.

## 3. Map tiles: you must rebuild them locally
- The tiles are **gitignored** (large data). Only the build code is in git. After pulling `main`, each machine
  (yours, the lab PCs) must **rebuild the tiles once** with the tile build script. The exact command and the
  hash check are in `docs/audit/simv2/tiles384.md` and `USER_GUIDE.md`. Source data download ≈ 233 MB.
- Verify the result with the tile hashes. Same code + same sources = the same tiles on every machine.
- Old 256² tiles are no longer what the simulator expects. A machine with old tiles will produce different episodes.

## 4. What this means for the web viewer
1. **Don't hard-code 128.** Read the window size (cells, cell size, origin) from the episode header. Today it is 192,
   but it is a config value.
2. **Terrain:** the area shown is now 5.76 km × 5.76 km, cut from a 384² tile. Load terrain for the window from the
   episode/tile data, not from the old 256² tiles.
3. **Sectors** are 720 m (8 × 8) if you draw them.
4. **Episodes can end early by escape.** Show it (e.g. a banner "Fire escaped at 92 min") instead of assuming 6 h.
5. **The frozen C++ core (`WildfireCore`) is sim-v1 at 128.** Its demo mode is no longer the same simulator. Use it
   only as a visual demo, never as the source of results.
6. **Episode format:** today's recorded episodes are v1-style. **Episode format v2 comes with Phase 4** (unit types,
   statuses, targets, paths, decision log). Build the replay against v2: spec in `docs/audit/simv2/phase4_design.md` §4 (moves to `PROJECT.md` §10.2 when built).
   Until then, prototype with current recordings but keep the reader flexible (window size, unit list length).
7. **Live mode later:** Python runs the env and the chosen commander and streams frames; the web viewer draws them and sends
   back user choices (map, ignition point, wind, fleet, commander). Same data as the episode file, frame by frame.

## 5. Quick checklist for you
- [ ] Pull `main`; `uv sync --extra rl --extra gis --extra speed`
- [ ] Rebuild the tiles, check the hashes
- [ ] `uv run pytest -q` → 0 failed; optionally `uv run python scripts/acceptance.py`
- [ ] In the web viewer: remove the hard-coded 128 (`MAP_CELLS`, `App.tsx` check, `SectorGrid`, `Terrain`); read the window size from the episode header
- [ ] Draw only Python's recorded unit paths (team 2026-10-29, D98): remove the viewer's own truck routing (`lib/tracks.ts` A*)
- [ ] Wait for episode format v2 (Phase 4) before finalising the replay reader
