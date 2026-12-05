"""Phase 2 check 4: rebuild the BC-only clone of the 72 h run (seed 1) and measure where it disagrees with nearest.

Run from the sim-v3 worktree (2e1cadb), with the repo's .venv:
    cd <wt-simv3>; <repo>/.venv/Scripts/python <this file> <out_dir>

It repeats exactly what `src.agents.train._run` + `_warm_start` did before PPO started (same training config read from
the run's config.yaml, seed 1, 10 workers as on the 12-CPU training PC, first stage "calm"), but keeps the
demonstrations in memory so the agreement can be split by unit type, dimension and teacher order. It saves
<out>/bc_only.zip (+ model_meta.json, so the loader accepts it), bc.json (compare with the run's), agreement.json and
slots.csv (one row per held-out sample x present slot). A diagnostic, local only: it uses private training names.
"""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
RUN = Path(r"g:/LAU/7th semester/Reinforcement learning/Porject/Codebase/experiments/20261125-1532_commander")
N_ENVS = 10  # the training PC had 12 logical CPUs, reserve 2 -> 10 workers (logs/worker_00..09)
SEED = 1


def _slot_rows(policy, held, device, layout, nvec, vec_global, vec_unit) -> list[dict]:
    """One row per (held-out sample, slot that has a real choice): teacher vs clone sector and mode."""
    import numpy as np
    import torch

    from src.agents.bc import _obs

    rows = []
    offsets = np.concatenate([[0], np.cumsum(nvec)[:-1]])
    with torch.no_grad():
        for start in range(0, len(held["ret"]), 256):
            idx = slice(start, start + 256)
            dist = policy.get_distribution(_obs(held, idx, device), action_masks=held["mask"][idx])
            pred = dist.get_actions(deterministic=True).cpu().numpy()
            for k, (a_t, a_b, mask, vec) in enumerate(
                zip(held["action"][idx], pred, held["mask"][idx], held["vec"][idx], strict=True)
            ):
                for slot, utype in enumerate(layout):
                    ds, dm = 2 * slot, 2 * slot + 1
                    n_sec = int(mask[offsets[ds] : offsets[ds] + nvec[ds]].sum())
                    n_mode = int(mask[offsets[dm] : offsets[dm] + nvec[dm]].sum())
                    if n_sec <= 1 and n_mode <= 1:
                        continue  # absent slot (masked to one no-op): agreement there is free
                    base = len(vec_global) + slot * len(vec_unit)
                    cur = int(round(float(vec[base + vec_unit.index("sector")]) * 63))
                    ts, bs = int(a_t[ds]), int(a_b[ds])
                    rows.append({
                        "sample": start + k, "slot": slot, "type": utype, "n_sectors_allowed": n_sec,
                        "n_modes_allowed": n_mode, "teacher_sector": ts, "bc_sector": bs, "teacher_mode": int(a_t[dm]),
                        "bc_mode": int(a_b[dm]), "current_sector": cur,
                        "sector_dist": max(abs(ts // 8 - bs // 8), abs(ts % 8 - bs % 8)),
                    })  # fmt: skip
    return rows


def _summary(rows: list[dict], held_actions, pred_all) -> dict:
    """Agreement on the slots with a real choice, by unit type and by teacher mode."""
    import numpy as np

    out = {}
    for utype in sorted({r["type"] for r in rows}) + ["all"]:
        rs = [r for r in rows if utype in ("all", r["type"])]
        same_s = np.array([r["teacher_sector"] == r["bc_sector"] for r in rs])
        same_m = np.array([r["teacher_mode"] == r["bc_mode"] for r in rs])
        wrong = [r["sector_dist"] for r in rs if r["teacher_sector"] != r["bc_sector"]]
        teacher_keeps = np.array([r["teacher_sector"] == r["current_sector"] for r in rs])
        bc_keeps = np.array([r["bc_sector"] == r["current_sector"] for r in rs])
        by_mode = {}
        for m in sorted({r["teacher_mode"] for r in rs}):
            rm = [r for r in rs if r["teacher_mode"] == m]
            by_mode[str(m)] = {
                "n": len(rm), "mode_agree": float(np.mean([r["bc_mode"] == m for r in rm])),
                "sector_agree": float(np.mean([r["bc_sector"] == r["teacher_sector"] for r in rm])),
                "bc_mode_counts": {str(b): sum(r["bc_mode"] == b for r in rm) for b in sorted({r["bc_mode"] for r in rm})},
            }  # fmt: skip
        out[utype] = {
            "n_slot_decisions": len(rs), "sector_agree": float(same_s.mean()), "mode_agree": float(same_m.mean()),
            "order_agree": float((same_s & same_m).mean()),
            "wrong_sector_distance_mean": float(np.mean(wrong)) if wrong else 0.0,
            "wrong_sector_adjacent_share": float(np.mean([d == 1 for d in wrong])) if wrong else 0.0,
            "teacher_keeps_current_sector": float(teacher_keeps.mean()), "bc_keeps_current_sector": float(bc_keeps.mean()),
            "bc_keeps_when_teacher_moves": float(bc_keeps[~teacher_keeps].mean()) if (~teacher_keeps).any() else 0.0,
            "by_teacher_mode": by_mode,
        }  # fmt: skip
    out["whole_action_agree_held_out"] = float((held_actions == pred_all).all(axis=1).mean())
    return out


def main(out: Path) -> None:
    import numpy as np
    import torch
    import yaml

    from src.agents import _runlog
    from src.agents import train as T
    from src.agents.bc import _fit, _obs, _split_holdout, collect_demonstrations
    from src.config import load_config
    from src.contract import FLEET_LAYOUT, UNIT_TYPE_NAMES, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS
    from src.parallel import single_threaded_workers
    from src.policies import get_policy

    tcfg = yaml.safe_load((RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    cfg = load_config()
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(RUN / "config.yaml", out / "config.yaml")
    (out / "seed.txt").write_text(str(SEED), encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    (out / "commit.txt").write_text(commit + " (sim-v3 worktree)\n", encoding="utf-8")
    shutil.copy(RUN / "sim.txt", out / "sim.txt")
    shutil.copy(Path(__file__), out / Path(__file__).name)
    print("code commit", commit, "| sim", (RUN / "sim.txt").read_text().split())
    _runlog._setup(out / "logs", "train", tcfg["logging"], "main", console=True)
    _runlog._set_stage("setup")
    single_threaded_workers()
    stage = tcfg["curriculum"][0]
    t0 = time.perf_counter()
    venv = T._make_venv(stage["env_overrides"], N_ENVS, tcfg["env"]["map_source"], SEED, T._initial_scale(tcfg),
                        tcfg["logging"], out / "logs", stage["name"])  # fmt: skip
    model = T._build_model(venv, tcfg, SEED, out)
    T._write_model_meta(out, cfg, venv)
    _runlog._set_stage("bc")
    bc_cfg = tcfg["bc"]
    demos = collect_demonstrations(venv, get_policy(bc_cfg["teacher"]), bc_cfg["samples"], SEED)
    collect_s = time.perf_counter() - t0
    std = float(np.std(demos["ret"]))
    scale = T._measured_scale(demos["ret"], tcfg["ppo"]["reward_target_std"])
    T._apply_scale(venv, demos, scale, out, "measured, BC demonstrations", std)
    fit_on, held = _split_holdout(demos, bc_cfg["holdout_fraction"])
    history = _fit(model, fit_on, held, bc_cfg["epochs"], bc_cfg["batch_size"], bc_cfg["learning_rate"],
                   bc_cfg["value_coef"], SEED)  # fmt: skip
    report = {"teacher": bc_cfg["teacher"], "samples": len(demos["ret"]), "held_out_samples": len(held["ret"]),
              "teacher_invalid_dropped": demos["teacher_invalid"], "collect_seconds": round(collect_s, 1),
              "reward_scale": scale, "mean_teacher_return_to_go_env_units": float(demos["ret"].mean() / scale),
              "epochs": history}  # fmt: skip
    (out / "bc.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    venv.close()
    model.save(out / "bc_only")
    policy, device = model.policy, model.device
    policy.set_training_mode(False)
    with torch.no_grad():
        pred_all = np.concatenate([
            policy.get_distribution(_obs(held, slice(s, s + 256), device), action_masks=held["mask"][s : s + 256])
            .get_actions(deterministic=True).cpu().numpy() for s in range(0, len(held["ret"]), 256)
        ])  # fmt: skip
    layout = [UNIT_TYPE_NAMES[int(t)] for t in FLEET_LAYOUT]
    nvec = np.asarray(model.action_space.nvec)
    rows = _slot_rows(policy, held, device, layout, nvec, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS)
    with (out / "slots.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = _summary(rows, held["action"], pred_all)
    summary["held_out_samples"] = len(held["ret"])
    (out / "agreement.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "by_teacher_mode"}, indent=1)[:4000])
    print("done in", round((time.perf_counter() - t0) / 60, 1), "min")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
