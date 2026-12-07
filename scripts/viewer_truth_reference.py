"""Reference data for the viewer truth check (VIEWER_PLAN V1, web/scripts/truth-check.mjs).

    uv run python scripts/viewer_truth_reference.py <out.json> [--frames 20]

The truth check asks: does the viewer draw exactly what the simulator did? The viewer reads the committed demo
episodes in web/public/data/runs/. This script plays the SAME episodes again in memory (same tile, seed, start hour
and policy as scripts/make_sample_episode.py, true north; the synthetic direction checks as scripts/realism_audit.py)
and writes, for 20 random frames of each, what the simulator recorded: the state of every cell and every unit's
position. The check then compares the viewer's picture with it. Every run listed in web/public/data/runs/index.json is
checked (2026-11-16: it was three hand-picked "nearest" runs, so the do-nothing and synthetic files were never checked);
`--runs` picks some. CI runs it (.github/workflows/integration.yml, job viewer-truth). Runs recorded with a trained
model (index entry with `model`, e.g. `ppo:experiments/<run>/model`, D241) are skipped: their weights are not in git
(CLAUDE.md: checkpoints never go in git) and CI has no PyTorch, so they cannot be played again there.

So one comparison proves two things at once: the committed file equals a fresh run of the simulator, and the viewer
draws that file correctly. Nothing here changes the simulator; it only records.

Cell classes: 0 UNBURNED · 1 BURNING · 2 BURNED · 3 WET · 4 FIREBREAK · 5 NONFUEL · 6 PUT_OUT (a BURNED cell with an
`extinguish` event at or before that frame, D135).
"""

from __future__ import annotations

import argparse
import json
import re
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

INDEX = ROOT / "web" / "public" / "data" / "runs" / "index.json"


def all_runs() -> dict[str, tuple[str, int, str, float | None]]:
    """Every recorded run of the viewer's index → (policy, seed, tile, start hour); the tile is the map id without its
    window suffix (`chouf_01_r167c152k0` → `chouf_01`). Synthetic maps keep their id as the tile."""
    out = {}
    for e in json.loads(INDEX.read_text(encoding="utf-8")):
        # a trained model's run: its weights are not in git (D241), so it cannot be replayed here
        if e.get("model"):
            print(f"skipped {e['id']}: recorded with the trained model {e['model']} (not in git)")
            continue
        # a frozen validation fire (record_validation_replays.py, the 2026-12-07 demo replays): played from its spec,
        # not from tile + seed, so this tile + seed replay would be another fire
        if e.get("spec"):
            print(f"skipped {e['id']}: replays the frozen scenario {e['spec']} (not a tile + seed run)")
            continue
        tile = re.sub(r"_r\d+c\d+k\d+f?$", "", e["map"])
        out[e["id"]] = (e["policy"], int(e["seed"]), tile, e.get("start_hour"))
    return out
STATES = ["UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"]
PUT_OUT = 6
PICK_SEED = 20261114  # the frames checked are drawn with this seed, so the check is repeatable


def reference(run_id: str, n_frames: int, pick: np.random.Generator) -> dict:
    """Play one demo episode and return the recorded classes and unit positions at `n_frames` random frames."""
    policy, seed, tile, hour = all_runs()[run_id]
    if tile.startswith("synthetic"):
        from scripts.realism_audit import run_direction_case  # the synthetic direction checks (A1)

        env, _, _ = run_direction_case(tile)
    else:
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
    ignite = np.full(fuel.size, np.inf)  # first minute each cell burned (for the spread path, V6b)
    wanted = set(
        pick.choice(np.arange(1, len(frames)), size=min(n_frames, len(frames) - 1), replace=False).tolist()
    )
    out = {}
    for f, frame in enumerate(frames):
        for index, name in frame["fire"]:
            state[index] = STATES.index(name)
            if name in ("BURNING", "BURNED") and not np.isfinite(ignite[index]):
                ignite[index] = frame["t"]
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
    return {"n": n, "cell_m": CELL_SIZE_M, "n_frames": len(frames), "frames": out, "spread": _spread(ignite, n)}


def _spread(ignite: np.ndarray, n: int) -> dict | None:
    """The head of the fire each hour, from the recorded cells only (web/scripts/spread-check.mjs, V6b): the ignition
    (first cell to burn; the lowest index on a tie, as the viewer) and, every 60 minutes after it, the burned cell
    farthest from the ignition among the cells lit by then. Cell centres in episode metres (x east, y south)."""
    lit = np.isfinite(ignite)
    if not lit.any():
        return None
    start = float(ignite[lit].min())
    first = int(np.flatnonzero(ignite == start)[0])
    xs = (np.arange(n * n) % n + 0.5) * CELL_SIZE_M
    ys = (np.arange(n * n) // n + 0.5) * CELL_SIZE_M
    dist = np.hypot(xs - xs[first], ys - ys[first])
    heads = []
    for k in range(1, int((ignite[lit].max() - start) // 60) + 1):
        minute = start + 60 * k
        i = int(np.argmax(np.where(ignite <= minute, dist, -1.0)))
        heads.append({"minute": minute, "x": float(xs[i]), "y": float(ys[i]), "dist_m": float(dist[i])})
    return {"origin": {"x": float(xs[first]), "y": float(ys[first]), "minute": start}, "heads": heads}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--frames", type=int, default=20)
    parser.add_argument("--runs", nargs="*", help="run ids (default: every run in web/public/data/runs/index.json)")
    args = parser.parse_args()
    pick = np.random.default_rng(PICK_SEED)
    runs = args.runs or list(all_runs())
    data = {"pick_seed": PICK_SEED, "runs": {run_id: reference(run_id, args.frames, pick) for run_id in runs}}
    Path(args.out).write_text(json.dumps(data), encoding="utf-8")
    for run_id, ref in data["runs"].items():
        print(run_id, "frames", ref["n_frames"], "checked", sorted(int(f) for f in ref["frames"]))


if __name__ == "__main__":
    main()
