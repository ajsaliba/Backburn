"""ROS statistics over training scenarios (FIX_BRIEF Phase 6): are the caps and the sub-step limit realistic?

For each of N training scenarios (do-nothing policy, full 6 h): the fastest spread direction of every burnable cell
at reset (wind shifts later are not included), the share of cells at the head-ROS cap, and how many sub-steps each
physics minute needed. Run: uv run python scripts/ros_stats.py [--scenarios 300] [--workers 10]
"""

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.parallel import single_threaded_workers  # noqa: E402


def one(seed: int) -> tuple:
    """One do-nothing episode: (max head ROS, p90, share at cap, sub-steps per minute, max_substeps, crown share, wind)."""
    from src.baselines.simple import do_nothing
    from src.contract import CellState
    from src.env.wildfire_env import WildfireEnv

    env = WildfireEnv(map_source="auto")
    obs, _ = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    cap = env.cfg["fire"]["caps"]["max_ros_m_min"]
    max_sub = env.cfg["fire"]["spread"]["max_substeps"]
    head = env.fire.ros.max(axis=0)[
        env.fire.state != CellState.NONFUEL
    ]  # fastest direction per burnable cell, at reset
    subs = []
    orig = env.fire.n_substeps
    env.fire.n_substeps = lambda dt=1.0: subs.append(orig(dt)) or subs[-1]
    while True:
        obs, r, te, tr, info = env.step(do_nothing(obs, env.action_masks(), env.fleet, rng))
        if te or tr:
            break
    return (
        float(head.max()),
        np.percentile(head, 90),
        float((head >= cap - 1e-3).mean()),
        np.array(subs),
        max_sub,
        float(env.fire.crown.mean()),
        env.scenario.wind_speed_mps,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenarios", type=int, default=300)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    with Pool(args.workers) as pool:
        res = pool.map(one, range(args.scenarios))
    mx = np.array([r[0] for r in res])
    p90 = np.array([r[1] for r in res])
    capfrac = np.array([r[2] for r in res])
    subs = np.concatenate([r[3] for r in res])
    max_sub = res[0][4]
    print(
        f"scenarios {args.scenarios} · max head ROS: max {mx.max():.1f}  median-of-scenario-max {np.median(mx):.1f}  p90-of-scenario-max {np.percentile(mx, 90):.1f} m/min"
    )
    print(
        f"cell head ROS p90 (median over scenarios) {np.median(p90):.1f} m/min · worst scenario p90 {p90.max():.1f}"
    )
    print(
        f"cells at the head-ROS cap: mean {capfrac.mean():.3%} · scenarios with any capped cell {np.mean(capfrac > 0):.1%} · worst {capfrac.max():.2%}"
    )
    print(
        f"physics steps with fire: {subs.size} · sub-steps mean {subs.mean():.2f} · at max ({max_sub}) {np.mean(subs == max_sub):.2%}"
    )
    print(
        "sub-step histogram:",
        {int(k): int(v) for k, v in zip(*np.unique(subs, return_counts=True), strict=True)},
    )
    print(f"scenarios with crown cells {np.mean([r[5] > 0 for r in res]):.1%}")


if __name__ == "__main__":  # needed on Windows: worker processes re-import this file
    main()
