"""Report / slide figures (2026-12-07): training curves, reward-term breakdown, the val-v2 "journey".

    uv run python experiments/20261207-0930_test2/figures_extra.py

Reads existing logs and episodes.csv files only (TensorBoard event files, val-v2 / test-v2 folders). Writes NEW files
in docs/report/figures/ (PNG + the data behind each as CSV), each name ending in _2026-12-07, and refuses to overwrite
an existing one:

- training_curves.png / .csv   return, explained variance, entropy, KL, built-in eval for the lab run, R1, R2,
                                PPO-LEI round 1 (M1) and long run B
- reward_terms_val_v2.png / .csv, reward_terms_test_v2.png / .csv   mean of each reward term per policy
- journey_val_v2.png / .csv     val-v2 mean (95 % CI) of every method in the order it was built, nearest as a line
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_test2 as a  # noqa: E402

OUT = a.ROOT / "docs/report/figures"
E = a.EXP

# --- training runs: (label, folder, tb sub-folders in order) ---------------------------------------------------------
RUNS = [
    ("lab PPO (72 h, calm→windy→full)", "20261125-1532_commander", ["calm_0", "windy_0", "full_0"]),
    ("R1 (fine-tune of DAgger clone)", "20261205-1818_finetune_R1", ["finetune_R1_0"]),
    ("R2 (R1 settings, other β)", "20261206-0108_finetune_R2", ["finetune_R2_0"]),
    ("PPO-LEI round 1 (M1)", "20261206-1531_lei_r1_ppo", ["finetune_R1_0"]),
    ("long run B (PPO from U1b)", "20261207-0333_longrun_B_ppo", ["finetune_R1_0"]),
]
METRICS = [  # (tag, y label, sign, smooth window)
    ("rollout/ep_rew_mean", "training return (episode mean)", 1, 10),
    ("train/explained_variance", "critic explained variance", 1, 5),
    ("train/entropy_loss", "policy entropy (−entropy_loss)", -1, 1),
    ("train/approx_kl", "approx. KL per update", 1, 5),
    ("eval/return_mean", "built-in eval return (20 val fires)", 1, 1),
]

# --- reward terms ---------------------------------------------------------------------------------------------------
TERMS = [("term_value_lost", "value lost"), ("term_village_exposure", "village exposure"),
         ("term_burning_cells", "burning cell-min"), ("term_crew_caught", "crews caught"),
         ("term_heli_flight_min", "heli flight"), ("term_escape", "escape"), ("term_fire_out_bonus", "fire-out bonus")]
TERM_COL = ["#b2182b", "#ef8a62", "#fdb863", "#5e3c99", "#8c8c8c", "#000000", "#1b7837"]

VAL_TERMS = {  # label: (folder, policy)
    "L1 (final)": ("20261206-0016_sweep_R1_lookahead_val_v2", "lookahead"),
    "LA(U1b)": ("20261206-2220_lookahead_U1b_val_v2", "lookahead"),
    "U1b": ("20261206-2215_unitnet_U1b_val_v2", "U1b"),
    "B best": ("20261207-0910_longrun_B_best84k_val_v2", "Bbest"),
    "R1": ("20261206-0016_sweep_R1_val_v2", "R1"),
    "lab PPO best": ("20261205-1300_validation_val_v2_ppo_full_3366240", "ppo_full_3366240"),
    "MDP Q-learning": ("20261205-1300_validation_val_v2_baselines", "mdp_q"),
    "MDP value it.": ("20261205-1300_validation_val_v2_baselines", "mdp_vi"),
    "nearest": ("20261205-1300_validation_val_v2_baselines", "nearest"),
    "line_ahead": ("20261205-1300_validation_val_v2_baselines", "line_ahead"),
    "do-nothing": ("20261205-1300_validation_val_v2_baselines", "do_nothing"),
}
T2 = "20261207-0930_test2_testv2_"
TEST_TERMS = {
    "L1 (final)": (T2 + "L1", "lookahead"), "LA(U1b)": (T2 + "LA_U1b_rerun3", "lookahead"), "U1b": (T2 + "U1b", "U1b"),
    "B best": (T2 + "Bbest", "Bbest"), "R1": (T2 + "R1", "R1"), "lab PPO best": (T2 + "ppo", "ppo_full_3366240"),
    "MDP Q-learning": (T2 + "base", "mdp_q"), "MDP value it.": (T2 + "base", "mdp_vi"),
    "nearest": (T2 + "base", "nearest"), "line_ahead": (T2 + "base", "line_ahead"),
    "do-nothing": (T2 + "base", "do_nothing"),
}

# --- journey: every method in the order it was built (date, label, folder, policy, kind) -----------------------------
JOURNEY = [
    ("Oct–Nov", "do-nothing", "20261205-1300_validation_val_v2_baselines", "do_nothing", "rule"),
    ("Oct–Nov", "line_ahead (rule)", "20261205-1300_validation_val_v2_baselines", "line_ahead", "rule"),
    ("Nov 24", "MDP value iteration", "20261205-1300_validation_val_v2_baselines", "mdp_vi", "mdp"),
    ("Nov 24", "MDP Q-learning", "20261205-1300_validation_val_v2_baselines", "mdp_q", "mdp"),
    ("Nov 25–28", "lab PPO best (72 h)", "20261205-1300_validation_val_v2_ppo_full_3366240", "ppo_full_3366240", "pure"),
    ("Dec 5", "BC only (refit)", "20261205-1630_phase2_val_v2_bc_only", "bc_only", "pure"),
    ("Dec 5", "DAgger clone", "20261205-1540_phase3_val_v2_dagger_clones", "fit3_keep4", "pure"),
    ("Dec 5", "lookahead(lab PPO)", "20261205-1359_phase3_lookahead_val_v2", "lookahead", "lookahead"),
    ("Dec 5", "R1 (PPO fine-tune)", "20261206-0016_sweep_R1_val_v2", "R1", "pure"),
    ("Dec 6", "L1 = lookahead(R1)", "20261206-0016_sweep_R1_lookahead_val_v2", "lookahead", "lookahead"),
    ("Dec 6", "R2", "20261206-1121_sweep_R2_val_v2", "R2", "pure"),
    ("Dec 6", "lookahead(R2)", "20261206-1121_sweep_R2_lookahead_val_v2", "lookahead", "lookahead"),
    ("Dec 6", "PPO-LEI round 1 (M1)", "20261206-1835_lei_r1_val_v2", "M1", "pure"),
    ("Dec 6", "lookahead(M1)", "20261206-1839_lei_r1_lookahead_val_v2", "lookahead", "lookahead"),
    ("Dec 6", "U1 (unit-centric)", "20261206-2020_unitnet_val_v2", "U1", "pure"),
    ("Dec 6", "lookahead(U1)", "20261206-2140_lookahead_U1_val_v2", "lookahead", "lookahead"),
    ("Dec 6", "U1b", "20261206-2215_unitnet_U1b_val_v2", "U1b", "pure"),
    ("Dec 6", "lookahead(U1b)", "20261206-2220_lookahead_U1b_val_v2", "lookahead", "lookahead"),
    ("Dec 7", "B best (PPO from U1b)", "20261207-0910_longrun_B_best84k_val_v2", "Bbest", "pure"),
    ("Dec 7", "lookahead(B best)", "20261207-0911_lookahead_B84k_val_v2", "lookahead", "lookahead"),
]
KIND = {"rule": ("s", "#666666"), "mdp": ("D", "#8c6d31"), "pure": ("o", "#2166ac"), "lookahead": ("^", "#d6604d")}


def _new(name: str) -> Path:
    """Path of a new output file; refuses to overwrite (fallback rule)."""
    stem, ext = name.rsplit(".", 1)
    p = OUT / f"{stem}_2026-12-07.{ext}"  # first drafts (no date, stacked bars on a log axis) are left as they are
    if p.exists():
        raise SystemExit(f"{p} exists: never overwritten (fallback rule); write to a new name")
    return p


def _scalars(folder: str, subs: list[str], tag: str) -> tuple[np.ndarray, np.ndarray]:
    """Steps and values of one TensorBoard tag. Steps are already cumulative across stages. After a crash-safe resume
    the run restarts from its last checkpoint: the points written after the restart replace the older ones."""
    from tensorboard.backend.event_processing.event_accumulator import EventAccumulator

    pts: list[tuple[int, float]] = []
    for s in subs:
        ea = EventAccumulator(str(E / folder / "tb" / s), size_guidance={"scalars": 0})
        ea.Reload()
        if tag not in ea.Tags()["scalars"]:
            continue
        for e in ea.Scalars(tag):
            while pts and pts[-1][0] >= e.step:
                pts.pop()
            pts.append((e.step, e.value))
    return np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float)


def _smooth(y: np.ndarray, k: int) -> np.ndarray:
    if k <= 1 or len(y) < k:
        return y
    return np.convolve(y, np.ones(k) / k, mode="valid")


def training_curves(plt) -> None:
    fig, axes = plt.subplots(len(METRICS), 2, figsize=(13, 15), gridspec_kw={"width_ratios": [1.2, 1]})
    rows = []
    cols = ["#444444", "#2166ac", "#67a9cf", "#d6604d", "#1b7837"]
    for ri, (tag, ylab, sign, k) in enumerate(METRICS):
        for (label, folder, subs), c in zip(RUNS, cols, strict=True):
            x, y = _scalars(folder, subs, tag)
            if len(x) == 0:
                continue
            y = sign * y
            rows += [(label, tag, int(xi), float(yi)) for xi, yi in zip(x, y, strict=True)]
            ax = axes[ri, 0] if folder.endswith("commander") else axes[ri, 1]
            ys = _smooth(y, k)
            ax.plot(x[len(x) - len(ys):], ys, color=c, lw=1.4, label=label, marker="o" if tag.startswith("eval") else None,
                    ms=3)
            if tag == "eval/return_mean":
                _, near = _scalars(folder, subs, "eval/nearest_return_mean")
                if len(near):
                    ax.axhline(float(np.mean(near)), color=c, ls=":", lw=1)
        for ax in axes[ri]:
            ax.set_ylabel(ylab, fontsize=9)
            ax.grid(alpha=0.3)
    axes[0, 0].set_title("lab PPO run (stages end to end)")
    axes[0, 1].set_title("fine-tunes (R1, R2, LEI round 1, long run B)")
    axes[-1, 0].set_xlabel("decisions (environment steps)")
    axes[-1, 1].set_xlabel("decisions (environment steps)")
    axes[0, 1].legend(fontsize=8)
    axes[0, 0].legend(fontsize=8)
    axes[-1, 1].text(0.01, 0.02, "dotted = nearest on the same eval fires", transform=axes[-1, 1].transAxes, fontsize=8)
    fig.suptitle("Training curves (smoothed; raw values in training_curves.csv)")
    fig.tight_layout()
    fig.savefig(_new("training_curves.png"), dpi=120)
    plt.close(fig)
    with _new("training_curves.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["run", "tag", "decisions", "value"])
        w.writerows(rows)


def reward_terms(plt, table: dict, name: str, title: str) -> None:
    data = {}
    for label, (folder, pol) in table.items():
        r = a._rows(E / folder / "episodes.csv", pol)[pol]
        data[label] = [float(np.mean([float(x[t]) for x in r.values()])) for t, _ in TERMS]
    fig, ax = plt.subplots(figsize=(11, 6))
    labels = list(data)
    y = np.arange(len(labels))[::-1]
    neg = np.zeros(len(labels))
    pos = np.zeros(len(labels))
    for ti, (_, tname) in enumerate(TERMS):
        v = np.array([data[lab][ti] for lab in labels])
        left = np.where(v < 0, neg, pos)
        ax.barh(y, v, left=left, color=TERM_COL[ti], label=tname, height=0.7)
        neg += np.minimum(v, 0)
        pos += np.maximum(v, 0)
    tot = [sum(data[lab]) for lab in labels]
    ax.scatter(tot, y, color="white", edgecolor="k", zorder=3, s=25, label="total return")
    ax.axvline(0, color="k", lw=0.8)
    ax.set_yticks(y, labels)
    ax.set_xlabel("mean per fire (reward units; < 0 = cost, > 0 = bonus); dot = total return")
    ax.set_title(title)
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(_new(f"{name}.png"), dpi=130)
    plt.close(fig)
    with _new(f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["policy"] + [t for t, _ in TERMS] + ["total"])
        for lab in labels:
            w.writerow([lab] + [f"{v:.5f}" for v in data[lab]] + [f"{sum(data[lab]):.5f}"])


def journey(plt) -> None:
    base = a._rows(E / "20261205-1300_validation_val_v2_baselines" / "episodes.csv", "nearest")["nearest"]
    fires = list(base)
    near = np.array([float(base[k]["episode_return"]) for k in fires])
    out = []
    for date, label, folder, pol, kind in JOURNEY:
        r = a._rows(E / folder / "episodes.csv", pol)[pol]
        assert set(r) == set(fires), label
        v = np.array([float(r[k]["episode_return"]) for k in fires])
        out.append((date, label, kind, a.ci(v), a.ci(v - near)))
    fig, ax = plt.subplots(figsize=(13, 6))
    x = np.arange(len(out))
    for xi, (_, _, kind, c, _) in zip(x, out, strict=True):
        m, col = KIND[kind]
        ax.errorbar(xi, c["mean"], yerr=[[c["mean"] - c["lo"]], [c["hi"] - c["mean"]]], fmt=m, color=col, capsize=3)
    nm = a.ci(near)
    ax.axhspan(nm["lo"], nm["hi"], color="#2a7", alpha=0.12)
    ax.axhline(nm["mean"], color="#2a7", lw=1.2, ls="--", label=f"nearest {nm['mean']:.3f} (band = its 95 % CI)")
    ax.set_xticks(x, [f"{lab}\n{d}" for d, lab, *_ in out], rotation=60, ha="right", fontsize=8)
    for k, (m, col) in KIND.items():
        ax.scatter([], [], marker=m, color=col, label={"rule": "rule", "mdp": "abstract MDP", "pure": "network alone",
                                                         "lookahead": "network + lookahead"}[k])
    ax.set_ylabel("val-v2 mean return per fire (95 % CI, 60 fires)")
    ax.set_title("The journey on val-v2, in the order methods were built (higher = better)")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(_new("journey_val_v2.png"), dpi=130)
    plt.close(fig)
    with _new("journey_val_v2.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "method", "kind", "mean", "lo", "hi", "minus_nearest", "mn_lo", "mn_hi"])
        for d, lab, kind, c, p in out:
            w.writerow([d, lab, kind] + [f"{c[k]:.4f}" for k in ("mean", "lo", "hi")]
                       + [f"{p[k]:.4f}" for k in ("mean", "lo", "hi")])
            print(f"{lab:28s} {c['mean']:+.3f}  − nearest {p['mean']:+.3f} ({p['lo']:+.3f} … {p['hi']:+.3f})")


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:] or ["curves", "terms_val", "terms_test", "journey"]
    if "curves" in only:
        training_curves(plt)
    if "terms_val" in only:
        reward_terms(plt, VAL_TERMS, "reward_terms_val_v2", "Reward terms per policy, val-v2 (60 fires)")
    if "terms_test" in only:
        reward_terms(plt, TEST_TERMS, "reward_terms_test_v2", "Reward terms per policy, test-v2 (60 fires, 2nd test use)")
    if "journey" in only:
        journey(plt)


if __name__ == "__main__":
    main()
