"""Record episodes for the 2.5D viewer (static files, no backend needed — PROJECT.md §9 demo safety).

Writes:
    web/public/data/maps/<map_id>.json        static layers of the episode window
    web/public/data/runs/<run_id>.json.gz     the episode (§10.2)
    web/public/data/runs/index.json           list the viewer shows (same shape as GET /api/runs)

Usage:
    uv run python scripts/make_sample_episode.py                                   # default demo set
    uv run python scripts/make_sample_episode.py --policy nearest --seed 4 --tile chouf_01
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.baselines.simple import POLICIES  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402

OUT = ROOT / "web" / "public" / "data"
DEMO_SET = [("nearest", 8, "chouf_01"), ("do_nothing", 8, "chouf_01"), ("nearest", 3, "chouf_01")]


def record(policy: str, seed: int, tile: str | None, split: str) -> dict:
    env = WildfireEnv(record=True, policy_name=policy, split=split)
    options = {"tile_id": tile} if tile else None
    obs, _ = env.reset(seed=seed, options=options)
    rng = np.random.default_rng(seed)
    done, total = False, 0.0
    while not done:
        obs, reward, term, trunc, info = env.step(POLICIES[policy](obs, env.action_masks(), env.fleet, rng))
        total += reward
        done = term or trunc
    run_id = f"{env.window.tile_id}_{policy}_s{seed}"
    env.save_recording(OUT, run_id)
    entry = {
        "id": run_id,
        "map": env.window.tile_id,
        "policy": policy,
        "seed": seed,
        "metrics": {
            "burned_ha": round(info["burned_ha"], 2),
            "value_lost": round(info["value_lost"], 1),
            "water_used_L": round(info["water_used_L"]),
            "flight_min": round(info["flight_min"]),
            "crews_caught": info["crews_caught"],
            "fire_out": info["fire_out"],
            "return": round(total, 2),
            "minutes": env.t,
        },
    }
    print(f"{run_id}: {entry['metrics']}")
    return entry


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", choices=list(POLICIES))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tile")
    parser.add_argument("--split", default="train")
    args = parser.parse_args()
    jobs = [(args.policy, args.seed, args.tile)] if args.policy else DEMO_SET
    index_path = OUT / "runs" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    for policy, seed, tile in jobs:
        entry = record(policy, seed, tile, args.split)
        index = [e for e in index if e["id"] != entry["id"]] + [entry]
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
