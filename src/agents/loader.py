"""Saved model → policy, so a trained commander is played exactly like a rule baseline (D164, D207).

    get_policy("ppo:experiments/<run>/model")         →  LOADERS["ppo"] = "src.agents.loader:load_policy"
    get_policy("mdp:experiments/<run>/mdp_vi.json")   →  LOADERS["mdp"] = the same function (D224: a .json table)

The evaluation harness, the live server and the recorder then call it with the agent's interface and never know it
is a neural network (or a table). It runs on the CPU: one decision is one small forward pass, and evaluation runs in
many worker processes that should not all fight over one laptop GPU.

Contract check (D223): a PPO model is played only if its run folder has model_meta.json (written by
`src.agents.train`) with the simulator's CONTRACT_VERSION. Models trained before contract v3 (Phase 5 reward terms)
have no such file and are refused with a clear message instead of being evaluated against a reward they never saw.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from src.contract import CONTRACT_VERSION
from src.policies import Policy

# Inference-only load (final models package README, 2026-12-07): SB3 allocates a rollout buffer of n_steps × n_envs
# observations when it loads a model (1.32 GB for the 72 h run's models), though the file holds only weights and
# optimizer state. Overriding the sizes keeps the same weights (state_dict checked identical on R1) with a ~1 MB
# buffer, so the live server can hold the original PPO and U1b at once on an 8 GB laptop. Never used for training.
_LIGHT = {"n_envs": 1, "n_steps": 2, "batch_size": 2}


def _meta_for(path: Path) -> dict:
    """model_meta.json of a model file: next to it (<run>/model.zip) or one folder up (<run>/checkpoints/*.zip)."""
    for folder in (path.parent, path.parent.parent):
        meta = folder / "model_meta.json"
        if meta.exists():
            return json.loads(meta.read_text(encoding="utf-8"))
    raise ValueError(
        f"{path}: no model_meta.json in its run folder. The model was trained before contract v{CONTRACT_VERSION} "
        "(D223) or copied without its run folder; retrain it (scripts/train_commander.py)."
    )


def _check_contract(path: Path, model) -> None:
    """Refuse a model of another contract version or with other spaces than its metadata says."""
    meta = _meta_for(path)
    if meta.get("contract_version") != CONTRACT_VERSION:
        raise ValueError(
            f"{path}: trained on contract v{meta.get('contract_version')}, the simulator is v{CONTRACT_VERSION} "
            "(the reward terms differ, D221); retrain it."
        )
    shapes = (list(model.observation_space["grid"].shape), int(model.observation_space["vec"].shape[0]))
    if shapes != (meta["grid_shape"], meta["vec_size"]):
        raise ValueError(f"{path}: observation {shapes} differs from its model_meta.json")


def load_policy(path: str) -> Policy:
    """Load a MaskablePPO model saved by `src.agents.train` (or an abstract-MDP table, `.json`) as a policy.

    Deterministic: the most likely allowed order per unit (the mask is applied before the arg-max, so a masked action
    is never chosen)."""
    file = Path(path)
    if file.suffix == ".json":  # D224: value iteration / Q-learning table over rule strategies
        from src.agents._mdp import _table_policy

        return _table_policy(file)
    from sb3_contrib import MaskablePPO

    zip_file = file if file.suffix == ".zip" else file.with_suffix(".zip")
    model = MaskablePPO.load(path, device="cpu", custom_objects=_LIGHT)  # inference only: no 1.3 GB buffer
    _check_contract(zip_file, model)

    def policy(obs: dict, mask: np.ndarray, fleet: list, rng: np.random.Generator) -> np.ndarray:
        action, _ = model.predict(obs, action_masks=mask, deterministic=True)
        return np.asarray(action, dtype=np.int64)

    return policy
