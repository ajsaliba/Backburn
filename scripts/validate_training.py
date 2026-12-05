"""Validate trained COMMANDER models next to the baselines on a frozen set: returns, reward terms, outcomes and behaviour.

    # run from a checkout (or git worktree) of the code the model was TRAINED on, with this file's path:
    cd <worktree at the run's commit>
    <repo>/.venv/Scripts/python <repo>/scripts/validate_training.py --set val_v2 --workers 8 \
        --out <repo>/experiments/<stamp>_validation_val_v2 \
        --policies do_nothing random nearest line_ahead mdp:experiments/<mdp>/mdp_q.json ppo=<abs path to model.zip>

Why a separate script (not `src.eval.run_set`): the training validation needs, per episode, the sum of each reward term,
and common-sense behaviour numbers a firefighter would look at, which run_set does not keep:
- order changes (share of present units whose order changed at a decision), units at work per decision, idle share;
- every helicopter drop classified against the fire AT THE MINUTE OF THE DROP, rebuilt from the recorded cell changes
  (CHRONICLE frames): `on` = a burning cell within 1 cell of where it landed; `ahead` = unburned fuel, burning within
  5 cells (150 m, 🔴 a choice of this script); `behind` = landed on burned/ash with nothing burning within 1 cell;
  `far` = none of these (nothing burning within 5 cells);
- orders: share of fire-fighting orders whose sector centre lies on the downwind (head) side of the burning cells'
  centroid, and the mean distance from the order's sector centre to the nearest burning cell;
- every crew caught: unit, its last reason before (from the recorded frame), its order, the wind, the minute.
Everything comes through public interfaces (WildfireEnv(record=True), get_policy, the frozen set files); `src` is
imported from the CURRENT directory, so the model is scored with the code it was trained on (checked and printed).
Test sets are refused unless `--final` is given (CLAUDE.md rule 2).

Output (`--out`): episodes.csv (one row per policy × scenario), caught.csv, summary.json, config.yaml, commit.txt,
seed.txt, sim.txt. Paired differences and plots: `scripts/validation_report.py`.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))  # the trained-on code, not this file's checkout

import numpy as np  # noqa: E402
import yaml  # noqa: E402

import src  # noqa: E402
from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M, CELL_STATE_NAMES, CellState, sector_center_m  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import contained_rule, load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402
from src.policies import get_policy  # noqa: E402

TEST_SETS = {"test", "test_v2"}
NEAR_CELLS = 5  # 🔴 "ahead of the front" = burning within 5 cells (150 m) of the landing cell
STAGE_WIND = [
    (2.22, "calm"),
    (3.33, "windy"),
    (99.0, "full"),
]  # training stage wind caps (m/s, configs/training.yaml)
STATE_OF = {name: i for i, name in enumerate(CELL_STATE_NAMES)}
FIGHTERS = {"heli", "engine", "handcrew"}
_ENVS: dict[str, WildfireEnv] = {}
_POLICIES: dict[str, object] = {}


def _policy(name: str, spec: str):
    """`name=loader:path` or a registered name; loaded once per worker."""
    if name not in _POLICIES:
        _POLICIES[name] = get_policy(spec)
    return _POLICIES[name]


def _near_burning(burning: np.ndarray, r: int, c: int, k: int) -> bool:
    h, w = burning.shape
    return bool(burning[max(r - k, 0) : min(r + k + 1, h), max(c - k, 0) : min(c + k + 1, w)].any())


def _classify_drop(state: np.ndarray, x: float, y: float) -> str:
    """on / ahead / behind / far for a drop landing at (x, y) m, given the cell states just before that minute.

    behind = the landing cell is ash (BURNED) and nothing burns within 1 cell; ahead = fuel (unburned or already wet)
    with flames within NEAR_CELLS; far = nothing burning within NEAR_CELLS. Re-wetting an already wet cell is counted
    separately by the caller (`drops_rewet`)."""
    n = state.shape[0]
    r, c = min(max(int(y // CELL_SIZE_M), 0), n - 1), min(max(int(x // CELL_SIZE_M), 0), n - 1)
    if _near_burning(state == CellState.BURNING, r, c, 1):
        return "on"
    if state[r, c] == CellState.BURNED:
        return "behind"
    if _near_burning(state == CellState.BURNING, r, c, NEAR_CELLS):
        return "ahead"
    return "far"


def _is_wet(state: np.ndarray, x: float, y: float) -> bool:
    n = state.shape[0]
    return bool(
        state[min(max(int(y // CELL_SIZE_M), 0), n - 1), min(max(int(x // CELL_SIZE_M), 0), n - 1)]
        == CellState.WET
    )


def _order_geometry(env: WildfireEnv, info: dict) -> tuple[int, int, list[float]]:
    """(fighting orders on the head side, fighting orders counted, distances to fire in m) for the current orders."""
    burning = np.argwhere(env.fire.state == CellState.BURNING)
    if not len(burning):
        return 0, 0, []
    cy, cx = (burning.mean(axis=0) + 0.5) * CELL_SIZE_M
    to = np.radians(env.wind_from + 180.0)
    east, south = np.sin(to), -np.cos(to)  # y grows south
    bxy = (burning[:, ::-1] + 0.5) * CELL_SIZE_M
    head = counted = 0
    dists = []
    for u in info["units"]:
        if u["type"] not in FIGHTERS or not u.get("available", True) or u["status"] == "caught":
            continue
        if u["order"][1] in ("REFILL", "RETREAT", "HOLD", "RETURN"):
            continue
        ox, oy = sector_center_m(int(u["order"][0]), env.n_cells)
        counted += 1
        head += int((ox - cx) * east + (oy - cy) * south > 0)
        dists.append(float(np.sqrt(((bxy - (ox, oy)) ** 2).sum(axis=1)).min()))
    return head, counted, dists


def play(env: WildfireEnv, policy, spec: dict, name: str) -> tuple[dict, list[dict]]:
    """One recorded episode → (metric row, crews caught)."""
    rng = np.random.default_rng(spec["sim_seed"])
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    state = env.fire.state.copy()  # = the state after frame 0
    frames = env.recorder.frames if env.recorder is not None else []  # light mode: no recording
    seen = len(frames)
    total, terms, done = 0.0, {}, False
    burned = [(0, 0.0)]
    changes = present = working = idle = decisions = head = counted = 0
    dists: list[float] = []
    drops = {"on": 0, "ahead": 0, "behind": 0, "far": 0}
    sprays = rewet = 0
    caught: list[dict] = []
    last_reason: dict[str, str] = {}
    first_work = None
    while not done:
        obs, reward, terminated, truncated, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        total += reward
        decisions += 1
        for k, v in info["reward_terms"].items():
            terms[k] = terms.get(k, 0.0) + float(v)
        done = terminated or truncated
        burned.append((env.t, float(info["burned_ha"])))
        entries = (info.get("decision") or {}).get("units", [])
        present += len(entries)
        changes += sum(e["new_order"] for e in entries)
        avail = [u for u in info["units"] if u.get("available", True) and u["status"] != "caught"]
        working += sum(u["status"] in ("working", "traveling", "refilling", "refueling") for u in avail)
        idle += sum(u["status"] == "idle" for u in avail)
        h, cnt, dd = _order_geometry(env, info)
        head, counted = head + h, counted + cnt
        dists += dd
        for frame in frames[seen:]:  # the minutes of this decision, in order
            for ev in frame["events"]:
                if ev["type"] == "drop":
                    drops[_classify_drop(state, ev["x"], ev["y"])] += 1
                    rewet += _is_wet(state, ev["x"], ev["y"])
                elif ev["type"] == "spray":
                    sprays += 1
                elif ev["type"] == "caught":
                    caught.append({"policy": name, "scenario": spec["id"], "t_min": frame["t"], "unit": ev["unit"],
                                   "reason_before": last_reason.get(ev["unit"]), "wind_mps": frame["wind"]["speed"]})  # fmt: skip
            flat = state.ravel()
            for idx, st in frame["fire"]:
                flat[idx] = STATE_OF[st]
            for u in frame["units"]:
                if u.get("reason") != "caught":
                    last_reason[u["id"]] = u.get("reason")
        seen = len(frames)
        if first_work is None and (float(info.get("water_used_L") or 0) > 0 or any(
            u["status"] == "working" and u["type"] in FIGHTERS for u in info["units"])):  # fmt: skip
            first_work = env.t
    frames.clear()  # memory: the frames are not kept
    rule = contained_rule()
    hour_ago = max((ha for t, ha in burned if t <= env.t - 60), default=0.0)
    growth = burned[-1][1] - hour_ago
    wind = float(spec["wind"]["speed"])
    row = {
        "policy": name, "scenario": spec["id"], "tile": spec["tile"], "tile_family": spec["tile"].rsplit("_", 1)[0],
        "tile_split": None, "wind_mps": wind, "wind_bin": "<6" if wind < 6 else ">=6",
        "stage_bin": next(s for cap, s in STAGE_WIND if wind <= cap), "moisture": spec.get("moisture"),
        "near_asset": spec.get("near_asset"), "ignitions": len(spec.get("ignitions", [])),
        "episode_return": total, **{f"term_{k}": v for k, v in terms.items()},
        "value_lost": float(info["value_lost"]), "burned_ha": float(info["burned_ha"]),
        "escaped": bool(info["escaped"]), "fire_out": bool(info["fire_out"]),
        "contained": bool(not info["escaped"] and (info["fire_out"] or growth <= rule["contained_growth_ha"])),
        "crews_caught": int(info["crews_caught"]), "flight_min": float(info["flight_min"]),
        "water_used_L": float(info["water_used_L"]), "minutes": int(env.t), "decisions": decisions,
        "first_work_min": first_work,
        "order_change_share": changes / max(present, 1), "units_at_work_per_decision": working / decisions,
        "idle_share": idle / max(working + idle, 1), "head_side_share": head / counted if counted else None,
        "order_dist_to_fire_m": float(np.mean(dists)) if dists else None,
        **{f"drops_{k}": v for k, v in drops.items()}, "drops": sum(drops.values()), "drops_rewet": rewet, "sprays": sprays,
    }  # fmt: skip
    return row, caught


def run_spec(task: tuple[dict, list[tuple[str, str]], bool]) -> tuple[list[dict], list[dict]]:
    """Worker: every policy on one scenario."""
    spec, policies, light = task
    cfg = load_config()
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
    if split not in _ENVS:
        _ENVS[split] = WildfireEnv(split=split, map_source="tiles", record=not light)
    env = _ENVS[split]
    rows, caught = [], []
    for name, pspec in policies:
        row, c = play(env, _policy(name, pspec), spec, name)
        row["tile_split"] = split
        rows.append(row)
        caught += c
    return rows, caught


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", required=True, choices=["val", "val_v2", "test", "test_v2"])
    ap.add_argument("--policies", nargs="+", required=True, help="name | loader:path | label=loader:path")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--final", action="store_true", help="required for a test set (final evaluation, once)")
    ap.add_argument(
        "--light", action="store_true", help="no recording: no drop / spray / caught details (faster sweeps)"
    )
    args = ap.parse_args()
    if args.set in TEST_SETS and not args.final:
        sys.exit(
            f"--set {args.set} is a frozen TEST set: only with --final, once, after the model is chosen on val"
        )
    assert Path(src.__file__).resolve().is_relative_to(ROOT.resolve()), (
        f"src imported from {src.__file__}, not {ROOT}"
    )
    commit = _git("rev-parse", "HEAD")
    dirty = _git("status", "--porcelain", "--", "src", "configs")
    print(
        f"code: {ROOT} @ {commit[:8]}{' +dirty' if dirty else ''} (src from {Path(src.__file__).parent})",
        flush=True,
    )
    policies = [tuple(p.split("=", 1)) if "=" in p else (p, p) for p in args.policies]
    specs = load_set(args.set)[: args.limit]
    args.out.mkdir(parents=True, exist_ok=False)
    cfg = load_config()
    (args.out / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    (args.out / "commit.txt").write_text(f"{commit}{' +dirty' if dirty else ''}\n", encoding="utf-8")
    (args.out / "seed.txt").write_text("per scenario: sim_seed of the frozen set\n", encoding="utf-8")
    (args.out / "sim.txt").write_text(f"sim_version: {cfg['sim']['sim_version']}\n", encoding="utf-8")
    (args.out / "policies.json").write_text(json.dumps(dict(policies), indent=1), encoding="utf-8")
    start, rows, caught = time.time(), [], []
    single_threaded_workers()
    with Pool(args.workers) as pool:
        for i, (r, c) in enumerate(
            pool.imap_unordered(run_spec, [(s, policies, args.light) for s in specs]), 1
        ):
            rows += r
            caught += c
            if i % 5 == 0 or i == len(specs):
                print(f"  {i}/{len(specs)} scenarios, {time.time() - start:.0f} s", flush=True)
    order = {s["id"]: i for i, s in enumerate(specs)}
    rows.sort(key=lambda r: (order[r["scenario"]], [p for p, _ in policies].index(r["policy"])))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(args.out / "episodes.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    with open(args.out / "caught.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh, fieldnames=["policy", "scenario", "t_min", "unit", "reason_before", "wind_mps"]
        )
        w.writeheader()
        w.writerows(caught)
    summary = {
        p: {"n": sum(r["policy"] == p for r in rows),
            "return": float(np.mean([r["episode_return"] for r in rows if r["policy"] == p]))}
        for p, _ in policies
    }  # fmt: skip
    (args.out / "summary.json").write_text(json.dumps({"set": args.set, "commit": commit, "seconds": round(
        time.time() - start), "machine": os.environ.get("COMPUTERNAME"), "policies": summary}, indent=1), encoding="utf-8")  # fmt: skip
    for p, s in summary.items():
        print(f"{p:>24}: {s['return']:+.3f} (n {s['n']})")


if __name__ == "__main__":
    main()
