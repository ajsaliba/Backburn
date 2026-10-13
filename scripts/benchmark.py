"""Speed benchmark (PROJECT.md §15: ">= 1,000 physics steps/s on 128x128, adjust after measuring").

Measures:
  fire-only  — FireGrid.step on a 128x128 window with a large, wind-driven fire
  full env   — WildfireEnv.step (5 physics minutes + units + threat map + observation), if available
Run: uv run python scripts/benchmark.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.fire_helpers import make_fire  # noqa: E402


def bench_fire(minutes: int = 300) -> float:
    """Physics steps per second with a growing fire (worst case: big bounding box)."""
    grid, _ = make_fire(size=128, fuel_key="FM4", moisture_class=2, wind_mps=6.0, seed=0)
    grid.ignite(np.arange(40, 88), np.full(48, 10))
    start = time.perf_counter()
    for _ in range(minutes):
        grid.step(1.0)
    return minutes / (time.perf_counter() - start)


def bench_env(decisions: int = 72) -> float | None:
    """Decision steps per second of the full Gymnasium env (None if the env isn't built yet)."""
    try:
        from src.baselines.simple import nearest_flames
        from src.env.wildfire_env import WildfireEnv
    except ImportError:
        return None
    env = WildfireEnv(map_source="auto")
    obs, _ = env.reset(seed=0)
    rng = np.random.default_rng(0)
    start, n = time.perf_counter(), 0
    for _ in range(decisions):
        obs, _, terminated, truncated, _ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, rng))
        n += 1
        if terminated or truncated:
            obs, _ = env.reset()
    return n / (time.perf_counter() - start)


def main() -> None:
    fire_rate = bench_fire()
    print(f"fire-only : {fire_rate:8.0f} physics steps/s (target >= 1000)")
    env_rate = bench_env()
    if env_rate is not None:
        print(
            f"full env  : {env_rate:8.1f} decisions/s = {env_rate * 5:.0f} physics min/s (incl. units, threat, obs)"
        )


if __name__ == "__main__":
    main()
