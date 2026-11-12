"""Exact memo for route searches (WAYFINDER cache, D158): the same question never runs Dijkstra twice.

Why (measured 2026-11-11, W 192, nearest-flames, 200 decisions, i7-13650HX): the unit scripts asked the route planners
1,172 times; 690 of those questions (59 %) were exact repeats of an earlier one: same router, same start cell, same goal
cell, same closed cells. Typical case: a crew asks every minute for a way to a cell inside the fire it cannot reach.
71 % of the questions had an unreachable goal, which makes Dijkstra search the whole window (~25× a reachable goal).
Route searches were ~25 % of the whole env step.

A route is a pure function of (start cell, goal cell, closed-cell mask) on a fixed graph, so the memo returns exactly
what a fresh search would return (tests/test_route_memo.py, and whole episodes with the memo on/off are identical).

How:
- The closed mask is the key's expensive part. Its raw bytes are the key (dict lookup compares the bytes exactly, so
  two different masks can never share an entry). Only the last `MAX_MASKS` masks are kept: the fire moves every
  minute, so older masks never come back and the memo stays small (a few MB per router).
- Per mask: answers per (start, goal), plus "complete" distance maps per start. A search that had to explore every
  reachable cell (goal unreachable, or SciPy, which always explores everything) leaves exact distances everywhere, so
  any other goal from the same start reads its route from that map instead of searching again.
- Switch off with the environment variable WILDFIRE_ROUTE_CACHE=0 (like WILDFIRE_NUMBA=0) to check the identity.
"""

from __future__ import annotations

import os
from collections import OrderedDict

import numpy as np

MAX_MASKS = 6  # closed masks kept per router: truck burning mask + the walk kinds of the current minute (🟢 not physics)


def enabled() -> bool:
    """True unless WILDFIRE_ROUTE_CACHE is "0"."""
    return os.environ.get("WILDFIRE_ROUTE_CACHE", "1") != "0"


class RouteMemo:
    """Answers and complete distance maps of one router, for the last few closed masks."""

    def __init__(self, max_masks: int = MAX_MASKS):
        self.max_masks = max_masks
        self._masks: OrderedDict[bytes, dict] = OrderedDict()
        self.hits = self.misses = 0  # for benchmarks and tests

    def _slot(self, mask_key: bytes) -> dict:
        """The entry of one closed mask (created if new; the oldest mask is dropped when full)."""
        slot = self._masks.get(mask_key)
        if slot is None:
            slot = {"answers": {}, "complete": {}}
            self._masks[mask_key] = slot
            if len(self._masks) > self.max_masks:
                self._masks.popitem(last=False)
        else:
            self._masks.move_to_end(mask_key)
        return slot

    def answer(self, mask_key: bytes, start: int, goal: int):
        """A stored answer for (start, goal) under this mask, or None."""
        found = self._slot(mask_key)["answers"].get((start, goal))
        if found is None:
            self.misses += 1
        else:
            self.hits += 1
        return found

    def store_answer(self, mask_key: bytes, start: int, goal: int, value) -> None:
        self._slot(mask_key)["answers"][(start, goal)] = value

    def complete_distances(self, mask_key: bytes, start: int) -> np.ndarray | None:
        """Exact distances from `start` to every cell under this mask, if a full search already made them."""
        return self._slot(mask_key)["complete"].get(start)

    def store_complete(self, mask_key: bytes, start: int, dist: np.ndarray) -> None:
        self._slot(mask_key)["complete"][start] = dist


def mask_key(blocked: np.ndarray | None) -> bytes:
    """Exact key of a closed-cell mask (b"" = nothing closed)."""
    if blocked is None:
        return b""
    flat = np.ascontiguousarray(blocked, dtype=bool)
    return flat.tobytes() if flat.any() else b""
