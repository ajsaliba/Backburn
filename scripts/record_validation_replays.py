"""Record frozen VALIDATION scenarios for the viewer, with any policy spec (a trained model or a rule), side by side.

    cd <worktree at the model's training commit>      # the episode is played by the code the model was trained on
    <repo>/.venv/Scripts/python <repo>/scripts/record_validation_replays.py --set val_v2 --hour 9 \
        --scenarios val_bentael_01_00_v2 ... --policies nearest "ppo_seed1=ppo:<abs path>/model.zip" --web <repo>/web

Why not `make_sample_episode.py`: that script draws a fire from a seed and takes registered names only; the training
validation compares a model and a rule on the SAME frozen fire. Each scenario keeps its spec (tile, ignition, wind,
fleet, sim_seed; `variation: none` = true north, D171); only the start hour is set (`--hour`, default 9 = 09:00) so
the helicopters fly and the light matches the other demos. Test sets are refused (the viewer never shows them).

Writes `<web>/public/data/runs/<scenario>_<label>.json.gz` + the map file through CHRONICLE (`save_recording`) and adds
/ replaces the entries in `runs/index.json` (same shape as make_sample_episode.py).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))  # the trained-on code

import numpy as np  # noqa: E402

import src  # noqa: E402
from src.config import load_config  # noqa: E402
from src.env.recorder import save_recording  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.policies import get_policy  # noqa: E402


def record(spec: dict, label: str, pspec: str, out: Path) -> dict:
    """Play one spec with one policy (recorded) and save it; return the index entry."""
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    env = WildfireEnv(record=True, policy_name=label, split=split, map_source="tiles")
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    policy, rng = get_policy(pspec), np.random.default_rng(spec["sim_seed"])
    done, total, info = False, 0.0, {}
    while not done:
        obs, r, te, tr, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        total += r
        done = te or tr
    run_id = f"{spec['id']}_{label}"
    save_recording(env, out, run_id)
    entry = {
        "id": run_id, "map": env.window.tile_id, "policy": label, "seed": spec["sim_seed"], "split": split,
        "start_hour": env.scenario.start_hour, "sim_version": info["sim_version"],
        "metrics": {"burned_ha": round(info["burned_ha"], 2), "value_lost": round(info["value_lost"], 1),
                    "water_used_L": round(info["water_used_L"]), "flight_min": round(info["flight_min"]),
                    "crews_caught": info["crews_caught"], "fire_out": info["fire_out"], "return": round(total, 3),
                    "minutes": env.t},
    }  # fmt: skip
    print(f"{run_id}: {entry['metrics']}", flush=True)
    return entry


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", default="val_v2", choices=["val", "val_v2"])
    ap.add_argument("--scenarios", nargs="+", required=True)
    ap.add_argument("--policies", nargs="+", required=True, help="name | label=loader:path")
    ap.add_argument("--hour", type=float, default=9.0)
    ap.add_argument("--web", type=Path, required=True, help="the viewer folder (web/) to write into")
    args = ap.parse_args()
    assert Path(src.__file__).resolve().is_relative_to(ROOT.resolve()), f"src imported from {src.__file__}"
    specs = {s["id"]: s for s in load_set(args.set)}
    out = args.web / "public" / "data"
    index_path = out / "runs" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    for sid in args.scenarios:
        spec = {**specs[sid], "start_hour": args.hour}
        for p in args.policies:
            label, pspec = p.split("=", 1) if "=" in p else (p, p)
            entry = record(spec, label, pspec, out)
            index = [e for e in index if e["id"] != entry["id"]] + [entry]
    index_path.write_text(json.dumps(index, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
