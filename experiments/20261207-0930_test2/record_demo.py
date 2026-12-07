"""Demo replays (2026-12-07): do-nothing, nearest, lab PPO best, U1b and L1 on 4 val-v2 fires, true north, 09:00.
Never test fires. Run ids are <scenario>_<policy>_demo1207, so a sorted list groups them by fire.

    uv run python experiments/20261207-0930_test2/record_demo.py --out dist/demo_replays_2026-12-07

Fires (chosen on val-v2 for L1 vs nearest, NEXT_STEPS.md §3): big win val_akkar_01_06_v2 · clear win
val_bentael_01_03_v2 · tie val_chouf_01_09_v2 · honest loss val_bentael_01_28_v2. Start hour 09:00 changes the fire,
so outcomes differ from the val-v2 numbers: every replay's own outcome goes into index.json.

Writes into a NEW folder (never into web/, whose runs/index.json already holds other replays of some of these fires):
<out>/runs/<scenario>_<label>.json.gz + map files through CHRONICLE's public save_recording, and <out>/runs/index.json
(same entry shape as scripts/record_validation_replays.py). L1 is played by the lookahead code of
experiments/20261206-2005_longrun/lookahead_v.py (defaults = L1), in this process, on a recording env.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

FIRES = ["val_akkar_01_06_v2", "val_bentael_01_03_v2", "val_chouf_01_09_v2", "val_bentael_01_28_v2"]
R1 = ROOT / "experiments" / "20261205-1818_finetune_R1" / "model.zip"
U1B = "experiments/20261206-2145_unitnet_U1b_imitation/model.zip"
LAB_PPO = "experiments/20261125-1532_commander/checkpoints/full_3366240_steps.zip"
RUN = ROOT / "experiments" / "20261125-1532_commander"
# New names (team note 2026-12-07): when copied into web/ later these never overwrite an existing replay.
SUFFIX = "_demo1207"


def _lookahead_module():
    spec = importlib.util.spec_from_file_location("lookahead_v", ROOT / "experiments/20261206-2005_longrun/lookahead_v.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _entry(env, label: str, spec: dict, split: str, info: dict, total: float, extra: dict | None = None) -> dict:
    run_id = f"{spec['id']}_{label}"
    e = {"id": run_id, "map": env.window.tile_id, "policy": label, "seed": spec["sim_seed"], "split": split,
         "start_hour": env.scenario.start_hour, "sim_version": info["sim_version"],
         "metrics": {"burned_ha": round(info["burned_ha"], 2), "value_lost": round(info["value_lost"], 1),
                     "water_used_L": round(info["water_used_L"]), "flight_min": round(info["flight_min"]),
                     "crews_caught": info["crews_caught"], "fire_out": info["fire_out"],
                     "escaped": bool(info.get("escaped", False)), "return": round(total, 3), "minutes": env.t},
         **(extra or {})}  # fmt: skip
    print(f"{run_id}: {e['metrics']}", flush=True)
    return e


def record_l1(spec: dict, out: Path, la) -> dict:
    """Play one spec with L1 on a recording env (same scoring as the val-v2 run) and save it."""
    from src.config import load_config
    from src.contract import GAMMA
    from src.env.recorder import save_recording
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    env = WildfireEnv(record=True, policy_name=f"L1{SUFFIX}", split=split, map_source="tiles")
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    cands, k, total, done, info, chosen = la._W["candidates"], 0, 0.0, False, {}, []
    while not done:
        seed = int(spec["sim_seed"]) * 1000 + k
        scored = {n: la._score(env, obs, n, seed, GAMMA) for n in cands}
        best = max(cands, key=lambda n: (scored[n][0], -cands.index(n)))
        chosen.append(best)
        obs, r, te, tr, info = env.step(scored[best][1])
        total, k, done = total + r, k + 1, te or tr
    save_recording(env, out, f"{spec['id']}_L1{SUFFIX}")
    share = {n: round(chosen.count(n) / len(chosen), 3) for n in cands}
    return _entry(env, f"L1{SUFFIX}", spec, split, info, total, {"lookahead_chosen_share": share})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--hour", type=float, default=9.0)
    args = ap.parse_args()
    from scripts.record_validation_replays import record
    from src.eval.run_set import load_set

    out = args.out if args.out.is_absolute() else ROOT / args.out
    (out / "runs").mkdir(parents=True, exist_ok=False)
    la = _lookahead_module()
    opts = {"actor": str(R1), "critics": [str(R1)], "horizon": 2, "extra_rules": [], "samples": 1}
    la._init(opts, json.loads((RUN / "reward_scale.json").read_text())["reward_scale"])
    specs = {s["id"]: s for s in load_set("val_v2")}
    index = []
    for sid in FIRES:
        spec = {**specs[sid], "start_hour": args.hour}
        index.append(record(spec, f"do_nothing{SUFFIX}", "do_nothing", out))
        index.append(record(spec, f"nearest{SUFFIX}", "nearest", out))
        index.append(record(spec, f"lab_ppo{SUFFIX}", f"ppo:{LAB_PPO}", out))
        index.append(record(spec, f"U1b{SUFFIX}", f"ppo:{U1B}", out))
        index.append(record_l1(spec, out, la))
        (out / "runs" / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps([[e["id"], e["metrics"]["return"], e["metrics"]["burned_ha"]] for e in index], indent=0))


if __name__ == "__main__":
    main()
