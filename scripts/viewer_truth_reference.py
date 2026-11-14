"""Reference data for the viewer truth check (VIEWER_PLAN V1, web/scripts/truth-check.mjs).

    uv run python scripts/viewer_truth_reference.py <out.json> [--frames 20]

The truth check asks: does the viewer draw exactly what the simulator did? The viewer reads the committed demo
episodes in web/public/data/runs/. This script plays the SAME episodes again in memory (same tile, seed, start hour
and policy as scripts/make_sample_episode.py, true north) and writes, for 20 random frames of each, what the simulator
recorded: the state of every cell and every unit's position. The check then compares the viewer's picture with it.

So one comparison proves two things at once: the committed file equals a fresh run of the simulator, and the viewer
draws that file correctly. Nothing here changes the simulator; it only records.

Cell classes: 0 UNBURNED · 1 BURNING · 2 BURNED · 3 WET · 4 FIREBREAK · 5 NONFUEL · 6 PUT_OUT (a BURNED cell with an
`extinguish` event at or before that frame, D135).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.make_sample_episode import demo_options, play  # noqa: E402
from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M  # noqa: E402
from src.env.recorder import map_file  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402

# run id in web/public/data/runs/index.json → (policy, seed, tile, start hour): three of the demo fires of DEMO_TILES.
RUNS = {
    "chouf_01_r167c152k0_nearest_s13": ("nearest", 13, "chouf_01", 10.0),
    "akkar_01_r65c67k0_nearest_s8": ("nearest", 8, "akkar_01", 11.0),
    "bentael_01_r116c159k0_nearest_s7": ("nearest", 7, "bentael_01", 12.0),
}
STATES = ["UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"]
PUT_OUT = 6
PICK_SEED = 20261114  # the frames checked are drawn with this seed, so the check is repeatable


def reference(run_id: str, n_frames: int, pick: np.random.Generator) -> dict:
    """Play one demo episode and return the recorded classes and unit positions at `n_frames` random frames."""
    policy, seed, tile, hour = RUNS[run_id]
    split = tile_split(
        TileMap.load(MAPS_DIR / tile), load_config()
    )  # as scripts/make_sample_episode.py `record`
    env = WildfireEnv(record=True, policy_name=policy, split=split)
    play(env, policy, seed, demo_options(tile, hour))
    frames = env.recorder.to_dict()["frames"]
    fuel = np.asarray(map_file(env)["layers"]["fuel"])
    n = int(round(fuel.size**0.5))
    state = np.where(fuel < 0, STATES.index("NONFUEL"), STATES.index("UNBURNED")).astype(np.int8)
    put_out = np.zeros(fuel.size, dtype=bool)
    wanted = set(
        pick.choice(np.arange(1, len(frames)), size=min(n_frames, len(frames) - 1), replace=False).tolist()
    )
    out = {}
    for f, frame in enumerate(frames):
        for index, name in frame["fire"]:
            state[index] = STATES.index(name)
        for event in frame["events"]:
            if event["type"] == "extinguish":
                put_out[event["cell"]] = True
        if f in wanted:
            classes = np.where((state == STATES.index("BURNED")) & put_out, PUT_OUT, state)
            out[str(f)] = {
                "t": frame["t"],
                "classes": classes.tolist(),
                "units": [
                    {
                        "id": u["id"],
                        "x": u["x"],
                        "y": u["y"],
                        "status": u["status"],
                        "reason": u.get("reason"),
                    }
                    for u in frame["units"]
                ],
            }
    return {"n": n, "cell_m": CELL_SIZE_M, "n_frames": len(frames), "frames": out}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--frames", type=int, default=20)
    args = parser.parse_args()
    pick = np.random.default_rng(PICK_SEED)
    data = {"pick_seed": PICK_SEED, "runs": {run_id: reference(run_id, args.frames, pick) for run_id in RUNS}}
    Path(args.out).write_text(json.dumps(data), encoding="utf-8")
    for run_id, ref in data["runs"].items():
        print(run_id, "frames", ref["n_frames"], "checked", sorted(int(f) for f in ref["frames"]))


if __name__ == "__main__":
    main()
