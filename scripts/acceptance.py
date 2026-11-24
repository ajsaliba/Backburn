"""SIM-V2 acceptance check: one PASS / FAIL table for physics, difficulty, speed and the pipeline.

The rows and their targets are defined in docs/audit/simv2/ACCEPTANCE.md (team 2026-10-22). This script only measures
them, re-using the existing diagnostics so every number comes from the same code as the phase reports:

  physics     scripts/diag_fire_direction.py (16 compass rays, L/B vs Anderson, Phase 0 lean), the ROS caps under the
              most extreme conditions, and the smoulder rule (oldest BURNING cell past its flaming time at the end of
              the do-nothing validation runs)
  difficulty  the 60 validation fires (never the test set) with do-nothing and nearest-flames on the chosen window:
              escape rates, paired "nearest beats do-nothing", and 60 sampled TRAINING scenarios vs validation
  speed       scripts/benchmark.py's single-env number (60 validation fires, nearest-flames); training speed incl.
              learning is NOT RUN until the training component exists (D168)
  pipeline    the full pytest suite; masked actions and checkpoint reload are NOT RUN until then too

Difficulty rows are the Phase 5 targets, so they may FAIL before Phase 5. A row that was skipped says NOT RUN.
ACCEPTED EXCEPTION (team 2026-10-24, D78/§16): the row misses its target, but by no more than the grid limit the team
accepted (every direction 0.947, L/B 1.28); a worse value is a FAIL again. Speed budgets depend on the window (D89).
Run:  uv run python scripts/acceptance.py [--window 192] [--workers 14] [--skip-tests]
      → experiments/<stamp>_acceptance_W<W>/results.json + the printed table. Report it with the date and machine.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import accel  # noqa: E402
from src.config import load_config  # noqa: E402
from src.contract import CellState  # noqa: E402
from src.parallel import single_threaded_workers  # noqa: E402

# Targets (docs/audit/simv2/ACCEPTANCE.md). Change them only with the team.
MIN_DIRECTION_RATIO = 0.95  # slowest of 16 rays / ellipse rate
MAX_LEAN_ERROR_DEG = 15.0  # Phase 0 lean at 60 min vs the wind + slope vector sum
LB_TOLERANCE = 0.25  # measured L/B within ±25 % of Anderson (1983) ...
LB_MAX_WIND_MPS = 5.0  # ... for winds up to 5 m/s
SMOULDER_EXTRA_MIN = (
    120.0  # a cell burns at most its flaming time + 120 min (= fire.spread.max_front_wait_min)
)
DO_NOTHING_ESCAPE = (0.35, 0.55)
NEAREST_ESCAPE = (0.15, 0.35)
NEAREST_BEATS_SHARE = 0.70  # share of validation fires where nearest's return > do-nothing's
TRAIN_VAL_ESCAPE_GAP = 0.10  # |train − val| do-nothing escape rate (our tolerance for "train mix ≈ val")
# Speed budgets (PROJECT.md §15) per window: (1 env decisions/s, training decisions/s incl. learning). Team 2026-10-24 (D89):
# at 192 the training time is accepted (overnight runs on several machines), so 192 has its own, lower budget.
SPEED_BUDGETS = {192: (30.0, 75.0)}
DEFAULT_SPEED_BUDGET = (50.0, 100.0)
# Accepted grid-limit exceptions (team 2026-10-24): the measured value at acceptance run 1, which may not get worse.
ACCEPTED_MIN_DIRECTION_RATIO = 0.947
ACCEPTED_MAX_LB_RATIO = 1.28
TRAIN_SAMPLES = 60  # training scenarios sampled for the mix check (same count as the validation set)
TRAIN_SEED0 = 50_000  # their seeds: 50,000 … 50,059 (any fixed seeds; written to results.json)


# ------------------------------------------------------------------ physics
def physics_rows() -> list[dict]:
    """Every-direction spread, L/B, Phase 0 lean, caps (fire-only cases, no noise, no spotting)."""
    from diag_fire_direction import CASES, direction_case, phase0_lean, shape_case

    rows = []
    dirs = [direction_case(fuel, wind) for fuel, wind in CASES]
    worst = min(dirs, key=lambda d: d["min_ratio"])
    rows.append(
        row(
            "physics",
            "Every compass direction ≥ 0.95 of the ellipse rate (16 rays, FM1/FM4 × 2/5/10 m/s)",
            f"≥ {MIN_DIRECTION_RATIO}",
            worst["min_ratio"],
            worst["min_ratio"] >= MIN_DIRECTION_RATIO,
            f"slowest: {worst['fuel']} {worst['wind_mps']} m/s at {worst['worst_bearing']}°",
            {"cases": [{k: d[k] for k in ("fuel", "wind_mps", "min_ratio", "worst_bearing")} for d in dirs]},
            accepted=worst["min_ratio"] >= ACCEPTED_MIN_DIRECTION_RATIO,
        )
    )
    # D217: wind drift off, like the direction test: this row checks the lean against a FIXED wind + slope vector
    lean = phase0_lean({"scenario": {"wind": {"walk": {"enabled": False}}}})
    err = lean["at_min"][60]["lean_minus_expected"]
    rows.append(
        row(
            "physics",
            "Phase 0 lean at 60 min vs wind + slope vector sum (chouf_01 · seed 3, W 128)",
            f"±{MAX_LEAN_ERROR_DEG:.0f}°",
            err,
            abs(err) <= MAX_LEAN_ERROR_DEG,
            f"expected {lean['expected_vector_sum_deg']}°, measured {lean['at_min'][60]['lean_deg']}°",
            lean,
        )
    )
    shapes = [shape_case(fuel, wind) for fuel, wind in CASES if wind <= LB_MAX_WIND_MPS]
    worst = max(shapes, key=lambda s: abs(s["ratio"] - 1.0))
    ok = all(abs(s["ratio"] - 1.0) <= LB_TOLERANCE for s in shapes)
    rows.append(
        row(
            "physics",
            f"L/B measured / Anderson for U ≤ {LB_MAX_WIND_MPS:.0f} m/s (FM1, FM4)",
            f"1 ± {LB_TOLERANCE}",
            worst["ratio"],
            ok,
            f"worst: {worst['fuel']} {worst['wind_mps']} m/s ({worst['lb_measured']} vs {worst['lb_anderson']})",
            {"cases": shapes},
            accepted=all(abs(s["ratio"] - 1.0) <= ACCEPTED_MAX_LB_RATIO - 1.0 for s in shapes),
        )
    )
    rows.append(caps_row())
    return rows


def caps_row() -> dict:
    """No cell faster than caps.max_ros_m_min, every fuel, driest moisture, 12 m/s wind, 60° slopes (tan capped)."""
    from src.fire.ros_field import RosTable, directional_ros

    cfg = load_config()
    table = RosTable(cfg["fire"])
    cap = float(cfg["fire"]["caps"]["max_ros_m_min"])
    fastest = 0.0
    for key in table.fuel_keys:
        fuel = np.full((16, 16), table.fuel_index(key), dtype=np.int8)
        tan = np.full((16, 16), np.tan(np.radians(60.0)), dtype=np.float32)
        up = np.full((16, 16), 90.0, dtype=np.float32)  # uphill = east = downwind: the worst case
        noise = np.full((16, 16), 1.3)  # a +1.3× ROS noise draw on top
        fastest = max(fastest, float(directional_ros(table, fuel, noise, 0, 12.0, 270.0, tan, up).max()))
    return row(
        "physics",
        "ROS cap: fastest cell, every fuel, driest, 12 m/s, 60° upslope, ×1.3 noise",
        f"≤ {cap:.0f} m/min",
        round(fastest, 2),
        fastest <= cap + 1e-4,
        f"max_tan_slope {cfg['fire']['caps']['max_tan_slope']}",
    )


# ------------------------------------------------------------------ difficulty (worker processes)
def play_val(job: tuple[str, int, int]) -> dict:
    """Play validation scenario `index` with `policy` on a `window`-cell window; return its row."""
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set, run_one
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap
    from src.policies import get_policy

    policy, index, window = job
    ov = {"scenario": {"window": {"cells": window}}}
    spec = load_set("val")[index]
    env = WildfireEnv(
        split=tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config(ov)), config_overrides=ov
    )
    out = run_one(env, get_policy(policy), spec)
    out.update(policy=policy, scenario=spec["id"], oldest_past_flaming_min=oldest_past_flaming(env))
    return out


def play_train(job: tuple[int, int]) -> dict:
    """Play one sampled TRAINING scenario (seed) with do-nothing; return escape + burned area."""
    from src.env.wildfire_env import WildfireEnv
    from src.policies import get_policy

    seed, window = job
    env = WildfireEnv(split="train", config_overrides={"scenario": {"window": {"cells": window}}})
    obs, _ = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    done, info = False, {}
    while not done:
        obs, _, term, trunc, info = env.step(
            get_policy("do_nothing")(obs, env.action_masks(), env.fleet, rng)
        )
        done = term or trunc
    return {"seed": seed, "tile": env.window.tile_id, "escaped": bool(info["escaped"]),
            "burned_ha": float(info["burned_ha"]), "fire_out": bool(info["fire_out"])}  # fmt: skip


def oldest_past_flaming(env) -> float:
    """Minutes the oldest still-BURNING cell has burned past its flaming time (0 if nothing burns)."""
    burning = env.fire.state == CellState.BURNING
    if not burning.any():
        return 0.0
    return float((env.fire.burn_age - env.fire.burn_minutes)[burning].max())


def difficulty_rows(window: int, workers: int) -> tuple[list[dict], dict]:
    """Escape rates, paired comparison, train-vs-val mix; plus the smoulder row (from the same do-nothing runs)."""
    from src.eval.run_set import load_set

    n = len(load_set("val"))
    jobs_val = [(p, i, window) for p in ("do_nothing", "nearest") for i in range(n)]
    jobs_train = [(TRAIN_SEED0 + i, window) for i in range(TRAIN_SAMPLES)]
    with Pool(workers) as pool:
        val = pool.map(play_val, jobs_val, chunksize=2)
        train = pool.map(play_train, jobs_train, chunksize=2)
    dn = [r for r in val if r["policy"] == "do_nothing"]
    near = {r["scenario"]: r for r in val if r["policy"] == "nearest"}
    esc_dn = float(np.mean([r["escaped"] for r in dn]))
    esc_near = float(np.mean([r["escaped"] for r in near.values()]))
    beats = [near[r["scenario"]]["episode_return"] > r["episode_return"] for r in dn]
    ties = sum(near[r["scenario"]]["episode_return"] == r["episode_return"] for r in dn)
    esc_train = float(np.mean([r["escaped"] for r in train]))
    smoulder = max(r["oldest_past_flaming_min"] for r in dn)
    rows = [
        row(
            "physics",
            "Smoulder: oldest BURNING cell past its flaming time (60 val fires, do-nothing, end)",
            f"≤ {SMOULDER_EXTRA_MIN:.0f} min",
            round(smoulder, 1),
            smoulder <= SMOULDER_EXTRA_MIN + 1e-6,
            "do-nothing only: next to a WET cell a separate 360-min cap applies (D1)",
        ),
        row(
            "difficulty",
            "Do-nothing escape rate (60 val fires)",
            "35–55 %",
            pct(esc_dn),
            within(esc_dn, DO_NOTHING_ESCAPE),
        ),
        row(
            "difficulty",
            "Nearest-flames escape rate (60 val fires)",
            "15–35 %",
            pct(esc_near),
            within(esc_near, NEAREST_ESCAPE),
        ),
        row(
            "difficulty",
            "Nearest beats do-nothing, paired (higher episode return, same fire)",
            f"≥ {NEAREST_BEATS_SHARE:.0%}",
            pct(float(np.mean(beats))),
            np.mean(beats) >= NEAREST_BEATS_SHARE,
            f"{sum(beats)}/{n} better, {ties} ties (count as not better)",
        ),
        row(
            "difficulty",
            f"Train mix ≈ val: do-nothing escape, {TRAIN_SAMPLES} sampled training fires vs val",
            f"|Δ| ≤ {TRAIN_VAL_ESCAPE_GAP * 100:.0f} pts",
            f"{pct(esc_train)} vs {pct(esc_dn)}",
            abs(esc_train - esc_dn) <= TRAIN_VAL_ESCAPE_GAP,
            f"burned ha median train {np.median([r['burned_ha'] for r in train]):.0f} / "
            f"val {np.median([r['burned_ha'] for r in dn]):.0f}",
        ),
    ]
    return rows, {"val": val, "train": train, "train_seeds": [j[0] for j in jobs_train]}


# ------------------------------------------------------------------ speed + pipeline
def env_speed_row(window: int) -> dict:
    """benchmark.py's single-process number: nearest-flames on the 60 validation fires, resets included."""
    from benchmark import run_scenarios

    decisions, seconds = run_scenarios(list(range(60)), window)
    rate = decisions / seconds
    min_rate = SPEED_BUDGETS.get(window, DEFAULT_SPEED_BUDGET)[0]
    return row(
        "speed",
        f"1 env, one process (nearest-flames, 60 val fires, W {window})",
        f"≥ {min_rate:.0f} dec/s",
        round(rate, 1),
        rate >= min_rate,
        f"{decisions} decisions in {seconds:.0f} s",
    )


def _latest_training_check(window: int, allow_smoke: bool) -> tuple[dict | None, str]:
    """The newest experiments/<run>/training_check.json at this window (written by COMMANDER's train, D207).

    Read as a file, not imported: VERDICT does not depend on COMMANDER. Smoke runs (tiny sizes) prove the pipeline but
    not the speed, so the speed row skips them."""
    for check_file in sorted((ROOT / "experiments").glob("*/training_check.json"), reverse=True):
        if not allow_smoke and check_file.parent.name.endswith("_smoke"):
            continue
        check = json.loads(check_file.read_text(encoding="utf-8"))
        if check.get("window_cells") == window:
            return check, check_file.parent.name
    return None, ""


def training_rows(window: int) -> list[dict]:
    """The training rows of the gate, from the newest training run's training_check.json (D207).

    Targets as agreed (PROJECT.md §15, D89). NOT RUN while no run exists: `scripts/train_commander.py` (speed needs a
    real run, the two pipeline rows also accept `--smoke`)."""
    min_rate = SPEED_BUDGETS.get(window, DEFAULT_SPEED_BUDGET)[1]
    real, real_run = _latest_training_check(window, allow_smoke=False)
    any_run, any_name = _latest_training_check(window, allow_smoke=True)
    why = "no training run at this window yet: scripts/train_commander.py (D207)"
    speed = real["decisions_per_s_incl_learning"] if real else None
    rows = [
        row("speed", f"Training speed incl. learning (W {window})", f"≥ {min_rate:.0f} dec/s", speed,
            None if real is None else speed >= min_rate, f"run {real_run}" if real else why),
    ]  # fmt: skip
    if any_run is None:
        masked_ok = reload_ok = masked = reload = None
    else:
        masked = any_run["masked_actions_taken"]
        masked_ok = masked == 0
        reload_ok = bool(any_run["same_weights"] and any_run["same_actions"])
        reload = "identical" if reload_ok else "different"
    note = f"run {any_name}" if any_run else why
    rows += [
        row("pipeline", "Masked actions taken by the learner (counted before the env's fallback)", "0", masked,
            masked_ok, note),
        row("pipeline", "Checkpoint save → reload: identical weights + identical actions", "identical", reload,
            reload_ok, note),
    ]  # fmt: skip
    return rows


def tests_row(skip: bool) -> dict:
    """The full pytest suite (skips = optional extras that are not installed)."""
    name = "Full test suite: 0 failed"
    if skip:
        return row("pipeline", name, "0 failed", None, None)
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider"],
                         cwd=ROOT, capture_output=True, text=True)  # fmt: skip
    last = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr.strip()[-200:]
    failed = sum(int(m) for m in re.findall(r"(\d+) (?:failed|error)", last))
    return row("pipeline", name, "0 failed", last.strip("= "), failed == 0 and out.returncode == 0)


# ------------------------------------------------------------------ table
def row(
    group: str,
    name: str,
    target: str,
    value,
    ok: bool | None,
    note: str = "",
    detail: dict | None = None,
    accepted: bool = False,
) -> dict:
    """One acceptance row; ok None = NOT RUN; `accepted` = within a team-accepted exception (used only if not ok)."""
    verdict = "NOT RUN" if ok is None else ("PASS" if ok else ("ACCEPTED EXCEPTION" if accepted else "FAIL"))
    out = {
        "group": group,
        "check": name,
        "target": target,
        "measured": value,
        "verdict": verdict,
        "note": note,
    }
    if detail is not None:
        out["detail"] = detail
    return out


def pct(x: float) -> str:
    return f"{x * 100:.0f} %"


def within(x: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= x <= bounds[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--window", type=int, default=None, help="physics window cells (default: configs)")
    parser.add_argument("--workers", type=int, default=14, help="processes for the difficulty runs")
    parser.add_argument("--skip-tests", action="store_true", help="no pytest run (row NOT RUN)")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "scripts"))
    from src.experiments import new_run_dir

    window = args.window or int(load_config()["scenario"]["window"]["cells"])
    cfg = load_config({"scenario": {"window": {"cells": window}}})
    run_dir = new_run_dir(f"acceptance_W{window}", cfg, seed=TRAIN_SEED0)
    start = time.perf_counter()
    rows = physics_rows()
    rows.append(env_speed_row(window))  # alone on the machine, before the worker pool
    single_threaded_workers()  # 1 BLAS thread per worker, or many workers exhaust RAM on Windows
    diff, episodes = difficulty_rows(window, args.workers)
    rows += diff
    rows += training_rows(window)
    rows.append(tests_row(args.skip_tests))
    order = ("physics", "difficulty", "speed", "pipeline")
    rows.sort(key=lambda r: order.index(r["group"]))
    result = {
        "date": time.strftime("%Y-%m-%d %H:%M"), "machine": f"{platform.processor()} · {platform.platform()}",
        "window": window, "obs_cells": window // 2, "minutes": round((time.perf_counter() - start) / 60, 1),
        "numba": accel.enabled(), "threat_pool": int(cfg["scenario"]["threat"]["pool"]),
        "rows": rows, "episodes": episodes,
    }  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
    print("| Group | Check | Target | Measured | Verdict |\n|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['group']} | {r['check']} | {r['target']} | {r['measured']} | **{r['verdict']}** |")
    counts = {
        v: sum(r["verdict"] == v for r in rows) for v in ("PASS", "ACCEPTED EXCEPTION", "FAIL", "NOT RUN")
    }
    print(
        f"\n{counts} · window {window} (obs {window // 2}²) · {result['minutes']} min → {run_dir.relative_to(ROOT)}"
    )


if __name__ == "__main__":  # needed on Windows: worker processes re-import this file
    main()
