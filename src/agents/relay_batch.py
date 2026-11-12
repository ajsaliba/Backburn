"""RELAY batched workers: several envs per worker process, to waste less time at the lockstep barrier (D159).

The problem (measured 2026-11-11, W 192, i7-13650HX, scripts/relay_barrier.py): SB3's SubprocVecEnv runs ONE env per
process and waits for the slowest process at every step. Env steps vary a lot (median ~60 ms, p90 ~150–300 ms, an
episode end adds a ~0.4–0.8 s reset), so with 14 workers the cores were idle ~70–77 % of the time in the model.

The fix: each worker process steps k envs one after another and sends their k results in one message. A worker's time
is then the sum of k step times, which varies much less relative to its mean, so the slowest worker is closer to the
average (model: k = 4 → efficiency 0.23 → 0.38; k = 8 → 0.47). Envs of one process share the loaded tiles (D159
tile cache), so an extra env costs ~100 MB instead of a ~660 MB extra process.

Same protocol as SB3's SubprocVecEnv (stable_baselines3/common/vec_env/subproc_vec_env.py), for k envs at a time:
- step: auto-reset on done; info["terminal_observation"] = last obs; info["TimeLimit.truncated"]; reset infos kept;
- reset: per-env seed and options from VecEnv.seed() / set_options();
- env_method / get_attr / set_attr / env_is_wrapped: addressed by GLOBAL env index (MaskablePPO calls
  env_method("action_masks") every step).
The worker loop (`batch_worker`) has no SB3 import, so it is tested without `--extra rl` (tests/test_relay_batch.py).
"""

from __future__ import annotations

import multiprocessing as mp
import os
from collections.abc import Callable, Sequence

import numpy as np


def batch_worker(remote, parent_remote, env_fns_wrapper) -> None:
    """Runs in a worker process: builds its k envs, then answers commands until "close".

    `env_fns_wrapper.var` is the list of env factories (cloudpickled by the parent). Every reply is a list with one
    entry per env of this worker, in order."""
    if parent_remote is not None:
        parent_remote.close()
    envs = [fn() for fn in env_fns_wrapper.var]
    try:
        while True:
            cmd, data = remote.recv()
            if cmd == "step":
                remote.send([_step_one(env, action) for env, action in zip(envs, data, strict=True)])
            elif cmd == "reset":
                out = []
                for env, (seed, options) in zip(envs, data, strict=True):
                    out.append(env.reset(seed=seed, **({"options": options} if options else {})))
                remote.send(out)
            elif cmd == "env_method":
                local, name, args, kwargs = data
                remote.send([getattr(envs[i], name)(*args, **kwargs) for i in local])
            elif cmd == "get_attr":
                local, name = data
                remote.send([getattr(envs[i], name) for i in local])
            elif cmd == "set_attr":
                local, name, value = data
                remote.send([setattr(envs[i], name, value) for i in local])
            elif cmd == "is_wrapped":
                local, wrapper_class = data
                remote.send([_is_wrapped(envs[i], wrapper_class) for i in local])
            elif cmd == "spaces":
                remote.send((envs[0].observation_space, envs[0].action_space))
            elif cmd == "close":
                for env in envs:
                    env.close()
                remote.close()
                return
            else:
                raise NotImplementedError(f"{cmd!r} is not a RELAY batch command")
    except KeyboardInterrupt:  # the learner was stopped: exit quietly like SB3's worker
        pass


def _step_one(env, action):
    """One env step with SB3's auto-reset rules → (obs, reward, done, info, reset_info)."""
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
    info["TimeLimit.truncated"] = truncated and not terminated
    reset_info: dict = {}
    if done:
        info["terminal_observation"] = obs
        obs, reset_info = env.reset()
    return obs, reward, done, info, reset_info


def _is_wrapped(env, wrapper_class) -> bool:
    """True if `wrapper_class` is anywhere in the env's wrapper chain (SB3's env_util.is_wrapped)."""
    while hasattr(env, "env"):
        if isinstance(env, wrapper_class):
            return True
        env = env.env
    return isinstance(env, wrapper_class)


def split_evenly(n_envs: int, n_workers: int) -> list[list[int]]:
    """Global env indices of each worker: consecutive blocks, sizes differ by at most one."""
    base, extra = divmod(n_envs, n_workers)
    out, start = [], 0
    for w in range(n_workers):
        size = base + (1 if w < extra else 0)
        out.append(list(range(start, start + size)))
        start += size
    return out


def make_batched_vec_env(env_fns: Sequence[Callable], n_workers: int, start_method: str | None = None):
    """SB3 VecEnv over `len(env_fns)` envs hosted by `n_workers` processes (imports SB3 here, not at module load)."""
    from stable_baselines3.common.vec_env.base_vec_env import CloudpickleWrapper, VecEnv
    from stable_baselines3.common.vec_env.subproc_vec_env import _flatten_obs

    class BatchedSubprocVecEnv(VecEnv):
        """SubprocVecEnv with k envs per process (see the module docstring)."""

        def __init__(self):
            self.groups = split_evenly(len(env_fns), n_workers)
            self.where = {g: (w, i) for w, group in enumerate(self.groups) for i, g in enumerate(group)}
            method = start_method or ("spawn" if os.name == "nt" else "forkserver")
            ctx = mp.get_context(method)
            self.remotes, work_remotes = zip(*[ctx.Pipe() for _ in self.groups], strict=True)
            self.processes = []
            for work_remote, remote, group in zip(work_remotes, self.remotes, self.groups, strict=True):
                fns = CloudpickleWrapper([env_fns[g] for g in group])
                process = ctx.Process(target=batch_worker, args=(work_remote, remote, fns), daemon=True)
                process.start()
                self.processes.append(process)
                work_remote.close()
            self.remotes[0].send(("spaces", None))
            observation_space, action_space = self.remotes[0].recv()
            self.waiting = self.closed = False
            super().__init__(len(env_fns), observation_space, action_space)

        def _per_worker(self, values: Sequence) -> list[list]:
            return [[values[g] for g in group] for group in self.groups]

        def step_async(self, actions: np.ndarray) -> None:
            for remote, acts in zip(self.remotes, self._per_worker(actions), strict=True):
                remote.send(("step", acts))
            self.waiting = True

        def step_wait(self):
            results = [r for remote in self.remotes for r in remote.recv()]  # global env order
            self.waiting = False
            obs, rews, dones, infos, self.reset_infos = zip(*results, strict=True)
            return _flatten_obs(obs, self.observation_space), np.stack(rews), np.stack(dones), infos

        def reset(self):
            pairs = list(zip(self._seeds, self._options, strict=True))
            for remote, part in zip(self.remotes, self._per_worker(pairs), strict=True):
                remote.send(("reset", part))
            results = [r for remote in self.remotes for r in remote.recv()]
            obs, self.reset_infos = zip(*results, strict=True)
            self._reset_seeds()
            self._reset_options()
            return _flatten_obs(obs, self.observation_space)

        def close(self) -> None:
            if self.closed:
                return
            if self.waiting:
                for remote in self.remotes:
                    remote.recv()
            for remote in self.remotes:
                remote.send(("close", None))
            for process in self.processes:
                process.join()
            self.closed = True

        def _ask(self, cmd: str, indices, *payload) -> list:
            """Send `cmd` for the given GLOBAL indices to the workers that hold them; answers in index order."""
            targets = self._get_indices(indices)
            by_worker: dict[int, list[int]] = {}
            for g in targets:
                by_worker.setdefault(self.where[g][0], []).append(g)
            answers: dict[int, object] = {}
            for w, globals_ in by_worker.items():
                self.remotes[w].send((cmd, ([self.where[g][1] for g in globals_], *payload)))
            for w, globals_ in by_worker.items():
                answers.update(zip(globals_, self.remotes[w].recv(), strict=True))
            return [answers[g] for g in targets]

        def get_attr(self, attr_name, indices=None):
            return self._ask("get_attr", indices, attr_name)

        def set_attr(self, attr_name, value, indices=None) -> None:
            self._ask("set_attr", indices, attr_name, value)

        def env_method(self, method_name, *method_args, indices=None, **method_kwargs):
            return self._ask("env_method", indices, method_name, method_args, method_kwargs)

        def env_is_wrapped(self, wrapper_class, indices=None):
            return self._ask("is_wrapped", indices, wrapper_class)

    return BatchedSubprocVecEnv()
