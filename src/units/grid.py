"""Tiny grid helpers shared by the unit scripts and the route planners (no imports from src.units: no cycles)."""

from __future__ import annotations

from src.contract import CELL_SIZE_M


def cell_index(v: float, n: int) -> int:
    """Cell index of coordinate v (metres) along one axis, clipped to 0..n-1.

    Plain Python min/max instead of np.clip: the same integer, but np.clip on one number costs ~10 µs and this runs
    hundreds of times per decision (measured 2026-11-11: ~4 % of an env step, D158)."""
    return int(min(max(v // CELL_SIZE_M, 0), n - 1))
