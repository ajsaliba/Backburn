---
name: sanity-check
description: Run the simulator sanity tests from PROJECT.md §15 (symmetric spread, downwind elongation, upslope faster, firebreaks, WET timing, NONFUEL, Rothermel reference ranges, day/night moisture, helicopter refill cycle, determinism, speed) and update the §15 checklist. Use before freezing the simulator, after any physics/unit change, or when the user asks "are the sanity tests passing".
---

# Sanity check

1. Delegate to the `test-runner` subagent:
   `uv run pytest tests/test_fire_sanity.py tests/test_units.py tests/test_env.py tests/test_rothermel.py -q`
   It returns only failing test names + the assertion line.
   Unreal/C++ simulator: `uv run pytest tests/test_ue_core.py -q` (C++ self-tests + whole-episode parity with Python).
2. Speed: `uv run python scripts/benchmark.py` (physics steps/s on 128×128; target ≥ 1,000 for
   fire-only, report the full env step rate too).
   Direction / realism: `uv run pytest tests/test_realism.py -q` (sampler rot/flip convention, wind-from-W → east and
   slope → upslope through the real env + recorder). The full audit is `/realism-audit`.
3. Map each §15 bullet to its test (the test docstrings quote the bullet). Tick the boxes in PROJECT.md
   §15 only for passing tests; leave a note for failing ones.
4. If a test fails, do NOT loosen the test to make it pass — find out whether the physics or the test is
   wrong and explain which (use `/fire-physics`).
