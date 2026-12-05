"""Phase 2 checks 1 + 2: one PPO model on a frozen set, played deterministically and K times stochastically.

Run from the sim-v3 worktree with the repo's .venv:
    <repo>/.venv/Scripts/python <this file> --model <zip> --set val_v2 --samples 3 --workers 5 --out <dir>

Per episode it writes the return (env units, as validate_training.py sums it), burned ha, escaped, and per decision
counts for check 1: dims with a real choice, masked picks taken (must be 0), and dims where the UNMASKED arg-max
would have been a forbidden order (how much the mask is doing for the policy). Deterministic play uses exactly the
loader's call, `model.predict(obs, action_masks=mask, deterministic=True)`; sample k seeds torch with
(sim_seed, k) at the start of the episode, so every sampled episode is reproducible. Same env and seed as
validate_training.py (`env.reset(seed=sim_seed, options={"spec": spec})`, one env per tile split, light mode).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

_STATE: dict = {}


def _init(model_path: str) -> None:
    import torch
    from sb3_contrib import MaskablePPO

    from src.parallel import single_threaded_workers

    single_threaded_workers()
    torch.set_num_threads(1)
    _STATE["model"] = MaskablePPO.load(model_path, device="cpu")
    _STATE["envs"] = {}


def _env(spec: dict):
    from src.config import load_config
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    if split not in _STATE["envs"]:
        _STATE["envs"][split] = WildfireEnv(split=split, map_source="tiles", record=False)
    return _STATE["envs"][split], split


def _play(task: tuple[dict, str]) -> dict:
    import numpy as np
    import torch

    spec, mode = task
    model, (env, split) = _STATE["model"], _env(spec)
    nvec = np.asarray(model.action_space.nvec)
    offsets = np.concatenate([[0], np.cumsum(nvec)[:-1]])
    deterministic = mode == "det"
    if not deterministic:
        torch.manual_seed(int(spec["sim_seed"]) * 10 + int(mode[1:]))
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    total, done, decisions = 0.0, False, 0
    choice_dims = masked_taken = unmasked_invalid = 0
    started = time.perf_counter()
    while not done:
        mask = env.action_masks()
        action, _ = model.predict(obs, action_masks=mask, deterministic=deterministic)
        action = np.asarray(action, dtype=np.int64)
        masked_taken += int((~mask[offsets + action]).sum())
        with torch.no_grad():
            obs_t, _ = model.policy.obs_to_tensor(obs)
            free = model.policy.get_distribution(obs_t, action_masks=None)
            argmax = free.get_actions(deterministic=True).cpu().numpy().reshape(-1)
        allowed_counts = np.add.reduceat(mask.astype(int), offsets)
        real = allowed_counts > 1
        choice_dims += int(real.sum())
        unmasked_invalid += int((~mask[offsets + argmax] & real).sum())
        obs, reward, terminated, truncated, info = env.step(action)
        total += float(reward)
        decisions += 1
        done = terminated or truncated
    wind = float(spec["wind"]["speed"])
    return {
        "scenario": spec["id"], "tile": spec["tile"], "tile_split": split, "mode": mode, "wind_mps": wind,
        "stage_bin": "calm" if wind <= 2.22 else ("windy" if wind <= 3.33 else "full"),
        "episode_return": total, "burned_ha": float(info["burned_ha"]), "escaped": bool(info["escaped"]),
        "fire_out": bool(info["fire_out"]), "decisions": decisions, "choice_dims": choice_dims,
        "masked_taken": masked_taken, "unmasked_argmax_invalid": unmasked_invalid,
        "seconds": round(time.perf_counter() - started, 1),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--set", default="val_v2", choices=["val", "val_v2"])  # never a test set
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    from src.eval.run_set import load_set

    specs = load_set(args.set)[: args.limit]
    modes = ["det"] + [f"s{k}" for k in range(1, args.samples + 1)]
    tasks = [(s, m) for s in specs for m in modes]
    args.out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    rows = []
    with Pool(args.workers, initializer=_init, initargs=(args.model,)) as pool:
        for i, row in enumerate(pool.imap_unordered(_play, tasks), 1):
            rows.append(row)
            if i % 20 == 0:
                print(f"{i}/{len(tasks)} episodes, {time.perf_counter() - started:.0f} s", flush=True)
    rows.sort(key=lambda r: (r["scenario"], r["mode"]))
    with (args.out / "plays.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "plays_meta.json").write_text(json.dumps({
        "model": args.model, "set": args.set, "modes": modes, "episodes": len(rows),
        "minutes": round((time.perf_counter() - started) / 60, 1)}, indent=1), encoding="utf-8")  # fmt: skip
    print("done", len(rows), "episodes in", round((time.perf_counter() - started) / 60, 1), "min")


if __name__ == "__main__":
    main()
