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
import re
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import yaml

from src.baselines.simple import POLICIES
from src.config import ROOT, load_config
from src.contract import UnitStatus
from src.env.fleet import add_fleet_argument, fleet_label, parse_fleet
from src.env.scenario import MAPS_DIR, tile_split
from src.env.wildfire_env import WildfireEnv
from src.experiments import new_run_dir
from src.mapprep.tilemap import TileMap
from src.parallel import single_threaded_workers
from src.units.drone import Drone

# escaped (contract v2): the fire reached the window border = initial attack failed; escape rate is a MAIN metric.
METRICS = ["episode_return", "value_lost", "burned_ha", "escaped", "fire_out", "minutes", "water_used_L", "flight_min",
           "crews_caught", "burning_at_cutoff_ha", "value_at_risk_at_cutoff", "contained", "growth_last_hour_ha"]  # fmt: skip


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


def contained_rule() -> dict:
    """configs/baselines.yaml `evaluation`: when a fire counts as contained (D146)."""
    with open(ROOT / "configs" / "baselines.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)["evaluation"]


def run_one(env: WildfireEnv, policy, spec: dict) -> dict:
    """Play one explicit scenario; return the metric row.

    `contained` (D146): the fire did not escape and, over the last hour of the episode, the burned area grew by at most
    `evaluation.contained_growth_ha` (a fire that went out counts as contained). `growth_last_hour_ha` is that growth.
    `first_work_min` / `ha_at_first_work` (report §18): the first decision at which water has been used or a
    helicopter / engine / hand crew is WORKING, and the burned area then (None: nobody worked on the fire)."""
    rng = np.random.default_rng(spec["sim_seed"])
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    total, done = 0.0, False
    burned = [(0, 0.0)]  # (minute, burned ha) after every decision
    first_work = None  # (minute, burned ha) when the first unit worked on the fire
    while not done:
        obs, reward, terminated, truncated, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        total += reward
        done = terminated or truncated
        burned.append((env.t, float(info["burned_ha"])))
        if first_work is None and (
            float(info.get("water_used_L") or 0.0) > 0
            or any(u.status == UnitStatus.WORKING and not isinstance(u, Drone) for u in env.units)
        ):
            first_work = burned[-1]
    rule = contained_rule()
    hour_ago = max((ha for t, ha in burned if t <= env.t - 60), default=0.0)
    growth = burned[-1][1] - hour_ago
    contained = not info["escaped"] and (bool(info["fire_out"]) or growth <= rule["contained_growth_ha"])
    row = {k: info.get(k) for k in METRICS if k in info}
    row.update(
        episode_return=total, minutes=env.t, fire_out=bool(info["fire_out"]), escaped=bool(info["escaped"]),
        contained=bool(contained), growth_last_hour_ha=round(growth, 2),
        first_work_min=None if first_work is None else first_work[0],
        ha_at_first_work=None if first_work is None else round(first_work[1], 2),
    )  # fmt: skip
    return row


_WORKER_ENVS: dict[str, WildfireEnv] = {}  # one env per split in each worker process (see _run_spec)


def _run_spec(task: tuple[dict, list[str], dict]) -> list[dict]:
    """Worker: every policy on one scenario (the envs are kept per process, as in the sequential loop)."""
    spec, policy_names, config_overrides = task
    cfg = load_config(config_overrides)
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
    if split not in _WORKER_ENVS:
        _WORKER_ENVS[split] = WildfireEnv(config_overrides=config_overrides, split=split, map_source="tiles")
    env, policies = _WORKER_ENVS[split], all_policies()
    return [
        {"policy": name, "scenario": spec["id"], "tile": spec["tile"], "tile_split": split,
         **run_one(env, policies[name], spec)}
        for name in policy_names
    ]  # fmt: skip


def bootstrap_ci(values: np.ndarray, seed: int = 0, n: int = 2000) -> tuple[float, float, float]:
    """(mean, low, high) with a 95 % percentile bootstrap of the mean."""
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(n, len(values)), replace=True).mean(axis=1)
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def parse_overrides(items: list[str]) -> dict:
    """["fire.wet.duration_min=15", ...] → {"fire": {"wet": {"duration_min": 15}}} (values parsed as YAML)."""
    out: dict = {}
    for item in items:
        key, _, value = item.partition("=")
        node = out
        *parents, leaf = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[leaf] = yaml.safe_load(value)
    return out


def evaluate(
    set_name: str,
    policy_names: list[str],
    limit: int | None = None,
    overrides: list[str] | None = None,
    extra_policies: dict | None = None,
    label: str = "",
    workers: int = 1,
) -> tuple[list[dict], list[dict], Path]:
    """Run every policy on every scenario of the set; write episodes.csv, summary.csv, paired.csv and a plot.

    `extra_policies`: more {name: policy(obs, masks, fleet, rng) -> action}, e.g. a trained model (Phase S), so it is
    scored on exactly the same specs and seeds as the baselines. `label`: extra suffix for the folder name.
    `workers` > 1 plays the scenarios in a process pool (same rows, same order; not with `extra_policies`)."""
    config_overrides = parse_overrides(overrides or [])  # sensitivity runs: the change is in the folder name
    cfg = load_config(config_overrides)
    specs = load_set(set_name)[:limit]
    # Folder label from the overrides, letters and digits only (e.g. _duration_min15): safe on Windows, unique per value.
    extra_label = f"_{label}" if label else ""
    label = "".join(
        "_" + re.sub(r"[^A-Za-z0-9_]", "", o.split("=")[0].split(".")[-1] + o.partition("=")[2])[:24]
        for o in overrides or []
    )
    run_dir = new_run_dir(f"eval_{set_name}{label}{extra_label}", cfg, seed=0)
    if overrides:  # the exact values, next to the merged config.yaml
        (run_dir / "overrides.txt").write_text("\n".join(overrides) + "\n", encoding="utf-8")
    envs: dict[str, WildfireEnv] = {}
    policies = {**all_policies(), **(extra_policies or {})}
    rows = []
    if workers > 1 and not extra_policies:
        single_threaded_workers()
        with Pool(workers) as pool:
            for chunk in pool.map(
                _run_spec, [(spec, policy_names, config_overrides) for spec in specs], chunksize=1
            ):
                rows.extend(chunk)
        specs = []  # done
    for spec in specs:
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        if split not in envs:
            envs[split] = WildfireEnv(config_overrides=config_overrides, split=split, map_source="tiles")
        env = envs[split]
        for name in policy_names:
            rows.append(
                {
                    "policy": name,
                    "scenario": spec["id"],
                    "tile": spec["tile"],
                    "tile_split": split,
                    **run_one(env, policies[name], spec),
                }
            )
    with open(run_dir / "episodes.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows, policy_names)
    with open(run_dir / "summary.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    plot_summary([e for e in summary if e["group"] == "all"], run_dir / "value_lost.png", set_name)
    paired = paired_differences(rows, policy_names)
    if paired:
        with open(run_dir / "paired.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(paired[0]))
            writer.writeheader()
            writer.writerows(paired)
    return summary, paired, run_dir


def paired_differences(rows: list[dict], policy_names: list[str]) -> list[dict]:
    """Each policy minus the FIRST policy (the reference, e.g. do_nothing), scenario by scenario, mean ± 95 % CI.

    Why paired: every policy plays the same scenarios, and value lost is heavy-tailed (on the val set the worst
    10 % of scenarios carry ~60 % of the loss), so separate CIs overlap even when one policy wins almost every
    scenario. The per-scenario difference removes the scenario-to-scenario spread.
    """
    ref = policy_names[0]
    out = []
    for name in policy_names[1:]:
        for m in ("episode_return", "escaped", "value_lost", "burned_ha"):
            base = {r["scenario"]: float(r[m]) for r in rows if r["policy"] == ref}
            diff = np.array([float(r[m]) - base[r["scenario"]] for r in rows if r["policy"] == name])
            mean, lo, hi = bootstrap_ci(diff)
            wins = (
                diff > 0 if m == "episode_return" else diff < 0
            )  # higher return / fewer escapes / lower loss is better
            out.append({"policy": name, "reference": ref, "metric": m, "mean_diff": mean, "lo": lo, "hi": hi,
                        "share_better": float(wins.mean()), "share_equal": float((diff == 0).mean())})  # fmt: skip
    return out


SUMMARY_METRICS = (
    "episode_return",
    "escaped",
    "value_lost",
    "burned_ha",
    "fire_out",
    "contained",
    "crews_caught",
    "value_at_risk_at_cutoff",
)


def summarize(rows: list[dict], policy_names: list[str]) -> list[dict]:
    """Mean ± 95 % CI per policy, for all scenarios and per group: tile split, then tile.

    Why per group (review 2026-10-15, claim 8): the val set mixes 40 held-out Bentael scenarios with 20 on
    training tiles, and the test set has only 2 regions; one CI over all scenarios hides between-region spread.
    """
    groups = [("all", lambda r: True)]
    groups += [
        (f"split:{s}", lambda r, s=s: r["tile_split"] == s) for s in sorted({r["tile_split"] for r in rows})
    ]
    groups += [(f"tile:{t}", lambda r, t=t: r["tile"] == t) for t in sorted({r["tile"] for r in rows})]
    summary = []
    for name in policy_names:
        for group, keep in groups:
            sub = [r for r in rows if r["policy"] == name and keep(r)]
            entry = {"policy": name, "group": group, "n": len(sub)}
            for m in SUMMARY_METRICS:
                mean, lo, hi = bootstrap_ci(np.array([float(r[m]) for r in sub]))
                entry.update({m: mean, f"{m}_lo": lo, f"{m}_hi": hi})
            summary.append(entry)
    return summary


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
    parser.add_argument(
        "--config", nargs="+", default=[], metavar="KEY=VALUE",
        help="sensitivity run: override config values, e.g. fire.wet.duration_min=15",
    )  # fmt: skip
    parser.add_argument("--workers", type=int, default=1, help="process pool size (1 = one after the other)")
    add_fleet_argument(parser)
    args = parser.parse_args()
    if args.fleet:  # same as --config units.fleet_override=h,e,c,d (recorded in the run's config)
        args.config.append(f"units.fleet_override={fleet_label(parse_fleet(args.fleet))}")
    if args.set == "test" and not args.final:
        parser.error("the test set is for the final report only: add --final (and never tune on it)")
    summary, paired, run_dir = evaluate(
        args.set, args.policies, args.limit, args.config, workers=args.workers
    )
    print(f"results in {run_dir.relative_to(ROOT)}")
    for s in summary:
        print(f"{s['policy']:12s} {s['group']:18s} n={s['n']:3d}  return {s['episode_return']:7.2f} [{s['episode_return_lo']:.2f}, {s['episode_return_hi']:.2f}]"
              f"  value lost {s['value_lost']:8.0f} [{s['value_lost_lo']:.0f}, {s['value_lost_hi']:.0f}]"
              f"  burned {s['burned_ha']:6.1f} ha  escaped {s['escaped'] * 100:4.0f} %  fires out {s['fire_out'] * 100:4.0f} %"
              f"  contained {s['contained'] * 100:4.0f} %")  # fmt: skip

    for d in paired:
        print(f"{d['policy']:12s} − {d['reference']:10s} {d['metric']:15s} paired {d['mean_diff']:+9.2f} "
              f"[{d['lo']:+.2f}, {d['hi']:+.2f}]  better in {d['share_better']:.0%} of scenarios")  # fmt: skip


if __name__ == "__main__":
    main()
