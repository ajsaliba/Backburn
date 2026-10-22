"""Measure the target-fuel smoulder rule (SIM-V2 Phase 1b) on the validation set.

For each value of `fire.spread.max_front_wait_min` (X, minutes; "off" = every front waits, the Phase 1 engine) and
for the do-nothing and nearest-flames baselines, play the 60 validation scenarios to the end and report:
  - cells still BURNING when the episode ends (6 h, or earlier if the fire went out);
  - fires out before 6 h;
  - burned ha (BURNING + BURNED, as info["burned_ha"]);
  - edge reach: share of fires with a burned cell on the window border;
  - the oldest BURNING cell per fuel at the end, minus its flaming time (should stay ≤ X).

Validation set only (never the test set). Runs on 10 worker processes.
Run: uv run python scripts/diag_smoulder.py [--waits off 60 120 240] [--workers 10] [--label now]
"""

from __future__ import annotations

import argparse
import json
import sys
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


def overrides_for(wait: str) -> dict:
    """Config override for one X value ("off" → null)."""
    return {"fire": {"spread": {"max_front_wait_min": None if wait == "off" else float(wait)}}}


def play_one(job: tuple[str, str, int]) -> dict:
    """Play validation scenario `index` with `policy` under smoulder setting `wait`; return its metrics."""
    from src.baselines.simple import POLICIES
    from src.env.scenario import MAPS_DIR, tile_split
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.tilemap import TileMap

    wait, policy, index = job
    spec = load_set("val")[index]
    ov = overrides_for(wait)
    cfg = load_config(ov)
    env = WildfireEnv(split=tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg), config_overrides=ov)
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    rng = np.random.default_rng(spec["sim_seed"])
    done, info = False, {}
    while not done:
        obs, _, term, trunc, info = env.step(POLICIES[policy](obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
    fire = env.fire
    state = fire.state
    burning = state == CellState.BURNING
    border = np.concatenate([state[0], state[-1], state[:, 0], state[:, -1]])
    over = fire.burn_age - fire.burn_minutes  # minutes past the flaming time
    oldest = {}
    for cat in ("grass", "shrub", "forest", "village"):
        m = burning & (env.fuel_category == cat)
        oldest[cat] = round(float(over[m].max()), 1) if m.any() else None
    return {
        "wait": wait, "policy": policy, "spec": spec["id"],
        "burning_end": int(burning.sum()), "fire_out": bool(info["fire_out"]), "t_end": int(env.t),
        "burned_ha": round(float(info["burned_ha"]), 2), "value_lost": round(float(info["value_lost"]), 1),
        "edge": bool(np.isin(border, BURNT).any()), "oldest_past_flaming_min": oldest,
    }  # fmt: skip


def summarise(rows: list[dict]) -> list[dict]:
    """One line per (X, policy)."""
    out = []
    for wait in dict.fromkeys(r["wait"] for r in rows):
        for policy in POLICIES_RUN:
            rs = [r for r in rows if r["wait"] == wait and r["policy"] == policy]
            if not rs:
                continue
            burn = np.array([r["burning_end"] for r in rs])
            ha = np.array([r["burned_ha"] for r in rs])
            oldest = {
                c: max((r["oldest_past_flaming_min"][c] or 0.0) for r in rs) for c in ("grass", "shrub", "forest", "village")
            }  # fmt: skip
            out.append({
                "wait": wait, "policy": policy, "n": len(rs),
                "burning_end_mean": round(float(burn.mean()), 1), "burning_end_median": float(np.median(burn)),
                "fires_out": int(sum(r["fire_out"] for r in rs)),
                "burned_ha_mean": round(float(ha.mean()), 1), "burned_ha_median": round(float(np.median(ha)), 1),
                "value_lost_mean": round(float(np.mean([r["value_lost"] for r in rs])), 1),
                "edge_share": round(sum(r["edge"] for r in rs) / len(rs), 3), "oldest_past_flaming_min": oldest,
            })  # fmt: skip
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--waits", nargs="+", default=["off", "60", "120", "240"])
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--label", default="now")
    args = parser.parse_args()
    from src.eval.run_set import load_set
    from src.experiments import new_run_dir

    n = len(load_set("val"))
    jobs = [(w, p, i) for w in args.waits for p in POLICIES_RUN for i in range(n)]
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    with Pool(args.workers) as pool:
        rows = pool.map(play_one, jobs, chunksize=4)
    table = summarise(rows)
    print(
        f"{'X':>5} {'policy':>10} {'burning@end':>12} {'out':>4} {'ha mean':>8} {'ha med':>7} {'edge':>5}  oldest past flaming (min)"
    )
    for t in table:
        print(f"{t['wait']:>5} {t['policy']:>10} {t['burning_end_mean']:>12} {t['fires_out']:>4} {t['burned_ha_mean']:>8} "
              f"{t['burned_ha_median']:>7} {t['edge_share']:>5}  {t['oldest_past_flaming_min']}")  # fmt: skip
    run_dir = new_run_dir(f"diag_smoulder_{args.label}", load_config(), seed=0)
    (run_dir / "results.json").write_text(
        json.dumps({"summary": table, "rows": rows}, indent=1) + "\n", encoding="utf-8"
    )
    print(f"\n→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
