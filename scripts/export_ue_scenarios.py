"""Write episode setups for the Unreal demo mode (unreal/WildfireSim/Content/Scenarios/*.json).

    uv run python scripts/export_ue_scenarios.py                 # 3 training scenarios, seeds 0-2
    uv run python scripts/export_ue_scenarios.py --seeds 5 9 --source synthetic

Each file is one `src.ue_bridge.setup.export_setup` dictionary: the 128x128 window, scenario, bases and the
CURRENT configs/*.yaml. Re-run after changing a config (the files carry sim_version + config_hash).
Only the TRAINING split is ever exported (CLAUDE.md rule 2: the frozen test set is never touched here).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.ue_bridge.setup import export_setup  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "unreal" / "WildfireSim" / "Content" / "Scenarios"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--source", default="auto", choices=["auto", "tiles", "synthetic"])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    env = WildfireEnv(map_source=args.source, split="train")
    for seed in args.seeds:
        env.reset(seed=seed)
        setup = export_setup(env, record=False, policy="unreal_demo")
        sc = env.scenario
        name = f"seed{seed:03d}_{env.window.tile_id}"
        path = args.out / f"{name}.json"
        path.write_text(json.dumps(setup, separators=(",", ":")), encoding="utf-8")
        print(
            f"{path.relative_to(ROOT)}  wind {sc.wind_speed_mps} m/s from {sc.wind_from_deg} deg, "
            f"{sc.moisture}, start {sc.start_hour:.2f} h, {path.stat().st_size / 1e6:.2f} MB"
        )


if __name__ == "__main__":
    main()
