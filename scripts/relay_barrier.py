"""How much training time does the lockstep barrier waste? (RELAY, system design pass, D159.)

SB3's SubprocVecEnv steps all workers together: the learner sends N actions and waits for the SLOWEST worker before
the next step. A worker that finishes early sits idle. Steps vary a lot (a quiet fire vs a crew re-planning around a
running front) and an episode end costs a whole reset inside that worker's step (auto-reset), so the whole fleet waits.

This script measures what one worker experiences (step times, with the auto-reset folded into the terminal step as
SubprocVecEnv does) in ONE process with a baseline policy on TRAINING tiles, then replays those times in a simple model:
    wall time of one vector step = max(slowest worker, total work / cores)     (cores shared fairly)
    lockstep efficiency          = (total work / cores) / wall time            (1.0 = no waiting)
for N workers on C cores (N = C, 1.5 C, 2 C: more workers than cores lets the OS fill idle cores while others wait),
and for C workers that each step k envs in turn ("batched": `src/agents/relay.py` `envs_per_worker`).
It is a model (no contention, no IPC): use it to compare settings, then confirm with scripts/ppo_smoke.py.

Run: uv run python scripts/relay_barrier.py [--decisions 300] [--cores 14] [--policy nearest] [--layouts 14x1 10x4]
     [--out file.json]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def measure_step_times(decisions: int, policy_name: str, seed: int) -> tuple[np.ndarray, int]:
    """Seconds per worker step (terminal steps include the auto-reset), and the number of resets."""
    from src.env.wildfire_env import WildfireEnv
    from src.policies import get_policy

    env = WildfireEnv(map_source="auto", split="train")
    policy, rng = get_policy(policy_name), np.random.default_rng(seed)
    obs, _ = env.reset(seed=seed)
    times, resets = [], 0
    for _ in range(decisions):
        action = policy(obs, env.action_masks(), env.fleet, rng)
        t0 = time.perf_counter()
        obs, _, terminated, truncated, _ = env.step(action)
        if terminated or truncated:  # SubprocVecEnv resets inside the same step call
            obs, _ = env.reset(seed=int(rng.integers(2**31)))
            resets += 1
        times.append(time.perf_counter() - t0)
    return np.asarray(times), resets


def lockstep_model(times: np.ndarray, workers: int, cores: int, trials: int, seed: int) -> dict:
    """Replay measured step times: N workers each draw a step time; the barrier waits for the slowest."""
    rng = np.random.default_rng(seed)
    draws = rng.choice(times, size=(trials, workers), replace=True)
    work = draws.sum(axis=1) / min(workers, cores)  # time if no core ever waited
    wall = np.maximum(draws.max(axis=1), draws.sum(axis=1) / cores)
    return {
        "workers": workers,
        "cores": cores,
        "lockstep_efficiency": round(float(work.sum() / wall.sum()), 3),
        "decisions_per_s_model": round(float(workers * trials / wall.sum()), 1),
        "ideal_async_decisions_per_s": round(float(min(workers, cores) / times.mean()), 1),
    }


def batched_model(times: np.ndarray, workers: int, envs_per_worker: int, trials: int, seed: int) -> dict:
    """Each worker process steps `envs_per_worker` envs one after another: its time is the SUM of k draws.

    Sums of k draws vary less (relative to their mean) than single draws, so the slowest worker is closer to the
    average and fewer cores sit idle. One core per worker (workers ≤ cores)."""
    rng = np.random.default_rng(seed)
    draws = rng.choice(times, size=(trials, workers, envs_per_worker), replace=True).sum(axis=2)
    return {
        "workers": workers,
        "envs_per_worker": envs_per_worker,
        "lockstep_efficiency": round(float(draws.mean(axis=1).sum() / draws.max(axis=1).sum()), 3),
        "decisions_per_s_model": round(
            float(workers * envs_per_worker * trials / draws.max(axis=1).sum()), 1
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--decisions", type=int, default=300)
    parser.add_argument("--cores", type=int, default=14, help="physical cores given to env workers")
    parser.add_argument("--policy", default="nearest")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--layouts",
        nargs="+",
        default=["14x1", "14x2", "14x4", "14x8", "10x4"],
        help="batched layouts WORKERSxENVS (workers <= cores; RAM ~660 MB per process + ~100 MB per extra env)",
    )
    args = parser.parse_args()

    times, resets = measure_step_times(args.decisions, args.policy, args.seed)
    c = args.cores
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "policy": args.policy,
        "decisions": int(times.size),
        "resets": resets,
        "step_ms": {
            "mean": round(1e3 * float(times.mean()), 1),
            "p50": round(1e3 * float(np.percentile(times, 50)), 1),
            "p90": round(1e3 * float(np.percentile(times, 90)), 1),
            "max": round(1e3 * float(times.max()), 1),
        },
        "model": [lockstep_model(times, n, c, 4000, args.seed) for n in (c, int(1.5 * c), 2 * c)],
        "batched": [
            batched_model(times, int(w), int(k), 4000, args.seed)
            for w, k in (x.split("x") for x in args.layouts)
        ],
    }
    print(json.dumps(report, indent=1))
    if args.out:
        args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
