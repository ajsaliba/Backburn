"""Behaviour cloning (BC): start the commander from a rule baseline instead of from random orders.

Why: one env plays ~15 decisions/s, so PPO from scratch would spend most of the deadline discovering that helicopters
should fly to the flames. Copying a rule first gives PPO a sensible policy to IMPROVE (PROJECT.md §6 "speed-ups").

Two steps:
1. `collect_demonstrations`: the teacher (any registered policy, e.g. "nearest") plays on the training envs; we keep
   (observation, mask, teacher action) and, per finished episode, the discounted return that followed each decision.
2. `clone`: supervised learning on those samples.
       loss = −log π(a_teacher | s)            (actor: make the teacher's order likely, under the same action mask)
            + value_coef · (V(s) − G_teacher)²  (critic: predict the return the teacher got from s)
   Fitting V(s) too matters: PPO's first updates use V(s) for its advantages, and a random critic would push the
   freshly cloned policy around at random.

Memory: the grid is in [0, 1], so it is stored as uint8 (×255; error ≤ 0.002, below the 2×2 pooling's own blur):
~130 kB per decision at W 192 instead of ~520 kB as float32.
"""

from __future__ import annotations

import time

import numpy as np
import torch
from sb3_contrib import MaskablePPO
from sb3_contrib.common.maskable.utils import get_action_masks
from stable_baselines3.common.vec_env import VecEnv

from src.agents import _runlog
from src.contract import GAMMA
from src.policies import Policy

_GRID_SCALE = 255.0  # uint8 storage of the [0, 1] grid


def _teacher_actions(teacher: Policy, obs: dict, masks: np.ndarray, fleets: list, rngs: list) -> np.ndarray:
    """The teacher's order for every env of the batch (the policy interface works on one env at a time)."""
    return np.stack(
        [
            teacher({key: value[i] for key, value in obs.items()}, masks[i], fleets[i], rngs[i])
            for i in range(len(rngs))
        ]
    ).astype(np.int64)


def _allowed(action: np.ndarray, mask: np.ndarray, nvec: np.ndarray) -> bool:
    """True when every part of `action` is allowed by the flat MaskablePPO mask."""
    offsets = np.concatenate([[0], np.cumsum(nvec)[:-1]])
    return bool(mask[offsets + action].all())


def _discounted_returns(rewards: list[float]) -> list[float]:
    """G_t = r_t + γ r_{t+1} + … for one finished episode (γ = contract GAMMA). Truncated episodes get no bootstrap:
    the teacher's value is a little pessimistic there, which PPO corrects within its first rollouts."""
    out, running = [], 0.0
    for r in reversed(rewards):
        running = r + GAMMA * running
        out.append(running)
    return out[::-1]


def collect_demonstrations(venv: VecEnv, teacher: Policy, n_samples: int, seed: int) -> dict[str, np.ndarray]:
    """Play the teacher on `venv` until `n_samples` decisions of FINISHED episodes are recorded.

    Returns {"grid": uint8 [n, C, N, N], "vec": float32 [n, V], "mask": bool [n, Σnvec], "action": int64 [n, 26],
    "ret": float32 [n], "teacher_invalid": int (teacher actions the mask refused; those decisions are dropped)}."""
    nvec = np.asarray(venv.action_space.nvec)
    rngs = [np.random.default_rng([seed, i]) for i in range(venv.num_envs)]
    venv.seed(seed)
    obs = venv.reset()
    fleets = venv.get_attr(
        "fleet"
    )  # read after reset: with the fleet sampler on, each episode has its own fleet
    open_eps: list[list[tuple]] = [
        [] for _ in range(venv.num_envs)
    ]  # per env: (grid, vec, mask, action, reward)
    kept: dict[str, list] = {"grid": [], "vec": [], "mask": [], "action": [], "ret": []}
    invalid, episodes, next_report, started = 0, 0, n_samples / 10, time.perf_counter()
    while len(kept["ret"]) < n_samples:
        masks = get_action_masks(venv)
        actions = _teacher_actions(teacher, obs, masks, fleets, rngs)
        next_obs, rewards, dones, _ = venv.step(actions)
        for i in range(venv.num_envs):
            grid_u8 = np.rint(obs["grid"][i] * _GRID_SCALE).astype(np.uint8)
            open_eps[i].append((grid_u8, obs["vec"][i].copy(), masks[i], actions[i], float(rewards[i])))
            if dones[i]:  # episode finished: now its returns are known
                returns = _discounted_returns([step[4] for step in open_eps[i]])
                for (grid, vec, mask, action, _), ret in zip(open_eps[i], returns, strict=True):
                    if not _allowed(action, mask, nvec):
                        invalid += 1
                        continue
                    for key, value in zip(kept, (grid, vec, mask, action, ret), strict=True):
                        kept[key].append(value)
                open_eps[i] = []
                episodes += 1
        if len(kept["ret"]) >= next_report:  # progress every ~10 % (train.log, D213)
            next_report = (len(kept["ret"]) // (n_samples / 10) + 1) * (n_samples / 10)
            _runlog._log("COMMANDER", "bc_collect",
                         f"BC demonstrations: {min(len(kept['ret']), n_samples):,} / {n_samples:,} samples from "
                         f"{episodes} finished episodes, teacher refused by the mask {invalid}, "
                         f"{time.perf_counter() - started:.0f} s", samples=len(kept["ret"]), episodes=episodes,
                         invalid=invalid)  # fmt: skip
        if dones.any():  # finished envs reset themselves inside step() and may have drawn a new fleet
            fleets = venv.get_attr("fleet")
        obs = next_obs
    data = {key: np.asarray(values[:n_samples]) for key, values in kept.items()}
    data["vec"] = data["vec"].astype(np.float32)
    data["ret"] = data["ret"].astype(np.float32)
    data["teacher_invalid"] = invalid
    return data


def clone(
    model: MaskablePPO, demos: dict[str, np.ndarray], epochs: int, batch_size: int, learning_rate: float,
    value_coef: float, seed: int,
) -> list[dict[str, float]]:  # fmt: skip
    """Fit `model.policy` to the demonstrations (actor + critic, see the module docstring). Returns per-epoch losses,
    the share of samples where ALL 26 of the policy's most likely orders equal the teacher's (`agree`), and the share
    of single orders that do (`agree_dim`). Trains all `epochs` (no held-out set; see `_fit` for early stopping)."""
    return _fit(model, demos, None, epochs, batch_size, learning_rate, value_coef, seed)


def _split_holdout(demos: dict[str, np.ndarray], fraction: float) -> tuple[dict, dict]:
    """(train, held-out): the LAST `fraction` of the samples. `collect_demonstrations` appends whole finished episodes,
    so the tail is the last episodes (only the very last may be cut short): held-out episodes, never seen in training."""
    n = len(demos["ret"])
    cut = n - max(int(round(fraction * n)), 1)

    def part(rows: slice) -> dict:
        return {
            key: (value[rows] if isinstance(value, np.ndarray) else value) for key, value in demos.items()
        }

    return part(slice(0, cut)), part(slice(cut, n))


def _obs(demos: dict[str, np.ndarray], idx, device) -> dict[str, torch.Tensor]:
    """The stored observations of samples `idx` as the network's input (uint8 grid back to [0, 1])."""
    return {
        "grid": torch.as_tensor(demos["grid"][idx], device=device).float() / _GRID_SCALE,
        "vec": torch.as_tensor(demos["vec"][idx], device=device),
    }


def _held_out_actor_loss(policy, held: dict[str, np.ndarray], batch_size: int, device) -> float:
    """Mean −log π(a_teacher | s) on the held-out samples (no gradient)."""
    total, n = 0.0, len(held["ret"])
    with torch.no_grad():
        for start in range(0, n, batch_size):
            idx = slice(start, start + batch_size)
            dist = policy.get_distribution(_obs(held, idx, device), action_masks=held["mask"][idx])
            total += -dist.log_prob(torch.as_tensor(held["action"][idx], device=device)).sum().item()
    return total / n


def _fit(
    model: MaskablePPO, demos: dict[str, np.ndarray], held: dict[str, np.ndarray] | None, epochs: int,
    batch_size: int, learning_rate: float, value_coef: float, seed: int,
) -> list[dict[str, float]]:  # fmt: skip
    """The BC loop. With `held` (held-out episodes), it also measures the held-out actor loss after every epoch and
    ends with the weights of the BEST epoch (early stopping, D208): measured 2026-11-20, the held-out loss falls for a
    few epochs, then rises while agreement stays flat, i.e. later epochs only make the policy over-confident, and an
    over-confident start leaves PPO little to explore. The best epoch is marked `"best": true` in the history."""
    policy, device = model.policy, model.device
    optimizer = torch.optim.Adam(policy.parameters(), lr=learning_rate)
    rng = np.random.default_rng(seed)
    n = len(demos["ret"])
    n_dims = demos["action"].shape[1]
    history, best_loss, best_state = [], float("inf"), None
    for epoch in range(epochs):
        policy.set_training_mode(True)
        order = rng.permutation(n)
        sums = {"actor_loss": 0.0, "value_loss": 0.0, "agree": 0.0, "agree_dim": 0.0}
        for start in range(0, n, batch_size):
            idx = order[start : start + batch_size]
            obs = _obs(demos, idx, device)
            actions = torch.as_tensor(demos["action"][idx], device=device)
            returns = torch.as_tensor(demos["ret"][idx], device=device)
            dist = policy.get_distribution(obs, action_masks=demos["mask"][idx])
            actor_loss = -dist.log_prob(actions).mean()
            value_loss = torch.nn.functional.mse_loss(policy.predict_values(obs).flatten(), returns)
            loss = actor_loss + value_coef * value_loss
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), model.max_grad_norm)
            optimizer.step()
            with torch.no_grad():
                same = dist.get_actions(deterministic=True) == actions
            sums["actor_loss"] += actor_loss.item() * len(idx)
            sums["value_loss"] += value_loss.item() * len(idx)
            sums["agree"] += same.all(dim=1).float().sum().item()
            sums["agree_dim"] += same.float().sum().item() / n_dims
        row = {"epoch": epoch + 1, **{key: value / n for key, value in sums.items()}}
        policy.set_training_mode(False)
        if held is not None:
            row["held_out_actor_loss"] = _held_out_actor_loss(policy, held, batch_size, device)
            if row["held_out_actor_loss"] < best_loss:
                best_loss = row["held_out_actor_loss"]
                best_state = {k: v.detach().clone() for k, v in policy.state_dict().items()}
        history.append(row)
        _runlog._log("COMMANDER", "bc_epoch",
                     f"BC epoch {row['epoch']}/{epochs}: actor loss {row['actor_loss']:.3f}, value loss "
                     f"{row['value_loss']:.4f}, per-order agreement {row['agree_dim']:.3f}"
                     + (f", held-out actor loss {row['held_out_actor_loss']:.3f}" if held is not None else ""),
                     **row)  # fmt: skip
    if best_state is not None:
        policy.load_state_dict(best_state)
        best = min(history, key=lambda r: r["held_out_actor_loss"])
        best["best"] = True
    return history
