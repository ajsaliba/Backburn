"""Report figure: the val-v2 ladder (every commander − nearest, paired 95 % CI over the 60 val-v2 fires).

    uv run python experiments/20261207-0930_test2/figures.py

Reads existing episodes.csv files only; writes docs/report/figures/val_v2_ladder.png (new file).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_test2 as a  # noqa: E402

LADDER = {
    "L1 = lookahead(R1) (final)": ("20261206-0016_sweep_R1_lookahead_val_v2", "lookahead"),
    "lookahead(U1)": ("20261206-2140_lookahead_U1_val_v2", "lookahead"),
    "lookahead(U1b)": ("20261206-2220_lookahead_U1b_val_v2", "lookahead"),
    "lookahead(PPO best), Phase 3.1": ("20261205-1359_phase3_lookahead_val_v2", "lookahead"),
    "lookahead(B best)": ("20261207-0911_lookahead_B84k_val_v2", "lookahead"),
    "B best (PPO on U1b)": ("20261207-0910_longrun_B_best84k_val_v2", "Bbest"),
    "U1b (unit-centric, imitation)": ("20261206-2215_unitnet_U1b_val_v2", "U1b"),
    "U1": ("20261206-2215_unitnet_U1b_val_v2", "U1"),
    "line_ahead (rule)": ("20261205-1300_validation_val_v2_baselines", "line_ahead"),
    "R1 (fine-tuned)": ("20261206-0016_sweep_R1_val_v2", "R1"),
    "lab PPO best (72 h)": ("20261205-1300_validation_val_v2_ppo_full_3366240", "ppo_full_3366240"),
    "MDP Q-learning": ("20261205-1300_validation_val_v2_baselines", "mdp_q"),
    "MDP value iteration": ("20261205-1300_validation_val_v2_baselines", "mdp_vi"),
    "do-nothing": ("20261205-1300_validation_val_v2_baselines", "do_nothing"),
}


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    base = a._rows(a.EXP / "20261205-1300_validation_val_v2_baselines" / "episodes.csv", "nearest")["nearest"]
    fires = list(base)
    near = np.array([float(base[k]["episode_return"]) for k in fires])
    rows = []
    for name, (folder, pol) in LADDER.items():
        r = a._rows(a.EXP / folder / "episodes.csv", pol)[pol]
        assert set(r) == set(fires), name
        rows.append((name, a.ci(np.array([float(r[k]["episode_return"]) for k in fires]) - near)))
    fig, ax = plt.subplots(figsize=(9, 6))
    y = np.arange(len(rows))[::-1]
    for yi, (_, c) in zip(y, rows, strict=True):
        col = "#2a7" if c["lo"] > 0 else ("#c44" if c["hi"] < 0 else "#888")
        ax.errorbar(c["mean"], yi, xerr=[[c["mean"] - c["lo"]], [c["hi"] - c["mean"]]], fmt="o", color=col, capsize=3)
    ax.axvline(0, color="k", lw=0.8)
    ax.set_yticks(y, [n for n, _ in rows])
    ax.set_xscale("symlog", linthresh=0.5)
    ax.set_xlabel("mean return per fire − nearest (paired 95 % CI, 60 val-v2 fires; > 0 = better than nearest)")
    ax.set_title("Validation ladder (val-v2; nearest −1.085). Grey = tie with nearest, red = worse")
    fig.tight_layout()
    out = a.ROOT / "docs/report/figures"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "val_v2_ladder.png", dpi=130)
    for n, c in rows:
        print(f"{n:34s} {a.fmt(c)}")


if __name__ == "__main__":
    main()
