"""Second test use (2026-12-07): copy of experiments/20261206-2005_longrun/lookahead_v.py; the only change
accepts --set test / test_v2 behind --final. Original docstring:

Long run C (team 2026-12-06): lookahead variants. L1 = the R1 lookahead (experiments/20261206-0016_sweep_R1_
lookahead_val_v2/lookahead.py), reused unchanged; this file only adds options on top of it:

    --horizon H        decision intervals simulated per candidate (L1: 2). score = Σ γ^i r_i + γ^H · V(s_H)
    --critic A [B ..]  models whose critics are AVERAGED for V (L1: the actor model's own critic)
    --extra-rules ..   more rule candidates (DOCTRINE baselines, e.g. doctrine nearest_air nearest_ground)
    --samples N        PPO sampled candidates (L1: 1); sample j is torch-seeded with seed · 10 + j (j = 0 is L1's)
    --actor M          model of the PPO candidates (L1: R1)

With the defaults it plays exactly L1 (checked on the smoke fires against L1's own episodes.csv). Ties: the first
candidate in the order ppo_det, ppo_sample, ppo_sample2.., nearest, line_ahead, extra rules (L1's order first).

    uv run python experiments/20261206-2005_longrun/lookahead_v.py --out experiments/<new> --workers 4 [options]
"""

from __future__ import annotations

import argparse
import copy
import csv
import importlib.util
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

L1 = ROOT / "experiments" / "20261206-0016_sweep_R1_lookahead_val_v2" / "lookahead.py"
R1 = ROOT / "experiments" / "20261205-1818_finetune_R1" / "model.zip"
RUN = ROOT / "experiments" / "20261125-1532_commander"
_W: dict = {}


def _base():
    spec = importlib.util.spec_from_file_location("lookahead_l1", L1)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _init(opts: dict, scale: float) -> None:
    import torch
    from sb3_contrib import MaskablePPO

    from src.parallel import single_threaded_workers
    from src.policies import get_policy

    single_threaded_workers()
    torch.set_num_threads(1)
    _W["la"] = _base()
    _W["model"] = MaskablePPO.load(opts["actor"], device="cpu")
    _W["critics"] = [_W["model"] if c == opts["actor"] else MaskablePPO.load(c, device="cpu") for c in opts["critics"]]
    _W["scale"] = scale
    _W["rules"] = {n: get_policy(n) for n in ("nearest", "line_ahead", *opts["extra_rules"])}
    _W["opts"] = opts
    _W["envs"] = {}
    ppo = ["ppo_det", "ppo_sample"] + [f"ppo_sample{j + 1}" for j in range(1, opts["samples"])]
    _W["candidates"] = (*ppo, "nearest", "line_ahead", *opts["extra_rules"])


def _value(obs: dict) -> float:
    """Mean of the chosen critics, back in env units (L1: one critic, the actor's own)."""
    import torch

    with torch.no_grad():
        vals = [float(m.policy.predict_values(m.policy.obs_to_tensor(obs)[0]).item()) for m in _W["critics"]]
    return float(np.mean(vals)) / _W["scale"]


def _act(name: str, obs: dict, mask, fleet, rng, seed: int) -> np.ndarray:
    import torch

    if name in _W["rules"]:
        return _W["rules"][name](obs, mask, fleet, rng)
    if name.startswith("ppo_sample"):
        j = int(name[len("ppo_sample"):] or 1) - 1
        torch.manual_seed(seed if j == 0 else seed * 10 + j)  # j = 0: exactly L1's seed
    a, _ = _W["model"].predict(obs, action_masks=mask, deterministic=(name == "ppo_det"))
    return np.asarray(a, dtype=np.int64)


def _score(env, obs: dict, name: str, seed: int, gamma: float) -> tuple[float, np.ndarray]:
    """H decision intervals of candidate `name` on a clone (H = 2: L1's _score step for step)."""
    twin = copy.deepcopy(env, _W["la"]._shared_memo(env))
    rng = np.random.default_rng(seed)
    first = _act(name, obs, twin.action_masks(), twin.fleet, rng, seed)
    o, total, disc = obs, 0.0, 1.0
    for i in range(_W["opts"]["horizon"]):
        a = first if i == 0 else _act(name, o, twin.action_masks(), twin.fleet, rng, seed + i)
        o, r, te, tr, _ = twin.step(a)
        total += disc * float(r)
        disc *= gamma
        if te or tr:
            return total, first
    return total + disc * _value(o), first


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
    env, cands, log, step = _W["envs"][split], _W["candidates"], [], {"k": 0}

    def policy(obs, mask, fleet, rng):
        k = step["k"]
        seed = int(spec["sim_seed"]) * 1000 + k
        scored = {n: _score(env, obs, n, seed, GAMMA) for n in cands}
        best = max(cands, key=lambda n: (scored[n][0], -cands.index(n)))
        log.append({"scenario": spec["id"], "decision": k, "choice": best,
                    **{f"score_{n}": round(scored[n][0], 5) for n in cands}})  # fmt: skip
        step["k"] += 1
        return scored[best][1]

    t0 = time.perf_counter()
    row, _ = play(env, policy, spec, "lookahead")
    row["tile_split"], row["seconds"] = split, round(time.perf_counter() - t0, 1)
    for n in cands:
        row[f"chose_{n}"] = sum(e["choice"] == n for e in log)
    return row, log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--set", default="val_v2", choices=["val", "val_v2", "test", "test_v2"])
    ap.add_argument("--final", action="store_true", help="required for a test set (second labelled test use)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids", nargs="*", help="only these fire ids (smoke tests)")
    ap.add_argument("--actor", default=str(R1))
    ap.add_argument("--critic", nargs="*", default=None)
    ap.add_argument("--horizon", type=int, default=2)
    ap.add_argument("--extra-rules", nargs="*", default=[])
    ap.add_argument("--samples", type=int, default=1)
    args = ap.parse_args()
    if args.set.startswith("test") and not args.final:
        raise SystemExit(f"--set {args.set} is a frozen TEST set: only with --final (TEST2_RULES_2026-12-07.md)")
    from src.eval.run_set import load_set

    out = args.out if args.out.is_absolute() else ROOT / args.out
    opts = {"actor": str(Path(args.actor).resolve()), "horizon": args.horizon, "extra_rules": list(args.extra_rules),
            "samples": args.samples}  # fmt: skip
    opts["critics"] = [str(Path(c).resolve()) for c in args.critic] if args.critic else [opts["actor"]]
    scale = json.loads((RUN / "reward_scale.json").read_text())["reward_scale"]
    specs = [s for s in load_set(args.set) if not args.ids or s["id"] in args.ids][: args.limit]
    out.mkdir(parents=True, exist_ok=False)
    (out / "options.json").write_text(json.dumps(opts, indent=1), encoding="utf-8")
    start, rows, logs = time.time(), [], []
    with Pool(args.workers, initializer=_init, initargs=(opts, scale)) as pool:
        for i, (row, log) in enumerate(pool.imap_unordered(run_spec, specs), 1):
            rows.append(row)
            logs += log
            print(f"  {i}/{len(specs)} {row['scenario']} {row['episode_return']:+.3f} {row['seconds']} s "
                  f"({time.time() - start:.0f} s)", flush=True)  # fmt: skip
    order = {s["id"]: i for i, s in enumerate(specs)}
    rows.sort(key=lambda r: order[r["scenario"]])
    logs.sort(key=lambda e: (order[e["scenario"]], e["decision"]))
    for name, data in (("episodes.csv", rows), ("choices.csv", logs)):
        with open(out / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for r in data for k in r)))
            w.writeheader()
            w.writerows(data)
    n_dec = len(logs)
    cands = sorted({k[len("chose_"):] for r in rows for k in r if k.startswith("chose_")})
    summary = {"set": args.set, "fires": len(rows), "decisions": n_dec, "options": opts, "reward_scale": scale,
               "mean_return": float(np.mean([r["episode_return"] for r in rows])),
               "chosen_share": {n: round(sum(e["choice"] == n for e in logs) / max(n_dec, 1), 4) for n in cands},
               "seconds_per_decision_mean": float(sum(r["seconds"] for r in rows) / max(n_dec, 1)),
               "wall_seconds": round(time.time() - start), "workers": args.workers}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
