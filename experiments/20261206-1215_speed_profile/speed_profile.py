"""Final push STEP 1: where does a fine-tune's time go on this laptop, and what does a CUDA learner buy?

One configuration per process (so RAM and threads are measured cleanly):
    cd <repo> && .venv/Scripts/python experiments/20261206-1215_speed_profile/speed_profile.py --device cpu --n-envs 10

What it does: loads R1's model (experiments/20261205-1818_finetune_R1/model.zip) exactly as the fine-tune does
(`_BCAnchoredPPO`, β 0.1 anchored to itself, lr 1e-4, ent 0.002, n_steps 256, batch 512, 4 epochs), on the `full` stage
of the 72 h run, `n_envs` simulator workers (always CPU), the learner on `--device`. It plays `--rollouts` rollouts
and times, per rollout: env stepping (inside venv.step), the policy's forward passes (rest of the collection) and the
PPO update. The first rollout is a warm-up (worker start, CUDA init); the numbers are from the later ones.
RAM: system-wide available memory (Windows GlobalMemoryStatusEx), sampled every 0.5 s, the minimum is reported.
Output: one JSON line appended to results.jsonl next to this file. Never touches a test set (train tiles only).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).parent
RUN = ROOT / "experiments" / "20261125-1532_commander"
R1 = ROOT / "experiments" / "20261205-1818_finetune_R1" / "model.zip"


class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]  # fmt: skip


def mem_mb() -> tuple[int, int, int]:
    """(total RAM, available RAM, available commit) in MB."""
    st = _MemStatus()
    st.dwLength = ctypes.sizeof(_MemStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.ullTotalPhys >> 20, st.ullAvailPhys >> 20, st.ullAvailPageFile >> 20


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--n-envs", type=int, default=10)
    ap.add_argument("--rollouts", type=int, default=3)
    args = ap.parse_args()
    import torch
    import yaml
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.vec_env import VecEnvWrapper

    from src.agents import train as T
    from src.agents._bc_kl import _BCAnchoredPPO
    from src.parallel import single_threaded_workers

    total, avail0, commit0 = mem_mb()
    low = {"ram": avail0, "commit": commit0}
    stop = threading.Event()

    def sample() -> None:
        while not stop.is_set():
            _, a, c = mem_mb()
            low["ram"], low["commit"] = min(low["ram"], a), min(low["commit"], c)
            time.sleep(0.5)

    threading.Thread(target=sample, daemon=True).start()
    tcfg = yaml.safe_load((RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    scale = json.loads((RUN / "reward_scale.json").read_text(encoding="utf-8"))["reward_scale"]
    stage = next(s for s in tcfg["curriculum"] if s["name"] == "full")
    single_threaded_workers()
    t0 = time.perf_counter()
    venv = T._make_venv(stage["env_overrides"], args.n_envs, tcfg["env"]["map_source"], 7, scale)
    start_s = time.perf_counter() - t0

    class Timed(VecEnvWrapper):
        """Adds up the seconds spent inside venv.step (the simulator workers)."""

        env_s = 0.0

        def reset(self):
            return self.venv.reset()

        def step_wait(self):
            t = time.perf_counter()
            out = self.venv.step_wait()
            Timed.env_s += time.perf_counter() - t
            return out

    venv = Timed(venv)
    custom = {"learning_rate": 1e-4, "ent_coef": 0.002, "n_steps": 256, "batch_size": 512, "tensorboard_log": None}
    model = _BCAnchoredPPO.load(R1, env=venv, device=args.device, custom_objects=custom)
    model._set_bc_anchor(0.1, -1)
    rows: list[dict] = []

    class Clock(BaseCallback):
        def __init__(self):
            super().__init__()
            self.t_start = self.t_end = None
            self.env0 = 0.0

        def _on_step(self) -> bool:
            return True

        def _on_rollout_start(self) -> None:
            now = time.perf_counter()
            if self.t_end is not None:  # the update between the last rollout and this one
                rows[-1]["update_s"] = round(now - self.t_end, 2)
            self.t_start, self.env0 = now, Timed.env_s

        def _on_rollout_end(self) -> None:
            self.t_end = time.perf_counter()
            env = Timed.env_s - self.env0
            collect = self.t_end - self.t_start
            rows.append({"collect_s": round(collect, 2), "env_step_s": round(env, 2),
                         "policy_and_overhead_s": round(collect - env, 2)})  # fmt: skip

    n = args.rollouts * 256 * args.n_envs
    t1 = time.perf_counter()
    model.learn(n + 1, callback=Clock(), reset_num_timesteps=True)  # +1: one more rollout starts → last update timed
    wall = time.perf_counter() - t1
    stop.set()
    venv.close()
    done = [r for r in rows[1:] if "update_s" in r]  # skip the warm-up rollout
    per = 256 * args.n_envs
    mean = lambda k: sum(r[k] for r in done) / len(done)  # noqa: E731
    out = {
        "device": args.device, "n_envs": args.n_envs, "torch_threads": torch.get_num_threads(),
        "gpu": torch.cuda.get_device_name(0) if args.device.startswith("cuda") else None,
        "decisions_per_rollout": per, "rollouts_measured": len(done), "workers_start_s": round(start_s, 1),
        "collect_s": round(mean("collect_s"), 2), "env_step_s": round(mean("env_step_s"), 2),
        "policy_and_overhead_s": round(mean("policy_and_overhead_s"), 2), "update_s": round(mean("update_s"), 2),
        "decisions_per_s": round(per / (mean("collect_s") + mean("update_s")), 2),
        "env_only_decisions_per_s": round(per / mean("env_step_s"), 2),
        "ram_total_mb": total, "ram_available_before_mb": avail0, "ram_available_min_mb": low["ram"],
        "commit_available_min_mb": low["commit"], "wall_s": round(wall, 1), "rollouts": rows,
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }  # fmt: skip
    with open(HERE / "results.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(out) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rollouts"}), flush=True)


if __name__ == "__main__":
    main()
