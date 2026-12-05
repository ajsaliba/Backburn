"""Phase 3.4 overnight sweep: fine-tune variants R1, R2, R3 one after the other, each scored on all 60 val-v2 fires.

    cd <repo>
    .venv\\Scripts\\python experiments\\<this folder>\\run_sweep.py

Per variant (settings: configs/training.yaml `finetune.variants`, ~350k decisions each):
  1. scripts/train_commander.py --finetune <v> --start <START> --anchor start --supervise
     (checkpoint every 30 min, restarted from the last checkpoint after a crash, gives up after 5 restarts or two
     crashes within 10 min; a variant that gives up is recorded and the sweep goes on with the next one);
  2. scripts/validate_training.py --set val_v2 --light on <run>/model.zip  →  <run>/val_v2/;
  3. paired differences with 95 % CIs (analyze.py, t over the 60 fires) vs the start model and vs nearest, on the same
     fires and seeds (the earlier validation rows; deterministic play reproduces them exactly, Phase 2 check 2).
Results: experiments/<stamp>_phase3_sweep/sweep.json (rewritten after every variant). Never a test set (rule 2).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).parent
PY = sys.executable
BASELINES = ROOT / "experiments" / "20261205-1300_validation_val_v2_baselines" / "episodes.csv"
START = ROOT / "experiments" / "20261125-1532_commander" / "checkpoints" / "full_3366240_steps.zip"
START_VAL = (ROOT / "experiments" / "20261205-1300_validation_val_v2_ppo_full_3366240" / "episodes.csv", "ppo_full_3366240")


def _analyze():
    spec = importlib.util.spec_from_file_location("analyze", HERE / "analyze.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _new_run(variant: str, after: float) -> Path | None:
    runs = [p for p in (ROOT / "experiments").glob(f"*_finetune_{variant}") if p.stat().st_mtime >= after - 5]
    return max(runs, key=lambda p: p.stat().st_mtime) if runs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["R1", "R2", "R3"])
    ap.add_argument("--start", type=Path, default=START)
    ap.add_argument("--start-val", type=Path, default=START_VAL[0], help="episodes.csv of the start model on val-v2")
    ap.add_argument("--start-val-policy", default=START_VAL[1])
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    an = _analyze()
    out = ROOT / "experiments" / f"{dt.datetime.now():%Y%m%d-%H%M}_phase3_sweep"
    out.mkdir(parents=True, exist_ok=False)
    report = {"start": str(args.start), "start_val": str(args.start_val), "variants": {}, "started": f"{dt.datetime.now():%Y-%m-%d %H:%M}"}
    save = lambda: (out / "sweep.json").write_text(json.dumps(report, indent=1), encoding="utf-8")  # noqa: E731
    save()
    for v in args.variants:
        t0 = time.time()
        print(f"\n=== {v}: fine-tune from {args.start.name} ({dt.datetime.now():%H:%M}) ===", flush=True)
        code = subprocess.call([PY, str(ROOT / "scripts" / "train_commander.py"), "--finetune", v, "--start",
                                str(args.start), "--anchor", "start", "--supervise"], cwd=str(ROOT))  # fmt: skip
        run = _new_run(v, t0)
        row = {"exit_code": code, "run": run.name if run else None, "train_hours": round((time.time() - t0) / 3600, 2)}
        report["variants"][v] = row
        save()
        if run is None or not (run / "model.zip").exists():
            row["note"] = "no model.zip: the supervisor gave up (see restarts.json); next variant"
            save()
            continue
        val = run / "val_v2"
        vcode = subprocess.call([PY, str(ROOT / "scripts" / "validate_training.py"), "--set", "val_v2", "--workers",
                                 str(args.workers), "--light", "--out", str(val), "--policies",
                                 f"{v}=ppo:{(run / 'model.zip').as_posix()}"], cwd=str(ROOT))  # fmt: skip
        row["validate_exit_code"] = vcode
        if vcode == 0:
            row["vs_start"] = an.pair(str(val / "episodes.csv"), v, str(args.start_val), args.start_val_policy)
            row["vs_nearest"] = an.pair(str(val / "episodes.csv"), v, str(BASELINES), "nearest")
            for k in ("vs_start", "vs_nearest"):
                d = row[k]["a_minus_b"]["all"]
                print(f"{v} {k}: {d['mean']:+.3f} (95 % CI {d['lo']:+.3f} … {d['hi']:+.3f}), better on {d['better']}, "
                      f"worse on {d['worse']} of {d['n']}", flush=True)  # fmt: skip
        save()
    report["finished"] = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
    save()
    print(f"\nsweep done: {out / 'sweep.json'}")


if __name__ == "__main__":
    main()
