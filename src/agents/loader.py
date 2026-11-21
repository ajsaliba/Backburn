"""Saved model → policy, so a trained commander is played exactly like a rule baseline (D164, D207).

    get_policy("ppo:experiments/<run>/model")  →  LOADERS["ppo"] = "src.agents.loader:load_policy"

The evaluation harness, the live server and the recorder then call it with the agent's interface and never know it
is a neural network. It runs on the CPU: one decision is one small forward pass, and evaluation runs in many worker
processes that should not all fight over one laptop GPU.
"""

from __future__ import annotations

import numpy as np
from sb3_contrib import MaskablePPO

from src.policies import Policy


def load_policy(path: str) -> Policy:
    """Load a MaskablePPO model saved by `src.agents.train` and wrap it in the policy interface.

    Deterministic: the most likely allowed order per unit (the mask is applied before the arg-max, so a masked action
    is never chosen)."""
    model = MaskablePPO.load(path, device="cpu")

    def policy(obs: dict, mask: np.ndarray, fleet: list, rng: np.random.Generator) -> np.ndarray:
        action, _ = model.predict(obs, action_masks=mask, deterministic=True)
        return np.asarray(action, dtype=np.int64)

    return policy
