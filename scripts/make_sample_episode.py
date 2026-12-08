"""Record episodes for the 2.5D viewer (static files, no backend needed — PROJECT.md §9 demo safety).

Writes:
    web/public/data/maps/<map_id>.json        static layers of the episode window
    web/public/data/runs/<run_id>.json.gz     the episode (§10.2)
    web/public/data/runs/index.json           list the viewer shows (same shape as GET /api/runs)

Usage:
    uv run python scripts/make_sample_episode.py                                   # default demo set (rebuilds index)
    uv run python scripts/make_sample_episode.py --policy nearest --seed 4 --tile chouf_01
    uv run python scripts/make_sample_episode.py --policy ppo:experiments/<run>/model --seed 13 --tile chouf_01 --start-hour 9

A trained model (`<loader>:<path>`, D164) is recorded under the loader's name (run id `<tile>_ppo_s<seed>`, index
`policy: "ppo"`, `model: <path>`): the brain trace of the same scenario (`train_commander.py --explain`, D241) uses that id.

Demo episodes are recorded TRUE NORTH (D171, Step 6): no rot90 / mirror of the window, so north is up in the viewer
and the map matches the real place; the seed still picks the same fire, wind and fuel noise.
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

from src.config import load_config  # noqa: E402
from src.env.fleet import add_fleet_argument  # noqa: E402
from src.env.recorder import save_recording  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.policies import get_policy, policy_names  # noqa: E402

OUT = ROOT / "web" / "public" / "data"
# (seed, tile): picked 2026-10-30 for sim-v2 (window 192 on the 384² tiles, real roads and places, D101) among seeds 3–17:
# daytime starts (08–14 h) and a fire that lasts, with different endings under nearest-flames (6 h · escape · 6 h held
# small). Both baselines on each. The sim-v1 picks (chouf s3, akkar/bank_28/bentael s7) are now put out within 30 min.
# D126 (2026-11-03): the start hour is now FIXED per demo scenario (reset option start_hour). The seeds used to give
# daytime starts by chance; once the scenario sampler changed its random draws (D121: no second fire) they all fell
# at night, with every helicopter grounded. Fixing the hour keeps the same tile, fire and wind for each seed.
# Phase 5 (2026-11-24): every demo starts at 09:00 (the screenshot hour, helicopters fly all morning).
DEMO_TILES = [(13, "chouf_01", 9.0), (8, "akkar_01", 9.0), (13, "bank_28", 9.0), (7, "bentael_01", 9.0)]
DEMO_SET = [
    (policy, seed, tile, hour) for seed, tile, hour in DEMO_TILES for policy in ("do_nothing", "nearest")
]


def record(
    policy: str,
    seed: int,
    tile: str | None,
    split: str,
    fleet: str | None = None,
    start_hour: float | None = None,
    label: str | None = None,
) -> dict:
    if tile:
        split = tile_split(TileMap.load(MAPS_DIR / tile), load_config())
    if split == "test":
        raise SystemExit(
            f"refusing to record test tile {tile!r}: the frozen test set never appears in the viewer"
        )
    env = WildfireEnv(record=True, policy_name=policy, split=split, fleet=fleet)
    # The live server's reset options (tile, hour, true north: D171), so live = replay (tests/test_live.py)
    info, total = play(env, policy, seed, demo_options(tile, start_hour))
    # "ppo:experiments/<run>/model" → "ppo": a file-safe run id (D241); --label names the model instead (e.g. U1b)
    name = label or policy.partition(":")[0]
    run_id = f"{env.window.tile_id}_{name}_s{seed}"
    save_recording(env, OUT, run_id)  # the map file carries the simulator's own road lines (D123)
    entry = {
        "id": run_id,
        "map": env.window.tile_id,
        "policy": name,
        **({"model": policy.partition(":")[2]} if name != policy else {}),
        "seed": seed,
        "split": split,
        "start_hour": env.scenario.start_hour,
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


def demo_options(tile: str | None, start_hour: float | None) -> dict:
    """`env.reset` options of a demo episode: true north (D171), the tile and the start hour. The live server builds the
    same from a POST body (`src/server/live.py`), so live = replay (tests/test_live.py)."""
    options: dict = {"true_north": True}
    if tile:
        options["tile_id"] = tile
    if start_hour is not None:
        options["start_hour"] = float(start_hour)
    return options


def play(env: WildfireEnv, policy: str, seed: int, options: dict) -> tuple[dict, float]:
    """Play one whole episode with a baseline, exactly as the live server does (same seed for the policy's rng).
    Returns the last info and the return."""
    obs, _ = env.reset(seed=seed, options=options)
    rng = np.random.default_rng(seed)
    done, total, info = False, 0.0, {}
    while not done:
        obs, reward, term, trunc, info = env.step(get_policy(policy)(obs, env.action_masks(), env.fleet, rng))
        total += reward
        done = term or trunc
    return info, total


def _policy_spec(spec: str) -> str:
    """A registered rule name, or a trained model `<loader>:<path>` (loaded and contract-checked by get_policy)."""
    try:
        get_policy(spec)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return spec


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--policy", type=_policy_spec, help=f"one of {policy_names()} or <loader>:<model path>"
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tile")
    parser.add_argument("--split", default="train", help="only used without --tile")
    add_fleet_argument(parser)
    parser.add_argument("--start-hour", type=float, help="local start hour, e.g. 10 (default: sampled)")
    parser.add_argument("--label", help="the policy's name in the run id (default: the loader, e.g. ppo); e.g. U1b")
    args = parser.parse_args()
    jobs = [(args.policy, args.seed, args.tile, args.start_hour)] if args.policy else DEMO_SET
    index_path = OUT / "runs" / "index.json"
    # The default demo set rebuilds the index (runs from older simulator versions no longer replay).
    keep = args.policy and index_path.exists()
    index = json.loads(index_path.read_text(encoding="utf-8")) if keep else []
    for policy, seed, tile, hour in jobs:
        entry = record(policy, seed, tile, args.split, args.fleet, hour, args.label if args.policy else None)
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
