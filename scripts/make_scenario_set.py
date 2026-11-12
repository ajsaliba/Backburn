"""Write the frozen evaluation sets as EXPLICIT scenarios (FIX_BRIEF Phase 5, team decision Q4).

    uv run python scripts/make_scenario_set.py --set test --seed 20261014   → configs/test_set.yaml
    uv run python scripts/make_scenario_set.py --set val  --seed 20261014   → configs/val_set.yaml

Why explicit: if the file only stored seeds, any later change to the scenario sampler would silently change
the test set. Each entry lists everything the env needs (tile, window, ignitions with start minute, wind,
wind shift, moisture, fleet, bases, delays, sim seed); `WildfireEnv.reset(seed=sim_seed, options={"spec": e})`
replays it exactly. Variation is always "none".

Test set  (60): Damour–Mechref + Horsh Ehden, 30 each: 20 one-fire + 10 two-fire, 5 with a wind shift,
                start hours rotating day / dusk / night, ~50 % of first ignitions within 1 km of a village or farm.
Val set   (60): 40 on Bentael + 10 each on Chouf and Akkar (training tiles; scenarios never used for training).
Like a final exam: nobody trains or tunes on the test set; tune and early-stop on the validation set.
A file marked `frozen: true` is never overwritten (the guard hook also blocks edits to it).
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M  # noqa: E402
from src.env.scenario import _sample_wind, _station_cell  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, refresh_fuel  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402

# Exactly one fire per map from Phase 6 on (D121, 2026-11-03): n_two_fire is 0. The frozen v1 sets (tag test-set-v1)
# were written with 10 + 10 (test) and 13 + 3 + 3 (val) two-fire scenarios and stay as they are until the freeze.
PLANS = {  # set → list of (tile, n_scenarios, n_two_fire, n_wind_shift)
    "test": [("damour_test", 30, 0, 5), ("horsh_ehden_test", 30, 0, 5)],
    "val": [("bentael_01", 40, 0, 7), ("chouf_01", 10, 0, 2), ("akkar_01", 10, 0, 2)],
}
HOURS = {"day": (7.0, 16.0), "dusk": (16.0, 19.5), "night": (19.5, 30.0)}  # night wraps past midnight


def ignition_masks(tile: TileMap, near_m: float, window_cells: int) -> tuple[np.ndarray, np.ndarray]:
    """(near, far) masks of burnable tile cells whose centred window_cells² window fits in the tile."""
    half, h = window_cells // 2, tile.shape[0]
    fits = np.zeros(tile.shape, dtype=bool)
    fits[half : h - half + 1, half : h - half + 1] = True
    farms = tile.value == 20.0  # value weight of farm cells (configs/tiles.yaml)
    villages = tile.landcover == 50  # WorldCover built-up
    asset = farms | villages  # cedar (50) is protected value but not a settlement
    dist_m = distance_transform_edt(~asset) * CELL_SIZE_M if asset.any() else np.full(tile.shape, np.inf)
    ok = tile.burnable & fits & ~asset  # start next to, not inside, the asset
    return ok & (dist_m <= near_m), ok & (dist_m > near_m)


def one_scenario(sid: str, tile: TileMap, two_fire: bool, shift: bool, hour_kind: str, near: bool,
                 cfg: dict, rng: np.random.Generator) -> dict:  # fmt: skip
    """Draw one explicit scenario entry."""
    near_mask, far_mask = ignition_masks(
        tile, cfg["scenario"]["ignition"]["near_value_radius_m"], cfg["scenario"]["window"]["cells"]
    )
    pool = near_mask if (near and near_mask.any()) or not far_mask.any() else far_mask
    cells = np.argwhere(pool)
    r, c = (int(v) for v in cells[rng.integers(len(cells))])
    n = cfg["scenario"]["window"]["cells"]
    half = n // 2
    ignitions = [[half, half, 0]]  # window coordinates: the window is centred on the first fire
    if two_fire:
        win = tile.crop(r - half, c - half, n)
        rows, cols = np.mgrid[0:n, 0:n]
        sep = cfg["scenario"]["ignition"]["min_separation_cells"]
        margin = cfg["scenario"]["ignition"]["border_margin_cells"]  # an escape needs ≥ 600 m of spread (v2)
        inside = np.minimum.reduce([rows, cols, n - 1 - rows, n - 1 - cols]) >= margin
        second = np.argwhere(win.burnable & inside & (np.maximum(abs(rows - half), abs(cols - half)) >= sep))
        r2, c2 = (int(v) for v in second[rng.integers(len(second))])
        ignitions.append([r2, c2, int(rng.choice([0, 10, 20]))])
    speed, wind_from, hot = _sample_wind(rng, cfg["scenario"]["wind"])
    if hot:
        moisture = cfg["scenario"]["wind"]["hot_dry_wind"]["moisture"]
    else:
        probs = cfg["scenario"]["moisture"]["probs"]
        moisture = str(rng.choice(list(probs), p=np.array(list(probs.values())) / sum(probs.values())))
    lo, hi = HOURS[hour_kind]
    wind_shift = None
    if shift:
        shift_cfg = cfg["scenario"]["wind"]["shift"]
        delta = float(rng.uniform(*shift_cfg["delta_deg"]) * rng.choice([-1, 1]))
        wind_shift = {
            "t_min": int(rng.integers(*shift_cfg["time_min"])),
            "speed": round(float(np.clip(speed + rng.normal(0, 2.0), 2.0, 12.0)), 2),
            "dir_deg": round(float((wind_from + delta) % 360), 1),
        }
    units = cfg["units"]
    station_rc = _station_cell(tile, (r, c), units["crew"]["station_min_cells"])
    if station_rc is not None:
        station = [round((station_rc[1] - (c - half) + 0.5) * CELL_SIZE_M, 1),
                   round((station_rc[0] - (r - half) + 0.5) * CELL_SIZE_M, 1)]  # fmt: skip
    else:
        b = np.radians(rng.uniform(0, 360))
        far = units["crew"]["offmap_station_km"] * 1000
        station = [round(half * 30 + 15 + far * np.sin(b), 1), round(half * 30 + 15 - far * np.cos(b), 1)]
    turnout = [
        int(rng.integers(units["helicopter" if n == "heli" else "crew"]["turnout_min"][0],
                         units["helicopter" if n == "heli" else "crew"]["turnout_min"][1] + 1))
        for n in ["heli", "heli", "crew", "crew", "drone", "drone"]  # the v1 sets: fleet 2 · 2 · 2 (below)
    ]  # fmt: skip
    return {
        "id": sid,
        "tile": tile.tile_id,
        "window_center": [r, c],
        "ignitions": ignitions,
        "start_hour": round(float(rng.uniform(lo, hi) % 24.0), 2),
        "wind": {"speed": round(float(speed), 2), "dir_deg": round(float(wind_from), 1)},
        "wind_shift": wind_shift,
        "moisture": moisture,
        "fleet": {"heli": 2, "crew": 2, "drone": 2},  # drones masked in v1
        "helibase": {
            "dist_km": round(float(rng.uniform(*units["helicopter"]["base_distance_km"])), 2),
            "bearing_deg": round(float(rng.uniform(0, 360)), 1),
        },  # fmt: skip
        "station": station,
        "alarm_delay_min": int(
            rng.integers(cfg["scenario"]["alarm_delay_min"][0], cfg["scenario"]["alarm_delay_min"][1] + 1)
        ),  # fmt: skip
        "turnout_min": turnout,
        "dip_distance_km": round(float(rng.uniform(*cfg["scenario"]["dip_site_distance_km"])), 2),
        "variation": "none",
        "near_asset": bool(near and near_mask.any()),
        "sim_seed": int(rng.integers(2**31 - 1)),
    }


def make_set(which: str, seed: int, cfg: dict) -> list[dict]:
    """All scenarios of one set, deterministic in (set, seed)."""
    out = []
    for t_index, (tile_id, n, n_two, n_shift) in enumerate(PLANS[which]):
        tile = TileMap.load(MAPS_DIR / tile_id)
        refresh_fuel(tile, cfg)
        rng = np.random.default_rng([seed, t_index, 0 if which == "test" else 1])
        two = set(rng.choice(n, size=n_two, replace=False).tolist())
        shifted = set(rng.choice(n, size=n_shift, replace=False).tolist())
        kinds = list(HOURS)
        for i in range(n):
            out.append(one_scenario(f"{which}_{tile_id}_{i:02d}", tile, i in two, i in shifted,
                                    kinds[i % 3], i % 2 == 0, cfg, rng))  # fmt: skip
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--set", choices=list(PLANS), required=True)
    parser.add_argument("--seed", type=int, default=20261014)
    args = parser.parse_args()
    path = ROOT / "configs" / f"{args.set}_set.yaml"
    if path.exists() and (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("frozen"):
        sys.exit(f"{path.name} is frozen — never regenerate it (make a new versioned set instead).")
    cfg = load_config()
    scenarios = make_set(args.set, args.seed, cfg)
    doc = {
        "frozen": True,
        "set": args.set,
        "version": 1,
        "created": dt.date.today().isoformat(),
        "generator": f"scripts/make_scenario_set.py --set {args.set} --seed {args.seed}",
        "note": "Explicit scenarios. Replay: WildfireEnv(split=...).reset(seed=e['sim_seed'], options={'spec': e}). "
        + ("NEVER train or tune on this set." if args.set == "test" else "Tuning / early stopping only."),
        "scenarios": scenarios,
    }
    header = f"# FROZEN {args.set} set v1 ({doc['created']}). Do not edit; the guard hook blocks changes.\n"
    path.write_text(
        header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8", newline="\n"
    )
    two = sum(len(s["ignitions"]) == 2 for s in scenarios)
    shift = sum(s["wind_shift"] is not None for s in scenarios)
    near = sum(s["near_asset"] for s in scenarios)
    print(
        f"wrote {path.name}: {len(scenarios)} scenarios · two-fire {two} · wind shift {shift} · near asset {near}"
    )


if __name__ == "__main__":
    main()
