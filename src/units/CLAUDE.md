# src/units — notes for Claude (loads only when working here)

- Units are scripts; never add learning here unless the humans ask (CLAUDE.md rule 6).
- Every tick has a 1-minute budget; any new phase must consume budget (travel, fill, work) — that is
  what makes cycle times physically right. Keep `tests/test_units.py::test_helicopter_refill_cycle_time` green.
- Read the world only through `WorldContext`; change it only via `ctx.fire.apply_water()` /
  `make_firebreak()` and by appending events (types from `contract.EVENT_TYPES`).
- Never import from `src.env` (the env imports units, not the other way round).
- Episode `path` (Phase 4g, D122): every position change must end with `self.mark()` (`move_towards` does it); a
  move undone by the safety zone uses `self.back_to(old, n_points)`; the crew's walk uses `_crew_mark()`. Reason
  codes come from `report(t_min)`, read from state only (never decide anything there).
- New parameter → `configs/units.yaml` (+ 🔴/🟡 in `docs/knowledge/assumptions.md`).
- Human explanation: `docs/how-units-work.md`. Tests: `uv run pytest tests/test_units.py -q`.
- **C++ mirror (Unreal):** `WfUnits.cpp`, `WfRouting.cpp` in `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` is **frozen at sim-v1** (team decision 2026-10-18, PROJECT.md §16 D59). Python is the only simulator: do **not** port changes there; `tests/test_ue_core.py` is skipped.
  History of the sim-v1 port: `docs/how-unreal-works.md`.
