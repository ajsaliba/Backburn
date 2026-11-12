"""Threat map on the pooled grid (D88) measured alone: how different is the map, how much faster, what changes?

For the 60 validation fires (never the test set), nearest-flames, at the configured window:
  1. map     with the threat map on the 30 m grid (pool 1), at every decision also compute the 60 m version from the
             same state and compare it with what the agent saw before (the 30 m map max-pooled 2 × 2): mean and
             95th-percentile absolute difference over cells the fire can reach (either map > 0), and the time per call;
  2. outcome the same fires played with pool 1 and with pool 2 (the helicopter script also reads the threat map):
             escape rate, mean value lost, mean episode return.
Run: uv run python scripts/compare_threat.py [--scenarios 60] [--workers 14]
     → experiments/<stamp>_compare_threat_W<W>/results.json + a printed summary.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402


def play(job: tuple[int, int, bool]) -> dict:
    """One val fire with nearest-flames and threat `pool`; with `compare`, also both maps at every decision."""
    from src.baselines.simple import nearest_flames
    from src.env.threat import threat_map
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    index, pool, compare = job
    overrides = {"scenario": {"threat": {"pool": pool}}}
    cfg, spec = load_config(overrides), load_set("val")[index]
    env = WildfireEnv(map_source="auto", split=tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg),
                      config_overrides=overrides)  # fmt: skip
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    rng = np.random.default_rng(spec["sim_seed"])
    diffs, t_full, t_pooled, ret = [], [], [], 0.0
    while True:
        obs, reward, terminated, truncated, info = env.step(
            nearest_flames(obs, env.action_masks(), env.fleet, rng)
        )
        ret += reward
        if compare:
            state, ros, wet = env._known_state(), env.fire.ros, env.fire.wet_left
            t0 = time.perf_counter()
            full = threat_map(state, ros, wet, pool=1)
            t1 = time.perf_counter()
            pooled = threat_map(state, ros, wet, pool=2)
            t2 = time.perf_counter()
            t_full.append(t1 - t0)
            t_pooled.append(t2 - t1)
            seen = env.pooler.max(full)  # what the agent saw with pool 1 (obs channel 9)
            mine = pooled[::2, ::2]
            reach = (seen > 0) | (mine > 0)
            if reach.any():
                diffs.append(np.abs(seen - mine)[reach])
        if terminated or truncated:
            break
    out = {"index": index, "pool": pool, "escaped": bool(env.escaped), "value_lost": float(env.value_lost),
           "return": float(ret), "decisions": int(env.t // 5)}  # fmt: skip
    if compare:
        d = np.concatenate(diffs) if diffs else np.zeros(1)
        out.update(cells=int(d.size), abs_sum=float(d.sum()), p95=float(np.percentile(d, 95)),
                   ms_full=1000 * float(np.mean(t_full)), ms_pooled=1000 * float(np.mean(t_pooled)))  # fmt: skip
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--scenarios", type=int, default=60)
    parser.add_argument("--workers", type=int, default=14)
    args = parser.parse_args()
    from src.experiments import new_run_dir

    cfg = load_config()
    window = int(cfg["scenario"]["window"]["cells"])
    run_dir = new_run_dir(f"compare_threat_W{window}", cfg, seed=0)
    single_threaded_workers()
    jobs = [(i, 1, True) for i in range(args.scenarios)] + [(i, 2, False) for i in range(args.scenarios)]
    start = time.perf_counter()
    with Pool(args.workers) as pool:
        rows = pool.map(play, jobs)
    one, two = [r for r in rows if r["pool"] == 1], [r for r in rows if r["pool"] == 2]

    def outcome(rs: list[dict]) -> dict:
        return {"escape_rate": float(np.mean([r["escaped"] for r in rs])),
                "value_lost_mean": float(np.mean([r["value_lost"] for r in rs])),
                "return_mean": float(np.mean([r["return"] for r in rs]))}  # fmt: skip

    cells = sum(r["cells"] for r in one)
    summary = {
        "window": window, "scenarios": args.scenarios,
        "map_mean_abs_diff": sum(r["abs_sum"] for r in one) / max(cells, 1),
        "map_p95_abs_diff_median_over_fires": float(np.median([r["p95"] for r in one])),
        "ms_per_call_full": float(np.mean([r["ms_full"] for r in one])),
        "ms_per_call_pooled": float(np.mean([r["ms_pooled"] for r in one])),
        "outcome_pool1": outcome(one), "outcome_pool2": outcome(two),
        "same_escape_verdict": int(sum(a["escaped"] == b["escaped"] for a, b in zip(one, two, strict=True))),
        "minutes": round((time.perf_counter() - start) / 60, 1),
    }  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps({"summary": summary, "episodes": rows}, indent=1) + "\n",
                                          encoding="utf-8")  # fmt: skip
    for k, v in summary.items():
        print(f"{k:38s} {v}")
    print(f"→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":  # needed on Windows: worker processes re-import this file
    main()
