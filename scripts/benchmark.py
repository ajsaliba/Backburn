"""Speed benchmark (PROJECT.md §15 budgets: fire ≥ 1,000 steps/s · env ≥ 50 decisions/s · ≥ 300 aggregate).

Measures:
  fire-only — FireGrid.step on a 128x128 window with a large, wind-driven fire (worst-case bounding box)
  full env  — WildfireEnv.step (5 physics minutes + units + threat map + observation) with nearest-flames,
              over the FROZEN validation scenarios, so the number does not depend on what a seed happens to
              sample (resets included, like in training)
  parallel  — the same with N worker processes (default 10), reported two ways (team decision 2026-10-22):
              slowest-worker = all decisions / the slowest worker's time (idle workers count, as in a fixed batch
              of scenarios); busy-worker = Σ (each worker's decisions / its own time), every worker busy all the
              time as in training. Process start-up and map loading are excluded. A plain process pool, so this
              is the env's ceiling; the training budget (incl. learning) is measured by the training component
              once it exists (D168), and that number decides.
Run: uv run python scripts/benchmark.py [--workers 10] [--scenarios 60] [--window 128|192] [--threat-pool 1|2]
     (WILDFIRE_NUMBA=0 runs without the optional Numba kernels, D86)
Always report the numbers with the date and the machine.
"""

from __future__ import annotations

import argparse
import sys
import time
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.env.fleet import add_fleet_argument  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402
from tests.fire_helpers import make_fire  # noqa: E402


def bench_fire(minutes: int = 300) -> float:
    """Physics steps per second with a growing fire (worst case: big bounding box)."""
    warm, _ = make_fire(size=32, fuel_key="FM4", moisture_class=2, wind_mps=6.0, seed=0)
    warm.ignite(np.arange(10, 20), np.full(10, 5))
    warm.step(
        1.0
    )  # loads the optional compiled kernels (D86, ~0.4 s once per process) before the clock starts
    grid, _ = make_fire(size=128, fuel_key="FM4", moisture_class=2, wind_mps=6.0, seed=0)
    grid.ignite(np.arange(40, 88), np.full(48, 10))
    start = time.perf_counter()
    for _ in range(minutes):
        grid.step(1.0)
    return minutes / (time.perf_counter() - start)


def run_scenarios(
    indices: list[int], window: int | None = None, threat_pool: int | None = None, fleet: str | None = None
) -> tuple[int, float]:
    """Play nearest-flames on the given validation scenarios (on a `window`-cell window, default: configs);
    return (decisions, seconds of play)."""
    from src.baselines.simple import nearest_flames
    from src.config import load_config
    from src.env.fleet import fleet_override
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    overrides: dict = {"scenario": {}}
    if window:
        overrides["scenario"]["window"] = {"cells": window}
    if threat_pool:
        overrides["scenario"]["threat"] = {"pool": threat_pool}
    overrides.update(fleet_override(fleet))  # --fleet: every scenario gets this fleet
    specs, cfg = load_set("val"), load_config(overrides)
    # The val set is 40 held-out Bentael scenarios + 20 on training tiles; the env replays a spec only in its
    # tile's split, so build one env per split (set-up and map loading are not timed).
    splits = {i: tile_split(TileMap.load(MAPS_DIR / specs[i]["tile"]), cfg) for i in indices}
    envs = {
        split: WildfireEnv(map_source="auto", split=split, config_overrides=overrides)
        for split in set(splits.values())
    }
    decisions, start = 0, time.perf_counter()
    for i in indices:
        spec, env = specs[i], envs[splits[i]]
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        rng = np.random.default_rng(spec["sim_seed"])
        while True:
            obs, _, terminated, truncated, _ = env.step(
                nearest_flames(obs, env.action_masks(), env.fleet, rng)
            )
            decisions += 1
            if terminated or truncated:
                break
    return decisions, time.perf_counter() - start


def bench_parallel(
    workers: int,
    scenarios: int,
    window: int | None = None,
    threat_pool: int | None = None,
    fleet: str | None = None,
) -> tuple[float, float]:
    """Aggregate decisions/s of `workers` processes sharing `scenarios` validation scenarios.

    Returns (slowest-worker rate, busy-worker rate); see the module docstring for why there are two.
    """
    chunks = [list(range(w, scenarios, workers)) for w in range(workers)]
    with Pool(workers) as pool:
        results = pool.map(
            partial(run_scenarios, window=window, threat_pool=threat_pool, fleet=fleet), chunks
        )
    slowest = sum(d for d, _ in results) / max(t for _, t in results)
    busy = sum(d / t for d, t in results)
    return slowest, busy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--scenarios", type=int, default=60, help="how many validation scenarios (max 60)")
    parser.add_argument(
        "--window", type=int, default=None, help="window cells (default: configs; 128 or 192)"
    )
    parser.add_argument(
        "--threat-pool", type=int, default=None, help="threat map grid: 1 = 30 m, 2 = 60 m (D88)"
    )
    add_fleet_argument(parser)
    args = parser.parse_args()
    fire_rate = bench_fire()
    print(f"fire-only : {fire_rate:8.0f} physics steps/s (target >= 1000)")
    decisions, seconds = run_scenarios(list(range(args.scenarios)), args.window, args.threat_pool, args.fleet)
    print(f"full env  : {decisions / seconds:8.1f} decisions/s over {decisions} decisions (target >= 50)")
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    if args.workers > 1:
        slowest, busy = bench_parallel(
            args.workers, args.scenarios, args.window, args.threat_pool, args.fleet
        )
        print(f"parallel  : {slowest:8.1f} decisions/s aggregate with {args.workers} workers, slowest-worker")
        print(
            f"parallel  : {busy:8.1f} decisions/s aggregate with {args.workers} workers, busy-worker (env ceiling;"
            " the training target incl. learning is measured by the training component, D168)"
        )


if __name__ == "__main__":  # needed on Windows: worker processes re-import this file
    main()
