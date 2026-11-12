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
- Route questions go through the exact memo (`route_memo.py`, D158): never mutate a router's graph after construction,
  and key any new kind of route answer by everything it depends on. Check identity with `WILDFIRE_ROUTE_CACHE=0`.
- A unit type is one `Unit` subclass + one line in `registry.py` (D163). What the env needs to know about a type is an
  attribute or method on the class (`config_key`, `home`, `ground_crew`, `fights_fire`, `stand_down_only`,
  `check_caught`, `fuel_left_min`, `disabled`), never an `isinstance` in a caller. `check_registry()` must stay empty.
- `roaddrive.py` belongs to VANGUARD (it moves a unit); WAYFINDER files (`pathing`, `roadgraph`, `route_memo`, `grid`)
  must not import the unit scripts (D165).
- Component docs: VANGUARD (`docs/system/components/vanguard/`), WAYFINDER (`docs/system/components/wayfinder/`).
- Human explanation: `docs/how-units-work.md`. Tests: `uv run pytest tests/test_units.py -q`.
