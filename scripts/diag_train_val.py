"""Why do training fires escape more than validation fires? (acceptance row "train mix ≈ val")

Reads an acceptance run (its do-nothing outcomes for the 60 validation fires and the 60 sampled training fires) and
puts each fire's inputs next to its outcome: tile, wind speed, moisture, burnable share of the window, start hour,
alarm delay, second fire, wind shift. Nothing is replayed except env.reset (to read the sampled training scenario).

    uv run python scripts/diag_train_val.py experiments/<stamp>_acceptance_W192
    → experiments/<stamp>_diag_train_val/results.json + printed tables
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
from src.env.scenario import scenario_from_spec  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402


def features(scenario, window: TileMap) -> dict:
    """The scenario inputs that plausibly decide whether a do-nothing fire reaches the border in 6 h."""
    return {
        "wind_mps": float(scenario.wind_speed_mps),
        "moisture": scenario.moisture,
        "burnable": float(window.burnable.mean()),
        "start_hour": float(scenario.start_hour),
        "alarm_min": float(scenario.alarm_delay_min),
        "second_fire": len(scenario.ignitions) > 1,
        "wind_shift": scenario.wind_shift is not None,
    }


def summary(rows: list[dict]) -> dict:
    """Escape rate and input averages of a group of fires."""
    if not rows:
        return {"n": 0}
    out = {"n": len(rows), "escape": float(np.mean([r["escaped"] for r in rows]))}
    for k in ("wind_mps", "burnable", "alarm_min"):
        out[k] = float(np.mean([r[k] for r in rows]))
    for m in ("very_dry", "dry", "moderate"):
        out[m] = float(np.mean([r["moisture"] == m for r in rows]))
    out["second_fire"] = float(np.mean([r["second_fire"] for r in rows]))
    out["day_07_16"] = float(np.mean([7 <= r["start_hour"] < 16 for r in rows]))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("acceptance_dir", type=Path)
    args = parser.parse_args()
    res = json.loads((args.acceptance_dir / "results.json").read_text(encoding="utf-8"))
    window = int(res["window"])
    ov = {"scenario": {"window": {"cells": window}}}
    cfg = load_config(ov)

    specs = {s["id"]: s for s in load_set("val")}
    val = []
    for ep in res["episodes"]["val"]:
        if ep["policy"] != "do_nothing":
            continue
        spec = specs[ep["scenario"]]
        scenario, win = scenario_from_spec(spec, cfg)
        val.append({"tile": spec["tile"], "escaped": ep["escaped"], **features(scenario, win)})
    env = WildfireEnv(split="train", config_overrides=ov)
    train = []
    for ep in res["episodes"]["train"]:
        env.reset(seed=int(ep["seed"]))
        tile = env.scenario.tile_id
        train.append({"tile": tile, "escaped": ep["escaped"], **features(env.scenario, env.window)})

    groups = {"val (all)": val, "train (all)": train}
    for t in sorted({r["tile"] for r in val}):
        groups[f"val on {t} ({tile_split(TileMap.load(MAPS_DIR / t), cfg)} tile)"] = [
            r for r in val if r["tile"] == t
        ]
    groups["train on bank tiles"] = [r for r in train if r["tile"].startswith("bank")]
    groups["train on chouf_01 / akkar_01"] = [r for r in train if not r["tile"].startswith("bank")]
    for name, rows in [("val", val), ("train", train)]:
        for lo, hi in [(0, 4), (4, 7), (7, 99)]:
            groups[f"{name}, wind {lo}–{hi} m/s"] = [r for r in rows if lo <= r["wind_mps"] < hi]
        for m in ("very_dry", "dry", "moderate"):
            groups[f"{name}, {m}"] = [r for r in rows if r["moisture"] == m]
    table = {k: summary(v) for k, v in groups.items()}
    cols = [
        "n",
        "escape",
        "wind_mps",
        "burnable",
        "very_dry",
        "dry",
        "moderate",
        "alarm_min",
        "second_fire",
        "day_07_16",
    ]
    print("| group | " + " | ".join(cols) + " |")
    print("|---" * (len(cols) + 1) + "|")
    for name, s in table.items():
        cells = [
            f"{s.get(c, float('nan')):.2f}" if isinstance(s.get(c), float) else str(s.get(c, ""))
            for c in cols
        ]
        print(f"| {name} | " + " | ".join(cells) + " |")

    from src.experiments import new_run_dir

    run_dir = new_run_dir("diag_train_val", cfg, seed=0)
    out = {"acceptance_dir": str(args.acceptance_dir), "groups": table, "val": val, "train": train}
    (run_dir / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
