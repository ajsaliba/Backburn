"""The policy interface: ONE signature and ONE lookup for everything that decides (D164).

A policy is any function with the agent's interface. It sees only the observation and the action mask:

    policy(obs, mask, fleet, rng) -> np.ndarray[int64] of length 2 × len(fleet)      # (sector, mode) per slot

Rule baselines and trained models are both policies. The evaluation harness, the live server, the recorder scripts and
the diagnostics ask for a policy by a text **spec** and never import a concrete one:

    get_policy("nearest")                        # a registered rule (src/baselines registers its rules at import)
    get_policy("<loader>:experiments/<run>/model")  # a trained model, loaded once per process (needs a LOADERS line)

So a new baseline is one decorated function, and a trained model is one loader line in `LOADERS`; the evaluation,
the server and the scripts do not change. The training component (COMMANDER, D207) registers "ppo".
"""

from __future__ import annotations

import importlib
from collections.abc import Callable

import numpy as np

Policy = Callable[[dict, np.ndarray, list, np.random.Generator], np.ndarray]

POLICIES: dict[
    str, Policy
] = {}  # name → policy, filled by @register (insertion order = baseline order 1, 2, 3...)

# Modules that register named policies when imported (imported on the first lookup, not at start-up).
PROVIDERS = ("src.baselines",)
# Trained models: spec prefix → "module:function"; the function takes the saved model's path and returns a Policy.
# The module is imported only when such a spec is asked for, so nothing here needs the learning library.
# "ppo": the commander trained by src/agents (D207), e.g. get_policy("ppo:experiments/<run>/model").
# "mdp" (D224): an abstract-MDP table (.json) of the same loader, e.g. get_policy("mdp:experiments/<run>/mdp_vi.json").
LOADERS: dict[str, str] = {"ppo": "src.agents.loader:load_policy", "mdp": "src.agents.loader:load_policy"}

_loaded: dict[str, Policy] = {}  # "<loader>:<path>" specs already loaded in this process


def register(name: str) -> Callable[[Policy], Policy]:
    """Decorator: add a policy to the registry under `name` (a name can be registered once)."""

    def add(policy: Policy) -> Policy:
        if name in POLICIES and POLICIES[name] is not policy:
            raise ValueError(f"policy {name!r} is already registered")
        POLICIES[name] = policy
        return policy

    return add


def policy_names() -> list[str]:
    """Names of all registered policies (imports the providers first)."""
    for module in PROVIDERS:
        importlib.import_module(module)
    return list(POLICIES)


def get_policy(spec: str) -> Policy:
    """The policy for a spec: a registered name, or "<loader>:<path>" for a trained model (kept per process)."""
    if spec in policy_names():
        return POLICIES[spec]
    prefix, _, path = spec.partition(":")
    if path and prefix in LOADERS:
        if spec not in _loaded:
            module, _, function = LOADERS[prefix].partition(":")
            _loaded[spec] = getattr(importlib.import_module(module), function)(path)
        return _loaded[spec]
    raise ValueError(
        f"unknown policy {spec!r}: use one of {policy_names()} or '<loader>:<path>' with a loader in {sorted(LOADERS)}"
    )
