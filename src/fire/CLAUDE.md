# src/fire — notes for Claude (loads only when working here)

- Physics only: never import from `src.units`, `src.env` or `src.mapprep`.
- `rothermel.py` stays in imperial units exactly as published; convert at the boundary only.
- Any new number → `configs/fire.yaml` + row in `docs/knowledge/assumptions.md`.
- Grid convention: row 0 = north, col 0 = west, bearings clockwise from north, wind = "from" direction.
- After edits: `uv run pytest tests/test_rothermel.py tests/test_fire_sanity.py -q` and
  `uv run python scripts/benchmark.py` (fire-only must stay ≥ 1,000 steps/s).
- Don't weaken a §15 sanity test to make it pass; explain whether physics or test is wrong.
- Full explanation for humans: `docs/how-fire-works.md`.
- **C++ mirror (Unreal):** `WfFirePhysics.cpp`, `WfFireGrid.cpp` in `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` is **frozen at sim-v1** (team decision 2026-10-18, PROJECT.md §16 D59). Python is the only simulator: do **not** port changes there; `tests/test_ue_core.py` is skipped.
  branch; then `uv run python scripts/build_ue_core.py --test` + `uv run pytest tests/test_ue_core.py -q`
  (whole episodes must still match cell by cell). See `docs/how-unreal-works.md`.
