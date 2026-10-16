"""Drive the Unreal simulator from Python (Bridge mode) with a baseline, and watch it in the Unreal window.

    uv run python scripts/run_unreal.py game --bridge        # 1) start Unreal waiting for Python
    uv run python scripts/watch_in_unreal.py                 # 2) play nearest-flames episodes in it
    uv run python scripts/watch_in_unreal.py --policy do_nothing --seed 3 --episodes 2 --record out/ue

--transport headless runs the same loop on the C++ core without Unreal (quick check of everything but rendering).
--record DIR saves each episode for the web viewer too (DIR/runs/*.json.gz + DIR/maps/*.json).
Scenarios are sampled from the TRAINING split, exactly as WildfireEnv does.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.baselines.simple import POLICIES  # noqa: E402
from src.ue_bridge import UnrealWildfireEnv  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--transport", default="tcp", choices=["tcp", "headless"])
    parser.add_argument("--port", type=int, default=7777)
    parser.add_argument("--policy", default="nearest", choices=sorted(POLICIES))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--map-source", default="auto", choices=["auto", "tiles", "synthetic"])
    parser.add_argument(
        "--delay", type=float, default=0.0, help="seconds to wait after each decision (slows Python down)"
    )
    parser.add_argument("--record", type=Path, help="also save episodes for the web viewer into this folder")
    args = parser.parse_args()

    env = UnrealWildfireEnv(
        transport=args.transport, port=args.port, map_source=args.map_source,
        record=args.record is not None, policy_name=args.policy,
    )  # fmt: skip
    print(f"connected to {env.simulator}")
    policy = POLICIES[args.policy]
    try:
        for episode in range(args.episodes):
            seed = args.seed + episode
            rng = np.random.default_rng(seed)
            obs, info = env.reset(seed=seed)
            sc = env.local.scenario
            print(f"episode seed {seed}: {env.local.window.tile_id}, wind {sc.wind_speed_mps} m/s from "
                  f"{sc.wind_from_deg} deg, {sc.moisture}, start {sc.start_hour:.2f} h")  # fmt: skip
            total, done = 0.0, False
            while not done:
                obs, reward, terminated, truncated, info = env.step(
                    policy(obs, env.action_masks(), env.fleet, rng)
                )
                total += reward
                done = terminated or truncated
                if args.delay:
                    time.sleep(args.delay)
            print(f"  t={info['t_min']} min  burned {info['burned_ha']:.1f} ha  value lost {info['value_lost']:.1f}  "
                  f"water {info['water_used_L']:.0f} L  return {total:.3f}  ({'fire out' if terminated else '6 h limit'})")  # fmt: skip
            if args.record:
                map_path, run_path = env.save_recording(args.record, f"ue_{args.policy}_s{seed}")
                print(f"  saved {run_path} + {map_path}")
    finally:
        env.close()


if __name__ == "__main__":
    main()
