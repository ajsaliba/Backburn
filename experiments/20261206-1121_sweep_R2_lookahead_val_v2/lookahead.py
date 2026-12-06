"""Sweep: the Phase 3.1 lookahead (copied unchanged from experiments/20261205-1359_phase3_lookahead_val_v2/) with a
--model option, so the PPO candidates AND the critic V come from a fine-tuned run (default: full_3366240).

Phase 3.1: one-step lookahead commander, scored on a frozen validation set (never test).

At every decision of a real episode:
  1. each candidate proposes its order for now: PPO best deterministic, PPO best sampled (one torch-seeded sample),
     nearest, line_ahead;
  2. for each candidate, a CLONE of the env (copy.deepcopy, the read-only tiles/config/ROS table shared) plays that
     order, then the same candidate's next order: two decision intervals (10 sim-minutes);
  3. score = r1 + γ·r2 + γ²·V(s2), V = the full_3366240 critic divided by the run's reward scale (back to env units),
     V = 0 when the clone's episode ended (the real episode return also stops there);
  4. the real env executes the first order of the best-scoring candidate (ties: the first in the list above).
The env clone steps bit-identically (clone_test.py), so the chosen order's first interval is exactly what happens.

    cd <repo> && .venv/Scripts/python lookahead.py --out experiments/<stamp>_phase3_lookahead --workers 8

Output: episodes.csv (validate_training's row + chosen counts + seconds), choices.csv (per decision: scores, choice),
summary.json. Light mode (no recording): clones are cheap and drop/spray details are not needed here.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

RUN = ROOT / "experiments" / "20261125-1532_commander"
MODEL = RUN / "checkpoints" / "full_3366240_steps.zip"
CANDIDATES = ("ppo_det", "ppo_sample", "nearest", "line_ahead")
_W: dict = {}


def _shared_memo(env) -> dict:
    """Read-only objects shared between the env and its clones (never written during an episode)."""
    return {id(getattr(env, n)): getattr(env, n) for n in ("tiles", "cfg", "table", "static") if hasattr(env, n)}


def _init(model_path: str, scale: float) -> None:
    import torch
    from sb3_contrib import MaskablePPO

    from src.parallel import single_threaded_workers
    from src.policies import get_policy

    single_threaded_workers()
    torch.set_num_threads(1)
    _W["model"] = MaskablePPO.load(model_path, device="cpu")
    _W["scale"] = scale
    _W["rules"] = {n: get_policy(n) for n in ("nearest", "line_ahead")}
    _W["envs"] = {}


def _value(obs: dict) -> float:
    import torch

    m = _W["model"]
    with torch.no_grad():
        return float(m.policy.predict_values(m.policy.obs_to_tensor(obs)[0]).item()) / _W["scale"]


def _act(name: str, obs: dict, mask: np.ndarray, fleet, rng, seed: int) -> np.ndarray:
    import torch

    if name in _W["rules"]:
        return _W["rules"][name](obs, mask, fleet, rng)
    if name == "ppo_sample":
        torch.manual_seed(seed)
    a, _ = _W["model"].predict(obs, action_masks=mask, deterministic=(name == "ppo_det"))
    return np.asarray(a, dtype=np.int64)


def _score(env, obs: dict, name: str, seed: int, gamma: float) -> tuple[float, np.ndarray]:
    """Two decision intervals of candidate `name` on a clone; returns (score, its first order)."""
    twin = copy.deepcopy(env, _shared_memo(env))
    rng = np.random.default_rng(seed)
    first = _act(name, obs, twin.action_masks(), twin.fleet, rng, seed)
    o, r1, te, tr, _ = twin.step(first)
    if te or tr:
        return float(r1), first
    a2 = _act(name, o, twin.action_masks(), twin.fleet, rng, seed + 1)
    o2, r2, te, tr, _ = twin.step(a2)
    tail = 0.0 if (te or tr) else _value(o2)
    return float(r1 + gamma * r2 + gamma * gamma * tail), first


def _lookahead_policy(env, spec: dict, log: list, gamma: float):
    """A policy (validate_training's interface) that looks ahead on clones of `env`."""
    step = {"k": 0}

    def policy(obs, mask, fleet, rng):
        k = step["k"]
        seed = int(spec["sim_seed"]) * 1000 + k
        scored = {n: _score(env, obs, n, seed, gamma) for n in CANDIDATES}
        best = max(CANDIDATES, key=lambda n: (scored[n][0], -CANDIDATES.index(n)))
        log.append({"scenario": spec["id"], "decision": k, "choice": best,
                    **{f"score_{n}": round(scored[n][0], 5) for n in CANDIDATES},
                    "n_distinct_orders": len({scored[n][1].tobytes() for n in CANDIDATES})})  # fmt: skip
        step["k"] += 1
        return scored[best][1]

    return policy


def run_spec(spec: dict) -> tuple[dict, list[dict]]:
    from scripts.validate_training import play
    from src.config import load_config
    from src.contract import GAMMA
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    if split not in _W["envs"]:
        _W["envs"][split] = WildfireEnv(split=split, map_source="tiles", record=False)
    env = _W["envs"][split]
    log: list[dict] = []
    t0 = time.perf_counter()
    row, _ = play(env, _lookahead_policy(env, spec, log, GAMMA), spec, "lookahead")
    row["tile_split"] = split
    row["seconds"] = round(time.perf_counter() - t0, 1)
    for n in CANDIDATES:
        row[f"chose_{n}"] = sum(e["choice"] == n for e in log)
    return row, log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--set", default="val_v2", choices=["val", "val_v2"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--model", type=Path, default=MODEL, help="model whose actor + critic are used")
    args = ap.parse_args()
    from src.eval.run_set import load_set

    scale = json.loads((RUN / "reward_scale.json").read_text())["reward_scale"]
    specs = load_set(args.set)[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)  # R2: folder made first to hold this copy (only change vs R1's copy)
    start, rows, logs = time.time(), [], []
    with Pool(args.workers, initializer=_init, initargs=(str(args.model), scale)) as pool:
        for i, (row, log) in enumerate(pool.imap_unordered(run_spec, specs), 1):
            rows.append(row)
            logs += log
            print(f"  {i}/{len(specs)} {row['scenario']} {row['episode_return']:+.3f} {row['seconds']} s "
                  f"({time.time() - start:.0f} s)", flush=True)  # fmt: skip
    order = {s["id"]: i for i, s in enumerate(specs)}
    rows.sort(key=lambda r: order[r["scenario"]])
    logs.sort(key=lambda e: (order[e["scenario"]], e["decision"]))
    for name, data in (("episodes.csv", rows), ("choices.csv", logs)):
        with open(args.out / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for r in data for k in r)))
            w.writeheader()
            w.writerows(data)
    n_dec = len(logs)
    summary = {
        "set": args.set, "fires": len(rows), "decisions": n_dec, "model": str(args.model), "reward_scale": scale,
        "mean_return": float(np.mean([r["episode_return"] for r in rows])),
        "chosen_share": {n: round(sum(e["choice"] == n for e in logs) / max(n_dec, 1), 4) for n in CANDIDATES},
        "all_candidates_same_order_share": round(sum(e["n_distinct_orders"] == 1 for e in logs) / max(n_dec, 1), 4),
        "seconds_per_fire_mean": float(np.mean([r["seconds"] for r in rows])),
        "seconds_per_decision_mean": float(sum(r["seconds"] for r in rows) / max(n_dec, 1)),
        "wall_seconds": round(time.time() - start), "workers": args.workers,
    }  # fmt: skip
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
