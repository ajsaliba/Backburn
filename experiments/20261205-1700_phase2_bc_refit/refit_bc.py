"""Phase 2 check 4, cause: is the clone "sticky" because of the keep-sector bonus (D209, init +4) or because BC stopped
too early (8 epochs, held-out loss still falling)? Same demonstrations as the run (seed 1, calm, 10 workers), then
four fits from the same initial weights:

    A keep 4.0, 8 epochs (= the run)    B keep 4.0, 40 epochs
    C keep 0.0, 8 epochs                D keep 0.0, 40 epochs

Early stopping on the held-out actor loss as in the run (D208). For each: held-out agreement split as in
rebuild_bc.py (follows the teacher's moves?), saved as <out>/<variant>/bc.zip + model_meta.json for val-v2 scoring.
Diagnostic only: nothing here changes the training code or config.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("rebuild_bc", HERE / "rebuild_bc.py")
rb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb)

VARIANTS = {"A_keep4_ep8": (4.0, 8), "B_keep4_ep40": (4.0, 40), "C_keep0_ep8": (0.0, 8), "D_keep0_ep40": (0.0, 40)}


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

    tcfg = yaml.safe_load((rb.RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    cfg = load_config()
    out.mkdir(parents=True, exist_ok=True)
    for f in ("rebuild_bc.py", "refit_bc.py"):
        shutil.copy(HERE / f, out / f)
    _runlog._setup(out / "logs", "train", tcfg["logging"], "main", console=True)
    single_threaded_workers()
    stage = tcfg["curriculum"][0]
    venv = T._make_venv(stage["env_overrides"], rb.N_ENVS, tcfg["env"]["map_source"], rb.SEED, 1.0,
                        tcfg["logging"], out / "logs", stage["name"])  # fmt: skip
    T._build_model(venv, tcfg, rb.SEED, out)  # same torch RNG use as the run before the demonstrations
    demos = collect_demonstrations(venv, get_policy(tcfg["bc"]["teacher"]), tcfg["bc"]["samples"], rb.SEED)
    scale = T._measured_scale(demos["ret"], tcfg["ppo"]["reward_target_std"])
    demos["ret"] = (demos["ret"] * scale).astype(np.float32)
    fit_on, held = _split_holdout(demos, tcfg["bc"]["holdout_fraction"])
    layout = [UNIT_TYPE_NAMES[int(t)] for t in FLEET_LAYOUT]
    results = {}
    for name, (keep, epochs) in VARIANTS.items():
        t0 = time.perf_counter()
        vcfg = copy.deepcopy(tcfg)
        vcfg["network"]["keep_bonus_init"] = keep
        vdir = out / name
        vdir.mkdir(exist_ok=True)
        model = T._build_model(venv, vcfg, rb.SEED, vdir)
        T._write_model_meta(vdir, cfg, venv)
        b = vcfg["bc"]
        history = _fit(model, fit_on, held, epochs, b["batch_size"], b["learning_rate"], b["value_coef"], rb.SEED)
        model.save(vdir / "bc")
        policy, device = model.policy, model.device
        policy.set_training_mode(False)
        with torch.no_grad():
            pred = np.concatenate([
                policy.get_distribution(_obs(held, slice(s, s + 256), device), action_masks=held["mask"][s : s + 256])
                .get_actions(deterministic=True).cpu().numpy() for s in range(0, len(held["ret"]), 256)
            ])  # fmt: skip
        rows = rb._slot_rows(policy, held, device, layout, np.asarray(model.action_space.nvec), VEC_GLOBAL_FIELDS,
                             VEC_UNIT_FIELDS)  # fmt: skip
        moves = [r for r in rows if r["teacher_sector"] != r["current_sector"]]
        summ = rb._summary(rows, held["action"], pred)
        best = next(r for r in history if r.get("best"))
        results[name] = {
            "keep_bonus_init": keep, "epochs_max": epochs, "best_epoch": best["epoch"],
            "held_out_actor_loss": round(best["held_out_actor_loss"], 3),
            "train_agree_dim": round(best["agree_dim"], 4),
            "held_whole_action_agree": round(summ["whole_action_agree_held_out"], 4),
            "held_sector_agree_present": round(summ["all"]["sector_agree"], 4),
            "held_follows_teacher_move": round(float(np.mean([r["bc_sector"] == r["teacher_sector"] for r in moves])), 4),
            "held_keeps_when_teacher_moves": round(summ["all"]["bc_keeps_when_teacher_moves"], 4),
            "held_moves_when_teacher_stays": round(float(np.mean([r["bc_sector"] != r["current_sector"]
                                                     for r in rows if r["teacher_sector"] == r["current_sector"]])), 4),
            "keep_weight_after": [round(float(w), 2) for w in policy._keep_weight.detach().cpu()],
            "per_type_sector_agree": {t: round(summ[t]["sector_agree"], 4) for t in ("heli", "engine", "handcrew", "drone")},
            "fit_minutes": round((time.perf_counter() - t0) / 60, 1),
        }  # fmt: skip
        (vdir / "bc_history.json").write_text(json.dumps(history, indent=1), encoding="utf-8")
        print(name, json.dumps(results[name]), flush=True)
    venv.close()
    (out / "refit.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
