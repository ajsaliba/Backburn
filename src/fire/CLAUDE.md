# src/fire — notes for Claude (loads only when working here)

- Physics only: never import from `src.units`, `src.env` or `src.mapprep`.
- `rothermel.py` stays in imperial units exactly as published; convert at the boundary only.
- Any new number → `configs/fire.yaml` + row in `docs/knowledge/assumptions.md`.
- Grid convention: row 0 = north, col 0 = west, bearings clockwise from north, wind = "from" direction.
- After edits: `uv run pytest tests/test_rothermel.py tests/test_fire_sanity.py -q` and
  `uv run python scripts/benchmark.py` (fire-only must stay ≥ 1,000 steps/s).
- Don't weaken a §15 sanity test to make it pass; explain whether physics or test is wrong.
- Full explanation for humans: `docs/how-fire-works.md`.
