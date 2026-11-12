"""Feature extractor for the commander's Dict observation {grid [14,96,96], vec [208]} (PPO smoke test, Phase S).

Why not SB3's default MultiInputPolicy: our grid is float32 with 14 channels, so SB3 does not treat it as an image and
flattens 129,024 numbers into an MLP (millions of parameters, no notion of "nearby"). A small CNN sees neighbourhoods
and keeps the parameter count low. The layer sizes are a smoke-test default (proposed D71, PROJECT.md §16); the
learning brief decides the real architecture.

Shape walk-through (contract v2: agent grid n = W/2 = 64 or 96, n/8 pixels per command sector):
14×n×n → conv 5×5 stride 2 → 32×(n/2)² → conv 3×3 s2 → 64×(n/4)² → conv k×k stride k with k = n/32 (2 for 64, 3 for 96)
→ 64×8×8 (one value per command sector: each output reads exactly one sector's block of the previous layer)
→ conv 3×3 s1 → 64×8×8 (neighbouring sectors) → flatten 4,096 → linear 256.
The status vector (208 numbers since D120; 85 in v1) goes through one linear layer of 64. Output: 256 + 64 = 320 features.
With the CompactObs wrapper (src/agents/compact_obs.py) the grid arrives as uint8 + float16 parts; forward() puts
the 14 channels back in contract order as float32 first, so the network is the same.
"""

from __future__ import annotations

import gymnasium as gym
import torch
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from torch import nn

from src.agents.compact_obs import channel_order


class GridVecExtractor(BaseFeaturesExtractor):
    """CNN over the map grid + small MLP over the status vector, concatenated."""

    def __init__(self, observation_space: gym.spaces.Dict, grid_features: int = 256, vec_features: int = 64):
        super().__init__(observation_space, features_dim=grid_features + vec_features)
        self.compact = "grid_bin" in observation_space.spaces
        if self.compact:
            self.bin_idx, self.frac_idx = channel_order()
            channels = len(self.bin_idx) + len(self.frac_idx)
            n = observation_space["grid_bin"].shape[1]
        else:
            channels, n = observation_space["grid"].shape[0], observation_space["grid"].shape[1]
        k = n // 32  # last stride: n/4 pixels → 8 sector cells
        if n % 32:
            raise ValueError(f"agent grid {n} is not a multiple of 32 (window must be 128 or 192)")
        self.cnn = nn.Sequential(
            nn.Conv2d(channels, 32, kernel_size=5, stride=2, padding=2), nn.ReLU(),
            nn.Conv2d(32, 64, kernel_size=3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(64, 64, kernel_size=k, stride=k, padding=0), nn.ReLU(),
            nn.Conv2d(64, 64, kernel_size=3, stride=1, padding=1), nn.ReLU(),
            nn.Flatten(),
        )  # fmt: skip
        with torch.no_grad():  # size of the flattened CNN output, measured on a dummy grid
            n_flat = self.cnn(torch.zeros(1, channels, n, n)).shape[1]
        self.grid_head = nn.Sequential(nn.Linear(n_flat, grid_features), nn.ReLU())
        self.vec_head = nn.Sequential(nn.Linear(observation_space["vec"].shape[0], vec_features), nn.ReLU())

    def grid(self, obs: dict[str, torch.Tensor]) -> torch.Tensor:
        """The float32 grid in contract channel order (rebuilt from the compact parts if needed)."""
        if not self.compact:
            return obs["grid"]
        part = obs["grid_bin"]
        grid = torch.empty(
            (part.shape[0], len(self.bin_idx) + len(self.frac_idx), *part.shape[2:]), device=part.device
        )
        grid[:, self.bin_idx] = part.float()
        grid[:, self.frac_idx] = obs["grid_frac"].float()
        return grid

    def forward(self, obs: dict[str, torch.Tensor]) -> torch.Tensor:
        return torch.cat([self.grid_head(self.cnn(self.grid(obs))), self.vec_head(obs["vec"])], dim=1)
