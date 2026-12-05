"""Tables and plots from `scripts/validate_training.py` output (CSV only: no simulator, no model).

    uv run python scripts/validation_report.py experiments/<stamp>_validation_<set> --out docs/audit/<folder> \
        --models ppo_final ppo_best=ppo_full_2366240 [--checkpoint-curve]

Writes `<out>/<set>_tables.md` (Markdown tables for the report) and `<out>/<set>_tables.json`, plus PNGs:
- main table per policy: mean return with a 95 % percentile-bootstrap CI (2,000 resamples, seed 0, as run_set), the
  mean of each reward term, burned ha, value lost, contained / escaped / fires-out %, crews caught, flight minutes, water;
- paired differences, model − baseline on the SAME fires, mean with a 95 % bootstrap CI over fires; "clear" when the
  CI does not include 0 (that is what "larger than the noise" means here);
- the same paired difference split by wind (< 6 / ≥ 6 m/s), training-stage wind band, tile family;
- behaviour: order changes, units at work per decision, idle share, head-side share of orders, order distance to the
  fire, drops per episode and where they land (on / ahead / behind / far, re-wet), sprays, crews caught;
- `--checkpoint-curve`: mean val return of every `ppo_*` policy against its decisions (from the name).
`--models label=policy`: which policies are "the model" in the paired tables (a bare name keeps its own label).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BASELINES = ["do_nothing", "random", "nearest", "line_ahead", "mdp_q", "mdp_vi"]
OUTCOMES = [
    "burned_ha",
    "value_lost",
    "contained",
    "escaped",
    "fire_out",
    "crews_caught",
    "flight_min",
    "water_used_L",
]
BEHAVIOUR = ["order_change_share", "units_at_work_per_decision", "idle_share", "head_side_share",
             "order_dist_to_fire_m", "drops", "drops_on", "drops_ahead", "drops_behind", "drops_far", "drops_rewet",
             "sprays", "first_work_min"]  # fmt: skip


def boot(values: np.ndarray, seed: int = 0, n: int = 2000) -> tuple[float, float, float]:
    """(mean, low, high): 95 % percentile bootstrap of the mean (same method and seed as src.eval.run_set)."""
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(n, len(values)), replace=True).mean(axis=1)
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def num(v: str):
    if v in ("", "None"):
        return None
    if v in ("True", "False"):
        return v == "True"
    try:
        return float(v)
    except ValueError:
        return v


def load(run: Path) -> tuple[list[dict], list[dict]]:
    rows = [
        {k: num(v) for k, v in r.items()}
        for r in csv.DictReader(open(run / "episodes.csv", encoding="utf-8"))
    ]
    caught = list(csv.DictReader(open(run / "caught.csv", encoding="utf-8")))
    return rows, caught


def by_policy(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["policy"], []).append(r)
    return out


def mean_of(rs: list[dict], key: str) -> float | None:
    vals = [float(r[key]) for r in rs if r.get(key) is not None]
    return float(np.mean(vals)) if vals else None


def paired(a: list[dict], b: list[dict], subset=None) -> dict | None:
    """model a − baseline b, on the scenarios both played (and `subset(row)` if given)."""
    bb = {r["scenario"]: r for r in b}
    d = [ra["episode_return"] - bb[ra["scenario"]]["episode_return"] for ra in a
         if ra["scenario"] in bb and (subset is None or subset(ra))]  # fmt: skip
    if not d:
        return None
    m, lo, hi = boot(np.array(d))
    return {"n": len(d), "mean": m, "lo": lo, "hi": hi, "wins": int(sum(x > 1e-9 for x in d)),
            "losses": int(sum(x < -1e-9 for x in d)), "clear": bool(lo > 0 or hi < 0)}  # fmt: skip


def fmt(x, nd=3) -> str:
    return "–" if x is None else f"{x:+.{nd}f}" if isinstance(x, float) and nd == 3 else f"{x:.{nd}f}"


def main_table(pol: dict[str, list[dict]], order: list[str]) -> tuple[str, dict]:
    terms = sorted({k for rs in pol.values() for r in rs for k in r if k.startswith("term_")})
    head = ["policy", "n", "return (95 % CI)", *[t[5:] for t in terms], "burned ha", "value lost", "contained %",
            "escaped %", "fires out %", "crews caught", "flight min", "water kL"]  # fmt: skip
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    data = {}
    for p in order:
        rs = pol[p]
        m, lo, hi = boot(np.array([r["episode_return"] for r in rs]))
        d = {"n": len(rs), "return": m, "lo": lo, "hi": hi, **{t: mean_of(rs, t) for t in terms},
             **{k: mean_of(rs, k) for k in OUTCOMES}}  # fmt: skip
        data[p] = d
        lines.append(
            f"| {p} | {len(rs)} | {m:+.3f} ({lo:+.3f} … {hi:+.3f}) | "
            + " | ".join(f"{d[t]:+.3f}" for t in terms)
            + f" | {d['burned_ha']:.1f} | {d['value_lost']:.0f} | {100 * d['contained']:.0f} | {100 * d['escaped']:.0f}"
            f" | {100 * d['fire_out']:.0f} | {d['crews_caught']:.2f} | {d['flight_min']:.0f} | {d['water_used_L'] / 1000:.1f} |"
        )
    return "\n".join(lines), data


def _eq(key: str, value: str):
    """Row filter: row[key] == value."""
    return lambda r: r[key] == value


def paired_tables(pol: dict, models: dict[str, str]) -> tuple[str, dict]:
    splits = {
        "all": None,
        "wind < 6 m/s": lambda r: r["wind_bin"] == "<6",
        "wind ≥ 6 m/s": lambda r: r["wind_bin"] == ">=6",
        **{f"stage band {s}": _eq("stage_bin", s) for s in ("calm", "windy", "full")},
    }
    fams = sorted({r["tile_family"] for rs in pol.values() for r in rs})
    splits.update({f"tiles {f}": _eq("tile_family", f) for f in fams})
    out, data = [], {}
    for label, p in models.items():
        out.append(
            f"\n**{label}** (`{p}`) − baseline, same fires; mean (95 % CI) · wins / losses · ✔ = CI excludes 0\n"
        )
        bases = [b for b in BASELINES if b in pol]
        out.append("| fires | n | " + " | ".join(bases) + " |")
        out.append("|" + "---|" * (len(bases) + 2))
        data[label] = {}
        for name, sub in splits.items():
            cells, n = [], 0
            for b in bases:
                r = paired(pol[p], pol[b], sub)
                data[label].setdefault(name, {})[b] = r
                if r is None:
                    cells.append("–")
                    continue
                n = r["n"]
                cells.append(
                    f"{r['mean']:+.3f} ({r['lo']:+.3f} … {r['hi']:+.3f}) {r['wins']}/{r['losses']}{' ✔' if r['clear'] else ''}"
                )
            if n:
                out.append(f"| {name} | {n} | " + " | ".join(cells) + " |")
    return "\n".join(out), data


def behaviour_table(pol: dict, order: list[str], caught: list[dict]) -> tuple[str, dict]:
    head = ["policy", "order changes %", "units at work / decision", "idle %", "orders on head side %",
            "order → fire m", "drops / ep", "on %", "ahead %", "behind (ash) %", "far %", "re-wet %", "sprays / ep",
            "first work min", "crews caught (total)"]  # fmt: skip
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    data = {}
    for p in order:
        rs = pol[p]
        d = {k: mean_of(rs, k) for k in BEHAVIOUR}
        tot = sum(r["drops"] or 0 for r in rs)
        share = {
            k: (100 * sum(r.get(f"drops_{k}") or 0 for r in rs) / tot if tot else None)
            for k in ("on", "ahead", "behind", "far", "rewet")
        }
        d.update({f"share_{k}": v for k, v in share.items()}, caught=sum(r["crews_caught"] or 0 for r in rs))
        data[p] = d

        def pc(v):
            return "–" if v is None else f"{v:.0f}"

        lines.append(
            f"| {p} | {100 * d['order_change_share']:.1f} | {d['units_at_work_per_decision']:.2f} | {100 * d['idle_share']:.0f} | "
            f"{pc(None if d['head_side_share'] is None else 100 * d['head_side_share'])} | {pc(d['order_dist_to_fire_m'])} | "
            f"{d['drops']:.1f} | {pc(share['on'])} | {pc(share['ahead'])} | {pc(share['behind'])} | {pc(share['far'])} | "
            f"{pc(share['rewet'])} | {d['sprays']:.1f} | {pc(d['first_work_min'])} | {int(d['caught'])} |"
        )
    reasons: dict[str, dict[str, int]] = {}
    for c in caught:
        reasons.setdefault(c["policy"], {}).setdefault(c["reason_before"] or "?", 0)
        reasons[c["policy"]][c["reason_before"] or "?"] += 1
    data["_caught_reasons"] = reasons
    if reasons:
        lines.append("\nCrews caught, by what the crew was doing the minute before: " + "; ".join(
            f"{p}: " + ", ".join(f"{k} {v}" for k, v in sorted(r.items(), key=lambda kv: -kv[1])) for p, r in reasons.items()))  # fmt: skip
    return "\n".join(lines), data


def plot_returns(data: dict, order: list[str], title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(order) + 1.2), constrained_layout=True)
    y = np.arange(len(order))[::-1]
    m = [data[p]["return"] for p in order]
    err = [
        [data[p]["return"] - data[p]["lo"] for p in order],
        [data[p]["hi"] - data[p]["return"] for p in order],
    ]
    colors = ["#1f5fa8" if p.startswith("ppo") else "#27ae60" if p == "nearest" else "#9aa4b2" for p in order]
    ax.barh(y, m, xerr=err, color=colors, capsize=3)
    ax.set_yticks(y, order, fontsize=9)
    ax.axvline(0, color="#333", lw=0.6)
    ax.set_xlabel("mean episode return (95 % bootstrap CI)")
    ax.set_title(title, fontsize=11)
    ax.grid(axis="x", alpha=0.3)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def plot_curve(data: dict, path: Path, title: str) -> dict:
    pts = []
    for p, d in data.items():
        m = re.match(r"ppo_\w+?_(\d+)$", p)
        if m:
            pts.append((int(m.group(1)), d["return"], d["lo"], d["hi"]))
    pts.sort()
    if not pts:
        return {}
    x = np.array([p[0] for p in pts]) / 1e6
    fig, ax = plt.subplots(figsize=(8, 4.2), constrained_layout=True)
    ax.errorbar(x, [p[1] for p in pts], yerr=[[p[1] - p[2] for p in pts], [p[3] - p[1] for p in pts]], fmt="o-",
                color="#1f5fa8", capsize=3, label="PPO checkpoint")  # fmt: skip
    for b, c in (("nearest", "#27ae60"), ("do_nothing", "#c0392b"), ("mdp_q", "#8e44ad")):
        if b in data:
            ax.axhline(data[b]["return"], ls="--", color=c, label=b)
    if "ppo_final" in data:
        ax.axhline(data["ppo_final"]["return"], ls=":", color="#1f5fa8", label="ppo_final (6.22 M)")
    for b in (0.62208, 1.86624):
        ax.axvline(b, color="#555", ls=":", lw=0.8)
    ax.set_xlabel("decisions learned (M) · dotted: calm | windy | full")
    ax.set_ylabel("mean return, 60 fires")
    ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return {f"{p[0]}": p[1] for p in pts}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "runs", type=Path, nargs="+", help="one or more validate_training folders of the SAME set"
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--models", nargs="+", default=["ppo_final"])
    ap.add_argument("--checkpoint-curve", action="store_true")
    args = ap.parse_args()
    rows, caught = [], []
    for run in args.runs:
        r, c = load(run)
        rows, caught = rows + r, caught + c
    pol = by_policy(rows)
    sets = {json.loads((run / "summary.json").read_text(encoding="utf-8"))["set"] for run in args.runs}
    assert len(sets) == 1, f"folders of different sets: {sets}"
    set_name = sets.pop()
    models = dict(m.split("=", 1) if "=" in m else (m, m) for m in args.models)
    order = [b for b in BASELINES if b in pol] + [p for p in pol if p not in BASELINES]
    args.out.mkdir(parents=True, exist_ok=True)
    t_main, d_main = main_table(pol, order)
    t_pair, d_pair = paired_tables(pol, models)
    shown = [b for b in BASELINES if b in pol] + list(dict.fromkeys(models.values()))
    t_beh, d_beh = behaviour_table(pol, shown, caught)
    plot_returns(d_main, shown, f"{set_name}: mean return per policy ({len(pol[order[0]])} fires)",
                 args.out / f"{set_name}_returns.png")  # fmt: skip
    curve = (
        plot_curve(
            d_main, args.out / f"{set_name}_checkpoints.png", f"{set_name}: every checkpoint, same 60 fires"
        )
        if args.checkpoint_curve
        else {}
    )
    winds = sorted({r["wind_bin"] for r in pol[order[0]]})
    md = (f"## {set_name} ({' + '.join(run.name for run in args.runs)})\n\nFires per wind bin: "
          + ", ".join(f"{w}: {sum(r['wind_bin'] == w for r in pol[order[0]])}" for w in winds)
          + f"\n\n### Outcomes\n\n{t_main}\n\n### Paired differences\n{t_pair}\n\n### Behaviour\n\n{t_beh}\n")  # fmt: skip
    (args.out / f"{set_name}_tables.md").write_text(md, encoding="utf-8")
    (args.out / f"{set_name}_tables.json").write_text(json.dumps(
        {"main": d_main, "paired": d_pair, "behaviour": d_beh, "checkpoints": curve}, indent=1), encoding="utf-8")  # fmt: skip
    print(md)


if __name__ == "__main__":
    main()
