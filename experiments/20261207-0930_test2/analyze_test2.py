"""Second test use (2026-12-07): tables, paired 95 % CIs and figures, following TEST2_RULES_2026-12-07.md.

    uv run python experiments/20261207-0930_test2/analyze_test2.py [--write]

Reads only existing episodes.csv files (all policies are deterministic on frozen fires). With --write:
docs/audit/fine_tuning/TEST2_2026-12-07.md, test2.json here, and two figures in docs/report/figures/ (new files).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP = ROOT / "experiments"
ORDER = ["L1", "LA_U1b", "U1b", "Bbest", "R1", "ppo_full_3366240", "mdp_q", "mdp_vi", "nearest", "line_ahead",
         "do_nothing"]  # fmt: skip
SHOW = {"L1": "L1 = lookahead(R1) (final)", "LA_U1b": "lookahead(U1b)", "U1b": "U1b (unit-centric net)",
        "Bbest": "B best (PPO on U1b)", "R1": "R1 (fine-tuned)", "ppo_full_3366240": "lab PPO best (72 h)",
        "mdp_q": "MDP Q-learning", "mdp_vi": "MDP value iteration", "nearest": "nearest (rule)",
        "line_ahead": "line_ahead (rule)", "do_nothing": "do-nothing"}  # fmt: skip
SETS = {"test_v2": "testv2", "test": "test"}
FIRST = {"test_v2": ("20261205-1420_validation_test_v2_baselines", "20261205-1420_validation_test_v2_ppo_full_3366240"),
         "test": ("20261205-1420_validation_test_baselines", "20261205-1420_validation_test_ppo_full_3366240")}  # fmt: skip
VAL = {"L1": ("20261206-0016_sweep_R1_lookahead_val_v2", "lookahead"),
       "LA_U1b": ("20261206-2220_lookahead_U1b_val_v2", "lookahead"),
       "U1b": ("20261206-2215_unitnet_U1b_val_v2", "U1b"), "Bbest": ("20261207-0910_longrun_B_best84k_val_v2", "Bbest"),
       "R1": ("20261206-0016_sweep_R1_val_v2", "R1"),
       "ppo_full_3366240": ("20261205-1300_validation_val_v2_ppo_full_3366240", "ppo_full_3366240"),
       **{p: ("20261205-1300_validation_val_v2_baselines", p) for p in
          ("mdp_q", "mdp_vi", "nearest", "line_ahead", "do_nothing")}}  # fmt: skip


def _rows(path: Path, policy: str | None = None) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if policy is None or r["policy"] == policy:
                out.setdefault(r["policy"], {})[r["scenario"]] = r
    return out


def _load(s: str) -> dict[str, dict[str, dict]]:
    tag = SETS[s]
    pol: dict[str, dict[str, dict]] = {}
    for part in ("base", "ppo", "R1", "U1b", "Bbest"):
        if (tag, part) == ("test", "U1b"):  # the first try hung (ABANDONED.txt): the rerun is the result
            part = "U1b_rerun1"
        pol.update(_rows(EXP / f"20261207-0930_test2_{tag}_{part}" / "episodes.csv"))
    pol["L1"] = _rows(EXP / f"20261207-0930_test2_{tag}_L1" / "episodes.csv")["lookahead"]
    # LA(U1b): test-v2 only, from the rerun (the first run hung at 57/60: ABANDONED.txt); dropped on the hard test
    # (team 2026-12-07, before any hard-test result, for a shorter run).
    rerun = EXP / f"20261207-0930_test2_{tag}_LA_U1b_rerun3" / "episodes.csv"  # rerun1 stopped by hand, rerun2 lost to a bluescreen (ABANDONED)
    if s == "test_v2" and rerun.exists():
        pol["LA_U1b"] = _rows(rerun)["lookahead"]
    return pol


def ci(d: np.ndarray) -> dict:
    n, m = len(d), float(d.mean())
    half = float(stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return {"n": n, "mean": m, "lo": m - half, "hi": m + half, "wins": int((d > 1e-9).sum()),
            "losses": int((d < -1e-9).sum())}  # fmt: skip


def verdict(c: dict) -> str:
    return "**beats**" if c["lo"] > 0 else ("loses" if c["hi"] < 0 else "tie")


def fmt(c: dict) -> str:
    return f"{c['mean']:+.3f} ({c['lo']:+.3f} … {c['hi']:+.3f}) {c['wins']}/{c['losses']} {verdict(c)}"


def _reproduce(s: str, pol: dict) -> list[str]:
    """Per-fire equality with the first test use for the six policies it also ran."""
    first = {}
    for folder in FIRST[s]:
        first.update(_rows(EXP / folder / "episodes.csv"))
    lines = []
    for p in ("nearest", "line_ahead", "do_nothing", "mdp_q", "mdp_vi", "ppo_full_3366240"):
        a = np.array([float(pol[p][k]["episode_return"]) for k in first[p]])
        b = np.array([float(first[p][k]["episode_return"]) for k in first[p]])
        same = bool(np.allclose(a, b, atol=1e-9))
        lines.append(f"| {p} | {b.mean():+.3f} | {a.mean():+.3f} | {'identical on all 60 fires' if same else '**DIFFERS**'} |")
    return lines


def _groups(s: str, fires: list[str], row: dict) -> list[tuple[str, list[int]]]:
    key, labels = ("stage_bin", ["calm", "windy", "full"]) if s == "test_v2" else ("wind_bin", ["<6", ">=6"])
    g = [(f"{'band' if s == 'test_v2' else 'wind'} {lab}", [i for i, k in enumerate(fires) if row[k][key] == lab])
         for lab in labels]  # fmt: skip
    return [x for x in g if x[1]]


def analyse(s: str) -> dict:
    pol = _load(s)
    fires = list(pol["nearest"])
    order = [p for p in ORDER if p in pol]
    assert len(fires) == 60 and all(set(pol[p]) == set(fires) for p in order), f"{s}: fire sets differ"
    ret = {p: np.array([float(pol[p][k]["episode_return"]) for k in fires]) for p in order}
    row = pol["nearest"]
    groups = _groups(s, fires, row)
    res = {"set": s, "fires": fires, "order": order, "means": {}, "pairs": {}, "reproduce": _reproduce(s, pol)}
    for p in order:
        r = pol[p]
        res["means"][p] = {**ci(ret[p]),
                           "burned_ha": float(np.mean([float(r[k]["burned_ha"]) for k in fires])),
                           "escaped_pct": 100 * float(np.mean([r[k]["escaped"] == "True" for k in fires])),
                           "fire_out_pct": 100 * float(np.mean([r[k]["fire_out"] == "True" for k in fires])),
                           "crews_caught": int(sum(int(r[k]["crews_caught"]) for k in fires))}  # fmt: skip
    for ref in ("nearest", "ppo_full_3366240"):
        for p in order:
            if p == ref:
                continue
            d = ret[p] - ret[ref]
            big = int(np.argmax(np.abs(d)))
            res["pairs"][f"{p}|{ref}"] = {"all": ci(d), "without": ci(np.delete(d, big)), "biggest_fire": fires[big],
                                         "biggest_diff": float(d[big]),
                                         **{lab: ci(d[idx]) for lab, idx in groups}}  # fmt: skip
    for a, b in (("L1", "LA_U1b"), ("L1", "line_ahead"), ("Bbest", "U1b"), ("U1b", "R1"), ("LA_U1b", "U1b"),
                 ("L1", "R1")):  # fmt: skip
        if a not in ret or b not in ret:
            continue
        d = ret[a] - ret[b]
        big = int(np.argmax(np.abs(d)))
        res["pairs"][f"{a}|{b}"] = {"all": ci(d), "without": ci(np.delete(d, big)), "biggest_fire": fires[big],
                                   "biggest_diff": float(d[big])}  # fmt: skip
    res["groups"] = [lab for lab, _ in groups]
    res["returns"] = {p: ret[p].tolist() for p in order}
    return res


def val_means() -> dict[str, float]:
    out = {}
    for p, (folder, name) in VAL.items():
        r = _rows(EXP / folder / "episodes.csv", name)[name]
        out[p] = float(np.mean([float(x["episode_return"]) for x in r.values()]))
    return out


def _figure(res: dict, val: dict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for ax, s in zip(axes, ("test_v2", "test"), strict=True):
        nan = {"mean": np.nan, "lo": np.nan, "hi": np.nan}
        pairs = [res[s]["pairs"].get(f"{p}|nearest", {"all": nan})["all"] for p in ORDER if p != "nearest"]
        names = [SHOW[p] for p in ORDER if p != "nearest"]
        y = np.arange(len(pairs))[::-1]
        m = np.array([c["mean"] for c in pairs])
        lo, hi = m - np.array([c["lo"] for c in pairs]), np.array([c["hi"] for c in pairs]) - m
        col = ["#2a7" if c["lo"] > 0 else ("#c44" if c["hi"] < 0 else "#888") for c in pairs]
        for i in range(len(m)):  # one colour per point: errorbar takes a single ecolor
            ax.errorbar(m[i], y[i], xerr=[[lo[i]], [hi[i]]], fmt="none", ecolor=col[i], capsize=3)
        ax.scatter(m, y, c=col, zorder=3)
        ax.axvline(0, color="k", lw=0.8)
        ax.set_yticks(y, names if s == "test_v2" else [""] * len(names))
        ax.set_title(f"{'test-v2' if s == 'test_v2' else 'hard v1 test'}: policy − nearest (95 % CI, 60 fires)")
        ax.set_xlabel("difference in mean return per fire (higher = better)")
        if s == "test":
            ax.set_xscale("symlog", linthresh=1)
    fig.suptitle("Second test use (after fine-tuning, chosen on val), 2026-12-07 · green = beats, red = loses, grey = tie")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _md(res: dict, val: dict) -> str:
    out = ["# Second test use (after fine-tuning, chosen on val): 2026-12-07", "",
           "Rules written and committed **before** the run: [`TEST2_RULES_2026-12-07.md`](TEST2_RULES_2026-12-07.md)"
           " (commit 94fbea1). Shown **next to** the first test use of 2026-12-05"
           " ([`TRAINING_VALIDATION_2026-12-05.md`](../TRAINING_VALIDATION_2026-12-05.md) §5), never instead of it."
           " Run folders: `experiments/20261207-0930_test2*` (local). Paired 95 % t-intervals over the same fires;"
           " w/l = fires better / worse; **beats** = CI entirely above 0.", ""]  # fmt: skip
    for s in ("test_v2", "test"):
        r = res[s]
        title = "test-v2 (headline; all winds < 6 m/s)" if s == "test_v2" else "hard v1 test (secondary; escape-dominated)"
        out += [f"## {title}", "", "### Same as the first test use?", "",
                "| policy | Dec 5 mean | today | per fire |", "|---|---|---|---|", *r["reproduce"], "",
                "### Results", "",
                "| policy | val-v2 mean | test mean (95 % CI) | burned ha | escaped % | fires out % | crews caught |",
                "|---|---|---|---|---|---|---|"]  # fmt: skip
        for p in ORDER:
            if p not in r["order"]:
                out.append(f"| {SHOW[p]} | {val[p]:+.3f} | not tested on this set (dropped, team 2026-12-07) | | | | |")
                continue
            m = r["means"][p]
            out.append(f"| {SHOW[p]} | {val[p]:+.3f} | {m['mean']:+.3f} ({m['lo']:+.3f} … {m['hi']:+.3f}) | "
                       f"{m['burned_ha']:.1f} | {m['escaped_pct']:.0f} | {m['fire_out_pct']:.0f} | {m['crews_caught']} |")  # fmt: skip
        for ref in ("nearest", "ppo_full_3366240"):
            out += ["", f"### Paired: policy − {SHOW[ref]}", "",
                    "| policy | all 60 | without the biggest single fire | " + " | ".join(r["groups"]) + " |",
                    "|---|---|---|" + "---|" * len(r["groups"])]  # fmt: skip
            for p in r["order"]:
                if p == ref:
                    continue
                q = r["pairs"][f"{p}|{ref}"]
                out.append(f"| {SHOW[p]} | {fmt(q['all'])} | {fmt(q['without'])} (drops `{q['biggest_fire']}`, "
                           f"{q['biggest_diff']:+.2f}) | " + " | ".join(fmt(q[g]) for g in r["groups"]) + " |")  # fmt: skip
        out += ["", "### Other pairs", "", "| pair | all 60 | without the biggest single fire |", "|---|---|---|"]
        for a, b in (("L1", "LA_U1b"), ("L1", "line_ahead"), ("L1", "R1"), ("LA_U1b", "U1b"), ("Bbest", "U1b"),
                     ("U1b", "R1")):  # fmt: skip
            if f"{a}|{b}" not in r["pairs"]:
                continue
            q = r["pairs"][f"{a}|{b}"]
            out.append(f"| {SHOW[a]} − {SHOW[b]} | {fmt(q['all'])} | {fmt(q['without'])} (drops `{q['biggest_fire']}`) |")
        out.append("")
    out += ["![paired differences vs nearest](../../report/figures/test2_vs_nearest.png)", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--sets", nargs="*", default=["test_v2", "test"])
    args = ap.parse_args()
    val = val_means()
    res = {s: analyse(s) for s in args.sets}
    for s in args.sets:
        print(s, *res[s]["reproduce"], sep="\n")
        for p in res[s]["order"]:
            m = res[s]["means"][p]
            print(f"  {p:18s} {m['mean']:+.3f}  vs nearest {fmt(res[s]['pairs'][f'{p}|nearest']['all']) if p != 'nearest' else ''}")
    if args.write and set(args.sets) == {"test_v2", "test"}:
        (ROOT / "docs/audit/fine_tuning/TEST2_2026-12-07.md").write_text(_md(res, val), encoding="utf-8")
        (HERE / "test2.json").write_text(json.dumps({"val_v2_means": val, **res}, indent=1), encoding="utf-8")
        fig = ROOT / "docs/report/figures"
        fig.mkdir(parents=True, exist_ok=True)
        _figure(res, val, fig / "test2_vs_nearest.png")
        print("written")


if __name__ == "__main__":
    main()
