"""Phase 2 tables: paired differences with 95 % CIs (t over fires), plays vs the earlier validation episodes.

    python analyze.py plays <plays.csv> <earlier episodes.csv> <policy name in it>
    python analyze.py pair <episodes.csv A> <policy A> <episodes.csv B> <policy B>
"""

from __future__ import annotations

import csv
import json
import sys

import numpy as np
from scipy import stats


def _rows(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def ci(diff: np.ndarray) -> dict:
    """Mean, 95 % CI (t, n-1) and how many fires were better / worse."""
    n, m = len(diff), float(diff.mean())
    half = float(stats.t.ppf(0.975, n - 1) * diff.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return {"n": n, "mean": round(m, 4), "lo": round(m - half, 4), "hi": round(m + half, 4),
            "better": int((diff > 1e-9).sum()), "worse": int((diff < -1e-9).sum())}  # fmt: skip


def by_band(pairs: dict, stage: dict) -> dict:
    out = {"all": ci(np.array(list(pairs.values())))}
    for band in ("calm", "windy", "full"):
        d = np.array([v for k, v in pairs.items() if stage[k] == band])
        if len(d) > 1:
            out[band] = ci(d)
    return out


def plays(path: str, earlier: str, name: str) -> dict:
    rows = _rows(path)
    ret = {(r["scenario"], r["mode"]): float(r["episode_return"]) for r in rows}
    stage = {r["scenario"]: r["stage_bin"] for r in rows}
    scen = sorted(stage)
    modes = sorted({r["mode"] for r in rows if r["mode"] != "det"})
    det = {s: ret[(s, "det")] for s in scen}
    out = {"fires": len(scen), "det_mean": round(float(np.mean(list(det.values()))), 4)}
    for m in modes:
        out[f"{m}_mean"] = round(float(np.mean([ret[(s, m)] for s in scen])), 4)
    sto = {s: float(np.mean([ret[(s, m)] for m in modes])) for s in scen}
    out["stochastic_mean_of_samples"] = round(float(np.mean(list(sto.values()))), 4)
    out["stochastic_minus_det"] = by_band({s: sto[s] - det[s] for s in scen}, stage)
    out["each_sample_minus_det"] = {m: ci(np.array([ret[(s, m)] - det[s] for s in scen])) for m in modes}
    best = {s: max(ret[(s, m)] for m in modes) for s in scen}
    out["best_of_samples_minus_det (oracle, not a policy)"] = ci(np.array([best[s] - det[s] for s in scen]))
    sd = [np.std([ret[(s, m)] for m in modes], ddof=1) for s in scen]
    out["sample_sd_per_fire_mean"] = round(float(np.mean(sd)), 4)
    old = {r["scenario"]: float(r["episode_return"]) for r in _rows(earlier) if r["policy"] == name}
    common = [s for s in scen if s in old]
    out["det_vs_earlier_validation"] = {"fires": len(common),
                                        "max_abs_diff": max(abs(det[s] - old[s]) for s in common)}  # fmt: skip
    for key in ("choice_dims", "masked_taken", "unmasked_argmax_invalid"):
        out[f"det_{key}"] = sum(int(r[key]) for r in rows if r["mode"] == "det")
        out[f"all_{key}"] = sum(int(r[key]) for r in rows)
    return out


def pair(a_path: str, a: str, b_path: str, b: str) -> dict:
    ra = {r["scenario"]: r for r in _rows(a_path) if r["policy"] == a}
    rb = {r["scenario"]: r for r in _rows(b_path) if r["policy"] == b}
    common = sorted(set(ra) & set(rb))
    stage = {s: ra[s]["stage_bin"] for s in common}
    diff = {s: float(ra[s]["episode_return"]) - float(rb[s]["episode_return"]) for s in common}
    return {"a": a, "b": b, "a_mean": round(float(np.mean([float(ra[s]["episode_return"]) for s in common])), 4),
            "b_mean": round(float(np.mean([float(rb[s]["episode_return"]) for s in common])), 4),
            "a_minus_b": by_band(diff, stage)}  # fmt: skip


if __name__ == "__main__":
    fn = {"plays": plays, "pair": pair}[sys.argv[1]]
    print(json.dumps(fn(*sys.argv[2:]), indent=1))
