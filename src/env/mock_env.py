"""MockWildfireEnv — same spaces and API as WildfireEnv, no physics (PROJECT.md §11 "mocks on day 1").

For Person B to develop baselines, evaluation and the server without waiting for the engine:
a blob of fire grows randomly, units teleport to their ordered sectors, and the reward uses the
real formula (src/env/reward.py with configs/reward.yaml). Obs/action/info shapes are identical to the contract
(v2: the mock fire grows directly on the agent's W/2 × W/2 grid, W from configs, so its "window" is that grid).
"""

from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces
from scipy.ndimage import binary_dilation

from src.config import load_config
from src.contract import (
    CELL_AREA_HA,
    EPISODE_MAX_DECISIONS,
    FLEET_LAYOUT,
    N_CHANNELS,
    Channel,
    action_nvec,
    obs_cells,
    sector_center_m,
    vec_size,
)
from src.env.reward import decision_reward


class MockWildfireEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self):
        super().__init__()
        self.fleet = list(FLEET_LAYOUT)  # the 13 v2 slots (D100); the mock treats every slot as present
        cfg = load_config()
        self.obs = obs_cells(int(cfg["scenario"]["window"]["cells"]))  # the blob grows on the agent grid
        self.observation_space = spaces.Dict(
            {
                "grid": spaces.Box(0.0, 1.0, (N_CHANNELS, self.obs, self.obs), dtype=np.float32),
                "vec": spaces.Box(-5.0, 5.0, (vec_size(len(self.fleet)),), dtype=np.float32),
            }
        )
        self.action_space = spaces.MultiDiscrete(action_nvec(self.fleet))
        self.reward_cfg = cfg["reward"]

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.burning = np.zeros((self.obs, self.obs), dtype=bool)
        self.burned = np.zeros_like(self.burning)
        self.burning[self.obs // 2, self.obs // 2] = True
        self.value = self.np_random.choice(
            [0.3, 1.0, 20.0, 100.0], size=self.burning.shape, p=[0.4, 0.5, 0.07, 0.03]
        )
        self.k = 0
        self.positions = np.zeros((len(self.fleet), 2))
        return self._obs(), self._info(0.0)

    def step(self, action):
        action = np.asarray(action).reshape(-1)
        for slot in range(len(self.fleet)):
            self.positions[slot] = sector_center_m(int(action[2 * slot]), self.obs)
        grow = (
            binary_dilation(self.burning) & ~self.burned & (self.np_random.random(self.burning.shape) < 0.3)
        )
        newly_burned = self.burning & (self.np_random.random(self.burning.shape) < 0.2)
        self.burned |= newly_burned
        self.burning = (self.burning | grow) & ~self.burned
        self.k += 1
        lost = float(self.value[newly_burned].sum())
        terminated = not self.burning.any()
        truncated = self.k >= EPISODE_MAX_DECISIONS
        reward, _ = decision_reward(lost, 0.0, 0, terminated, self.reward_cfg)
        return (
            self._obs(),
            reward,
            terminated,
            truncated,
            self._info(lost),
        )

    def action_masks(self) -> np.ndarray:
        return np.ones(int(np.sum(self.action_space.nvec)), dtype=bool)

    def _obs(self):
        grid = np.zeros((N_CHANNELS, self.obs, self.obs), dtype=np.float32)
        grid[Channel.BURNING] = self.burning
        grid[Channel.BURNED] = self.burned
        grid[Channel.VALUE] = np.log1p(self.value) / np.log1p(100.0)
        grid[Channel.SEEN] = 1.0
        return {"grid": grid, "vec": np.zeros(vec_size(len(self.fleet)), dtype=np.float32)}

    def _info(self, lost: float):
        return {
            "burned_ha": float((self.burning | self.burned).sum() * CELL_AREA_HA),
            "value_lost": lost,
            "water_used_L": 0.0,
            "flight_min": 0.0,
            "crew_min": 0.0,
            "fire_out": not self.burning.any(),
            "units": [],
        }
