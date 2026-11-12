"""RELAY: how the environment workers talk to the learner during training (system design pass, D159).

Before, these pieces lived inside scripts/ppo_smoke.py; the real training script would have had to copy them. Now every
training or smoke script builds its workers here, so they all get the same, measured defaults:

    learner process (PyTorch, GPU)                                  worker processes (1 per env, CPU)
    MaskablePPO ──actions──► SubprocVecEnv pipe ──► MaskCheck ─► CompactObs ─► WildfireEnv (ARENA)
               ◄─obs, reward, done, info, masks──┘

Defaults and why (measured 2026-11-11, W 192, i7-13650HX, docs/system/components/relay/TECHNICAL.md):
- **Compact observations on** (`compact=True`): uint8 + float16 instead of float32 → 217 KiB instead of 505 KiB per
  worker step. Pickling is cheap either way (~0.1 ms); the real gain is the PPO rollout buffer, which stores
  observations in the space's dtype: at 14 workers × 512 steps it is ~1.5 GB instead of ~3.5 GB on a 16 GB laptop.
- **One BLAS thread per worker** (`src/parallel.py`): otherwise 10 workers exhaust the Windows commit limit.
- **MaskCheck outermost**: counts masked actions BEFORE WildfireEnv's silent fallback could hide them, and serves
  `action_masks()` to MaskablePPO.
- Not changed, on purpose (measured): the info dict (~3 KiB, ~1 ms to build) and the extra pipe round trip that
  MaskablePPO makes for the masks (~23 µs) are < 1 % of a 90–150 ms env step. The env step itself is what limits
  training; see the WAYFINDER route memo (D158) and scripts/relay_barrier.py for the lockstep cost.

SB3 / sb3-contrib / PyTorch are imported only inside `make_training_venv`, so the rest works without `--extra rl`.
"""

from __future__ import annotations

from collections.abc import Callable

import gymnasium as gym
import numpy as np

from src.parallel import single_threaded_workers

WORKER_SEED_BASE = 1000  # worker k's first reset uses seed 1000 + k (unchanged from the PPO smoke test)


class MaskCheck(gym.Wrapper):
    """Counts actions that pick a masked mode, BEFORE WildfireEnv.step silently replaces them with a default."""

    def __init__(self, env: gym.Env):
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


def worker_factory(
    rank: int, overrides: dict | None = None, compact: bool = True, split: str = "train"
) -> Callable[[], gym.Env]:
    """A function that builds worker `rank`'s env inside its own process (SubprocVecEnv calls it there).

    The env is imported inside the function so the learner process never loads the simulator it does not run."""

    def _init() -> gym.Env:
        from src.agents.compact_obs import CompactObs
        from src.env.wildfire_env import WildfireEnv

        env: gym.Env = WildfireEnv(map_source="auto", split=split, config_overrides=overrides)
        env = MaskCheck(CompactObs(env) if compact else env)  # MaskCheck outermost: it serves action_masks()
        env.reset(seed=WORKER_SEED_BASE + rank)
        return env

    return _init


def make_training_venv(
    n_workers: int,
    overrides: dict | None = None,
    compact: bool = True,
    monitor: bool = True,
    envs_per_worker: int = 1,
):
    """The vectorised training env: `n_workers` processes × `envs_per_worker` envs, wrapped in VecMonitor.

    envs_per_worker = 1: SB3's SubprocVecEnv (one env per process, as before). > 1: RELAY's batched workers
    (src/agents/relay_batch.py): fewer idle cores at the lockstep barrier, ~100 MB per extra env instead of a ~660 MB
    extra process. PPO collects n_steps × (n_workers × envs_per_worker) decisions per rollout, so divide n_steps by
    envs_per_worker to keep the same rollout size.
    Sets one BLAS thread per worker BEFORE the processes start (they inherit os.environ). Call it under
    `if __name__ == "__main__":` on Windows (the workers re-import the calling script)."""
    from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

    from src.agents.relay_batch import make_batched_vec_env

    single_threaded_workers()
    fns = [worker_factory(i, overrides, compact) for i in range(n_workers * envs_per_worker)]
    venv = SubprocVecEnv(fns) if envs_per_worker == 1 else make_batched_vec_env(fns, n_workers)
    return VecMonitor(venv) if monitor else venv
