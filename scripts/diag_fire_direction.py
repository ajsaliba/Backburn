"""Fire direction and shape diagnostics (SIMV2_BRIEF Phase 0 → Phase 1 before/after numbers). Measures only.

Four measurements, all on the Python simulator (the only simulator since decision D59):

  lean   the Phase 0 run (chouf_01 · seed 3 · do-nothing, the web-viewer sample), re-played from its seed and checked
         against the recorded scenario: lean of the burned area (ignition → centroid) at 30/60/120/180/360 min vs
         the direction Rothermel's wind + slope vector sum gives at the ignition, and how many of 16 compass sectors
         (±11.25°) are still empty at 60/180/360 min.
  shape  burned length / width of a point fire on flat, uniform fuel vs the Anderson (1983) length-to-breadth
         ratio the ROS field uses (FM1 + FM4 × wind 2/5/10 m/s). The fire runs until its head is 60 cells out.
  dirs   the spread rate along 16 compass rays (the 8 grid directions + the 8 "knight" directions at 26.6°/63.4°
         off an axis) divided by the rate the fire ellipse gives for that direction. 1.0 = exact; < 1 = that
         direction is slower than physics says (a grid with fewer directions has to zig-zag there).
  edge   share of the validation fires (do-nothing, 6 h) that reach the edge of the 128-cell window.

Conventions: bearings 0 = north, clockwise; rows grow south; the wind is a "from" direction. Fire-only cases use
no ROS noise and no spotting, so they measure the spread rule itself.

Run:  uv run python scripts/diag_fire_direction.py [all|lean|shape|dirs|edge] [--label before]
      → experiments/<stamp>_diag_fire_direction_<label>/results.json (+ config, seed, commit) and a printed table.
Speeds come from scripts/benchmark.py (not repeated here).
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import deep_merge, load_config  # noqa: E402
from src.contract import CELL_SIZE_M, CellState  # noqa: E402

QUIET = {"fire": {"spotting": {"enabled": False}, "spread": {"ros_noise_sigma": 0.0}}}
CASES = [(fuel, wind) for fuel in ("FM1", "FM4") for wind in (2.0, 5.0, 10.0)]
PHASE0_RUN = "chouf_01_r10c24k1_do_nothing_s3"
LEAN_MIN = (30, 60, 120, 180, 360)
SECTOR_MIN = (60, 180, 360)
# The 16 rays: the 8 grid directions, then the 8 knight directions, as (d_row, d_col) per step.
RAYS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1),
        (-2, 1), (-1, 2), (1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1)]  # fmt: skip
BURNT = (int(CellState.BURNING), int(CellState.BURNED))


def bearing(d_row: float, d_col: float) -> float:
    """Compass bearing of a grid offset (rows grow south)."""
    return float(np.degrees(np.arctan2(d_col, -d_row)) % 360.0)


def fire_ellipse(grid) -> tuple[float, float, float]:
    """(head ROS m/min, eccentricity e, head bearing) of the uniform test fire, read back from its ROS field.

    Wind from the west on flat ground: the head points east (grid index 2) and the back west (index 6), so
    R_back / R_head = (1 − e) / (1 + e) gives e — the same ellipse src/fire/ros_field.py built.
    """
    head, back = float(grid.ros[2].max()), float(grid.ros[6].max())
    return head, (head - back) / (head + back), 90.0


def ellipse_rate(head: float, e: float, head_bearing: float, ray_bearing: float) -> float:
    """R(θ) = R_head (1 − e) / (1 − e cos θ): the ellipse's spread rate towards `ray_bearing`."""
    theta = np.radians(ray_bearing - head_bearing)
    return float(head * (1 - e) / (1 - e * np.cos(theta)))


# ------------------------------------------------------------------ shape and directions (fire only)
def point_fire(fuel: str, wind: float, shape: tuple[int, int], ignite_at: tuple[int, int], stop):
    """Run a point fire (wind from W, flat, uniform fuel, no noise/spotting) until stop(grid, t) or 600 min.

    Returns the grid and the minute each cell first burned (NaN = never).
    """
    from tests.fire_helpers import make_fire

    size = max(shape)
    grid, _ = make_fire(size=size, fuel_key=fuel, moisture_class=2, wind_mps=wind, overrides=QUIET)
    grid.state[shape[0] :, :] = CellState.NONFUEL  # make_fire builds a square; cut it to the wanted shape
    grid.state[:, shape[1] :] = CellState.NONFUEL
    grid.ignite(np.array([ignite_at[0]]), np.array([ignite_at[1]]))
    t_lit = np.full(grid.state.shape, np.nan)
    t_lit[ignite_at] = 0.0
    for t in range(1, 601):
        grid.step(1.0)
        new = np.isin(grid.state, BURNT) & np.isnan(t_lit)
        t_lit[new] = t
        if stop(grid, t_lit, t):
            break
    return grid, t_lit


def shape_case(fuel: str, wind: float, head_cells: int = 60) -> dict:
    """Length / width of a point fire once its head is `head_cells` out, vs the ellipse's L/B."""
    rows, back = 101, 40
    ign = (rows // 2, back)
    cols = back + head_cells + 4

    def head_out(grid, t_lit, t):
        return bool(np.isin(grid.state[:, ign[1] + head_cells :], BURNT).any())

    grid, t_lit = point_fire(fuel, wind, (rows, cols), ign, head_out)
    head, e, _ = fire_ellipse(grid)
    lb_expected = 1.0 / np.sqrt(1.0 - e**2)
    r, c = np.nonzero(np.isin(grid.state, BURNT))
    length, width = c.max() - c.min() + 1, r.max() - r.min() + 1  # pixel extents, cells
    touches = r.min() == 0 or r.max() == rows - 1 or c.min() == 0
    return {
        "fuel": fuel, "wind_mps": wind, "head_ros_m_min": round(head, 2), "minutes": int(np.nanmax(t_lit)),
        "length_cells": int(length), "width_cells": int(width), "lb_measured": round(float(length / width), 2),
        "lb_anderson": round(float(lb_expected), 2), "ratio": round(float(length / width / lb_expected), 2),
        "touches_grid_edge": bool(touches),
    }  # fmt: skip


def direction_case(fuel: str, wind: float, size: int = 121, max_min: int = 360) -> dict:
    """Spread rate along the 16 rays / the ellipse's rate in that direction (point fire in the grid centre)."""
    c = size // 2
    need = 4  # cells per ray that we want to see lit (or the ray reaches the grid edge)

    def rays_done(grid, t_lit, t):
        for dr, dc in RAYS:
            n = min(need, (c // max(abs(dr), abs(dc))))
            if np.isnan(t_lit[c + n * dr, c + n * dc]):
                return False
        return True

    grid, t_lit = point_fire(fuel, wind, (size, size), (c, c), rays_done)
    head, e, head_b = fire_ellipse(grid)
    out = []
    for dr, dc in RAYS:
        b = bearing(dr, dc)
        step_m = CELL_SIZE_M * float(np.hypot(dr, dc))
        n_max = c // max(abs(dr), abs(dc))
        lit = [n for n in range(1, n_max + 1) if not np.isnan(t_lit[c + n * dr, c + n * dc])]
        expected = ellipse_rate(head, e, head_b, b)
        if not lit:
            out.append(
                {"bearing": round(b, 1), "rate": 0.0, "ellipse": round(expected, 3), "ratio": 0.0, "cells": 0}
            )
            continue
        n = lit[-1]  # farthest lit cell on the ray
        rate = n * step_m / t_lit[c + n * dr, c + n * dc]
        out.append({"bearing": round(b, 1), "rate": round(float(rate), 3), "ellipse": round(expected, 3),
                    "ratio": round(float(rate / expected), 3), "cells": n})  # fmt: skip
    ratios = [d["ratio"] for d in out]
    return {"fuel": fuel, "wind_mps": wind, "head_ros_m_min": round(head, 2), "min_ratio": min(ratios),
            "worst_bearing": out[int(np.argmin(ratios))]["bearing"], "rays": out}  # fmt: skip


# ------------------------------------------------------------------ Phase 0 run on real terrain
def phase0_lean(overrides: dict | None = None) -> dict:
    """Re-play the Phase 0 sample run from its seed (scenario checked against the recording) and measure the lean."""
    from src.baselines.simple import POLICIES
    from src.env.wildfire_env import WildfireEnv
    from src.eval.realism import angle_diff, lean, main_component, wind_slope_factors

    with gzip.open(ROOT / "web/public/data/runs" / f"{PHASE0_RUN}.json.gz", "rt", encoding="utf-8") as fh:
        header = json.load(fh)["header"]
    rec = header["config"]["scenario"]
    # The recording was sampled with the sim-v1 scenario mix; pin it so the same seed gives the same scenario after
    # Phase 1b's training mix (second fire, wind shift, night-heavier start hours, 2026-10-21).
    recorded_mix = {"scenario": {"ignition": {"second_fire_prob": 0.0}, "wind": {"shift": {"enabled": False}},
                                 "start_hour": {"day_hours": [8.0, 18.0], "day_prob": 0.75}}}  # fmt: skip
    env = WildfireEnv(split="train", config_overrides=deep_merge(recorded_mix, overrides or {}))
    obs, _ = env.reset(seed=header["seed"], options={"tile_id": rec["tile_id"]})
    sc = env.scenario
    pinned = (
        list(sc.window_origin) == rec["window_origin"] and [list(i) for i in sc.ignitions] == rec["ignitions"]
        and sc.wind_speed_mps == rec["wind_speed_mps"] and sc.wind_from_deg == rec["wind_from_deg"]
        and sc.moisture == rec["moisture"] and sc.start_hour == rec["start_hour"] and sc.k_rot90 == rec["k_rot90"]
    )  # fmt: skip
    if not pinned:
        raise SystemExit(
            f"{PHASE0_RUN}: the seed no longer gives the recorded scenario — re-pin it before comparing"
        )
    rc = tuple(int(v) for v in sc.ignitions[0])
    f7 = wind_slope_factors(env, rc, radius=3)
    down = (sc.wind_from_deg + 180.0) % 360.0
    e = f7["phi_w"] * np.sin(np.radians(down)) + f7["phi_s"] * np.sin(np.radians(f7["upslope_deg"]))
    n = f7["phi_w"] * np.cos(np.radians(down)) + f7["phi_s"] * np.cos(np.radians(f7["upslope_deg"]))
    expected = float(np.degrees(np.arctan2(e, n)) % 360.0)
    rng = np.random.default_rng(header["seed"])
    policy = POLICIES[header["policy"]]
    snaps, done = {}, False
    while not done:
        obs, _, term, trunc, _ = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
        if env.t in LEAN_MIN:
            snaps[env.t] = env.fire.state.copy()
    for t in LEAN_MIN:
        snaps.setdefault(t, env.fire.state.copy())
    rows = {}
    for t in LEAN_MIN:
        mask = main_component(snaps[t], rc)
        b, dist = lean(mask, rc)
        rows[t] = {"lean_deg": round(b, 1), "lean_minus_expected": round(angle_diff(b, expected), 1),
                   "ha": round(float(mask.sum()) * CELL_SIZE_M**2 / 1e4, 2)}  # fmt: skip
        if t in SECTOR_MIN:
            rr, cc = np.nonzero(mask)
            east, north = (cc - rc[1]) * CELL_SIZE_M, -(rr - rc[0]) * CELL_SIZE_M
            bear = np.degrees(np.arctan2(east, north)) % 360.0
            far = np.hypot(east, north) > 0
            empty = sum(
                1 for s in np.arange(16) * 22.5
                if not (far & (np.abs((bear - s + 180.0) % 360.0 - 180.0) <= 11.25)).any()
            )  # fmt: skip
            rows[t]["empty_sectors_of_16"] = int(empty)
    return {"run": PHASE0_RUN, "downwind_deg": down, "upslope_7x7_deg": round(f7["upslope_deg"], 1),
            "phi_w": round(f7["phi_w"], 2), "phi_s": round(f7["phi_s"], 2),
            "expected_vector_sum_deg": round(expected, 1), "at_min": rows}  # fmt: skip


# ------------------------------------------------------------------ window-edge reach on the validation set
def edge_reach(overrides: dict | None = None, limit: int | None = None) -> dict:
    """Share of validation fires (do-nothing, 6 h) with a burned cell on the window border at the end.

    Burned cells stay burned and do-nothing never wets anything, so the final state answers "reached the edge
    within 6 h". Each spec is played in its tile's split (40 held-out Bentael + 20 training-tile scenarios).
    """
    from src.baselines.simple import POLICIES
    from src.env.scenario import MAPS_DIR, tile_split
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.tilemap import TileMap

    cfg = load_config(overrides)
    specs = load_set("val")[:limit]
    envs: dict[str, WildfireEnv] = {}
    hits, burned = 0, []
    for spec in specs:
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        env = envs.setdefault(split, WildfireEnv(split=split, config_overrides=overrides or {}))
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        rng = np.random.default_rng(spec["sim_seed"])
        done = False
        while not done:
            obs, _, term, trunc, info = env.step(
                POLICIES["do_nothing"](obs, env.action_masks(), env.fleet, rng)
            )
            done = term or trunc
        s = env.fire.state
        border = np.concatenate([s[0], s[-1], s[:, 0], s[:, -1]])
        hits += bool(np.isin(border, BURNT).any())
        burned.append(float(info["burned_ha"]))
    return {"scenarios": len(specs), "reach_edge": hits, "share": round(hits / len(specs), 3),
            "burned_ha_median": round(float(np.median(burned)), 1)}  # fmt: skip


# ------------------------------------------------------------------ main
def print_tables(res: dict) -> None:
    if "lean" in res:
        p = res["lean"]
        print(f"\nPhase 0 run: expected (wind+slope vector sum) {p['expected_vector_sum_deg']}°, "
              f"φw {p['phi_w']} φs {p['phi_s']}")  # fmt: skip
        for t, r in p["at_min"].items():
            extra = f"  empty sectors {r['empty_sectors_of_16']}/16" if "empty_sectors_of_16" in r else ""
            print(
                f"  {t:>3} min  lean {r['lean_deg']:6.1f}°  (−expected {r['lean_minus_expected']:+6.1f}°)  {r['ha']:7.2f} ha{extra}"
            )
    if "shape" in res:
        print("\nShape (point fire, flat, wind from W):  fuel wind  L/B measured  L/B Anderson  ratio")
        for r in res["shape"]:
            print(
                f"  {r['fuel']:4} {r['wind_mps']:4.0f}  {r['lb_measured']:12.2f}  {r['lb_anderson']:12.2f}  {r['ratio']:5.2f}"
            )
    if "dirs" in res:
        print("\n16-direction rate / ellipse rate (1.0 = exact):")
        for r in res["dirs"]:
            ratios = " ".join(f"{d['ratio']:.2f}" for d in r["rays"])
            print(
                f"  {r['fuel']:4} {r['wind_mps']:4.0f}  min {r['min_ratio']:.2f} @ {r['worst_bearing']}°  [{ratios}]"
            )
    if "edge" in res:
        e = res["edge"]
        print(
            f"\nWindow-edge reach (val, do-nothing, 6 h): {e['reach_edge']}/{e['scenarios']} = {e['share']:.0%}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("what", nargs="?", default="all", choices=["all", "lean", "shape", "dirs", "edge"])
    parser.add_argument("--label", default="now", help="suffix of the experiment folder, e.g. before / after")
    parser.add_argument("--edge-limit", type=int, default=None, help="only the first N validation scenarios")
    args = parser.parse_args()
    from src.experiments import new_run_dir

    res: dict = {}
    if args.what in ("all", "lean"):
        # The Phase 0 comparison isolates the spread rule: the S9 wind walk (if this code has it) is switched off.
        has_walk = "walk" in load_config()["scenario"]["wind"]
        res["lean"] = phase0_lean({"scenario": {"wind": {"walk": {"enabled": False}}}} if has_walk else None)
    if args.what in ("all", "shape"):
        res["shape"] = [shape_case(f, w) for f, w in CASES]
    if args.what in ("all", "dirs"):
        res["dirs"] = [direction_case(f, w) for f, w in CASES]
    if args.what in ("all", "edge"):
        res["edge"] = edge_reach(limit=args.edge_limit)
    print_tables(res)
    run_dir = new_run_dir(f"diag_fire_direction_{args.label}", load_config(), seed=0)
    (run_dir / "results.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(f"\n→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
