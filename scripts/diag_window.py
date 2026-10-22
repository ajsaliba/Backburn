"""Choose the physics window by measurement (SIM-V2 Phase 2, SIMV2_BRIEF): edge reach per window size.

For each window size W (cells of 30 m; `scenario.window.cells`) and for the do-nothing and nearest-flames baselines,
play the 60 validation scenarios to the end and report:
  - edge reach: share of fires with a burned (BURNING or BURNED) cell on the window border when the episode ends
    (6 h, or earlier if the fire went out). A fire that reaches the border would have grown further outside it, so
    edge reach is the share of episodes the window cuts short. Rule (brief): pick the smallest W with ≤ 20 %;
  - burned ha, fires out before 6 h, value lost;
  - seconds per decision (one process, includes the observation pooling), to see what a bigger window costs.

The frozen v1 validation specs are replayed in the same place of the real map with a W × W frame (D73,
src/env/scenario.py scenario_from_spec); their tiles must be large enough (384² for W ≤ 256).
Validation set only (never the test set). Runs on worker processes.
Run: uv run python scripts/diag_window.py [--windows 128 160 192 256] [--workers 10] [--label now]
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
from src.contract import CellState  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402

BURNT = (int(CellState.BURNING), int(CellState.BURNED))
POLICIES_RUN = ("do_nothing", "nearest")


def overrides_for(window: int) -> dict:
    """Config override for one window size."""
    return {"scenario": {"window": {"cells": int(window)}}}


def play_one(job: tuple[int, str, int]) -> dict:
    """Play validation scenario `index` with `policy` on a `window`-cell window; return its metrics."""
    from src.baselines.simple import POLICIES
    from src.env.scenario import MAPS_DIR, tile_split
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.tilemap import TileMap

    window, policy, index = job
    spec = load_set("val")[index]
    ov = overrides_for(window)
    cfg = load_config(ov)
    env = WildfireEnv(split=tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg), config_overrides=ov)
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    rng = np.random.default_rng(spec["sim_seed"])
    done, info, decisions, start = False, {}, 0, time.perf_counter()
    while not done:
        obs, _, term, trunc, info = env.step(POLICIES[policy](obs, env.action_masks(), env.fleet, rng))
        decisions += 1
        done = term or trunc
    seconds = time.perf_counter() - start
    state = env.fire.state
    border = np.concatenate([state[0], state[-1], state[:, 0], state[:, -1]])
    return {
        "window": window, "policy": policy, "spec": spec["id"], "tile": spec["tile"],
        "edge": bool(np.isin(border, BURNT).any()), "fire_out": bool(info["fire_out"]), "t_end": int(env.t),
        "burned_ha": round(float(info["burned_ha"]), 2), "value_lost": round(float(info["value_lost"]), 1),
        "burning_end": int((state == CellState.BURNING).sum()),
        "decisions": decisions, "s_per_decision": round(seconds / decisions, 4),
    }  # fmt: skip


def summarise(rows: list[dict]) -> list[dict]:
    """One line per (window, policy)."""
    out = []
    for window in dict.fromkeys(r["window"] for r in rows):
        for policy in POLICIES_RUN:
            rs = [r for r in rows if r["window"] == window and r["policy"] == policy]
            ha = np.array([r["burned_ha"] for r in rs])
            out.append({
                "window": window, "km": round(window * 0.03, 2), "policy": policy, "n": len(rs),
                "edge_share": round(sum(r["edge"] for r in rs) / len(rs), 3),
                "edge_share_bentael": round(np.mean([r["edge"] for r in rs if r["tile"] == "bentael_01"]), 3),
                "fires_out": int(sum(r["fire_out"] for r in rs)),
                "burned_ha_mean": round(float(ha.mean()), 1), "burned_ha_median": round(float(np.median(ha)), 1),
                "value_lost_mean": round(float(np.mean([r["value_lost"] for r in rs])), 1),
                "ms_per_decision": round(1000 * float(np.mean([r["s_per_decision"] for r in rs])), 1),
            })  # fmt: skip
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--windows", nargs="+", type=int, default=[128, 160, 192, 256])
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--label", default="now")
    args = parser.parse_args()
    from src.eval.run_set import load_set
    from src.experiments import new_run_dir

    n = len(load_set("val"))
    jobs = [(w, p, i) for w in args.windows for p in POLICIES_RUN for i in range(n)]
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    with Pool(args.workers) as pool:
        rows = pool.map(play_one, jobs, chunksize=2)
    table = summarise(rows)
    print(f"{'W':>4} {'km':>5} {'policy':>10} {'edge':>6} {'edge bentael':>12} {'out':>4} {'ha mean':>8} {'ha med':>7} "
          f"{'value lost':>10} {'ms/dec':>7}")  # fmt: skip
    for t in table:
        print(f"{t['window']:>4} {t['km']:>5} {t['policy']:>10} {t['edge_share']:>6} {t['edge_share_bentael']:>12} "
              f"{t['fires_out']:>4} {t['burned_ha_mean']:>8} {t['burned_ha_median']:>7} {t['value_lost_mean']:>10} "
              f"{t['ms_per_decision']:>7}")  # fmt: skip
    run_dir = new_run_dir(f"diag_window_{args.label}", load_config(), seed=0)
    (run_dir / "results.json").write_text(
        json.dumps({"summary": table, "rows": rows}, indent=1) + "\n", encoding="utf-8"
    )
    print(f"\n→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
