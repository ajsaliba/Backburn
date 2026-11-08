"""Optional compiled loops (Numba) for the two hottest pieces of the env step (team 2026-10-22/24, D86).

At W 192 one decision spent ~1/5 of its time in crew routing (a full-map SciPy Dijkstra per new route) and ~1/7 in
the fire's front update (NumPy over index lists). Both are loops over a few thousand cells, which NumPy can only do
with many temporary arrays. Numba compiles the same loops to machine code.

Rules:
- Numba is an OPTIONAL extra (`uv sync --extra speed`). Without it, or with the environment variable
  WILDFIRE_NUMBA=0, the original NumPy/SciPy code runs. Both paths give IDENTICAL results, bit for bit
  (tests/test_accel.py and scripts/check_accel.py compare whole recorded episodes cell by cell).
- Each kernel copies the NumPy code's float types step by step (float32 where NumPy keeps float32, float64 where
  NumPy promotes), so the rounding is the same. Read them next to FireGrid._front_numpy and GroundRouter.route.
- `cache=True` stores the compiled code in __pycache__, so worker processes do not recompile (~2 s the first time).
"""

from __future__ import annotations

import os

import numpy as np

try:
    from numba import njit

    HAVE_NUMBA = True
except ImportError:  # the speed extra is not installed: the NumPy/SciPy code runs
    HAVE_NUMBA = False


def enabled() -> bool:
    """True when the compiled kernels are used (Numba installed and WILDFIRE_NUMBA is not "0")."""
    return HAVE_NUMBA and os.environ.get("WILDFIRE_NUMBA", "1") != "0"


if HAVE_NUMBA:
    UNBURNED, BURNING, WET = (
        0,
        1,
        3,
    )  # CellState values (src/contract.py); constants so Numba can compile them

    @njit(cache=True)
    def front_update(state, edge, ros, lead, age, burn_minutes, dist_m, dr, dc, via, r0, r1, c0, c1, dt,
                     wait_min, use_wait, wet_fade):  # fmt: skip
        """The accumulator step of FireGrid._spread_substep for the box rows r0:r1, cols c0:c1 (same maths).

        For every UNBURNED target (or drying WET target with wet_fade > 0, D135) and every direction k whose source
        (target − offset_k) is BURNING inside the box: advance edge[k] by ROS_k · mult · (dt + source lead) / d_k, mult
        = 1 (UNBURNED) or wet_fade (WET); a knight move also needs fuel in its two in-between cells. Writes `edge` in
        place. Returns (overshoot [h, w] float32, −1 = not ignited; still_spreading [h, w]: sources that keep burning
        because one of their fronts is still on its way, under the smoulder rule).
        """
        h, w = r1 - r0, c1 - c0
        overshoot = np.full((h, w), -1.0)  # float64, like np.maximum.at in the NumPy code
        waiting_src = np.zeros((h, w), dtype=np.bool_)
        dt32 = np.float32(dt)  # NumPy: python float + float32 array → float32
        one32 = np.float32(1.0)
        for i in range(h):
            for j in range(w):
                tr, tc = r0 + i, c0 + j
                target = state[tr, tc]
                if target == UNBURNED:
                    mult = 1.0
                elif target == WET and wet_fade[tr, tc] > 0.0:
                    mult = np.float64(wet_fade[tr, tc])
                else:
                    continue
                for k in range(dr.shape[0]):
                    si, sj = i - dr[k], j - dc[k]
                    if si < 0 or si >= h or sj < 0 or sj >= w or state[r0 + si, c0 + sj] != BURNING:
                        continue
                    rate = np.float64(ros[k, tr, tc]) / dist_m[k] * mult
                    if not rate > 0.0:
                        continue  # not pushed: progress unchanged, keeps nothing burning
                    if k >= 8:  # knight move: both in-between cells must still carry fuel (S2)
                        blocked = False
                        for v in range(2):
                            vi, vj = si + via[k, v, 0], sj + via[k, v, 1]
                            if vi < 0 or vi >= h or vj < 0 or vj >= w:
                                blocked = True
                            else:
                                s = state[r0 + vi, c0 + vj]
                                if s != UNBURNED and s != BURNING:
                                    blocked = True
                        if blocked:
                            continue
                    head = dt32 + lead[r0 + si, c0 + sj]  # float32
                    progress = np.float32(np.float64(edge[k, tr, tc]) + rate * np.float64(head))
                    edge[k, tr, tc] = progress
                    if progress >= 1.0:
                        late = np.float64(progress - one32) / max(rate, 1e-9)
                        if late > overshoot[i, j]:
                            overshoot[i, j] = late
                        continue
                    if use_wait:  # target-fuel smoulder rule (Phase 1b)
                        remaining = np.float64(one32 - progress) / max(rate, 1e-9)
                        src_age = np.float64(age[r0 + si, c0 + sj])
                        if src_age + remaining - np.float64(burn_minutes[r0 + si, c0 + sj]) > wait_min:
                            continue
                    waiting_src[si, sj] = True
        return overshoot.astype(np.float32), waiting_src

    @njit(cache=True)
    def _heap_push(keys, nodes, size, key, node):
        """Binary min-heap on (keys, nodes); returns the new size."""
        i = size
        keys[i], nodes[i] = key, node
        while i > 0:
            parent = (i - 1) // 2
            if keys[parent] <= keys[i]:
                break
            keys[parent], keys[i] = keys[i], keys[parent]
            nodes[parent], nodes[i] = nodes[i], nodes[parent]
            i = parent
        return size + 1

    @njit(cache=True)
    def _heap_pop(keys, nodes, size):
        """Remove the smallest entry; returns (key, node, new size)."""
        key, node = keys[0], nodes[0]
        size -= 1
        keys[0], nodes[0] = keys[size], nodes[size]
        i = 0
        while True:
            left, small = 2 * i + 1, i
            if left < size and keys[left] < keys[small]:
                small = left
            if left + 1 < size and keys[left + 1] < keys[small]:
                small = left + 1
            if small == i:
                break
            keys[small], keys[i] = keys[i], keys[small]
            nodes[small], nodes[i] = nodes[i], nodes[small]
            i = small
        return key, node, size

    @njit(cache=True)
    def route_distances(indptr, indices, cost, side_a, side_b, blocked, source, goal):
        """Dijkstra from `source` over the CSR truck graph; stops once `goal` is settled.

        An edge is cut (as if its weight were ∞) when its target or one of its two side cells is blocked, exactly the
        rule of GroundRouter.route. Returns dist: exact for every settled cell (all cells closer than the goal; all
        reachable cells if the goal is unreachable), ≥ the true distance elsewhere. The path is read from it by
        `route_path` (GroundRouter: canonical predecessor rule), so the order of equal heap keys does not matter.
        """
        n = indptr.shape[0] - 1
        dist = np.full(n, np.inf)
        done = np.zeros(n, dtype=np.bool_)
        keys = np.empty(indices.shape[0] + 1)
        nodes = np.empty(indices.shape[0] + 1, dtype=np.int64)
        dist[source] = 0.0
        size = _heap_push(keys, nodes, 0, 0.0, source)
        while size > 0:
            d, u, size = _heap_pop(keys, nodes, size)
            if done[u]:
                continue
            done[u] = True
            if u == goal:
                break
            for e in range(indptr[u], indptr[u + 1]):
                v = indices[e]
                if done[v] or blocked[v] or blocked[side_a[e]] or blocked[side_b[e]]:
                    continue
                nd = d + cost[e]
                if nd < dist[v]:
                    dist[v] = nd
                    size = _heap_push(keys, nodes, size, nd, v)
        return dist

    @njit(cache=True)
    def route_path(rin_ptr, rin_src, rin_cost, rin_a, rin_b, blocked, dist, source, end):
        """Cells from `end` back to `source` (exclusive) by the canonical predecessor rule (see GroundRouter)."""
        out = np.empty(rin_ptr.shape[0] - 1, dtype=np.int64)
        n = 0
        v = end
        while v != source:
            out[n] = v
            n += 1
            best = -1
            if not blocked[v]:
                for e in range(rin_ptr[v], rin_ptr[v + 1]):
                    u = rin_src[e]
                    if blocked[rin_a[e]] or blocked[rin_b[e]]:
                        continue
                    if dist[u] + rin_cost[e] == dist[v] and (best < 0 or u < best):
                        best = u
            v = best
        return out[:n][::-1]
