"""RELAY batched workers (D159): k envs per process must behave exactly like k separate SubprocVecEnv workers.

The worker loop runs here in a thread over a real multiprocessing Pipe (no SB3 needed). The SB3 adapter is compared
with SB3's own SubprocVecEnv when `--extra rl` is installed.
"""

from __future__ import annotations

import threading
from multiprocessing import Pipe
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import pytest
from gymnasium import spaces

from src.agents.relay_batch import batch_worker, split_evenly


class Counter(gym.Env):
    """obs = steps since reset (+ the seed offset); episode ends after `length` steps; action is added to reward."""

    def __init__(self, length: int):
        self.length, self.t, self.offset = length, 0, 0
        self.observation_space = spaces.Box(0, 1000, (1,), dtype=np.float32)
        self.action_space = spaces.Discrete(5)
        self.label = "counter"

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.t, self.offset = 0, (seed or 0)
        return np.array([self.offset], dtype=np.float32), {"reset": True}

    def step(self, action):
        self.t += 1
        obs = np.array([self.offset + self.t], dtype=np.float32)
        return obs, float(action), self.t >= self.length, False, {}

    def double(self, x):
        return 2 * x


def start(fns):
    """Run batch_worker in a thread; returns the parent end of the pipe."""
    parent, child = Pipe()
    thread = threading.Thread(target=batch_worker, args=(child, None, SimpleNamespace(var=fns)), daemon=True)
    thread.start()
    return parent, thread


def ask(remote, cmd, data=None):
    remote.send((cmd, data))
    return remote.recv()


def test_split_evenly():
    assert split_evenly(8, 4) == [[0, 1], [2, 3], [4, 5], [6, 7]]
    assert split_evenly(7, 3) == [[0, 1, 2], [3, 4], [5, 6]]
    assert sum(len(g) for g in split_evenly(56, 14)) == 56


def test_worker_auto_resets_like_sb3():
    remote, thread = start([lambda: Counter(2), lambda: Counter(3)])
    first = ask(remote, "reset", [(10, None), (20, None)])
    assert [float(o[0]) for o, _ in first] == [10.0, 20.0]
    step1 = ask(remote, "step", [1, 2])
    assert [r for _, r, _, _, _ in step1] == [1.0, 2.0] and not any(d for _, _, d, _, _ in step1)
    step2 = ask(remote, "step", [0, 0])
    obs, _, done, info, reset_info = step2[0]  # env 0 ends at its 2nd step
    assert done and float(info["terminal_observation"][0]) == 12.0 and float(obs[0]) == 0.0
    assert info["TimeLimit.truncated"] is False and reset_info == {"reset": True}
    assert not step2[1][2]  # env 1 still running
    remote.send(("close", None))  # no reply, as in SB3
    thread.join(timeout=5)


def test_worker_addresses_envs_by_local_index():
    remote, thread = start([lambda: Counter(2), lambda: Counter(2), lambda: Counter(2)])
    assert ask(remote, "env_method", ([2, 0], "double", (21,), {})) == [42, 42]
    assert ask(remote, "get_attr", ([1], "label")) == ["counter"]
    ask(remote, "set_attr", ([1], "label", "changed"))
    assert ask(remote, "get_attr", ([0, 1], "label")) == ["counter", "changed"]
    assert ask(remote, "is_wrapped", ([0], gym.Wrapper)) == [False]
    space, _ = ask(remote, "spaces")
    assert space.shape == (1,)
    remote.send(("close", None))  # no reply, as in SB3
    thread.join(timeout=5)


def test_batched_worker_equals_stepping_the_envs_directly():
    """Two real RELAY workers' envs inside one batch process give exactly what the same envs give on their own."""
    from src.agents.relay import worker_factory

    direct = [worker_factory(r)() for r in (0, 1)]
    remote, thread = start([worker_factory(0), worker_factory(1)])
    rng = np.random.default_rng(0)
    for _ in range(3):
        masks = [env.action_masks() for env in direct]
        actions = [env.action_space.sample(mask=None) for env in direct]
        ref = [env.step(a) for env, a in zip(direct, actions, strict=True)]
        got = ask(remote, "step", actions)
        for (o_ref, r_ref, te, tr, _), (o_got, r_got, done, _, _) in zip(ref, got, strict=True):
            assert r_ref == r_got and (te or tr) == done
            for k in o_ref:
                assert np.array_equal(o_ref[k], o_got[k]), k
        assert all(m.dtype == bool for m in masks) and rng is not None
    remote.send(("close", None))  # no reply, as in SB3
    thread.join(timeout=30)


def test_sb3_adapter_matches_subproc_vec_env():
    pytest.importorskip("stable_baselines3")
    from stable_baselines3.common.vec_env import SubprocVecEnv

    from src.agents.relay_batch import make_batched_vec_env

    fns = [lambda n=n: Counter(2 + n) for n in range(4)]
    ref, got = SubprocVecEnv(fns), make_batched_vec_env(fns, n_workers=2)
    try:
        for venv in (ref, got):
            venv.seed(5)
        assert np.array_equal(ref.reset(), got.reset())
        for step in range(6):
            actions = np.array([step % 5] * 4)
            o1, r1, d1, i1 = ref.step(actions)
            o2, r2, d2, i2 = got.step(actions)
            assert np.array_equal(o1, o2) and np.array_equal(r1, r2) and np.array_equal(d1, d2)
            assert [("terminal_observation" in i) for i in i1] == [("terminal_observation" in i) for i in i2]
        assert got.env_method("double", 4) == [8, 8, 8, 8]
        assert got.get_attr("label", indices=[3]) == ["counter"]
    finally:
        ref.close()
        got.close()
