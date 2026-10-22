"""PPO SMOKE TEST (SIM-V2 Phase S, approved 2026-10-21): does the training pipeline work end to end? NOT a result.

MaskablePPO (sb3-contrib) on the current WildfireEnv, 10 SubprocVecEnv workers, ~100k decisions, on the GPU. Checks:
  1. masks respected: every action the policy sends is checked against env.action_masks() BEFORE the env's own
     fallback could hide it (MaskCheck wrapper) → must be 0 masked actions;
  2. TensorBoard gets rewards and episode lengths (VecMonitor → rollout/ep_rew_mean, ep_len_mean) + our counters;
  3. a checkpoint saves and reloads (same weights, same deterministic actions);
  4. evaluation on the VALIDATION set (never test) next to baselines 1–3, through src/eval/run_set.py;
  5. the experiment folder has config + seed + commit (src/experiments.new_run_dir).
Reports decisions/s INCLUDING learning, GPU memory/utilisation and the time 2 M decisions would take.

Run: uv run python scripts/ppo_smoke.py [--decisions 100000] [--workers 10] [--max-minutes 50]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import gymnasium as gym
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parallel import single_threaded_workers  # noqa: E402

SEED = 0


class MaskCheck(gym.Wrapper):
    """Counts actions that pick a masked mode, BEFORE WildfireEnv.step silently replaces them with a default."""

    def __init__(self, env):
        super().__init__(env)
        self.nvec = np.asarray(env.action_space.nvec)
        self.offsets = np.concatenate([[0], np.cumsum(self.nvec)[:-1]])

    def action_masks(self) -> np.ndarray:
        return self.env.unwrapped.action_masks()

    def step(self, action):
        mask = self.action_masks()
        action = np.asarray(action).reshape(-1)
        masked = int(np.sum(~mask[self.offsets + action]))
        obs, reward, terminated, truncated, info = self.env.step(action)
        info["masked_actions"] = masked
        return obs, reward, terminated, truncated, info


def make_env(rank: int):
    """Factory for one training-split env, seeded per worker (Gymnasium seeding on the first reset)."""

    def _init():
        from src.env.wildfire_env import WildfireEnv

        env = MaskCheck(WildfireEnv(map_source="auto", split="train"))
        env.reset(seed=1000 + rank)
        return env

    return _init


class GpuSampler(threading.Thread):
    """Samples nvidia-smi GPU utilisation and memory every 2 s while training runs."""

    def __init__(self):
        super().__init__(daemon=True)
        self.samples: list[tuple[float, float]] = []
        self.stop = threading.Event()

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=5,
                ).stdout.strip().split(",")  # fmt: skip
                self.samples.append((float(out[0]), float(out[1])))
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                pass
            self.stop.wait(2.0)


def main() -> None:
    import torch
    from sb3_contrib import MaskablePPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

    from src.agents.features import GridVecExtractor
    from src.config import load_config
    from src.experiments import new_run_dir

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--decisions", type=int, default=100_000)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--max-minutes", type=float, default=50.0, help="stop learn() after this wall time")
    parser.add_argument("--skip-eval", action="store_true")
    args = parser.parse_args()

    class Counters(BaseCallback):
        """Masked-action count + per-episode outcome terms → TensorBoard; wall-clock stop."""

        def __init__(self, max_seconds: float):
            super().__init__()
            self.max_seconds, self.start, self.masked = max_seconds, None, 0
            self.episodes: list[dict] = []

        def _on_step(self) -> bool:
            if self.start is None:
                self.start = time.perf_counter()
            for info, done in zip(self.locals["infos"], self.locals["dones"], strict=True):
                self.masked += info.get("masked_actions", 0)
                if done:
                    ep = {
                        k: float(info[k]) for k in ("burned_ha", "value_lost", "flight_min", "crews_caught")
                    }
                    ep["fire_out"] = float(info["fire_out"])
                    self.episodes.append(ep)
                    for k, v in ep.items():
                        self.logger.record_mean(f"episode/{k}", v)
            self.logger.record("smoke/masked_actions_total", self.masked)
            return time.perf_counter() - self.start < self.max_seconds

    cfg = load_config()
    run_dir = new_run_dir("ppo_smoke", cfg, seed=SEED)
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    device = "cuda" if torch.cuda.is_available() else "cpu"
    hyper = {
        "n_steps": 256, "batch_size": 512, "n_epochs": 4, "learning_rate": 3e-4, "gamma": 0.99,
        "gae_lambda": 0.95, "ent_coef": 0.01, "clip_range": 0.2,
        "policy_kwargs": {"features_extractor_class": "GridVecExtractor",
                          "net_arch": {"pi": [256], "vf": [256]}},
    }  # fmt: skip
    (run_dir / "ppo_hyperparams.json").write_text(json.dumps(hyper, indent=1) + "\n", encoding="utf-8")

    t0 = time.perf_counter()
    venv = VecMonitor(SubprocVecEnv([make_env(i) for i in range(args.workers)]))
    startup_s = time.perf_counter() - t0
    policy_kwargs = {
        "features_extractor_class": GridVecExtractor,
        "net_arch": hyper["policy_kwargs"]["net_arch"],
    }
    model = MaskablePPO(
        "MultiInputPolicy", venv, device=device, seed=SEED, verbose=0, tensorboard_log=str(run_dir / "tb"),
        policy_kwargs=policy_kwargs, **{k: v for k, v in hyper.items() if k != "policy_kwargs"},
    )  # fmt: skip
    n_params = sum(p.numel() for p in model.policy.parameters())
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    gpu = GpuSampler()
    gpu.start()
    counters = Counters(args.max_minutes * 60)
    model.learn(total_timesteps=args.decisions, callback=counters, tb_log_name="ppo_smoke")
    train_s = time.perf_counter() - counters.start
    gpu.stop.set()
    decisions = int(model.num_timesteps)
    rate = decisions / train_s
    peak_mib = torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else 0.0

    # 3. checkpoint: save, reload, same weights and same deterministic actions on fresh observations
    ckpt = run_dir / "checkpoints" / "ppo_smoke.zip"
    ckpt.parent.mkdir(parents=True, exist_ok=True)
    model.save(ckpt)
    loaded = MaskablePPO.load(ckpt, device=device)
    same_weights = all(
        torch.equal(a.cpu(), b.cpu()) for a, b in zip(model.policy.state_dict().values(),
                                                        loaded.policy.state_dict().values(), strict=True)
    )  # fmt: skip
    probe = make_env(99)()
    obs, _ = probe.reset(seed=4242)
    same_actions = True
    for _ in range(5):
        m = probe.action_masks()
        a1, _ = model.predict(obs, action_masks=m, deterministic=True)
        a2, _ = loaded.predict(obs, action_masks=m, deterministic=True)
        same_actions &= bool(np.array_equal(a1, a2))
        obs, *_ = probe.step(a1)
    venv.close()

    # 4. validation-set evaluation next to the baselines (never the test set)
    eval_dir = None
    if not args.skip_eval:
        from src.eval.run_set import evaluate

        def ppo_policy(obs, masks, fleet, rng):
            action, _ = loaded.predict(obs, action_masks=masks, deterministic=True)
            return action

        summary, _, eval_dir = evaluate(
            "val", ["do_nothing", "random", "nearest", "ppo_smoke"], extra_policies={"ppo_smoke": ppo_policy},
            label="ppo_smoke",
        )  # fmt: skip

    util = [u for u, _ in gpu.samples]
    mem = [m for _, m in gpu.samples]
    eps = counters.episodes
    report = {
        "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "workers": args.workers, "policy_parameters": n_params, "worker_startup_s": round(startup_s, 1),
        "decisions": decisions, "train_seconds": round(train_s, 1), "decisions_per_s_incl_learning": round(rate, 1),
        "hours_for_2M_decisions": round(2e6 / rate / 3600, 2),
        "masked_actions_taken": counters.masked, "episodes_finished": len(eps),
        "episode_mean": {k: round(float(np.mean([e[k] for e in eps])), 2) for k in eps[0]} if eps else {},
        "gpu_peak_torch_alloc_mib": round(peak_mib), "gpu_util_mean_pct": round(float(np.mean(util)), 1) if util else None,
        "gpu_util_max_pct": max(util) if util else None, "gpu_mem_used_max_mib": max(mem) if mem else None,
        "checkpoint_same_weights": same_weights, "checkpoint_same_actions": same_actions,
        "eval_dir": str(eval_dir.relative_to(ROOT)) if eval_dir else None,
    }  # fmt: skip
    (run_dir / "smoke_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))
    print(f"\n→ {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":  # needed on Windows: SubprocVecEnv workers re-import this file
    main()
