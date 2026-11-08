"""Measure the 4 demo fires with the do-nothing and nearest-flames baselines (Batch 1 Step 2b).

    uv run python scripts/measure_demo_fires.py --out before.json
    uv run python scripts/measure_demo_fires.py --fleet 3,4,3,3 --out after.json

Report only: it runs the same seeds and start hours as the demo episodes (make_sample_episode.DEMO_TILES) on training
and validation tiles, and never opens the test set. For each run it prints burned area, whether and when the fire
escaped, engine sprays and put-outs, helicopter drops, firebreak cells, crews caught, and the unit minutes spent on
direct and indirect work (direct = water on a burning cell; indirect = water ahead of the fire or cutting line).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.make_sample_episode import DEMO_TILES, MAPS_DIR, TileMap, load_config, tile_split  # noqa: E402
from src.baselines.simple import POLICIES  # noqa: E402
from src.env.fleet import add_fleet_argument, parse_fleet  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402


def measure(policy: str, seed: int, tile: str, hour: float, fleet: str | None) -> dict:
    """Play one demo fire and count what the units did, from the recorded events."""
    split = tile_split(TileMap.load(MAPS_DIR / tile), load_config())
    if split == "test":
        raise SystemExit(f"refusing to measure test tile {tile!r}")
    # The fleet goes in the config too: a fleet's turnout draws come from the scenario's random stream, so this is
    # what gives the same fires as a run where that fleet is the default.
    overrides = {"units": {"fleet": parse_fleet(fleet), "fleet_override": fleet}} if fleet else None
    env = WildfireEnv(record=True, policy_name=policy, split=split, config_overrides=overrides)
    obs, info = env.reset(seed=seed, options={"tile_id": tile, "start_hour": hour})
    rng = np.random.default_rng(seed)
    done, peak_flame_m = False, 0.0
    while not done:
        obs, _, term, trunc, info = env.step(POLICIES[policy](obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
        peak_flame_m = max(peak_flame_m, info.get("flame_length_max_m", 0.0))
    counts = {"spray": 0, "drop": 0, "firebreak": 0, "engine_putouts": 0, "heli_putouts": 0}
    escape_min = None
    for frame in env.recorder.frames:
        for event in frame["events"]:
            kind = event["type"]
            if kind in ("spray", "drop", "firebreak"):
                counts[kind] += 1
            elif kind == "extinguish":
                counts[
                    "heli_putouts" if str(event.get("unit", "")).startswith("heli") else "engine_putouts"
                ] += 1
            elif kind == "escape" and escape_min is None:
                escape_min = frame["t"]
    return {
        "tile": tile,
        "policy": policy,
        "burned_ha": round(info["burned_ha"], 1),
        "minutes": env.t,
        "escape_min": escape_min,
        **counts,
        "water_L": round(info["water_used_L"]),
        "crews_caught": info["crews_caught"],
        "direct_min": round(sum(getattr(u, "direct_min", 0.0) for u in env.units)),
        "indirect_min": round(sum(getattr(u, "indirect_min", 0.0) for u in env.units)),
        "peak_flame_m": round(peak_flame_m, 1),
        "fleet": info["fleet"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_fleet_argument(parser)
    parser.add_argument("--out", type=Path, help="write the rows to this JSON file")
    args = parser.parse_args()
    rows = [
        measure(policy, seed, tile, hour, args.fleet)
        for seed, tile, hour in DEMO_TILES
        for policy in ("do_nothing", "nearest")
    ]
    for row in rows:
        print(row)
    if args.out:
        args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
