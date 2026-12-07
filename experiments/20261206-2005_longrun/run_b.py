"""Long run B (PLAN_LONGRUN_2026-12-06.md §B2): PPO fine-tune of U1b, 20-fire checks, stop rules, then 60-fire scoring.

    .venv/Scripts/python experiments/20261206-2005_longrun/run_b.py            # start (or continue) B
    .venv/Scripts/python experiments/20261206-2005_longrun/run_b.py --prepare-only

Everything goes into NEW folders: experiments/<stamp>_longrun_B_ppo (the fine-tune, made by COMMANDER's _prepare),
experiments/<stamp>_longrun_B_driver (state.json, driver.log, console logs) and one folder per check / score.
Nothing existing is overwritten or deleted.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PY = ROOT / ".venv" / "Scripts" / "python.exe"
EXP = ROOT / "experiments"
U1B = EXP / "20261206-2145_unitnet_U1b_imitation" / "model.zip"
U1B_VAL = EXP / "20261206-2215_unitnet_U1b_val_v2" / "episodes.csv"
TEST_FILES = [ROOT / "configs" / "test_set.yaml", ROOT / "configs" / "test_v2_set.yaml"]
SET = {"max_hours": 4.75, "wall_stop": "2026-12-07 08:40", "check_every_min": 90, "check_fires": 20,
       "check_workers": 2, "strikes": 2, "min_disk_gb": 20, "seed": 1, "learner": "cuda",
       "score_workers": 6, "la_workers": 4}  # fmt: skip


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def new_folder(name: str) -> Path:
    base = EXP / f"{time.strftime('%Y%m%d-%H%M')}_{name}"
    path, n = base, 1
    while path.exists():
        path, n = base.with_name(f"{base.name}_retry{n}"), n + 1
    return path


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def mean_of(csv_path: Path, policy: str, limit: int | None = None) -> float:
    with open(csv_path, encoding="utf-8") as fh:
        vals = [float(r["episode_return"]) for r in csv.DictReader(fh) if r["policy"] == policy]
    vals = vals[:limit] if limit else vals
    return sum(vals) / len(vals)


class Driver:
    def __init__(self) -> None:
        found = [p for p in sorted(EXP.glob("*_longrun_B_driver")) if not (p / "ABANDONED.txt").exists()]
        self.dir = found[-1] if found else new_folder("longrun_B_driver")
        self.dir.mkdir(exist_ok=True)
        p = self.dir / "state.json"
        self.r = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"settings": SET, "checks": []}

    def save(self) -> None:
        tmp = self.dir / "state.json.tmp"
        tmp.write_text(json.dumps(self.r, indent=1), encoding="utf-8")
        os.replace(tmp, self.dir / "state.json")

    def log(self, msg: str) -> None:
        line = f"{now()} {msg}"
        print(line, flush=True)
        with open(self.dir / "driver.log", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def prepare(d: Driver) -> Path:
    from src.agents._finetune import _prepare

    if "ppo_dir" in d.r:
        return Path(d.r["ppo_dir"])
    d.r["test_sha"] = {f.name: sha(f) for f in TEST_FILES}
    d.r["u1b_sha"] = sha(U1B)
    d.r["ref_20"] = mean_of(U1B_VAL, "U1b", SET["check_fires"])
    over = {"max_hours": SET["max_hours"], "decisions": 100_000_000, "learner_device": SET["learner"],
            "seed": SET["seed"], "checkpoint_minutes": 30, "evaluation": {"every_decisions": 50000}}  # fmt: skip
    run_dir = _prepare("R1", False, str(U1B), "start", "longrun_B_ppo", over)
    d.r["ppo_dir"] = str(run_dir)
    d.save()
    d.log(f"prepared {run_dir.name}: start + anchor U1b, R1 settings, {over}; U1b 20-fire ref {d.r['ref_20']:+.4f}")
    return run_dir


def stop_reason(d: Driver, run_dir: Path, log_pos: list[int]) -> str | None:
    if time.strftime("%Y-%m-%d %H:%M") >= SET["wall_stop"]:
        return f"wall-clock stop {SET['wall_stop']}"
    free = shutil.disk_usage(ROOT).free / 2**30
    if free < SET["min_disk_gb"]:
        return f"disk free {free:.1f} GB < {SET['min_disk_gb']}"
    for f in TEST_FILES:
        if sha(f) != d.r["test_sha"][f.name]:
            return f"test-set file changed: {f.name}"
    tl = run_dir / "logs" / "train.log"
    if tl.exists():
        with open(tl, "rb") as fh:
            fh.seek(min(log_pos[0], tl.stat().st_size))
            new = fh.read().decode("utf-8", "replace")
            log_pos[0] = fh.tell()
        if re.search(r"\bnan\b", new, re.IGNORECASE):
            return "NaN in logs/train.log"
    return None


def start_check(d: Driver, model: Path, label: str):
    out = new_folder(f"longrun_B_check_{label}")
    cmd = [PY, "scripts/validate_training.py", "--set", "val_v2", "--limit", str(SET["check_fires"]), "--light",
           "--workers", str(SET["check_workers"]), "--out", out, "--policies", f"B=ppo:{model}"]  # fmt: skip
    fh = open(d.dir / f"check_{label}.log", "a", encoding="utf-8")
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="-1")
    proc = subprocess.Popen([str(c) for c in cmd], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env)
    d.log(f"check {label}: {model.relative_to(ROOT)} → {out.name} (pid {proc.pid})")
    return {"label": label, "model": str(model), "out": str(out), "proc": proc, "fh": fh}


def finish_check(d: Driver, c: dict) -> None:
    c["fh"].close()
    out = Path(c["out"])
    if c["proc"].returncode != 0 or not (out / "episodes.csv").exists():
        d.log(f"check {c['label']} FAILED (exit {c['proc'].returncode}); counted as no improvement")
        m = None
    else:
        m = mean_of(out / "episodes.csv", "B")
    best = max([d.r["ref_20"]] + [x["mean"] for x in d.r["checks"] if x["mean"] is not None])
    improved = m is not None and m > best
    d.r["checks"].append({"label": c["label"], "model": c["model"], "out": c["out"], "mean": m,
                          "best_before": best, "improved": improved, "at": now()})  # fmt: skip
    d.save()
    d.log(f"check {c['label']}: mean {m if m is None else f'{m:+.4f}'} vs best so far {best:+.4f} → "
          f"{'IMPROVED' if improved else 'no improvement'}")  # fmt: skip


def strikes(d: Driver) -> int:
    n = 0
    for x in reversed(d.r["checks"]):
        if x["improved"]:
            break
        n += 1
    return n


def train(d: Driver, run_dir: Path) -> None:
    if d.r.get("train_ended"):
        return
    fh = open(d.dir / "ppo_console.log", "a", encoding="utf-8")
    fh.write(f"\n=== {now()} supervisor start\n")
    fh.flush()
    proc = subprocess.Popen([str(PY), "scripts/train_commander.py", "--finetune-resume", str(run_dir)], cwd=ROOT,
                            stdout=fh, stderr=subprocess.STDOUT)  # fmt: skip
    d.r["supervisor_pid"] = proc.pid
    d.save()
    d.log(f"supervisor started (pid {proc.pid}) on {run_dir.name}")
    log_pos, check, why = [0], None, None
    while True:
        time.sleep(60)
        if check and check["proc"].poll() is not None:
            finish_check(d, check)
            check = None
            if strikes(d) >= SET["strikes"]:
                why = f"{SET['strikes']} checks in a row without improvement"
        why = why or stop_reason(d, run_dir, log_pos)
        if why:
            kill_tree(proc.pid)
            proc.wait()
            d.log(f"STOPPED B: {why}")
            break
        if proc.poll() is not None:
            d.log(f"supervisor exited {proc.returncode}; done.json {'present' if (run_dir / 'done.json').exists() else 'MISSING'}")
            break
        rj = run_dir / "resume.json"
        if check is None and rj.exists():
            res = json.loads(rj.read_text(encoding="utf-8"))
            k = len(d.r["checks"]) + 1
            due = k * SET["check_every_min"] * 60 - 120  # the checkpoint written at ~k × 90 active min
            if res["active_s"] >= due and res["checkpoint"] not in [Path(x["model"]).relative_to(run_dir).as_posix()
                                                                    for x in d.r["checks"]]:  # fmt: skip
                check = start_check(d, run_dir / res["checkpoint"], f"{k}_{Path(res['checkpoint']).stem}")
    if check:
        check["proc"].wait()
        finish_check(d, check)
    fh.close()
    d.r["train_ended"] = {"at": now(), "stopped_by": why or "supervisor exit",
                          "exit": proc.returncode, "done": (run_dir / "done.json").exists()}  # fmt: skip
    d.save()


def final_check(d: Driver, run_dir: Path) -> None:
    model = run_dir / "model.zip"
    if not model.exists() or any(Path(x["model"]) == model for x in d.r["checks"]):
        return
    c = start_check(d, model, "final_model")
    c["proc"].wait()
    finish_check(d, c)


def run_logged(d: Driver, cmd: list, name: str) -> int:
    with open(d.dir / f"{name}.log", "a", encoding="utf-8") as fh:
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="-1")
        return subprocess.call([str(c) for c in cmd], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env)


def score(d: Driver) -> None:
    done = [x for x in d.r["checks"] if x["mean"] is not None]
    if not done:
        d.log("no successful check: nothing to score")
        return
    best = max(done, key=lambda x: (x["mean"], -d.r["checks"].index(x)))
    d.r["best"] = best
    d.save()
    d.log(f"B best = {best['label']} ({best['model']}), 20-fire mean {best['mean']:+.4f}")
    if "score_out" not in d.r:
        out = new_folder("longrun_B_best_val_v2")
        code = run_logged(d, [PY, "scripts/validate_training.py", "--set", "val_v2", "--workers", SET["score_workers"],
                              "--out", out, "--policies", f"Bbest=ppo:{best['model']}"], "score_best")  # fmt: skip
        d.r["score_out"] = {"out": str(out), "exit": code}
        d.save()
        d.log(f"60-fire B best → {out.name} (exit {code})")
    if "la_out" not in d.r:
        out = new_folder("lookahead_Bbest_val_v2")
        code = run_logged(d, [PY, "experiments/20261206-2005_longrun/lookahead_v.py", "--out", out, "--workers",
                              SET["la_workers"], "--actor", best["model"]], "score_la")  # fmt: skip
        d.r["la_out"] = {"out": str(out), "exit": code}
        d.save()
        d.log(f"60-fire LA(B best) → {out.name} (exit {code})")


def main() -> None:
    d = Driver()
    d.log(f"driver {d.dir.name} (pid {os.getpid()})")
    run_dir = prepare(d)
    if "--prepare-only" in sys.argv:
        return
    train(d, run_dir)
    final_check(d, run_dir)
    score(d)
    d.r["finished"] = now()
    d.save()
    d.log("B driver finished: STOP (report, Monday rule, tag pre-test are done by hand)")


if __name__ == "__main__":
    main()
