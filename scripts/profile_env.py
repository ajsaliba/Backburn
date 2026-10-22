"""Where does one env decision spend its time? (SIM-V2 Phase 2, step 4.)

Plays validation scenarios with nearest-flames in ONE process (no contention) and times every part of the env:
fire spread step, ROS rebuild (wind walk / moisture changes), the three unit scripts (crew routing separately),
threat map, observation (build + 2 × 2 pooling), status vector, reset, the policy itself, and the rest. Each part is
timed by wrapping the function with a stopwatch (the wrapper adds ~1 µs per call, negligible next to ms parts).
Validation set only. Prints ms per decision per part and its share.
Run: uv run python scripts/profile_env.py [--windows 128 192] [--scenarios 20] [--policy nearest]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402

TIMES: dict[str, float] = defaultdict(float)


def stopwatch(part: str, fn):
    """Wrap fn so its wall time is added to TIMES[part]."""

    def timed(*args, **kwargs):
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            TIMES[part] += time.perf_counter() - start

    return timed


def instrument() -> None:
    """Replace the env's parts with timed versions (only inside this profiling process)."""
    import src.env.wildfire_env as W
    from src.fire.spread import FireGrid
    from src.units.crew import Crew
    from src.units.drone import Drone
    from src.units.helicopter import Helicopter
    from src.units.pathing import GroundRouter

    FireGrid.step = stopwatch("fire spread step", FireGrid.step)
    W.directional_ros = stopwatch("ROS rebuild", W.directional_ros)
    FireGrid.set_conditions = stopwatch("ROS rebuild", FireGrid.set_conditions)
    Crew.tick = stopwatch("crews (incl. routing)", Crew.tick)
    GroundRouter.route = stopwatch("  of which crew routing", GroundRouter.route)
    Helicopter.tick = stopwatch("helicopters", Helicopter.tick)
    Drone.tick = stopwatch("drones", Drone.tick)
    W.threat_map = stopwatch("threat map", W.threat_map)
    W.build_grid = stopwatch("observation grid (build + pool)", W.build_grid)
    W.build_vec = stopwatch("status vector", W.build_vec)
    W.WildfireEnv.reset = stopwatch("reset (per episode)", W.WildfireEnv.reset)
    W.WildfireEnv.step = stopwatch("env.step total", W.WildfireEnv.step)


def profile(window: int, n_scenarios: int, policy_name: str) -> dict:
    from src.baselines.simple import POLICIES
    from src.env.scenario import MAPS_DIR, tile_split
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.tilemap import TileMap

    TIMES.clear()
    policy = stopwatch("policy (baseline)", POLICIES[policy_name])
    ov = {"scenario": {"window": {"cells": window}}}
    cfg = load_config(ov)
    envs: dict[str, WildfireEnv] = {}
    decisions, episodes, escaped = 0, 0, 0
    wall = time.perf_counter()
    for spec in load_set("val")[:n_scenarios]:
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        env = envs.setdefault(split, WildfireEnv(split=split, config_overrides=ov))
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        rng = np.random.default_rng(spec["sim_seed"])
        done = False
        while not done:
            obs, _, term, trunc, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
            decisions += 1
            done = term or trunc
        episodes += 1
        escaped += bool(info["escaped"])
    wall = time.perf_counter() - wall
    step_total = TIMES["env.step total"]
    parts = {k: v for k, v in TIMES.items() if k != "env.step total"}
    inside_step = sum(
        v
        for k, v in parts.items()
        if k not in ("reset (per episode)", "policy (baseline)", "  of which crew routing")
    )
    parts["rest of env.step (masks, bookkeeping, events)"] = step_total - inside_step
    ms = {k: round(1000 * v / decisions, 3) for k, v in sorted(parts.items(), key=lambda kv: -kv[1])}
    return {
        "window": window,
        "policy": policy_name,
        "scenarios": n_scenarios,
        "decisions": decisions,
        "episodes_escaped": escaped,
        "wall_s": round(wall, 1),
        "ms_per_decision_total": round(1000 * wall / decisions, 2),
        "ms_per_decision": ms,
        "share_of_wall": {k: round(v * decisions / 1000 / wall, 3) for k, v in ms.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--windows", nargs="+", type=int, default=[128, 192])
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--policy", default="nearest")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    instrument()
    results = [profile(w, args.scenarios, args.policy) for w in args.windows]
    for r in results:
        print(
            f"\n=== window {r['window']}: {r['decisions']} decisions, {r['ms_per_decision_total']} ms/decision "
            f"(one process), {r['episodes_escaped']}/{r['scenarios']} escaped"
        )
        for part, value in r["ms_per_decision"].items():
            print(f"  {part:48s} {value:8.2f} ms  {100 * r['share_of_wall'][part]:5.1f} %")
    if args.out:
        args.out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
