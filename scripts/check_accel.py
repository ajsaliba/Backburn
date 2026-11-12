"""Proof that the optional Numba kernels (src/accel.py, D86) change nothing: identical episodes, minute by minute.

Plays the same validation fires (never the test set) twice with nearest-flames, once with the NumPy/SciPy code
(WILDFIRE_NUMBA=0) and once with the compiled kernels, and compares after EVERY physics minute:
  fire     state, edge progress, burn age, lead, wet time, water applied (every cell, exact bytes)
  units    every attribute of every unit (position, status, mode, water, fuel, route waypoints, ...)
  agent    the action sent each decision, the reward, terminated/truncated and the observation grid + vector
It also replays every crew route request with the PREVIOUS routing code (SciPy's own predecessor, before D87) and
counts how many routes the canonical tie rule changed.

Run: uv run python scripts/check_accel.py [--episodes 12 45 6 49 22] [--window 192]
     → experiments/<stamp>_check_accel_W<W>/results.json + a printed summary. Exit code 1 if anything differs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import accel  # noqa: E402
from src.baselines.simple import nearest_flames  # noqa: E402
from src.config import load_config  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.units.pathing import GroundRouter  # noqa: E402

FIRE_ARRAYS = ("state", "edge_progress", "burn_age", "lead", "wet_left", "water_applied")


def digest(*arrays) -> str:
    """Short hash of the exact bytes of some arrays (equal hash = equal arrays)."""
    h = hashlib.sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()[:16]


def unit_snapshot(unit) -> str:
    """Every attribute of a unit, as text (floats printed exactly with repr)."""
    items = sorted((k, repr(v)) for k, v in vars(unit).items() if not callable(v))
    return hashlib.sha256(repr(items).encode()).hexdigest()[:16]


def old_route(router: GroundRouter, start, goal, blocked) -> list[int]:
    """The route as the code before D87 picked it: SciPy Dijkstra's own predecessor array."""
    sr, sc = router.cell_of(*start)
    gr, gc = router.cell_of(*goal)
    s, g = sr * router.cols + sc, gr * router.cols + gc
    if s == g:
        return []
    weights = router.e_cost[router._csr_edge]
    if blocked is not None and blocked.any():
        b = blocked.ravel()
        weights[(b[router.e_dst] | b[router.e_side_a] | b[router.e_side_b])[router._csr_edge]] = np.inf
    n = router.rows * router.cols
    graph = csr_matrix((weights, router._csr_indices, router._csr_indptr), shape=(n, n))
    dist, parent = dijkstra(graph, indices=s, return_predecessors=True)
    end = g
    if not np.isfinite(dist[g]):
        reach = np.flatnonzero(np.isfinite(dist))
        end = int(reach[np.argmin((reach // router.cols - gr) ** 2 + (reach % router.cols - gc) ** 2)])
    cells = []
    while end != s:
        cells.append(end)
        end = int(parent[end])
    return cells[::-1]


def play(env: WildfireEnv, spec: dict, numba_on: bool, routes: list | None) -> dict:
    """One episode; returns per-minute and per-decision digests. `routes` collects route requests (fallback run)."""
    os.environ["WILDFIRE_NUMBA"] = "1" if numba_on else "0"
    minutes: list[str] = []
    physics = env._physics_minute

    def recorded_minute() -> bool:
        done = physics()
        fire = env.fire
        minutes.append(digest(*(getattr(fire, a) for a in FIRE_ARRAYS)) + "|" +
                       "|".join(unit_snapshot(u) for u in env.units))  # fmt: skip
        return done

    env._physics_minute = recorded_minute
    route = GroundRouter.route
    if routes is not None:

        def recorded_route(router, start, goal, blocked=None):
            routes.append((router, start, goal, None if blocked is None else blocked.copy()))
            return route(router, start, goal, blocked)

        GroundRouter.route = recorded_route
    try:
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        rng = np.random.default_rng(spec["sim_seed"])
        decisions = []
        while True:
            action = nearest_flames(obs, env.action_masks(), env.fleet, rng)
            obs, reward, terminated, truncated, info = env.step(action)
            decisions.append(f"{action.tolist()}|{reward!r}|{terminated}|{truncated}|"
                             f"{digest(obs['grid'], obs['vec'])}|{info['escaped']}")  # fmt: skip
            if terminated or truncated:
                break
    finally:
        env._physics_minute = physics
        GroundRouter.route = route
    return {"minutes": minutes, "decisions": decisions, "value_lost": env.value_lost, "escaped": env.escaped}


def first_difference(a: list[str], b: list[str]) -> int | None:
    """Index of the first differing entry (or the shorter length if one list is longer), None if identical."""
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--episodes",
        type=int,
        nargs="+",
        default=[12, 45, 6, 49, 22],
        help="val set indices (default: 5 long 6 h fires with the most unit work)",
    )
    parser.add_argument("--window", type=int, default=None, help="physics window cells (default: configs)")
    args = parser.parse_args()
    if not accel.HAVE_NUMBA:
        sys.exit("Numba is not installed: uv sync --extra rl --extra gis --extra speed")
    from src.experiments import new_run_dir

    window = args.window or int(load_config()["scenario"]["window"]["cells"])
    overrides = {"scenario": {"window": {"cells": window}}}
    cfg, specs = load_config(overrides), load_set("val")
    run_dir = new_run_dir(f"check_accel_W{window}", cfg, seed=0)
    envs: dict[str, WildfireEnv] = {}
    results, all_same, start = [], True, time.perf_counter()
    for i in args.episodes:
        spec = specs[i]
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        env = envs.setdefault(split, WildfireEnv(map_source="auto", split=split, config_overrides=overrides))
        routes: list = []
        ref = play(env, spec, numba_on=False, routes=routes)
        fast = play(env, spec, numba_on=True, routes=None)
        os.environ["WILDFIRE_NUMBA"] = "0"
        changed = 0
        for router, s, g, blocked in routes:
            new, _ = router.route(s, g, blocked)
            old = [router.center(c // router.cols, c % router.cols) for c in old_route(router, s, g, blocked)]
            changed += [tuple(map(float, p)) for p in new[:-1]] != [tuple(map(float, p)) for p in old[:-1]]
        m, d = (
            first_difference(ref["minutes"], fast["minutes"]),
            first_difference(ref["decisions"], fast["decisions"]),
        )
        same = m is None and d is None
        all_same &= same
        results.append({
            "val_index": i, "id": spec.get("id", ""), "tile": spec["tile"], "minutes": len(ref["minutes"]),
            "decisions": len(ref["decisions"]), "escaped": ref["escaped"], "value_lost": ref["value_lost"],
            "identical": same, "first_minute_diff": m, "first_decision_diff": d,
            "route_requests": len(routes), "routes_changed_by_tie_rule_vs_before": int(changed),
        })  # fmt: skip
        r = results[-1]
        print(f"val {i:2d} {r['tile']:<16} {r['minutes']:3d} min {r['decisions']:2d} dec escaped={r['escaped']!s:<5} "
              f"identical={same} routes={len(routes)} changed_vs_before={changed}")  # fmt: skip
    os.environ.pop("WILDFIRE_NUMBA", None)
    out = {"window": window, "all_identical": all_same, "episodes": results,
           "minutes": round((time.perf_counter() - start) / 60, 1)}  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"ALL IDENTICAL: {all_same} → {run_dir.relative_to(ROOT)}")
    sys.exit(0 if all_same else 1)


if __name__ == "__main__":
    main()
