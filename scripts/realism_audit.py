"""Realism audit (REALISM_BRIEF Part A): measure the simulator before anyone trains on it. Changes nothing.

    uv run python scripts/realism_audit.py direction   # A1 (a)/(b): synthetic wind-from-W and slope episodes,
                                                     #   measured in the recorded episode data + written for the viewer
    uv run python scripts/realism_audit.py val         # A1 lean angles + A3 difficulty on the 60 frozen val scenarios
                                                     #   (do-nothing and nearest-flames, ~3 min with 8 workers)
    uv run python scripts/realism_audit.py islands     # A2: why cells inside bank_28 seed 7's perimeter are unburned at T+2:30

Every sub-command writes experiments/<stamp>_realism_<name>/ (config, seed, commit, sim version — CLAUDE.md rule 3)
with CSV/JSON/PNG results and a summary.md that the report (docs/audit/2026-10-16-realism.md) quotes.
The validation set is allowed for diagnostics; the test set is never opened here.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import shutil
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M  # noqa: E402
from src.env.recorder import save_recording  # noqa: E402
from src.eval import realism  # noqa: E402
from src.experiments import new_run_dir  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402

VIEWER_DATA = ROOT / "web" / "public" / "data"
FIGURES = ROOT / "docs" / "audit" / "realism"
LEAN_OK_DEG = 60.0  # brief: "most fires lean downwind (±60°)"


# ================================================================== A1 (a)/(b): synthetic end-to-end checks
DIRECTION_CASES = {
    # id: (description, wind speed m/s, wind FROM °, slope °, UPSLOPE bearing °, expected lean bearing °)
    "synthetic_wind_from_w": ("flat shrub, 10 m/s wind FROM the west", 10.0, 270.0, 0.0, 0.0, 90.0),
    "synthetic_slope_ne": ("no wind, 15° slope rising to the north-east", 0.0, 0.0, 15.0, 45.0, 45.0),
}


def run_direction_case(case_id: str):
    """Play one synthetic direction case through the REAL env + recorder (do-nothing, two hours). Returns the env (its
    recorder holds the frames), the window and the ignition cell index. Also used by scripts/viewer_truth_reference.py
    to replay the committed synthetic episodes for the truth check."""
    from src.env.scenario import Scenario
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.synthetic import SHRUB, uniform_map

    _, speed, wind_from, slope, upslope, _ = DIRECTION_CASES[case_id]
    cfg = load_config()
    window = uniform_map(
        cfg["scenario"]["window"]["cells"], SHRUB, cfg, list(cfg["fire"]["fuel_models"]), slope, upslope
    )
    window.tile_id = case_id
    # Ignite at the window centre (96 at window 192), where the viewer's top view looks (web/tests/direction.spec.ts).
    c = cfg["scenario"]["window"]["cells"] // 2
    window.meta.update(name=f"Direction check: {DIRECTION_CASES[case_id][0]}", split="synthetic")
    far = 20_000.0  # units wait far away: do-nothing anyway, nothing should touch the fire
    scenario = Scenario(
        tile_id=case_id, window_origin=(0, 0), ignitions=[(c, c)], wind_speed_mps=speed,
        wind_from_deg=wind_from, moisture="moderate", start_hour=9.0, alarm_delay_min=15.0,
        dip_distance_km=10.0, helibase={"dist_km": 20.0, "bearing_deg": 180.0}, station_xy=(far, far),
        turnout_min=[10.0] * 6, extras={"direction_check": case_id},
    )  # fmt: skip
    # D217: the wind drift (±30–45°) is off here: this checks the direction CONVENTIONS against the fixed wind
    calm = {"scenario": {"wind": {"walk": {"enabled": False}}}}
    env = WildfireEnv(record=True, policy_name="do_nothing", map_source="synthetic", config_overrides=calm)
    env.reset(seed=0, options={"scenario": scenario, "window": window})
    from src.baselines.simple import do_nothing

    rng = np.random.default_rng(0)
    obs, done = env._observation(), False
    while not done and env.t < 120:  # two hours are enough to see the shape
        obs, _, term, trunc, _ = env.step(do_nothing(obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
    return env, window, c


def direction_episode(case_id: str, record_dir: Path | None) -> dict:
    """Run one synthetic direction case through the REAL env + recorder; measure the lean from the recorded frames."""
    expected = DIRECTION_CASES[case_id][5]
    env, window, c = run_direction_case(case_id)
    # Measure from the RECORDED frames (what the viewer plays), not from env state.
    frames = env.recorder.to_dict()["frames"]
    nonfuel = ~window.burnable
    last = frames[-1]["metrics"]
    out = {
        "case": case_id,
        "expected_deg": expected,
        "burned_ha": last["burned_ha"],
        "value_lost": last["value_lost"],
        "minutes": frames[-1]["t"],
    }
    for t in (30, 60):
        state, _ = realism.replay_states(frames, nonfuel, t)
        mask = realism.main_component(state, (c, c))
        bearing, dist = realism.lean(mask, (c, c))
        rows, cols = np.nonzero(mask)
        out[f"lean_{t}m_deg"] = round(bearing, 1)
        out[f"lean_{t}m_m"] = round(dist, 1)
        out[f"error_{t}m_deg"] = round(realism.angle_diff(bearing, expected), 1)
        # extent east-west vs north-south (m): an eastward fire is longer to the east of the ignition
        out[f"extent_{t}m"] = {
            "east_m": round((cols.max() - c) * CELL_SIZE_M), "west_m": round((c - cols.min()) * CELL_SIZE_M),
            "north_m": round((c - rows.min()) * CELL_SIZE_M), "south_m": round((rows.max() - c) * CELL_SIZE_M),
        }  # fmt: skip
    if record_dir is not None:
        run_id = f"{case_id}_do_nothing_s0"
        save_recording(env, record_dir, run_id)
        out["run_id"] = run_id
    return out


def cmd_direction(args) -> None:
    cfg = load_config()
    run_dir = new_run_dir("realism_direction", cfg, seed=0)
    results = [direction_episode(case, VIEWER_DATA) for case in DIRECTION_CASES]
    (run_dir / "direction.json").write_text(json.dumps(results, indent=1), encoding="utf-8", newline="\n")
    _add_to_viewer_index(results)
    lines = ["# A1 (a)/(b) synthetic direction checks", ""]
    for r in results:
        lines.append(f"- {r['case']}: expected {r['expected_deg']:.0f}°, lean at 30 min {r['lean_30m_deg']}° "
                     f"(error {r['error_30m_deg']}°), at 60 min {r['lean_60m_deg']}° (error {r['error_60m_deg']}°); "
                     f"extent at 60 min {r['extent_60m']}")  # fmt: skip
    (run_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    print(f"results in {run_dir.relative_to(ROOT)}")


def _add_to_viewer_index(results: list[dict]) -> None:
    """List the direction-check runs in the viewer's run index (kept across demo rebuilds: make_sample_episode)."""
    index_path = VIEWER_DATA / "runs" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    for r in results:
        entry = {
            "id": r["run_id"], "map": r["case"], "policy": "do_nothing", "seed": 0, "split": "synthetic",
            "sim_version": load_config()["sim"]["sim_version"],
            "metrics": {"burned_ha": r["burned_ha"], "value_lost": r["value_lost"], "minutes": r["minutes"],
                        "lean_60m_deg": r["lean_60m_deg"], "expected_deg": r["expected_deg"]},
        }  # fmt: skip
        index = [e for e in index if e["id"] != entry["id"]] + [entry]
    index_path.write_text(json.dumps(index, indent=1), encoding="utf-8", newline="\n")


# ================================================================== A1 lean angles + A3 difficulty (val set)
def _probe_job(job: tuple[dict, str]) -> dict:
    return realism.run_probe(*job)


def cmd_val(args) -> None:
    from src.eval.run_set import load_set

    cfg = load_config()
    specs = load_set("val")[: args.limit]
    run_dir = new_run_dir("realism_val", cfg, seed=0)
    jobs = [(spec, policy) for spec in specs for policy in ("do_nothing", "nearest")]
    single_threaded_workers()
    with Pool(args.workers) as pool:
        rows = pool.map(_probe_job, jobs, chunksize=1)
    with open(run_dir / "probes.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = analyse_val(rows, run_dir)
    (run_dir / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    print(summary)
    print(f"results in {run_dir.relative_to(ROOT)}")


def _pct(values, q) -> float:
    return float(np.percentile(values, q)) if len(values) else float("nan")


def _fmt_min(v) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.0f}"


def lean_table(rows: list[dict], hours: int) -> tuple[list[dict], list[str]]:
    """Per scenario: lean vs downwind / upslope / the area's ROS head direction; which factor dominates."""
    out = []
    for r in rows:
        if r["policy"] != "do_nothing":
            continue
        bearing, dist = r[f"lean_{hours}h_deg"], r[f"lean_{hours}h_m"]
        downwind = r[f"downwind_{hours}h_deg"]
        dominant = "wind" if r["phi_w_box"] >= r["phi_s_box"] else "slope"
        expected = downwind if dominant == "wind" else r["upslope_box_deg"]
        if r["wind_mps"] < 1e-6 and dominant == "wind":  # no wind and no slope: no expected lean
            expected = float("nan")
        err = realism.angle_diff(bearing, expected) if dist > CELL_SIZE_M / 2 else float("nan")
        out.append({
            "scenario": r["scenario"], "tile": r["tile"], "moisture": r["moisture"], "wind_mps": r["wind_mps"],
            "phi_w": r["phi_w_box"], "phi_s": r["phi_s_box"], "dominant": dominant, "lean_deg": bearing,
            "lean_m": dist, "cells": r[f"lean_{hours}h_cells"], "downwind_deg": downwind,
            "upslope_deg": r["upslope_box_deg"], "expected_deg": expected, "error_deg": err,
            "vs_downwind_deg": realism.angle_diff(bearing, downwind) if dist > CELL_SIZE_M / 2 else float("nan"),
            "vs_upslope_deg": realism.angle_diff(bearing, r["upslope_box_deg"]) if dist > CELL_SIZE_M / 2 else float("nan"),
            "vs_ros_head_deg": realism.angle_diff(bearing, r[f"ros_head_{hours}h_deg"]) if dist > CELL_SIZE_M / 2 else float("nan"),
            "shifted": r["wind_shift_min"] is not None and r["wind_shift_min"] < hours * 60,
            "two_fires": r["n_ignitions"] > 1,
        })  # fmt: skip
    bad = [x for x in out if not np.isnan(x["error_deg"]) and abs(x["error_deg"]) > LEAN_OK_DEG]
    notes = []
    for x in bad:
        ros_ok = abs(x["vs_ros_head_deg"]) <= LEAN_OK_DEG
        why = []
        if ros_ok:
            why.append(
                "lean agrees with the ROS head direction summed over the burned area "
                f"({x['vs_ros_head_deg']:+.0f}°): terrain/fuel across the area differ from the ignition cell"
            )
        if x["dominant"] == "wind" and x["phi_s"] > 0.5 * x["phi_w"]:
            why.append(
                f"slope nearly as strong as wind (φs/φw = {x['phi_s'] / max(x['phi_w'], 1e-9):.2f}); "
                f"lean vs upslope {x['vs_upslope_deg']:+.0f}°"
            )
        if x["shifted"]:
            why.append("wind shift before the snapshot")
        if x["cells"] < 30:
            why.append(f"small fire ({x['cells']} cells): centroid noise")
        if not why:
            why.append("UNEXPLAINED — inspect")
        notes.append(f"| {x['scenario']} | {x['wind_mps']:.1f} | {x['phi_w']:.1f} / {x['phi_s']:.1f} | {x['dominant']} | "
                     f"{x['lean_deg']:.0f}° | {x['expected_deg']:.0f}° | {x['error_deg']:+.0f}° | {'; '.join(why)} |")  # fmt: skip
    return out, notes


def analyse_val(rows: list[dict], run_dir: Path) -> str:
    """A1 + A3 tables as markdown, plus the lean-angle figure."""
    md = ["# Realism audit — validation set (60 frozen scenarios)", ""]
    # ---------------- A1
    md += ["## A1 lean of the fire (do-nothing)", ""]
    figure_rows = {}
    for hours in (1, 3):
        table, notes = lean_table(rows, hours)
        figure_rows[hours] = table
        ok = [x for x in table if not np.isnan(x["error_deg"])]
        md.append(f"### At {hours} h ({len(ok)} fires with a measurable lean)")
        md.append("")
        md.append("| group | n | within ±60° of expected | median |error| | within ±60° of ROS head (area) |")
        md.append("|---|---|---|---|---|")
        groups = [("φw > φs (wind dominates)", lambda x: x["dominant"] == "wind"),
                  ("φs > φw (slope dominates)", lambda x: x["dominant"] == "slope"),
                  ("wind < 4 m/s", lambda x: x["wind_mps"] < 4), ("wind 4–8 m/s", lambda x: 4 <= x["wind_mps"] < 8),
                  ("wind ≥ 8 m/s", lambda x: x["wind_mps"] >= 8), ("φs/φw < 0.25", lambda x: x["phi_s"] < 0.25 * x["phi_w"]),
                  ("φs/φw 0.25–1", lambda x: 0.25 * x["phi_w"] <= x["phi_s"] < x["phi_w"]),
                  ("φs/φw ≥ 1", lambda x: x["phi_s"] >= x["phi_w"]), ("all", lambda x: True)]  # fmt: skip
        for name, keep in groups:
            sub = [x for x in ok if keep(x)]
            if not sub:
                md.append(f"| {name} | 0 | — | — | — |")
                continue
            within = np.mean([abs(x["error_deg"]) <= LEAN_OK_DEG for x in sub])
            within_ros = np.mean([abs(x["vs_ros_head_deg"]) <= LEAN_OK_DEG for x in sub])
            med = np.median([abs(x["error_deg"]) for x in sub])
            md.append(f"| {name} | {len(sub)} | {within:.0%} | {med:.0f}° | {within_ros:.0%} |")
        md += ["", f"Cases outside ±{LEAN_OK_DEG:.0f}° at {hours} h:", ""]
        if notes:
            md += ["| scenario | wind m/s | φw / φs | dominant | lean | expected | error | explanation |",
                   "|---|---|---|---|---|---|---|---|", *notes]  # fmt: skip
        else:
            md.append("none")
        md.append("")
        with open(run_dir / f"lean_{hours}h.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    _plot_lean(figure_rows, run_dir / "lean_angles.png")

    # ---------------- A3
    md += ["## A3 difficulty profile", ""]
    for policy in ("do_nothing", "nearest"):
        sub = [r for r in rows if r["policy"] == policy]
        md.append(f"### {policy} (n = {len(sub)})")
        md.append("")
        md.append(
            "| group | n | burned ha 1 h (med / p90) | 3 h | 6 h | fires out | reach window edge | edge time med (min) | first drop med (min) | first crew work med (min) |"
        )
        md.append("|---|---|---|---|---|---|---|---|---|---|")
        groups = [("all", lambda r: True)]
        groups += [
            (f"moisture {m}", lambda r, m=m: r["moisture"] == m) for m in ("very_dry", "dry", "moderate")
        ]
        groups += [("wind < 4 m/s", lambda r: r["wind_mps"] < 4), ("wind 4–8 m/s", lambda r: 4 <= r["wind_mps"] < 8),
                   ("wind ≥ 8 m/s", lambda r: r["wind_mps"] >= 8)]  # fmt: skip
        groups += [("day start (06–18)", lambda r: 6 <= r["start_hour"] < 18),
                   ("night start", lambda r: not (6 <= r["start_hour"] < 18))]  # fmt: skip
        for name, keep in groups:
            g = [r for r in sub if keep(r)]
            if not g:
                continue
            cols = []
            for h in (1, 3, 6):
                v = [r[f"burned_ha_{h}h"] for r in g]
                cols.append(f"{_pct(v, 50):.0f} / {_pct(v, 90):.0f}")
            edge = [r["edge_min"] for r in g if r["edge_min"] is not None]
            drops = [r["first_drop_min"] for r in g if r["first_drop_min"] is not None]
            crews = [r["first_crew_work_min"] for r in g if r["first_crew_work_min"] is not None]
            md.append(
                f"| {name} | {len(g)} | {' | '.join(cols)} | {np.mean([r['fire_out'] for r in g]):.0%} | "
                f"{len(edge) / len(g):.0%} | {_fmt_min(_pct(edge, 50) if edge else None)} | "
                f"{_fmt_min(_pct(drops, 50) if drops else None)} ({len(drops)}/{len(g)}) | "
                f"{_fmt_min(_pct(crews, 50) if crews else None)} ({len(crews)}/{len(g)}) |"
            )
        md.append("")
    # Do decisions matter? Pair the two baselines scenario by scenario.
    dn = {r["scenario"]: r for r in rows if r["policy"] == "do_nothing"}
    nf = {r["scenario"]: r for r in rows if r["policy"] == "nearest"}
    classes = {
        "self_out": [],
        "contained_by_nearest": [],
        "nearest_saves_10pct": [],
        "hopeless": [],
        "nearest_worse": [],
    }
    for sid, d in dn.items():
        n = nf[sid]
        if d["fire_out"]:
            classes["self_out"].append(sid)
        elif n["fire_out"]:
            classes["contained_by_nearest"].append(sid)
        elif n["value_lost"] <= 0.9 * d["value_lost"]:
            classes["nearest_saves_10pct"].append(sid)
        elif n["value_lost"] > 1.05 * d["value_lost"]:
            classes["nearest_worse"].append(sid)
        else:
            classes["hopeless"].append(sid)
    total = len(dn)
    md += ["### Do decisions still matter? (do-nothing vs nearest-flames, same scenario)", "",
           "| class | share | meaning |", "|---|---|---|",
           f"| fire goes out on its own | {len(classes['self_out']) / total:.0%} | only cost and speed can differ |",
           f"| nearest-flames puts it out, do-nothing doesn't | {len(classes['contained_by_nearest']) / total:.0%} | decisions decide the outcome |",
           f"| neither puts it out, nearest-flames saves ≥ 10 % value | {len(classes['nearest_saves_10pct']) / total:.0%} | decisions matter partly |",
           f"| neither puts it out, nearest within ±5–10 % | {len(classes['hopeless']) / total:.0%} | little room for decisions (by this baseline) |",
           f"| nearest-flames loses > 5 % more than do-nothing | {len(classes['nearest_worse']) / total:.0%} | bad decisions hurt |",
           ""]  # fmt: skip
    md.append("Scenario ids per class: " + json.dumps({k: v for k, v in classes.items()}))
    md.append("")
    by_moist = {}
    for m in ("very_dry", "dry", "moderate"):
        ids = [s for s, d in dn.items() if d["moisture"] == m]
        by_moist[m] = {k: sum(1 for s in ids if s in v) for k, v in classes.items()}
    md.append("Per moisture class (counts): " + json.dumps(by_moist))
    md.append("")
    return "\n".join(md)


def _plot_lean(tables: dict, path: Path) -> None:
    """Polar-ish scatter: lean error vs φs/φw, one panel per snapshot."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, (hours, table) in zip(axes, tables.items(), strict=True):
        ok = [x for x in table if not np.isnan(x["vs_downwind_deg"])]
        ratio = np.array([x["phi_s"] / max(x["phi_w"], 1e-6) for x in ok])
        ax.scatter(
            np.clip(ratio, 1e-3, 1e3),
            [x["vs_downwind_deg"] for x in ok],
            s=18,
            c="#d9480f",
            label="lean − downwind",
        )
        ax.scatter(
            np.clip(ratio, 1e-3, 1e3),
            [x["vs_upslope_deg"] for x in ok],
            s=12,
            c="#1971c2",
            marker="x",
            label="lean − upslope",
        )
        ax.axvline(1.0, color="#888", lw=0.8)
        ax.axhspan(-LEAN_OK_DEG, LEAN_OK_DEG, color="#2b8a3e", alpha=0.08)
        ax.set_xscale("log")
        ax.set_xlabel("φs / φw at the ignition (7×7 cells)")
        ax.set_title(f"{hours} h after ignition (do-nothing, val set)")
        ax.set_ylim(-180, 180)
        ax.set_yticks(range(-180, 181, 60))
    axes[0].set_ylabel("angle of the fire's lean (°)")
    axes[0].legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ================================================================== A2 islands
def cmd_islands(args) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    cfg = load_config()
    run_dir = new_run_dir("realism_islands", cfg, seed=7)
    categories = {k: v["category"] for k, v in cfg["fire"]["fuel_models"].items()}
    lines = [f"# A2 unburned islands at T+{args.minute // 60}:{args.minute % 60:02d}", ""]
    for run_id in args.runs:
        with gzip.open(VIEWER_DATA / "runs" / f"{run_id}.json.gz", "rt", encoding="utf-8") as fh:
            ep = json.load(fh)
        map_json = json.loads(
            (VIEWER_DATA / "maps" / f"{ep['header']['map_id']}.json").read_text(encoding="utf-8")
        )
        fuel = np.array(map_json["layers"]["fuel"]).reshape(map_json["size"])
        keys = map_json["fuel_keys"]
        fuel_category = np.array([categories[k] for k in keys] + [""])[fuel]
        state, ignite = realism.replay_states(ep["frames"], fuel < 0, args.minute)
        codes, perimeter = realism.island_reasons(
            state, ignite, args.minute, fuel_category, cfg["fire"]["burn_minutes"]
        )
        counts = {
            label: int((codes[perimeter] == code).sum()) for code, label, _ in realism.ISLAND_REASONS[1:]
        }
        inside = int(perimeter.sum())
        lines.append(f"## {run_id} — {inside} cells inside the perimeter ({inside * 0.09:.0f} ha)")
        lines.append("")
        lines.append("| reason | cells | share of the perimeter |")
        lines.append("|---|---|---|")
        for label, n in counts.items():
            lines.append(f"| {label} | {n} | {n / max(inside, 1):.1%} |")
        lines.append("")
        cmap = ListedColormap([c for _, _, c in realism.ISLAND_REASONS])
        fig, ax = plt.subplots(figsize=(8, 9.5))
        ax.imshow(
            codes, cmap=cmap, vmin=-0.5, vmax=len(realism.ISLAND_REASONS) - 0.5, interpolation="nearest"
        )
        # north arrow + scale: rows grow south, so north is up
        ax.annotate("N", xy=(6, 4), xytext=(6, 16), ha="center", color="k", fontsize=11,
                    arrowprops={"arrowstyle": "->", "color": "k"})  # fmt: skip
        ax.plot([90, 90 + 1000 / CELL_SIZE_M], [122, 122], color="k", lw=3)
        ax.text(90 + 500 / CELL_SIZE_M, 119, "1 km", ha="center", fontsize=9)
        wind = ep["frames"][min(args.minute, len(ep["frames"]) - 1)]["wind"]
        ax.set_title(
            f"{run_id} at T+{args.minute // 60}:{args.minute % 60:02d} — wind {wind['speed']} m/s from {wind['dir']:.0f}°"
        )
        handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in realism.ISLAND_REASONS]
        ax.legend(handles, [lab for _, lab, _ in realism.ISLAND_REASONS], loc="upper center", bbox_to_anchor=(0.5, -0.01),
                  ncol=2, fontsize=8, frameon=False)  # fmt: skip
        ax.set_xticks([])
        ax.set_yticks([])
        fig.tight_layout()
        out = run_dir / f"islands_{run_id}.png"
        fig.savefig(out, dpi=110)
        plt.close(fig)
        FIGURES.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, FIGURES / out.name)
        np.save(run_dir / f"islands_{run_id}.npy", codes)
    (run_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    print(f"results in {run_dir.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("direction", help="A1 (a)/(b) synthetic direction episodes")
    val = sub.add_parser("val", help="A1 lean angles + A3 difficulty on the val set")
    val.add_argument("--workers", type=int, default=8)
    val.add_argument("--limit", type=int, default=None)
    isl = sub.add_parser("islands", help="A2 unburned islands")
    isl.add_argument("--minute", type=int, default=150)
    isl.add_argument(
        "--runs", nargs="+", default=["bank_28_r80c70k2_do_nothing_s7", "bank_28_r80c70k2_nearest_s7"]
    )
    args = parser.parse_args()
    {"direction": cmd_direction, "val": cmd_val, "islands": cmd_islands}[args.cmd](args)


if __name__ == "__main__":
    main()
