"""Feature extractor for the commander's Dict observation {grid [14,96,96], vec [85]} (PPO smoke test, Phase S).

Why not SB3's default MultiInputPolicy: our grid is float32 with 14 channels, so SB3 does not treat it as an image and
flattens 129,024 numbers into an MLP (millions of parameters, no notion of "nearby"). A small CNN sees neighbourhoods
and keeps the parameter count low. The layer sizes are a smoke-test default (proposed D71, PROJECT.md §16); the
learning brief decides the real architecture.

Shape walk-through (contract v2, 96 × 96 agent grid, 12 × 12 pixels per command sector):
14×96×96 → conv 5×5 stride 2 → 32×48×48 → conv 3×3 s2 → 64×24×24 → conv 3×3 s3 → 64×8×8 (one value per command
sector: 8×8 = 64 sectors; stride 2·2·3 = 12 = pixels per sector, so each output never mixes two sectors' centres)
→ conv 3×3 s1 → 64×8×8 (neighbouring sectors) → flatten 4,096 → linear 256.
The status vector (85 numbers) goes through one linear layer of 64. Output: 256 + 64 = 320 features.
"""

from __future__ import annotations

import gymnasium as gym
import torch
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from torch import nn


class GridVecExtractor(BaseFeaturesExtractor):
    """CNN over the map grid + small MLP over the status vector, concatenated."""

    def __init__(self, observation_space: gym.spaces.Dict, grid_features: int = 256, vec_features: int = 64):
        super().__init__(observation_space, features_dim=grid_features + vec_features)
        channels = observation_space["grid"].shape[0]
        self.cnn = nn.Sequential(
            nn.Conv2d(channels, 32, kernel_size=5, stride=2, padding=2), nn.ReLU(),
            nn.Conv2d(32, 64, kernel_size=3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(64, 64, kernel_size=3, stride=3, padding=0), nn.ReLU(),
            nn.Conv2d(64, 64, kernel_size=3, stride=1, padding=1), nn.ReLU(),
            nn.Flatten(),
        )  # fmt: skip
        with torch.no_grad():  # size of the flattened CNN output, measured on a dummy grid
            n_flat = self.cnn(torch.zeros(1, *observation_space["grid"].shape)).shape[1]
        self.grid_head = nn.Sequential(nn.Linear(n_flat, grid_features), nn.ReLU())
        self.vec_head = nn.Sequential(nn.Linear(observation_space["vec"].shape[0], vec_features), nn.ReLU())

    def forward(self, obs: dict[str, torch.Tensor]) -> torch.Tensor:
        return torch.cat([self.grid_head(self.cnn(obs["grid"])), self.vec_head(obs["vec"])], dim=1)
