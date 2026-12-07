"""Training curves of one COMMANDER run, read from its logs (no simulator code, no model loading).

    uv run python scripts/training_curves.py experiments/<run> --out docs/audit/<folder>

Reads `<run>/logs/train.jsonl` (LOGBOOK, D213) and writes:
- `<out>/<run>_curves.png`: 8 panels against decisions learned (stage borders marked): rollout return, explained
  variance, entropy, approx KL, clip fraction, BC-KL coefficient β and the BC-KL term, order-change share, and the
  periodic val-v2 evaluations next to nearest and do-nothing (with a 10-point moving average).
- `<out>/<run>_curves.json`: per stage the first / last / min / max of each curve, the eval summary (best, last,
  share of evals above do-nothing and above nearest) and the flat stretches of the eval curve.
Why a script: the report's plots must be reproducible from the delivered files alone.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PPO_KEYS = {
    "explained variance": "train_explained_variance",
    "entropy (−entropy loss)": "train_entropy_loss",
    "approx KL": "train_approx_kl",
    "clip fraction": "train_clip_fraction",
    "BC-KL coefficient β": "train_bc_kl_coef",
    "BC-KL term": "train_bc_kl",
    "rollout return (env units)": "rollout_ep_rew_mean",
    "order changes (share of unit-decisions)": "rollout_order_change_rate",
}


def read(run: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """(ppo updates, evals, stage ends) from the run's structured log."""
    ppo, evals, stages = [], [], []
    with open(run / "logs" / "train.jsonl", encoding="utf-8-sig") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("event") == "ppo_update":
                ppo.append(r)
            elif r.get("event") == "eval":
                evals.append(r)
            elif r.get("event") == "stage_end":
                stages.append(r)
    return ppo, evals, stages


def moving(x: np.ndarray, n: int) -> np.ndarray:
    """Trailing moving average (shorter window at the start)."""
    c = np.cumsum(np.insert(x, 0, 0.0))
    idx = np.arange(1, len(x) + 1)
    lo = np.maximum(idx - n, 0)
    return (c[idx] - c[lo]) / (idx - lo)


def series(ppo: list[dict], key: str) -> tuple[np.ndarray, np.ndarray]:
    """(decisions, value) for one PPO-update key; entropy is shown positive."""
    pts = [(r["time_total_timesteps"], r[key]) for r in ppo if r.get(key) is not None]
    if not pts and key == "train_approx_kl":  # logged only in the message text ("approx_kl 0.0170")
        found = [
            (r["time_total_timesteps"], re.search(r"approx_kl ([0-9.eE+-]+)", r["message"])) for r in ppo
        ]
        pts = [(t, float(m.group(1))) for t, m in found if m]
    if not pts:
        return np.zeros(0), np.zeros(0)
    x, y = (np.asarray(v, dtype=float) for v in zip(*pts, strict=True))
    return x, (-y if key == "train_entropy_loss" else y)


def stage_bounds(stages: list[dict]) -> list[tuple[str, float, float]]:
    """(name, first decision, last decision) per stage, from the stage_end records."""
    out, start = [], 0.0
    for s in stages:
        out.append((s["name"], start, start + s["decisions"]))
        start += s["decisions"]
    return out


def summarise(ppo: list[dict], evals: list[dict], bounds: list[tuple[str, float, float]]) -> dict:
    """Numbers for the report: per-stage curve stats, eval summary, flat stretches."""
    out: dict = {"stages": {}}
    for name, a, b in bounds:
        st = {}
        for label, key in PPO_KEYS.items():
            x, y = series(ppo, key)
            m = (x > a) & (x <= b)
            if m.any():
                ys = y[m]
                k = max(len(ys) // 10, 1)
                st[label] = {"first10%": float(ys[:k].mean()), "last10%": float(ys[-k:].mean()),
                             "min": float(ys.min()), "max": float(ys.max())}  # fmt: skip
        out["stages"][name] = st
    d = np.array([e["decisions"] for e in evals], dtype=float)
    ret = np.array([e["return_mean"] for e in evals])
    near = np.array([e["baselines"]["nearest"] for e in evals])
    dn = np.array([e["baselines"]["do_nothing"] for e in evals])
    best = int(ret.argmax())
    sm = moving(ret, 10)
    out["eval"] = {
        "n": len(evals),
        "entries": "12 val_v2 entries, every ~25k decisions",
        "first": float(ret[0]), "last": float(ret[-1]), "best": float(ret[best]), "best_at": float(d[best]),
        "last20_mean": float(ret[-20:].mean()), "first20_mean": float(ret[:20].mean()),
        "nearest": float(near[-1]), "do_nothing": float(dn[-1]),
        "share_above_do_nothing": float((ret > dn).mean()), "share_above_nearest": float((ret > near).mean()),
        "per_stage_mean": {n: float(ret[(d > a) & (d <= b)].mean()) for n, a, b in bounds if ((d > a) & (d <= b)).any()},
        "moving10_max": float(sm.max()), "moving10_max_at": float(d[int(sm.argmax())]),
        "burned_ha_first20": float(np.mean([e["burned_ha_mean"] for e in evals[:20]])),
        "burned_ha_last20": float(np.mean([e["burned_ha_mean"] for e in evals[-20:]])),
        "escape_rate_max": float(max(e["escape_rate"] for e in evals)),
    }  # fmt: skip
    return out


def plot(ppo: list[dict], evals: list[dict], bounds: list, title: str, path: Path) -> None:
    """3×3 panels; stage borders as dotted lines."""
    fig, axes = plt.subplots(3, 3, figsize=(15, 11), constrained_layout=True)
    panels = list(PPO_KEYS.items())
    for ax, (label, key) in zip(axes.flat[:8], panels, strict=False):
        x, y = series(ppo, key)
        ax.plot(x / 1e6, y, lw=0.5, color="#9aa4b2")
        if len(y):
            ax.plot(x / 1e6, moving(y, 25), lw=1.6, color="#1f5fa8")
        ax.set_title(label, fontsize=10)
        if key == "train_approx_kl":
            ax.axhline(0.15, color="#c0392b", lw=0.8, ls="--", label="target_kl 0.15")
            ax.legend(fontsize=8)
    ax = axes.flat[8]
    d = np.array([e["decisions"] for e in evals]) / 1e6
    ret = np.array([e["return_mean"] for e in evals])
    ax.plot(d, ret, lw=0.6, color="#9aa4b2", label="PPO (each eval)")
    ax.plot(d, moving(ret, 10), lw=1.8, color="#1f5fa8", label="PPO (10-eval mean)")
    ax.axhline(evals[-1]["baselines"]["nearest"], color="#27ae60", ls="--", lw=1.2, label="nearest")
    ax.axhline(evals[-1]["baselines"]["do_nothing"], color="#c0392b", ls="--", lw=1.2, label="do-nothing")
    ax.set_title("val-v2 eval, 12 fires (mean return)", fontsize=10)
    ax.legend(fontsize=8)
    for a in axes.flat:
        for _, _, b in bounds[:-1]:
            a.axvline(b / 1e6, color="#555", ls=":", lw=0.8)
        a.set_xlabel("decisions learned (M)", fontsize=8)
        a.tick_params(labelsize=8)
        a.grid(alpha=0.25)
    fig.suptitle(title + "  ·  dotted lines: calm | windy | full", fontsize=12)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    ppo, evals, stages = read(args.run)
    bounds = stage_bounds(stages)
    args.out.mkdir(parents=True, exist_ok=True)
    name = args.run.name
    plot(
        ppo,
        evals,
        bounds,
        f"{name} (seed {(args.run / 'seed.txt').read_text().strip()})",
        args.out / f"{name}_curves.png",
    )
    summary = summarise(ppo, evals, bounds)
    (args.out / f"{name}_curves.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
