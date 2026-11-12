"""Top-down figures of fires with the CURRENT configs (SIM-V2 Phase 1b §2.4, Phase 2 window images).

Three do-nothing runs: (1) the Phase 0 replay chouf_01 seed 3 (recorded header in tests/fixtures), (2) the
strong-wind validation fire val_bentael_01_03, (3) the validation fire that burns the most village cells,
val_bentael_01_18. Each image: hillshade + fuel side by side, burned area at 60/180/360 min, cells still BURNING at
360 min, ignition, wind-to arrows (start and 360 min), upslope arrow (7×7 cells), unit positions at 360 min.
The smoulder X and the config hash in the title are read from configs/*.yaml (no override), so the title shows the
hash of the configs that made the figure. Writes <prefix>_*.png + <prefix>_visual.json.

Phase 2 (contract v2): --window W draws the W-cell window (the plot edge IS the window border); a fire that
reached the border is marked ESCAPED (red frame, minute in the title) — the episode ended there. --specs chooses the
validation fires. The Phase 0 replay is rebuilt from its recording and only drawn at its recorded 128-cell window.
Run: uv run python scripts/figure_phase1b.py [--out docs/audit/simv2] [--prefix phase1b_final] [--window 128]
     [--specs strong_wind=val_bentael_01_03 village=val_bentael_01_18]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LightSource, ListedColormap  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import config_hash, load_config  # noqa: E402
from src.contract import CELL_SIZE_M, WINDOW_CELLS_V1, CellState  # noqa: E402
from src.env.scenario import scenario_from_record  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.realism import wind_slope_factors  # noqa: E402
from src.eval.run_set import load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.policies import get_policy  # noqa: E402

SNAP = (60, 180, 360)
BURNT = [int(CellState.BURNING), int(CellState.BURNED)]
PHASE0_RUN = "chouf_01_r10c24k1_do_nothing_s3"
PHASE0_HEADER = ROOT / "tests" / "fixtures" / f"phase0_{PHASE0_RUN}_header.json"
VAL_RUNS = ["strong_wind=val_bentael_01_03", "village=val_bentael_01_18"]
OVERRIDES: dict = {}  # set in main(): the window size to draw


def play(env: WildfireEnv, obs: dict, policy_name: str, seed: int) -> tuple[dict, dict, int]:
    """Play one episode; keep the cell states, unit positions and wind at each snapshot minute."""
    rng = np.random.default_rng(seed)
    policy = get_policy(policy_name)

    def snapshot() -> dict:
        return {
            "state": env.fire.state.copy(),
            "units": [(type(u).__name__, u.x, u.y, u.status.name) for u in env.units],
            "wind": (env.wind_speed, env.wind_from),
        }

    snaps, done, info = {}, False, {}
    while not done:
        obs, _, term, trunc, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
        if env.t in SNAP:
            snaps[env.t] = snapshot()
    last = snapshot()
    for t in SNAP:
        snaps.setdefault(t, last)  # fire went out before t: the final state holds
    return snaps, info, env.t


def village_burned(state: np.ndarray, fuel_cat: np.ndarray) -> int:
    """Number of village cells that are burning or burned."""
    return int((np.isin(state, BURNT) & (fuel_cat == "village")).sum())


def phase0_env() -> tuple[WildfireEnv, dict, int]:
    """The Phase 0 replay, rebuilt from its recorded scenario (not re-sampled): same fire on the 384² tile."""
    # Only the recorded header is kept (tests/fixtures): the viewer's demo data is re-recorded per simulator version.
    header = json.loads(PHASE0_HEADER.read_text(encoding="utf-8"))["header"]
    env = WildfireEnv(split="train", config_overrides=OVERRIDES)
    scenario, window = scenario_from_record(header["config"]["scenario"], env.cfg)
    obs, _ = env.reset(seed=header["seed"], options={"scenario": scenario, "window": window})
    return env, obs, header["seed"]


def val_env(spec: dict) -> tuple[WildfireEnv, dict]:
    """A frozen validation scenario, replayed in its tile's split (on the configured window, D73 shift)."""
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config(OVERRIDES))
    env = WildfireEnv(split=split, config_overrides=OVERRIDES)
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    return env, obs


def draw(env: WildfireEnv, snaps: dict, info: dict, t_end: int, title: str, dest: Path, policy: str) -> dict:
    """Hillshade and fuel panels with the burned areas, arrows and units; returns the numbers shown."""
    sc, win = env.scenario, env.window
    elev, fuel_cat = win.elevation, env.fuel_category
    H, W = elev.shape
    cell = CELL_SIZE_M
    rc = tuple(int(v) for v in sc.ignitions[0])
    # metres east / north of the ignition, north up
    extent = [
        (-0.5 - rc[1]) * cell,
        (W - 0.5 - rc[1]) * cell,
        (rc[0] - (H - 0.5)) * cell,
        (rc[0] + 0.5) * cell,
    ]
    xs, ys = (np.arange(W) - rc[1]) * cell, (rc[0] - np.arange(H)) * cell
    f7 = wind_slope_factors(env, rc, radius=3)

    def vec(bearing: float, length: float) -> tuple[float, float]:
        return length * np.sin(np.radians(bearing)), length * np.cos(np.radians(bearing))

    cats = ["grass", "shrub", "village", "forest", "conifer", "farm"]
    code = np.full(fuel_cat.shape, -1)
    for i, c in enumerate(cats):
        code[np.char.find(fuel_cat.astype(str), c) >= 0] = i
    fuel_cmap = ListedColormap(["#d9c96a", "#9b8f3d", "#c9a2ff", "#557a46", "#2f5a30", "#e6d8a8"])
    colors = {60: "#ffd400", 180: "#ff7a00", 360: "#c4001a"}

    fig, axes = plt.subplots(1, 2, figsize=(15, 7.8), constrained_layout=True)
    ls = LightSource(azdeg=315, altdeg=45)
    for ax, mode in zip(axes, ("terrain", "fuel"), strict=True):
        if mode == "terrain":
            ax.imshow(
                ls.hillshade(elev, vert_exag=2, dx=cell, dy=cell), cmap="gray", extent=extent, origin="upper"
            )
            lv = np.arange(elev.min() // 20 * 20, elev.max() + 20, 20)
            ax.contour(xs, ys, elev, levels=lv, colors="k", linewidths=0.3, alpha=0.45)
            ax.set_title("Terrain (hillshade, 20 m contours)")
        else:
            ax.imshow(np.ma.masked_less(code, 0), cmap=fuel_cmap, vmin=-0.5, vmax=5.5, extent=extent,
                      origin="upper", interpolation="nearest")  # fmt: skip
            ax.set_title("Fuel: pale grass · olive shrub · violet village · green forest · dark conifer · cream farm",
                         fontsize=8.5)  # fmt: skip
        for t in (360, 180, 60):
            m = np.isin(snaps[t]["state"], BURNT).astype(float)
            ax.contourf(xs, ys, m, levels=[0.5, 1.5], colors=[colors[t]], alpha=0.33)
            ax.contour(xs, ys, m, levels=[0.5], colors=[colors[t]], linewidths=1.5)
        burning = snaps[360]["state"] == int(CellState.BURNING)
        rr, cc = np.nonzero(burning)
        ax.scatter((cc - rc[1]) * cell, (rc[0] - rr) * cell, s=2, c="#ff00ff", marker="s", lw=0, zorder=4)
        ax.plot(0, 0, marker="*", color="white", markeredgecolor="k", markersize=15, zorder=6)
        down0 = (sc.wind_from_deg + 180) % 360
        s360, f360 = snaps[360]["wind"]
        down360 = (f360 + 180) % 360
        arrows = [
            (
                down0,
                "#1f77ff",
                "-",
                f"wind TO {down0:.0f}° at start ({sc.wind_speed_mps:.1f} m/s, φw={f7['phi_w']:.1f})",
            ),
            (down360, "#1f77ff", ":", f"wind TO {down360:.0f}° at 360 min after walk/shift ({s360:.1f} m/s)"),
            (
                f7["upslope_deg"],
                "#8b4513",
                "-",
                f"upslope {f7['upslope_deg']:.0f}° (7×7, φs={f7['phi_s']:.1f})",
            ),
        ]
        for bearing, col, lsty, lab in arrows:
            dx, dy = vec(bearing, 900.0)
            ax.annotate("", xy=(dx, dy), xytext=(0, 0), zorder=7,
                        arrowprops=dict(arrowstyle="-|>", color=col, lw=2.4, ls=lsty, mutation_scale=18))  # fmt: skip
            ax.plot([], [], color=col, lw=2.4, ls=lsty, label=lab)
        marks = {"Helicopter": ("^", "#00bfff"), "Crew": ("s", "#ffffff"), "Drone": ("o", "#00ff7f")}
        for kind, x, y, _status in snaps[360]["units"]:
            if not (0 <= x < W * cell and 0 <= y < H * cell):
                continue  # off the window (at base / helibase)
            mk, col = marks.get(kind, ("x", "k"))
            ax.plot(x - (rc[1] + 0.5) * cell, (rc[0] + 0.5) * cell - y, marker=mk, color=col, markeredgecolor="k",
                    markersize=8, zorder=8)  # fmt: skip
        for kind, (mk, col) in marks.items():
            if any(u[0] == kind for u in snaps[360]["units"]):
                ax.plot(
                    [], [], marker=mk, color=col, markeredgecolor="k", ls="none", label=f"{kind} at 360 min"
                )
        for t in SNAP:
            m = np.isin(snaps[t]["state"], BURNT)
            vil = village_burned(snaps[t]["state"], fuel_cat)
            ax.plot([], [], color=colors[t], lw=6, alpha=0.6,
                    label=f"burned {t} min: {m.sum() * cell**2 / 1e4:.0f} ha ({vil} village cells)")  # fmt: skip
        ax.plot([], [], color="#ff00ff", marker="s", ls="none", ms=4,
                label=f"still BURNING at 360 min: {burning.sum()} cells")  # fmt: skip
        ax.set_xlim(extent[0], extent[1])
        ax.set_ylim(extent[2], extent[3])
        ax.set_xlabel("metres east of ignition")
        ax.set_ylabel("metres north of ignition")
        ax.set_aspect("equal")
        ax.text(0.98, 0.98, "N ↑", transform=ax.transAxes, ha="right", va="top", fontsize=13, weight="bold",
                bbox=dict(fc="white", ec="k", alpha=0.8))  # fmt: skip
    axes[0].legend(loc="lower left", fontsize=7, framealpha=0.9)
    escaped = bool(info.get("escaped"))
    if escaped:  # contract v2: the fire reached the window border — the episode ended here
        for ax in axes:
            for spine in ax.spines.values():
                spine.set_edgecolor("#e00000")
                spine.set_linewidth(4)
    cfg = load_config()
    wait = cfg["fire"]["spread"].get("max_front_wait_min")
    ending = (
        f"ESCAPED at {t_end} min"
        if escaped
        else f"episode ended at {t_end} min · fire_out={info.get('fire_out')}"
    )
    fig.suptitle(f"{title} · window {H}×{W} cells ({H * cell / 1000:.2f} km) · policy {policy} · {sc.moisture}, "
                 f"start {sc.start_hour:.1f} h · {ending} · smoulder X={wait} · config {config_hash(cfg)}",
                 fontsize=10.5, color="#b00000" if escaped else "black")  # fmt: skip
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=105)
    plt.close(fig)
    return {"file": dest.name, "policy": policy, "tile": sc.tile_id, "wind_mps": sc.wind_speed_mps,
            "wind_from": sc.wind_from_deg, "wind_360": snaps[360]["wind"], "moisture": sc.moisture,
            "upslope": round(f7["upslope_deg"], 1), "phi_w": round(f7["phi_w"], 2), "phi_s": round(f7["phi_s"], 2),
            "ha": {t: round(float(np.isin(snaps[t]["state"], BURNT).sum()) * cell**2 / 1e4, 1) for t in SNAP},
            "village_cells": {t: village_burned(snaps[t]["state"], fuel_cat) for t in SNAP},
            "burning_360": int((snaps[360]["state"] == int(CellState.BURNING)).sum()),
            "t_end": t_end, "fire_out": info.get("fire_out"), "escaped": escaped, "window": H,
            "config_hash": config_hash(cfg)}  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "docs/audit/simv2")
    parser.add_argument("--prefix", default="phase1b_final")
    parser.add_argument("--window", type=int, default=None, help="window cells (default: configs)")
    parser.add_argument("--specs", nargs="+", default=VAL_RUNS, help="name=val_spec_id pairs")
    parser.add_argument("--policy", default="do_nothing")
    args = parser.parse_args()
    if args.window:
        OVERRIDES["scenario"] = {"window": {"cells": args.window}}
    results = {}
    if load_config(OVERRIDES)["scenario"]["window"]["cells"] == WINDOW_CELLS_V1:  # recorded on a 128 window
        env, obs, seed = phase0_env()
        snaps, info, t_end = play(env, obs, "do_nothing", seed)
        results["phase0"] = draw(env, snaps, info, t_end, f"Phase 0 replay {PHASE0_RUN} (from its recording)",
                                 args.out / f"{args.prefix}_phase0_chouf_01_s3.png", "do_nothing")  # fmt: skip
    specs = {s["id"]: s for s in load_set("val")}
    for key, sid in (item.split("=") for item in args.specs):
        env, obs = val_env(specs[sid])
        snaps, info, t_end = play(env, obs, args.policy, specs[sid]["sim_seed"])
        results[key] = draw(env, snaps, info, t_end, f"{key.replace('_', ' ')}: {sid}",
                            args.out / f"{args.prefix}_{key}_{sid}.png", args.policy)  # fmt: skip
    (args.out / f"{args.prefix}_visual.json").write_text(json.dumps(results, indent=1, default=str) + "\n",
                                                         encoding="utf-8")  # fmt: skip
    for k, v in results.items():
        print(k, v["ha"], "village", v["village_cells"], "burning360", v["burning_360"], "out", v["fire_out"],
              v["t_end"], "config", v["config_hash"])  # fmt: skip


if __name__ == "__main__":
    main()
