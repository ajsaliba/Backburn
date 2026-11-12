"""Day-1 fallback viewer (PROJECT.md §9): matplotlib top-down animation of one episode.

uv run python -m src.env.debug_view --policy nearest --seed 0            → docs/figures/debug_nearest_s0.gif
uv run python -m src.env.debug_view --policy do_nothing --seed 3 --synthetic
"""

from __future__ import annotations

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402

from src.config import ROOT  # noqa: E402
from src.contract import CELL_SIZE_M, CellState  # noqa: E402
from src.mapprep.preview import hillshade  # noqa: E402

STATE_RGB = {
    CellState.BURNING: (1.0, 0.35, 0.0),
    CellState.BURNED: (0.12, 0.10, 0.10),
    CellState.WET: (0.25, 0.55, 1.0),
    CellState.FIREBREAK: (0.55, 0.35, 0.15),
}
LANDCOVER_RGB = {10: (0.22, 0.45, 0.22), 20: (0.55, 0.60, 0.25), 30: (0.85, 0.80, 0.50), 40: (0.90, 0.68, 0.38),
                 50: (0.75, 0.25, 0.20), 60: (0.70, 0.66, 0.60), 80: (0.25, 0.50, 0.85)}  # fmt: skip
UNIT_STYLE = {"heli": ("^", "white"), "crew": ("s", "yellow"), "drone": ("o", "cyan")}


def state_to_rgb(state: np.ndarray, window) -> np.ndarray:
    """RGB image: land cover shaded by terrain, overlaid with fire states."""
    shade = 0.55 + 0.45 * hillshade(window.elevation)[..., None]
    rgb = np.zeros(state.shape + (3,))
    for code, color in LANDCOVER_RGB.items():
        rgb[window.landcover == code] = color
    rgb *= shade
    for s, color in STATE_RGB.items():
        rgb[state == s] = color
    return (np.clip(rgb, 0, 1) * 255).astype(np.uint8)


def main() -> None:
    from src.env.wildfire_env import WildfireEnv
    from src.policies import get_policy, policy_names

    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", default="nearest", choices=policy_names())
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()

    env = WildfireEnv(map_source="synthetic" if args.synthetic else "auto")
    obs, _ = env.reset(seed=args.seed)
    rng = np.random.default_rng(args.seed)
    policy = get_policy(args.policy)
    frames, done = [], False
    while not done:
        obs, _, term, trunc, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        frames.append((env.fire.state.copy(), info["units"], env.t, info["burned_ha"], info["value_lost"]))
        done = term or trunc

    fig, ax = plt.subplots(figsize=(6, 6))

    def draw(i: int):
        state, units, t, ha, value = frames[i]
        ax.clear()
        ax.imshow(state_to_rgb(state, env.window))
        for u in units:
            marker, color = UNIT_STYLE[u["type"]]
            ax.scatter(
                u["x"] / CELL_SIZE_M, u["y"] / CELL_SIZE_M, marker=marker, c=color, edgecolors="black", s=60
            )
        ax.set_xlim(0, 128)
        ax.set_ylim(128, 0)
        ax.set_title(f"{args.policy} · t={t} min · {ha:.1f} ha · value lost {value:.0f}")
        ax.set_xticks([])
        ax.set_yticks([])

    out = ROOT / "docs" / "figures" / f"debug_{args.policy}_s{args.seed}.gif"
    out.parent.mkdir(parents=True, exist_ok=True)
    FuncAnimation(fig, draw, frames=len(frames)).save(out, writer=PillowWriter(fps=6))
    print(f"wrote {out.relative_to(ROOT)} ({len(frames)} decisions, final {frames[-1][3]:.1f} ha)")


if __name__ == "__main__":
    main()
