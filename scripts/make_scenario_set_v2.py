"""Write the Phase 5 evaluation sets val-v2 and test-v2 from the frozen v1 sets (D218).

    uv run python scripts/make_scenario_set_v2.py      → configs/val_v2_set.yaml, configs/test_v2_set.yaml

Why: the frozen v1 sets (tag test-set-v1) stay as the "hard" sets (winds up to 12 m/s = 43 km/h, a hot-dry easterly,
wind shifts, two-fire scenarios). Phase 5 trains on easy → medium days (mean wind ≤ 20 km/h incl. the drift, no
single shift, one fire per map), so it needs sets of the same kind to measure progress on. Each v2 scenario is its v1
scenario (same id + "_v2", tile, window, first ignition, start hour, fleet, bases, delays, sim seed) with:
  - one fire (the second ignition of a v1 two-fire scenario is dropped, D121);
  - a new mean wind speed, uniform in scenario.wind.speed_mps (0.8–4.44 m/s; × the drift cap 1.25 ≤ 20 km/h), drawn
    from a fixed seed; the direction is kept;
  - no single wind shift (the drift of configs/scenario.yaml replaces it);
  - "average days": very_dry becomes dry (dry and moderate kept).
The v1 files are only READ. A written file is `frozen: true`; this script refuses to overwrite a frozen file, and the
guard hook blocks edits to it. Nobody evaluates on test-v2 until the final report.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402

SEED = 20261124
MOISTURE_V2 = {"very_dry": "dry", "dry": "dry", "moderate": "moderate"}


def derive(v1: dict, name: str, speed_range: list[float], seed: int) -> dict:
    """The v2 set of one v1 set (see the module docstring)."""
    rng = np.random.default_rng([seed, 0 if name == "val" else 1])
    out = []
    for spec in v1["scenarios"]:
        e = dict(spec)
        e["id"] = f"{spec['id']}_v2"
        first = spec["ignitions"][0]
        e["ignitions"] = [[int(first[0]), int(first[1]), 0]]
        e["wind"] = {"speed": round(float(rng.uniform(*speed_range)), 2), "dir_deg": spec["wind"]["dir_deg"]}
        e["wind_shift"] = None
        e["moisture"] = MOISTURE_V2[spec["moisture"]]
        out.append(e)
    return {
        "frozen": True,
        "set": f"{name}_v2",
        "version": 2,
        "created": dt.date.today().isoformat(),
        "generator": f"scripts/make_scenario_set_v2.py --seed {seed} (from configs/{name}_set.yaml v1)",
        "note": (
            "Phase 5 'average days' set (D218): v1 scenarios with one fire, mean wind in "
            f"{speed_range} m/s, no single shift, very_dry → dry. Replay: WildfireEnv(split=...).reset("
            "seed=e['sim_seed'], options={'spec': e})."
            + (
                " Tuning / early stopping only."
                if name == "val"
                else " FINAL REPORT ONLY: never train or tune on it."
            )
        ),
        "scenarios": out,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    speed_range = load_config()["scenario"]["wind"]["speed_mps"]
    for name in ("val", "test"):
        target = ROOT / "configs" / f"{name}_v2_set.yaml"
        if target.exists() and (yaml.safe_load(target.read_text(encoding="utf-8")) or {}).get("frozen"):
            print(f"{target.name} is frozen: not overwritten")
            continue
        v1 = yaml.safe_load((ROOT / "configs" / f"{name}_set.yaml").read_text(encoding="utf-8"))
        data = derive(v1, name, speed_range, args.seed)
        header = (
            f"# FROZEN {name}-v2 set ({data['created']}, D218). Do not edit; the guard hook blocks changes.\n"
        )
        target.write_text(
            header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        print(f"wrote {target.name}: {len(data['scenarios'])} scenarios")


if __name__ == "__main__":
    main()
