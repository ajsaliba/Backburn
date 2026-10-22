"""Smaller observations between the env workers and the learner (SIM-V2 Phase 2 speed work, step 3a).

Why: with SubprocVecEnv every step pickles 10 observations through process pipes, and PPO stores them in its rollout
buffer. The contract grid is float32[14, n, n]; after 2 × 2 pooling four channels are still exactly 0 or 1
(burning and the three unit-position channels, all max-pooled), the other ten are fractions in 0..1.
This wrapper sends the binary channels as uint8 and the rest as float16 (≈ 3 significant digits, plenty for 0..1
inputs): 4·1 + 10·2 = 24 bytes per pixel instead of 56. The env and the contract are unchanged (float32);
GridVecExtractor puts the 14 channels back in contract order as float32 on the GPU.
"""

from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from src.contract import N_CHANNELS, Channel

BINARY_CHANNELS = [Channel.BURNING, Channel.HELI_POS, Channel.CREW_POS, Channel.DRONE_POS]
OTHER_CHANNELS = [c for c in Channel if c not in BINARY_CHANNELS]


class CompactObs(gym.ObservationWrapper):
    """{"grid": float32[14,n,n], "vec"} → {"grid_bin": uint8[4,n,n], "grid_frac": float16[10,n,n], "vec"}."""

    def __init__(self, env: gym.Env):
        super().__init__(env)
        n = env.observation_space["grid"].shape[1]
        self.observation_space = spaces.Dict(
            {
                "grid_bin": spaces.Box(0, 1, (len(BINARY_CHANNELS), n, n), dtype=np.uint8),
                "grid_frac": spaces.Box(0.0, 1.0, (len(OTHER_CHANNELS), n, n), dtype=np.float16),
                "vec": env.observation_space["vec"],
            }
        )

    def observation(self, obs: dict) -> dict:
        return compact(obs)


def compact(obs: dict) -> dict:
    """One contract observation → its compact form (also used to feed a compact-trained model in evaluation)."""
    grid = obs["grid"]
    return {
        "grid_bin": grid[BINARY_CHANNELS].astype(np.uint8),
        "grid_frac": grid[OTHER_CHANNELS].astype(np.float16),
        "vec": obs["vec"],
    }


def channel_order() -> tuple[list[int], list[int]]:
    """Contract channel indices of the binary and the fractional parts (used to rebuild the full grid)."""
    assert len(BINARY_CHANNELS) + len(OTHER_CHANNELS) == N_CHANNELS
    return [int(c) for c in BINARY_CHANNELS], [int(c) for c in OTHER_CHANNELS]
