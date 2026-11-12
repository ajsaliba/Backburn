"""Figure: where training fires can start on the 384² tiles (SIM-V2, D90), vs the old 256² tiles.

A training fire's first ignition must leave room for a centred W × W window (scenario.sample_scenario), so on a
256² tile with W = 192 every fire started in the central 65 × 65 cells; on a 384² tile the region is 193 × 193.

Three panels, one training fire each: the whole tile (shaded relief + land cover), the old start box (dashed), the new
start region (solid), 400 start points drawn with the sampler's own weights, the fire's 192 window and what it burned in
6 h with no response (do-nothing). The three fires are the first acceptance training seeds (50,000 …) whose tile is
384² and whose start lies outside the old box; map variation is off so the window lines up with the tile.
Also counts, over the 60 acceptance training seeds, how many start outside the old box.

    uv run python scripts/figure_tiles384.py   → docs/audit/simv2/tiles384_training_starts.png + .json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.contract import CellState  # noqa: E402
from src.env.scenario import _ignition_weights  # noqa: E402  (the sampler's own start weights)
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.mapprep.preview import LANDCOVER_COLORS, hillshade  # noqa: E402
from src.policies import get_policy  # noqa: E402

OUT = ROOT / "docs" / "audit" / "simv2" / "tiles384_training_starts"
SEED0, SEEDS, OLD_TILE = 50_000, 60, 256
OVERRIDES = {"scenario": {"variation": {"enabled": False}}}


def current_tile(env: WildfireEnv):
    """The whole tile the current episode's window was cut from."""
    return next(t for t in env.tiles if t.tile_id == env.scenario.tile_id)


def start_cell(env: WildfireEnv) -> tuple[int, int]:
    """First ignition in tile coordinates: the window is centred on it (sample_scenario step 1)."""
    half = env.window.shape[0] // 2
    return env.scenario.window_origin[0] + half, env.scenario.window_origin[1] + half


def in_old_box(cell: tuple[int, int], tile_cells: int, window: int) -> bool:
    """Would this start have been possible on the old 256² tile (same centre)?"""
    off, half = (tile_cells - OLD_TILE) // 2, window // 2
    return all(off + half <= v <= off + OLD_TILE - half for v in cell)


def sample_starts(env: WildfireEnv, n: int, rng: np.random.Generator) -> np.ndarray:
    """n start cells drawn exactly like sample_scenario step 1 (weights inside the allowed region)."""
    tile, half = current_tile(env), env.window.shape[0] // 2
    weights = _ignition_weights(tile, env.cfg["scenario"])
    inner = np.zeros_like(weights)
    h, w = tile.shape
    inner[half : h - half + 1, half : w - half + 1] = weights[half : h - half + 1, half : w - half + 1]
    flat = inner.ravel() / inner.sum()
    return np.array(np.unravel_index(rng.choice(flat.size, size=n, p=flat), inner.shape)).T


def play_do_nothing(env: WildfireEnv, seed: int) -> dict:
    """Run the episode with no response; return its outcome."""
    rng = np.random.default_rng(seed)
    obs, info, done = env.last_obs, {}, False
    while not done:
        obs, _, term, trunc, info = env.step(
            get_policy("do_nothing")(obs, env.action_masks(), env.fleet, rng)
        )
        done = term or trunc
    return info


def main() -> None:
    env = WildfireEnv(split="train", config_overrides=OVERRIDES)
    window = env.cfg["scenario"]["window"]["cells"]
    counts, chosen = {"outside_old_box": 0, "seeds": SEEDS, "by_size": {}}, []
    for seed in range(SEED0, SEED0 + SEEDS):
        obs, _ = env.reset(seed=seed)
        size, cell = current_tile(env).shape[0], start_cell(env)
        outside = not in_old_box(cell, size, window)
        counts["outside_old_box"] += outside
        counts["by_size"][str(size)] = counts["by_size"].get(str(size), 0) + 1
        if outside and size == 384 and len(chosen) < 3:
            chosen.append(seed)
    print(
        f"{counts['outside_old_box']}/{SEEDS} training fires start outside the old 65 × 65 box · tiles {counts['by_size']}"
    )

    codes = sorted(LANDCOVER_COLORS)
    fig, axes = plt.subplots(1, 3, figsize=(16.5, 6.2))
    fires = []
    for ax, seed in zip(axes, chosen, strict=True):
        obs, _ = env.reset(seed=seed)
        env.last_obs = obs
        tile, sc = current_tile(env), env.scenario
        starts = sample_starts(env, 400, np.random.default_rng(seed))
        info = play_do_nothing(env, seed)
        size, half = tile.shape[0], window // 2
        index = np.searchsorted(codes, tile.landcover).clip(0, len(codes) - 1)
        ax.imshow(hillshade(tile.elevation), cmap="gray")
        ax.imshow(index, cmap=ListedColormap([LANDCOVER_COLORS[c] for c in codes]), alpha=0.45,
                  vmin=0, vmax=len(codes) - 1)  # fmt: skip
        r0, c0 = sc.window_origin
        state = np.full(tile.shape, np.nan)
        burned = env.fire.state == CellState.BURNED
        burning = env.fire.state == CellState.BURNING
        state[r0 : r0 + window, c0 : c0 + window] = np.where(burning, 2.0, np.where(burned, 1.0, np.nan))
        ax.imshow(state, cmap=ListedColormap(["#222222", "#ff3b00"]), vmin=1, vmax=2, interpolation="nearest")
        ax.scatter(
            starts[:, 1], starts[:, 0], s=5, c="#1f3cff", alpha=0.7, linewidths=0, label="400 sampled starts"
        )
        off = (size - OLD_TILE) // 2
        ax.add_patch(Rectangle((off + half - 0.5, off + half - 0.5), OLD_TILE - window + 1, OLD_TILE - window + 1,
                               fill=False, ec="#ff00ff", ls="--", lw=1.8, label="old start box (256² tile): 65 × 65"))  # fmt: skip
        ax.add_patch(Rectangle((half - 0.5, half - 0.5), size - window + 1, size - window + 1,
                               fill=False, ec="yellow", lw=1.6, label=f"new start region ({size}² tile): 193 × 193"))  # fmt: skip
        ax.add_patch(Rectangle((c0 - 0.5, r0 - 0.5), window, window, fill=False, ec="cyan", lw=1.4,
                               label="this fire's 192 window"))  # fmt: skip
        sr, scc = start_cell(env)
        ax.plot(scc, sr, marker="*", ms=14, mfc="red", mec="white")
        outcome = "ESCAPED" if info["escaped"] else ("out" if info["fire_out"] else "still burning at 6 h")
        ax.set_title(f"{tile.tile_id} · seed {seed}\nwind {sc.wind_speed_mps:.1f} m/s · {sc.moisture} · "
                     f"{info['burned_ha']:.0f} ha · {outcome}", fontsize=10)  # fmt: skip
        ax.set_xticks([])
        ax.set_yticks([])
        fires.append({"seed": seed, "tile": tile.tile_id, "start_cell": [int(sr), int(scc)],
                      "wind_mps": sc.wind_speed_mps, "moisture": sc.moisture, "burned_ha": info["burned_ha"],
                      "escaped": bool(info["escaped"]), "fire_out": bool(info["fire_out"])})  # fmt: skip
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9, frameon=False)
    fig.suptitle("Training fires on the 384² tiles: where a fire can start (W 192), north up, 30 m cells; "
                 "black = burned, orange = burning (do-nothing, 6 h)", fontsize=11)  # fmt: skip
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(OUT.with_suffix(".png"), dpi=100)
    OUT.with_suffix(".json").write_text(
        json.dumps({"counts": counts, "fires": fires}, indent=1) + "\n", encoding="utf-8"
    )
    print(f"→ {OUT.with_suffix('.png').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
