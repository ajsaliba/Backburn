"""PPO SMOKE TEST (SIM-V2 Phase S, approved 2026-10-21): does the training pipeline work end to end? NOT a result.

MaskablePPO (sb3-contrib) on the current WildfireEnv, 10 SubprocVecEnv workers, ~100k decisions, on the GPU. Checks:
  1. masks respected: every action the policy sends is checked against env.action_masks() BEFORE the env's own
     fallback could hide it (MaskCheck wrapper) → must be 0 masked actions;
  2. TensorBoard gets rewards and episode lengths (VecMonitor → rollout/ep_rew_mean, ep_len_mean) + our counters;
  3. a checkpoint saves and reloads (same weights, same deterministic actions);
  4. evaluation on the VALIDATION set (never test) next to baselines 1–3, through src/eval/run_set.py;
  5. the experiment folder has config + seed + commit (src/experiments.new_run_dir).
Reports decisions/s INCLUDING learning, GPU memory/utilisation and the time 2 M decisions would take.
Phase 2 speed switches (each measured alone with a ~20k-decision run): --window (physics window, 128 or 192),
--compact-obs (uint8 + float16 observations through the pipes, src/agents/compact_obs.py), --torch-threads (CPU
threads of the learner process), --workers, --n-steps (rollout length per worker). Speed step (2026-10-24):
--threat-pool (threat map grid, D88); the Numba kernels (D86) are on when installed, off with WILDFIRE_NUMBA=0
(the workers inherit the variable). Both are written to the report.

Run: uv run python scripts/ppo_smoke.py [--decisions 100000] [--workers 10] [--max-minutes 50] [--window 192]
     [--compact-obs] [--torch-threads 4] [--n-steps 256] [--threat-pool 1|2] [--skip-eval] [--label name]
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


def make_env(rank: int, overrides: dict, compact: bool):
    """Factory for one training-split env with these config overrides (window, ...), seeded per worker (first reset)."""

    def _init():
        from src.agents.compact_obs import CompactObs
        from src.env.wildfire_env import WildfireEnv

        env = WildfireEnv(map_source="auto", split="train", config_overrides=overrides)
        env = MaskCheck(CompactObs(env) if compact else env)  # MaskCheck outermost: it serves action_masks()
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
    from src.env.fleet import add_fleet_argument, fleet_label, parse_fleet
    from src.env.scenario import add_fires_argument
    from src.experiments import new_run_dir

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--decisions", type=int, default=100_000)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--max-minutes", type=float, default=50.0, help="stop learn() after this wall time")
    parser.add_argument("--skip-eval", action="store_true")
    parser.add_argument("--window", type=int, default=None, help="physics window cells (default: configs)")
    parser.add_argument("--compact-obs", action="store_true", help="uint8 + float16 observations (step 3a)")
    parser.add_argument(
        "--torch-threads", type=int, default=None, help="CPU threads of the learner (step 3b)"
    )
    parser.add_argument("--n-steps", type=int, default=256, help="rollout length per worker (step 3d)")
    parser.add_argument(
        "--threat-pool", type=int, default=None, help="threat map grid: 1 = 30 m, 2 = 60 m (D88)"
    )
    parser.add_argument("--label", default="", help="suffix of the experiment folder name")
    add_fleet_argument(parser)
    add_fires_argument(parser)
    args = parser.parse_args()
    from src import accel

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
                    ep["escaped"] = float(info["escaped"])
                    self.episodes.append(ep)
                    for k, v in ep.items():
                        self.logger.record_mean(f"episode/{k}", v)
            self.logger.record("smoke/masked_actions_total", self.masked)
            return time.perf_counter() - self.start < self.max_seconds

    window = args.window or load_config()["scenario"]["window"]["cells"]
    overrides = {"scenario": {"window": {"cells": window}}}
    if args.threat_pool:
        overrides["scenario"]["threat"] = {"pool": args.threat_pool}
    if args.fleet:  # every training episode gets this fleet (otherwise units.fleet / the fleet sampler)
        overrides["units"] = {"fleet_override": fleet_label(parse_fleet(args.fleet))}
    if args.fires:  # every training episode gets this many fires (D121); val keeps the frozen fires
        overrides["scenario"]["ignition"] = {"n_fires": args.fires}
    cfg = load_config(overrides)
    threat_pool = int(cfg["scenario"]["threat"]["pool"])
    run_name = "ppo_smoke" + (f"_{args.label}" if args.label else "")
    run_dir = new_run_dir(run_name, cfg, seed=SEED)
    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    if args.torch_threads:
        torch.set_num_threads(args.torch_threads)  # the learner process only; workers keep 1 BLAS thread
    device = "cuda" if torch.cuda.is_available() else "cpu"
    hyper = {
        "n_steps": args.n_steps, "batch_size": 512, "n_epochs": 4, "learning_rate": 3e-4, "gamma": 0.99,
        "gae_lambda": 0.95, "ent_coef": 0.01, "clip_range": 0.2,
        "policy_kwargs": {"features_extractor_class": "GridVecExtractor",
                          "net_arch": {"pi": [256], "vf": [256]}, "normalize_images": False},
        "window": window, "compact_obs": args.compact_obs, "torch_threads": torch.get_num_threads(),
        "workers": args.workers, "threat_pool": threat_pool, "numba": accel.enabled(),
    }  # fmt: skip
    (run_dir / "ppo_hyperparams.json").write_text(json.dumps(hyper, indent=1) + "\n", encoding="utf-8")

    t0 = time.perf_counter()
    venv = VecMonitor(SubprocVecEnv([make_env(i, overrides, args.compact_obs) for i in range(args.workers)]))
    startup_s = time.perf_counter() - t0
    # normalize_images=False: our grid is already 0..1; without it SB3 would divide the uint8 part by 255.
    policy_kwargs = {
        "features_extractor_class": GridVecExtractor,
        "net_arch": hyper["policy_kwargs"]["net_arch"],
        "normalize_images": False,
    }
    ppo_args = (
        "n_steps",
        "batch_size",
        "n_epochs",
        "learning_rate",
        "gamma",
        "gae_lambda",
        "ent_coef",
        "clip_range",
    )
    model = MaskablePPO(
        "MultiInputPolicy", venv, device=device, seed=SEED, verbose=0, tensorboard_log=str(run_dir / "tb"),
        policy_kwargs=policy_kwargs, **{k: hyper[k] for k in ppo_args},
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
    probe = make_env(99, overrides, args.compact_obs)()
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
        from src.agents.compact_obs import compact
        from src.eval.run_set import evaluate

        def ppo_policy(obs, masks, fleet, rng):
            seen = compact(obs) if args.compact_obs else obs
            action, _ = loaded.predict(seen, action_masks=masks, deterministic=True)
            return action

        summary, _, eval_dir = evaluate(
            "val", ["do_nothing", "random", "nearest", "ppo_smoke"], overrides=[f"scenario.window.cells={window}", f"scenario.threat.pool={threat_pool}"]
            + ([f"units.fleet_override={fleet_label(parse_fleet(args.fleet))}"] if args.fleet else []),
            extra_policies={"ppo_smoke": ppo_policy}, label="ppo_smoke",
        )  # fmt: skip

    util = [u for u, _ in gpu.samples]
    mem = [m for _, m in gpu.samples]
    eps = counters.episodes
    report = {
        "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "window": window, "obs_cells": window // 2, "compact_obs": args.compact_obs, "threat_pool": threat_pool,
        "numba": accel.enabled(),
        "torch_threads": torch.get_num_threads(), "n_steps": args.n_steps, "workers": args.workers, "policy_parameters": n_params, "worker_startup_s": round(startup_s, 1),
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
