"""PPO LEARNABILITY RUN (Batch 1 Step 7): does MaskablePPO learn anything on the current simulator in 30 minutes?

Not a result for the report's main table: one seed, a short run, the smoke test's hyperparameters. It answers
"does it learn", with the baselines next to it (CLAUDE.md hard rule 2). Reward unchanged (configs/reward.yaml).

What it does (one experiment folder, experiments/<stamp>_ppo_learnability/):
  1. trains MaskablePPO on the TRAINING tiles for --minutes wall time (same env factory, mask check and
     hyperparameters as scripts/ppo_smoke.py; Numba on when installed);
  2. curves.csv + curves.png from TensorBoard: episode reward (rollout/ep_rew_mean), entropy (−train/entropy_loss),
     value loss, approx KL, explained variance, clip fraction, against decisions;
  3. evaluates the checkpoint (deterministic) on the 60 frozen VALIDATION scenarios, and do-nothing / nearest /
     line_ahead on the same specs and seeds; compare.csv: mean ± 95 % CI per policy for all scenarios and split by the
     scenario's wind (< 6 vs ≥ 6 m/s), plus PPO − baseline paired differences;
  4. wind.csv: the wind distribution of the training scenarios (the training sampler, --wind-samples draws) next to
     the validation set's.
  `--determinism`: instead of 1–4, trains twice for --det-decisions with the same seed (CPU, then GPU) and says whether
  the weights match, and plays 3 val scenarios twice with a fixed model to check the evaluation repeats.

Run: uv run python scripts/ppo_learnability.py [--minutes 30] [--workers 8]
     uv run python scripts/ppo_learnability.py --determinism
The test set is never opened.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.ppo_smoke import make_env  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402

SEED = 0
BASELINES = ["do_nothing", "nearest", "line_ahead"]
CURVE_TAGS = {
    "ep_rew_mean": "rollout/ep_rew_mean",
    "ep_len_mean": "rollout/ep_len_mean",
    "entropy_loss": "train/entropy_loss",
    "value_loss": "train/value_loss",
    "approx_kl": "train/approx_kl",
    "explained_variance": "train/explained_variance",
    "clip_fraction": "train/clip_fraction",
}
# The smoke test's settings (scripts/ppo_smoke.py, team 2026-10-21), so this run says whether THAT setup learns.
HYPER = {
    "n_steps": 256, "batch_size": 512, "n_epochs": 4, "learning_rate": 3e-4, "gamma": 0.99,
    "gae_lambda": 0.95, "ent_coef": 0.01, "clip_range": 0.2,
}  # fmt: skip


def build_model(venv, device: str, tb_dir: Path | None):
    """MaskablePPO with the smoke test's network (GridVecExtractor + 256-unit heads) and hyperparameters."""
    from sb3_contrib import MaskablePPO

    from src.agents.features import GridVecExtractor

    policy_kwargs = {
        "features_extractor_class": GridVecExtractor,
        "net_arch": {"pi": [256], "vf": [256]},
        "normalize_images": False,  # the grid is already 0..1
    }
    return MaskablePPO(
        "MultiInputPolicy", venv, device=device, seed=SEED, verbose=0,
        tensorboard_log=str(tb_dir) if tb_dir else None, policy_kwargs=policy_kwargs, **HYPER,
    )  # fmt: skip


def make_venv(workers: int):
    from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

    return VecMonitor(SubprocVecEnv([make_env(i, {}, False) for i in range(workers)]))


def train(minutes: float, workers: int, run_dir: Path) -> tuple[object, dict]:
    """Train for `minutes` wall time; return the model and a few counts (decisions, episodes, rate, masked)."""
    import torch
    from stable_baselines3.common.callbacks import BaseCallback

    class Clock(BaseCallback):
        """Wall-clock stop + per-episode outcomes (episodes.csv) + masked-action count."""

        def __init__(self, seconds: float):
            super().__init__()
            self.seconds, self.start, self.masked, self.rows = seconds, None, 0, []

        def _on_step(self) -> bool:
            if self.start is None:
                self.start = time.perf_counter()
            for info, done in zip(self.locals["infos"], self.locals["dones"], strict=True):
                self.masked += info.get("masked_actions", 0)
                if done and "episode" in info:
                    self.rows.append({
                        "decisions": self.num_timesteps, "wall_s": round(time.perf_counter() - self.start, 1),
                        "return": info["episode"]["r"], "length": info["episode"]["l"],
                        **{k: float(info[k]) for k in ("value_lost", "burned_ha", "crews_caught")},
                        "escaped": float(info["escaped"]), "fire_out": float(info["fire_out"]),
                    })  # fmt: skip
            return time.perf_counter() - self.start < self.seconds

    device = "cuda" if torch.cuda.is_available() else "cpu"
    venv = make_venv(workers)
    model = build_model(venv, device, run_dir / "tb")
    clock = Clock(minutes * 60)
    model.learn(total_timesteps=10**9, callback=clock, tb_log_name="ppo")
    seconds = time.perf_counter() - clock.start
    venv.close()
    model.save(run_dir / "checkpoints" / "ppo.zip")
    write_csv(run_dir / "episodes_train.csv", clock.rows)
    return model, {
        "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "decisions": int(model.num_timesteps),
        "train_seconds": round(seconds, 1),
        "decisions_per_s_incl_learning": round(model.num_timesteps / seconds, 1),
        "episodes": len(clock.rows),
        "masked_actions_taken": clock.masked,
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def curves(run_dir: Path) -> list[dict]:
    """TensorBoard scalars → one row per logged step (curves.csv) and a 2 × 3 figure (curves.png)."""
    from tensorboard.backend.event_processing.event_accumulator import EventAccumulator

    events = sorted((run_dir / "tb").rglob("events.out.tfevents.*"))
    acc = EventAccumulator(str(events[-1].parent), size_guidance={"scalars": 0})
    acc.Reload()
    have = set(acc.Tags()["scalars"])
    series = {
        name: {e.step: e.value for e in acc.Scalars(tag)} for name, tag in CURVE_TAGS.items() if tag in have
    }
    steps = sorted({s for values in series.values() for s in values})
    rows = [{"decisions": s, **{name: values.get(s) for name, values in series.items()}} for s in steps]
    write_csv(run_dir / "curves.csv", rows)

    import matplotlib.pyplot as plt

    panels = [("ep_rew_mean", "episode reward (mean of last 100)"), ("entropy_loss", "entropy (= −entropy loss)"),
              ("value_loss", "value loss"), ("explained_variance", "explained variance"),
              ("approx_kl", "approx KL"), ("clip_fraction", "clip fraction")]  # fmt: skip
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.5))
    for ax, (name, title) in zip(axes.ravel(), panels, strict=True):
        points = [(r["decisions"], r[name]) for r in rows if r.get(name) is not None]
        if points:
            x, y = zip(*points, strict=True)
            ax.plot(x, [-v for v in y] if name == "entropy_loss" else y, lw=1.2)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("decisions")
        ax.grid(alpha=0.3)
    fig.suptitle("MaskablePPO, training tiles, 30 min (Batch 1 Step 7)")
    fig.tight_layout()
    fig.savefig(run_dir / "curves.png", dpi=110)
    plt.close(fig)
    return rows


def evaluate_all(model, workers: int, limit: int | None = None) -> tuple[list[dict], dict]:
    """PPO (deterministic, this process) and the baselines (process pool) on the 60 val specs; rows joined by scenario."""
    from src.eval.run_set import evaluate

    def ppo_policy(obs, masks, fleet, rng):
        action, _ = model.predict(obs, action_masks=masks, deterministic=True)
        return action

    _, _, base_dir = evaluate("val", BASELINES, limit=limit, label="step7_baselines", workers=workers)
    _, _, ppo_dir = evaluate("val", ["ppo"], limit=limit, extra_policies={"ppo": ppo_policy}, label="step7_ppo")
    rows = []
    for folder in (base_dir, ppo_dir):
        with open(folder / "episodes.csv", encoding="utf-8") as fh:
            rows += list(csv.DictReader(fh))
    return rows, {"baselines": str(base_dir.relative_to(ROOT)), "ppo": str(ppo_dir.relative_to(ROOT))}


def compare(rows: list[dict]) -> list[dict]:
    """Mean ± 95 % CI per policy and wind group, and PPO − baseline paired differences (same scenario)."""
    from src.eval.run_set import bootstrap_ci, contained_rule, load_set

    split = float(contained_rule()["wind_split_mps"])  # configs/baselines.yaml evaluation
    wind = {s["id"]: float(s["wind"]["speed"]) for s in load_set("val")}
    groups = {
        "all": lambda s: True,
        f"wind < {split:g}": lambda s: wind[s] < split,
        f"wind >= {split:g}": lambda s: wind[s] >= split,
    }
    metrics = [
        "episode_return",
        "value_lost",
        "burned_ha",
        "contained",
        "escaped",
        "fire_out",
        "crews_caught",
    ]
    by = {(r["policy"], r["scenario"]): r for r in rows}
    out = []
    for group, keep in groups.items():
        scen = sorted({r["scenario"] for r in rows if keep(r["scenario"])})
        for policy in ["ppo", *BASELINES]:
            entry = {"group": group, "policy": policy, "n": len(scen)}
            for m in metrics:
                values = np.array([_num(by[(policy, s)][m]) for s in scen])
                mean, lo, hi = bootstrap_ci(values)
                entry[m] = round(mean, 3)
                entry[f"{m}_ci"] = f"[{lo:.3g}, {hi:.3g}]"
            out.append(entry)
        for base in BASELINES:  # paired: PPO − baseline on the same scenarios (> 0 return = PPO better)
            diff = np.array(
                [_num(by[("ppo", s)]["episode_return"]) - _num(by[(base, s)]["episode_return"]) for s in scen]
            )
            mean, lo, hi = bootstrap_ci(diff)
            out.append({"group": group, "policy": f"ppo - {base} (return)", "n": len(scen),
                        "episode_return": round(mean, 3), "episode_return_ci": f"[{lo:.3g}, {hi:.3g}]"})  # fmt: skip
    return out


def _num(value: str) -> float:
    """A CSV cell as a number: True / False → 1 / 0, empty → nan."""
    return {"True": 1.0, "False": 0.0, "": float("nan")}.get(value) if value in ("True", "False", "") else float(value)


def wind_distribution(n: int) -> list[dict]:
    """Wind speed of `n` training scenarios drawn by the training sampler (as PPO sees them), and of the val set."""
    from src.config import load_config
    from src.env.scenario import load_tiles, sample_scenario
    from src.eval.run_set import load_set

    cfg = load_config()
    tiles = load_tiles("train", cfg, "auto")
    rng = np.random.default_rng(12345)
    train = np.array([sample_scenario(rng, cfg, tiles)[0].wind_speed_mps for _ in range(n)])
    val = np.array([float(s["wind"]["speed"]) for s in load_set("val")])
    edges = [0, 2, 4, 6, 8, 10, 12, 100]
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        label = f"{lo}-{hi}" if hi < 100 else f">= {lo}"
        rows.append({"wind_mps": label,
                     "train_pct": round(100 * float(np.mean((train >= lo) & (train < hi))), 1),
                     "val_pct": round(100 * float(np.mean((val >= lo) & (val < hi))), 1)})  # fmt: skip
    for name, data in (("train", train), ("val", val)):
        rows.append({"wind_mps": f"{name}: n {len(data)}, mean {data.mean():.2f}, median {np.median(data):.2f}, "
                     f"< 6: {100 * np.mean(data < 6):.0f} %, >= 6: {100 * np.mean(data >= 6):.0f} %, "
                     f">= 9: {100 * np.mean(data >= 9):.0f} %", "train_pct": "", "val_pct": ""})  # fmt: skip
    return rows


def determinism(decisions: int, workers: int) -> dict:
    """Same seed twice → same weights? (CPU and GPU, short runs.) Same model on the same val specs twice → same rows?"""
    import torch

    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set, run_one

    out = {}
    for device in ["cpu"] + (["cuda"] if torch.cuda.is_available() else []):
        weights = []
        for _ in range(2):
            venv = make_venv(workers)
            model = build_model(venv, device, None)
            model.learn(total_timesteps=decisions)
            venv.close()
            weights.append([p.detach().cpu().clone() for p in model.policy.parameters()])
        diff = max(float((a - b).abs().max()) for a, b in zip(*weights, strict=True))
        out[f"same_weights_{device}"] = diff == 0.0
        out[f"max_weight_diff_{device}"] = diff
    env = WildfireEnv(split="val", map_source="tiles")

    def policy(obs, masks, fleet, rng):
        action, _ = model.predict(obs, action_masks=masks, deterministic=True)
        return action

    specs = load_set("val")[:3]
    first = [run_one(env, policy, s) for s in specs]
    second = [run_one(env, policy, s) for s in specs]
    out["eval_repeats_identically"] = first == second
    out["eval_returns"] = [round(r["episode_return"], 4) for r in first]
    return out


def main() -> None:
    import torch

    from src import accel
    from src.config import load_config
    from src.experiments import new_run_dir

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=float, default=30.0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--eval-workers", type=int, default=8)
    parser.add_argument("--wind-samples", type=int, default=1000)
    parser.add_argument("--eval-limit", type=int, default=None, help="first N val scenarios only (dry run)")
    parser.add_argument("--label", default="", help="suffix of the experiment folder (e.g. dryrun)")
    parser.add_argument("--determinism", action="store_true")
    parser.add_argument("--det-decisions", type=int, default=2048)
    args = parser.parse_args()
    single_threaded_workers()

    cfg = load_config()
    name = "ppo_determinism" if args.determinism else "ppo_learnability"
    run_dir = new_run_dir(name + (f"_{args.label}" if args.label else ""), cfg, seed=SEED)
    meta = {"hyperparameters": HYPER, "workers": args.workers, "numba": accel.enabled(),
            "torch": torch.__version__, "cuda": torch.cuda.is_available()}  # fmt: skip
    if args.determinism:
        report = dict(
            meta, decisions_each=args.det_decisions, **determinism(args.det_decisions, args.workers)
        )
    else:
        model, counts = train(args.minutes, args.workers, run_dir)
        curve = curves(run_dir)
        rows, eval_dirs = evaluate_all(model, args.eval_workers, args.eval_limit)
        table = compare(rows)
        write_csv(run_dir / "compare.csv", table)
        wind = wind_distribution(args.wind_samples)
        write_csv(run_dir / "wind.csv", wind)
        first, last = curve[0] if curve else {}, curve[-1] if curve else {}
        report = dict(meta, minutes=args.minutes, **counts, eval_dirs=eval_dirs,
                      curve_first=first, curve_last=last)  # fmt: skip
    (run_dir / "report.json").write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1, default=str))
    print(f"\n→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":  # Windows: SubprocVecEnv workers re-import this file
    main()
