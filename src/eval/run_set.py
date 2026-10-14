"""Evaluation harness: policies × a frozen scenario set → per-episode CSV + mean ± 95 % CI + one plot.

    uv run python -m src.eval.run_set --set val --policies do_nothing random nearest
    uv run python -m src.eval.run_set --set test --final --policies ...      # only for the final report

Rules it enforces (PROJECT.md §7, CLAUDE.md rules 2–3):
- The test set is refused unless `--final` is given: nobody tunes while looking at it.
- Every run gets an experiments/<stamp>_eval_<set>/ folder with config, seed, commit and sim version.
- Every policy sees exactly the same scenarios (explicit specs, same sim_seed), so differences are the policy's.
CI = percentile bootstrap of the mean (2,000 resamples, seeded) — no normality assumption needed.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
import yaml

from src.baselines.simple import POLICIES
from src.config import ROOT, load_config
from src.env.scenario import MAPS_DIR, tile_split
from src.env.wildfire_env import WildfireEnv
from src.experiments import new_run_dir
from src.mapprep.tilemap import TileMap

METRICS = ["episode_return", "value_lost", "burned_ha", "fire_out", "minutes", "water_used_L", "flight_min",
           "crews_caught", "burning_at_cutoff_ha", "value_at_risk_at_cutoff"]  # fmt: skip


def all_policies() -> dict:
    """Baselines 1–3 (+ 4–5 when src/baselines/rules.py exists)."""
    policies = dict(POLICIES)
    try:
        from src.baselines.rules import RULE_POLICIES

        policies.update(RULE_POLICIES)
    except ImportError:
        pass
    return policies


def load_set(name: str) -> list[dict]:
    """Scenarios of configs/<name>_set.yaml."""
    return yaml.safe_load((ROOT / "configs" / f"{name}_set.yaml").read_text(encoding="utf-8"))["scenarios"]


def run_one(env: WildfireEnv, policy, spec: dict) -> dict:
    """Play one explicit scenario; return the metric row."""
    rng = np.random.default_rng(spec["sim_seed"])
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    total, done = 0.0, False
    while not done:
        obs, reward, terminated, truncated, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        total += reward
        done = terminated or truncated
    row = {k: info.get(k) for k in METRICS if k in info}
    row.update(episode_return=total, minutes=env.t, fire_out=bool(info["fire_out"]))
    return row


def bootstrap_ci(values: np.ndarray, seed: int = 0, n: int = 2000) -> tuple[float, float, float]:
    """(mean, low, high) with a 95 % percentile bootstrap of the mean."""
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(n, len(values)), replace=True).mean(axis=1)
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def evaluate(set_name: str, policy_names: list[str], limit: int | None = None) -> tuple[list[dict], Path]:
    """Run every policy on every scenario of the set; write episodes.csv, summary.csv and a plot."""
    cfg = load_config()
    specs = load_set(set_name)[:limit]
    run_dir = new_run_dir(f"eval_{set_name}", cfg, seed=0)
    envs: dict[str, WildfireEnv] = {}
    policies = all_policies()
    rows = []
    for spec in specs:
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        env = envs.setdefault(split, WildfireEnv(split=split, map_source="tiles"))
        for name in policy_names:
            rows.append(
                {
                    "policy": name,
                    "scenario": spec["id"],
                    "tile": spec["tile"],
                    **run_one(env, policies[name], spec),
                }
            )
    with open(run_dir / "episodes.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = []
    for name in policy_names:
        sub = [r for r in rows if r["policy"] == name]
        entry = {"policy": name, "n": len(sub)}
        for m in ("episode_return", "value_lost", "burned_ha", "fire_out", "value_at_risk_at_cutoff"):
            mean, lo, hi = bootstrap_ci(np.array([float(r[m]) for r in sub]))
            entry.update({m: mean, f"{m}_lo": lo, f"{m}_hi": hi})
        summary.append(entry)
    with open(run_dir / "summary.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    plot_summary(summary, run_dir / "value_lost.png", set_name)
    return summary, run_dir


def plot_summary(summary: list[dict], path: Path, set_name: str) -> None:
    """One bar per policy: mean value lost with its 95 % CI (lower is better)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = [s["policy"] for s in summary]
    means = np.array([s["value_lost"] for s in summary])
    err = np.array(
        [[m - s["value_lost_lo"], s["value_lost_hi"] - m] for s, m in zip(summary, means, strict=True)]
    ).T
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.bar(names, means, yerr=err, capsize=4, color="#8a8f98")
    ax.set_ylabel("value lost (value units)")
    ax.set_title(f"{set_name} set — mean ± 95 % CI (lower is better)")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--set", choices=["val", "test"], required=True)
    parser.add_argument("--policies", nargs="+", default=["do_nothing", "random", "nearest"])
    parser.add_argument("--final", action="store_true", help="required to touch the test set")
    parser.add_argument("--limit", type=int, default=None, help="first N scenarios only (smoke runs)")
    args = parser.parse_args()
    if args.set == "test" and not args.final:
        parser.error("the test set is for the final report only: add --final (and never tune on it)")
    summary, run_dir = evaluate(args.set, args.policies, args.limit)
    print(f"results in {run_dir.relative_to(ROOT)}")
    for s in summary:
        print(f"{s['policy']:12s} n={s['n']:3d}  return {s['episode_return']:7.2f} [{s['episode_return_lo']:.2f}, {s['episode_return_hi']:.2f}]"
              f"  value lost {s['value_lost']:8.0f} [{s['value_lost_lo']:.0f}, {s['value_lost_hi']:.0f}]"
              f"  burned {s['burned_ha']:6.1f} ha  fires out {s['fire_out'] * 100:4.0f} %")  # fmt: skip


if __name__ == "__main__":
    main()
