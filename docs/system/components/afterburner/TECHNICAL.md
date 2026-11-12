# AFTERBURNER — technical reference

`src/accel.py` · `scripts/check_accel.py` · owner **A** · decisions D86, D87 · optional extra `uv sync --extra speed`
· switch `WILDFIRE_NUMBA=0` · checked against `perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** provide Numba kernels `front_update` (EMBER's accumulator sub-step), `route_distances` + `route_path`
(WAYFINDER's Dijkstra with the canonical predecessor rule), with a binary heap; copy the NumPy float types step by step
so results are bit-identical.
**Does not:** change any result; hold state; run when Numba is missing.

## Code map
| Symbol | Mirrors | Notes |
|---|---|---|
| `enabled()` | — | `HAVE_NUMBA and WILDFIRE_NUMBA != "0"` |
| `front_update(...)` | `FireGrid._front_numpy` | per target cell × 16 directions; returns overshoot + waiting sources |
| `_heap_push`, `_heap_pop` | — | array-backed binary min-heap |
| `route_distances(indptr, indices, cost, side_a, side_b, blocked, source, goal)` | `GroundRouter.route` (SciPy) | stops when the goal is settled; full search if unreachable |
| `route_path(...)` | `GroundRouter._path_back` | canonical rule: lowest-index exact predecessor (D87) |

## Interfaces
Plain NumPy arrays in and out (CSR graph arrays, `bool` blocked mask, `float64` distances). Callers check
`accel.enabled()` and fall back to NumPy/SciPy otherwise. `cache=True` keeps compiled code in `src/__pycache__`.

## Diagrams
```mermaid
flowchart LR
  C{"accel.enabled()?"} -->|yes| K["Numba kernel"]
  C -->|no| N["NumPy / SciPy path"]
  K --> SAME["identical arrays"]
  N --> SAME
  SAME --> CHK["tests/test_accel.py + scripts/check_accel.py<br/>(whole episodes, cell by cell)"]
```
Every kernel has a reference implementation; the checks compare them.

```mermaid
sequenceDiagram
  participant W as WAYFINDER.route
  participant M as route memo (D158)
  participant A as accel.route_distances
  W->>M: answer(mask, start, goal)?
  alt memo hit
    M-->>W: stored route
  else complete distance map stored for (mask, start)
    M-->>W: dist → route_path
  else miss
    W->>A: Dijkstra (stops at goal, or explores all if unreachable)
    A-->>W: dist
    W->>M: store answer (+ dist if complete)
  end
```
Since D158 most route questions never reach the kernel.

## Data and state
Stateless. Compiled code cached on disk per Python version.

## Performance
Measured 2026-11-11 (W 192, i7-13650HX): `route_distances` ≈ 9.6 ms per call when the goal is unreachable (full window
search, 36,864 cells, ~290 k edges) vs ≈ 0.4 ms when reachable; before D158 it was ~25 % of a decision. First-use
load of the cached kernels ≈ 0.9 s per process.

## Configuration
None (environment variable only).

## Tests
`uv run pytest tests/test_accel.py -q` (skipped without Numba) · `uv run python scripts/check_accel.py`.

## Change recipe
Change the NumPy reference first, then the kernel, keeping every float type; run both checks. A kernel that cannot be
bit-identical is a behaviour change (§16 row, `sim_version + 1`).

## Known limits and next steps
The road graph (`RoadGraph.route`, `open_pieces`) still uses SciPy; `open_pieces` (connected components every minute)
is now one of the top costs (see ARENA §Performance).
