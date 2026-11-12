"""A trained model as a policy: the bridge from COMMANDER to everything that plays episodes (D164).

Evaluation, the live server and the recording scripts play any `policy(obs, mask, fleet, rng) -> action`
(src/policies.py). `model_policy` wraps a trained model in that signature, so a PPO checkpoint is evaluated on the frozen
sets, streamed live and recorded with exactly the code the rule baselines use: `get_policy("ppo:<path>")`.

The model only needs SB3's `predict(obs, action_masks=..., deterministic=...)` and an `observation_space`, so another
maskable algorithm works the same way: write its loader here and add one line to `LOADERS` in src/policies.py.
"""

from __future__ import annotations

import numpy as np

from src.agents.compact_obs import compact
from src.policies import Policy


def model_policy(model, deterministic: bool = True) -> Policy:
    """Wrap a trained model as a policy.

    The env always gives the contract observation (float32 grid). A model trained through RELAY's compact
    observations (its space has "grid_bin") gets the same compact form here. `deterministic=True` plays the most
    likely action: the evaluation setting, so the same scenario always gives the same episode."""
    wants_compact = "grid_bin" in model.observation_space.spaces

    def policy(obs: dict, mask: np.ndarray, fleet: list, rng: np.random.Generator) -> np.ndarray:
        model_obs = compact(obs) if wants_compact else obs
        action, _ = model.predict(model_obs, action_masks=mask, deterministic=deterministic)
        return np.asarray(action, dtype=np.int64).reshape(-1)

    return policy


def load_maskable_ppo(path: str) -> Policy:
    """Load a MaskablePPO checkpoint (sb3-contrib, needs `uv sync --extra rl`) on the CPU and wrap it as a policy."""
    from sb3_contrib import MaskablePPO

    return model_policy(MaskablePPO.load(path, device="cpu"))
