"""Record episodes for the 2.5D viewer (static files, no backend needed — PROJECT.md §9 demo safety).

Writes:
    web/public/data/maps/<map_id>.json        static layers of the episode window
    web/public/data/runs/<run_id>.json.gz     the episode (§10.2)
    web/public/data/runs/index.json           list the viewer shows (same shape as GET /api/runs)

Usage:
    uv run python scripts/make_sample_episode.py                                   # default demo set (rebuilds index)
    uv run python scripts/make_sample_episode.py --policy nearest --seed 4 --tile chouf_01

The split of each tile comes from the configs. Test tiles are refused: the viewer demo must never show the frozen
test set. The default demo set is regenerated per simulator version (4 tiles incl. one validation tile, daytime starts
so the helicopters fly, each with do-nothing and nearest-flames; DEMO_TILES), plus the two synthetic
direction-check runs of scripts/realism_audit.py (wind from W, slope rising to the NE).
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
from src.config import load_config  # noqa: E402
from src.env.fleet import add_fleet_argument  # noqa: E402
from src.env.scenario import MAPS_DIR, add_fires_argument, tile_split  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.mapprep.roads import add_roads_to_map_file  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402

OUT = ROOT / "web" / "public" / "data"
# (seed, tile): picked 2026-10-30 for sim-v2 (window 192 on the 384² tiles, real roads and places, D101) among seeds 3–17:
# daytime starts (08–14 h) and a fire that lasts, with different endings under nearest-flames (6 h · escape · 6 h held
# small). Both baselines on each. The sim-v1 picks (chouf s3, akkar/bank_28/bentael s7) are now put out within 30 min.
DEMO_TILES = [(13, "chouf_01"), (8, "akkar_01"), (13, "bank_28"), (7, "bentael_01")]
DEMO_SET = [(policy, seed, tile, None) for seed, tile in DEMO_TILES for policy in ("do_nothing", "nearest")]
# D121: one scenario with three fires at once, so the viewer shows several fires on one map (labels, per-fire list).
DEMO_SET += [(policy, 13, "bank_28", 3) for policy in ("do_nothing", "nearest")]


def record(
    policy: str, seed: int, tile: str | None, split: str, fleet: str | None = None, fires: int | None = None
) -> dict:
    if tile:
        split = tile_split(TileMap.load(MAPS_DIR / tile), load_config())
    if split == "test":
        raise SystemExit(
            f"refusing to record test tile {tile!r}: the frozen test set never appears in the viewer"
        )
    env = WildfireEnv(record=True, policy_name=policy, split=split, fleet=fleet, n_fires=fires)
    options = {"tile_id": tile} if tile else None
    obs, _ = env.reset(seed=seed, options=options)
    rng = np.random.default_rng(seed)
    done, total = False, 0.0
    while not done:
        obs, reward, term, trunc, info = env.step(POLICIES[policy](obs, env.action_masks(), env.fleet, rng))
        total += reward
        done = term or trunc
    run_id = f"{env.window.tile_id}_{policy}_s{seed}" + (f"_f{fires}" if fires else "")
    map_path, _ = env.save_recording(OUT, run_id)
    add_roads_to_map_file(map_path)  # viewer-only OSM roads (D93), from the data/roads cache when present
    entry = {
        "id": run_id,
        "map": env.window.tile_id,
        "policy": policy,
        "seed": seed,
        "split": split,
        "fires": len(env.scenario.ignitions),
        "sim_version": info["sim_version"],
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
    parser.add_argument("--split", default="train", help="only used without --tile")
    add_fleet_argument(parser)
    add_fires_argument(parser)
    args = parser.parse_args()
    jobs = [(args.policy, args.seed, args.tile, args.fires)] if args.policy else DEMO_SET
    index_path = OUT / "runs" / "index.json"
    # The default demo set rebuilds the index (runs from older simulator versions no longer replay).
    keep = args.policy and index_path.exists()
    index = json.loads(index_path.read_text(encoding="utf-8")) if keep else []
    for policy, seed, tile, fires in jobs:
        entry = record(policy, seed, tile, args.split, args.fleet, fires)
        index = [e for e in index if e["id"] != entry["id"]] + [entry]
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, indent=1), encoding="utf-8", newline="\n")
    if not args.policy:
        # The two direction-check runs (REALISM_BRIEF A1, web/tests/direction.spec.ts) belong to the demo set, so a
        # rebuild for a new simulator version never leaves stale ones behind.
        from scripts.realism_audit import DIRECTION_CASES, _add_to_viewer_index, direction_episode

        _add_to_viewer_index([direction_episode(case, OUT) for case in DIRECTION_CASES])


if __name__ == "__main__":
    main()
